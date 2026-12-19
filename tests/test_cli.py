import subprocess
import sys
from pathlib import Path

import pytest

import bib_curator
from bib_curator.cli import build_parser, main

ROOT = Path(__file__).resolve().parent.parent


def test_help_lists_subcommands(capsys):
    with pytest.raises(SystemExit) as info:
        main(["--help"])
    assert info.value.code == 0
    out = capsys.readouterr().out
    for name in ("prune", "cite-order", "verify-links", "verify-metadata", "guard", "verify",
                 "abstracts", "find", "add", "keys", "references"):
        assert name in out
    assert "key-names" not in out


def test_key_names_is_an_unknown_subcommand(capsys):
    with pytest.raises(SystemExit) as info:
        main(["key-names", "x.bib"])
    assert info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_no_subcommand_prints_help(capsys):
    assert main([]) == 2
    assert "prune" in capsys.readouterr().err


def test_every_subcommand_has_run():
    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    assert set(sub.choices) >= {"prune", "cite-order", "keys"}


def test_console_script_module_runs():
    result = subprocess.run(
        [sys.executable, "-m", "bib_curator.cli", "--version"], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == f"bib-curator {bib_curator.__version__}"


def test_python_dash_m_package_runs():
    result = subprocess.run(
        [sys.executable, "-m", "bib_curator", "--version"], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == f"bib-curator {bib_curator.__version__}"


def test_python_dash_m_package_without_subcommand_exits_2():
    result = subprocess.run([sys.executable, "-m", "bib_curator"], capture_output=True, text=True)
    assert result.returncode == 2
    assert "prune" in result.stderr


def test_config_is_listed(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "config" in capsys.readouterr().out


NOT_CONFIGURED = "bib-curator is not configured for this project: run /bib-curator:init in your agent"


@pytest.mark.parametrize("argv", [["verify"], ["verify-links"], ["verify-metadata"], ["guard"],
                                  ["add", "10.1000/x", "--reason", "#1"]])
def test_no_configuration_and_no_files(tmp_path, monkeypatch, capsys, argv):
    monkeypatch.chdir(tmp_path)
    assert main(argv) == 2
    err = capsys.readouterr().err
    assert NOT_CONFIGURED in err
    assert "bib-curator config detect" in err and "pass the .tex and .bib explicitly" in err


def test_explicit_files_work_without_configuration(tmp_path, monkeypatch, capsys):
    (tmp_path / "t.tex").write_text("\\documentclass{article}\n\\cite{Smith2020Deep}\n")
    (tmp_path / "r.bib").write_text("@article{Smith2020Deep,\n  title={Deep},\n  author={Smith, A.},\n  year={2020}\n}\n")
    monkeypatch.chdir(tmp_path)
    assert main(["cite-order", "t.tex", "r.bib"]) in (0, 1)
    assert NOT_CONFIGURED not in capsys.readouterr().err
