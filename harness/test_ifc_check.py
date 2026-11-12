"""Unit tests for ifc_check.py (rule 29 gate). Run: python -m pytest harness/test_ifc_check.py -q

Every gate rule is proven against BOTH profiles (the active one, nitric, and the
stand-in it replaced), using each profile's own example declarations, so a
profile swap can't silently weaken the gate."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ifc_check as ic  # noqa: E402

PROFILES = ["nitric", "stand-in"]
KINDS = ic.load_policy()["kinds"]


def decl(pol, kind, name, var=None):
    return pol["profile"]["example"][kind].replace("{name}", name).replace("{var}", var or name.replace("-", "_")) + "\n"


@pytest.fixture(params=PROFILES)
def pol(request):
    return ic.load_policy(profile=request.param)


def build(tmp_path, files):
    impl = tmp_path / "impl"; impl.mkdir()
    for name, text in files.items():
        (impl / name).write_text(text)
    return impl


def store_kind(pol):
    return "kv" if "kv" in pol["profile"]["declare"] else "database"


# ---- the spec's ## Resources section (profile-independent) ----

def test_the_active_profile_is_nitric():
    assert ic.load_policy()["active_profile"] == "nitric"


def test_missing_section_is_refused():
    with pytest.raises(ic.SpecError, match="no '## Resources' section"):
        ic.resources("# x\n\n## Contract\n", KINDS)


def test_none_means_no_resources():
    assert ic.resources("## Resources\n\nnone — pure function\n\n## Contract\n", KINDS) == []


def test_malformed_line_unknown_kind_duplicate_and_empty_are_refused():
    for body, msg in [("- kv vehicles — no backticks", "cannot read"),
                      ("- spaceship `x` — what", "unknown resource kind"),
                      ("- kv `a` — one\n- kv `a` — two", "listed twice"),
                      ("just prose", "lists nothing"),
                      ("none\n- kv `a` — x", "says none but also lists")]:
        with pytest.raises(ic.SpecError, match=msg):
            ic.resources(f"## Resources\n\n{body}\n\n## Contract\n", KINDS)


def test_every_real_spec_has_a_readable_resources_section():
    for spec in sorted((Path(__file__).resolve().parent / "specs").glob("*/spec.md")):
        ic.resources(spec.read_text(encoding="utf-8"), KINDS)


def test_runner_is_plain_pytest_for_none_and_nitric_for_resources(tmp_path):
    none = tmp_path / "a.md"; none.write_text("## Resources\n\nnone — pure\n")
    some = tmp_path / "b.md"; some.write_text("## Resources\n\n- kv `vehicles` — prices\n")
    for spec, want in [(none, "pytest"), (some, "nitric")]:
        out = __import__("subprocess").run([sys.executable, str(Path(ic.__file__)), "--spec", str(spec), "--runner"],
                                           capture_output=True, text=True).stdout.strip()
        assert out == want


# ---- the build, against each profile ----

def test_clean_build_passes(tmp_path, pol):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": decl(pol, k, "vehicles")})
    assert ic.check_build(impl, [(k, "vehicles")], pol) == []


@pytest.mark.parametrize("fname", ["main.tf", "docker-compose.yml", "compose.yaml", "serverless.yml", "template.yaml"])
def test_infrastructure_files_block(tmp_path, pol, fname):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": decl(pol, k, "vehicles"), fname: "anything"})
    assert any(fname in p for p in ic.check_build(impl, [(k, "vehicles")], pol))


@pytest.mark.parametrize("line", ["c = sqlite3.connect(':memory:')",
                                  "c = psycopg2.connect('dbname=x')",
                                  "r = redis.Redis()",
                                  "s3 = boto3.client('s3')",
                                  "url = os.environ['DATABASE_URL']",
                                  "e = create_engine('sqlite://')",
                                  "subprocess.run(['nitric', 'up'])",
                                  "os.system('nitric up --ci')"])
def test_hand_made_infrastructure_blocks(tmp_path, pol, line):
    k = store_kind(pol)
    d = decl(pol, k, "vehicles")
    impl = build(tmp_path, {"feature.py": d + line + "\n"})
    n = d.count("\n") + 1
    assert any(f":{n} " in p for p in ic.check_build(impl, [(k, "vehicles")], pol))


def test_a_comment_mentioning_a_connection_does_not_block(tmp_path, pol):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": decl(pol, k, "vehicles") + "# never call sqlite3.connect( or nitric up here\n"})
    assert ic.check_build(impl, [(k, "vehicles")], pol) == []


def test_missing_declaration_blocks(tmp_path, pol):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": "rows = {}\n"})
    assert ic.check_build(impl, [(k, "vehicles")], pol) == [
        f"## Resources lists {k} `vehicles`, but the code never declares it"]


def test_unlisted_declaration_blocks(tmp_path, pol):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": decl(pol, k, "vehicles") + decl(pol, "secret", "iaa-api-key")})
    assert ic.check_build(impl, [(k, "vehicles")], pol) == [
        "the code declares secret `iaa-api-key`, which ## Resources does not list"]


def test_declared_twice_blocks(tmp_path, pol):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": decl(pol, k, "vehicles") + decl(pol, k, "vehicles", var="again")})
    assert any("declared 2 times" in p for p in ic.check_build(impl, [(k, "vehicles")], pol))


def test_none_spec_blocks_any_declaration(tmp_path, pol):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": decl(pol, k, "vehicles")})
    assert ic.check_build(impl, [], pol) == [
        f"the code declares {k} `vehicles`, which ## Resources does not list"]


# ---- nitric-only: the cache alias, and declaration look-alikes ----

def test_nitric_cache_is_a_declared_kv_store(tmp_path):
    pol = ic.load_policy(profile="nitric")
    impl = build(tmp_path, {"feature.py": decl(pol, "kv", "price-cache")})
    assert ic.check_build(impl, [("cache", "price-cache")], pol) == []


def test_nitric_cache_without_its_kv_declaration_blocks(tmp_path):
    pol = ic.load_policy(profile="nitric")
    impl = build(tmp_path, {"feature.py": "_c = {}\n"})
    assert ic.check_build(impl, [("cache", "price-cache")], pol) == [
        "## Resources lists cache `price-cache`, but the code never declares it"]


def test_nitric_method_named_like_a_declaration_is_not_one(tmp_path):
    pol = ic.load_policy(profile="nitric")
    impl = build(tmp_path, {"feature.py": decl(pol, "kv", "vehicles") + 'x = self.kv("other")\ny = obj.secret("s")\n'})
    assert ic.check_build(impl, [("kv", "vehicles")], pol) == []


def test_nitric_house_rules_carry_the_named_syntax():
    pol = ic.load_policy(profile="nitric")
    text = ic.house_rules(pol, [("kv", "vehicles")])
    assert 'vehicles = kv("vehicles").allow("get", "set", "delete")' in text
    assert "numbers come back as floats" in text


def test_nitric_house_rules_tell_both_sides_how_tests_run():
    pol = ic.load_policy(profile="nitric")
    text = ic.house_rules(pol, [("kv", "vehicles")])
    assert "pytest-asyncio is NOT installed" in text and "run_until_complete" in text
    assert "How tests run" not in ic.house_rules(pol, [])      # a 'none' spec needs no Nitric testing rule


def test_house_rules_give_a_valid_python_variable_for_a_hyphenated_name():
    pol = ic.load_policy(profile="nitric")
    text = ic.house_rules(pol, [("kv", "custom-database")])
    assert 'custom_database = kv("custom-database").allow("get", "set", "delete")' in text
    assert "await custom_database.get(key)" in text and "custom-database =" not in text


# ---- per-project exceptions (a block in the project's own AGENTS.md) ----
# Andrew can make a named project an exception to parts of rule 29. These tests
# run the gate the way the loop does: as a command, with --project.

import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402

BLOCK = """<!-- gan-ifc-exceptions
allow: compose, psycopg-connect, create-engine, infra-cli
allow-undeclared: database, api
reason: Andrew, 2026-11-04: "we can establish this project as an exception"
-->
"""
REASON = 'reason: Andrew, 2026-11-04: "we can establish this project as an exception"'
HAND_MADE = 'import psycopg\n\nconn = psycopg.connect("dbname=store")\n'


def project(tmp_path, agents=BLOCK, name="pairs_fixture"):
    """A fixture project folder; `agents` is its AGENTS.md (None: no file at all)."""
    proj = tmp_path / name
    proj.mkdir()
    if agents is not None:
        (proj / "AGENTS.md").write_text("# Fixture project\n\nSome words first.\n\n" + agents, encoding="utf-8")
    return proj


def spec_file(tmp_path, body="- database `store` — the prices"):
    spec = tmp_path / "spec.md"
    spec.write_text(f"# Feature\n\n## Resources\n\n{body}\n\n## Contract\n", encoding="utf-8")
    return spec


def run_dir(tmp_path, files):
    impl = tmp_path / "run" / "impl"
    impl.mkdir(parents=True)
    for name, text in files.items():
        (impl / name).write_text(text, encoding="utf-8")
    return tmp_path / "run"


def gate(*args):
    """Run ifc_check.py as a command. Returns (exit code, what it printed)."""
    p = subprocess.run([sys.executable, str(Path(ic.__file__)), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
    return p.returncode, p.stdout


def test_every_rule_has_a_unique_id():
    pol = json.loads(ic.POLICY.read_text(encoding="utf-8"))
    rules = pol["forbidden_files"] + pol["forbidden_code"]
    ids = [r.get("id") for r in rules]
    assert all(isinstance(i, str) and i and i == i.strip().lower() and " " not in i and "," not in i for i in ids), ids
    assert len(set(ids)) == len(ids), sorted(i for i in ids if ids.count(i) > 1)


def test_the_deploy_rules_can_never_be_excepted():
    never = {r["id"] for r in ic.rules(ic.load_policy()) if r.get("never_excepted")}
    assert {"nitric-up", "cloud-deploy"} <= never


@pytest.mark.parametrize("line", ["subprocess.run(['terraform', 'apply', '-auto-approve'])",
                                  "os.system('pulumi up --yes')",
                                  "subprocess.run(['cdk', 'deploy'])",
                                  "os.system('serverless deploy')",
                                  "os.system('az deployment group create -g x')",
                                  "os.system('gcloud run deploy svc')",
                                  "subprocess.run(['aws', 'cloudformation', 'deploy'])"])
def test_cloud_deploy_commands_block(tmp_path, pol, line):
    k = store_kind(pol)
    impl = build(tmp_path, {"feature.py": decl(pol, k, "vehicles") + line + "\n"})
    assert any("runs a cloud deploy command" in p for p in ic.check_build(impl, [(k, "vehicles")], pol))


def test_an_excepted_project_passes_and_the_pass_line_names_the_exceptions(tmp_path):
    proj, spec = project(tmp_path), spec_file(tmp_path)
    run = run_dir(tmp_path, {"docker-compose.yml": "services: {}\n", "feature.py": HAND_MADE})
    rc, out = gate("--spec", spec, "--run-dir", run, "--project", proj)
    assert rc == 0, out
    assert out.startswith("IFC: PASS"), out
    assert "; exceptions from pairs_fixture: compose, psycopg-connect, undeclared:database; " in out
    assert "resources: database `store`" in out
    assert ic.exceptions_named(out) == ["compose", "psycopg-connect", "undeclared:database"]


def test_the_same_build_blocks_without_a_block_and_without_a_project(tmp_path):
    spec = spec_file(tmp_path)
    run = run_dir(tmp_path, {"docker-compose.yml": "services: {}\n", "feature.py": HAND_MADE})
    strict = None
    for n, extra in enumerate([[],                                                        # no --project
                               ["--project", project(tmp_path, agents="No block.\n", name="p1")],
                               ["--project", project(tmp_path, agents=None, name="p2")]]):   # no AGENTS.md
        rc, out = gate("--spec", spec, "--run-dir", run, *extra)
        assert rc == 1, out
        assert out.startswith("IFC: BLOCK") and "exceptions" not in out
        for want in ["docker-compose.yml is a compose file", "connects to Postgres by hand",
                     "## Resources lists database `store`, but the code never declares it"]:
            assert want in out
        strict = strict or out
        assert out == strict, f"case {n}: a project with no block must read exactly like no project"


def test_a_rule_the_block_does_not_name_still_blocks(tmp_path):
    proj, spec = project(tmp_path), spec_file(tmp_path)
    run = run_dir(tmp_path, {"docker-compose.yml": "x\n", "main.tf": "x\n", "feature.py": HAND_MADE})
    rc, out = gate("--spec", spec, "--run-dir", run, "--project", proj)
    assert rc == 1, out
    assert "IFC: BLOCK — 1 breach(es)" in out and "BUILDER: main.tf is a Terraform file" in out
    assert "exceptions from pairs_fixture: compose, psycopg-connect, undeclared:database" in out   # still named


def test_a_kind_the_block_does_not_name_is_still_checked(tmp_path):
    proj = project(tmp_path)
    spec = spec_file(tmp_path, "- database `store` — the prices\n- kv `seen` — what was seen")
    run = run_dir(tmp_path, {"feature.py": HAND_MADE})
    rc, out = gate("--spec", spec, "--run-dir", run, "--project", proj)
    assert rc == 1 and "## Resources lists kv `seen`, but the code never declares it" in out, out
    assert "database `store`, but" not in out


def test_the_spec_still_needs_its_resources_section_under_an_exception(tmp_path):
    proj = project(tmp_path)
    spec = tmp_path / "spec.md"
    spec.write_text("# Feature\n\n## Contract\n", encoding="utf-8")
    rc, out = gate("--spec", spec, "--project", proj)
    assert rc == 2 and "SPEC REFUSED" in out, out


def test_an_unlisted_declaration_of_another_kind_still_blocks(tmp_path):
    pol = ic.load_policy(profile="nitric")
    proj, spec = project(tmp_path), spec_file(tmp_path)
    run = run_dir(tmp_path, {"feature.py": HAND_MADE + decl(pol, "secret", "api-key")})
    rc, out = gate("--spec", spec, "--run-dir", run, "--project", proj)
    assert rc == 1 and "the code declares secret `api-key`, which ## Resources does not list" in out, out


@pytest.mark.parametrize("line", ["subprocess.run(['nitric', 'up'])", "os.system('nitric up --ci')",
                                  "subprocess.run(['terraform', 'apply'])"])
def test_a_deploy_blocks_under_a_block_that_allows_everything_else(tmp_path, line):
    pol = ic.load_policy()
    every = ", ".join(r["id"] for r in ic.rules(pol) if not r.get("never_excepted"))
    block = f"<!-- gan-ifc-exceptions\nallow: {every}\nallow-undeclared: {', '.join(pol['kinds'])}\n{REASON}\n-->\n"
    proj, spec = project(tmp_path, agents=block), spec_file(tmp_path)
    run = run_dir(tmp_path, {"feature.py": HAND_MADE + "import subprocess, os\n" + line + "\n"})
    rc, out = gate("--spec", spec, "--run-dir", run, "--project", proj)
    assert rc == 1, out
    assert "IFC: BLOCK — 1 breach(es)" in out, out
    assert "banned for every agent" in out


REFUSALS = [
    ("an unknown rule id", f"<!-- gan-ifc-exceptions\nallow: compose, warp-drive\n{REASON}\n-->\n",
     "names 'warp-drive', which is not a rule id"),
    ("an unknown kind", f"<!-- gan-ifc-exceptions\nallow-undeclared: database, spaceship\n{REASON}\n-->\n",
     "names the resource kind 'spaceship', which is not known"),
    ("nitric-up", f"<!-- gan-ifc-exceptions\nallow: compose, nitric-up\n{REASON}\n-->\n",
     "names 'nitric-up', which can never be excepted"),
    ("cloud-deploy", f"<!-- gan-ifc-exceptions\nallow: cloud-deploy\n{REASON}\n-->\n",
     "names 'cloud-deploy', which can never be excepted"),
    ("no reason line", "<!-- gan-ifc-exceptions\nallow: compose\n-->\n", "has no 'reason:' line"),
    ("a reason without a date", '<!-- gan-ifc-exceptions\nallow: compose\nreason: Andrew: "go ahead"\n-->\n',
     "has no date"),
    ("a reason with an impossible date",
     '<!-- gan-ifc-exceptions\nallow: compose\nreason: Andrew, 2026-13-45: "go ahead"\n-->\n', "has no date"),
    ("a reason that does not quote Andrew",
     "<!-- gan-ifc-exceptions\nallow: compose\nreason: 2026-11-04, seemed fine\n-->\n", "must quote Andrew"),
    ("two blocks", BLOCK + "\nMore words.\n\n" + BLOCK, "has 2 gan-ifc-exceptions blocks"),
    ("a block that is never closed", f"<!-- gan-ifc-exceptions\nallow: compose\n{REASON}\n", "is never closed"),
    ("a line it cannot read", f"<!-- gan-ifc-exceptions\nallow: compose\nallow-all: yes\n{REASON}\n-->\n",
     "cannot read this line"),
    ("a block that lifts nothing", f"<!-- gan-ifc-exceptions\n{REASON}\n-->\n", "lifts nothing"),
]


@pytest.mark.parametrize("what,agents,message", REFUSALS, ids=[r[0] for r in REFUSALS])
def test_an_unusable_block_is_refused_with_exit_2(tmp_path, what, agents, message):
    proj, spec = project(tmp_path, agents=agents), spec_file(tmp_path)
    run = run_dir(tmp_path, {"feature.py": HAND_MADE})
    # refused the same way at every step: the spec check and the house rules (both before
    # any agent runs), and the build check
    for extra in ([], ["--house-rules"], ["--run-dir", run]):
        rc, out = gate("--spec", spec, "--project", proj, *extra)
        assert rc == 2, (what, extra, out)
        assert out.startswith("IFC: EXCEPTION REFUSED — ") and message in out, (what, out)
        assert "pairs_fixture/AGENTS.md" in out


def test_a_project_folder_that_does_not_exist_is_refused(tmp_path):
    rc, out = gate("--spec", spec_file(tmp_path), "--project", tmp_path / "nowhere")
    assert rc == 2 and "EXCEPTION REFUSED" in out and "does not exist" in out, out


def test_house_rules_with_a_block_list_what_is_lifted_and_what_never_is(tmp_path):
    proj, spec = project(tmp_path), spec_file(tmp_path, "- database `store` — the prices\n- kv `seen` — seen")
    rc, out = gate("--spec", spec, "--house-rules", "--project", proj)
    assert rc == 0, out
    assert "EXCEPTION — this project (pairs_fixture)" in out
    assert 'Andrew, 2026-11-04: "we can establish this project as an exception"' in out
    for rid, why in [("compose", "a compose file"), ("psycopg-connect", "connects to Postgres by hand"),
                     ("create-engine", "builds a database engine by hand"), ("infra-cli", "runs an infrastructure CLI")]:
        assert f"    {rid}: {why}" in out
    assert "with no declaration: database, api." in out
    assert "Points 6 and 7 of rule 29 still hold" in out
    assert "no agent deploys to a cloud (point 7)" in out
    assert "no store holding data is removed without Andrew's yes (point 6)" in out
    assert "database `store`: may be made by hand in this project" in out
    assert 'seen = kv("seen")' in out                      # a kind that is not excepted keeps its syntax
    # without the project, the block both agents get is exactly today's
    rc, plain = gate("--spec", spec, "--house-rules")
    assert rc == 0 and "EXCEPTION" not in plain and "Points 6 and 7" not in plain
    assert plain.rstrip("\n") == ic.house_rules(ic.load_policy(), [("database", "store"), ("kv", "seen")])


def test_the_spec_check_line_says_the_project_is_an_exception(tmp_path):
    rc, out = gate("--spec", spec_file(tmp_path), "--project", project(tmp_path))
    assert rc == 0 and "pairs_fixture is an exception (rules: compose, psycopg-connect, create-engine, infra-cli; " \
                       "undeclared kinds: database, api)" in out, out


def test_a_block_that_is_not_needed_is_still_named(tmp_path):
    pol = ic.load_policy()
    proj, spec = project(tmp_path), spec_file(tmp_path, "- kv `seen` — seen")
    run = run_dir(tmp_path, {"feature.py": decl(pol, "kv", "seen")})
    rc, out = gate("--spec", spec, "--run-dir", run, "--project", proj)
    assert rc == 0 and "exceptions from pairs_fixture: none used; " in out, out
    assert out.rstrip().endswith("no hand-made infrastructure")
    assert ic.exceptions_named(out) == []


def test_exceptions_named_reads_the_gate_lines():
    assert ic.exceptions_named("IFC: PASS — profile nitric; resources: none; no hand-made infrastructure\n") == []
    assert ic.exceptions_named("IFC: BLOCK — 2 breach(es) of rule 29 (infrastructure from code); "
                               "exceptions from p: compose\nBUILDER: x\n") == ["compose"]


def test_a_spec_names_its_project_through_its_target_never_its_path(tmp_path):
    sys.modules.pop("target", None)
    import target
    proj = tmp_path / "elsewhere" / "proj"
    proj.mkdir(parents=True)
    cov = {"codebase": [{"name": "proj", "root": "elsewhere/proj"}]}
    spec = tmp_path / "spec.md"
    spec.write_text("## Target\n\n- codebase `proj`\n- path `a.py`\n\n## Resources\n\nnone\n", encoding="utf-8")
    assert target.project_dir(spec, cov, tmp_path) == proj.resolve()
    spec.write_text("## Resources\n\nnone\n", encoding="utf-8")
    assert target.project_dir(spec, cov, tmp_path) is None          # no ## Target: no project, strict
    spec.write_text("## Target\n\n- codebase `other`\n- path `a.py`\n", encoding="utf-8")
    assert target.project_dir(spec, cov, tmp_path) is None          # not a covered codebase: strict
