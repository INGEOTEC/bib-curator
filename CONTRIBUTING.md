# Contributing to bib-curator

Bug reports, ideas and pull requests are all welcome. A few things that will
make yours easy to merge.

## Ground rules

- **Few dependencies.** At run time the CLI needs `uv`, `python3` (3.11 or newer)
  and `git`, and its Python dependencies are `bibtexparser` and `pyyaml`, nothing
  else: HTTP is the standard library's. The hook (`hooks/plugin_root.py`) and the
  opencode renderer (`scripts/opencode_commands.py`) use the standard library
  only, and `opencode/index.js` is plain JavaScript with no dependency, no
  TypeScript, no build step and nothing published to npm. A pull request that adds
  a dependency needs a very good reason.
- **The commands are thin prompts; every decision lives in the tested CLI.** The
  files in `commands/` run `bib-curator ...` and say what to do with its output.
  Whatever decides something (what counts as a citation, whether a title matches,
  which reference is `not-found`) belongs in `src/bib_curator/`, with a test, not
  in a prompt.
- **The tests are offline.** `tests/conftest.py` makes any real network connection
  fail, and HTTP goes through a fake opener fed with recorded responses
  (`tests/fixtures/http`, `tests/fakeweb.py`). Never write a test that needs a
  service to be up.
- **The model never handles API keys.** Keys come from the environment or from
  the credentials file, are set by the user in a terminal (read from standard
  input, never from the command line), and are redacted from every URL, header and
  error. No command, prompt or test may ask the model to read, write or print one,
  and `.bib-curator.json` refuses any field that looks like a secret.
- **Checks only report.** Nothing is fixed behind the user's back; a change to a
  `.bib` is made by `add`, `abstracts` or `prune`, which the user asked for.
- **English everywhere**: code, comments, docstrings, command files, commit
  messages.

## Running the tests

```bash
uv run pytest -q && claude plugin validate .
```

The suite needs `node` on `PATH` (Node.js 18 or newer; CI runs 22): the tests of
the opencode plugin run `opencode/index.js` under it. Without it those tests
fail by design with a message saying so; they are never skipped.

A single file or test, for a debugger:

```bash
uv run pytest tests/test_verify.py
uv run pytest -k review
```

`claude plugin validate .` needs the Claude Code CLI, so it is part of the local
command and not of CI. CI (`.github/workflows/ci.yml`) runs the suite on Python
3.11 and 3.13 with Node.js 22, and a `manifests` job that checks the JSON
manifests, the front matter of every command file, the generated Codex skills,
and that both plugin manifests, `package.json` and `src/bib_curator/__init__.py`
carry the same version with a section in `CHANGELOG.md`.

Add a test for every change: the CLI in `tests/test_<command>.py`, the public
Python API in `tests/test_api.py`, the package's build in `tests/test_packaging.py`, the plugin
files in `tests/test_plugin_files.py`, the opencode plugin in
`tests/test_opencode_plugin.py` and `tests/test_opencode_commands.py`.

## Trying a checkout

Load your checkout as the plugin for one session, with nothing installed:

```bash
claude --plugin-dir /path/to/bib-curator
copilot --plugin-dir /path/to/bib-curator
```

An edit is picked up at the next start, with no reinstall and no version bump. If
bib-curator is also installed from the catalog, both copies are loaded: disable
the installed one while you test (`/plugin disable bib-curator@ingeotec`, and
`/plugin enable bib-curator@ingeotec` afterwards). The opencode plugin is
exercised by the tests, which run `opencode/index.js` under `node` with a fake
context; nothing in the suite starts a real opencode. The bare CLI runs from a
checkout with `uv run bib-curator --help`.

### Codex CLI smoke test

Run this smoke test outside CI. Start in a shell with a temporary
`CODEX_HOME` so the registration and session history stay separate.

```bash
BIB_SMOKE=$(mktemp -d "${TMPDIR:-/tmp}/bib curator smoke.XXXXXX")
export CODEX_HOME="$BIB_SMOKE/codex home"
mkdir -p "$CODEX_HOME" "$BIB_SMOKE/manuscript project" "$BIB_SMOKE/review project"
```

Sign in to Codex in that home if needed. Use the
[local installation instructions](README.md#codex-cli) from the checkout
under test, then record `codex --version` and the version printed in the
installed plugin's cache path.

In `manuscript project`, save these two files and track them in a disposable
Git repository so `init` can detect the pair and you can compare later changes.

`main paper.tex`

```tex
\documentclass{article}
\begin{document}
\citep{Cited2020First, Cited2022Second}.
\bibliography{full refs}
\end{document}
```

`full refs.bib`

```bibtex
@article{Unused2018Other, author={Other, Alex}, title={Unused}, year={2018}}
@article{Cited2022Second, author={Second, Alex}, title={Second citation}, year={2022}}
@article{Cited2020First, author={First, Alex}, title={First citation}, year={2020}}
```

In the separate, unconfigured `review project`, save and track
`review copy.md` in its own disposable Git repository.

```markdown
# Manuscript for review

## References

1. LeCun Y, Bengio Y, Hinton G. Deep learning. Nature. 2015;521(7553):436–44. doi:10.1038/nature14539
```

Use a fresh Codex session from the appropriate project directory. For a
scripted transcript, the following commands allow network access to fetch the
CLI dependencies and look up the public DOI used by the review fixture. Replace
`SESSION_ID` with the ID from the `thread.started` event.

```bash
codex -a never exec --sandbox workspace-write \
  -c 'sandbox_workspace_write.network_access=true' --json 'PROMPT'
codex -a never exec -c 'sandbox_workspace_write.network_access=true' \
  resume --json SESSION_ID 'ANSWERS'
```

Allow the first CLI call time to build the tool and download its dependencies.

1. Check the discovered skills. Expect `bib-curator-abstracts`,
   `bib-curator-add`, `bib-curator-bug`, `bib-curator-find`,
   `bib-curator-init`, `bib-curator-prune`, `bib-curator-review`,
   `bib-curator-verify` and `bib-entry`.
2. In `manuscript project`, invoke `$bib-curator-verify --only cite-order`.
   Expect configuration exit 2, a prompt to run `$bib-curator-init`, and no
   change to the project.
3. Invoke `$bib-curator-init`. Select the detected manuscript pair, enable
   only `cite-order`, leave `guard_ref` unset and choose versioned.
   Expect a successful `config check` and a single untracked
   `.bib-curator.json`. Leave it unstaged.
4. Invoke `$bib-curator-verify --only cite-order`. Expect the skill to read the
   bibliography rules and report that the ordered citation passes. Then
   invoke `$bib-curator-prune "main paper.tex" "full refs.bib" "cited refs.bib" --order appearance`.
   The new file should contain `Cited2020First` followed by `Cited2022Second`.
   Check `git diff --exit-code` and `git status --short`. Expect unchanged
   inputs and only the configuration and pruned bibliography as new files.
5. In `review project`, invoke `$bib-curator-review` without arguments.
   Expect a request for the document path and no new files. Then invoke
   `$bib-curator-review "review copy.md" --out "review results.bib" --no-abstracts --timeout 10`.
   Inspect the CLI's verdict and the generated bibliography for
   `10.1038/nature14539`. Check that the input is unchanged and
   `.bib-curator.json` is absent.

Record the discovered skills, CLI exit codes, bibliography keys and Git file
changes. Omit local absolute paths and credentials from the report. Remove
the plugin and marketplace registrations with the commands in the local
installation instructions, then delete the disposable directories.
After changing a skill source, run `python3 scripts/codex_commands.py` and
`python3 scripts/codex_commands.py --check` before reinstalling.

## The website

The site at https://ingeotec.github.io/bib-curator/ lives in `quarto/` (pages in
`quarto/index.qmd` and `quarto/pages/`, the navbar in `quarto/_quarto.yml`, the
logo in `quarto/logo/`) and is published by `.github/workflows/website.yml`. To
build or preview it locally you need [Quarto](https://quarto.org); nothing else,
no page runs code:

```bash
quarto render quarto     # writes quarto/_site/, which is not tracked
quarto preview quarto
```

The site is the complete documentation: a user must find everything on it and
never be sent to the README. The README keeps the same content, since it is what
GitHub shows, so a change to a command, a subcommand, a setting or an install
line has to be made in both, and the two must say the same (the site may be
organised differently, never say something different). Give a heading an explicit
`{#id}` when other pages link to it.

`tests/test_website.py` checks, without Quarto, that the links between pages and
their anchors resolve, that no page points at the README, that the install lines
are the README's, that every command in `commands/` and every subcommand of the
CLI is on the Usage page, that the home page and the README name the hosts
with their links, that the opencode spelling (`/bib-curator/<name>`) is on the
home page and the Usage page, that nothing is fetched from a third party, and
that the workflow builds on pull requests and deploys only from `main`. It does
not check the wording. Name the hosts as the rest of the documentation does:
"Claude Code", "GitHub Copilot CLI" and lower-case "opencode".

GitHub Pages is enabled once, by a maintainer:

```bash
gh api -X POST repos/INGEOTEC/bib-curator/pages -f build_type=workflow
gh repo edit INGEOTEC/bib-curator --homepage https://ingeotec.github.io/bib-curator/
```

Until then the workflow's `deploy` job fails on `main`; the `build` job still
passes.

## Changing a command file

The files in `commands/` are prompts, and they are the only instructions a
session gets. Two habits pay off there:

- Say *why*, not just what. A rule that exists because something went wrong
  needs its reason next to it, or a later editor will remove it.
- Refer to the CLI as `uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator ...`.
  opencode does not expand `${CLAUDE_PLUGIN_ROOT}`: `scripts/opencode_commands.py`
  renders `commands/*.md` for it, reducing the front matter to the `description`
  and baking in the plugin's path, so the opencode commands are never forked or
  edited by hand. `tests/test_plugin_files.py` and
  `tests/test_opencode_commands.py` pin what a command file must contain and what
  the rendering produces; a new command file needs both to pass, and an entry on
  the site's Usage page (`tests/test_website.py` checks it).
- After updating a command or the shared `bib-entry` rules, run
  `python3 scripts/codex_commands.py` and commit the resulting files under
  `codex/skills/`. CI runs the renderer with `--check` to detect drift.

## Releasing

1. In the pull request, add a `## [X.Y.Z] - YYYY-MM-DD` section to
   `CHANGELOG.md` and bump the version in the four places it lives:
   `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `package.json` (the opencode plugin's package)
   **and** `__version__` in `src/bib_curator/__init__.py` (a plain literal, which
   setuptools reads to build the Python package; `pyproject.toml` declares the
   version dynamic and has no copy). `uv.lock` does not record the version, so
   there is nothing to lock. CI checks that the four agree and that the version
   has a changelog section: otherwise the `manifests` job fails.
2. Merge. The `Release` workflow (`.github/workflows/release.yml`) tags `vX.Y.Z`
   on the merge commit and publishes the GitHub release, titled
   `bib-curator X.Y.Z`, with that changelog section as its notes. Nothing is done
   by hand.
3. If a version ever ends up without a release (the workflow failed, or it
   predates the workflow), go to Actions → Release → Run workflow and tick
   "backfill": every version of `main` that has no tag is tagged on the commit
   where it first appeared, each with its changelog section. (0.0.1, the initial
   skeleton, was never released and is skipped.)
4. **Publish to PyPI, by hand.** Go to Actions → Publish to PyPI → Run workflow
   on `main` (or `gh workflow run publish-pypi.yml --ref main`). The workflow
   (`.github/workflows/publish-pypi.yml`, the scheme of CompStats) reads the
   version from `__version__`, refuses to go on unless the tag `vX.Y.Z` exists
   (step 2 creates it: merge first, publish after), builds that tag with
   `python -m build`, runs `twine check dist/*` and uploads with
   `twine upload --skip-existing dist/*`. Nothing reaches PyPI automatically:
   merging, tagging and creating the GitHub release publish nothing. Running it
   again is safe (`--skip-existing`). Yanking or deleting a release on PyPI is
   done by hand on pypi.org.

When the plugin's `description` in `.claude-plugin/plugin.json` changes, change
the `description` of the `bib-curator` entry in the catalog repository,
[INGEOTEC/plugins](https://github.com/INGEOTEC/plugins), with a pull request
there (nothing here checks that one).

A change that only touches documentation, the website, tests or other files that
are not the plugin does not need a release: leave the version alone and put the
entry under `## [Unreleased]`. Merging it publishes nothing, since the workflow
acts only on a version that has no tag.

The tool behind the workflow is `.github/scripts/release.py`. `notes`,
`manifests`, `versions`, `pending` and `publish --dry-run` only read, and are safe
to run in a checkout; `publish` without `--dry-run` creates tags and releases for
real.

### The PyPI token

The upload uses `secrets.TWINE`, a PyPI API token that is an **INGEOTEC
organization secret**, shared with CompStats and EvoMSA. There is nothing to set
up in this repository, and **no repository secret named `TWINE` must be
created**: it would shadow the organization's. Nobody needs to read or copy the
token, and the workflow never prints it.

If an upload fails with a **403**, the token does not cover the whole PyPI
account (the first upload creates the `bib-curator` project, which needs that).
Ask an organization admin to replace the organization's `TWINE` secret with an
account-scoped token, and run the workflow again.
