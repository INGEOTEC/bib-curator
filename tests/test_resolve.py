"""resolve.py: the acceptance rule and the order of lookups (offline, fake opener)."""

import pytest

from bib_curator import http
from bib_curator.references import RawReference, Reference, parse_reference
from bib_curator.resolve import ERROR, FOUND, NOT_FOUND, UNVERIFIED, accept, resolve
from bib_curator.sources import Record, crossref
from fakeweb import FakeWeb, cr_item


def reference(text, number=1):
    return parse_reference(RawReference(number, text))


@pytest.fixture
def fake():
    fake = FakeWeb()
    http.set_opener(fake)
    return fake


def record(title="Deep learning", year=2015, family="LeCun", subtitle=""):
    return Record(source="CrossRef", title=title, subtitle=subtitle, authors=[family], years=[year])


# --- accept ---------------------------------------------------------------------


def test_accept_same_title():
    ref = reference("LeCun Y, Bengio Y. Deep learning. Nature. 2015.")
    assert accept(ref, record()) == (True, "")
    assert accept(ref, record(title="DEEP  Learning!"))[0]


def test_accept_title_plus_subtitle():
    ref = reference("LeCun Y. Deep learning: a review of everything. Nature. 2015.")
    assert accept(ref, record(subtitle="a review of everything"))[0]
    ref = reference("LeCun Y. Deep learning. Nature. 2015.")
    assert accept(ref, record(subtitle="a review of everything"))[0]


def test_accept_year_one_apart_but_not_two():
    ref = reference("LeCun Y. Deep learning. Nature. 2015.")
    assert accept(ref, record(year=2016))[0]
    assert accept(ref, record(year=2014))[0]
    ok, why = accept(ref, record(year=2017))
    assert not ok and "year differs (2015 vs 2017)" in why


def test_accept_unknown_year_is_not_a_reason_to_reject():
    ref = reference("LeCun Y. Deep learning. Nature.")
    assert ref.year is None
    assert accept(ref, record(year=2030))[0]
    assert accept(reference("LeCun Y. Deep learning. 2015."), Record(source="x", title="Deep learning"))[0]


def test_accept_rejects_a_different_title():
    ok, why = accept(reference("LeCun Y. Deep learning. Nature. 2015."), record(title="Shallow learning"))
    assert (ok, why) == (False, "title differs")


def test_accept_rejects_a_different_first_author():
    ok, why = accept(reference("LeCun Y. Deep learning. Nature. 2015."), record(family="Hinton"))
    assert not ok and "first author differs (LeCun vs Hinton)" in why


def test_accept_first_author_with_a_compound_family_name():
    ref = reference("Lopez García M. Deep learning. Nature. 2015.")
    assert accept(ref, record(family="García"))[0]


def test_accept_needs_a_title():
    ok, why = accept(Reference(number=1, raw="just some words 2015"), record())
    assert not ok and "no title" in why


# --- resolve --------------------------------------------------------------------


def test_known_doi(fake):
    fake.crossref["10.1038/nature14539"] = cr_item("Deep learning", "LeCun", "Yann", 2015, "10.1038/nature14539",
                                                   "Nature")
    result = resolve(reference("LeCun Y. Deep learning. Nature. 2015. doi:10.1038/nature14539"), 5)
    assert result.status == FOUND and result.source == "CrossRef"
    assert result.record.title == "Deep learning"
    assert fake.urls("https://api.crossref.org/works?") == []  # no title search


def test_unknown_doi_is_not_searched_by_title(fake):
    fake.searches.append(("Deep learning", [cr_item("Deep learning", "LeCun", "Yann", 2015, "10.1/x", "Nature")]))
    result = resolve(reference("LeCun Y. Deep learning. Nature. 2015. doi:10.9999/nope"), 5)
    assert result.status == NOT_FOUND and result.reason == "DOI not registered"
    assert fake.urls("https://api.crossref.org/works?") == []
    assert fake.urls("https://api.openalex.org") == []


def test_datacite_doi_is_unverified_metadata(fake):
    fake.agencies["10.5281/zenodo.1"] = "DataCite"
    result = resolve(reference("Gupta A. Some software. Zenodo. 2019. doi:10.5281/zenodo.1"), 5)
    assert result.status == UNVERIFIED and result.agency == "DataCite" and result.doi == "10.5281/zenodo.1"
    assert result.record is None


def test_crossref_registered_but_unknown_is_not_found(fake):
    fake.agencies["10.1000/x"] = "Crossref"
    assert resolve(reference("A B. T. J. 2015. doi:10.1000/x"), 5).status == NOT_FOUND


def test_arxiv_id(fake):
    fake.arxiv["1706.03762"] = ("Attention Is All You Need", "Ashish", "Vaswani", 2017)
    result = resolve(reference("Vaswani A. Attention is all you need. 2017. arXiv: 1706.03762 [Preprint]"), 5)
    assert result.status == FOUND and result.source == "arXiv"
    assert result.record.arxiv_id == "1706.03762"


def test_arxiv_doi_goes_to_arxiv(fake):
    fake.arxiv["1810.04805"] = ("BERT", "Jacob", "Devlin", 2018)
    result = resolve(reference("Devlin J. BERT. 2018. doi:10.48550/arXiv.1810.04805"), 5)
    assert result.status == FOUND and result.source == "arXiv"
    assert fake.urls("https://api.crossref.org") == []


def test_unknown_arxiv_id(fake):
    result = resolve(reference("Vaswani A. T. 2017. arXiv:1706.99999"), 5)
    assert result.status == NOT_FOUND and result.reason == "arXiv id not found"


def test_title_found_by_crossref(fake):
    fake.searches.append(("generative classifiers", [
        cr_item("Something else entirely", "Ng", "Andrew", 2001, "10.1/other", "X"),
        cr_item("On discriminative vs. generative classifiers", "Ng", "Andrew", 2001, "10.1/ng", "NIPS"),
    ]))
    result = resolve(reference("Ng AY, Jordan MI. On discriminative vs. generative classifiers. NIPS. 2001;14."), 5)
    assert result.status == FOUND and result.record.doi == "10.1/ng"
    assert result.tried == ["CrossRef bibliographic search"]
    assert fake.urls("https://api.openalex.org") == []  # the first accepted candidate wins


def test_title_found_by_openalex_after_crossref_fails(fake):
    fake.openalex.append(("few-shot learners", [{
        "title": "Language models are few-shot learners", "publication_year": 2020, "doi": "https://doi.org/10.1/brown",
        "authorships": [{"author": {"display_name": "Tom Brown"}}],
        "primary_location": {"source": {"display_name": "NeurIPS"}}, "type": "article"}]))
    result = resolve(reference("Brown T, Mann B, et al. Language models are few-shot learners. NeurIPS. 2020."), 5)
    assert result.status == FOUND and result.source == "OpenAlex" and result.record.doi == "10.1/brown"
    assert result.tried == ["CrossRef bibliographic search", "OpenAlex title search"]


def test_openalex_candidate_is_completed_with_crossref(fake):
    fake.crossref["10.1/brown"] = cr_item("Language models are few-shot learners", "Brown", "Tom", 2020, "10.1/brown",
                                          "NeurIPS", kind="proceedings-article")
    fake.openalex.append(("few-shot", [{
        "title": "Language models are few-shot learners", "publication_year": 2020, "doi": "https://doi.org/10.1/brown",
        "authorships": [{"author": {"display_name": "Tom Brown"}}], "type": "article"}]))
    result = resolve(reference("Brown T. Language models are few-shot learners. NeurIPS. 2020."), 5)
    assert result.source == "CrossRef" and result.record.kind == "proceedings-article"


def test_title_found_by_arxiv_last(fake):
    fake.arxiv_titles.append(("attention is all you need", {"1706.03762": ("Attention Is All You Need", "Ashish",
                                                                         "Vaswani", 2017)}))
    result = resolve(reference("Vaswani A. Attention is all you need. Preprint. 2017."), 5)
    assert result.status == FOUND and result.source == "arXiv"
    assert result.tried[-1] == "arXiv title search"


def test_nothing_found_keeps_the_best_rejected_candidate(fake):
    fake.searches.append(("Okafor", [
        cr_item("Completely unrelated paper", "Zed", "Z", 2018, "10.1/z", "Z"),
        cr_item("Benchmarks for legal texts and more", "Okafor", "N", 2018, "10.1/ok", "Law Journal"),
    ]))
    result = resolve(reference("Okafor N. Benchmarks for legal text. Proceedings. 2018."), 5)
    assert result.status == NOT_FOUND
    assert result.tried == ["CrossRef bibliographic search", "OpenAlex title search", "arXiv title search"]
    assert result.best["title"] == "Benchmarks for legal texts and more"
    assert result.best["doi"] == "10.1/ok" and result.best["reason"] == "title differs"


def test_year_two_apart_is_rejected_with_the_reason(fake):
    fake.searches.append(("Benchmarks", [cr_item("Benchmarks for legal text", "Okafor", "N", 2021, "10.1/ok", "J")]))
    result = resolve(reference("Okafor N. Benchmarks for legal text. Proceedings. 2018."), 5)
    assert result.status == NOT_FOUND
    assert "year differs (2018 vs 2021)" in result.best["reason"]


def test_a_failing_service_is_an_error_not_a_not_found(fake):
    fake.failing["https://api.crossref.org/works?"] = "timeout"
    result = resolve(reference("Okafor N. Benchmarks for legal text. Proceedings. 2018."), 5)
    assert result.status == ERROR and "CrossRef did not answer in time" in result.reason


def test_a_failing_service_does_not_stop_the_next(fake):
    fake.failing["https://api.crossref.org/works?"] = 500
    fake.openalex.append(("benchmarks", [{"title": "Benchmarks for legal text", "publication_year": 2018,
                                          "authorships": [{"author": {"display_name": "Nkem Okafor"}}]}]))
    result = resolve(reference("Okafor N. Benchmarks for legal text. Proceedings. 2018."), 5)
    assert result.status == FOUND and result.source == "OpenAlex"


def test_a_rate_limited_service_is_not_asked_again(fake):
    fake.failing["https://api.crossref.org/works?"] = 429
    disabled = set()
    for number in (1, 2):
        result = resolve(reference("Okafor N. Benchmarks for legal text. Proceedings. 2018.", number), 5, disabled)
        assert result.status == ERROR
    assert disabled == {"CrossRef"}
    assert len(fake.urls("https://api.crossref.org/works?")) == 1


def test_doi_lookup_error(fake):
    fake.failing["https://api.crossref.org/works/"] = "timeout"
    result = resolve(reference("A B. T. J. 2015. doi:10.1000/x"), 5)
    assert result.status == ERROR


# --- crossref.search_bibliographic ----------------------------------------------


def test_search_bibliographic_builds_the_url_and_parses(fake):
    fake.searches.append(("Deep", [cr_item("Deep learning", "LeCun", "Yann", 2015, "10.1038/nature14539", "Nature")]))
    records = crossref.search_bibliographic("LeCun Y. Deep learning. Nature.  2015", rows=3)
    assert [r.title for r in records] == ["Deep learning"]
    assert records[0].authors == ["LeCun"] and records[0].year == 2015
    (url,) = fake.urls("https://api.crossref.org/works?")
    assert "query.bibliographic=LeCun+Y.+Deep+learning.+Nature.+2015" in url and "rows=3" in url


def test_search_bibliographic_status_and_garbage(fake):
    fake.failing["https://api.crossref.org/works?"] = 404
    with pytest.raises(http.StatusError):
        crossref.search_bibliographic("x")
    fake.failing.clear()

    def opener(request, timeout, follow):
        return http.Response(status=200, body=b"not json")

    http.set_opener(opener)
    with pytest.raises(http.StatusError, match="unexpected answer"):
        crossref.search_bibliographic("x")
