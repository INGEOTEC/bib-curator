---
description: Add verified BibTeX entries from DOIs or arXiv ids, appended at the end of the .bib with the reason
argument-hint: "<DOI or arXiv id>... --reason <why, e.g. #12> [--bib FILE] [--dry-run]"
allowed-tools: Bash, Read
---

Add references to the project's `.bib` with bib-curator.

First, check that the project is configured. This is the first step, before
anything else (including reading any file):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config check
```

If it fails, repeat its message to the user, tell them to run
`/bib-curator:init`, and **stop**: run nothing else, do not suggest passing
files, and do not create `.bib-curator.json` yourself.

Then read the rules for entries, and follow them:

```bash
cat "${CLAUDE_PLUGIN_ROOT}/skills/bib-entry/SKILL.md"
```

`add` takes only DOIs and arXiv ids, and a required `--reason` (why the entries
are added, e.g. an issue like `#12`). If the user gave titles, list numbers or no
reason, do not guess: ask for the identifiers (offer `/bib-curator:find` to look
them up) or for the reason.

Then run, from the project's directory:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator add $ARGUMENTS
```

The CLI fetches each entry from CrossRef or arXiv, gives it a key that follows
`LastnameYearFirstwordLastword`, refuses duplicates, checks the metadata and
the link, fills the abstract when a source has one, and appends it at the end
of the `.bib` under a `% Added for <reason>; verified against <source> on
<date>` comment. Report, for each identifier, the key it got (or why it was
refused or failed), and where the entries were written. Do not edit the `.bib`
by hand to "fix" a refusal: a refused or failed identifier stays out until the
user decides.

**API keys.** If the output says a key is missing or a service answered 429,
tell the user which key would help and that they set it themselves, in their own
terminal (the value is read from standard input and stored outside the
project):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator keys set NAME
```

Never ask the user to give you a key, never read, print or write one, and never
put one in any file of the project.
