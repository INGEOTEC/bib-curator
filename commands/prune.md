---
description: Write a .bib with only the entries a .tex cites (in .bib order or order of appearance)
argument-hint: "<tex> <bib> <output.bib> [--order bib|appearance]"
allowed-tools: Bash, Read
---

Keep only the cited entries of a `.bib` with bib-curator.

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
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator prune $ARGUMENTS
```

It needs the `.tex`, the `.bib` and the output file. If any of them is missing,
ask the user; and if the output is the same file as the input `.bib`, confirm
with the user first, because the entries that are not cited will be removed from
it (the original stays in git, if the file is tracked).

Report the numbers it printed (citations found, entries written) and any warning
about cited keys that are not in the `.bib`: those are citations without an
entry, which `/bib-curator:add` can fix from their DOI or arXiv id.
