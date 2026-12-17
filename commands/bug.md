---
description: Report a bib-curator bug to INGEOTEC/bib-curator as a GitHub issue, after showing you the exact report and asking
argument-hint: "[what went wrong]"
allowed-tools: Bash, Read
---

Report a bug in bib-curator as a GitHub issue in **INGEOTEC/bib-curator**, with
the label `bug`. Run it right after a bib-curator command failed (a traceback,
a wrong verdict, a check that refuses a valid entry).

Unlike the other commands, this one **does not start with a configuration
check**: a bug report has to work in a project that is not configured and after
any failure. It runs no `bib-curator` subcommand for the report itself: you
collect, redact and submit with tools that already exist (`gh`, `uname`,
`--version` flags and read-only bib-curator commands).

**Hosts.** This command runs the same in Claude Code, GitHub Copilot CLI and
opencode; only the names differ:

| | Claude Code | Copilot CLI | opencode |
| --- | --- | --- | --- |
| This command | `/bib-curator:bug` | `/bib-curator:bug` | `/bib-curator/bug` |
| Question tool | `AskUserQuestion` | `ask_user` | `question` |
| Host version | `claude --version` | `copilot --version` | `opencode --version` |
| Unattended | `claude -p` | `copilot -p` | `opencode run` |

An unattended session cannot answer the question of step 7, so it never sends:
it leaves the draft and stops.

**The repository is public: whatever is sent is published and indexed.** Never
send personal information, and send nothing the user has not approved, as the
exact text, in step 7. Never read, print or write an API key, and never read
`~/.config/bib-curator/credentials.json`, dump the environment variables or read
the shell history.

## 1. What happened

From this session, collect: the command that failed and its arguments, the full
error output or traceback, what the user expected and what happened instead.
`$ARGUMENTS` is the user's own description of the problem.

Write down only what the session or the user said. Do not invent steps, an
expected behaviour or a cause: say what was not captured (the traceback, the
arguments) instead.

If the session holds no failure and `$ARGUMENTS` is empty, ask the user to
describe what went wrong and **stop** until they do. Run nothing else.

## 2. Environment

Read-only, one line each:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator --version
uname -sr
python3 --version
uv --version
```

(For the bib-curator version you can read `version` in
`${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json` instead.) Add the version of
the host this session runs in (`claude --version`, `copilot --version` or
`opencode --version`, from the table above). Use `uname -sr` only: never `uname -a` or `uname -n`, they
print the hostname.

If it is relevant to the failure, add the project's configuration:

```bash
uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config show
```

keeping only `checks`, `sources`, `timeout` and the *kind* of each manuscript
(for example "one Quarto project", "two .tex"), not file names. If there is no
configuration, say so and go on.

## 3. Redaction

Before drafting, remove or replace, **everywhere** in the text (title, error
output, paths, configuration):

- absolute paths: the home directory becomes `~` and the project directory
  `<project>`; user names and the hostname, anywhere (also inside paths and
  prompts);
- e-mail addresses; people's names other than the bibliographic authors of an
  entry the user consents to include (step 4); institution names taken from the
  user's environment;
- any API key, token or secret: the values of the `*_API_KEY` variables,
  `ghp_`, `gho_`, `github_pat_` and `sk-` style tokens, `Authorization` headers,
  `token=`, `key=` and `api_key=` query parameters, URLs with credentials;
- the project's git remote URL, repository and organisation names, and IP
  addresses;
- manuscript file names and titles, and any text of the manuscript.

**When in doubt, leave it out.** Error messages keep their structure, with the
redacted pieces as placeholders (`<project>/refs.bib` style).

## 4. Minimal reproducing content, asked separately

If reproducing the problem needs bibliographic content, propose **only the
minimal entry or entries** involved (the `.bib` entry, or the plain-text
reference for `review`), never manuscript text, and with the `note`, `annote`,
`file`, `abstract` and any other personal or bulky fields removed.

Show it to the user **separately** from the rest and ask whether it may be
included. If not, leave it out and say in the report that an entry is needed to
reproduce it and was withheld.

## 5. Duplicates

If `gh` is available and authenticated (`gh auth status` succeeds), search the
existing reports with 2 to 4 keywords from the redacted title:

```bash
gh issue list -R INGEOTEC/bib-curator --label bug --state all --search "<keywords>"
```

If something matches, show the links and ask whether to open a new issue anyway
or stop. Stopping sends nothing.

## 6. Draft

Write it in **English**, to a temporary file **outside the project**, never in
it:

```bash
DRAFT="$(mktemp "${TMPDIR:-/tmp}/bib-curator-bug.XXXXXX.md")"
```

- **Title**: descriptive, under about 70 characters, no personal data.
- **Body**, with these sections: *Summary*; *Steps to reproduce* (the command,
  with redacted paths); *Expected*; *Actual* (the error output trimmed to the
  relevant part, keeping the head and the tail of a traceback); *Environment*;
  *Minimal entry* (only if the user approved it in step 4); and a last line
  `_Reported with /bib-curator:bug._`.

## 7. Consent

Show the user the **exact title and body** that would be published, say plainly
that INGEOTEC/bib-curator is a **public** repository, and ask with your host's
question tool (`AskUserQuestion` in Claude Code, `question` in opencode,
`ask_user` in Copilot CLI) with three answers:

- *Send it*;
- *Change something*: apply what they ask, show the text again and ask again;
- *Cancel*.

**Nothing is sent before *Send it*.** If the question tool is not available or is
refused (an unattended session), do not send anything: print the path of the
draft and stop. On *Cancel*, send nothing, keep the draft and say where it is.

## 8. Submit

If `gh auth status` succeeds:

```bash
gh issue create -R INGEOTEC/bib-curator --label bug --title '<title>' --body-file "$DRAFT"
```

and report the URL it prints. If `gh` is missing or not authenticated, build a
prefilled link and give it to the user to open:

```bash
python3 -c 'import sys, urllib.parse as u; q = u.quote; print("https://github.com/INGEOTEC/bib-curator/issues/new?labels=bug&title=" + q(sys.argv[1]) + "&body=" + q(open(sys.argv[2]).read()))' '<title>' "$DRAFT"
```

If that URL would be longer than about 8000 characters, give the URL with only
the title and the label (`...issues/new?labels=bug&title=<urlencoded>`) and tell
the user to paste the body from the draft file, whose path you give.

**Never retry `gh issue create`** after it fails with something other than
authentication: report the error and offer the URL instead.

## 9. Clean up

Delete the draft (`rm -f "$DRAFT"`) once the issue exists. Keep it if the user
cancelled or has to paste it, and say where it is.
