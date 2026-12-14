import json
import subprocess
import sys
import tomllib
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
    for name in ("prune", "cite-order", "keys"):
        assert name in out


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


def test_versions_are_equal():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == plugin["version"] == bib_curator.__version__

