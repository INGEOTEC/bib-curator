"""``config check``, ``show``, ``exclude`` and ``tracking``."""
import json

import pytest

from bib_curator import config
from bib_curator.cli import main
from bib_curator.config import ConfigError
from conftest import git_init, run_git


def configure(root, manuscripts, **more):
    (root / ".bib-curator.json").write_text(json.dumps({"manuscripts": manuscripts, **more}))


def touch(root, *names):
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("")


def test_not_configured(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["config", "check"]) == 2
    err = capsys.readouterr().err
    assert ("bib-curator is not configured for this project (no .bib-curator.json in "
            f"{tmp_path.resolve()} or its parents). Run /bib-curator:init.") in err


def test_valid(tmp_path, monkeypatch, capsys):
    touch(tmp_path, "a.tex", "a.bib", "sub/b.tex")
    configure(tmp_path, [{"tex": "a.tex", "bib": "a.bib"}, {"tex": "sub/b.tex", "bib": "a.bib"}])
    (tmp_path / "sub").mkdir(exist_ok=True)
    monkeypatch.chdir(tmp_path / "sub")  # found from a subdirectory
    assert main(["config", "check"]) == 0
    assert capsys.readouterr().out == f"ok: {(tmp_path / '.bib-curator.json').resolve()}\n"


def test_missing_files_are_all_named(tmp_path, monkeypatch, capsys):
    touch(tmp_path, "a.tex", "a.bib")
    configure(tmp_path, [{"tex": "a.tex", "bib": "a.bib"}, {"tex": "gone.tex", "bib": "a.bib"},
                         {"tex": "a.tex", "bib": "sw/gone.bib"}, {"tex": "gone.tex", "bib": "sw/gone.bib"}])
    monkeypatch.chdir(tmp_path)
    assert main(["config", "check"]) == 2
    err = capsys.readouterr().err
    assert "gone.tex" in err and "sw/gone.bib" in err
    assert err.count("gone.tex") == 1  # named once, not once per manuscript
    assert "a.tex" not in err.replace("gone.tex", "")


def test_no_manuscripts(tmp_path, monkeypatch, capsys):
    (tmp_path / ".bib-curator.json").write_text("{}")
    monkeypatch.chdir(tmp_path)
    assert main(["config", "check"]) == 2
    assert "no manuscripts listed" in capsys.readouterr().err
    configure(tmp_path, [])
    assert main(["config", "check"]) == 2


def test_invalid_file(tmp_path, monkeypatch, capsys):
    (tmp_path / ".bib-curator.json").write_text('{"timeout": -1}')
    monkeypatch.chdir(tmp_path)
    assert main(["config", "check"]) == 2
    assert "timeout" in capsys.readouterr().err
    (tmp_path / ".bib-curator.json").write_text("{nope")
    assert main(["config", "check"]) == 2
    assert "invalid JSON" in capsys.readouterr().err


def test_check_returns_the_path(tmp_path):
    touch(tmp_path, "a.tex", "a.bib")
    configure(tmp_path, [{"tex": "a.tex", "bib": "a.bib"}])
    assert config.check(tmp_path) == (tmp_path / ".bib-curator.json").resolve()
    with pytest.raises(ConfigError, match="Run /bib-curator:init"):
        config.check(tmp_path.parent / "nowhere-configured")


def test_show_includes_defaults(tmp_path, monkeypatch, capsys):
    configure(tmp_path, [{"tex": "a.tex", "bib": "a.bib"}], guard_ref="origin/main")
    monkeypatch.chdir(tmp_path)
    assert main(["config", "show"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["manuscripts"] == [{"tex": "a.tex", "bib": "a.bib"}]
    assert shown["checks"] == list(config.KNOWN_CHECKS)
    assert shown["timeout"] == config.DEFAULT_TIMEOUT and shown["guard_ref"] == "origin/main"
    assert shown["file"] == str((tmp_path / ".bib-curator.json").resolve())


def test_show_and_current_without_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["config", "current"]) == 0
    assert json.loads(capsys.readouterr().out) == {}
    assert main(["config", "show"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["file"] is None and shown["manuscripts"] == []


def test_exclude_is_idempotent(tmp_path, monkeypatch, capsys):
    root = git_init(tmp_path / "p")
    monkeypatch.chdir(root)
    assert main(["config", "exclude", ".bib-curator.json"]) == 0
    assert main(["config", "exclude", ".bib-curator.json"]) == 0
    lines = (root / ".git" / "info" / "exclude").read_text().splitlines()
    assert lines.count(".bib-curator.json") == 1
    assert "already" in capsys.readouterr().out.splitlines()[-1]
    (root / ".bib-curator.json").write_text("{}")
    assert run_git(root, "status", "--porcelain") == ""


def test_exclude_creates_the_file_and_keeps_existing_lines(tmp_path, monkeypatch):
    root = git_init(tmp_path / "p")
    target = root / ".git" / "info" / "exclude"
    target.parent.mkdir(exist_ok=True)
    target.write_text("*.log")  # no trailing newline
    monkeypatch.chdir(root)
    assert main(["config", "exclude", ".bib-curator.json"]) == 0
    assert target.read_text() == "*.log\n.bib-curator.json\n"
    target.unlink()
    assert main(["config", "exclude", ".bib-curator.json"]) == 0
    assert target.read_text() == ".bib-curator.json\n"


def test_exclude_refuses_a_tracked_file(tmp_path, monkeypatch, capsys):
    root = git_init(tmp_path / "p")
    (root / ".bib-curator.json").write_text("{}")
    run_git(root, "add", ".bib-curator.json")
    monkeypatch.chdir(root)
    assert main(["config", "exclude", ".bib-curator.json"]) == 2
    assert "git rm --cached .bib-curator.json" in capsys.readouterr().err
    assert ".bib-curator.json" not in (root / ".git" / "info" / "exclude").read_text()


def test_exclude_outside_git(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["config", "exclude", ".bib-curator.json"]) == 2
    assert "git repository" in capsys.readouterr().err


def test_tracking(tmp_path, monkeypatch, capsys):
    root = git_init(tmp_path / "p")
    (root / ".bib-curator.json").write_text("{}")
    monkeypatch.chdir(root)

    def tracking():
        assert main(["config", "tracking", ".bib-curator.json"]) == 0
        return capsys.readouterr().out.strip()

    assert tracking() == "untracked"
    main(["config", "exclude", ".bib-curator.json"])
    capsys.readouterr()
    assert tracking() == "ignored"
    run_git(root, "add", "-f", ".bib-curator.json")
    assert tracking() == "versioned"


def test_tracking_missing_file_and_no_git(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["config", "tracking", ".bib-curator.json"]) == 0
    assert capsys.readouterr().out.strip() == "untracked"


def test_config_without_action(capsys):
    assert main(["config"]) == 2
    assert "choose an action" in capsys.readouterr().err


def test_quarto_project_manuscript_is_valid(fixtures, tmp_path, monkeypatch, capsys):
    import shutil

    shutil.copytree(fixtures / "quarto_book", tmp_path / "book")
    configure(tmp_path / "book", [{"tex": "_quarto.yml", "bib": "references.bib"}])
    monkeypatch.chdir(tmp_path / "book")
    assert main(["config", "check"]) == 0


def test_quarto_project_with_a_missing_chapter_is_named(fixtures, tmp_path, monkeypatch, capsys):
    import shutil

    shutil.copytree(fixtures / "quarto_book", tmp_path / "book")
    (tmp_path / "book" / "chapters" / "methods.qmd").unlink()
    configure(tmp_path / "book", [{"tex": "_quarto.yml", "bib": "references.bib"}])
    monkeypatch.chdir(tmp_path / "book")
    assert main(["config", "check"]) == 2
    err = capsys.readouterr().err
    assert "chapters/methods.qmd" in err and "do not exist" in err and "Traceback" not in err


def test_quarto_project_with_invalid_yaml(tmp_path, monkeypatch, capsys):
    touch(tmp_path, "references.bib")
    (tmp_path / "_quarto.yml").write_text("book: [unclosed\n")
    configure(tmp_path, [{"tex": "_quarto.yml", "bib": "references.bib"}])
    monkeypatch.chdir(tmp_path)
    assert main(["config", "check"]) == 2
    assert "invalid YAML" in capsys.readouterr().err


def test_missing_quarto_yml_is_a_missing_file(tmp_path, monkeypatch, capsys):
    touch(tmp_path, "references.bib")
    configure(tmp_path, [{"tex": "_quarto.yml", "bib": "references.bib"}])
    monkeypatch.chdir(tmp_path)
    assert main(["config", "check"]) == 2
    assert "_quarto.yml" in capsys.readouterr().err
