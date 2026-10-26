"""Lean-Agents boxes 1-3: the loop builds its agent commands from the tickets,
flags a stale ticket, and a finished search writes the ticket.

    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/overhead/test-probe.sh   (runs this file too)
"""
from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
sys.path[:0] = [str(HERE), str(HARNESS)]
import tickets  # noqa: E402

TESTER = ("claude -p --model claude-sonnet-5-5 --effort medium --output-format json --strict-mcp-config "
          "--disallowedTools Read Write Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task")
BUILDER = ("/c/npm/codex exec -m gpt-6.1-sol -c model_reasoning_effort=medium --sandbox read-only "
           "--skip-git-repo-check --ephemeral --json -")


def marks(role: str, names: list[str]) -> list[str]:
    """For each cut, the word that shows it is in a command: its first flag,
    or for a replace cut the replacement."""
    vs = tickets.variants()
    out = []
    for n in names:
        v = vs[(role, n)]
        if v.get("replace"):
            out.append(v["replace"][1])
        else:   # its first word that is not a bare `-c`, which the baseline has too
            words = shlex.split(v["extra"].replace("{OVERHEAD}", HERE.as_posix()))
            out.append(next(w for w in words if w != "-c"))
    return out


def test_the_real_tickets_name_real_cuts_and_build_the_commands_the_search_measured():
    data = tickets.load()
    base = {"tester": TESTER, "builder": BUILDER}
    for role in ("tester", "builder"):
        cmd = tickets.command(role, base[role])
        words = shlex.split(cmd)
        assert words[:2] == (["claude", "-p"] if role == "tester" else ["/c/npm/codex", "exec"]), words
        assert words[-1] == ("Task" if role == "tester" else "-"), words
        for n, m in zip(data[role]["cuts"], marks(role, data[role]["cuts"])):
            assert m in cmd, f"{role} ticket cut {n} ({m}) is not in the command"
        others = [v["name"] for (r, _), v in tickets.variants().items()
                  if r == role and v["name"] not in data[role]["cuts"] and "together" not in v.get("source", "")
                  and v["name"] != "all-three-lean"]
        for n, m in zip(others, marks(role, others)):
            if all(m != t for t in marks(role, data[role]["cuts"])):
                assert m not in words, f"{role}: {n} ({m}) is not in the ticket but is in the command"
        for w in words:
            if w.startswith("model_instructions_file="):
                assert Path(w.split("=", 1)[1].strip('"')).is_file(), w
        for ev in data[role]["evidence"]:
            assert (HARNESS.parent / ev).is_dir(), f"{role} ticket evidence missing: {ev}"


def test_a_ticket_found_on_another_cli_version_is_flagged_with_the_search_command():
    data = tickets.load()
    assert tickets.check("tester", f"{data['tester']['version']} (Claude Code)", data) == ""
    msg = tickets.check("tester", "9.9.9 (Claude Code)", data)
    assert "9.9.9" in msg and data["tester"]["version"] in msg and "search.sh" in msg and "GAN_LEAN=0" in msg, msg
    assert "--start " + ",".join(data["tester"]["cuts"]) in msg, msg
    assert "could not read" in tickets.check("builder", "", data)


def test_the_ticket_is_the_biggest_set_every_spec_passed_as_a_whole(tmp_path):
    path = tmp_path / "tickets.toml"
    path.write_text("# a header that must survive\n", encoding="utf-8")
    e = tickets.write("tester", ["a", "b", "c"], "2.1.309", "spec-one", "harness/evidence/one", "first", path=path,
                      kept_sets=[["a"], ["a", "b"], ["a", "b", "c"]])
    assert e["cuts"] == ["a", "b", "c"] and e["specs"] == ["spec-one"] and "pending" not in e, e
    # spec-two kept b, b+c, b+c+d. It never judged a+b+c, and the cuts each spec kept
    # separately ({b, c}) were never judged together on spec-one: only plain baseline is proven.
    e = tickets.write("tester", ["b", "c", "d"], "2.1.310", "spec-two", "harness/evidence/two", "second", path=path,
                      kept_sets=[["b"], ["b", "c"], ["b", "c", "d"]])
    assert e["cuts"] == [], "no set passed both specs as a whole, so the ticket is the plain baseline"
    assert "search spec-one with --start b,c,d" in e["pending"], e
    assert e["specs"] == ["spec-one", "spec-two"] and e["evidence"] == ["harness/evidence/one", "harness/evidence/two"]
    assert e["version"] == "2.1.310"
    # spec-one is searched again from spec-two's winner and keeps it: that set now passed both
    e = tickets.write("tester", ["b", "c", "d"], "2.1.310", "spec-one", "harness/evidence/three", "again", path=path,
                      kept_sets=[["b", "c", "d"]])
    assert sorted(e["cuts"]) == ["b", "c", "d"] and "pending" not in e, e
    assert e["per_spec"] == {"spec-one": ["b", "c", "d"], "spec-two": ["b", "c", "d"]}, e["per_spec"]
    assert e["passed"]["spec-one"] == [["a"], ["a", "b"], ["a", "b", "c"], ["b", "c", "d"]], "a spec's record is added to"
    assert e["why_per_spec"] == {"spec-one": "again", "spec-two": "second"}, e["why_per_spec"]
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# a header that must survive")
    loaded = tomllib.loads(text)["tester"]
    assert sorted(loaded["cuts"]) == ["b", "c", "d"] and loaded["passed"]["spec-two"][1] == ["b", "c"], loaded
    # a smaller set both passed wins when the biggest is not shared
    assert tickets.shared({"p": [["s"], ["s", "x"]], "i": [["s", "x", "b"], ["s"]]}) == ["s"]
    # the real file: its ticket is a set every spec passed as a whole
    real = tickets.load()
    for role in ("tester", "builder"):
        assert real[role]["cuts"] == tickets.shared(real[role]["passed"], real[role].get("dropped") or {}), role


def test_a_cut_andrew_drops_leaves_every_ticket_that_holds_it(tmp_path):
    path = tmp_path / "tickets.toml"
    path.write_text("# header\n", encoding="utf-8")
    full = ["safe-mode", "no-slash-commands", "short-system-prompt", "boundary-tests", "effort-low"]
    four = full[:4]
    tickets.write("tester", full, "2.1.309", "spec-one", "harness/evidence/one", "first", path=path,
                  kept_sets=[["no-slash-commands"], full])
    e = tickets.write("tester", full, "2.1.309", "spec-two", "harness/evidence/two", "second", path=path,
                      kept_sets=[four, full])
    assert sorted(e["cuts"]) == sorted(full), e
    e = tickets.drop("tester", "effort-low", "Andrew, drill", path=path)
    assert e["cuts"] == [], "spec-one never judged the four cuts without effort-low as a whole"
    assert e["dropped"] == {"effort-low": "Andrew, drill"}
    assert "search spec-one with --start " + ",".join(four) in e["pending"], e
    # a search of spec-one that keeps the four makes them the ticket; the drop stays
    e = tickets.write("tester", four, "2.1.309", "spec-one", "harness/evidence/three", "third", path=path,
                      kept_sets=[four])
    assert sorted(e["cuts"]) == sorted(four) and "pending" not in e and "effort-low" in e["dropped"], e
    assert tomllib.loads(path.read_text(encoding="utf-8"))["tester"]["dropped"] == {"effort-low": "Andrew, drill"}
    # Andrew takes the drop back: both specs passed the full set, so it is the ticket again
    e = tickets.restore("tester", "effort-low", "Andrew, drill: undo", path=path)
    assert sorted(e["cuts"]) == sorted(full) and "dropped" not in e, e
    assert e["restored"] == {"effort-low": "dropped: Andrew, drill | restored: Andrew, drill: undo"}, e
    try:
        tickets.restore("tester", "effort-low", "again", path=path)
        raise AssertionError("restoring a cut that is not dropped must be refused")
    except SystemExit as ex:
        assert "not dropped" in str(ex)
    try:
        tickets.drop("tester", "no-such-cut", "x", path=path)
        raise AssertionError("an unknown cut must be refused")
    except SystemExit as ex:
        assert "no-such-cut" in str(ex)


def _rounds_sh(tmp_path, **env):
    """rounds.sh --print-agents, with fake `claude` and `codex` that only print a version."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    (bin_ / "claude").write_text(f'#!/usr/bin/env bash\necho "{env.pop("CLAUDE_V", "2.1.309")} (Claude Code)"\n')
    (bin_ / "codex").write_text(f'#!/usr/bin/env bash\necho "codex-cli {env.pop("CODEX_V", "0.164.0")}"\n')
    for f in bin_.iterdir():
        f.chmod(0o755)
    script = (f'export PATH="$(cd "{bin_.as_posix()}" 2>/dev/null && pwd || echo "{bin_.as_posix()}"):$PATH"; '
              f'export CODEX_BIN="$(command -v codex)"; exec "{(HARNESS / "rounds.sh").as_posix()}" --print-agents')
    for k in ("GAN_TESTER_CMD", "GAN_BUILDER_CMD", "GAN_LEAN", "GAN_TESTER_VERSION", "GAN_BUILDER_VERSION"):
        env.setdefault(k, None)
    full = {k: v for k, v in os.environ.items() if k not in env}
    full.update({k: v for k, v in env.items() if v is not None})
    p = subprocess.run([os.environ.get("GAN_BASH", "bash"), "-c", script], capture_output=True, text=True,
                       env=full, timeout=120)
    lines = dict(l.split(": ", 1) for l in p.stdout.splitlines() if l.startswith(("tester:", "builder:")))
    return p, {k: v.strip() for k, v in lines.items()}


def test_rounds_sh_runs_the_tickets_by_default_the_baseline_with_gan_lean_0_and_leaves_given_commands_alone(tmp_path):
    p, c = _rounds_sh(tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr
    data = tickets.load()
    tm, bm = marks("tester", data["tester"]["cuts"]), marks("builder", data["builder"]["cuts"])
    assert "agents: lean" in p.stdout and all(m in c["tester"] for m in tm), (tm, c)
    assert all(m in c["builder"] for m in bm) and "WARNING" not in p.stderr, (bm, c, p.stderr)
    p, c = _rounds_sh(tmp_path, GAN_LEAN="0")
    assert "plain baseline" in p.stdout and "--effort medium" in c["tester"], c
    assert not any(m in c["tester"] for m in tm if m != "--effort medium"), c
    assert not any(m in c["builder"] for m in bm), c
    p, c = _rounds_sh(tmp_path, GAN_TESTER_CMD="my tester -p", GAN_BUILDER_CMD="my builder exec -")
    assert c == {"tester": "my tester -p", "builder": "my builder exec -"}, c


def test_rounds_sh_warns_before_any_call_when_a_cli_changed(tmp_path):
    p, c = _rounds_sh(tmp_path, CLAUDE_V="2.2.0")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "WARNING (Lean-Agents) tester" in p.stderr and "2.2.0" in p.stderr, p.stderr
    assert all(m in c["tester"] for m in marks("tester", tickets.load()["tester"]["cuts"])), \
        "a stale ticket is still used (the DoD's default)"
    assert "builder" not in p.stderr.split("WARNING (Lean-Agents) tester", 1)[1].split("\n")[0]
