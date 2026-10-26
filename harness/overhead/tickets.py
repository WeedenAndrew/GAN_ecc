#!/usr/bin/env python3
"""tickets.py — Lean-Agents: build the loop's agent commands from the winning tickets.

    python tickets.py command <tester|builder> "<baseline command>"   -> the lean command
    python tickets.py check   <tester|builder> "<cli --version output>" -> a warning, or nothing
    python tickets.py drop    <tester|builder> <cut> "<Andrew's reason>"  -> Andrew drops a cut
    python tickets.py restore <tester|builder> <cut> "<Andrew's reason>"  -> Andrew takes a drop back

rounds.sh calls both. A ticket (tickets.toml) names cuts from variants.toml; a
cut either adds flags right after the CLI's subcommand (`claude -p`, `codex
exec`) or replaces part of the command (`--effort medium` -> `--effort low`).
probe.py and search.py build their commands with the same functions, so the
loop runs exactly what the search measured.

Standard library only: rounds.sh runs this before anything else is imported.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
TICKETS = HERE / "tickets.toml"
VARIANTS = HERE / "variants.toml"
MARKERS = {"tester": " -p ", "builder": " exec "}      # where a cut's flags go, after the subcommand


def with_flags(base: str, role: str, extra: str) -> str:
    """The command with `extra` added after its subcommand."""
    if not extra:
        return base
    extra = extra.replace("{OVERHEAD}", HERE.as_posix())
    m = MARKERS[role]
    if m not in base:
        raise SystemExit(f"cannot place a {role} cut: the command has no '{m.strip()}' ({base[:80]}...)")
    return base.replace(m, f"{m}{extra} ", 1)


def apply(base: str, role: str, cuts: list[dict]) -> str:
    """The command with several cuts applied: each cut's `replace` ([old, new],
    which must be in the command: `--effort medium` -> `--effort low`, rather
    than a second --effort, so which one the CLI uses is not in doubt), then all
    their `extra` flags after the subcommand."""
    for c in cuts:
        if c.get("replace"):
            old, new = c["replace"]
            if old not in base:
                raise SystemExit(f"cut {c['name']}: the {role} command has no '{old}' to replace")
            base = base.replace(old, new, 1)
    return with_flags(base, role, " ".join(c["extra"] for c in cuts if c.get("extra")))


def variants(path: Path = VARIANTS) -> dict[tuple[str, str], dict]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return {(v["role"], v["name"]): v for v in data.get("variant", [])}


def load(path: Path = TICKETS) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def ticket_cuts(role: str, tickets: dict | None = None, vs: dict | None = None) -> list[dict]:
    t = (tickets if tickets is not None else load()).get(role)
    if not t:
        return []
    vs = vs if vs is not None else variants()
    missing = [n for n in t.get("cuts", []) if (role, n) not in vs]
    if missing:
        raise SystemExit(f"tickets.toml names {role} cuts that variants.toml does not have: {missing}")
    return [vs[(role, n)] for n in t.get("cuts", [])]


def command(role: str, base: str) -> str:
    return apply(base, role, ticket_cuts(role))


def version_of(text: str) -> str:
    m = re.search(r"\d+\.\d+\.\d+", text or "")
    return m.group(0) if m else ""


def check(role: str, version_text: str, tickets: dict | None = None) -> str:
    """'' when the ticket matches the installed CLI; else what to say."""
    t = (tickets if tickets is not None else load()).get(role)
    if not t:
        return ""
    have = version_of(version_text)
    if not have:
        return (f"{role}: could not read the installed {t.get('cli', role)} version, so the ticket "
                f"(found on {t.get('version')}) is used unchecked")
    if have != t.get("version"):
        spec = (t.get("specs") or ["<spec>"])[0]
        return (f"{role}: the ticket was found on {t.get('cli')} {t.get('version')}, and {have} is installed. "
                f"It is still used; a flag that no longer exists makes the CLI fail at once, and then "
                f"GAN_LEAN=0 runs the plain baseline. To check it again (harness/overhead/README.md):\n"
                f"  harness/overhead/search.sh harness/specs/{spec} --known-tests <file> --known-impl <file> "
                f"--only {role} --start {','.join(t.get('cuts', []))} --warmup 1 --write-ticket")
    return ""


def _toml_value(v) -> str:
    if isinstance(v, dict):             # an inline table, on one line (TOML 1.0)
        return "{ " + ", ".join(f"{_toml_value(k)} = {_toml_value(x)}" for k, x in v.items()) + " }"
    if isinstance(v, list):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def shared(passed: dict[str, list[list[str]]], dropped=()) -> list[str]:
    """The ticket: the biggest set of cuts that EVERY spec's search judged as a
    whole and kept. Cuts interact (on iaa-margin the four-cut set missed two
    bugs that the same four plus boundary-tests caught), so a set made of cuts
    each spec kept separately proves nothing. A set holding a cut Andrew
    dropped never counts. [] when no set passed every spec: the plain baseline."""
    specs = list(passed)
    if not specs:
        return []
    def same(a, b):
        return sorted(a) == sorted(b)
    for cand in sorted(passed[specs[-1]], key=len, reverse=True):
        if set(cand) & set(dropped):
            continue
        if all(any(same(cand, p) for p in passed[s]) for s in specs[:-1]):
            return list(cand)
    return []


def pending_for(passed: dict[str, list[list[str]]], dropped=(), prefer: str = "") -> str:
    """When a spec passed a set (without dropped cuts) bigger than the ticket
    that another spec has not judged: the search that would settle it. On a
    tie, the `prefer` spec's set (the one just searched) is named."""
    cuts = shared(passed, dropped)
    best = None
    for spec in sorted(passed, key=lambda s: s != prefer):
        sets = passed[spec]
        for st in sets:
            if set(st) & set(dropped) or len(st) <= len(cuts):
                continue
            others = [o for o in passed if o != spec and not any(sorted(st) == sorted(p) for p in passed[o])]
            if others and (best is None or len(st) > len(best[1])):
                best = (spec, st, others)
    if not best:
        return ""
    spec, st, others = best
    return (f"{spec} kept {'+'.join(st)}, which {', '.join(others)} has not judged as a whole: "
            f"search {others[0]} with --start {','.join(st)}")


def drop(role: str, name: str, why: str, path: Path = TICKETS) -> dict:
    """Andrew drops a cut: it is never searched again and no ticket holding it
    is chosen. Recorded with his reason; the ticket is recomputed from the sets
    the specs already passed."""
    if not any(r == role and v["name"] == name for (r, _), v in variants().items()):
        raise SystemExit(f"{role} has no cut named {name!r} in variants.toml")
    data = load(path)
    e = dict(data.get(role) or {})
    d = dict(e.get("dropped") or {})
    d[name] = why
    e["dropped"] = d
    passed = {k: [list(x) for x in v] for k, v in (e.get("passed") or {}).items()}
    e["cuts"] = shared(passed, d)
    e.pop("pending", None)
    pend = pending_for(passed, d)
    if pend:
        e["pending"] = pend
    data[role] = e
    _save(data, path)
    return e


def write(role: str, found_cuts: list[str], version: str, spec: str, evidence: str, why: str,
          path: Path = TICKETS, kept_sets: list[list[str]] | None = None) -> dict:
    """A finished search on `spec` updates one role's ticket. Recorded per spec:
    its winning cuts (per_spec) and every set it judged and kept (passed). The
    ticket is the biggest set every spec passed as a whole; `pending` says what
    to run when a spec has not judged the newest winner. Searching a spec again
    adds to its record."""
    data = load(path)
    old = data.get(role) or {}
    per = dict(old.get("per_spec") or {})
    whys = dict(old.get("why_per_spec") or {})
    passed = {k: [list(x) for x in v] for k, v in (old.get("passed") or {}).items()}
    per[spec] = list(found_cuts)
    whys[spec] = why
    mine = passed.setdefault(spec, [])
    for st in (kept_sets or []) + ([list(found_cuts)] if found_cuts else []):
        if not any(sorted(st) == sorted(x) for x in mine):
            mine.append(list(st))
    dropped = dict(old.get("dropped") or {})
    cuts = shared(passed, dropped)
    entry = {"cli": old.get("cli", "claude" if role == "tester" else "codex"),
             "version": version or old.get("version", ""), "cuts": cuts,
             "found": dt.date.today().isoformat(), "specs": list(per),
             "evidence": old.get("evidence", []) + [evidence], "per_spec": per, "passed": passed,
             "why_per_spec": whys}
    if dropped:
        entry["dropped"] = dropped
    pend = pending_for(passed, dropped, prefer=spec)
    if pend:
        entry["pending"] = pend
    data[role] = entry
    _save(data, path)
    return data[role]


def _save(data: dict, path: Path) -> None:
    """Rewrite tickets.toml, keeping its header comments."""
    head = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("["):
                break
            head.append(line)
    out = "\n".join(head).rstrip() + "\n"
    for r in ("tester", "builder"):
        if r in data:
            out += f"\n[{r}]\n" + "".join(f"{k} = {_toml_value(v)}\n" for k, v in data[r].items())
    path.write_text(out, encoding="utf-8", newline="\n")


def restore(role: str, name: str, why: str, path: Path = TICKETS) -> dict:
    """Andrew takes back a drop: the cut may be searched and chosen again. The
    drop and the restore both stay on record (`restored`); the ticket is
    recomputed from the sets the specs already passed."""
    data = load(path)
    e = dict(data.get(role) or {})
    d = dict(e.get("dropped") or {})
    if name not in d:
        raise SystemExit(f"{role}: {name!r} is not dropped (dropped: {sorted(d) or 'none'})")
    r = dict(e.get("restored") or {})
    r[name] = f"dropped: {d.pop(name)} | restored: {why}"
    if d:
        e["dropped"] = d
    else:
        e.pop("dropped", None)
    e["restored"] = r
    passed = {k: [list(x) for x in v] for k, v in (e.get("passed") or {}).items()}
    e["cuts"] = shared(passed, d)
    e.pop("pending", None)
    pend = pending_for(passed, d)
    if pend:
        e["pending"] = pend
    data[role] = e
    _save(data, path)
    return e


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[0] in ("drop", "restore") and argv[1] in MARKERS:
        e = (drop if argv[0] == "drop" else restore)(argv[1], argv[2], argv[3])
        done = "dropped" if argv[0] == "drop" else "restored"
        print(f"{argv[1]}: {argv[2]} {done}. ticket = {' + '.join(e['cuts']) or '(no cut: the plain baseline)'}")
        if e.get("pending"):
            print(f"pending: {e['pending']}")
        return 0
    if len(argv) != 3 or argv[0] not in ("command", "check") or argv[1] not in MARKERS:
        print(__doc__, file=sys.stderr)
        return 2
    what, role, arg = argv
    if what == "command":
        print(command(role, arg))
    else:
        msg = check(role, arg)
        if msg:
            print(f"   WARNING (Lean-Agents) {msg}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
