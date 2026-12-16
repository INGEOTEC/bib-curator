# bib-curator

A plugin that curates the bibliography of a LaTeX manuscript through the whole
life of a reference:

- **find** references by topic (OpenAlex, Semantic Scholar, arXiv);
- **add** an entry from its DOI or arXiv identifier, verified against its
  source, with a consistent key;
- **verify** that every cited entry has a `doi` or `url` that resolves, that
  its title, authors, venue and year match CrossRef or arXiv, that keys follow
  the pattern, that multiple citations are in chronological order, and that no
  entry was deleted or renamed;
- **enrich** entries with their abstracts (OpenAlex, arXiv, CrossRef,
  Semantic Scholar, CORE, Springer Nature, Elsevier);
- **prune** the `.bib` to the entries actually cited.

Everything is a Python command-line tool, `bib-curator`, with tests; the
plugin's commands on each host are thin prompts around it. It runs in
**Claude Code**, **GitHub Copilot CLI** and **opencode**, from a terminal, in CI,
and as an issue-pilot `test_command`.

## Getting started

1. **Install** the plugin for your host (see [Install](#install)).
2. **Configure the project once**, from the project's directory, in your agent:

   ```
   /bib-curator:init
   ```

   (`/bib-curator/init` in opencode.) It looks at the project, proposes which
   `.tex` goes with which `.bib`, asks you which manuscripts and checks to use,
   the git reference the `guard` check compares with, and whether
   `.bib-curator.json` is versioned or kept out of git, and writes the file. It
   never commits or pushes it.
3. **Use it**: `/bib-curator:verify`, `/bib-curator:find`, `/bib-curator:add`,
   `/bib-curator:abstracts`, `/bib-curator:prune`.

Until a project is configured, every one of those commands says so and points
at `/bib-curator:init`. The bare `bib-curator` command (a terminal, CI, an
issue-pilot `test_command`) does not need a configuration: it takes the `.tex`
and `.bib` as arguments.

## Requirements

- [`uv`](https://docs.astral.sh/uv/) (the commands run the CLI with
  `uvx --from <plugin directory> bib-curator ...`; the first run downloads its
  single dependency, `bibtexparser`, and caches it);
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
`/bib-curator:abstracts` and `/bib-curator:prune`. The skill `bib-entry` holds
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
JavaScript with no dependencies) registers the same five commands, rendered
from `commands/*.md`. In opencode they are spelled **with a `/`**:
`/bib-curator/find`, `/bib-curator/add`, `/bib-curator/verify`,
`/bib-curator/abstracts`, `/bib-curator/prune`. Open a new session after
installing. Nothing is published to npm.

### The CLI alone

```bash
uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator --help
```

or, from a clone, `uv run bib-curator --help`.

## Configuration: `.bib-curator.json`

Created by `/bib-curator:init` (or by `bib-curator config write`, below) at the
root of the manuscript's project, and found by walking up from the working
directory. The plugin's commands require it; the bare CLI does not. Every field
is optional:

```json
{
  "manuscripts": [{"tex": "main.tex", "bib": "refs.bib"}],
  "checks": ["verify-links", "verify-metadata", "key-names", "cite-order", "guard"],
  "key_pattern": null,
  "guard_ref": "origin/main",
  "sources": ["openalex", "arxiv", "crossref", "semanticscholar", "core", "springer", "elsevier"],
  "timeout": 20
}
```

- `manuscripts`: the `.tex`/`.bib` pairs the checks run on when no files are
  given (paths relative to the file);
- `checks`: which checks `verify` runs (default: all five);
- `key_pattern`: a regular expression keys must match in full (default: the
  `LastnameYearFirstwordLastword` rule);
- `guard_ref`: the git ref `guard` compares with (default: the branch
  `origin/HEAD` points to, else `main`);
- `sources`: the order of sources for `abstracts`, and of OpenAlex and Semantic
  Scholar for `find`;
- `timeout`: seconds per request.

Unknown fields are an error, and so is any field that looks like a secret:
**API keys never go in this file** (see below).

### `bib-curator config`

The script half of `/bib-curator:init`, usable on its own (for example to
configure a project without an agent):

| Action | What it does |
| --- | --- |
| `config detect` | Prints a JSON proposal for the project: `manuscripts` (every tracked `.tex` with a `\documentclass` and an uncommented `\bibliography{...}` or `\addbibresource{...}`, one pair per `.bib`; the `.bib` is looked for from the project root first, then from the `.tex`'s directory), `unresolved` references, `unreferenced_bibs`, `guard_ref` and `checks`. Writes nothing. |
| `config current` | Prints the fields the existing file contains (`{}` without one). |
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
| `key-names [bib] [--pattern RE]` | Keys follow `LastnameYearFirstwordLastword` (or `key_pattern`); prints the expected key. |
| `cite-order tex bib` | The keys of each `\citep`/`\citet` are in chronological order. |
| `guard [bib] [--ref REF]` | No entry present at a git ref was deleted or renamed. |
| `abstracts bib [out] [--only KEY...] [--overwrite] [--prefer openalex\|arxiv]` | Fills missing abstracts from OpenAlex, arXiv, CrossRef, Semantic Scholar, CORE, Springer Nature and Elsevier. |
| `prune tex bib out [--order bib\|appearance]` | Writes only the cited entries. |
| `config ACTION` | Detects, writes and checks `.bib-curator.json` (see above). |
| `keys set\|list\|unset\|path` | Manages your API keys (see below). |

Every check only reports; nothing is fixed behind your back.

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
bib-curator keys set OPENALEX_API_KEY      # or: uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator keys set OPENALEX_API_KEY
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

## Use from issue-pilot

A manuscript repository can make [issue-pilot](https://github.com/INGEOTEC/issue-pilot)
check its bibliography on every issue, with a `test_command` in its
`.issue-pilot.json`:

```json
{"test_command": "uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator verify"}
```

with the manuscripts listed in its `.bib-curator.json`.

## Development

```bash
uv run pytest -q && claude plugin validate .
```

The tests are offline (a socket blocker fails any real connection; HTTP goes
through recorded responses). Node.js 18 or newer is required to run them: the
opencode plugin is tested under `node`, and those tests fail, rather than skip,
without it.

## License

Apache-2.0.
