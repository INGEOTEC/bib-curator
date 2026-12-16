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
    pairs = [{"tex": f"{name}.tex", "bib": MYBIB, "kind": "latex"} for name in ROOT_DOCS]
    pairs.append({"tex": "software/CompStats.tex", "bib": "software/CompStats.bib", "kind": "latex"})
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
        {"tex": "multi.tex", "bib": "a.bib", "kind": "latex"},
        {"tex": "multi.tex", "bib": "b.bib", "kind": "latex"},
        {"tex": "one.tex", "bib": "x.bib", "kind": "latex"},
        {"tex": "two.tex", "bib": "x.bib", "kind": "latex"},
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
    assert proposal["manuscripts"] == [{"tex": "t.tex", "bib": "a.bib", "kind": "latex"}]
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
    assert detect(root)["manuscripts"] == [{"tex": "paper/t.tex", "bib": "paper/refs.bib", "kind": "latex"}]


def test_root_wins_over_the_tex_directory(tmp_path):
    root = tmp_path / "p"
    (root / "paper").mkdir(parents=True)
    (root / "refs.bib").write_text("")
    (root / "paper" / "refs.bib").write_text("")
    (root / "paper" / "t.tex").write_text("\\documentclass{article}\n\\bibliography{refs}\n")
    assert detect(root)["manuscripts"] == [{"tex": "paper/t.tex", "bib": "refs.bib", "kind": "latex"}]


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


# --- Quarto and Pandoc ---------------------------------------------------------------------


def copy_fixture(fixtures, name, tmp_path, git=False):
    import shutil

    root = tmp_path / name
    shutil.copytree(fixtures / name, root)
    if git:
        git_init(root)
        run_git(root, "add", "-A")
        run_git(root, "commit", "-q", "-m", "x")
    return root


def test_quarto_book_is_one_manuscript_plus_the_chapter_with_its_own_bib(fixtures, tmp_path):
    proposal = detect(copy_fixture(fixtures, "quarto_book", tmp_path))
    assert proposal["manuscripts"] == [
        {"tex": "_quarto.yml", "bib": "references.bib", "kind": "quarto-project"},
        {"tex": "chapters/intro.qmd", "bib": "other.bib", "kind": "pandoc"},
    ]
    assert proposal["unresolved"] == []
    assert proposal["unreferenced_bibs"] == []  # both .bib files are used
    assert "skipped" not in proposal  # only listed when something was set aside
    # neither _book/ignored.qmd (ghost.bib) nor the _quarto-borrador.yml profile
    assert all("_book" not in m["tex"] and "borrador" not in m["tex"] for m in proposal["manuscripts"])


def test_quarto_book_with_git_is_the_same(fixtures, tmp_path):
    root = copy_fixture(fixtures, "quarto_book", tmp_path, git=True)
    assert detect(root)["manuscripts"] == detect(copy_fixture(fixtures, "quarto_book", tmp_path / "n"))["manuscripts"]


def test_quarto_site(fixtures, tmp_path):
    proposal = detect(copy_fixture(fixtures, "quarto_site", tmp_path))
    assert proposal["manuscripts"] == [{"tex": "_quarto.yml", "bib": "site.bib", "kind": "quarto-project"}]


def test_project_unresolved_and_notebooks_and_non_bibtex(tmp_path):
    (tmp_path / "_quarto.yml").write_text(
        "bibliography: [missing.bib, refs.json]\nbook:\n  chapters: [a.qmd, nb.ipynb]\n")
    (tmp_path / "a.qmd").write_text("---\nbibliography: own.bib\n---\n")
    (tmp_path / "nb.ipynb").write_text("{}")
    proposal = detect(tmp_path)
    assert proposal["manuscripts"] == []
    assert {"tex": "_quarto.yml", "reference": "missing.bib"} in proposal["unresolved"]
    assert {"tex": "a.qmd", "reference": "own.bib"} in proposal["unresolved"]
    skipped = {(item["path"], item["reason"]) for item in proposal["skipped"]}
    assert ("nb.ipynb", "notebooks are not read") in skipped
    assert any(path == "_quarto.yml" and "not a BibTeX file" in reason for path, reason in skipped)


def test_chapter_bib_equal_to_the_projects_adds_nothing(tmp_path):
    (tmp_path / "_quarto.yml").write_text("bibliography: refs.bib\nbook:\n  chapters: [a.qmd]\n")
    (tmp_path / "a.qmd").write_text("---\nbibliography: refs.bib\n---\n")
    (tmp_path / "refs.bib").write_text("")
    assert detect(tmp_path)["manuscripts"] == [{"tex": "_quarto.yml", "bib": "refs.bib", "kind": "quarto-project"}]


def test_invalid_quarto_yml_is_skipped_not_fatal(tmp_path):
    (tmp_path / "_quarto.yml").write_text("project: [unclosed\n")
    proposal = detect(tmp_path)
    assert proposal["manuscripts"] == []
    assert proposal["skipped"][0]["path"] == "_quarto.yml" and "invalid YAML" in proposal["skipped"][0]["reason"]


def test_missing_chapter_does_not_stop_detection(tmp_path):
    (tmp_path / "_quarto.yml").write_text("bibliography: refs.bib\nbook:\n  chapters: [a.qmd, gone.qmd]\n")
    (tmp_path / "a.qmd").write_text("")
    (tmp_path / "refs.bib").write_text("")
    assert detect(tmp_path)["manuscripts"] == [{"tex": "_quarto.yml", "bib": "refs.bib", "kind": "quarto-project"}]


def test_standalone_pandoc_documents(tmp_path):
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper" / "a.qmd").write_text("---\nbibliography: [one.bib, two.bib]\n---\n\ntext\n")
    (tmp_path / "paper" / "one.bib").write_text("")
    (tmp_path / "two.bib").write_text("")
    (tmp_path / "b.md").write_text("---\nbibliography: two.bib\n---\n")
    (tmp_path / "c.Rmd").write_text("---\nbibliography: two.bib\n---\n")
    (tmp_path / "no-bib.md").write_text("---\ntitle: x\n---\n")
    (tmp_path / "plain.md").write_text("no front matter\n")
    (tmp_path / "_book").mkdir()
    (tmp_path / "_book" / "out.md").write_text("---\nbibliography: two.bib\n---\n")
    (tmp_path / "_freeze").mkdir()
    (tmp_path / "_freeze" / "out.qmd").write_text("---\nbibliography: two.bib\n---\n")
    (tmp_path / "unused.bib").write_text("")
    proposal = detect(tmp_path)
    assert proposal["manuscripts"] == [
        {"tex": "b.md", "bib": "two.bib", "kind": "pandoc"},
        {"tex": "c.Rmd", "bib": "two.bib", "kind": "pandoc"},
        {"tex": "paper/a.qmd", "bib": "paper/one.bib", "kind": "pandoc"},
        {"tex": "paper/a.qmd", "bib": "two.bib", "kind": "pandoc"},
    ]
    assert proposal["unreferenced_bibs"] == ["unused.bib"]


def test_latex_and_quarto_side_by_side(tmp_path):
    (tmp_path / "main.tex").write_text("\\documentclass{article}\n\\bibliography{refs}\n")
    (tmp_path / "refs.bib").write_text("")
    (tmp_path / "notes.qmd").write_text("---\nbibliography: refs.bib\n---\n")
    assert detect(tmp_path)["manuscripts"] == [
        {"tex": "main.tex", "bib": "refs.bib", "kind": "latex"},
        {"tex": "notes.qmd", "bib": "refs.bib", "kind": "pandoc"},
    ]


def test_cli_detect_on_a_book_prints_kind(fixtures, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(copy_fixture(fixtures, "quarto_book", tmp_path))
    assert main(["config", "detect"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["manuscripts"][0] == {"tex": "_quarto.yml", "bib": "references.bib", "kind": "quarto-project"}
