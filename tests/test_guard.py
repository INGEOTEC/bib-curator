import subprocess

import pytest

from bib_curator.cli import main

ORIGINAL = """@article{Smith2015Data, title = {Data and Law}, doi = {10.1/smith}, year = {2015}}

@article{Wong2015Learning, title = {Learning Things}, year = {2015}}

@misc{Lee2020Deep, title = {Deep Stuff}, year = {2020}}
"""


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "symbolic-ref", "HEAD", "refs/heads/main")  # works on gits without `init -b`
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test")
    git(repo, "config", "commit.gpgsign", "false")
    (repo / "paper").mkdir()
    (repo / "paper" / "refs.bib").write_text(ORIGINAL)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "work")
    return repo


def test_only_added_passes(repo, capsys):
    bib = repo / "paper" / "refs.bib"
    bib.write_text(ORIGINAL + "\n@misc{New2021Thing, title = {New}, year = {2021}}\n")
    assert main(["guard", str(bib)]) == 0
    out = capsys.readouterr().out
    assert "compared with main: 3 entries there, 0 deleted, 0 renamed, 1 added" in out


def test_deleted_fails(repo, capsys):
    bib = repo / "paper" / "refs.bib"
    bib.write_text(ORIGINAL.replace("@misc{Lee2020Deep, title = {Deep Stuff}, year = {2020}}\n", ""))
    assert main(["guard", str(bib)]) == 1
    assert "DELETED Lee2020Deep" in capsys.readouterr().out


@pytest.mark.parametrize(
    "old, new",
    [
        ("@article{Smith2015Data, title = {Data and Law}", "@article{Smith2015DataLaw, title = {Data & law}"),
        ("@article{Wong2015Learning,", "@article{Wong2015LearningThings,"),
    ],
)
def test_renamed_fails(repo, capsys, old, new):
    bib = repo / "paper" / "refs.bib"
    bib.write_text(ORIGINAL.replace(old, new))
    assert main(["guard", str(bib)]) == 1
    out = capsys.readouterr().out
    old_key = old.split("{")[1].split(",")[0]
    new_key = new.split("{")[1].split(",")[0]
    assert f"RENAMED {old_key} -> {new_key}" in out
    assert "DELETED" not in out


def test_rename_matched_by_doi(repo, capsys):
    bib = repo / "paper" / "refs.bib"
    bib.write_text(ORIGINAL.replace("@article{Smith2015Data, title = {Data and Law}",
                                    "@article{Other, title = {Completely different}"))
    assert main(["guard", str(bib)]) == 1
    assert "RENAMED Smith2015Data -> Other" in capsys.readouterr().out


def test_ref_option_and_configuration(repo, monkeypatch, capsys):
    bib = repo / "paper" / "refs.bib"
    git(repo, "commit", "-q", "--allow-empty", "-m", "noop")
    git(repo, "tag", "base")
    bib.write_text("")  # everything deleted
    assert main(["guard", str(bib), "--ref", "base"]) == 1
    (repo / ".bib-curator.json").write_text('{"guard_ref": "base", "manuscripts": '
                                            '[{"tex": "paper/main.tex", "bib": "paper/refs.bib"}]}')
    monkeypatch.chdir(repo / "paper")
    capsys.readouterr()
    assert main(["guard"]) == 1
    assert "compared with base" in capsys.readouterr().out


def test_default_ref_follows_origin_head(repo, capsys):
    git(repo, "update-ref", "refs/remotes/origin/trunk", "main")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    bib = repo / "paper" / "refs.bib"
    assert main(["guard", str(bib)]) == 0
    assert "compared with origin/trunk" in capsys.readouterr().out


def test_new_file_passes(repo, capsys):
    other = repo / "paper" / "new.bib"
    other.write_text("@misc{A, title = {A}}\n")
    assert main(["guard", str(other)]) == 0
    assert "nothing to guard" in capsys.readouterr().out


def test_unknown_ref_is_a_clean_error(repo, capsys):
    assert main(["guard", str(repo / "paper" / "refs.bib"), "--ref", "nope"]) == 1
    err = capsys.readouterr().err
    assert "unknown git ref 'nope'" in err and "Traceback" not in err
