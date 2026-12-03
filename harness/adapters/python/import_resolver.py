"""Resolve local Python import edges in the invocation that owns each file."""
import _imp
import ast
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import PurePosixPath
import sys

# Andrew 2026-12-03 (Overseer chat): "2" and "a". The import gap requires the
# launch order in research/runs/fail-fs_links_extract_1203-1-20261203-033303/map.md.
from .index import module_name
from .profile_inputs import words

STDLIB = None
BRANCHES = (ast.If, ast.Try, ast.TryStar, ast.ExceptHandler)


@dataclass(frozen=True)
class Profile:
    kind: str
    roots: tuple

    @property
    def label(self):
        return self.kind + ":" + ",".join(root if root is not None else "<stdlib>" for root in self.roots)

    def with_paths(self, updates, line):
        roots = self.roots
        for position, order, paths in updates:
            if position >= line:
                break
            paths = tuple(paths)
            roots = paths + roots if order == "prepend" else roots + paths
        return Profile(self.kind, tuple(dict.fromkeys(roots)))


def imports(node, conditional=False):
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        for alias in node.names:
            yield node, alias, conditional
    for child in ast.iter_child_nodes(node):
        yield from imports(child, conditional or isinstance(node, BRANCHES))


class Resolver:
    def __init__(self, index, inventory, files):
        self.index = index
        self.inventory = inventory
        self.files = files
        self.roots = set(index.trees)
        self.directories = {parent.as_posix() for name in self.roots for parent in PurePosixPath(name).parents}
        self.statements = {file: tuple(imports(tree)) for file, tree in index.trees.items()}
        self.profiles = defaultdict(set)
        self.find = lru_cache(maxsize=None)(self.find)

    def find(self, parts, roots):
        """Follow one package component at a time, honoring namespace portions."""
        loaded = []
        top = parts[0]
        if top in sys.builtin_module_names or _imp.is_frozen(top):
            return loaded, "standard_library"
        for depth, part in enumerate(parts, 1):
            if not part.isidentifier():
                return (), "invalid_module"
            portions = []
            for root in roots:
                if root is STDLIB:
                    if top in sys.stdlib_module_names:
                        return (), "standard_library"
                    continue
                base = (PurePosixPath(root) / part).as_posix()
                initializer = base + "/__init__.py"
                module = base + ".py"
                if initializer in self.roots:
                    loaded.append((parts[:depth], initializer))
                    roots = (base,)
                    break
                if module in self.roots:
                    loaded.append((parts[:depth], module))
                    if depth == len(parts):
                        return tuple(loaded), None
                    return tuple(loaded), "parent_is_not_package"
                if base in self.directories:
                    portions.append(base)
            else:
                if not portions:
                    return tuple(loaded), "external_or_unavailable"
                if depth == len(parts):
                    return tuple(loaded), "namespace_without_file"
                roots = tuple(portions)
        return tuple(loaded), None

    def target(self, package, node, alias, profile):
        if isinstance(node, ast.Import):
            parts = tuple(alias.name.split("."))
        else:
            parts = tuple(node.module.split(".")) if node.module else ()
            if node.level:
                if node.level > len(package):
                    return None, (), "relative_without_package"
                parts = package[:len(package) - node.level + 1] + parts
        if not parts:
            return None, (), "relative_without_package"
        chain, reason = self.find(parts, profile.roots)
        if reason is None:
            file = chain[-1][1]
            binding = self.index.bindings[file, ""]
            member = (file, alias.name)
            if isinstance(node, ast.ImportFrom) and alias.name != "*":
                if binding.get(alias.name) == ("decl", member):
                    return member, chain, None
                if alias.name not in binding and file.endswith("/__init__.py"):
                    child, missing = self.find(parts + (alias.name,), profile.roots)
                    if missing is None:
                        return (child[-1][1], None), child, None
                    if not node.module and missing == "namespace_without_file":
                        return None, chain, missing
            return (file, None), chain, None
        if reason == "namespace_without_file" and isinstance(node, ast.ImportFrom) and alias.name != "*":
            child_parts = parts + (alias.name,)
            child, missing = self.find(child_parts, profile.roots)
            if missing is None:
                return (child[-1][1], None), child, None
        return None, chain, reason

    def package_entries(self, file):
        path = PurePosixPath(file)
        base = path.parent
        while (base / "__init__.py").as_posix() in self.roots and base != PurePosixPath("."):
            base = base.parent
        if base != path.parent or path.name == "__init__.py" and base != PurePosixPath("."):
            module = path.relative_to(base).with_suffix("").parts
            if path.name == "__init__.py":
                module = module[:-1]
            if all(part.isidentifier() for part in module):
                kind = "module" if self.inventory.has_manifest else "fallback"
                yield Profile(kind, (base.as_posix(), STDLIB)), module

    def pytest_entries(self, file):
        if not self.inventory.is_test(file):
            return
        path = PurePosixPath(file)
        for suite in self.inventory.suites:
            cwd = suite["cwd"]
            config, options = self.inventory.options(file, cwd)
            selectors = suite.get("paths") or tuple((config / item).as_posix()
                                                    for item in words(options, "testpaths")) or (cwd,)
            if not any(path == PurePosixPath(selector) or path.is_relative_to(selector) for selector in selectors):
                continue
            args = list(words(options, "addopts")) + suite.get("args", [])
            mode = "prepend"
            for i, arg in enumerate(args):
                if arg.startswith("--import-mode="):
                    mode = arg.split("=", 1)[1]
                elif arg == "--import-mode" and i + 1 < len(args):
                    mode = args[i + 1]
            if mode not in {"append", "prepend", "importlib"}:
                raise ValueError("unknown pytest import mode: " + mode)
            packaged = next(self.package_entries(file), None)
            base, module = (packaged[0].roots[0], packaged[1]) if packaged else (
                path.parent.as_posix(), (path.stem,))
            configured = tuple((config / item).as_posix() for item in words(options, "pythonpath"))
            roots = (*configured, cwd, *suite.get("pythonpath", []), STDLIB)
            if mode != "importlib":
                # pytest only inserts a prepend root if it is not already first,
                # and append adds a root only if it is absent.
                roots = (base, *roots) if mode == "prepend" else (*roots, base)
            kind = "pytest" if self.inventory.has_manifest else "fallback"
            profile = Profile(kind, tuple(dict.fromkeys(roots)))
            for parent in reversed(path.parents):
                conftest = (parent / "conftest.py").as_posix()
                if conftest != file and conftest in self.files:
                    profile = profile.with_paths(self.files[conftest]["path_updates"], float("inf"))
            yield profile, module

    def entries(self):
        for launch in self.inventory.launches:
            for script in launch.get("scripts", ()):
                if script in self.roots:
                    roots = (PurePosixPath(script).parent.as_posix(), *launch.get("pythonpath", []), STDLIB)
                    yield script, Profile("script", tuple(dict.fromkeys(roots))), ()
            if "module" in launch:
                module = tuple(launch["module"].split("."))
                roots = (launch["cwd"], *launch.get("pythonpath", []), STDLIB)
                profile = Profile("module", tuple(dict.fromkeys(roots)))
                files, reason = self.find(module, profile.roots)
                if reason is None:
                    yield from ((file, profile, spelling) for spelling, file in files)
                    if files[-1][1].endswith("/__init__.py"):
                        main = (PurePosixPath(files[-1][1]).parent / "__main__.py").as_posix()
                        if main in self.files:
                            yield main, profile, module + ("__main__",)
        for file in sorted(self.files):
            entries = self.pytest_entries(file) if self.inventory.is_test(file) else self.package_entries(file)
            yield from ((file, profile, module) for profile, module in entries)

    def outcomes(self, file, profile, module):
        package = module if file.endswith("/__init__.py") else module[:-1]
        updates = self.files[file]["path_updates"]
        for node, alias, conditional in self.statements[file]:
            active = profile.with_paths(updates, node.lineno)
            target, chain, reason = self.target(package, node, alias, active)
            yield node, alias, conditional, target, chain, reason, active

    def resolve(self):
        queue = deque(self.entries())
        while queue:
            file, profile, module = queue.popleft()
            if (profile, module) in self.profiles[file]:
                continue
            self.profiles[file].add((profile, module))
            for _, _, _, _, chain, _, active in self.outcomes(file, profile, module):
                queue.extend((child, active, spelling) for spelling, child in chain if child != file)
        for file in self.files:
            contexts = self.profiles[file]
            if not contexts:
                path = PurePosixPath(file)
                base = "src" if path.parts[0] == "src" else "."
                module = tuple((module_name(file) or "").split(".")) if module_name(file) else ()
                contexts = {(Profile("fallback", tuple(dict.fromkeys((path.parent.as_posix(), base, STDLIB)))), module)}
            outcomes = zip(*(self.outcomes(file, profile, module) for profile, module in
                             sorted(contexts, key=lambda item: (item[0].label, item[1]))))
            for group in outcomes:
                node, alias, conditional = group[0][:3]
                candidates = defaultdict(set)
                missing = defaultdict(set)
                profiles = set()
                for _, _, _, target, _, reason, profile in group:
                    profiles.add(profile.label)
                    if target is None:
                        missing[reason].add(profile.label)
                    else:
                        candidates[target].add(profile.label)
                status = "unknown" if not candidates else (
                    "resolved" if len(candidates) == 1 and not missing else "ambiguous")
                scope = self.index.scopes[id(node)]
                edge = {"kind": "import", "source": {"file": file, "name": scope[1]},
                        "target": "unknown", "status": status, "conditional": conditional,
                        "profiles": sorted(profiles), "line": node.lineno, "name": alias.name,
                        "module": "." * getattr(node, "level", 0) + (getattr(node, "module", "") or "")}
                if status == "resolved":
                    edge["target"] = self.ref(next(iter(candidates)))
                if status == "ambiguous":
                    edge["candidates"] = [{"target": self.ref(key), "profiles": sorted(labels)}
                                          for key, labels in sorted(candidates.items(), key=lambda item: (
                                              item[0][0], item[0][1] or ""))]
                if missing:
                    edge["unresolved"] = [{"reason": reason, "profiles": sorted(labels)}
                                          for reason, labels in sorted(missing.items())]
                self.files[file]["edges"].append(edge)

    @staticmethod
    def ref(key):
        file, member = key
        return {"file": file, **({"name": member} if member is not None else {})}
