"""``bib_curator.config.detect``: the proposal of ``.bib-curator.json`` for a project."""
import json

from bib_curator import config
from bib_curator.cli import main
from bib_curator.config import KNOWN_CHECKS, detect
from conftest import git_init, make_overleaf_project, run_git

MYBIB = "mybibliography.bib"
ROOT_DOCS = ["MCPR2023", "Marked_manuscript", "arXiv-ES", "arXiv-letters-ES", "arXiv-letters", "arXiv", "main",
             "v1-noeditar"]


def expected_pairs():
    pairs = [{"tex": f"{name}.tex", "bib": MYBIB} for name in ROOT_DOCS]
    pairs.append({"tex": "software/CompStats.tex", "bib": "software/CompStats.bib"})
    return sorted(pairs, key=lambda p: (p["tex"], p["bib"]))


def check_overleaf(proposal):
    assert proposal["manuscripts"] == expected_pairs()
    assert len(proposal["manuscripts"]) == 9
    assert all(p["tex"] != "description_of_changess.tex" for p in proposal["manuscripts"])
    assert proposal["unresolved"] == []
    assert proposal["unreferenced_bibs"] == ["references.bib"]
    assert proposal["checks"] == list(KNOWN_CHECKS)


def test_overleaf_layout_with_git(tmp_path):
    root = make_overleaf_project(tmp_path / "p")
    check_overleaf(detect(root))


def test_overleaf_layout_without_git(tmp_path):
    root = make_overleaf_project(tmp_path / "p", git=False)
    proposal = detect(root)
    check_overleaf(proposal)
    assert proposal["guard_ref"] is None


def test_git_uses_tracked_files_only(tmp_path):
    root = make_overleaf_project(tmp_path / "p")
    (root / "scratch.tex").write_text("\\documentclass{article}\n\\bibliography{mybibliography}\n")
    assert all(p["tex"] != "scratch.tex" for p in detect(root)["manuscripts"])
    run_git(root, "add", "scratch.tex")
    assert any(p["tex"] == "scratch.tex" for p in detect(root)["manuscripts"])


def test_walk_skips_hidden_directories(tmp_path):
    root = make_overleaf_project(tmp_path / "p", git=False)
    (root / ".hidden").mkdir()
    (root / ".hidden" / "x.tex").write_text("\\documentclass{article}\n\\bibliography{mybibliography}\n")
    assert all(not p["tex"].startswith(".hidden") for p in detect(root)["manuscripts"])


def test_addbibresource_and_multi_file(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "x.bib").write_text("")
    (root / "a.bib").write_text("")
    (root / "b.bib").write_text("")
    (root / "one.tex").write_text("\\documentclass{article}\n\\addbibresource{x.bib}\n")
    (root / "two.tex").write_text("\\documentclass{article}\n\\addbibresource[label=x]{ x }\n")
    (root / "multi.tex").write_text("\\documentclass{article}\n\\bibliography{ a , b }\n")
    proposal = detect(root)
    assert proposal["manuscripts"] == [
        {"tex": "multi.tex", "bib": "a.bib"},
        {"tex": "multi.tex", "bib": "b.bib"},
        {"tex": "one.tex", "bib": "x.bib"},
        {"tex": "two.tex", "bib": "x.bib"},
    ]
    assert proposal["unreferenced_bibs"] == []


def test_commented_reference_after_percent_but_escaped_percent_counts(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "a.bib").write_text("")
    (root / "b.bib").write_text("")
    (root / "t.tex").write_text(
        "\\documentclass{article}\n50\\% of it \\bibliography{a}\n  % \\bibliography{b}\ntext % \\addbibresource{b.bib}\n")
    proposal = detect(root)
    assert proposal["manuscripts"] == [{"tex": "t.tex", "bib": "a.bib"}]
    assert proposal["unreferenced_bibs"] == ["b.bib"]


def test_unresolved_reference(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "t.tex").write_text("\\documentclass{article}\n\\bibliography{nowhere}\n")
    proposal = detect(root)
    assert proposal["manuscripts"] == []
    assert proposal["unresolved"] == [{"tex": "t.tex", "reference": "nowhere"}]


def test_bib_resolved_from_the_tex_directory_when_not_from_the_root(tmp_path):
    root = tmp_path / "p"
    (root / "paper").mkdir(parents=True)
    (root / "paper" / "refs.bib").write_text("")
    (root / "paper" / "t.tex").write_text("\\documentclass{article}\n\\bibliography{refs}\n")
    assert detect(root)["manuscripts"] == [{"tex": "paper/t.tex", "bib": "paper/refs.bib"}]


def test_root_wins_over_the_tex_directory(tmp_path):
    root = tmp_path / "p"
    (root / "paper").mkdir(parents=True)
    (root / "refs.bib").write_text("")
    (root / "paper" / "refs.bib").write_text("")
    (root / "paper" / "t.tex").write_text("\\documentclass{article}\n\\bibliography{refs}\n")
    assert detect(root)["manuscripts"] == [{"tex": "paper/t.tex", "bib": "refs.bib"}]


def test_guard_ref_without_origin(tmp_path):
    root = git_init(tmp_path / "p")
    assert detect(root)["guard_ref"] is None


def test_guard_ref_with_origin_uses_current_branch(tmp_path):
    root = git_init(tmp_path / "p")
    run_git(root, "checkout", "-q", "-b", "paper")
    run_git(root, "remote", "add", "origin", "https://git@git.overleaf.com/abc")
    assert detect(root)["guard_ref"] == "origin/paper"


def test_guard_ref_follows_origin_head(tmp_path):
    root = git_init(tmp_path / "p")
    run_git(root, "checkout", "-q", "-b", "other")
    run_git(root, "remote", "add", "origin", "https://example.invalid/x.git")
    run_git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    assert detect(root)["guard_ref"] == "origin/trunk"


def test_cli_detect_prints_json_relative_to_the_root(tmp_path, monkeypatch, capsys):
    root = make_overleaf_project(tmp_path / "p")
    (root / ".bib-curator.json").write_text(json.dumps({"timeout": 5}))
    (root / "software").mkdir(exist_ok=True)
    monkeypatch.chdir(root / "software")  # the root is the directory of the existing file
    assert main(["config", "detect"]) == 0
    check_overleaf(json.loads(capsys.readouterr().out))


def test_cli_detect_without_file_uses_the_working_directory(tmp_path, monkeypatch, capsys):
    root = make_overleaf_project(tmp_path / "p", git=False)
    monkeypatch.chdir(root)
    assert main(["config", "detect"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert set(out) == {"manuscripts", "unresolved", "unreferenced_bibs", "guard_ref", "checks"}
    assert config.find_config(root) is None
