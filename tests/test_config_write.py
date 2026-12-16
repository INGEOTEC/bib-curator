"""``config write``: merge, null removal, validation, atomicity and the change report."""
import json
import os

import pytest

from bib_curator.cli import main
from bib_curator.config import ConfigError, load_config, write_values

PAIR = {"tex": "main.tex", "bib": "refs.bib"}


def text_of(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def test_creates_the_file_in_fields_order(tmp_path):
    path = tmp_path / ".bib-curator.json"
    report = write_values(path, {"timeout": 9, "guard_ref": "origin/main", "manuscripts": [PAIR]})
    assert report == ["added manuscripts: [{\"tex\": \"main.tex\", \"bib\": \"refs.bib\"}]",
                      "added guard_ref: \"origin/main\"", "added timeout: 9"]
    assert list(json.loads(path.read_text())) == ["manuscripts", "guard_ref", "timeout"]
    assert path.read_text() == text_of({"manuscripts": [PAIR], "guard_ref": "origin/main", "timeout": 9})
    assert load_config(path).timeout == 9.0


def test_merge_keeps_what_was_not_given_byte_for_byte(tmp_path):
    path = tmp_path / ".bib-curator.json"
    original = {"timeout": 7, "guard_ref": "origin/main", "sources": ["openalex", "arxiv"]}
    path.write_text(text_of(original), encoding="utf-8")
    report = write_values(path, {"manuscripts": [PAIR], "checks": ["cite-order"]})
    assert report[0].startswith("added manuscripts") and report[1] == 'added checks: ["cite-order"]'
    data = json.loads(path.read_text())
    assert list(data) == ["timeout", "guard_ref", "sources", "manuscripts", "checks"]  # existing order, new at end
    assert path.read_text().startswith(text_of(original)[:-3])  # the original lines are untouched
    assert path.read_text().endswith("\n") and '\n  "timeout": 7,\n' in path.read_text()


def test_changed_and_unchanged(tmp_path):
    path = tmp_path / ".bib-curator.json"
    write_values(path, {"timeout": 5, "guard_ref": "origin/main"})
    report = write_values(path, {"timeout": 6, "guard_ref": "origin/main"})
    assert report == ["unchanged guard_ref", "changed timeout: 5 -> 6"]  # in the order of FIELDS
    assert json.loads(path.read_text())["timeout"] == 6


def test_null_removes_a_field(tmp_path):
    path = tmp_path / ".bib-curator.json"
    write_values(path, {"timeout": 5, "guard_ref": "origin/main"})
    report = write_values(path, {"guard_ref": None, "sources": None})
    assert report == ["removed guard_ref", "unchanged sources"]
    assert json.loads(path.read_text()) == {"timeout": 5}


def test_nothing_changed_does_not_rewrite(tmp_path):
    path = tmp_path / ".bib-curator.json"
    path.write_text('{"timeout":5}', encoding="utf-8")  # not in the canonical format
    assert write_values(path, {"timeout": 5}) == ["unchanged timeout"]
    assert path.read_text() == '{"timeout":5}'


def test_non_ascii_is_kept(tmp_path):
    path = tmp_path / ".bib-curator.json"
    write_values(path, {"guard_ref": "origin/é"})
    assert "origin/é" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "values, match",
    [
        ({"timeout": 0}, "timeout"),
        ({"checks": ["spelling"]}, "unknown check"),
        ({"colour": "blue"}, "unknown field"),
        ({"OPENALEX_API_KEY": "abcd1234"}, "look like secrets"),
        ({"manuscripts": [{"tex": "a.tex"}]}, "manuscripts\\[0\\]"),
        ([1], "JSON object"),
    ],
)
def test_refused_results_leave_the_file_untouched(tmp_path, values, match):
    path = tmp_path / ".bib-curator.json"
    original = text_of({"timeout": 5, "manuscripts": [PAIR]})
    path.write_text(original, encoding="utf-8")
    before = os.stat(path)
    with pytest.raises(ConfigError, match=match):
        write_values(path, values)
    assert path.read_text() == original
    assert os.stat(path).st_mtime_ns == before.st_mtime_ns
    assert sorted(p.name for p in tmp_path.iterdir()) == [".bib-curator.json"]  # no temporary file left


def test_refused_write_does_not_create_the_file(tmp_path):
    path = tmp_path / ".bib-curator.json"
    with pytest.raises(ConfigError):
        write_values(path, {"timeout": -1})
    assert not path.exists() and list(tmp_path.iterdir()) == []


def test_secret_value_is_not_echoed(tmp_path):
    with pytest.raises(ConfigError) as info:
        write_values(tmp_path / ".bib-curator.json", {"api_key": "abcd1234"})
    assert "abcd1234" not in str(info.value)


def test_failure_while_replacing_leaves_no_temporary_file(tmp_path, monkeypatch):
    path = tmp_path / ".bib-curator.json"
    path.write_text(text_of({"timeout": 5}), encoding="utf-8")

    def boom(src, dst):
        raise OSError("disk on fire")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        write_values(path, {"timeout": 6})
    assert json.loads(path.read_text()) == {"timeout": 5}
    assert [p.name for p in tmp_path.iterdir()] == [".bib-curator.json"]


def test_obsolete_entries_are_removed_and_reported(tmp_path):
    path = tmp_path / ".bib-curator.json"
    original = {"manuscripts": [PAIR], "key_pattern": "^[A-Z]", "checks": ["key-names", "cite-order"],
                "timeout": 7}
    path.write_text(text_of(original), encoding="utf-8")
    report = write_values(path, {"guard_ref": "origin/main"})
    assert report[0] == "removed key_pattern (obsolete)"
    assert report[1].startswith("changed checks:") and '"key-names"' in report[1]
    assert report[2:] == ['added guard_ref: "origin/main"']
    assert json.loads(path.read_text()) == {"manuscripts": [PAIR], "checks": ["cite-order"], "timeout": 7,
                                            "guard_ref": "origin/main"}
    assert load_config(path).obsolete == ()


def test_obsolete_entries_are_removed_even_when_nothing_else_changes(tmp_path):
    path = tmp_path / ".bib-curator.json"
    path.write_text(text_of({"checks": ["key-names"], "key_pattern": "x", "timeout": 7}), encoding="utf-8")
    report = write_values(path, {"timeout": 7})
    assert report[0] == "removed key_pattern (obsolete)"
    assert report[1].startswith("removed checks:") and report[2] == "unchanged timeout"
    assert json.loads(path.read_text()) == {"timeout": 7}


def test_obsolete_values_are_not_written(tmp_path):
    path = tmp_path / ".bib-curator.json"
    write_values(path, {"key_pattern": "x", "checks": ["key-names", "guard"], "timeout": 3})
    assert json.loads(path.read_text()) == {"checks": ["guard"], "timeout": 3}


def test_current_hides_the_obsolete_entries(tmp_path, monkeypatch, capsys):
    (tmp_path / ".bib-curator.json").write_text(
        text_of({"manuscripts": [PAIR], "key_pattern": "x", "checks": ["key-names", "guard"]}))
    monkeypatch.chdir(tmp_path)
    assert main(["config", "current"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"manuscripts": [PAIR], "checks": ["guard"]}
    assert "obsolete" in captured.err
    (tmp_path / ".bib-curator.json").write_text(text_of({"checks": ["key-names"], "key_pattern": "x"}))
    assert main(["config", "current"]) == 0
    assert json.loads(capsys.readouterr().out) == {}


def test_show_has_no_key_pattern_and_warns(tmp_path, monkeypatch, capsys):
    (tmp_path / ".bib-curator.json").write_text(text_of({"manuscripts": [PAIR], "key_pattern": "x"}))
    monkeypatch.chdir(tmp_path)
    assert main(["config", "show"]) == 0
    captured = capsys.readouterr()
    shown = json.loads(captured.out)
    assert "key_pattern" not in shown
    assert shown["checks"] == ["verify-links", "verify-metadata", "cite-order", "guard"]
    assert captured.err.count("warning:") == 1


def test_cli_write(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    values = tmp_path.parent / (tmp_path.name + "-values.json")
    values.write_text(json.dumps({"manuscripts": [PAIR], "timeout": None}))
    assert main(["config", "write", "--values-file", str(values)]) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith("added manuscripts")
    assert (tmp_path / ".bib-curator.json").is_file()
    assert main(["config", "current"]) == 0
    assert json.loads(capsys.readouterr().out) == {"manuscripts": [PAIR]}


def test_cli_write_goes_to_the_nearest_file(tmp_path, monkeypatch, capsys):
    (tmp_path / ".bib-curator.json").write_text(text_of({"timeout": 5}))
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    monkeypatch.chdir(deep)
    values = tmp_path / "values.json"
    values.write_text('{"timeout": 8}')
    assert main(["config", "write", "--values-file", str(values)]) == 0
    assert "changed timeout: 5 -> 8" in capsys.readouterr().out
    assert not (deep / ".bib-curator.json").exists()
    assert json.loads((tmp_path / ".bib-curator.json").read_text()) == {"timeout": 8}


def test_cli_write_refusal_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    values = tmp_path / "values.json"
    values.write_text('{"timeout": "soon"}')
    assert main(["config", "write", "--values-file", str(values)]) == 2
    assert "timeout" in capsys.readouterr().err
    assert not (tmp_path / ".bib-curator.json").exists()
    values.write_text("not json")
    assert main(["config", "write", "--values-file", str(values)]) == 2
    assert main(["config", "write", "--values-file", str(tmp_path / "missing.json")]) == 2


def test_quarto_project_manuscript_is_written(tmp_path):
    path = tmp_path / ".bib-curator.json"
    write_values(path, {"manuscripts": [{"tex": "_quarto.yml", "bib": "references.bib"}]})
    assert load_config(path).manuscripts[0].tex == tmp_path / "_quarto.yml"


def test_kind_from_detect_is_refused(tmp_path):
    path = tmp_path / ".bib-curator.json"
    with pytest.raises(ConfigError, match="exactly 'tex' and 'bib'"):
        write_values(path, {"manuscripts": [{"tex": "_quarto.yml", "bib": "r.bib", "kind": "quarto-project"}]})
    assert not path.exists()
