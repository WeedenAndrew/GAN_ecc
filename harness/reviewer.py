#!/usr/bin/env python3
"""reviewer.py — the reviewer's one job in the round loop (rounds.py calls it).

Once per round, after the round's verdict is recorded and before the sign-off,
the reviewer is shown what happened and may propose a change to which model
and effort each role uses. It never changes anything itself.

  what it is shown   the run's rounds so far as counts, names and kinds (how many
                     tests passed, which failed and how), this round's verdict,
                     the models and efforts the tester and the builder ran with,
                     and the pins in harness/models.sh. Never a test's source,
                     never the code, never the spec.
  what it may write  one file, in the empty folder it runs in:
                     review/<spec>/models.proposed.sh, one line per change:

                         TESTER_EFFORT=high   # why: three behaviour failures on the merge rule

                     Keys are the ones models.sh defines; an effort must be one
                     of EFFORTS. Writing no file means "keep the settings".
  what happens next  the loop reads that folder. Any other file in it, or a
                     proposal that is not in this form, is refused and recorded,
                     and the round goes on. A proposal in the right form is
                     copied to <GAN_ecc>/review/<spec>/models.proposed.sh (or
                     under $GAN_REVIEW_DIR) and recorded as keys and values.

The loop never applies a proposal. harness/models-apply.sh is the only way one
takes effect: it checks every line again, shows the change, and asks Andrew.
The rules here (keys, efforts, the line's form) are models-apply.sh's own.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
MODELS = HERE / "models.sh"
PROPOSAL = "models.proposed.sh"
MODEL_KEYS = ("BUILDER_MODEL", "TESTER_MODEL", "REVIEWER_MODEL")
EFFORT_KEYS = ("BUILDER_EFFORT", "TESTER_EFFORT", "REVIEWER_EFFORT")
EFFORTS = ("auto", "none", "minimal", "low", "medium", "high", "xhigh", "max")
LINE = re.compile(r"^([A-Z_]+)=([A-Za-z0-9._-]+)[ \t]*#[ \t]*why:[ \t]*(\S.*)$")
PIN = re.compile(r'^([A-Z_]+)="\$\{\1:-([^}]*)\}"[ \t]*$', re.M)
MAX_BYTES = 8000
# How scope should move the settings: models.sh's own table, given to the reviewer.
GUIDE = """How scope should move the settings, cheapest first:
  small, pure, well-specified spec, clean verdict   keep, or lower effort
  repeated BEHAVIOUR failures on one rule           raise that side's effort
  repeated CONTRACT failures                        fix the spec, not the model (propose nothing)
  large or multi-module spec, effort already high   then raise the tier
A tier change needs evidence from a recorded round, not a hunch."""


def review_root() -> Path:
    return Path(os.environ.get("GAN_REVIEW_DIR") or GAN / "review")


def pins(models: Path = MODELS) -> dict[str, str]:
    """The pins in models.sh, read as text (never sourced): KEY -> its default value."""
    try:
        found = dict(PIN.findall(models.read_text(encoding="utf-8")))
    except OSError:
        return {}
    return {k: found[k] for k in MODEL_KEYS + EFFORT_KEYS if k in found}


def models_hash(models: Path = MODELS) -> str:
    try:
        return hashlib.sha256(models.read_bytes()).hexdigest()
    except OSError:
        return ""


def used(environ: dict | None = None) -> dict[str, str]:
    """The model and effort the tester and the builder ran with, read from their commands."""
    env = os.environ if environ is None else environ
    out = {}
    for role, var in (("TESTER", "GAN_TESTER_CMD"), ("BUILDER", "GAN_BUILDER_CMD")):
        cmd = env.get(var, "")
        model = re.search(r"(?:--model|(?<![\w-])-m)\s+([A-Za-z0-9._-]+)", cmd)
        effort = re.search(r"(?:--effort\s+|model_reasoning_effort=)([A-Za-z]+)", cmd)
        out[f"{role}_MODEL"] = model.group(1) if model else "not named in its command"
        out[f"{role}_EFFORT"] = effort.group(1) if effort else "not named in its command"
    return out


def rounds_for_reviewer(history: list[dict]) -> list[dict]:
    """Each round as the reviewer may see it: counts, names and kinds. Nothing else of the record."""
    return [{"round": h.get("round"), "passed": h.get("passed"), "total": h.get("total"),
             "failing": h.get("failing", {}), "ifc_blocked": bool(h.get("ifc_blocked"))} for h in history]


def prompt(spec_name: str, rnd: int, verdict: str, reason: str, history: list[dict],
           pinned: dict[str, str], ran_with: dict[str, str]) -> str:
    target = f"review/{spec_name}/{PROPOSAL}"
    show = lambda d: "\n".join(f"  {k}={v}" for k, v in d.items()) or "  (none found)"  # noqa: E731
    return "\n".join([
        "You are the reviewer of a test-and-build loop. A round has just been graded and its verdict recorded.",
        "You decide one thing: whether the model or the effort of a role should change for later rounds.",
        "You are shown counts, names and kinds only. You are not shown, and must not ask for, any test or code.",
        "",
        f"--- Round {rnd} ---",
        f"Spec: {spec_name}",
        f"Verdict after this round: {verdict}" + (f" ({reason})" if reason else ""),
        "The rounds so far (passed/total, and the failing checks by kind):",
        json.dumps(rounds_for_reviewer(history), indent=2),
        "",
        "The tester and the builder ran with:",
        show(ran_with),
        "The pins in harness/models.sh (what a later run starts from):",
        show(pinned),
        "",
        GUIDE,
        "",
        "Your one output. If a setting should change, write exactly one file, in the folder you are in:",
        f"  `{target}`",
        "with one line per change, in exactly this form:",
        "  TESTER_EFFORT=high   # why: three behaviour failures on the merge rule",
        f"Keys: {', '.join(MODEL_KEYS + EFFORT_KEYS)}. An effort is one of: {', '.join(EFFORTS)} (auto: REVIEWER_EFFORT only).",
        "Every line needs its `# why:` with a reason taken from the rounds above.",
        "If nothing should change, write no file. Write no other file, and change no other file.",
        "Nothing you write is applied by the loop: a person reads your proposal and applies it, or not.",
    ])


def collect(box: Path, spec_name: str) -> tuple[str | None, str | None]:
    """What the reviewer left in its folder -> (the proposal's text or None, why it is refused or None)."""
    target = f"review/{spec_name}/{PROPOSAL}"
    files = sorted(p.relative_to(box).as_posix() for p in box.rglob("*") if p.is_file() or p.is_symlink())
    other = [f for f in files if f != target]
    if other:
        shown = ", ".join(f[:80] for f in other[:5]) + (f" and {len(other) - 5} more" if len(other) > 5 else "")
        return None, (f"it wrote {len(other)} file(s) other than {target}: {shown}. "
                      "Its one output is that file; nothing was kept")
    if target not in files:
        return None, None
    path = box / target
    if path.is_symlink():
        return None, f"{target} is a link, not a file"
    data = path.read_bytes()
    if len(data) > MAX_BYTES:
        return None, f"{target} is {len(data)} bytes; a proposal is a few lines (at most {MAX_BYTES} bytes)"
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, f"{target} is not plain text (UTF-8)"


def parse(text: str) -> tuple[list[dict], str | None]:
    """A proposal's text -> ([{key, value, why}], why it is refused or None). The same rules as
    models-apply.sh: a known key, a value of plain characters, an effort from the fixed set, a reason.
    The refusal never quotes the line: only its number and what is wrong with it."""
    lines: list[dict] = []
    if text.startswith(chr(0xFEFF)):          # a byte-order mark at the start is not part of the proposal
        text = text[1:]
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if any(ord(c) < 32 and c != "\t" for c in line) or any(0x7f <= ord(c) < 0xa0 for c in line):
            return [], f"line {n} holds control characters"
        m = LINE.match(line)
        if not m:
            return [], f"line {n} is not in the form KEY=value   # why: <reason>"
        key, value, why = m.group(1), m.group(2), m.group(3).strip()
        if key in EFFORT_KEYS:
            if value not in EFFORTS:
                return [], f"line {n}: the value for {key} is not an effort ({', '.join(EFFORTS)})"
            if value == "auto" and key != "REVIEWER_EFFORT":
                return [], f"line {n}: auto is for REVIEWER_EFFORT only"
        elif key not in MODEL_KEYS:
            return [], (f"line {n}: its key is not a setting models.sh defines "
                        f"({', '.join(MODEL_KEYS + EFFORT_KEYS)})")
        if any(l["key"] == key for l in lines):
            return [], f"line {n}: {key} is proposed twice"
        lines.append({"key": key, "value": value, "why": why})
    if not lines:
        return [], "the proposal file changes nothing (to keep the settings, write no file)"
    return lines, None


def file_text(lines: list[dict], spec_name: str, rnd: int, run_id: str) -> str:
    """The proposal as it is kept: a header (models-apply.sh skips comment lines), then one line per change."""
    head = [f"# Proposed by the reviewer after round {rnd} of run {run_id} on spec `{spec_name}`.",
            "# Nothing here is applied until a person runs:  harness/models-apply.sh <this file>",
            "# (it checks every line, shows the change, and asks)."]
    return "\n".join(head + [f"{l['key']}={l['value']}   # why: {l['why']}" for l in lines]) + "\n"


def keep(lines: list[dict], spec_name: str, rnd: int, run_id: str) -> Path:
    """Write the checked proposal to review/<spec>/models.proposed.sh. -> the file."""
    dest = review_root() / spec_name / PROPOSAL
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        f.write(file_text(lines, spec_name, rnd, run_id))
    return dest


def line(record: dict) -> str:
    """One plain line about a round's review, for the sign-off."""
    if record.get("refused"):
        return f"reviewer: refused ({record['refused']})"
    if record.get("proposal"):
        changes = ", ".join(f"{p['key']}={p['value']}" for p in record["proposal"])
        return f"reviewer: proposes {changes}. Not applied; to apply: harness/models-apply.sh {record.get('file')}"
    return "reviewer: no change proposed"
