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


def test_the_real_tickets_name_real_cuts_and_build_the_commands_the_search_measured():
    t = shlex.split(tickets.command("tester", TESTER))
    assert t[:2] == ["claude", "-p"] and t[-1] == "Task", t
    for flag in ("--disable-slash-commands", "--safe-mode", "--system-prompt"):
        assert flag in t, (flag, t)
    assert t[t.index("--effort") + 1] == "low" and t.count("--effort") == 1, t
    assert "--tools" not in t, "the search rejected --tools '' three times"
    b = shlex.split(tickets.command("builder", BUILDER))
    assert b[:2] == ["/c/npm/codex", "exec"] and b[-1] == "-", b
    for flag in ("--ignore-user-config",):
        assert flag in b, b
    assert [b[i + 1] for i, w in enumerate(b) if w == "--disable"] == ["shell_tool", "multi_agent", "apps"], b
    mif = next(w for w in b if w.startswith("model_instructions_file="))
    assert Path(mif.split("=", 1)[1].strip('"')).is_file(), mif
    data = tomllib.loads((HERE / "tickets.toml").read_text(encoding="utf-8"))
    for role in ("tester", "builder"):
        for ev in data[role]["evidence"]:
            assert (HARNESS.parent / ev).is_dir(), f"{role} ticket evidence missing: {ev}"


def test_a_ticket_found_on_another_cli_version_is_flagged_with_the_search_command():
    data = tickets.load()
    assert tickets.check("tester", f"{data['tester']['version']} (Claude Code)", data) == ""
    msg = tickets.check("tester", "9.9.9 (Claude Code)", data)
    assert "9.9.9" in msg and data["tester"]["version"] in msg and "search.sh" in msg and "GAN_LEAN=0" in msg, msg
    assert "--start " + ",".join(data["tester"]["cuts"]) in msg, msg
    assert "could not read" in tickets.check("builder", "", data)


def test_a_finished_search_writes_the_ticket_and_a_second_spec_keeps_only_the_shared_cuts(tmp_path):
    path = tmp_path / "tickets.toml"
    path.write_text("# a header that must survive\n", encoding="utf-8")
    e = tickets.write("tester", ["a", "b", "c"], "2.1.309", "spec-one", "harness/evidence/one", "first", path=path)
    assert e["cuts"] == ["a", "b", "c"] and e["specs"] == ["spec-one"]
    e = tickets.write("tester", ["b", "c", "d"], "2.1.310", "spec-two", "harness/evidence/two", "second", path=path)
    assert e["cuts"] == ["b", "c"], "a cut the second spec rejected is dropped; one only it found is not added"
    assert e["specs"] == ["spec-one", "spec-two"] and e["evidence"] == ["harness/evidence/one", "harness/evidence/two"]
    assert e["version"] == "2.1.310"
    e = tickets.write("tester", ["c"], "2.1.310", "spec-two", "harness/evidence/three", "again", path=path)
    assert e["cuts"] == ["c"], "the same spec searched again replaces its result"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# a header that must survive") and tomllib.loads(text)["tester"]["cuts"] == ["c"]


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
    assert "agents: lean" in p.stdout and "--safe-mode" in c["tester"] and "--effort low" in c["tester"], c
    assert "--ignore-user-config" in c["builder"] and "WARNING" not in p.stderr, (c, p.stderr)
    p, c = _rounds_sh(tmp_path, GAN_LEAN="0")
    assert "plain baseline" in p.stdout and "--safe-mode" not in c["tester"] and "--effort medium" in c["tester"], c
    assert "--ignore-user-config" not in c["builder"], c
    p, c = _rounds_sh(tmp_path, GAN_TESTER_CMD="my tester -p", GAN_BUILDER_CMD="my builder exec -")
    assert c == {"tester": "my tester -p", "builder": "my builder exec -"}, c


def test_rounds_sh_warns_before_any_call_when_a_cli_changed(tmp_path):
    p, c = _rounds_sh(tmp_path, CLAUDE_V="2.2.0")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "WARNING (Lean-Agents) tester" in p.stderr and "2.2.0" in p.stderr, p.stderr
    assert "--safe-mode" in c["tester"], "a stale ticket is still used (the DoD's default)"
    assert "builder" not in p.stderr.split("WARNING (Lean-Agents) tester", 1)[1].split("\n")[0]
