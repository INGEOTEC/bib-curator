<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/INGEOTEC/bib-curator/main/quarto/logo/bib-curator-logo-negative.svg">
    <img src="https://raw.githubusercontent.com/INGEOTEC/bib-curator/main/quarto/logo/bib-curator-logo.svg" alt="bib-curator" width="360">
  </picture>
</p>

# bib-curator

**Documentation: <https://ingeotec.github.io/bib-curator/>**

A Python package and command-line tool that curates the bibliography of a LaTeX
or Pandoc/Quarto manuscript (`.tex`, or `.qmd`, `.md`, `.markdown`, `.Rmd` with
`@key` citations against a `.bib`) through the whole life of a reference:

- **find** references by topic (`find`: OpenAlex, Semantic Scholar, arXiv);
- **add** an entry from its DOI or arXiv identifier (`add`), verified against its
  source, with a consistent key;
- **verify** (`verify`) that every cited entry has a `doi` or `url` that resolves,
  that its title, authors, venue and year match CrossRef or arXiv, that
  multiple citations are in chronological order, and that no entry was deleted
  or renamed;
- **enrich** entries with their abstracts (`abstracts`: OpenAlex, arXiv, CrossRef,
  Semantic Scholar, CORE, Springer Nature, Elsevier);
- **prune** the `.bib` to the entries actually cited (`prune`);
- **review** (`review`) a document whose bibliography is plain text (a submission
  converted from PDF, say): find every reference, verify it, and report the ones
  that cannot be found.

## Install

```bash
pip install bib-curator
uv add bib-curator              # in a uv project
pipx install bib-curator        # the command line only, in its own environment
uvx bib-curator --help          # runs it without installing it
```

It needs Python 3.11 or newer, and `git` for the `guard` check.

## Command line

Two equivalent interfaces:

```bash
bib-curator --help
python -m bib_curator --help    # the same, through the interpreter of the environment
```

Some examples:

```bash
bib-curator verify paper.tex refs.bib
bib-curator add 10.1038/nature14539 --reason "deep learning survey" --bib refs.bib
bib-curator find "legal information retrieval" --from-year 2020
bib-curator prune paper.tex refs.bib cited.bib
bib-curator review submission.md
```

The command line needs no configuration file when the files are given as
arguments. A `.bib-curator.json` is optional: it lists the manuscripts, the
checks and the sources for the commands that are run with no arguments (see
[Configuration](https://ingeotec.github.io/bib-curator/pages/configuration.html)).

| Subcommand | What it does |
| --- | --- |
| `find QUERY... [--arxiv] [--from-year Y] [--to-year Y] [--type T] [--limit N] [--bib B]` | Topic search on OpenAlex (`search.title_and_abstract`), falling back to Semantic Scholar when OpenAlex fails, times out or is out of budget; `--arxiv` adds preprints. Marks candidates already in the `.bib`. |
| `add ID... --reason R [--bib B] [--dry-run]` | Adds entries from DOIs or arXiv ids only: builds each from CrossRef or arXiv, keys it, refuses duplicates, verifies metadata and link, fills the abstract, and appends it at the end of the `.bib` under `% Added for <reason>; verified against <CrossRef\|arXiv> on <date>`. |
| `verify [tex bib] [--only CHECK...] [--ref REF]` | Runs the enabled checks on every manuscript; exit 1 if any fails. |
| `verify-links [tex bib]` | Every cited entry has a `doi` (checked at doi.org, without following the redirect) or `url` that resolves. |
| `verify-metadata [tex bib]` | Title, authors in order, venue and year of cited entries match CrossRef or arXiv. |
| `cite-order tex bib` | The keys of each `\citep`/`\citet` (in a `.qmd`/`.md`, of each `[@a; @b]`) are in chronological order. |
| `guard [bib] [--ref REF]` | No entry present at a git ref was deleted or renamed. |
| `abstracts bib [out] [--only KEY...] [--overwrite] [--prefer openalex\|arxiv]` | Fills missing abstracts from OpenAlex, arXiv, CrossRef, Semantic Scholar, CORE, Springer Nature and Elsevier. |
| `prune tex bib out [--order bib\|appearance]` | Writes only the cited entries (with `nocite: @*` in a `.qmd`/`.md`, all of them). |
| `references DOCUMENT [--json]` | Offline. Finds the `References` section of a markdown or text document and splits it into entries (inferring the numbers a PDF conversion lost, joining entries it split), with each one's DOI, arXiv id, URL, year, family names, title and venue. Needs no configuration. |
| `review DOCUMENT [--out BIB] [--overwrite] [--no-abstracts] [--json] [--timeout S]` | Finds every reference of a plain-text bibliography, checks its link and compares what the document says with the source, writes a `.bib` and reports. Needs no configuration. |
| `config ACTION` | Detects, writes and checks `.bib-curator.json`. |
| `keys set\|list\|unset\|path` | Manages your API keys (see [API keys](https://ingeotec.github.io/bib-curator/pages/api-keys.html)). |

Every check only reports; nothing is fixed behind your back.

Each subcommand is described on the [usage page](https://ingeotec.github.io/bib-curator/pages/usage.html#subcommands),
and `review` in [Reviewing a manuscript](https://ingeotec.github.io/bib-curator/pages/review.html).

## Python API

Everything is in `bib_curator.api`. Its functions return data (dataclasses, lists
and plain dicts for the entries of a `.bib`), never print or exit, and raise
`BibCuratorError` (or a subclass: `UsageError`, `RateLimitError`) when they fail.
Every function that asks a service takes a `timeout` in seconds (default 20):

```python
from bib_curator import api

keys = api.cited_keys("paper.tex")                  # the keys the document cites, in order
entries = api.read_bibliography("refs.bib")         # a list of dicts: ID, ENTRYTYPE, fields

# Find a work and build a BibTeX entry with a consistent key.
found = api.resolve("10.1038/nature14539")          # a DOI, an arXiv id or a title
if found.status == "found":
    entry = api.build_entry(found.record, existing_keys=[e["ID"] for e in entries])
    print(entry["ID"], entry["title"])

# Check the manuscript against CrossRef and arXiv; nothing is changed.
report = api.verify_metadata("paper.tex", "refs.bib")
for finding in report.findings:
    print(finding.key, finding.field, "ours:", finding.ours, "theirs:", finding.theirs)

# Entries that were removed or renamed since the main branch.
result = api.guard("refs.bib", ref="main")
print(result.deleted, result.renamed)
```

| Function | Returns |
| --- | --- |
| `read_bibliography(bibliography)` | the entries of a `.bib` |
| `cited_keys(document, bibliography=None)` | the keys a document cites, in order (`.tex`, `.qmd`, `.md`, `_quarto.yml`) |
| `prune(document, bibliography, output=None, order="bib")` | a `PruneResult`: the cited entries, optionally written to `output` |
| `resolve(query)` | a `Resolution`: the `Record` of a DOI, arXiv id, title or `Reference` |
| `build_entry(record, existing_keys=())` | a BibTeX entry dict with its key |
| `find_references(query, ...)` | a `SearchResult` of `Candidate`s, by topic |
| `verify_links(document, bibliography)` | a `LinkResult` per cited entry |
| `verify_metadata(document, bibliography)` | a `MetadataReport` of `Finding`s |
| `check_citation_order(document, bibliography)` | the `OutOfOrder` citations |
| `guard(bibliography, ref=None)` | a `GuardResult`: entries removed or renamed since a git ref |
| `find_abstract(entry, sources=None)` | an `AbstractResult` |
| `extract_references(path)` | an `Extraction`: the parsed plain-text bibliography |

**What is public.** Only `bib_curator.api` and the `bib-curator` command line are
public, and follow [semantic versioning](https://semver.org/). The other modules
(`bib_curator.bib`, `bib_curator.commands`, `bib_curator.sources`, ...) are
internal and may change in any release. The package ships `py.typed`. The
complete reference is on the [Python package page](https://ingeotec.github.io/bib-curator/pages/library.html).

## API keys

The services work without keys, within limits. Keys and the contact address are
read, for each name, from the environment variable of that name, else from your
credentials file (`~/.config/bib-curator/credentials.json`). The library reads
them the same way; they are never arguments. See [API keys](https://ingeotec.github.io/bib-curator/pages/api-keys.html).

| Name | What it unlocks |
| --- | --- |
| `OPENALEX_API_KEY` | OpenAlex: without a key every request from your IP shares a free $0.10/day budget (about 100 searches); a free key ([openalex.org/settings/api](https://openalex.org/settings/api)) gives about 1,000. |
| `S2_API_KEY` | Semantic Scholar: anonymous requests are often answered 429; request a key at [semanticscholar.org/product/api](https://www.semanticscholar.org/product/api). |
| `CORE_API_KEY` | CORE (open-access repositories): works without one; a free key ([core.ac.uk/services/api](https://core.ac.uk/services/api)) raises the limits. |
| `SPRINGER_API_KEY` | Springer Nature metadata API, for abstracts that publisher shares with no one else ([dev.springernature.com](https://dev.springernature.com)). |
| `ELSEVIER_API_KEY` | Elsevier Abstract Retrieval API, likewise ([dev.elsevier.com](https://dev.elsevier.com)). |
| `BIB_CURATOR_MAILTO` | A contact e-mail for the OpenAlex and CrossRef "polite pool" (personal data, not a secret). |

Set them yourself, in a terminal; the value is read from standard input (a
hidden prompt), never from the command line:

```bash
bib-curator keys set OPENALEX_API_KEY      # the value is asked for, hidden
python -m bib_curator keys set OPENALEX_API_KEY            # the same, through Python
uvx bib-curator keys set OPENALEX_API_KEY                  # without installing it (PyPI release)
bib-curator keys list                      # where each one comes from; values masked
bib-curator keys unset S2_API_KEY
bib-curator keys path
```

**Never put a key in `.bib-curator.json` (it refuses them), in a `.env` in the
project, or anywhere else in a repository**: a file in a project is one
`git add` away from being public.

## Also an agent plugin

The same tool is a plugin for Claude Code, GitHub Copilot CLI and opencode, whose
commands are thin prompts around this command line. See [Install](https://ingeotec.github.io/bib-curator/pages/install.html)
on the website.

## License

Apache-2.0. What changed in each version is in the
[CHANGELOG](https://github.com/INGEOTEC/bib-curator/blob/main/CHANGELOG.md).
