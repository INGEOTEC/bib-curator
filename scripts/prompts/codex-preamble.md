These instructions apply in Codex CLI and Codex desktop. In the CLI, select a
skill with `$` (for example, `$bib-curator-init`). In desktop, select the same
skill from the composer or ask Codex to use it by name. Translate any
`/bib-curator:<name>` in CLI output or shared guidance to the matching
`bib-curator-<name>` skill.

Before the first bib-curator call, resolve the plugin root using the absolute
path of **this installed `SKILL.md`** as shown by Codex. Substitute that path
as one shell-quoted argument in this block:

```bash
BIB_CURATOR_ROOT="$(python3 - '/absolute/path/to/loaded/SKILL.md' <<'PY'
from pathlib import Path
import sys

skill = Path(sys.argv[1]).resolve()
skills = skill.parent.parent
root = skills.parent.parent
if (
    not skill.is_file()
    or skill.name != "SKILL.md"
    or skills.relative_to(root).parts != ("codex", "skills")
    or not (root / ".codex-plugin/plugin.json").is_file()
    or not (root / "pyproject.toml").is_file()
):
    sys.exit(f"Cannot locate the installed bib-curator plugin from {skill}")
print(root)
PY
)"
```

If the path is unavailable or the check fails, stop and report the problem.
Keep shell calls in the manuscript's working directory. In a new shell call,
substitute the verified absolute root as one shell-quoted argument wherever
`"$BIB_CURATOR_ROOT"` appears, or set the variable again in that call.

Arguments come from the user's message. Replace `<arguments>` with individual
CLI arguments, or omit the placeholder when there are none. Pass paths, reasons
and other values with spaces or shell characters as single arguments. Prefer
an argument vector when available, or quote each value separately for the
shell. Never paste or evaluate the user's message as shell code. Apply missing
input and confirmation rules before executing the corresponding command, and
run any required configuration check first.

When a reply is required, use the host's question tool if available in the
current mode. In an interactive chat, you can ask a numbered question in chat
and wait for a new user reply. Without a way to obtain a reply, stop at that
step. The CLI reads keys from the environment or the user's credential store.
If desktop lacks a terminal's environment, the user can set keys in their own
terminal with `bib-curator keys set NAME`. Never ask for, read, print, or write
a key or open the credential store.
