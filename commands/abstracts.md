---
description: Fill missing abstracts of a .bib from OpenAlex, arXiv, CrossRef, Semantic Scholar, CORE and publisher APIs
argument-hint: "<bib> [output.bib] [--only KEY...] [--overwrite] [--prefer openalex|arxiv]"
allowed-tools: Bash, Read
---

Fill the missing `abstract` fields of a `.bib` with bib-curator.

First, check that the project is configured. This is the first step, before
anything else (including reading any file):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config check
```

If it fails, repeat its message to the user, tell them to run
`/bib-curator:init`, and **stop**: run nothing else, do not suggest passing
files, and do not create `.bib-curator.json` yourself.

Then run, from the project's directory:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator abstracts $ARGUMENTS
```

If no `.bib` was given, look at `.bib-curator.json` (its `manuscripts`) or ask
the user which file to complete; do not guess between several.

The CLI keeps the order and every other field of the entries; it only adds
abstracts (or replaces them with `--overwrite`). Report how many abstracts were
added, from which sources, which entries still have none, and the `Notes:` it
printed (rate limits, an exhausted OpenAlex budget, searches that were cut).

**API keys.** If the output says a key is missing, a budget is exhausted or a
service answered 429, tell the user which key would help and that they set it
themselves, in their own terminal (the value is read from standard input and
stored outside the project):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator keys set NAME
```

Never ask the user to give you a key, never read, print or write one, and never
put one in any file of the project.
