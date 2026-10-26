"""CLI-Overhead DoD box 3: the probe's numbers and grading, with a fake CLI and no model.

    python -m pytest harness/overhead/test_probe.py -q        (from the loop's venv)

The fake CLI answers like `claude -p --output-format json` when its arguments
hold `-p`, and like `codex exec --json` when they hold `exec`. Flags change
what it does: `--lean` reports less input; `--bad` returns broken code;
`--cmd` reports a command it ran. Its answers are the `pass` drill's tests and
code, which pass each other: the known pair.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
PASS = HARNESS / "drills" / "rounds" / "pass"
SPEC_DIR = HARNESS / "specs" / "wordcount"

FAKE = textwrap.dedent('''
    import json, sys
    from pathlib import Path
    args = sys.argv[1:]
    prompt = sys.stdin.read()
    case = Path(args[0])
    lean = "--lean" in args
    if "-p" in args:
        text = (case / "tester_1.py").read_text(encoding="utf-8")
        print(json.dumps({"type": "result", "result": text, "is_error": False,
                          "usage": {"input_tokens": 3, "cache_creation_input_tokens": 1000 if lean else 9000,
                                    "cache_read_input_tokens": 997 if lean else 20997, "output_tokens": 500},
                          "total_cost_usd": 0.01 if lean else 0.05}))
    else:
        text = "def count_words(s):\\n    return {}\\n" if "--bad" in args else \\
               (case / "builder_1.py").read_text(encoding="utf-8")
        if "--cmd" in args:
            print(json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": "cat /etc/x"}}))
        print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": text}}))
        print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 8000 if lean else 20000,
                                                              "cached_input_tokens": 4000, "output_tokens": 300}}))
''')

VARIANTS = textwrap.dedent('''
    [[variant]]
    role = "tester"
    name = "lean"
    extra = "--lean"
    source = "fake --help: --lean"

    [[variant]]
    role = "builder"
    name = "lean"
    extra = "--lean"
    source = "fake --help: --lean"

    [[variant]]
    role = "builder"
    name = "bad"
    extra = "--bad"
    source = "fake --help: --bad"

    [[variant]]
    role = "builder"
    name = "ran-a-command"
    extra = "--cmd"
    source = "fake --help: --cmd"
''')


def run_probe(tmp_path, variants=VARIANTS, extra_args=()):
    fake = tmp_path / "fake_cli.py"
    fake.write_text(FAKE, encoding="utf-8")
    vfile = tmp_path / "variants.toml"
    vfile.write_text(variants, encoding="utf-8")
    py = f'"{sys.executable}"'
    env = dict(os.environ,
               GAN_TESTER_CMD=f'{py} "{fake}" "{PASS}" -p --model m --output-format json --disallowedTools Read',
               GAN_BUILDER_CMD=f'{py} "{fake}" "{PASS}" exec -m m --json -',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"))
    out = tmp_path / "out"
    p = subprocess.run([sys.executable, str(HERE / "probe.py"), str(SPEC_DIR), "--known-tests", str(PASS / "tester_1.py"),
                        "--known-impl", str(PASS / "builder_1.py"), "--variants", str(vfile), "--repeat", "2",
                        "--out", str(out), *extra_args], env=env, capture_output=True, text=True, timeout=600)
    return p, out


def rows_of(out):
    return json.loads((out / "results.json").read_text(encoding="utf-8"))["rows"]


def test_every_variant_twice_with_its_cli_report_and_its_grade(tmp_path):
    p, out = run_probe(tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr
    rows = rows_of(out)
    names = [(r["role"], r["variant"], r["rep"]) for r in rows]
    assert names == [(role, v, rep) for rep in (1, 2) for role, v in
                     [("tester", "baseline"), ("builder", "baseline"), ("tester", "lean"), ("builder", "lean"),
                      ("builder", "bad"), ("builder", "ran-a-command")]], names
    by = {(r["role"], r["variant"]): r for r in rows if r["rep"] == 1}
    known = json.loads((out / "results.json").read_text())["meta"]["known_pair"]
    assert known["passed"] == known["total"] > 0

    # Claude's input is its three fields added; Codex's input_tokens already includes the cache
    assert by[("tester", "baseline")]["input_all"] == 3 + 9000 + 20997
    assert by[("tester", "lean")]["input_all"] == 3 + 1000 + 997
    assert by[("builder", "baseline")]["input_all"] == 20000 and by[("builder", "lean")]["input_all"] == 8000

    # the work is graded, not only counted
    for key in [("tester", "baseline"), ("tester", "lean"), ("builder", "baseline"), ("builder", "lean")]:
        assert by[key]["passed"] == by[key]["total"] == known["total"], by[key]
    bad = by[("builder", "bad")]
    assert bad["total"] == known["total"] and bad["passed"] < bad["total"], bad

    # a builder that ran a command is listed, and its grade is not trusted
    cmd = by[("builder", "ran-a-command")]
    assert cmd["actions"] == ["exec: cat /etc/x"] and cmd["grade_note"].startswith("not trusted"), cmd

    t = (out / "table.txt").read_text(encoding="utf-8")
    assert "lean" in t and "(-" in t and "not trusted" in t, t


def test_the_baseline_is_the_loops_command_unchanged_and_flags_go_after_the_subcommand():
    sys.path.insert(0, str(HERE))
    import probe
    base_t = "claude -p --model m --output-format json --strict-mcp-config --disallowedTools Read Write"
    base_b = "/x/codex exec -m m --sandbox read-only --json -"
    assert probe.with_flags(base_t, "tester", "") == base_t
    assert probe.with_flags(base_t, "tester", "--tools ''") == \
        "claude -p --tools '' --model m --output-format json --strict-mcp-config --disallowedTools Read Write"
    assert probe.with_flags(base_b, "builder", "-c x=y") == "/x/codex exec -c x=y -m m --sandbox read-only --json -"


def test_rows_hold_numbers_not_the_answers(tmp_path):
    p, out = run_probe(tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr
    saved = (out / "results.json").read_text(encoding="utf-8") + (out / "table.txt").read_text(encoding="utf-8")
    for f in ("tester_1.py", "builder_1.py"):
        for line in (PASS / f).read_text(encoding="utf-8").splitlines():
            if len(line.strip()) > 20:
                assert line.strip() not in saved, f"the probe saved answer text: {line.strip()}"


def test_a_known_pair_that_does_not_pass_is_refused(tmp_path):
    bad = tmp_path / "bad_impl.py"
    bad.write_text("def count_words(s):\n    return {}\n", encoding="utf-8")
    fake = tmp_path / "f.py"; fake.write_text(FAKE)
    env = dict(os.environ, GAN_TESTER_CMD="x -p", GAN_BUILDER_CMD="x exec -")
    p = subprocess.run([sys.executable, str(HERE / "probe.py"), str(SPEC_DIR), "--known-tests", str(PASS / "tester_1.py"),
                        "--known-impl", str(bad), "--out", str(tmp_path / "o")], env=env, capture_output=True, text=True)
    assert p.returncode == 2 and "cannot grade anything" in p.stderr, p.stderr


def test_a_variant_without_its_help_source_is_refused(tmp_path):
    p, out = run_probe(tmp_path, variants='[[variant]]\nrole = "tester"\nname = "x"\nextra = "--lean"\n')
    assert p.returncode != 0 and "--help line" in (p.stdout + p.stderr), p.stdout + p.stderr


def test_the_real_variants_parse_as_shell_and_keep_their_quoted_values():
    """Every variant in variants.toml, placed into the loop's real commands
    (rounds.sh), splits into the words the CLI should get."""
    import shlex
    sys.path.insert(0, str(HERE))
    import probe
    base = {"tester": "claude -p --model claude-sonnet-5-5 --effort medium --output-format json --strict-mcp-config "
                      "--disallowedTools Read Write Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task",
            "builder": "/c/npm/codex exec -m gpt-6.1-sol -c model_reasoning_effort=medium --sandbox read-only "
                       "--skip-git-repo-check --ephemeral --json -"}
    vs = probe.load_variants(HERE / "variants.toml")
    assert {v["name"] for v in vs if v["role"] == "tester"} >= {"baseline", "no-tools", "safe-mode", "all-three-lean"}
    for v in vs:
        words = shlex.split(probe.apply(base[v["role"]], v["role"], [v]))
        if v.get("replace"):
            assert v["replace"][1] in " ".join(words) and v["replace"][0] not in " ".join(words), (v["name"], words)
        assert words[:2] == (["claude", "-p"] if v["role"] == "tester" else ["/c/npm/codex", "exec"]), words
        assert words[-1] == ("Task" if v["role"] == "tester" else "-"), (v["name"], words[-3:])
        if "--tools" in words:
            assert words[words.index("--tools") + 1] == "", words          # "" disables all tools
        if "--system-prompt" in words:
            sp = words[words.index("--system-prompt") + 1]
            assert sp.startswith("You are a careful") and sp.endswith("no explanation."), sp
        for w in words:
            if w.startswith("model_instructions_file="):
                path = w.split("=", 1)[1].strip('"')
                assert Path(path).is_file() and "{OVERHEAD}" not in path, w
            if w.startswith("web_search="):
                assert w == 'web_search="disabled"', w
