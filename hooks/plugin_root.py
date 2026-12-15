#!/usr/bin/env python3
"""UserPromptSubmit hook: tell GitHub Copilot CLI where the plugin lives.

Copilot CLI loads this plugin directory as Claude Code does, but it does not
expand ``${CLAUDE_PLUGIN_ROOT}`` in command bodies. So, only when the hook runs
under Copilot (recognised by ``COPILOT_HOOK_DEPTH``, which only Copilot sets for
a hook process) and only for a prompt that starts with ``/bib-curator:``, this
prints ``{"additionalContext": "..."}`` naming the plugin root, so the model can
write the path out. In every other case (Claude Code, which expands the
variable itself; any other prompt; unreadable input) it prints nothing. It
always exits 0: a hook that cannot help must never block a prompt.

The root is ``CLAUDE_PLUGIN_ROOT``, else ``COPILOT_PLUGIN_ROOT``, else the
parent of this script's directory. Standard library only.
"""
import json
import os
import pathlib
import re
import sys

COMMAND = re.compile(r"^/bib-curator:")

CONTEXT = """\
The bib-curator command files write ${CLAUDE_PLUGIN_ROOT} for the directory of
the bib-curator plugin. Here that directory is {root} . Wherever the
instructions of this command contain ${CLAUDE_PLUGIN_ROOT}, read it as that
path (for example uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator verify is
uvx --from "{root}" bib-curator verify); the variable is not set in your
shell, so write the path out in full when you run a command.
"""


def is_copilot_hook(env=None) -> bool:
    env = os.environ if env is None else env
    return bool(env.get("COPILOT_HOOK_DEPTH"))


def plugin_root(env=None) -> str:
    env = os.environ if env is None else env
    return (env.get("CLAUDE_PLUGIN_ROOT") or env.get("COPILOT_PLUGIN_ROOT")
            or str(pathlib.Path(__file__).resolve().parent.parent))


def response(prompt, env=None):
    """The JSON to print, or None to print nothing."""
    if not is_copilot_hook(env):
        return None
    if not isinstance(prompt, str) or not COMMAND.match(prompt.strip()):
        return None
    return json.dumps({"additionalContext": CONTEXT.replace("{root}", plugin_root(env))})


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        prompt = payload.get("prompt") if isinstance(payload, dict) else None
        answer = response(prompt)
        if answer:
            sys.stdout.write(answer + "\n")
    except Exception:  # noqa: BLE001 - never block a prompt
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
