# Changelog

All notable changes to bib-curator are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
follows [semantic versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.8.0] - 2026-12-31

### Added

- A Codex plugin with all eight bib-curator commands and the `bib-entry`
  editing rules. The skills are generated from the shared Markdown and ship
  ready to use.
- Local Codex CLI installation instructions, skill examples and a reproducible
  CLI smoke test.

## [0.7.0] - 2026-12-19

### Added

- **`python -m bib_curator`** runs the command line (`src/bib_curator/__main__.py`),
  the same as the `bib-curator` script, so the CLI can be used from the Python
  interpreter of any environment where the package is installed.

### Changed

- **PyPI shows a description written for the Python package** (`README-pypi.md`):
  installation, the command line (`bib-curator` and `python -m bib_curator`), the
  API and API keys. The GitHub README stays about the plugin. On the website,
  *Python library* is now *Python package* and starts with installation and the
  command line.
- The API keys documentation (README, README-pypi and the website) now shows
  `python -m bib_curator keys set` and `uvx bib-curator keys set`, next to
  `bib-curator keys set`.

## [0.6.0] - 2026-12-18

### Added

- **A public Python API, `bib_curator.api`** (issue #25), so that other programs
  can use bib-curator as a library. It reads a `.bib`; lists the keys a document
  cites (`.tex`, `.qmd`, `.md`, a `_quarto.yml` project); prunes a `.bib` to
  what is cited; resolves a DOI, an arXiv id or a title into a record and builds
  a BibTeX entry with a consistent key; finds references by topic; verifies
  links and metadata; checks the citation order; guards against removed or
  renamed entries; finds the abstract of an entry; and extracts the references
  of a plain-text bibliography. Its functions return data, never print or exit,
  and raise `BibCuratorError` subclasses. Only `bib_curator.api` and the command
  line are public: the rest of the package may change in any release. It is
  documented in the README and on the website (*Python library*).
- **A workflow to publish to PyPI** (issue #26), `.github/workflows/publish-pypi.yml`,
  modelled on CompStats': it runs only by hand (`workflow_dispatch`), refuses to
  go on unless the tag `v<version>` exists, builds that tag with `python -m build`,
  runs `twine check` and uploads with `twine upload --skip-existing`, using the
  INGEOTEC organization secret `TWINE`. Merging, tagging and creating the GitHub
  release publish nothing. The README and the website show `pip install
  bib-curator` and `uvx bib-curator`, next to the `git+https` form.
- `py.typed`, so type checkers read the package's annotations, and PyPI metadata:
  classifiers, a description that covers LaTeX and Pandoc/Quarto bibliographies,
  and the Documentation, Issues and Changelog links.

### Changed

- **The package is built with setuptools instead of hatchling**, as the other
  INGEOTEC packages are. Its version is the plain literal `__version__` in
  `src/bib_curator/__init__.py` (read by setuptools without importing the
  package), no longer a copy in `pyproject.toml` and a lookup in the installed
  metadata. `release.py manifests` and the tests compare that literal with
  `plugin.json` and `package.json`.
- **`bibtexparser` is required as `>=1.4.4,<2`** instead of exactly `1.4.4`, so it
  no longer conflicts with other packages that use it. Version 2 is a different
  API and is not supported.
- **The source distribution holds only the package**, `README.md`, `LICENSE`,
  `NOTICE`, `CHANGELOG.md` and `pyproject.toml`: no longer the plugin's commands,
  the workflows, the website or the lock file.
- The README's logo uses absolute URLs, so it shows on PyPI.
- The command line's output and exit codes are unchanged. `find`, `verify-metadata`
  and `guard` now compute their result in a function that returns data and print
  it afterwards.

## [0.5.0] - 2026-12-17

### Added

- **`/bib-curator:bug`** (`/bib-curator/bug` in opencode) (issue #23): reports a
  bib-curator bug as a GitHub issue in INGEOTEC/bib-curator, with the label
  `bug`, right after a command failed. It collects the failed command, the error
  output and the environment (versions, OS), redacts home paths, user and host
  names, e-mails, keys and tokens, the git remote and manuscript names, asks
  separately before including the minimal bibliographic entry, looks for
  duplicates, shows the exact title and body and says the repository is public,
  and sends nothing until the user chooses *Send it*. Without an authenticated
  `gh` it gives a prefilled `issues/new?labels=bug` link. A prompt only (no CLI
  subcommand), exempt from the configuration check. It is the same command in
  Claude Code, GitHub Copilot CLI and opencode, with tests for each host
  (`tests/test_bug_hosts.py`) and a manual run in each with `gh` unable to
  authenticate.
- **A logo and a visual identity** (issue #18): the symbol, a pair of BibTeX
  braces around a check mark, and the full logo in light, dark and one-colour
  versions, in `quarto/logo/`, with the same palette as issue-pilot. The README
  opens with the logo and switches to the dark one in dark mode.
- **A website** (issue #19), built with Quarto from `quarto/` and published to
  GitHub Pages at <https://ingeotec.github.io/bib-curator/> by
  `.github/workflows/website.yml`: install, usage, Pandoc and Quarto documents,
  reviewing a manuscript, configuration, API keys and use from issue-pilot. The
  README links to it.
- **`CHANGELOG.md`, `CONTRIBUTING.md`, a CI workflow and a release workflow**
  (issue #20). CI runs the tests on Python 3.11 and 3.13 and checks the
  manifests; every version of `main` that has no tag is tagged and published as
  a GitHub release, with its changelog section as the notes
  (`.github/scripts/release.py`).

### Changed

- **The workflows use actions that run on Node.js 24**: `actions/checkout@v7`,
  `actions/setup-node@v7`, `astral-sh/setup-uv@v10.4.2` (it no longer
  publishes a major tag), `actions/upload-pages-artifact@v5` and
  `actions/deploy-pages@v5`, so GitHub no longer warns that Node.js 20 is
  deprecated.

## [0.4.0] - 2026-12-16

### Removed

- **The `key-names` check, the `bib-curator key-names` subcommand and the
  `key_pattern` field of `.bib-curator.json`** (issue #15). On an existing
  bibliography the check failed for almost every hand-written or imported key,
  and since renaming keys is forbidden and `guard` fails when a key changes,
  nobody could act on the failure. `bib-curator key-names` and
  `verify --only key-names` are now usage errors (exit 2). This is a breaking
  change.

### Changed

- **Old configuration files still load.** `"key-names"` in `checks` and a
  top-level `key_pattern` are ignored, with one warning on stderr and no change
  to the exit status; a `checks` list that held only `key-names` falls back to
  the four default checks. `config write` removes the obsolete entries and
  reports each one, `config current` hides them and `config show` no longer
  prints `key_pattern`.
- `add` keeps generating `LastnameYearFirstwordLastword` keys, with `a`/`b`
  suffixes (the code moved into `entry_builder.py`).

## [0.3.0] - 2026-12-16

### Added

- **`bib-curator review` and `/bib-curator:review`** (issues #11 and #12):
  review a document whose bibliography is plain text, such as a submission
  converted from PDF to markdown. Each reference is found by DOI (CrossRef, or
  the agency that registered it), by arXiv id, or by a title search (CrossRef,
  then OpenAlex, then arXiv) with strict acceptance rules; its link is checked
  and the metadata as the manuscript wrote it is compared with the source. It
  writes a `.bib` with the records it found, each under a `% [N] <original
  text>` comment, and reports the references it could not find, never inventing
  an entry. It needs no `.bib-curator.json`.
- **`bib-curator references DOCUMENT`**: offline; finds the references section of
  a markdown or text document and splits it into entries, with each one's DOI,
  arXiv id, URL, year, family names, title and venue.
- **Pandoc and Quarto documents** (issue #13): `verify-links`, `verify-metadata`,
  `cite-order` and `prune` read `.qmd`, `.md`, `.markdown` and `.Rmd` files with
  Pandoc's citation syntax (`[@a; @b]`, prefixes and locators, `[-@key]`,
  narrative citations, `nocite`), leaving out Quarto cross-references, code,
  math, comments and e-mail addresses.
- **Quarto projects** (issue #14): `_quarto.yml` plays the part of the `.tex`, so
  a book or website is one manuscript whose cited keys are the union of the
  documents that use the `.bib`. `config detect` and `/bib-curator:init` propose
  it, and `config check` reports an invalid `_quarto.yml` or a missing document.
  New dependency: `pyyaml`.

## [0.2.0] - 2026-12-16

### Added

- **`/bib-curator:init` and `bib-curator config`** (issue #8), with the actions
  `detect`, `current`, `write`, `check`, `show`, `exclude` and `tracking`: the
  project is configured once, in `.bib-curator.json`, from a proposal the user
  confirms. Nothing is committed or pushed.
- A "Getting started" section in the README.

### Changed

- **The plugin's commands refuse to run until the project is configured**: `find`,
  `add`, `verify`, `abstracts` and `prune` start with `config check` and, when it
  fails, point at `/bib-curator:init`. The bare CLI still takes its files as
  arguments.

## [0.1.0] - 2026-12-15

### Added

- **The `bib-curator` command-line tool and the plugin for Claude Code, GitHub
  Copilot CLI and opencode** (issues #2 to #6). Subcommands: `prune`,
  `cite-order`, `verify-links`, `verify-metadata`, `key-names`, `guard`,
  `verify`, `abstracts`, `find`, `add` and `keys`.
  - `find` searches OpenAlex, falling back to Semantic Scholar, with arXiv for
    preprints, and marks the candidates already in the `.bib`.
  - `add` builds entries from DOIs or arXiv ids, keys them, refuses duplicates,
    verifies metadata and link, fills the abstract and appends the entry with the
    reason it was added.
  - `verify` runs the checks enabled in `.bib-curator.json`; `guard` fails when an
    entry present at a git ref was deleted or renamed.
  - `abstracts` fills the missing abstracts from OpenAlex, arXiv, CrossRef,
    Semantic Scholar, CORE, Springer Nature and Elsevier.
  - API keys come from the environment or from a credentials file that is
    ignored when others can read it or when it is inside a git working tree; the
    values are read from standard input only and redacted from every URL, header
    and error.
- **The plugin**: the commands `find`, `add`, `verify`, `abstracts` and `prune`,
  each running the CLI from the plugin's own directory; the `bib-entry` skill;
  a `UserPromptSubmit` hook that tells Copilot CLI where the plugin lives; and
  the opencode plugin (`opencode/index.js`), which registers the commands as
  `/bib-curator/<name>`.
- The tests are offline: a socket blocker fails any real connection and HTTP goes
  through recorded responses.

### Fixed

- `\setcitestyle{...}` options were read as citations, and `key-names` cut words
  at hyphens and dots.
- `verify-metadata` reported false mismatches for CrossRef subtitles, Unicode
  dashes and `ß`, and reported DOIs registered outside CrossRef as not found.
- `abstracts` rewrote the whole `.bib`, moving its `%` comments; it now re-writes
  only the entries that got an abstract.
- `verify` showed absolute paths in its headers; they are now relative to the
  working directory.
