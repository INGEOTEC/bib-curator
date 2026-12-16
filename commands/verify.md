---
description: Run bib-curator's checks (links, metadata, key names, citation order, guard) on the manuscripts of .bib-curator.json
argument-hint: "[tex bib] [--only CHECK...] [--ref REF] [--timeout S]"
allowed-tools: Bash, Read
---

Verify the project's bibliography with bib-curator.

First, check that the project is configured. This is the first step, before
anything else (including reading any file):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config check
```

If it fails, repeat its message to the user, tell them to run
`/bib-curator:init`, and **stop**: run nothing else, do not suggest passing
files, and do not create `.bib-curator.json` yourself.

Then read the rules for entries, so that any fix you propose follows them:

```bash
cat "${CLAUDE_PLUGIN_ROOT}/skills/bib-entry/SKILL.md"
```

Then run, from the project's directory:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator verify $ARGUMENTS
```

Without arguments it checks every manuscript listed in `.bib-curator.json`
(`manuscripts`), running the checks enabled there (`checks`; by default
`verify-links`, `verify-metadata`, `key-names`, `cite-order` and `guard`). If it
says the project is not configured, tell the user to run `/bib-curator:init`
and stop.

Report the result: one line per check (passed or failed) and, for each failure,
the offending entries exactly as the CLI printed them (key, field, ours vs the
source's). The checks only report; do not change the `.bib` unless the user asks,
and then only as the skill allows (never delete or rename an entry, keep the
original title spelling). A key rename or a metadata correction is a decision for
the user, so propose it instead of applying it.

**API keys.** If the output says a key is missing or a service answered 429,
tell the user which key would help and that they set it themselves, in their own
terminal (the value is read from standard input and stored outside the
project):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator keys set NAME
```

Never ask the user to give you a key, never read, print or write one, and never
put one in any file of the project.
