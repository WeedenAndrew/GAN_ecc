"""Unit tests for ifc_check.py (rule 29 gate). Run: python -m pytest harness/test_ifc_check.py -q"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ifc_check as ic  # noqa: E402

POL = ic.load_policy()
KINDS = POL["kinds"]
SPEC_ONE = "# x\n\n## Resources\n\n- database `vehicles` — stores each price by VIN\n\n## Contract\n"
DECL = 'from infra import SQLDatabase\nvehicles = SQLDatabase("vehicles")\n'


def build(tmp_path, files):
    impl = tmp_path / "impl"; impl.mkdir()
    for name, text in files.items():
        (impl / name).write_text(text)
    return impl


def test_missing_section_is_refused():
    with pytest.raises(ic.SpecError, match="no '## Resources' section"):
        ic.resources("# x\n\n## Contract\n", KINDS)


def test_none_means_no_resources():
    assert ic.resources("## Resources\n\nnone — pure function\n\n## Contract\n", KINDS) == []


def test_malformed_line_unknown_kind_duplicate_and_empty_are_refused():
    for body, msg in [("- database vehicles — no backticks", "cannot read"),
                      ("- spaceship `x` — what", "unknown resource kind"),
                      ("- database `a` — one\n- database `a` — two", "listed twice"),
                      ("just prose", "lists nothing"),
                      ("none\n- database `a` — x", "says none but also lists")]:
        with pytest.raises(ic.SpecError, match=msg):
            ic.resources(f"## Resources\n\n{body}\n\n## Contract\n", KINDS)


def test_listed_resource_parsed():
    assert ic.resources(SPEC_ONE, KINDS) == [("database", "vehicles")]


def test_clean_build_passes(tmp_path):
    impl = build(tmp_path, {"feature.py": DECL + "def f(): return vehicles.get('x')\n"})
    assert ic.check_build(impl, [("database", "vehicles")], POL) == []


@pytest.mark.parametrize("fname", ["main.tf", "docker-compose.yml", "compose.yaml", "serverless.yml", "template.yaml"])
def test_infrastructure_files_block(tmp_path, fname):
    impl = build(tmp_path, {"feature.py": DECL, fname: "anything"})
    assert any(fname in p for p in ic.check_build(impl, [("database", "vehicles")], POL))


@pytest.mark.parametrize("line", ["import sqlite3; c = sqlite3.connect(':memory:')",
                                  "c = psycopg2.connect('dbname=x')",
                                  "s3 = boto3.client('s3')",
                                  "url = os.environ['DATABASE_URL']",
                                  "e = create_engine('sqlite://')",
                                  "subprocess.run(['nitric', 'up'])",
                                  "os.system('nitric up --ci')"])
def test_hand_made_infrastructure_blocks(tmp_path, line):
    impl = build(tmp_path, {"feature.py": DECL + line + "\n"})
    assert any(":3 " in p for p in ic.check_build(impl, [("database", "vehicles")], POL))


def test_a_comment_mentioning_a_connection_does_not_block(tmp_path):
    impl = build(tmp_path, {"feature.py": DECL + "# never call sqlite3.connect( here\n"})
    assert ic.check_build(impl, [("database", "vehicles")], POL) == []


def test_missing_declaration_blocks(tmp_path):
    impl = build(tmp_path, {"feature.py": "rows = {}\n"})
    assert ic.check_build(impl, [("database", "vehicles")], POL) == [
        "## Resources lists database `vehicles`, but the code never declares it"]


def test_unlisted_declaration_blocks(tmp_path):
    impl = build(tmp_path, {"feature.py": DECL + 'from infra import Topic\nt = Topic("price-alerts")\n'})
    assert ic.check_build(impl, [("database", "vehicles")], POL) == [
        "the code declares topic `price-alerts`, which ## Resources does not list"]


def test_declared_twice_blocks(tmp_path):
    impl = build(tmp_path, {"feature.py": DECL + 'again = SQLDatabase("vehicles")\n'})
    assert any("declared 2 times" in p for p in ic.check_build(impl, [("database", "vehicles")], POL))


def test_none_spec_blocks_any_declaration(tmp_path):
    impl = build(tmp_path, {"feature.py": DECL})
    assert ic.check_build(impl, [], POL) == [
        "the code declares database `vehicles`, which ## Resources does not list"]


def test_every_real_spec_has_a_readable_resources_section():
    for spec in sorted((Path(__file__).resolve().parent / "specs").glob("*/spec.md")):
        ic.resources(spec.read_text(encoding="utf-8"), KINDS)   # raises if missing or malformed
