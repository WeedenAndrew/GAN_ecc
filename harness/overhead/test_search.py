"""Lottery-Ticket DoD boxes 2-4 (the drill): the bug-planter, the mutation score and
the pruning search, with a fake CLI and no model.

    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/overhead/test-probe.sh   (runs this file too)

The fake CLI answers with the `pass` drill's known pair. Its flags:
  tester   --lean    the same tests, less input and a lower cost   -> must be KEPT
           --weak    only the first test                            -> REJECTED (lower mutation score)
           --pricey  the same tests, less input but a higher cost   -> REJECTED (costs more)
  builder  --lean    the same code, less input                      -> KEPT
           --bad     broken code                                    -> REJECTED (fails the suites)
           --cmd     the same code, but reports running a command   -> REJECTED (not trusted)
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
sys.path[:0] = [str(HERE), str(HARNESS)]
import mutate  # noqa: E402
import tickets  # noqa: E402

PASS = HARNESS / "drills" / "rounds" / "pass"
SPEC_DIR = HARNESS / "specs" / "wordcount"

FAKE = textwrap.dedent('''
    import json, sys
    from pathlib import Path
    args = sys.argv[1:]
    sys.stdin.read()
    case = Path(args[0])
    lean, pricey = "--lean" in args, "--pricey" in args
    import os
    if os.environ.get("FAKE_LOG"):
        with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
            f.write(("tester" if "-p" in args else "builder") + " " + " ".join(a for a in args if a.startswith("--")) + "\\n")
    if "-p" in args:
        text = (case / "tester_1.py").read_text(encoding="utf-8")
        if "--weak" in args:
            head, *tests = text.split("\\ndef test_")
            text = head + "\\ndef test_" + tests[0]
        if "--wrong" in args:
            text += "\\n\\ndef test_planted_wrong():\\n    assert 1 == 2, 'always fails'\\n"
        big = 9000 if lean or pricey else 29000
        print(json.dumps({"type": "result", "result": text, "is_error": False,
                          "usage": {"input_tokens": 2, "cache_creation_input_tokens": big, "cache_read_input_tokens": 0,
                                    "output_tokens": 400},
                          "total_cost_usd": 0.30 if pricey else (0.05 if lean else 0.10)}))
    else:
        text = "def count_words(s):\\n    return {}\\n" if "--bad" in args else \\
               (case / "builder_1.py").read_text(encoding="utf-8")
        if "--cmd" in args:
            print(json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": "cat x"}}))
        print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": text}}))
        print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 8000 if lean else 20000,
                                                              "cached_input_tokens": 0, "output_tokens": 300}}))
''')

VARIANTS = "\n".join(f'[[variant]]\nrole = "{r}"\nname = "{n}"\nextra = "--{n}"\nsource = "fake --help: --{n}"\n'
                     # the cuts that must be rejected come BEFORE "lean", so they are tried alone first and
                     # then again on top of "lean": the retry pass is needed to see "lean+weak" etc.
                     for r, n in [("tester", "pricey"), ("tester", "weak"), ("tester", "lean"),
                                  ("builder", "bad"), ("builder", "cmd"), ("builder", "lean")])


def run_search(tmp_path, *extra, variants=None, name="wordcount-ticket-drill"):
    fake = tmp_path / "fake_cli.py"
    fake.write_text(FAKE, encoding="utf-8")
    vfile = tmp_path / "variants.toml"
    vfile.write_text(variants or VARIANTS, encoding="utf-8")
    py = f'"{sys.executable}"'
    env = dict(os.environ,
               GAN_TESTER_CMD=f'{py} "{fake}" "{PASS}" -p --model m --output-format json --disallowedTools Read',
               GAN_BUILDER_CMD=f'{py} "{fake}" "{PASS}" exec -m m --json -',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), FAKE_LOG=str(tmp_path / "calls.log"))
    out = tmp_path / "h" / "evidence" / name
    if "--tickets" not in extra:
        # A drill never reads Andrew's real overhead/tickets.toml: its `dropped` cuts (effort-low,
        # 2026-10-26) would silently remove the fake variants these tests expect to be tried
        # (pruning audit F20). A test that wants a ticket policy passes its own --tickets file.
        drill_tickets = tmp_path / "drill-tickets.toml"
        if not drill_tickets.exists():
            drill_tickets.write_text("# drill: no tickets, nothing dropped\n", encoding="utf-8")
        extra = (*extra, "--tickets", str(drill_tickets))
    p = subprocess.run([sys.executable, str(HERE / "search.py"), str(SPEC_DIR), "--known-tests", str(PASS / "tester_1.py"),
                        "--known-impl", str(PASS / "builder_1.py"), "--variants", str(vfile), "--baseline-reps", "2",
                        "--reps", "1", "--mutants", "30", "--out", str(out), *extra],
                       env=env, capture_output=True, text=True, timeout=1200)
    return p, out


def test_the_bug_planter_plants_one_bug_per_copy_and_the_known_tests_catch_them():
    src = (PASS / "builder_1.py").read_text(encoding="utf-8")
    ms = mutate.mutants(src)
    assert ms and all(m["source"] != src for m in ms), ms
    assert mutate.mutants(src) == ms, "the same source must give the same mutants"
    tests = (PASS / "tester_1.py").read_text(encoding="utf-8")
    full = mutate.kills(tests, src, [m["source"] for m in ms])
    assert full["wrong_tests"] == 0 and sum(full["kills"]) > 0, full
    assert mutate.kills(tests, src, [src])["kills"] == [False], "the original itself is not a caught bug"


def test_a_wrong_test_is_left_out_not_counted_as_catching_every_bug():
    """On a WEAK suite (one that misses some bugs): adding a test that always
    fails must not make it catch every bug."""
    src = (PASS / "builder_1.py").read_text(encoding="utf-8")
    ms = [m["source"] for m in mutate.mutants(src)]
    tests = (PASS / "tester_1.py").read_text(encoding="utf-8")
    head, *rest = tests.split("\ndef test_")
    weak = head + "\ndef test_" + rest[0]
    clean = mutate.kills(weak, src, ms)
    assert not all(clean["kills"]), "the weak suite must miss some bugs, or this test proves nothing"
    planted = mutate.kills(weak + '\n\ndef test_planted_wrong():\n    assert 1 == 2, "always fails"\n', src, ms)
    assert planted["wrong_tests"] == 1 and planted["kills"] == clean["kills"], (planted, clean)


def test_a_weaker_suite_scores_lower():
    src = (PASS / "builder_1.py").read_text(encoding="utf-8")
    ms = [m["source"] for m in mutate.mutants(src)]
    tests = (PASS / "tester_1.py").read_text(encoding="utf-8")
    head, *rest = tests.split("\ndef test_")
    weak = head + "\ndef test_" + rest[0]
    sc, _ = mutate.score({"full": mutate.kills(tests, src, ms)["kills"], "weak": mutate.kills(weak, src, ms)["kills"]})
    assert sc["weak"]["score"] < sc["full"]["score"], sc


def test_the_search_keeps_the_lean_cut_and_rejects_the_rest_for_the_right_reason(tmp_path):
    p, out = run_search(tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr
    r = json.loads((out / "results.json").read_text(encoding="utf-8"))
    t, b = r["tester"], r["builder"]
    assert t["ticket"] == ["lean"] and b["ticket"] == ["lean"], (t["ticket"], b["ticket"])
    assert t["tolerance"] == 0, "a deterministic baseline has no spread"
    why = {s["config"]: s["decision"] for s in t["steps"]}
    assert why["lean"] == "kept", why
    assert any(k.endswith("weak") and v.startswith("rejected: mutation score") for k, v in why.items()), why
    assert any(k.endswith("pricey") and v.startswith("rejected: costs more") for k, v in why.items()), why
    bwhy = {s["config"]: s["decision"] for s in b["steps"]}
    assert bwhy["lean"] == "kept", bwhy
    assert any(k.endswith("bad") and "failed" in v for k, v in bwhy.items()), bwhy
    assert any(k.endswith("cmd") and "not trusted" in v for k, v in bwhy.items()), bwhy
    # the rejected cuts were tried alone first, then again on top of the kept one
    assert {"pricey", "weak", "lean+pricey", "lean+weak"} <= set(why), why
    assert {"bad", "cmd", "lean+bad", "lean+cmd"} <= set(bwhy), bwhy


def test_the_answers_are_kept_where_the_loop_refuses_the_spec(tmp_path):
    p, out = run_search(tmp_path, "--only", "tester")
    assert p.returncode == 0, p.stdout + p.stderr
    import ratchet
    found = ratchet.prior_tests(SPEC_DIR, tmp_path / "h")
    ours = [f for f in found if "wordcount-ticket-drill" in f]
    answers = list((out / "answers").rglob("test_*.py"))
    assert answers and len(ours) == len(answers), (found, answers)
    saved = (out / "results.json").read_text(encoding="utf-8") + (out / "table.txt").read_text(encoding="utf-8")
    for line in (PASS / "tester_1.py").read_text(encoding="utf-8").splitlines():
        if len(line.strip()) > 20:
            assert line.strip() not in saved, f"answer text in the numbers: {line.strip()}"


def test_an_out_folder_the_loop_would_not_see_is_refused(tmp_path):
    fake = tmp_path / "f.py"; fake.write_text(FAKE)
    env = dict(os.environ, GAN_TESTER_CMD="x -p", GAN_BUILDER_CMD="x exec -")
    p = subprocess.run([sys.executable, str(HERE / "search.py"), str(SPEC_DIR), "--known-tests", str(PASS / "tester_1.py"),
                        "--known-impl", str(PASS / "builder_1.py"), "--out", str(tmp_path / "somewhere-else")],
                       env=env, capture_output=True, text=True)
    assert p.returncode == 2 and "prior-tests check" in p.stderr, p.stderr


PIVOT_VARIANTS = "\n".join(f'[[variant]]\nrole = "tester"\nname = "{n}"\nextra = "--{n}"\nsource = "fake --help: --{n}"\n'
                           for n in ("wrong", "lean")) + \
    '[[variant]]\nrole = "tester"\nname = "effort-low"\nreplace = ["--model m", "--model m --effort low"]\nsource = "fake"\n'


def calls(tmp_path):
    p = tmp_path / "calls.log"
    return p.read_text(encoding="utf-8").splitlines() if p.is_file() else []


def test_the_follow_up_reuses_the_baseline_starts_from_a_ticket_warms_up_and_counts_wrong_tests(tmp_path):
    # first search: a baseline (2 calls) and a "lean" ticket, answers saved
    p, first = run_search(tmp_path, "--only", "tester", name="wordcount-ticket-first")
    assert p.returncode == 0, p.stdout + p.stderr
    (tmp_path / "calls.log").unlink()
    # follow-up: no new baseline, start from "lean", one warm-up per setup, the wrong-test rule
    p, out = run_search(tmp_path, "--only", "tester", "--suites-from", str(first), "--reuse-baseline",
                        "--start", "lean", "--warmup", "1", variants=PIVOT_VARIANTS, name="wordcount-ticket-follow")
    assert p.returncode == 0, p.stdout + p.stderr
    log = calls(tmp_path)
    assert all("--lean" in c for c in log), "no baseline call: every call starts from the ticket"
    r = json.loads((out / "results.json").read_text(encoding="utf-8"))
    t = r["tester"]
    assert len(log) == 2 * len(t["steps"]), (log, t["steps"])     # every setup: 1 warm-up + 1 judged (--reps 1)
    why = {s["config"]: s["decision"] for s in t["steps"]}
    assert why["lean+wrong"].startswith("rejected: wrong tests"), why
    assert why["lean+effort-low"] == "kept", why
    assert t["ticket"] == ["lean", "effort-low"], t["ticket"]
    assert "--effort low" in t["ticket_command"] and "--lean" in t["ticket_command"], t["ticket_command"]
    assert sum("--effort" in c for c in log) == 2 * sum("effort-low" in x["config"] for x in t["steps"]), \
        "the replace cut reached the command, and only for its setups"
    warm = [x for x in r["rows"] if x.get("warmup")]
    assert len(warm) == len(t["steps"]) and all(x["note"].startswith("warm-up") for x in warm), warm
    assert not any("warmup" in k for k in t["final_scores"]), "warm-ups are never scored"
    assert len([x for x in r["loaded"] if x["config"] == "baseline"]) == 2


def test_saved_builder_answers_are_regraded_against_every_tester_answer_with_no_call(tmp_path):
    p, first = run_search(tmp_path, name="wordcount-ticket-both")
    assert p.returncode == 0, p.stdout + p.stderr
    (tmp_path / "calls.log").unlink()
    p, out = run_search(tmp_path, "--only", "none", "--suites-from", str(first), "--regrade-builder", str(first),
                        name="wordcount-ticket-regrade")
    assert p.returncode == 0, p.stdout + p.stderr
    assert calls(tmp_path) == [], "regrading makes no call"
    g = json.loads((out / "results.json").read_text(encoding="utf-8"))["regrade_builder"]["answers"]
    n_suites = 1 + len(list((first / "answers").glob("tester-*")))
    assert g and all(x["suites"] == n_suites for x in g), (n_suites, g)
    bad = [x for x in g if x["config"].endswith("bad")]
    good = [x for x in g if x["config"] in ("baseline", "lean")]
    # broken code fails every full suite; a "weak" suite (only its empty-string test) can pass it, rightly
    full = [k for k in ["known"] + [f"wordcount-ticket-both:{c}#{r}" for c, r in
            [("baseline", 1), ("baseline", 2), ("lean", 1), ("pricey", 1), ("lean+pricey", 1)]]]
    assert bad and all(set(full) <= set(x["suites_failed"]) for x in bad), bad
    assert good and all(x["suites_failed"] == [] for x in good), good


def test_the_wrong_test_bar_uses_the_whole_baseline_record_and_a_stop_still_saves(tmp_path):
    """Three clean baseline runs alone would set a bar of 0 that the baseline
    itself does not always meet; the probe's baseline rows count too. And a
    --start that fails the bar stops the search WITH its results saved."""
    p, first = run_search(tmp_path, "--only", "tester", name="wordcount-ticket-first")
    assert p.returncode == 0, p.stdout + p.stderr
    probe_json = tmp_path / "probe-results.json"
    probe_json.write_text(json.dumps({"rows": [{"role": "tester", "variant": "baseline", "passed": 9, "total": 10}]}))
    # start from "wrong" (one wrong test per run): with the probe's record (1 wrong) the bar is 1, so it passes
    p, out = run_search(tmp_path, "--only", "tester", "--suites-from", str(first), "--reuse-baseline",
                        "--start", "wrong", "--order-from", str(probe_json), variants=PIVOT_VARIANTS,
                        name="wordcount-ticket-record")
    assert p.returncode == 0, p.stdout + p.stderr
    t = json.loads((out / "results.json").read_text())["tester"]
    assert t["max_wrong_tests"] == 1 and t["steps"][0]["decision"] == "kept", t["steps"][0]
    # without the probe's record the bar is 0: the start fails, and the results are still saved, exit 3
    p, out = run_search(tmp_path, "--only", "tester", "--suites-from", str(first), "--reuse-baseline",
                        "--start", "wrong", variants=PIVOT_VARIANTS, name="wordcount-ticket-stopped")
    assert p.returncode == 3, p.stdout + p.stderr
    r = json.loads((out / "results.json").read_text())
    assert r["tester"]["stopped"].startswith("the --start setup no longer passes"), r["tester"]
    assert "STOPPED" in (out / "table.txt").read_text()


def test_write_ticket_records_a_finished_search_and_not_a_stopped_one(tmp_path):
    tfile = tmp_path / "tickets.toml"
    tfile.write_text("# drill tickets\n", encoding="utf-8")
    p, out = run_search(tmp_path, "--only", "tester", "--write-ticket", "--tickets", str(tfile),
                        name="wordcount-ticket-write")
    assert p.returncode == 0, p.stdout + p.stderr
    import tomllib
    t = tomllib.loads(tfile.read_text(encoding="utf-8"))["tester"]
    assert t["cuts"] == ["lean"] and t["specs"] == ["wordcount"], t
    assert t["evidence"][0].endswith("wordcount-ticket-write"), t
    assert "cost $" in t["why_per_spec"]["wordcount"] and t["per_spec"] == {"wordcount": ["lean"]}, t
    before = tfile.read_text(encoding="utf-8")
    p, out = run_search(tmp_path, "--only", "tester", "--suites-from", str(out), "--reuse-baseline",
                        "--start", "wrong", "--write-ticket", "--tickets", str(tfile), variants=PIVOT_VARIANTS,
                        name="wordcount-ticket-nowrite")
    assert p.returncode == 3, p.stdout + p.stderr
    assert tfile.read_text(encoding="utf-8") == before, "a stopped search writes no ticket"


def test_a_builder_start_is_judged_not_taken_on_trust(tmp_path):
    variants = VARIANTS + '[[variant]]\nrole = "builder"\nname = "start-bad"\nextra = "--bad"\nsource = "fake"\n'
    p, out = run_search(tmp_path, "--only", "builder", "--start", "lean", variants=variants, name="wordcount-ticket-bstart")
    assert p.returncode == 0, p.stdout + p.stderr
    b = json.loads((out / "results.json").read_text())["builder"]
    assert b["steps"][0]["cut"] == "(start) lean" and b["steps"][0]["decision"] == "kept", b["steps"]
    p, out = run_search(tmp_path, "--only", "builder", "--start", "start-bad", variants=variants,
                        name="wordcount-ticket-bstart2")
    assert p.returncode == 3, p.stdout + p.stderr
    b = json.loads((out / "results.json").read_text())["builder"]
    assert b["stopped"].startswith("the --start builder setup no longer passes"), b


def test_start_may_list_both_roles_or_name_the_tickets(tmp_path):
    tfile = tmp_path / "tickets.toml"
    tfile.write_text('[tester]\ncuts = ["lean"]\n[builder]\ncuts = ["lean"]\n', encoding="utf-8")
    p, out = run_search(tmp_path, "--start", "tickets", "--tickets", str(tfile), name="wordcount-ticket-both-start")
    assert p.returncode == 0, p.stdout + p.stderr
    r = json.loads((out / "results.json").read_text())
    assert r["tester"]["steps"][0]["cut"] == "(start) lean" and r["builder"]["steps"][0]["cut"] == "(start) lean"
    p, _ = run_search(tmp_path, "--start", "lean,nonsense", name="wordcount-ticket-bad-start")
    assert p.returncode != 0 and "nonsense" in (p.stdout + p.stderr)


def test_loaded_costs_come_from_the_tester_rows_even_when_the_builder_ran_in_the_same_search(tmp_path):
    """A search of both roles saves tester AND builder rows named "baseline"
    #1-#3; the builder's have no cost. Loading must keep the tester's."""
    p, first = run_search(tmp_path, name="wordcount-ticket-mixed")         # both roles
    assert p.returncode == 0, p.stdout + p.stderr
    p, out = run_search(tmp_path, "--only", "tester", "--suites-from", str(first), "--reuse-baseline",
                        name="wordcount-ticket-mixed2")
    assert p.returncode == 0, p.stdout + p.stderr
    t = json.loads((out / "results.json").read_text())["tester"]
    assert t["baseline_cost_usd"] == 0.10, t["baseline_cost_usd"]           # the fake tester's baseline cost


def test_drills_never_read_the_real_tickets_file(tmp_path):
    # Audit F20: the real tickets.toml drops effort-low; a drill must not inherit that, and must not
    # change the real file either.
    real = tickets.TICKETS.read_bytes() if tickets.TICKETS.is_file() else None
    p, out = run_search(tmp_path, "--only", "tester", variants=PIVOT_VARIANTS, name="wordcount-ticket-isolated")
    assert p.returncode == 0, p.stdout + p.stderr
    tried = {s["config"] for s in json.loads((out / "results.json").read_text(encoding="utf-8"))["tester"]["steps"]}
    assert any("effort-low" in c for c in tried), tried
    assert (tickets.TICKETS.read_bytes() if tickets.TICKETS.is_file() else None) == real, "the real tickets.toml changed"


def test_a_cut_andrew_dropped_is_never_tried_and_cannot_start(tmp_path):
    tfile = tmp_path / "tickets.toml"
    tfile.write_text('[tester]\ncuts = []\ndropped = { "lean" = "Andrew, drill" }\n', encoding="utf-8")
    p, out = run_search(tmp_path, "--only", "tester", "--tickets", str(tfile), name="wordcount-ticket-dropped")
    assert p.returncode == 0, p.stdout + p.stderr
    t = json.loads((out / "results.json").read_text())["tester"]
    assert t["steps"] and all("lean" not in s["config"].split("+") for s in t["steps"]), t["steps"]
    assert "lean" not in t["ticket"], t
    p, _ = run_search(tmp_path, "--only", "tester", "--start", "lean", "--tickets", str(tfile),
                      name="wordcount-ticket-dropped2")
    assert p.returncode != 0 and "dropped" in (p.stdout + p.stderr), p.stdout + p.stderr
