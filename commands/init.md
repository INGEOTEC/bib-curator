---
description: Configure bib-curator for this project (manuscripts, checks, guard ref), creating .bib-curator.json
allowed-tools: Bash, Read
---

Set up bib-curator for this project.

Every other bib-curator command refuses to run until the project is configured,
and that is deliberate: which `.tex` goes with which `.bib` is something the
project knows and a session should not guess each time. Decided once here, it
is written to `.bib-curator.json` and every command uses it.

**You never write `.bib-curator.json` yourself** (no file-writing tool, no
`echo >`, no editor): only `bib-curator config write` does, because it merges
your answers over what the file already has, validates the result and writes it
atomically. A file rewritten by hand keeps only what the session remembered, and
the settings init does not ask about (`key_pattern`, `sources`, `timeout`) would
be lost.

Run every command below from the project's directory.

## 1. See what the project suggests

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config detect
```

prints a proposal as JSON: `manuscripts` (each `.tex` with a `\documentclass` and
an uncommented `\bibliography{...}` or `\addbibresource{...}`, paired with the
`.bib` it names), `unresolved` (references whose file does not exist),
`unreferenced_bibs` (`.bib` files no document uses), `guard_ref` and `checks`, and
`skipped` when it set something aside (a notebook, an unreadable `_quarto.yml`).
It is a proposal, not an answer.

Each manuscript has a `kind`, so you can describe it to the user:

- `latex`: a `.tex` and its `.bib`;
- `quarto-project`: a Quarto project (`_quarto.yml`) as **one** manuscript,
  paired with a `.bib` named by its top-level `bibliography:`; the citations are
  those of every document of the project that uses that `.bib`;
- `pandoc`: a `.qmd`/`.md`/`.Rmd` document whose own front matter declares a
  `bibliography:` (a chapter with its own `.bib`, or a standalone document).

`kind` exists only in the proposal. **Never pass it to `config write`**: the
file only has `tex` and `bib` for each manuscript (`write` refuses anything
else). The field is still called `tex` even when it points to a `.qmd` or to a
`_quarto.yml`. Rendering output (`_book/`, `_site/`, `_freeze/`) and the
`_quarto-<profile>.yml` profiles are ignored by `detect`. Then:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config current
```

prints the fields the project's `.bib-curator.json` itself contains (`{}` when
there is none). When it prints anything the project is already configured: each
question of step 3 offers the **current** value first, marked as current, and the
detected one as the alternative. A value the user set by hand is not to be
replaced by a detected one just because detection runs again. If it fails
because the file is not valid, show its message and stop: `write` would refuse
the file too.

## 2. Check the proposal against the project

Look at what `detect` printed and at the files it names (read them with `Read` if
needed). Say plainly what you noticed: a `.tex` that is only a fragment or a
backup copy, `unresolved` references (a typo, or a `.bib` that is not in the
project), and `unreferenced_bibs` (a `.bib` no document uses: maybe a leftover,
maybe the one the user wants). If `manuscripts` is empty, explain why from
`unresolved` and the files, and ask the user for the `.tex`/`.bib` pairs they
want (the "Other" answer): do not invent paths. For a Quarto project, the
recommended answer is the `quarto-project` pair (`_quarto.yml` plus its `.bib`),
**not** one pair per chapter: each link is then checked once, and `prune` keeps
everything the whole book cites. Offer a `pandoc` pair only for a chapter or a
document that really has its own `.bib`.

## 3. Ask the user

Use your host's question tool (`AskUserQuestion` in Claude Code, `question` in
opencode, `ask_user` in Copilot CLI), **one call with these four questions**, and
a follow-up call only if they do not fit in one. Offer the detected value first,
marked as recommended (on an already configured project, the current value first,
marked as current).

1. **Manuscripts** (multi-select): the detected `(tex, bib)` pairs (without
   their `kind`), the ones in the current configuration first on a re-run. If the tool shows few options,
   print the whole list in the message and offer groups ("all of them", "only
   these") plus "Other" for a typed list. When many `.tex` share one `.bib`, say
   so, and say that one representative `.tex` per `.bib` is enough for
   `verify-links` and `verify-metadata` (they look at the `.bib` and the keys cited),
   but `cite-order` and the set of cited keys depend on each `.tex`, so every
   document that matters should be listed for those.
2. **Checks**: which of `verify-links`, `verify-metadata`, `key-names`,
   `cite-order` and `guard` `verify` runs. All five recommended.
3. **`guard_ref`**: the git reference the `guard` check compares the `.bib`
   against (entries must not disappear relative to it). The detected one is
   recommended; when `detect` printed `null` there is none to propose, offer
   "no guard reference" (`null`, the check takes its own default) and "Other".
4. **Versioned or kept out of git** (`.bib-curator.json`):
   - *versioned* is shared and travels with the project, so everyone who works on
     it gets the same configuration; on Overleaf it shows up as a file in the
     project;
   - *kept out of git* (`.git/info/exclude`: only this clone knows) leaves no
     trace, but has to be recreated in every clone.

Do not ask about `key_pattern`, `sources` or `timeout`: they keep their defaults,
or whatever the file already has, unless the user brings them up.

## 4. Write it

If the file is to be kept out of git, run this **before** writing it:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config exclude .bib-curator.json
```

If it refuses because the file is already versioned, show its message and stop:
it says how a versioned file becomes an ignored one.

Write the answers, as a JSON object of just the fields the user answered (or
changed), to a new file **outside the project**, in the system temporary
directory, so it is not left behind as an untracked file:

```bash
VALUES="$(mktemp "${TMPDIR:-/tmp}/bib-curator-values.XXXXXX.json")"
```

The object has the form
`{"manuscripts": [{"tex": "main.tex", "bib": "refs.bib"}], "checks": [...], "guard_ref": "origin/main"}`.
Paths are relative to the project root, with forward slashes. A value of `null`
removes a field (for example `guard_ref` when the user wants none). Then:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config write --values-file "$VALUES"
rm -f "$VALUES"
```

(Put the JSON into `$VALUES` with a shell here-document with a quoted
delimiter, `cat > "$VALUES" <<'JSON' ... JSON`: that is a temporary file outside
the project, not the project's configuration.) `write` merges the answers over
the existing file, keeps every field it was not given exactly as it was,
validates the result before touching anything and prints one line per field:
`added`, `changed`, `removed` or `unchanged`. If it refuses (exit 2) it printed
why and left the file as it was: show that, fix the answers and run it again.
Keep its output for step 5.

Then prove the result:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config check
```

If that reports a problem (a listed file that does not exist, for example), fix
the answers and write again. Do not report success on an unchecked file.

## 5. Report

Show the final configuration (`uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config show`), and say what you inferred versus
what the user chose. Say what changed from `write`'s output (`added`, `changed`,
`removed`, `unchanged`), not from memory. Then ask the CLI, do not repeat the
answer from memory:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config tracking .bib-curator.json
```

and say whether the file is `versioned`, `ignored` or `untracked`. When the user
chose to version it, expect `untracked` until they `git add` it: say so. init
never commits or pushes: committing the file, when it is versioned, is up to the
user. Finish by pointing at the next step:

```
/bib-curator:verify
```
