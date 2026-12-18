"""The workflow that publishes to PyPI: its structure, since it cannot be run here.

It is parsed, never run: running it would publish. Nothing in this module touches
PyPI, a secret or GitHub.
"""

import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
PUBLISH = WORKFLOWS / "publish-pypi.yml"
TEXT = PUBLISH.read_text()


@pytest.fixture(scope="module")
def workflow():
    return yaml.safe_load(TEXT)


@pytest.fixture(scope="module")
def steps(workflow):
    return workflow["jobs"]["publish"]["steps"]


def commands(steps):
    """Every command line of every ``run`` step, in order, as (step index, line)."""
    return [(i, line.strip()) for i, step in enumerate(steps) for line in step.get("run", "").splitlines()]


def index_of(steps, command):
    found = [i for i, line in commands(steps) if line.startswith(command)]
    assert found, command
    return found[0]


def test_it_is_named_and_runs_only_by_hand(workflow):
    assert workflow["name"] == "Publish to PyPI"
    triggers = workflow.get("on", workflow.get(True))  # YAML 1.1 reads `on` as True
    assert triggers == {"workflow_dispatch": None}  # no push, no release, no tag, no inputs


def test_concurrency_does_not_cancel_a_publish(workflow):
    assert workflow["concurrency"] == {"group": "publish-${{ github.ref_name }}", "cancel-in-progress": False}


def test_permissions_are_read_only(workflow):
    assert workflow["permissions"] == {"contents": "read"}


def test_it_is_one_job_on_ubuntu(workflow):
    assert list(workflow["jobs"]) == ["publish"]
    assert workflow["jobs"]["publish"]["runs-on"] == "ubuntu-latest"


def test_build_then_check_then_upload_in_that_order(steps):
    install = index_of(steps, "pip install build twine")
    build = index_of(steps, "python -m build")
    check = index_of(steps, "twine check dist/*")
    upload = index_of(steps, "twine upload --skip-existing dist/*")
    assert install < build < check < upload
    assert upload == max(i for i, _ in commands(steps))  # nothing runs after the upload


def test_twine_upload_is_the_only_upload_and_it_skips_existing_files(steps):
    uploads = [line for _, line in commands(steps) if "twine upload" in line]
    assert uploads == ["twine upload --skip-existing dist/*"]


def test_the_upload_uses_the_token_and_the_twine_secret_only(steps):
    (upload,) = [s for s in steps if "twine upload" in s.get("run", "")]
    assert upload["env"] == {"TWINE_USERNAME": "__token__", "TWINE_PASSWORD": "${{ secrets.TWINE }}"}
    assert re.findall(r"secrets\.(\w+)", TEXT) == ["TWINE"]  # no other secret appears, anywhere
    assert "TWINE" not in "".join(s.get("run", "") for s in steps).replace("TWINE_", "")  # never echoed


def test_the_token_is_not_given_to_any_other_step(steps):
    carriers = [s["name"] for s in steps if "TWINE_PASSWORD" in s.get("env", {})]
    assert carriers == ["Upload to PyPI"]


def test_a_tag_check_fails_without_the_version_tag_and_builds_the_tag(steps):
    check = next(s for s in steps if s.get("name") == "Check the version and the tag")
    run = check["run"]
    assert 'tag="v$version"' in run
    assert 'git rev-parse -q --verify "refs/tags/$tag"' in run
    assert "does not exist" in run and "Merge the version bump first" in run and "Release workflow" in run
    assert "exit 1" in run
    assert 'git merge-base --is-ancestor "$tag" HEAD' in run
    assert 'git checkout --quiet "$tag"' in run  # the released commit is what is built
    assert "ast" in run and "__version__" in run and "import bib_curator" not in run  # read, not imported
    # ... and it runs before anything is built.
    assert steps.index(check) < index_of(steps, "python -m build")


def test_the_checkout_has_the_tags(steps):
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["fetch-depth"] == 0


def test_the_built_files_are_checked_against_the_version(steps):
    check = next(s for s in steps if s.get("name", "").startswith("Check that the files are"))
    assert "bib_curator-${VERSION}-py3-none-any.whl" in check["run"]
    assert "bib_curator-${VERSION}.tar.gz" in check["run"]
    assert steps.index(check) < index_of(steps, "twine check")


def test_the_python_is_3_12(steps):
    setup = next(s for s in steps if s.get("uses", "").startswith("actions/setup-python@"))
    assert setup["with"]["python-version"] == "3.12"


def test_the_actions_run_on_node_24(steps):
    """checkout and setup-python at v7 or newer: the older majors run on Node.js 20."""
    for prefix in ("actions/checkout@", "actions/setup-python@"):
        (uses,) = [s["uses"] for s in steps if s.get("uses", "").startswith(prefix)]
        assert int(re.match(r"v(\d+)", uses.split("@")[1]).group(1)) >= 7, uses


def test_nothing_else_publishes_to_pypi():
    for path in sorted(WORKFLOWS.glob("*.y*ml")):
        if path == PUBLISH:
            continue
        text = path.read_text()
        assert "twine" not in text and "uv publish" not in text and "pypi" not in text.lower(), path.name
        assert "secrets.TWINE" not in text, path.name


def test_a_release_does_not_trigger_the_publish():
    """release.yml tags and releases; no workflow chains into the publish one."""
    for path in WORKFLOWS.glob("*.y*ml"):
        assert "publish-pypi" not in path.read_text() or path == PUBLISH, path.name
    release = yaml.safe_load((WORKFLOWS / "release.yml").read_text())
    assert "workflow_run" not in release.get("on", release.get(True))


def test_the_repository_has_no_workflow_that_uses_trusted_publishing():
    assert "id-token" not in TEXT and "pypa/gh-action-pypi-publish" not in TEXT


def test_the_header_comment_says_it_is_manual_and_where_the_secret_lives():
    header = TEXT.split("name: Publish to PyPI")[0]
    assert "MANUAL" in header and "gh workflow run publish-pypi.yml --ref main" in header
    assert "ORGANIZATION secret" in header and "must not be created" in header


def test_the_version_step_behaves_in_a_repository(tmp_path):
    """Run the version/tag step itself in a throwaway repository: no tag, no publish; a tag, it
    checks the tag out. (It only reads files and runs git here; PyPI is never involved.)"""
    workflow = yaml.safe_load(TEXT)
    script = next(s["run"] for s in workflow["jobs"]["publish"]["steps"]
                  if s.get("name") == "Check the version and the tag")
    repo = tmp_path / "repo"
    (repo / "src" / "bib_curator").mkdir(parents=True)
    env = {"PATH": __import__("os").environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_CONFIG_SYSTEM": "/dev/null", "GITHUB_ENV": str(tmp_path / "env"), "GITHUB_REF_NAME": "main",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@e"}

    def git(*args):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)

    def step():
        return subprocess.run(["bash", "-e", "-c", script], cwd=repo, env=env, capture_output=True, text=True)

    (tmp_path / "env").write_text("")
    init = repo / "src" / "bib_curator" / "__init__.py"
    init.write_text('"""x"""\n\n__version__ = "0.6.0"\n')
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "a")
    tagged = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, env=env, capture_output=True,
                            text=True).stdout.strip()

    out = step()  # the version is not tagged: refuses
    assert out.returncode == 1 and "the tag v0.6.0 does not exist" in out.stdout
    assert (tmp_path / "env").read_text() == ""

    git("tag", "-a", "v0.6.0", "-m", "x")
    init.write_text(init.read_text() + "# a later commit\n")
    git("commit", "-qam", "b")
    out = step()  # tagged, and main is past the tag: builds the tag
    assert out.returncode == 0, out.stdout + out.stderr
    assert (tmp_path / "env").read_text() == "VERSION=0.6.0\n"
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, env=env, capture_output=True,
                          text=True).stdout.strip()
    assert head == tagged
    assert "later commit" not in init.read_text()
