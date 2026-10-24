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
