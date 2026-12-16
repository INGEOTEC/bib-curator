---
description: Search references by topic (OpenAlex, then Semantic Scholar; arXiv with --arxiv) and mark those already in the .bib
argument-hint: "<topic words> [--arxiv] [--from-year Y] [--to-year Y] [--type T] [--limit N] [--bib FILE]"
allowed-tools: Bash, Read
---

Search references for the user's topic with bib-curator. The CLI comes from the
plugin's own directory, so nothing has to be installed in the project.

First, check that the project is configured. This is the first step, before
anything else (including reading any file):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config check
```

If it fails, repeat its message to the user, tell them to run
`/bib-curator:init`, and **stop**: run nothing else, do not suggest passing
files, and do not create `.bib-curator.json` yourself.

Then run this one command from the project's directory:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator find $ARGUMENTS
```

If no topic was given, ask the user what to search for instead of running it.

Then report the result:

- Say which source answered (`Source: ...` lines) and, if a source failed or
  was out of budget, say so in one sentence using the `Notes:` the CLI printed.
- Show the candidates as a short numbered list: title, year, first authors,
  venue, the DOI or arXiv id, and whether it is already in the `.bib` (the CLI
  marks those with `[already in the .bib as KEY]`). Do not invent candidates or
  fields the output does not contain.
- To add any of them, the user (or you, when asked) runs
  `/bib-curator:add <DOI or arXiv id> --reason <why>` with the identifiers
  printed here; `add` never takes titles or list numbers.

**API keys.** If the output says a key is missing or a service answered 429,
tell the user which key would help and that they set it themselves, in their own
terminal (the value is read from standard input and stored outside the
project):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator keys set NAME
```

Never ask the user to give you a key, never read, print or write one, and never
put one in any file of the project.
