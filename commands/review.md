---
description: Review a document whose bibliography is plain text; find each reference, verify it and report which cannot be found
argument-hint: "<document.md|.txt> [--out BIB] [--overwrite] [--no-abstracts] [--json] [--timeout S]"
allowed-tools: Bash, Read
---

Review the plain-text bibliography of a document with bib-curator: a manuscript
received for review and converted from PDF to markdown, for example. The CLI
comes from the plugin's own directory, so nothing has to be installed.

Unlike the other commands, this one **does not start with `config check`**: it
reviews a document given as an argument, not a configured project, and it needs
no `.bib-curator.json` (when there is one it uses its `timeout` and `sources`).

If no document was given, ask the user for the path of the document and run
nothing else.

Otherwise run this one command from the directory the user works in:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator review $ARGUMENTS
```

It finds the references section, finds every reference (by DOI at CrossRef, by
arXiv id, or by title), checks its link, compares what the document says
(family names, title, venue, year) with the source, fills in abstracts, and
writes `<document stem>.bib` next to the document (or `--out`). It refuses to
overwrite an existing `.bib` unless `--overwrite` is given: if it says the file
exists, tell the user and ask before adding `--overwrite`. A run with many
references takes minutes: that is normal.

Exit code 1 only means that something needs looking at; it is not a failure of
the command. Exit code 2 means a usage error (no references section, the `.bib`
already exists): show the message.

Then report, in this order and exactly as the CLI printed it (do not invent
references, candidates or fields it does not contain):

1. **The summary line** (how many references are verified, mismatch,
   broken-link, unverified-metadata, not-found, error) and where the `.bib` was
   written.
2. **The references not found first**: the "Not found" block, each reference with
   its number, its original text, what was tried and the best rejected candidate
   with the reason it was rejected, so the user can judge whether the reference
   is wrong or the search missed it. A DOI reported as "DOI not registered" is
   itself the finding.
3. **Then the mismatches and broken links**, with `ours` and the source's value
   side by side. `unverified-metadata` means the DOI exists but belongs to an
   agency (DataCite, ...) whose metadata was not compared; `error` means a
   service did not answer for that reference, so it is not known whether it
   exists: suggest running again later.

You **do not edit the document or the generated `.bib`** unless the user asks.
The `.bib` has one entry per reference found, each under a `% [N] ...` comment
with the original text; the references not found are `% NOT FOUND [N] ...`
comments at the end, never invented entries. Body citations (`[1]`, `[5,6]`) are
not checked.

**API keys.** If the output says a key is missing or a service answered 429,
tell the user which key would help and that they set it themselves, in their own
terminal (the value is read from standard input and stored outside the
project):

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator keys set NAME
```

Never ask the user to give you a key, never read, print or write one, and never
put one in any file of the project.
