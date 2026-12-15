---
name: bib-entry
description: Rules for adding and editing entries of a LaTeX bibliography (.bib) with bib-curator - verify before adding, key pattern, the appended block and its comment, never delete or rename, keep title spelling, never put API keys in the project. Use before changing any .bib file.
---

# Adding and editing `.bib` entries

These rules hold for every change to a `.bib` in a project that uses
bib-curator. The CLI applies them for you; follow them by hand only for the
rare edit it cannot make.

## Adding entries

- **Use `add`, not hand-written entries.** Add references with
  `bib-curator add <DOI or arXiv id>... --reason <why>` (in Claude Code and
  Copilot CLI `/bib-curator:add`, in opencode `/bib-curator/add`). It takes only
  DOIs and arXiv ids; find them with `bib-curator find <topic>`.
- **Verify before adding.** Every new entry is built from its source (CrossRef
  for a DOI, arXiv for an arXiv id) and checked against it (title, authors in
  order, venue, year) and its link must resolve. An entry that fails is not
  added; do not add it by hand instead.
- **Key pattern.** Keys are `LastnameYearFirstwordLastword`: the first author's
  family name, the year, and the first and last significant words of the title,
  in ASCII CamelCase (for example `Colombo2025LegisSearchModels`). When a
  different work already has that key, a suffix `a`, `b`, ... is added. A
  project may set its own pattern in `key_pattern` of `.bib-curator.json`.
- **The appended block.** New entries go at the end of the `.bib`, after
  everything already there, each under one comment line:

  ```
  % Added for <reason>; verified against <CrossRef|arXiv> on <YYYY-MM-DD>
  @article{Lastname2024FirstLast,
    ...
  }
  ```

  The reason is required: an issue (`#12`) or a few words saying why the entry
  is there.

## Editing entries

- **Never delete or rename an entry.** Other documents, branches and
  collaborators may cite it. `bib-curator guard` fails when an entry that
  exists on the base branch was deleted or had its key changed. Pruning a
  bibliography to what one manuscript cites is done into a *separate* output
  file with `bib-curator prune`, unless the user explicitly asks otherwise.
- **Keep the original title spelling.** Do not change capitalisation, accents,
  or punctuation of a title to "tidy" it; protect words that must keep their
  case with braces only if the user asks.
- **Report, do not fix silently.** `verify` reports mismatches (wrong author
  order, title, venue, year, a link that does not resolve, a key off the
  pattern); which side is right is the user's decision. Propose the change and
  apply it only when asked.
- Do not reorder entries and do not reformat parts of the file you were not
  asked to touch.

## API keys

- Keys (`OPENALEX_API_KEY`, `S2_API_KEY`, `CORE_API_KEY`, `SPRINGER_API_KEY`,
  `ELSEVIER_API_KEY`) and the contact address `BIB_CURATOR_MAILTO` are read from
  the environment, then from the user's
  `~/.config/bib-curator/credentials.json`.
- The **user** sets them, in their own terminal:
  `bib-curator keys set NAME` (or
  `uvx --from <plugin directory> bib-curator keys set NAME`); the value is read
  from standard input.
- Never ask for a key, never read, print or write one, and never put one in any
  file of the project: not in the `.bib`, not in `.bib-curator.json` (which
  refuses them), not in a `.env`, not in a commit.
