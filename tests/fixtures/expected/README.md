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
