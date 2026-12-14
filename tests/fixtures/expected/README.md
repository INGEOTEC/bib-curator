Outputs of the original scripts `extract_bibliography.py` and
`check_cite_order.py` (INGEOTEC/LegalIA-overleaf, `scripts/` at d4e955b) on
the fixtures in this directory's parent, used as regression references. The
messages are the originals (in Spanish); `{output}` and `{fixtures}` stand for
the paths used when they were recorded. Exit codes: `prune` 0 in every case;
`cite-order` 1 on `sample.tex`, 0 on `sorted.tex`.

Recorded with:

    extract_bibliography.py [--order appearance] sample.tex sample.bib OUT  -> prune_{bib,appearance}.*
    extract_bibliography.py nocites.tex sample.bib OUT                      -> prune_none.*
    check_cite_order.py sample.tex sample.bib                               -> cite_order_sample.out
    check_cite_order.py sorted.tex sample.bib                               -> cite_order_sorted.out

`verify_links.out` and `verify_links.requests.json` come from the original
`check_bib_links.py` (same commit) run on `links.tex` and `links.bib` with
`urllib` replaced by a fake opener answering from
`http/links_responses.json` (status code, `"refused"` for a refused
connection, `"timeout"` for a timeout): its printed table and summary (exit
code 1), and the requests it made, in order.

`abstracts.bib` and `abstracts.out` come from the original `add_abstracts.py`
(same commit) run as `add_abstracts.py abstracts.bib OUT` with
`urllib.request.urlopen` replaced by a fake answering from
`http/abstracts_routes.json` (anything not listed: 404), `time.sleep`
disabled, no OpenAlex/Semantic Scholar/Elsevier key, and a dummy
`SPRINGER_API_KEY`: the written `.bib` and the printed report (exit code 0).
