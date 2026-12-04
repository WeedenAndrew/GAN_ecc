"""Build a report of repository file references using the read-only symbol index."""

import argparse
from collections import defaultdict
import fnmatch
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tomllib
from urllib.parse import unquote

import symbol_map
import fsdag_roots


# Patterns without slashes match a single component anywhere in the tree.
DIRECTORIES = {
    ".git": "Git object database and metadata",
    ".venv*": "local Python environment",
    "venv": "local Python environment",
    "node_modules": "installed JavaScript dependencies",
    "__pycache__": "Python bytecode cache",
    ".pytest_cache": "pytest result cache",
    ".tox": "tox test environments",
    ".nox": "nox test environments",
    "*.egg-info": "generated Python package metadata",
    ".dart_tool": "Dart tool output and installed package metadata",
    ".nitric": "Nitric runtime state",
    ".nitric-project": "generated Nitric grading project",
    ".state-project": "generated round state project",
    ".state": "round runtime state",
    ".tandem": "round runtime logs",
    ".tiktoken-cache": "downloaded tokenizer data",
    "state": "runtime state",
    "_to_delete": "local working files moved aside",
    "_reference": "vendored reference repositories",
    "harness/specs/*/run": "generated spec run",
    "harness/drills": "isolated drill fixtures",
    "harness/adapters/*/target": "Rust adapter build output",
    "harness/adapters/*/dist": "adapter build output",
    "harness/adapters/*/probe-runs": "generated adapter probe runs",
    "harness/adapters/*/attempt-*": "retained adapter trial artifacts",
    "harness/plan-queues": "generated plan queues",
    "harness/spikes/nitric-pytest/spike-out": "generated spike output",
    "checks/runs": "check watcher requests and results",
    "research/runs": "generated research runs",
    "research/handoffs": "local handoff prompts, logs and reports",
}
FILE_PATTERNS = {
    "*.pyc": "generated Python bytecode",
    "*.log": "runtime log",
    ".DS_Store": "desktop filesystem metadata",
    ".cache-publish.lock": "local cache publication lock",
    "projectSources.yaml": "local documentation source configuration",
    "research/models.local.sh": "local research runner settings",
    "research/signed-data-runs.txt": "local research approval queue",
}


def matches(path, pattern):
    parts = path.split("/")
    patterns = pattern.split("/")
    if len(patterns) == 1:
        return fnmatch.fnmatchcase(parts[-1].casefold(), pattern.casefold())
    return len(parts) == len(patterns) and all(
        fnmatch.fnmatchcase(part.casefold(), item.casefold())
        for part, item in zip(parts, patterns)
    )


# Andrew 2026-12-03: "move forward with A". Apply the shared exclusions before
# enumerating children, reading sources or emitting a reference.
def excluded(path, directory=False):
    parts = path.split("/")
    end = len(parts) if directory else len(parts) - 1
    return (fsdag_roots.excluded(path, directory) or any(matches("/".join(parts[:i]), pattern)
                for i in range(1, end + 1) for pattern in DIRECTORIES)
            or (not directory and any(matches(path, pattern) for pattern in FILE_PATTERNS)))


def inventory(root, stats=None):
    files = []
    links = []

    def walk_error(error):
        raise error

    for folder, dirs, names in os.walk(root, followlinks=False, onerror=walk_error):
        for name in dirs + names:
            path = Path(folder) / name
            relative = path.relative_to(root).as_posix()
            directory = name in dirs
            skip = excluded(relative, directory)
            if skip and stats is not None:
                stats["excluded_path_count"] += 1
            if not skip and (path.is_symlink() or path.is_junction()):
                reason = link_reason(root, path)
                if reason == "private":
                    if stats is not None:
                        stats["excluded_path_count"] += 1
                else:
                    links.append(relative)
                skip = True
            if directory and skip:
                dirs.remove(name)
            if not directory and not skip and path.is_file():
                files.append(relative)
    return sorted(files), sorted(links)


def link_reason(root, path):
    try:
        target = path.resolve()
        relative = target.relative_to(root)
    except ValueError:
        return "escapes root"
    except (OSError, RuntimeError):
        return "excluded"
    if fsdag_roots.excluded(relative, directory=True):
        return "private"
    return "excluded"


class SymbolIndexUnavailable(RuntimeError):
    """The current repository cannot be mapped from the existing snapshot."""


def current_symbols(root, repo=None):
    try:
        snapshot = symbol_map.cached(root.name) if repo is None else symbol_map.cached(repo, root)
        repo = repo or root.name
        if snapshot is None:
            raise SymbolIndexUnavailable("no readable current-format snapshot for " + repo)
        language = "dart" if (root / "pubspec.yaml").is_file() else "python"
        if (snapshot["repo"] != repo or not symbol_map.same_root(snapshot["root"], root)
                or snapshot["language"] != language):
            raise SymbolIndexUnavailable("snapshot repository, root or language differs")
        rows = snapshot["files"]
        disk = {path.relative_to(root).as_posix(): path
                for path in symbol_map.source_paths(root, language, reject_links=False)}
        added = sorted(disk.keys() - rows.keys())
        removed = sorted(rows.keys() - disk.keys())
        changed = sorted(
            path for path in disk.keys() & rows.keys()
            if hashlib.sha256(disk[path].read_bytes()).hexdigest() != rows[path]["sha256"]
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SymbolIndexUnavailable(str(error)) from error
    if added or removed or changed:
        changes = [f"{label} {len(paths)} ({', '.join(paths[:5])})"
                   for label, paths in (("added", added), ("removed", removed), ("modified", changed))
                   if paths]
        raise SymbolIndexUnavailable("stale snapshot, " + ", ".join(changes))
    return snapshot


def record(kind, source, line, raw, base, extractor, target=None, reason=None):
    return {"kind": kind, "source": source, "line": line, "raw": raw,
            "target": target, "reason": reason, "base": base, "extractor": extractor + "/1"}


class Paths:
    def __init__(self, root, files, *, escapes="outside_repo"):
        self.root = root
        self.files = set(files)
        self.escapes = escapes
        self.folded = defaultdict(list)
        for path in files:
            self.folded[path.casefold()].append(path)

    def resolve(self, raw, base):
        # Check the lexical path before probing the disk. This keeps explicit
        # exclusions intact even if an excluded directory does not exist.
        value = raw.replace("\\", "/")
        if not value:
            return None, "missing"
        if ntpath.splitdrive(value)[0] and os.name != "nt":
            return None, self.escapes
        lexical = self.root / base / value
        try:
            parts = lexical.relative_to(self.root).parts
        except ValueError:
            return None, self.escapes
        # Inspect lexical ancestors first, including those a later '..' could
        # erase. Never probe a descendant through a symlink or junction.
        candidate = self.root
        for part in parts:
            candidate = candidate.parent if part == ".." else candidate / part
            if not candidate.is_relative_to(self.root):
                return None, self.escapes
            if fsdag_roots.excluded(candidate.relative_to(self.root), directory=True):
                return None, "private"
            if candidate.is_symlink() or candidate.is_junction():
                status = link_reason(self.root, candidate)
                return None, self.escapes if status == "escapes root" else status
        relative = candidate.relative_to(self.root).as_posix()
        if relative in self.files:
            return relative, None
        if os.name == "nt":
            folded = self.folded.get(relative.casefold(), [])
            if len(folded) == 1:
                return folded[0], None
            if folded:
                return None, "case_collision"
        if excluded(relative, directory=True) or excluded(relative):
            return None, "excluded"
        if candidate.is_dir():
            return None, "directory"
        return None, "missing"

    def edge(self, kind, source, line, raw, base, extractor, *, path=None, reason=None):
        if any(fsdag_roots.private_reference(value) for value in (raw, path) if value is not None):
            return None
        result = (None, reason) if reason else self.resolve(raw if path is None else path, base)
        if result[1] == "private":
            return None
        if result[1] == "escapes root":
            raw = ""
        return record(kind, source, line, raw, base, extractor, *result)


SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
DESTINATION = r"<([^<>\n]*)>|((?:\\[^\n]|[^()\s<>\\]|\((?:\\.|[^()\\])*\))+)"
DEFINITION = re.compile(r"^ {0,3}\[(?P<label>[^\]\n]+)\]:[ \t]*(?:" + DESTINATION + ")")
INLINE = re.compile(
    r"(?<!\\)\[(?:\\.|[^\[\]\\]|\[[^\[\]]*\])*\]\([ \t]*(?:" + DESTINATION
    + r")?(?:[ \t]+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?[ \t]*\)"
)
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)$")
CODE_SPAN = re.compile(r"(?<!\x60)(\x60+)(?!\x60).*?(?<!\x60)\1(?!\x60)", re.DOTALL)
REFERENCE = re.compile(r"(?<!\\)\[([^\[\]]+)\](?:\[([^\[\]]*)\])?(?!\()")


def reference_label(text):
    return " ".join(text.casefold().split())


def markdown_destinations(lines):
    definitions = {}
    body = []
    for line, text in enumerate(lines, 1):
        definition = DEFINITION.match(text)
        if definition:
            label, angle, bare = definition.groups()
            raw = bare if angle is None else angle
            definitions.setdefault(reference_label(label), raw)
            yield line, raw
        else:
            body.append((line, text))
    for line, text in body:
        spans = list(text)
        for match in INLINE.finditer(text):
            yield line, next((group for group in match.groups() if group is not None), "")
            spans[match.start():match.end()] = " " * len(match[0])
        for match in REFERENCE.finditer("".join(spans)):
            raw = definitions.get(reference_label(match[2] or match[1]))
            if raw is not None:
                yield line, raw


def markdown_edges(paths, source, content):
    base = str(PurePosixPath(source).parent)
    fence = ""
    visible = []
    for line in content.splitlines(keepends=True):
        marker = FENCE.match(line)
        if marker:
            run, tail = marker.groups()
            if not fence and (run[0] != chr(96) or chr(96) not in tail):
                fence = run
                visible.append("\n")
                continue
            if fence and run[0] == fence[0] and len(run) >= len(fence) and not tail.strip():
                fence = ""
                visible.append("\n")
                continue
        visible.append("\n" if fence else line)
    plain = CODE_SPAN.sub(
        lambda match: re.sub(r"[^\r\n]", " ", match[0]), "".join(visible)
    )
    for line, raw in markdown_destinations(plain.splitlines()):
        path = unquote(re.split(r"[?#]", raw, maxsplit=1)[0])
        path = re.sub(r"\\([()<> ])", r"\1", path)
        drive_path = bool(re.match(r"^[A-Za-z]:[/\\]", path))
        reason = "external" if (SCHEME.match(raw) and not drive_path) or raw.startswith("//") else None
        if not reason and not path:
            path = PurePosixPath(source).name
        yield paths.edge("markdown_link", source, line, raw, base, "markdown",
                         path=path, reason=reason)


def import_edges(paths, snapshot):
    for file, row in sorted(snapshot["files"].items()):
        for edge in row["edges"]:
            if edge["kind"] != "import":
                continue
            source = edge["source"]["file"]
            if source not in paths.files:
                continue
            raw = edge.get("module", "")
            if edge.get("name"):
                raw = f"{raw}:{edge['name']}" if raw else edge["name"]
            target = edge["target"]
            args = ("import", source, edge["line"], raw)
            if isinstance(target, dict):
                yield paths.edge(*args, ".", "symbol_map", path=target["file"])
            elif snapshot["language"] == "dart" and SCHEME.match(raw):
                yield paths.edge(*args, ".", "symbol_map", reason="external")
            elif snapshot["language"] == "dart" and raw:
                yield paths.edge(*args, str(PurePosixPath(file).parent), "symbol_map",
                                 path=unquote(raw))
            else:
                if not fsdag_roots.private_reference(raw.replace(".", "/")):
                    yield paths.edge(*args, ".", "symbol_map", reason="unresolved_symbol")


SCRIPT_SUFFIX = re.compile(r"\.(?:cmd|bat|sh|ps1|psm1|py|exe|js|cjs|mjs|dart)$", re.I)
SH_DIR = re.compile(r'''\$\(\s*dirname\s+(?:"\$0"|'\$0'|\$0)\s*\)''')
SHELL_WORD = re.compile(r'''"(?:\\.|[^"\\])*"|'[^']*'|[^\s;&|<>()"']+''')
CMD_WORD = re.compile(r'"[^"]*"|[^\s;&|<>()"]+')
DELIMITER = r"&&|\|\||[;|]"
SHELL_SEGMENTS = re.compile(r'''"(?:\\.|[^"\\])*"|'[^']*'|''' + DELIMITER)
BATCH_SEGMENTS = re.compile(r'"[^"]*"|' + DELIMITER)
WATCH_ROOT = re.compile(r"^\$(?:ROOT|\{ROOT\})/")


def script_segments(text, batch):
    separators = BATCH_SEGMENTS if batch else SHELL_SEGMENTS
    start = 0
    for match in separators.finditer(text):
        if match[0][0] not in "\"'":
            yield text[start:match.start()].strip()
            start = match.end()
    yield text[start:].strip()


def script_edges(paths, source, content, batch):
    """Read literal words and supported anchors without running a shell."""
    extractor = "cmd" if batch else "sh"
    words = CMD_WORD if batch else SHELL_WORD
    folder = str(PurePosixPath(source).parent)
    heredoc = None
    for line, text in enumerate(content.splitlines(), 1):
        clean = text.lstrip()
        if heredoc:
            if clean == heredoc:
                heredoc = None
            continue
        if not clean or clean.startswith(("#", "::")) or (
                batch and re.match(r"@?rem(?:\s|$)", clean, re.I)):
            continue
        if not batch:
            match = re.search(r"""(?<!<)<<-?\s*['"]?(\w+)['"]?""", clean)
            if match:
                heredoc = match[1]
        anchors = []
        def protect(match):
            anchors.append(match[0])
            return f"\x01{len(anchors) - 1}\x01"

        protected = clean if batch else SH_DIR.sub(protect, clean)
        for segment in script_segments(protected, batch):
            if re.match(r"@?(?:echo|printf|rem)(?:\s|$)|\[\[?\s", segment, re.I):
                continue
            for word in words.finditer(segment):
                token = word[0].strip("\"'")
                if not batch and token.startswith("#"):
                    break
                assignment = re.match(r"^[A-Za-z_]\w*=(.*)$", token)
                if assignment:
                    token = assignment[1]
                token = token.removeprefix("@")
                raw = re.sub(r"\x01(\d+)\x01", lambda match: anchors[int(match[1])], token)
                prefix = re.match(r"%~dp0" if batch else r"\x01\d+\x01", token, re.I)
                base = folder if prefix else "."
                if prefix and (batch or not word[0].startswith("'")):
                    token = token[prefix.end():].lstrip("/\\")
                elif prefix:
                    token, base = raw, "."
                if source == "checks/watch.sh":
                    token = WATCH_ROOT.sub("", token)
                if not SCRIPT_SUFFIX.search(token):
                    # A bare expanded command has no literal suffix.
                    if (word.start() == 0 or segment[:word.start()].strip() in ("call", "source", ".")) and (
                            (batch and re.fullmatch(r"%[\w]+%|%[1-9]", token))
                            or (not batch and re.fullmatch(r"\$\{?\w+\}?", token))):
                        yield paths.edge("script_call", source, line, raw, base, extractor,
                                         reason="computed")
                    continue
                # In a single-quoted shell word the dollar sign is literal.
                computed = (bool(re.search(r"%[^\s]+%|%[1-9*]|%~[a-z]*[1-9]|![^!]+!", token, re.I)) if batch
                            else bool(re.search(r"[$\x60]", token)) and not word[0].startswith("'"))
                external = SCHEME.match(token) and not ntpath.splitdrive(token)[0]
                yield paths.edge("script_call", source, line, raw, base, extractor, path=token,
                                 reason="computed" if computed else "external" if external else None)


PS_PARSER = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$files = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
foreach ($file in $files) {
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($file, [ref]$null, [ref]$null)
    $rows = $ast.FindAll({
        param($node)
        $node -is [System.Management.Automation.Language.StringConstantExpressionAst] -or
        $node -is [System.Management.Automation.Language.ExpandableStringExpressionAst] -or
        ($node -is [System.Management.Automation.Language.VariableExpressionAst] -and
         $node.Parent -is [System.Management.Automation.Language.CommandAst] -and
         $node.Parent.CommandElements[0] -eq $node)
    }, $true)
    foreach ($row in $rows) {
        $command = $row.Parent -is [System.Management.Automation.Language.CommandAst] -and
                   $row.Parent.CommandElements[0] -eq $row
        $value = if ($row -is [System.Management.Automation.Language.VariableExpressionAst]) {
            $row.Extent.Text
        } else { $row.Value }
        $joined = $row.Parent -is [System.Management.Automation.Language.CommandAst] -and
                  $row.Parent.GetCommandName() -eq 'Join-Path'
        $rooted = $false
        $computed = $row -isnot [System.Management.Automation.Language.StringConstantExpressionAst]
        $path = $value
        if ($joined -and $row.Parent.CommandElements.Count -eq 3 -and
            $row.Parent.CommandElements[2] -eq $row) {
            $rooted = $row.Parent.CommandElements[1].Extent.Text -eq '$PSScriptRoot'
            $computed = $computed -or -not $rooted
        }
        if ($row -is [System.Management.Automation.Language.ExpandableStringExpressionAst] -and
            $row.NestedExpressions.Count -eq 1 -and
            $row.NestedExpressions[0].Extent.Text -match '^\$(?:PSScriptRoot|\{PSScriptRoot\})$' -and
            $value -match '^\$(?:PSScriptRoot|\{PSScriptRoot\})[/\\](.+)$') {
            $rooted = $true
            $computed = $false
            $path = $Matches[1]
        }
        @{ file = $file; line = $row.Extent.StartLineNumber; raw = $value; path = $path;
           command = $command; computed = $computed; rooted = $rooted } |
            ConvertTo-Json -Compress
    }
}
"""


def powershell_edges(paths, sources):
    if not sources:
        return
    parser = shutil.which("pwsh")
    if not parser:
        for source in sources:
            yield record("script_call", source, None, "", ".", "pwsh", reason="pwsh_unavailable")
        return
    by_path = {str(paths.root / source): source for source in sources}
    result = subprocess.run(
        [parser, "-NoProfile", "-NonInteractive", "-Command", PS_PARSER],
        input=json.dumps(list(by_path)), capture_output=True, text=True,
        encoding="utf-8", check=True, timeout=120,
    )
    for text in result.stdout.splitlines():
        row = json.loads(text)
        raw = row["raw"]
        source = by_path[row["file"]]
        if (raw and SCRIPT_SUFFIX.search(raw)) or (row["command"] and row["computed"]):
            base = str(PurePosixPath(source).parent) if row["rooted"] else "."
            yield paths.edge("script_call", source, row["line"], raw, base, "pwsh",
                             path=row["path"], reason="computed" if row["computed"] else None)


GAN_FILES = re.compile(r"^\s*\[\s*gan\s*\.\s*files\s*\]\s*(?:#.*)?$")
TOML_KEY = re.compile(r"""^\s*(?:"(?:\\.|[^"\\])*"|'[^']*'|[\w-]+)\s*=""")


def config_edges(paths, source, content):
    try:
        table = tomllib.loads(content).get("gan", {})
    except tomllib.TOMLDecodeError:
        return
    files = table.get("files", {}) if isinstance(table, dict) else {}
    if not isinstance(files, dict):
        return
    lines = {}
    in_section = False
    for line, text in enumerate(content.splitlines(), 1):
        if text.lstrip().startswith("["):
            in_section = bool(GAN_FILES.match(text))
        key = TOML_KEY.match(text) if in_section else None
        if key:
            name = next(iter(tomllib.loads(key[0].lstrip() + "0")))
            lines.setdefault(name, line)
    base = str(PurePosixPath(source).parent)
    scaffold = source.startswith("harness/adapters/") and source.endswith("/adapter.toml")
    for raw, value in files.items():
        if isinstance(value, str):
            yield paths.edge("config_path", source, lines.get(raw), raw,
                             "staged_project" if scaffold else base, "toml",
                             reason="project_root_unavailable" if scaffold else None)


def extract(root, *, snapshot=True, escapes="outside_repo"):
    """Return sorted in-scope files, reference records and inventory diagnostics."""
    root = Path(os.path.normcase(Path(root).resolve(strict=True)))
    if snapshot is True:
        snapshot = current_symbols(root)
    stats = {"excluded_path_count": 0}
    files, links = inventory(root, stats)
    paths = Paths(root, files, escapes=escapes)
    exclusions = [
        {"pattern": pattern + ("/" if table is DIRECTORIES else ""), "reason": reason}
        for table in (DIRECTORIES, FILE_PATTERNS) for pattern, reason in table.items()
    ]
    exclusions.extend({"pattern": link, "reason": "escapes root" if
                       link_reason(root, root / link) == "escapes root" else "symlink or junction"}
                      for link in links)
    edges = list(import_edges(paths, snapshot)) if snapshot else []
    powershell = []
    for source in files:
        suffix = PurePosixPath(source).suffix.lower()
        if suffix in (".ps1", ".psm1"):
            powershell.append(source)
        elif suffix in (".md", ".cmd", ".bat", ".sh", ".toml"):
            content = (root / source).read_text(encoding="utf-8-sig", errors="replace")
            if suffix == ".md":
                edges.extend(markdown_edges(paths, source, content))
            elif suffix == ".toml":
                edges.extend(config_edges(paths, source, content))
            else:
                edges.extend(script_edges(paths, source, content, batch=suffix != ".sh"))
    edges.extend(powershell_edges(paths, powershell))
    edges = [edge for edge in edges if edge is not None]
    edges.sort(key=lambda edge: (edge["source"], edge["line"] or 0, edge["kind"], edge["raw"]))
    collisions = sorted(group for group in paths.folded.values() if len(group) > 1)
    return {"files": files, "edges": edges, "excluded": exclusions, "collisions": collisions, **stats}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="Exit 0 writes the report. Exit 2 indicates usage or extraction failure."
    )
    parser.add_argument("repo", help="allowed repository folder name")
    parser.add_argument("--report", required=True, type=Path, help="output JSON path")
    args = parser.parse_args(argv)
    try:
        root = symbol_map.repo_folder(args.repo)
        result = extract(root)
        args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                               encoding="utf-8")
    except SymbolIndexUnavailable as error:
        print(f"PART RESULT: STOPPED — symbol index unavailable: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
