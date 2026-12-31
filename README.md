<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/INGEOTEC/bib-curator/main/quarto/logo/bib-curator-logo-negative.svg">
    <img src="https://raw.githubusercontent.com/INGEOTEC/bib-curator/main/quarto/logo/bib-curator-logo.svg" alt="bib-curator" width="360">
  </picture>
</p>

# bib-curator

**Documentation: <https://ingeotec.github.io/bib-curator/>**

A plugin that curates the bibliography of a LaTeX manuscript through the whole
life of a reference. The manuscript can be LaTeX (`.tex`) or Pandoc/Quarto
(`.qmd`, `.md`, `.markdown`, `.Rmd`, with `@key` citations against a `.bib`):

- **find** references by topic (OpenAlex, Semantic Scholar, arXiv);
- **add** an entry from its DOI or arXiv identifier, verified against its
  source, with a consistent key;
- **verify** that every cited entry has a `doi` or `url` that resolves, that
  its title, authors, venue and year match CrossRef or arXiv, that keys follow
  the pattern, that multiple citations are in chronological order, and that no
  entry was deleted or renamed;
- **enrich** entries with their abstracts (OpenAlex, arXiv, CrossRef,
  Semantic Scholar, CORE, Springer Nature, Elsevier);
- **prune** the `.bib` to the entries actually cited;
- **review** a document whose bibliography is plain text (a submission
  converted from PDF, say): find every reference, verify it, and report the ones
  that cannot be found;
- **report a bug** in bib-curator as a GitHub issue, after showing you exactly
  what would be sent and asking.

Everything is a Python command-line tool, `bib-curator`, with tests; the
plugin's commands on each host are thin prompts around it. It runs in
**Claude Code**, **GitHub Copilot CLI**, **opencode** and **Codex CLI**, from a
terminal, in CI, and as an issue-pilot `test_command`.

## Getting started

1. **Install** the plugin for your host (see [Install](#install)).
2. **Configure the project once**, from the project's directory, in your agent:

   ```
   /bib-curator:init
   ```

   (`/bib-curator/init` in opencode, `$bib-curator-init` in Codex CLI.) It looks
   at the project, proposes which `.tex` goes with which `.bib`, asks you which
   manuscripts and checks to use,
   the git reference the `guard` check compares with, and whether
   `.bib-curator.json` is versioned or kept out of git, and writes the file. It
   never commits or pushes it.
3. **Use it**: `/bib-curator:verify`, `/bib-curator:find`, `/bib-curator:add`,
   `/bib-curator:abstracts`, `/bib-curator:prune`. To review a document with a
   plain-text bibliography, `/bib-curator:review DOCUMENT` (it needs no
   configuration). If a command fails, `/bib-curator:bug` reports it (see
   [Reporting a bug](#reporting-a-bug)).

Until a project is configured, every one of those commands (all but `init`,
`review` and `bug`) says so and points
at `/bib-curator:init`. The bare `bib-curator` command (a terminal, CI, an
issue-pilot `test_command`) does not need a configuration: it takes the `.tex`
and `.bib` as arguments.

## Requirements

- [`uv`](https://docs.astral.sh/uv/) (the commands run the CLI with
  `uvx --from <plugin directory> bib-curator ...`; the first run downloads its
  two dependencies, `bibtexparser` and `pyyaml`, and caches them);
- `python3` (3.11 or newer for the CLI; the hook and the opencode renderer
  need only the standard library);
- `git`, for `guard`.

In opencode these must be on the `PATH` of the opencode **server**: opencode
runs plugins in a background service whose environment is not that of the
terminal you typed in.

## Install

### Claude Code

```
/plugin marketplace add INGEOTEC/plugins
/plugin install bib-curator@ingeotec
```

The commands are `/bib-curator:find`, `/bib-curator:add`, `/bib-curator:verify`,
`/bib-curator:abstracts`, `/bib-curator:prune`, `/bib-curator:review` and `/bib-curator:bug`. The skill `bib-entry` holds
the rules for changing a `.bib`.

### GitHub Copilot CLI

Copilot CLI loads the same plugin, from the same marketplace:

```bash
copilot plugin marketplace add INGEOTEC/plugins
copilot plugin install bib-curator@ingeotec
```

or, from a clone, without installing anything:

```bash
git clone https://github.com/INGEOTEC/bib-curator
copilot --plugin-dir ./bib-curator
```

The commands have the same names (`/bib-curator:verify`, ...). Copilot does not
expand `${CLAUDE_PLUGIN_ROOT}` in command files, so the plugin's
`UserPromptSubmit` hook (`hooks/plugin_root.py`) tells the model where the
plugin lives for `/bib-curator:` prompts; under Claude Code, and for any other
prompt, it prints nothing.

### opencode

```bash
opencode plugin add git+https://github.com/INGEOTEC/bib-curator
```

opencode unpacks the repository and the plugin (`opencode/index.js`, plain
JavaScript with no dependencies) registers the same commands, rendered
from `commands/*.md`. In opencode they are spelled **with a `/`**:
`/bib-curator/find`, `/bib-curator/add`, `/bib-curator/verify`,
`/bib-curator/abstracts`, `/bib-curator/prune`, `/bib-curator/review` and
`/bib-curator/bug`. Open a new session after
installing. Nothing is published to npm.

### Codex CLI

Install locally from a bib-curator checkout. Use a signed-in Codex CLI with
`uvx`, Python 3.11 or newer, and `git` on its `PATH`. From the root of the
checkout, create a marketplace just for this copy:

```bash
BIB_CURATOR_MARKET=$(mktemp -d "${TMPDIR:-/tmp}/bib-curator-market.XXXXXX")
mkdir -p "$BIB_CURATOR_MARKET/.agents/plugins" "$BIB_CURATOR_MARKET/plugins/bib-curator"
git archive HEAD | tar -xf - -C "$BIB_CURATOR_MARKET/plugins/bib-curator"
cat > "$BIB_CURATOR_MARKET/.agents/plugins/marketplace.json" <<'JSON'
{
  "name": "bib-curator-local",
  "plugins": [{
    "name": "bib-curator",
    "source": {"source": "local", "path": "./plugins/bib-curator"},
    "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
    "category": "Productivity"
  }]
}
JSON
codex plugin marketplace add "$BIB_CURATOR_MARKET"
codex plugin add bib-curator@bib-curator-local
```

Keep the marketplace directory while this copy is registered. These commands
install the checkout's committed files from a local directory. They require no
public Codex marketplace listing.

Start a new Codex session in the manuscript directory. Type `$` to select a
skill and enter its arguments in the prompt. Quote paths with spaces.

| Prompt | What it does |
| --- | --- |
| `$bib-curator-init` | Proposes and writes `.bib-curator.json` after you choose the settings. |
| `$bib-curator-verify --only cite-order` | Checks citation order in the configured manuscripts. |
| `$bib-curator-find "legal information retrieval" --limit 5` | Finds candidate references. |
| `$bib-curator-add 10.1038/nature14539 --reason "Background reading" --dry-run` | Previews an entry built from a DOI. |
| `$bib-curator-abstracts "full refs.bib" "refs with abstracts.bib"` | Writes a copy with abstracts filled in. |
| `$bib-curator-prune "main paper.tex" "full refs.bib" "cited refs.bib" --order appearance` | Writes cited entries to a separate bibliography. |
| `$bib-curator-review "review copy.md" --no-abstracts` | Reviews a plain-text bibliography without project configuration. |
| `$bib-curator-bug` | Drafts a public issue after a failure and asks before sending. |

Use `$bib-entry` for the bibliography editing rules. If `verify` reports a
missing configuration, run `$bib-curator-init` in that manuscript directory.
If a source needs a [key](#api-keys), set it yourself in a terminal with
`uvx bib-curator keys set NAME`. Keep keys out of prompts and the project.

If the skills are absent, confirm that `codex plugin add` succeeded and start a
fresh session. If the CLI cannot start, check `uvx --version` and
`python3 --version` in the same terminal. The first CLI call may need network
access to fetch Python dependencies. To remove this local registration:

```bash
codex plugin remove bib-curator@bib-curator-local
codex plugin marketplace remove bib-curator-local
```

You can then delete the temporary marketplace directory. See the contributor
guide for [regeneration and smoke testing](CONTRIBUTING.md#codex-cli-smoke-test).

### The CLI alone

From [PyPI](https://pypi.org/project/bib-curator/):

```bash
uvx bib-curator --help          # runs it without installing it
pipx install bib-curator        # or: pip install bib-curator
```

For an unreleased commit, install from GitHub:

```bash
uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator --help
```

or, from a clone, `uv run bib-curator --help`.

Once installed, the CLI can also be run through Python, with the interpreter
of the environment where bib-curator is installed:

```bash
python -m bib_curator --help    # same as: bib-curator --help
```

To use bib-curator as a Python library, add it to your project with
`pip install bib-curator` or `uv add bib-curator` (see
[Use as a Python library](#use-as-a-python-library)).

## Configuration: `.bib-curator.json`

Created by `/bib-curator:init` (or by `bib-curator config write`, below) at the
root of the manuscript's project, and found by walking up from the working
directory. The plugin's commands require it; the bare CLI does not. Every field
is optional:

```json
{
  "manuscripts": [{"tex": "main.tex", "bib": "refs.bib"}],
  "checks": ["verify-links", "verify-metadata", "cite-order", "guard"],
  "guard_ref": "origin/main",
  "sources": ["openalex", "arxiv", "crossref", "semanticscholar", "core", "springer", "elsevier"],
  "timeout": 20
}
```

- `manuscripts`: the `.tex`/`.bib` pairs the checks run on when no files are
  given (paths relative to the file). The field is called `tex` even when it
  points to a `.qmd`, an `.md` or a Quarto project's `_quarto.yml` (see
  [Quarto projects](#quarto-projects));
- `checks`: which checks `verify` runs (default: all four);
- `guard_ref`: the git ref `guard` compares with (default: the branch
  `origin/HEAD` points to, else `main`);
- `sources`: the order of sources for `abstracts`, and of OpenAlex and Semantic
  Scholar for `find`;
- `timeout`: seconds per request.

Unknown fields are an error, and so is any field that looks like a secret:
**API keys never go in this file** (see below). A file written by an older
version, with `"key-names"` in `checks` or a `key_pattern` field (both removed
in 0.4.0), still loads: they are ignored, with a warning on stderr, and
`config write` removes them.

### `bib-curator config`

The script half of `/bib-curator:init`, usable on its own (for example to
configure a project without an agent):

| Action | What it does |
| --- | --- |
| `config detect` | Prints a JSON proposal for the project: `manuscripts` (every tracked `.tex` with a `\documentclass` and an uncommented `\bibliography{...}` or `\addbibresource{...}`, one pair per `.bib`; the `.bib` is looked for from the project root first, then from the `.tex`'s directory), `unresolved` references, `unreferenced_bibs`, `guard_ref` and `checks`. Also proposes Quarto projects (`_quarto.yml` plus its `.bib`) and Pandoc documents whose front matter has a `bibliography:` (see [Quarto projects](#quarto-projects)). Each manuscript has a `kind` (`latex`, `quarto-project` or `pandoc`) that exists only in this output: `write` takes `tex` and `bib` alone and refuses anything else. `skipped` lists what was set aside (notebooks, an unreadable `_quarto.yml`). Writes nothing. |
| `config current` | Prints the fields the existing file contains, without the obsolete ones (`{}` without a file). |
| `config write --values-file FILE` | Merges the JSON object in FILE over the file (created in the working directory if there is none). `null` removes a field; fields not given stay as they are. The result is validated first and written atomically; one line per field: `added`, `changed`, `removed` or `unchanged`. Exit 2, file untouched, if the result is invalid. |
| `config check` | Exit 0 with `ok: <path>` when the file is valid, lists at least one manuscript and every listed file exists. Exit 2 with a message otherwise (this is what every plugin command runs first). |
| `config show` | The effective configuration, defaults included. |
| `config exclude PATH` | Adds PATH to `.git/info/exclude` (once). Refuses a path git already tracks. |
| `config tracking PATH` | Prints `versioned`, `ignored` or `untracked`. |

## Subcommands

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
| `review DOCUMENT [--out BIB] [--overwrite] [--no-abstracts] [--json] [--timeout S]` | Finds every reference of a plain-text bibliography, checks its link and compares what the document says with the source, writes a `.bib` and reports (see below). Needs no configuration. |
| `config ACTION` | Detects, writes and checks `.bib-curator.json` (see above). |
| `keys set\|list\|unset\|path` | Manages your API keys (see below). |

Every check only reports; nothing is fixed behind your back.

### Pandoc and Quarto documents

Wherever a command takes the document (`verify-links`, `verify-metadata`,
`cite-order`, `prune`), a file ending in `.qmd`, `.md`, `.markdown` or `.Rmd`
(any case) is read with Pandoc's citation syntax; any other extension is LaTeX,
as before. It finds `[@key]`, groups such as `[@a; @b]`, prefixes and locators
(`[see @key, p. 3]`), author suppression (`[-@key]`), narrative citations
(`@key says`, `(@key)`) and `@{key}`; a trailing `.`, `,` or `;` is not part of
the key. The keys of `nocite` in the YAML front matter count as cited, and
`nocite: @*` means every entry of the `.bib`. It does **not** count as
citations:

- Quarto cross-references, whose prefix is `sec`, `fig`, `tbl`, `eq`, `lst`,
  `thm`, `lem`, `cor`, `prp`, `cnj`, `def`, `exm`, `exr`, `sol`, `rem` or `alg`
  (`@sec-intro`, `@fig-plot`);
- code: fenced blocks (including `{python}` and `{r}` chunks) and inline code;
- math (`$...$`, `$$...$$`), HTML comments and e-mail addresses.

`cite-order` checks each bracketed group of two or more keys like a
`\citep{a,b}`; narrative citations are not groups. This is static text
analysis: nothing is rendered and no chunk is run. (A document whose
bibliography is *plain text* is a different case: see `review` below.)

### Quarto projects

A Quarto book or website is one manuscript: `_quarto.yml` (or `_quarto.yaml`)
plays the part of the `.tex`, and the commands read every document the project
renders.

```json
{
  "manuscripts": [{"tex": "_quarto.yml", "bib": "references.bib"}]
}
```

```
bib-curator cite-order _quarto.yml references.bib   # file:line: [...] for each group out of order
bib-curator prune _quarto.yml references.bib out.bib # what the whole book cites
bib-curator verify-links _quarto.yml references.bib  # each cited key once, however many chapters cite it
```

- **What `config detect` proposes.** With a `_quarto.yml` at the project root,
  one pair `{"tex": "_quarto.yml", "bib": ...}` for each `.bib` of its top-level
  `bibliography:` (a string or a list), plus one pair for each document of the
  project whose own front matter declares a `bibliography:` (it replaces the
  project's for that document). Without a project, each `.qmd`/`.md`/`.Rmd` that
  declares one. `/bib-curator:init` recommends the project pair, not one pair per
  chapter, so every link is checked once.
- **Which documents.** A book's chapters and appendices (items can be paths,
  `href`/`file` objects or parts `{part: ..., chapters: [...]}`). For a website
  or any other project, `project.render` (globs and `!` exclusions included) or,
  without it, every `.qmd`/`.md`/`.Rmd` except those under a directory or named
  with a leading `_` or `.`, and the output directory (`output-dir`, `_book` or
  `_site` by default).
- **Which keys.** The union of what the documents *that use that `.bib`* cite, in
  the order of the documents and of first appearance, with their `nocite`
  (`nocite: @*` keeps the whole `.bib` in `prune`). A chapter with its own
  `bibliography:` does not count for the project's `.bib`, but it does for its
  own. A document that declares no bibliography anywhere counts for any `.bib`.
- **What is not a citation.** The same as for any Pandoc document: Quarto
  cross-references (`@sec-...`, `@fig-...`, `@tbl-...`, `@eq-...`), code, math,
  comments and e-mail addresses.
- **What is ignored.** The `_quarto-<profile>.yml` profiles (the main
  `_quarto.yml` is used), rendering output (`_book/`, `_site/`, `_freeze/`) and
  notebooks (`.ipynb`: listed under `skipped`, never read). Nothing is rendered
  and no chunk is run.
- **Errors.** `config check` (and so every plugin command) reports an invalid
  `_quarto.yml` with its YAML error, and a listed document that does not exist.

## Reviewing a manuscript with a plain-text bibliography

`.tex` projects keep their references in a `.bib`. A manuscript you *receive*
(to review it, say) usually arrives converted from PDF to markdown, with a
numbered list of plain-text references. `bib-curator review` checks that list
the way the plugin checks a `.bib`, and says which references **cannot be found**:

```
/bib-curator:review paper.md          # in your agent (/bib-curator/review in opencode)
$bib-curator-review paper.md         # in the Codex CLI prompt
bib-curator references paper.md       # only parse the list, offline
bib-curator review paper.md           # from a terminal
```

It needs no `.bib-curator.json` and does not change the document. For each
reference:

- with a **DOI**: CrossRef answers it. A DOI CrossRef does not know but another
  agency registered (DataCite, Zenodo, ...) is `unverified-metadata`. A DOI nobody
  knows is `not-found` ("DOI not registered") and is *not* searched by title: the
  wrong DOI is the finding;
- with an **arXiv id**: arXiv answers it;
- with **neither**: a title search in CrossRef (`query.bibliographic`, with the
  whole text of the reference), then OpenAlex, then arXiv. A candidate is accepted
  only when its title is the same, its year is at most one year away and its first
  family name matches; otherwise the reference is `not-found` and the report
  shows the best rejected candidate and why it was rejected.

What was found has its link checked (the DOI at doi.org, or the URL) and the
metadata **as the manuscript wrote it** (family names, title, venue, year)
compared with the source, like `verify-metadata`. Each reference ends as
`verified`, `mismatch`, `broken-link`, `unverified-metadata`, `not-found` or
`error` (a service that did not answer: the run goes on). The report lists the
**Not found** references with their original text and what was tried.

It writes `<document stem>.bib` next to the document (`--out` to choose; it
refuses to overwrite a file unless `--overwrite`, before making any request):
one entry per reference found, built from the source's record, each under a
`% [N] <original text>` comment, with its abstract unless `--no-abstracts`. What
was not found goes at the end as `% NOT FOUND [N] <original text>` comments,
never as invented entries. Exit code: 0 when no reference is `not-found`,
`mismatch`, `broken-link` or `error`; 1 otherwise; 2 on a usage error (no
references section, the `.bib` exists). Citations in the body (`[1]`, `[5,6]`) are
not checked.

The `References`, `Bibliography`, `Literature Cited`, `Works Cited`,
`Referencias`, `Bibliografía` or `Références` heading is found (the last one
wins) and the section ends at the next heading, an image, a table or
"Supporting Information".

## API keys

The services work without keys, within limits. Keys and the contact address
are read, for each name, from:

1. the environment variable of that name;
2. your credentials file, `~/.config/bib-curator/credentials.json`
   (`$XDG_CONFIG_HOME/bib-curator/credentials.json`; `BIB_CURATOR_CREDENTIALS`
   moves it). The file is ignored, with a warning, when group or others can
   read it or when it is inside a git working tree.

The file exists because environment variables are not enough: opencode's
server, for one, does not see the variables exported in your shell.

| Name | What it unlocks |
| --- | --- |
| `OPENALEX_API_KEY` | OpenAlex: without a key every request from your IP shares a free $0.10/day budget (about 100 searches); a free key ([openalex.org/settings/api](https://openalex.org/settings/api)) gives about 1,000. |
| `S2_API_KEY` | Semantic Scholar: anonymous requests are often answered 429; request a key at [semanticscholar.org/product/api](https://www.semanticscholar.org/product/api). |
| `CORE_API_KEY` | CORE (open-access repositories): works without one; a free key ([core.ac.uk/services/api](https://core.ac.uk/services/api)) raises the limits. |
| `SPRINGER_API_KEY` | Springer Nature metadata API, for abstracts that publisher shares with no one else ([dev.springernature.com](https://dev.springernature.com)). |
| `ELSEVIER_API_KEY` | Elsevier Abstract Retrieval API, likewise ([dev.elsevier.com](https://dev.elsevier.com)). |
| `BIB_CURATOR_MAILTO` | A contact e-mail for the OpenAlex and CrossRef "polite pool" (personal data, not a secret). |

Set them **yourself, in a terminal**; the value is read from standard input (a
hidden prompt), never from the command line:

```bash
bib-curator keys set OPENALEX_API_KEY      # the value is asked for, hidden
python -m bib_curator keys set OPENALEX_API_KEY            # the same, through Python
uvx bib-curator keys set OPENALEX_API_KEY                  # without installing it (PyPI release)
uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator keys set OPENALEX_API_KEY   # an unreleased commit
bib-curator keys list                      # where each one comes from; values masked
bib-curator keys unset S2_API_KEY
bib-curator keys path
```

When a command reports a missing key or a 429, the plugin's commands tell you
which `keys set` to run; the model never asks for, reads or writes a key.
**Never put a key in `.bib-curator.json` (it refuses them), in a `.env` in the
project, or anywhere else in a repository**: a file in a project is one
`git add` away from being public, and anything the model reads can end up in a
transcript or a log.

## Use as a Python library

bib-curator is also a Python package, so that other programs can use what the
plugin does. Install it from PyPI:

```bash
pip install bib-curator       # or: uv add bib-curator
```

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
internal and may change in any release. The package ships `py.typed`.

**API keys.** The library reads them as the command line does: from the
environment variable of each name, else from your credentials file (see
[API keys](#api-keys)). They are never arguments. A function that asks a
service without its key works within the service's free limits.

## Reporting a bug

When a command fails (a traceback, a wrong verdict, a check that refuses a valid
entry), invoke the skill or command in your agent.

```
/bib-curator:bug                       # Claude Code and Copilot CLI (/bib-curator/bug in opencode)
/bib-curator:bug the verdict for 10.1000/xyz is wrong     # with your own description
$bib-curator-bug                       # in the Codex CLI prompt
```

It needs no `.bib-curator.json`. It collects from the session the command that
failed, the error output and the environment (the versions of bib-curator, your
agent, Python and `uv`, and the operating system), drafts an issue in English and
**shows you the exact title and body, and asks whether to send it**. The
report is submitted only after you choose *Send it*. *Change something*
edits the draft and asks again. *Cancel* keeps the draft local. The question
uses the host's question tool when available. Interactive Codex CLI can ask
in chat. An unattended session keeps the draft in a temporary file.

The repository, [INGEOTEC/bib-curator](https://github.com/INGEOTEC/bib-curator),
is **public**: what is sent is published and indexed. So the command removes from
the text, before showing it to you, absolute paths (your home directory becomes
`~`, the project `<project>`), user and host names, e-mail addresses, API keys and
tokens, the git remote and organisation names, IP addresses, and the names and
text of your manuscript. It never reads `credentials.json`, your environment
variables or your shell history. If reproducing needs a bibliographic entry, it
proposes **only the minimal entry**, without `note`, `file`, `abstract` and
similar fields, and asks you about it separately; never any manuscript text. It
also looks for an open report of the same problem first.

The issue is created with `gh` (label `bug`) when it is installed and
authenticated; otherwise the command gives you a prefilled
`https://github.com/INGEOTEC/bib-curator/issues/new?labels=bug&title=...` link to
open in the browser. You can always read the draft before anything is sent: it
is written to a temporary file outside your project.

## Use from issue-pilot

A manuscript repository can make [issue-pilot](https://github.com/INGEOTEC/issue-pilot)
check its bibliography on every issue, with a `test_command` in its
`.issue-pilot.json`:

```json
{"test_command": "uvx bib-curator verify"}
```

(`uvx bib-curator` runs the release published on PyPI. To follow the repository
instead, or to try a commit that is not released, use
`uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator verify`.)

with the manuscripts listed in its `.bib-curator.json`.

## Development

```bash
uv run pytest -q && claude plugin validate .
```

The tests are offline (a socket blocker fails any real connection; HTTP goes
through recorded responses). Node.js 18 or newer is required to run them: the
opencode plugin is tested under `node`, and those tests fail, rather than skip,
without it.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the ground rules, trying a checkout,
the website and how a release is made, and [CHANGELOG.md](CHANGELOG.md) for what
changed in each version.

## License

Apache-2.0.
