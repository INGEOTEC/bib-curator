"""README-pypi.md is what PyPI shows: written for the Python package, with absolute links.

Standard library only, no network, no ``uv``: the built wheel's metadata is checked
in ``test_packaging.py``.
"""

import inspect
import re
import tomllib
from pathlib import Path

from bib_curator import api
from bib_curator.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent
TEXT = (ROOT / "README-pypi.md").read_text()


def test_pyproject_points_to_the_pypi_readme_and_the_manifest_ships_it():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["readme"] == "README-pypi.md"
    assert (ROOT / "README-pypi.md").is_file()
    assert re.search(r"(?m)^include .*\bREADME-pypi\.md\b", (ROOT / "MANIFEST.in").read_text())


def test_every_cli_subcommand_is_in_the_table():
    parser = build_parser()
    (action,) = [a for a in parser._actions if a.dest == "command"]
    names = set(action.choices)
    assert len(names) >= 13
    for name in names:
        assert re.search(r"(?m)^\| `%s[ `\\]" % re.escape(name), TEXT), name


def test_every_public_api_function_is_listed():
    functions = [n for n in api.__all__ if inspect.isfunction(getattr(api, n))]
    assert len(functions) >= 12
    for name in functions:
        assert f"`{name}(" in TEXT, name


def test_it_is_about_the_package():
    for needle in ("python -m bib_curator", "pip install bib-curator", "from bib_curator import api",
                   "https://ingeotec.github.io/bib-curator/"):
        assert needle in TEXT, needle


def test_it_has_no_relative_links():
    links = re.findall(r"\]\(([^)]+)\)", TEXT)
    assert links
    for link in links:
        assert link.startswith(("http://", "https://")), link
    for value in re.findall(r"""(?:src|srcset|href)=["']([^"']+)["']""", TEXT):
        assert value.startswith(("http://", "https://")), value


def test_it_mentions_the_plugin_only_briefly():
    for needle in ("/plugin install", "copilot plugin install", "/bib-curator:init"):
        assert needle not in TEXT, needle


def test_api_keys_block_shows_python_dash_m_and_uvx_forms():
    # Added by review fix-1 (issue #28).
    assert "python -m bib_curator keys set" in TEXT
    assert "uvx bib-curator keys set" in TEXT
