"""The build: what the wheel and the source distribution hold, and the metadata.

Runs ``uv build`` in a subprocess, which builds with setuptools whatever the project
environment is. It needs ``uv`` (and, the first time, a cached or reachable setuptools);
without ``uv`` the tests are skipped.
"""

import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
VERSION = "0.7.0"
SDIST_FILES = {"README.md", "README-pypi.md", "LICENSE", "NOTICE", "CHANGELOG.md", "pyproject.toml",
               "MANIFEST.in", "PKG-INFO", "setup.cfg"}  # the last three are generated
EXCLUDED = ("commands", "codex", "opencode", "hooks", "skills", "scripts", "quarto", "tests", ".github",
            ".claude-plugin", ".codex-plugin")

pytestmark = pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not on the PATH: nothing to build with")


@pytest.fixture(scope="module")
def dist(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    done = subprocess.run(["uv", "build", "--out-dir", str(out)], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    (wheel,) = out.glob("*.whl")
    (sdist,) = out.glob("*.tar.gz")
    return out, wheel, sdist


@pytest.fixture(scope="module")
def wheel_names(dist):
    with zipfile.ZipFile(dist[1]) as z:
        return z.namelist()


@pytest.fixture(scope="module")
def sdist_names(dist):
    with tarfile.open(dist[2]) as t:
        # Without the top directory, bib_curator-X.Y.Z/.
        return [name.split("/", 1)[1] for name in t.getnames() if "/" in name]


@pytest.fixture(scope="module")
def metadata(dist):
    with zipfile.ZipFile(dist[1]) as z:
        (name,) = [n for n in z.namelist() if n.endswith(".dist-info/METADATA")]
        return z.read(name).decode()


def test_the_files_are_named_after_the_version(dist):
    _, wheel, sdist = dist
    assert wheel.name == f"bib_curator-{VERSION}-py3-none-any.whl"
    assert sdist.name == f"bib_curator-{VERSION}.tar.gz"


def test_the_wheel_has_the_package_and_py_typed(wheel_names):
    assert "bib_curator/py.typed" in wheel_names
    for name in ("__init__", "__main__", "api", "cli", "http", "bib"):
        assert f"bib_curator/{name}.py" in wheel_names
    assert "bib_curator/commands/guard.py" in wheel_names
    assert "bib_curator/sources/crossref.py" in wheel_names
    tops = {name.split("/", 1)[0] for name in wheel_names}
    assert tops == {"bib_curator", f"bib_curator-{VERSION}.dist-info"}
    assert f"bib_curator-{VERSION}.dist-info/entry_points.txt" in wheel_names


def test_the_wheel_has_the_licence_files(wheel_names):
    assert f"bib_curator-{VERSION}.dist-info/licenses/LICENSE" in wheel_names
    assert f"bib_curator-{VERSION}.dist-info/licenses/NOTICE" in wheel_names


def test_the_sdist_holds_only_the_package_and_the_project_files(sdist_names):
    for name in SDIST_FILES - {"MANIFEST.in"}:
        assert name in sdist_names, name
    assert "src/bib_curator/api.py" in sdist_names
    assert "src/bib_curator/py.typed" in sdist_names
    for name in sdist_names:
        top = name.split("/")[0]
        assert top in SDIST_FILES or top == "src", name
        if top == "src":
            assert name in ("src", "src/bib_curator", "src/bib_curator.egg-info") or name.startswith(
                ("src/bib_curator/", "src/bib_curator.egg-info/")), name


def test_the_sdist_has_nothing_of_the_plugin_the_site_or_the_tests(sdist_names):
    for directory in EXCLUDED:
        assert not [n for n in sdist_names if n == directory or n.startswith(directory + "/")], directory
    for name in ("uv.lock", "package.json", ".issue-pilot.json", ".gitignore"):
        assert name not in sdist_names, name
    assert not [n for n in sdist_names if ".quarto" in n or n.endswith((".md", ".json")) and "/" in n], sdist_names


def test_the_metadata_has_the_version_and_the_requirements(metadata):
    assert f"\nVersion: {VERSION}\n" in metadata
    assert "\nName: bib-curator\n" in metadata
    assert "\nLicense-Expression: Apache-2.0\n" in metadata
    assert "\nRequires-Python: >=3.11\n" in metadata
    (bibtexparser,) = re.findall(r"^Requires-Dist: (bibtexparser.*)$", metadata, re.M)
    assert ">=1.4.4" in bibtexparser and "<2" in bibtexparser and "==" not in bibtexparser
    assert re.search(r"^Requires-Dist: pyyaml>=6$", metadata, re.M)


def test_the_metadata_has_the_classifiers_and_the_urls(metadata):
    classifiers = set(re.findall(r"^Classifier: (.*)$", metadata, re.M))
    assert {
        "Development Status :: 4 - Beta",
        "Environment :: Console",
        "Intended Audience :: Science/Research",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3 :: Only",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Topic :: Text Processing :: Markup :: LaTeX",
        "Typing :: Typed",
    } <= classifiers
    urls = dict(re.findall(r"^Project-URL: ([^,]+), (.*)$", metadata, re.M))
    assert urls["Homepage"] == urls["Documentation"] == "https://ingeotec.github.io/bib-curator/"
    assert urls["Repository"] == "https://github.com/INGEOTEC/bib-curator"
    assert urls["Issues"] == "https://github.com/INGEOTEC/bib-curator/issues"
    assert urls["Changelog"] == "https://github.com/INGEOTEC/bib-curator/blob/main/CHANGELOG.md"
    summary = re.search(r"^Summary: (.*)$", metadata, re.M).group(1)
    assert "LaTeX" in summary and "Quarto" in summary and "library" in summary


def test_the_readme_on_pypi_has_no_relative_image_paths(metadata):
    assert "raw.githubusercontent.com/INGEOTEC/bib-curator/main/quarto/logo/bib-curator-logo.svg" in metadata
    assert not re.search(r"""(?:src|srcset)=["'](?!https?://)""", metadata)
    assert "python -m bib_curator" in metadata
    assert "/bib-curator:init" not in metadata


def test_the_installed_package_reports_the_version(dist, tmp_path):
    """The wheel's own code prints the version: from the literal, with no metadata to look up."""
    with zipfile.ZipFile(dist[1]) as z:
        z.extractall(tmp_path)
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(tmp_path)}
    out = subprocess.run([sys.executable, "-c", "import bib_curator, bib_curator.api as a; "
                          "print(bib_curator.__version__, a.__file__)"],
                         capture_output=True, text=True, env=env, cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    version, where = out.stdout.split()
    assert version == VERSION and where.startswith(str(tmp_path))
    out = subprocess.run([sys.executable, "-m", "bib_curator.cli", "--version"], capture_output=True,
                         text=True, env=env, cwd=tmp_path)
    assert out.stdout.strip() == f"bib-curator {VERSION}"
    out = subprocess.run([sys.executable, "-m", "bib_curator", "--version"], capture_output=True,
                         text=True, env=env, cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == f"bib-curator {VERSION}"


def test_twine_check_passes(dist):
    probe = subprocess.run(["uvx", "--offline", "twine", "--version"], capture_output=True, text=True)
    if probe.returncode != 0:
        pytest.skip("twine is not available offline (uvx): the publish workflow checks the files")
    out = subprocess.run(["uvx", "--offline", "twine", "check", str(dist[1]), str(dist[2])],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert out.stdout.count("PASSED") == 2 and "FAILED" not in out.stdout


def test_no_build_output_is_tracked_by_git():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert not [f for f in tracked if f.startswith(("dist/", "build/")) or ".egg-info" in f]
    ignored = (ROOT / ".gitignore").read_text().split()
    assert {"dist/", "build/", "*.egg-info/"} <= set(ignored)
