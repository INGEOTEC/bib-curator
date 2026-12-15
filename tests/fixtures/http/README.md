Recorded HTTP responses served by the fake opener in the tests (no test
reaches the network).

- `crossref_nature14539.json`: `GET https://api.crossref.org/works/10.1038/nature14539`
  recorded on 2026-12-14 (the long `reference`, `link`, `license`,
  `assertion` and `relation` arrays removed).
- `arxiv_1706.03762.xml`: `GET https://export.arxiv.org/api/query?id_list=1706.03762`
  recorded on 2026-12-14.
- doi.org, recorded the same day: `HEAD https://doi.org/10.1038/nature14539`
  answers 302 with `Location: https://www.nature.com/articles/nature14539`;
  an unregistered DOI answers 404. The tests reproduce these status lines.
- `openalex_doi_nature14539.json`: `GET https://api.openalex.org/works/doi:10.1038/nature14539?select=id,doi,title,abstract_inverted_index`
  (no abstract for that work), recorded on 2026-12-14 without a key.
- `openalex_title_attention.json`: `GET https://api.openalex.org/works?search.title=attention is all you need&per-page=5&select=...`,
  recorded on 2026-12-14 without a key (`meta` reduced to count/page fields).
- `core_title_attention.json`: `GET https://api.core.ac.uk/v3/search/works/?q=title:"attention is all you need"&limit=3`,
  recorded on 2026-12-14 without a key, reduced to the first result and a few fields.
- `abstracts_routes.json`: hand-written answers for the `abstracts` regression
  (see `../expected/README.md`).
- Hand-written error shapes used in `test_abstracts.py`: an OpenAlex 429 whose
  body mentions the exhausted budget, an OpenAlex search with
  `meta.timed_out: true`, and Semantic Scholar 429s.
- `openalex_find_legal_ir.json`: `GET https://api.openalex.org/works?search.title_and_abstract=legal information retrieval&filter=publication_year:2019-2024&per-page=3&select=...`,
  recorded on 2026-12-14 without a key (`meta` reduced; authorships reduced to
  names; abstract indexes replaced by a short placeholder).
- `semanticscholar_429.json`: the body of the 429 Semantic Scholar answered to an
  anonymous `paper/search` on 2026-12-14.
- `arxiv_find_legal_ir.xml`: `GET https://export.arxiv.org/api/query?search_query=all:legal AND all:information AND all:retrieval&max_results=3&sortBy=relevance`,
  recorded on 2026-12-14.
- Semantic Scholar search results, OpenAlex budget/timed-out answers and the
  responses in `test_add.py` are hand-written in the tests.
