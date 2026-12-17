"""`/bib-curator:bug` on each of the three hosts: Claude Code, GitHub Copilot CLI and opencode.

Added by review fix-1 of issue #23: the first tests of the command looked at the text of
commands/bug.md only, so nothing showed it working outside opencode. One file, three hosts,
offline. (The hosts themselves were also run by hand, with gh unable to authenticate.)
"""
import json
import os
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUG = ROOT / "commands" / "bug.md"
HOOK = ROOT / "hooks" / "plugin_root.py"
RENDER = ROOT / "scripts" / "opencode_commands.py"
PREFLIGHT = "/bib-curator:bug something failed"


def text():
    return BUG.read_text(encoding="utf-8")


def head_and_body():
    head, body = text()[4:].split("\n---\n", 1)
    fields = dict(line.partition(":")[::2] for line in head.splitlines())
    return {k: v.strip() for k, v in fields.items()}, body


# --- every host: the table that names them on an equal footing ----------------


def test_the_hosts_are_named_on_an_equal_footing():
    _, body = head_and_body()
    row = {line.split("|")[1].strip(): [c.strip() for c in line.split("|")[2:5]]
           for line in body.splitlines() if line.startswith("| ") and not line.startswith("| ---")}
    assert row["This command"] == ["`/bib-curator:bug`", "`/bib-curator:bug`", "`/bib-curator/bug`"]
    assert row["Question tool"] == ["`AskUserQuestion`", "`ask_user`", "`question`"]
    assert row["Host version"] == ["`claude --version`", "`copilot --version`", "`opencode --version`"]
    assert row["Unattended"] == ["`claude -p`", "`copilot -p`", "`opencode run`"]
    assert "never sends" in " ".join(body.split())


# --- Claude Code ---------------------------------------------------------------


def test_claude_code_form_of_the_command():
    fields, body = head_and_body()
    assert set(fields) <= {"description", "argument-hint", "allowed-tools"}
    assert fields["allowed-tools"] == "Bash, Read"
    assert "$ARGUMENTS" in body
    assert "`AskUserQuestion`" in body and "claude --version" in body
    # every uvx line goes through the plugin root variable Claude Code expands itself
    lines = [line for line in body.splitlines() if "uvx" in line and "--from" in line]
    assert lines and all('uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator ' in line for line in lines)


def test_claude_code_hook_prints_nothing_for_the_command():
    done = run_hook(PREFLIGHT, CLAUDE_PLUGIN_ROOT="/plugins/bib")
    assert done.returncode == 0 and done.stdout == ""


# --- GitHub Copilot CLI --------------------------------------------------------


def run_hook(prompt, **env):
    environment = {k: v for k, v in os.environ.items()
                   if k not in ("COPILOT_HOOK_DEPTH", "CLAUDE_PLUGIN_ROOT", "COPILOT_PLUGIN_ROOT")}
    environment.update(env)
    stdin = json.dumps({"prompt": prompt, "cwd": "/tmp", "session_id": "s"})
    return subprocess.run([sys.executable, str(HOOK)], input=stdin, capture_output=True, text=True,
                          env=environment, timeout=30)


def test_copilot_hook_gives_the_plugin_root_to_the_bug_command():
    done = run_hook(PREFLIGHT, COPILOT_HOOK_DEPTH="1", COPILOT_PLUGIN_ROOT="/plugins/bib")
    assert done.returncode == 0 and done.stderr == ""
    context = json.loads(done.stdout)["additionalContext"]
    assert "Here that directory is /plugins/bib ." in context
    # the lines of bug.md that the hook's context explains are the ones that name the variable
    assert '"${CLAUDE_PLUGIN_ROOT}"' in context and "${CLAUDE_PLUGIN_ROOT}" in text()
    assert 'uvx --from "/plugins/bib" bib-curator' in context


def test_copilot_hook_root_defaults_to_the_checkout():
    done = run_hook(PREFLIGHT, COPILOT_HOOK_DEPTH="1")
    assert str(ROOT) in json.loads(done.stdout)["additionalContext"]


def test_copilot_form_of_the_command():
    _, body = head_and_body()
    assert "`ask_user`" in body and "copilot --version" in body and "`copilot -p`" in body


def test_copilot_hook_ignores_the_opencode_spelling():
    assert run_hook("/bib-curator/bug something failed", COPILOT_HOOK_DEPTH="1").stdout == ""


# --- opencode ------------------------------------------------------------------


def rendered(root="/opt/plugins/bib-curator"):
    done = subprocess.run([sys.executable, str(RENDER), "list", "--root", root], capture_output=True, text=True,
                          check=True, timeout=30)
    (command,) = [c for c in json.loads(done.stdout) if c["name"] == "bug"]
    return command


def test_opencode_rendering_of_the_bug_command():
    command = rendered()
    body = command["body"]
    preamble = (ROOT / "scripts" / "prompts" / "opencode-preamble.md").read_text().strip()
    assert command["description"] and body.startswith(preamble)
    assert "${CLAUDE_PLUGIN_ROOT}" not in body
    assert 'uvx --from "/opt/plugins/bib-curator" bib-curator --version' in body
    assert "/opt/plugins/bib-curator/.claude-plugin/plugin.json" in body
    assert "`question`" in body and "/bib-curator/<name>" in body and "`/bib-curator/bug`" in body
    assert "opencode --version" in body and "`opencode run`" in body
    assert "config check" not in body  # exempt, as in the other hosts


def test_the_opencode_plugin_registers_and_sends_the_bug_command():
    import test_opencode_plugin as plugin  # the same node driver as the plugin's own tests

    problem = plugin.node_problem()
    if problem:
        pytest.fail(problem)  # never skipped, like the plugin's tests
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        driver = pathlib.Path(tmp) / "driver.mjs"
        driver.write_text(plugin.DRIVER)
        calls = [{"name": "bib-curator/bug", "sessionID": "ses_1",
                  "prompt": {"text": "verify crashed with KeyError 'doi'"}, "delivery": "immediate"}]
        result, _ = plugin.run_plugin(driver, {"directory": "/project", "calls": calls})
    assert "bib-curator/bug" in [c["name"] for c in result["registered"]]
    (prompt,) = result["prompts"]
    sent = prompt["text"]
    assert sent.startswith("**This command runs in opencode.**")
    assert "${CLAUDE_PLUGIN_ROOT}" not in sent and "$ARGUMENTS" not in sent
    assert f'uvx --from "{ROOT}" bib-curator --version' in sent
    assert "verify crashed with KeyError 'doi'" in sent
    assert re.search(r"`question`", sent)
