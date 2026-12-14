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
