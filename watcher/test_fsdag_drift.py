import json

import fsdag_drift as drift


def write(repo, name, content=""):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def empty(result):
    assert all(section == {"total": 0, "items": []}
               for changes in result.values() for section in changes.values())


def test_drift_and_repairs(tmp_path, monkeypatch):
    def forbid_cache(*args, **kwargs):
        raise AssertionError("drift must run from disk")

    monkeypatch.setattr(drift.fs_links.symbol_map, "cached", forbid_cache)
    monkeypatch.setattr(drift.fs_links.symbol_map.STORE, "publish", forbid_cache)
    write(tmp_path, "index.md", "[Guide](guide.md)\n")
    write(tmp_path, "guide.md", "[Target](target.txt)\n[Leaf](leaf.txt)\n")
    write(tmp_path, "target.txt")
    write(tmp_path, "leaf.txt")
    write(tmp_path, "a.py", "import b\n")
    write(tmp_path, "b.py")
    before = drift.snapshot(tmp_path)
    empty(drift.diff(before, drift.snapshot(tmp_path)))

    (tmp_path / "target.txt").rename(tmp_path / "renamed.txt")
    write(tmp_path, "guide.md", "[Target](target.txt)\n")
    write(tmp_path, "b.py", "import a\n")
    after = drift.snapshot(tmp_path)
    changes = drift.diff(json.loads(json.dumps(before)), after)
    assert changes["new"] == {
        "broken": {"total": 1, "items": [
            {"location": "guide.md:1", "kind": "markdown_link", "raw": "target.txt"}]},
        "cycles": {"total": 1, "items": [["a.py", "b.py"]]},
        "orphans": {"total": 2, "items": ["leaf.txt", "renamed.txt"]},
    }

    (tmp_path / "renamed.txt").rename(tmp_path / "target.txt")
    write(tmp_path, "guide.md", "[Target](target.txt)\n[Leaf](leaf.txt)\n")
    write(tmp_path, "b.py")
    repaired = drift.snapshot(tmp_path)
    assert repaired == before
    assert drift.diff(after, repaired)["fixed"] == {
        "broken": changes["new"]["broken"], "cycles": changes["new"]["cycles"],
        "orphans": {"total": 1, "items": ["leaf.txt"]},
    }


def test_import_disappears_and_known_missing_links_survive_line_edits(tmp_path):
    write(tmp_path, "a.py", "import local_module\nimport external_module\n")
    write(tmp_path, "local_module.py")
    write(tmp_path, "guide.md", "\n[Missing](missing.txt)\n")
    before = drift.snapshot(tmp_path)

    (tmp_path / "local_module.py").rename(tmp_path / "renamed_module.py")
    write(tmp_path, "a.py", "# shifted\nimport local_module\nimport external_module\nimport another_external\n")
    write(tmp_path, "guide.md", "\n[Missing](missing.txt)\n[Missing again](missing.txt)\n")
    after = drift.snapshot(tmp_path)
    assert drift.diff(before, after)["new"]["broken"] == {"total": 2, "items": [
        {"location": "a.py:2", "kind": "import", "raw": "local_module"},
        {"location": "guide.md:3", "kind": "markdown_link", "raw": "missing.txt"},
    ]}
    (tmp_path / "renamed_module.py").rename(tmp_path / "local_module.py")
    write(tmp_path, "guide.md", "\n\n[Missing](missing.txt)\n[Missing again](missing.txt)\n")
    fixed = drift.diff(after, drift.snapshot(tmp_path))["fixed"]["broken"]
    assert fixed == {"total": 1, "items": [
        {"location": "a.py:2", "kind": "import", "raw": "local_module"}]}


def test_orphan_exclusions_and_new_file_with_only_outgoing_link(tmp_path):
    write(tmp_path, "target.txt")
    write(tmp_path, "index.md", "[Guide](guide.md)\n")
    write(tmp_path, "test_linked.py")
    write(tmp_path, "guide.md", "[Test](test_linked.py)\n")
    before = drift.snapshot(tmp_path)
    write(tmp_path, "guide.md")
    write(tmp_path, "unlinked_guide.md", "[Target](target.txt)\n")
    for name in ("test_file.py", "module_test.py", "sample.test.js", "tests/helper.py",
                 "harness/specs/fixture/run/artifact.txt", "nested/runs/artifact.txt",
                 "_to_delete/file.txt", "_reference/file.txt"):
        write(tmp_path, name)
    report = drift.diff(before, drift.snapshot(tmp_path))
    assert report["new"]["orphans"] == {"total": 1, "items": ["unlinked_guide.md"]}


def test_new_and_fixed_lists_are_sorted_and_capped(tmp_path):
    write(tmp_path, "index.md", "[Guide](guide.md)\n")
    write(tmp_path, "guide.md")
    before = drift.snapshot(tmp_path)
    for index in reversed(range(55)):
        write(tmp_path, f"cycle_{index:02}.py", f"import cycle_{index:02}\n")
        write(tmp_path, f"orphan_{index:02}.txt")
    write(tmp_path, "guide.md", "".join(f"[Link](missing_{index:02}.txt)\n"
                                         for index in range(55)))
    after = drift.snapshot(tmp_path)
    expected = {
        "broken": {"total": 55, "items": [
            {"location": f"guide.md:{index + 1}", "kind": "markdown_link",
             "raw": f"missing_{index:02}.txt"} for index in range(50)]},
        "cycles": {"total": 55, "items": [[f"cycle_{index:02}.py"] for index in range(50)]},
        "orphans": {"total": 55, "items": [f"orphan_{index:02}.txt" for index in range(50)]},
    }
    assert drift.diff(before, after)["new"] == expected
    assert drift.diff(after, before)["fixed"]["broken"] == expected["broken"]
    assert drift.diff(after, before)["fixed"]["cycles"] == expected["cycles"]

    write(tmp_path, "guide.md", "".join(f"[Orphan](orphan_{index:02}.txt)\n"
                                         for index in range(55)))
    assert drift.diff(after, drift.snapshot(tmp_path))["fixed"]["orphans"] == expected["orphans"]
