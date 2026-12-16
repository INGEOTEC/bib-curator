"""``bib-curator review`` end to end on the synthetic manuscript, with a fake HTTP opener."""

import json
import shutil
from pathlib import Path

import pytest

from bib_curator import bib, http
from bib_curator.cli import main
from fakeweb import FakeWeb, cr_item

FIXTURE = Path(__file__).parent / "fixtures" / "manuscripts" / "review.md"
LECUN_ABSTRACT = "Deep learning allows computational models to learn representations of data."


@pytest.fixture
def document(tmp_path):
    path = tmp_path / "paper.md"
    shutil.copy(FIXTURE, path)
    return path


def canned() -> FakeWeb:
    """Answers for the ten references of the fixture; see the comments for each outcome."""
    fake = FakeWeb()
    # [1] arXiv id -> verified (arXiv cannot say where it was published)
    fake.arxiv["1706.03762"] = ("Attention is all you need", "Ashish", "Vaswani", 2017, "Noam Shazeer",
                                "Niki Parmar", "Jakob Uszkoreit", "Llion Jones", "Aidan Gomez", "Lukasz Kaiser")
    # [2] DOI known to CrossRef -> verified, with an abstract
    fake.crossref["10.1038/nature14539"] = cr_item("Deep learning", "LeCun", "Yann", 2015, "10.1038/nature14539",
                                                   "Nature", more=[("Bengio", "Yoshua"), ("Hinton", "Geoffrey")])
    fake.abstracts["10.1038/nature14539"] = LECUN_ABSTRACT
    # [3] arXiv id and arXiv DOI -> verified
    fake.arxiv["1810.04805"] = ("BERT: Pre-training of deep bidirectional transformers for language understanding",
                                "Jacob", "Devlin", 2018, "Ming-Wei Chang", "Kenton Lee", "Kristina Toutanova")
    # [4] DOI of DataCite -> unverified-metadata
    fake.agencies["10.1007/978-94-024-0881-2_17"] = "DataCite"
    # [5] DOI nobody knows -> not-found, never searched by title
    # [6] no identifier, the only candidate has another title -> not-found
    fake.searches.append(("Okafor", [cr_item("A quite different paper", "Okafor", "Nkem", 2018, "10.1000/other",
                                             "Law Journal")]))
    # [7] found by title in CrossRef, but the venue differs -> mismatch
    fake.searches.append(("generative classifiers", [cr_item(
        "On discriminative vs. generative classifiers", "Ng", "Andrew", 2001, "10.1000/ng", "A Different Venue",
        kind="proceedings-article", more=[("Jordan", "Michael")])]))
    # [8] found by title in OpenAlex after CrossRef fails -> verified
    fake.openalex.append(("few-shot learners", [{
        "title": "Language models are few-shot learners", "publication_year": 2020,
        "doi": "https://doi.org/10.5555/brown", "type": "article",
        "authorships": [{"author": {"display_name": n}} for n in ("Tom Brown", "Benjamin Mann", "Nick Ryder")],
        "primary_location": {"source": {"display_name": "Advances in Neural Information Processing Systems"}}}]))
    # [9] the only candidate is two years off -> not-found
    fake.searches.append(("Lopez", [cr_item("Evaluating annotation tools", "Lopez García", "M", 2024, "10.1000/lg",
                                            "Some Venue")]))
    # [10] CrossRef does not answer -> error, and the run goes on
    fake.failing["~Is+it+enough"] = "timeout"
    return fake


@pytest.fixture
def fake():
    fake = canned()
    http.set_opener(fake)
    return fake


def statuses(data):
    return {r["number"]: r["status"] for r in data["references"]}


def run_json(capsys, *argv):
    code = main(["review", *argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_statuses_and_exit_code(document, fake, capsys):
    code, data = run_json(capsys, str(document))
    assert code == 1
    assert statuses(data) == {1: "verified", 2: "verified", 3: "verified", 4: "unverified-metadata",
                              5: "not-found", 6: "not-found", 7: "mismatch", 8: "verified", 9: "not-found",
                              10: "error"}
    assert data["totals"] == {"references": 10, "verified": 4, "mismatch": 1, "broken-link": 0,
                              "unverified-metadata": 1, "not-found": 3, "error": 1}
    assert data["section"]["heading"] == "References"


def test_generated_bib(document, fake, capsys):
    main(["review", str(document)])
    path = document.with_suffix(".bib")
    text = path.read_text(encoding="utf-8")
    entries = bib.load_bibliography(path).entries
    keys = [e["ID"] for e in entries]
    assert keys == ["Vaswani2017AttentionNeed", "LeCun2015DeepLearning", "Devlin2018BERTUnderstanding",
                    "Ng2001DiscriminativeClassifiers", "Brown2020LanguageLearners"]
    by_key = {e["ID"]: e for e in entries}
    assert by_key["LeCun2015DeepLearning"]["doi"] == "10.1038/nature14539"
    assert by_key["LeCun2015DeepLearning"]["abstract"] == LECUN_ABSTRACT
    # each entry sits under its comment with the original text
    assert "\n% [2] LeCun Y, Bengio Y, Hinton G. Deep learning. Nature. 2015;521(7553):436–44." in text
    assert text.index("% [2] ") < text.index("@article{LeCun2015DeepLearning") < text.index("% [7] ")
    # what was not found goes at the end as comments, never as entries
    tail = text[text.index("% UNVERIFIED METADATA [4]"):]
    assert tail.index("% NOT FOUND [5]") < tail.index("% NOT FOUND [6]") < tail.index("% NOT FOUND [9]")
    assert text.index("@inproceedings{Ng2001DiscriminativeClassifiers") < text.index("% UNVERIFIED METADATA [4]")
    assert "% UNVERIFIED METADATA [4] Gupta A, Rao P." in tail
    assert "% NOT FOUND [5] Moreau C, Dubois L, Perrin S." in tail
    assert "% NOT FOUND [6] Okafor N, Smith J." in tail
    assert "% NOT FOUND [9] Lopez García M" in tail
    assert "% NOT CHECKED [10] Smith J." in tail
    assert "@" not in tail
    assert "Moreau" not in "".join(e.get("author", "") for e in entries)


def test_comment_is_cut_at_200_characters(tmp_path, fake):
    path = tmp_path / "long.md"
    path.write_text("## References\n\n1. LeCun Y. Deep learning. Nature. 2015. doi:10.1038/nature14539 " + "x" * 300
                    + "\n", encoding="utf-8")
    main(["review", str(path)])
    (comment,) = [line for line in path.with_suffix(".bib").read_text().splitlines() if line.startswith("% [1]")]
    assert len(comment) == len("% [1] ") + 200


def test_report_text(document, fake, capsys):
    assert main(["review", str(document)]) == 1
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0] == f'review: lines 19-40 of {document} (heading "References"), 10 references'
    table = lines[1:lines.index("")]
    row = {line.split()[0]: line for line in table if line.startswith("[")}
    assert "verified" in row["[2]"] and "LeCun2015DeepLearning" in row["[2]"] and "CrossRef" in row["[2]"]
    assert "[5]*" in row  # its number was inferred
    assert "unverified-metadata" in row["[4]"] and "DataCite" in row["[4]"]
    assert "not-found" in row["[5]*"] and "DOI not registered" in row["[5]*"]
    assert "mismatch" in row["[7]"]
    assert "error" in row["[10]"]
    # mismatches are printed like verify-metadata: ours vs the source's
    assert "       MISMATCH venue" in lines
    assert any(line.strip().startswith("ours:") and "Advances in Neural Information Processing Systems" in line
               for line in lines)
    assert any(line.strip().startswith("CrossRef:") and "A Different Venue" in line for line in lines)
    # the Not found block: number, original text, what was tried, best candidate
    block = out[out.index("Not found (3):"):]
    assert "[5] Moreau C, Dubois L, Perrin S. Do small models generalise?" in block
    assert "reason: DOI not registered" in block
    assert "tried: CrossRef DOI 10.1000/synthetic.2020.12; registration agency of 10.1000/synthetic.2020.12" in block
    assert "tried: CrossRef bibliographic search; OpenAlex title search; arXiv title search" in block
    assert "best candidate: A quite different paper (2018), doi:10.1000/other [CrossRef], rejected: title differs" in block
    assert "rejected: year differs (2018 vs 2024)" not in block  # [9] is 2021 vs 2024
    assert "rejected: year differs (2021 vs 2024)" in block
    assert "Errors (not checked) (1):" in out and "CrossRef did not answer in time" in out
    assert "10 references: 4 verified, 1 mismatch, 0 broken-link, 1 unverified-metadata, 3 not-found, 1 error" in out
    assert f"5 entries written to {document.with_suffix('.bib')} (3 with an abstract)" in out


def test_json_report_details(document, fake, capsys):
    code, data = run_json(capsys, str(document))
    by = {r["number"]: r for r in data["references"]}
    assert data["bib"] == str(document.with_suffix(".bib"))
    assert by[2]["key"] == "LeCun2015DeepLearning" and by[2]["source"] == "CrossRef" and by[2]["abstract"]
    assert by[2]["link"] == {"identifier": "doi:10.1038/nature14539", "status": "302", "ok": True}
    assert by[7]["findings"][0]["field"] == "venue" and by[7]["findings"][0]["source"] == "CrossRef"
    assert by[5]["reason"] == "DOI not registered" and by[5]["key"] is None
    assert by[6]["best_candidate"]["title"] == "A quite different paper"
    assert by[4]["doi"] == "10.1007/978-94-024-0881-2_17" and by[4]["key"] is None
    assert by[10]["reason"] and "CrossRef" in by[10]["reason"]
    assert by[1]["raw"].startswith("Vaswani A")


def test_stdout_is_only_the_json(document, fake, capsys):
    main(["review", str(document), "--json"])
    captured = capsys.readouterr()
    json.loads(captured.out)
    assert "review: [1]" in captured.err  # progress goes to stderr


def test_refuses_to_overwrite_before_any_request(document, fake, capsys):
    bib_path = document.with_suffix(".bib")
    bib_path.write_text("@misc{Mine, title={Mine}}\n")
    assert main(["review", str(document)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert fake.requests == []
    assert bib_path.read_text() == "@misc{Mine, title={Mine}}\n"


def test_overwrite_and_out(document, fake, tmp_path):
    bib_path = document.with_suffix(".bib")
    bib_path.write_text("old\n")
    main(["review", str(document), "--overwrite"])
    assert "old" not in bib_path.read_text() and "LeCun2015DeepLearning" in bib_path.read_text()
    other = tmp_path / "sub" / "out.bib"
    other.parent.mkdir()
    main(["review", str(document), "--out", str(other)])
    assert "LeCun2015DeepLearning" in other.read_text()
    assert sorted(p.name for p in other.parent.iterdir()) == ["out.bib"]  # no temporary file left


def test_no_abstracts(document, fake):
    main(["review", str(document), "--no-abstracts"])
    assert "abstract" not in document.with_suffix(".bib").read_text()
    assert fake.urls("https://api.openalex.org/works/doi:") == []


def test_abstracts_are_asked_by_default(document, fake):
    main(["review", str(document)])
    assert fake.urls("https://api.openalex.org/works/doi:10.1038")


def test_no_section_is_a_usage_error_without_requests(tmp_path, fake, capsys):
    path = tmp_path / "x.md"
    path.write_text("# Title\n\nNothing.\n", encoding="utf-8")
    assert main(["review", str(path)]) == 2
    assert "no references section" in capsys.readouterr().err
    assert fake.requests == [] and not path.with_suffix(".bib").exists()


def test_all_verified_exits_zero(tmp_path, fake, capsys):
    path = tmp_path / "ok.md"
    path.write_text("## References\n\n1. LeCun Y, Bengio Y, Hinton G. Deep learning. Nature. 2015;521(7553):436–44. "
                    "doi:10.1038/nature14539\n", encoding="utf-8")
    assert main(["review", str(path)]) == 0
    assert "1 references: 1 verified, 0 mismatch" in capsys.readouterr().out


def test_unverified_metadata_alone_exits_zero(tmp_path, fake):
    path = tmp_path / "dc.md"
    path.write_text("## References\n\n1. Gupta A, Rao P. Exploring models in practice. In: Book. Cham: Springer; 2019. "
                    "doi:10.1007/978-94-024-0881-2\\_17\n", encoding="utf-8")
    assert main(["review", str(path)]) == 0


def test_mismatch_year_and_title(tmp_path, fake, capsys):
    path = tmp_path / "bad.md"
    path.write_text("## References\n\n1. LeCun Y, Bengio Y, Hinton G. Deeper learning. Nature. 2012;521:436–44. "
                    "doi:10.1038/nature14539\n", encoding="utf-8")
    code, data = run_json(capsys, str(path))
    assert code == 1
    (ref,) = data["references"]
    assert ref["status"] == "mismatch"
    assert {f["field"]: (f["ours"], f["theirs"]) for f in ref["findings"]} == {
        "title": ("Deeper learning", "Deep learning"), "year": ("2012", "2015")}


def test_broken_link(tmp_path, fake, capsys):
    fake.broken.add("10.1038/nature14539")
    path = tmp_path / "b.md"
    path.write_text("## References\n\n1. LeCun Y, Bengio Y, Hinton G. Deep learning. Nature. 2015. "
                    "doi:10.1038/nature14539\n", encoding="utf-8")
    code, data = run_json(capsys, str(path))
    assert code == 1 and data["references"][0]["status"] == "broken-link"
    assert data["references"][0]["link"]["status"] == "404"
    # the entry is still written: the work was found
    assert "LeCun2015DeepLearning" in path.with_suffix(".bib").read_text()


def test_network_error_on_one_reference_does_not_abort(document, fake, capsys):
    fake.failing["https://api.crossref.org/works/10.1038"] = "timeout"
    code, data = run_json(capsys, str(document))
    st = statuses(data)
    assert st[2] == "error" and st[1] == "verified" and st[8] == "verified" and st[7] == "mismatch"
    assert code == 1


def test_needs_no_configuration_but_uses_it_when_present(document, fake, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["review", str(document), "--no-abstracts"]) == 1  # no .bib-curator.json here
    (tmp_path / ".bib-curator.json").write_text(json.dumps({"timeout": 7, "sources": ["crossref"]}))
    document.with_suffix(".bib").unlink()
    assert main(["review", str(document)]) == 1
    assert fake.urls("https://api.openalex.org/works/doi:") == []  # 'sources' = crossref only


def test_review_is_listed(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "review" in capsys.readouterr().out
