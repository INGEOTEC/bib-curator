"""``bib_curator.quarto``: ``_quarto.yml`` projects and YAML front matter."""
import shutil
from pathlib import Path

import pytest

from bib_curator import bib, quarto
from bib_curator.config import ConfigError


def make(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root / "_quarto.yml"


def names(project):
    return [d.relative_to(project.root).as_posix() for d in project.documents]


def test_is_project_file():
    assert quarto.is_project_file("a/_quarto.yml") and quarto.is_project_file("_quarto.yaml")
    assert not quarto.is_project_file("_quarto-borrador.yml") and not quarto.is_project_file("a.qmd")


def test_book_chapters_appendices_parts_and_objects(fixtures):
    project = quarto.load_project(fixtures / "quarto_book" / "_quarto.yml")
    assert project.type == "book"
    assert names(project) == ["index.qmd", "chapters/intro.qmd", "chapters/methods.qmd", "chapters/appendix.qmd"]
    assert project.bibliographies == (Path("references.bib"),)
    assert project.root == fixtures / "quarto_book"


def test_book_part_can_be_a_document_and_chapters_can_be_objects(tmp_path):
    path = make(tmp_path, {
        "_quarto.yml": (
            "project: {type: book}\n"
            "book:\n"
            "  chapters:\n"
            "    - index.qmd\n"
            "    - part: part1.qmd\n"
            "      chapters:\n"
            "        - file: a.qmd\n"
            "        - href: b.qmd\n"
            "          text: Bee\n"
            "    - part: A title, not a file\n"
            "      chapters: [c.qmd]\n"
            "    - https://example.org\n"
            "  appendices: [d.qmd, e.md]\n"
        ),
        **{n: "" for n in ("index.qmd", "part1.qmd", "a.qmd", "b.qmd", "c.qmd", "d.qmd", "e.md")},
    })
    assert names(quarto.load_project(path)) == [
        "index.qmd", "part1.qmd", "a.qmd", "b.qmd", "c.qmd", "d.qmd", "e.md"]


def test_book_without_chapters_discovers_its_documents(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "project: {type: book}\n", "b.qmd": "", "a.qmd": "",
                           "_book/x.qmd": "", "_site/y.qmd": ""})
    assert names(quarto.load_project(path)) == ["a.qmd", "b.qmd"]


def test_website_render_with_globs_and_exclusions(fixtures):
    project = quarto.load_project(fixtures / "quarto_site" / "_quarto.yml")
    assert project.type == "website"
    assert names(project) == ["index.qmd", "posts/a-post.qmd", "posts/b-post.qmd", "about.md"]


def test_render_only_exclusions_apply_to_discovery(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "project:\n  render: ['!drafts/*.qmd']\n", "a.qmd": "",
                           "drafts/d.qmd": "", "z/b.qmd": ""})
    assert names(quarto.load_project(path)) == ["a.qmd", "z/b.qmd"]


def test_render_as_a_string(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "project:\n  render: a.qmd\n", "a.qmd": "", "b.qmd": ""})
    assert names(quarto.load_project(path)) == ["a.qmd"]


def test_discovery_skips_underscore_dot_and_output_dir(tmp_path):
    path = make(tmp_path, {
        "_quarto.yml": "project:\n  type: website\n  output-dir: docs\n",
        "index.qmd": "", "notes.md": "", "r.Rmd": "", "t.markdown": "", "readme.txt": "",
        "_partial.qmd": "", "_site/x.qmd": "", ".hidden/x.qmd": "", ".h.qmd": "",
        "docs/rendered.qmd": "", "sub/deeper.qmd": "", "sub/_skip.qmd": "", "sub/_dir/x.qmd": "",
    })
    assert names(quarto.load_project(path)) == ["index.qmd", "notes.md", "r.Rmd", "sub/deeper.qmd", "t.markdown"]


def test_default_site_output_dir_is_skipped(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "project: {type: website}\n", "a.qmd": "", "_site/b.qmd": ""})
    assert names(quarto.load_project(path)) == ["a.qmd"]


def test_notebooks_are_set_aside(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "book:\n  chapters: [a.qmd, nb.ipynb]\n", "a.qmd": "", "nb.ipynb": "{}"})
    project = quarto.load_project(path)
    assert names(project) == ["a.qmd"]
    assert [p.name for p in project.skipped] == ["nb.ipynb"]


@pytest.mark.parametrize("value, expected", [("refs.bib", ["refs.bib"]), ("[a.bib, b.bib]", ["a.bib", "b.bib"]),
                                             ("", []), ("{x: 1}", [])])
def test_bibliography_as_string_or_list(tmp_path, value, expected):
    path = make(tmp_path, {"_quarto.yml": f"bibliography: {value}\n" if value else "title: x\n"})
    assert [b.as_posix() for b in quarto.load_project(path).bibliographies] == expected


def test_expr_tags_are_plain_data(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "bibliography: refs.bib\nformat:\n  html:\n    x: !expr 1 + 1\n", "a.qmd": ""})
    assert quarto.load_project(path).bibliographies == (Path("refs.bib"),)


def test_front_matter_replaces_the_projects_bibliography(fixtures):
    project = quarto.load_project(fixtures / "quarto_book" / "_quarto.yml")
    root = fixtures / "quarto_book"
    assert quarto.document_bibliographies(project, root / "index.qmd") == [root / "references.bib"]
    assert quarto.document_bibliographies(project, root / "chapters" / "intro.qmd") == [
        root / "chapters" / ".." / "other.bib"]
    assert quarto.uses_bibliography(project, root / "index.qmd", root / "references.bib")
    assert not quarto.uses_bibliography(project, root / "chapters" / "intro.qmd", root / "references.bib")
    assert quarto.uses_bibliography(project, root / "chapters" / "intro.qmd", root / "other.bib")


def test_front_matter_bibliography_as_a_list(tmp_path):
    doc = tmp_path / "a.qmd"
    doc.write_text("---\nbibliography:\n  - one.bib\n  - two.bib\n---\n\nText.\n")
    assert quarto.declared_bibliographies(doc) == ["one.bib", "two.bib"]


def test_document_without_any_bibliography_counts_for_every_bib(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "project: {type: default}\n", "a.qmd": "[@x]"})
    project = quarto.load_project(path)
    assert quarto.uses_bibliography(project, tmp_path / "a.qmd", tmp_path / "any.bib")


def test_invalid_yaml(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "project: [unclosed\n"})
    with pytest.raises(ConfigError, match="_quarto.yml: invalid YAML"):
        quarto.load_project(path)


def test_not_a_mapping(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "- a\n- b\n"})
    with pytest.raises(ConfigError, match="expected a mapping"):
        quarto.load_project(path)


def test_missing_chapter_is_named(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "book:\n  chapters: [a.qmd, gone.qmd, also/gone.qmd]\n", "a.qmd": ""})
    with pytest.raises(ConfigError) as info:
        quarto.load_project(path)
    assert "gone.qmd, also/gone.qmd" in str(info.value)
    assert names(quarto.load_project(path, strict=False)) == ["a.qmd"]


def test_unreadable_file(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        quarto.load_project(tmp_path / "_quarto.yml")


def test_front_matter_invalid_yaml(tmp_path):
    doc = tmp_path / "a.qmd"
    doc.write_text("---\ntitle: [unclosed\n---\n\nText\n")
    with pytest.raises(ConfigError, match="a.qmd: invalid YAML in the front matter"):
        quarto.read_front_matter(doc)
    assert quarto.declared_bibliographies(doc) == []


# --- the dispatch of bib.py on a project -------------------------------------------------


def test_project_union_filtered_by_bib(fixtures):
    root = fixtures / "quarto_book"
    keys = bib.extract_cited_keys_in_order(root / "_quarto.yml", root / "references.bib")
    # documents' order, first appearance, the nocite of methods.qmd first within it,
    # and nothing of intro.qmd (it has its own bibliography)
    assert keys == ["alpha2000", "beta2010", "gamma2015", "epsilon2005", "delta2020"]
    assert bib.extract_cited_keys(root / "_quarto.yml", root / "references.bib") == set(keys)


def test_project_with_the_other_bib(fixtures):
    root = fixtures / "quarto_book"
    assert bib.extract_cited_keys_in_order(root / "_quarto.yml", root / "other.bib") == ["own2019", "own2018", "alpha2000"]  # what intro.qmd cites, against its own .bib


def test_project_without_a_bib_reads_every_document(fixtures):
    root = fixtures / "quarto_book"
    keys = bib.extract_cited_keys_in_order(root / "_quarto.yml")
    assert "own2018" in keys and "alpha2000" in keys


def test_project_groups_have_file_and_line(fixtures):
    root = fixtures / "quarto_book"
    groups = bib.citation_groups_in_file(root / "_quarto.yml", root / "references.bib")
    assert [(g.file, g.line, g.keys) for g in groups] == [
        (str(root / "index.qmd"), 3, ["alpha2000", "beta2010"]),
        (str(root / "chapters" / "methods.qmd"), 9, ["delta2020", "beta2010"]),
        (str(root / "chapters" / "appendix.qmd"), 8, ["gamma2015", "beta2010"]),
    ]


def test_project_nocite_star_propagates(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "bibliography: r.bib\nbook:\n  chapters: [a.qmd, b.qmd]\n",
                           "a.qmd": "[@x]\n", "b.qmd": "---\nnocite: '@*'\n---\n\n[@y]\n"})
    assert bib.cited_keys_in_file(path, tmp_path / "r.bib") == ["x", "*", "y"]
    assert bib.extract_cited_keys_in_order(path, tmp_path / "r.bib") == ["x", "y"]


def test_project_document_order_follows_the_project(tmp_path):
    path = make(tmp_path, {"_quarto.yml": "bibliography: r.bib\nbook:\n  chapters: [z.qmd, a.qmd]\n",
                           "z.qmd": "@zed", "a.qmd": "@aye"})
    assert bib.extract_cited_keys_in_order(path, tmp_path / "r.bib") == ["zed", "aye"]


def test_quarto_yaml_spelling(tmp_path):
    (tmp_path / "_quarto.yaml").write_text("bibliography: r.bib\nbook:\n  chapters: [a.qmd]\n")
    (tmp_path / "a.qmd").write_text("@k")
    assert bib.extract_cited_keys(tmp_path / "_quarto.yaml", tmp_path / "r.bib") == {"k"}


def test_fixture_book_copy_is_independent(fixtures, tmp_path):
    shutil.copytree(fixtures / "quarto_book", tmp_path / "b")
    assert bib.extract_cited_keys(tmp_path / "b" / "_quarto.yml", tmp_path / "b" / "references.bib")
