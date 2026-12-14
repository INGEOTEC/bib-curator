"""hooks/plugin_root.py: the plugin root for Copilot CLI, nothing anywhere else."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "plugin_root.py"


def run_hook(stdin: str, **env):
    environment = {k: v for k, v in os.environ.items()
                   if k not in ("COPILOT_HOOK_DEPTH", "CLAUDE_PLUGIN_ROOT", "COPILOT_PLUGIN_ROOT")}
    environment.update(env)
    return subprocess.run([sys.executable, str(HOOK)], input=stdin, capture_output=True, text=True,
                          env=environment, timeout=30)


def payload(prompt):
    return json.dumps({"prompt": prompt, "cwd": "/tmp", "session_id": "s"})


def test_claude_code_prints_nothing():
    done = run_hook(payload("/bib-curator:verify"), CLAUDE_PLUGIN_ROOT="/plugins/bib")
    assert done.returncode == 0 and done.stdout == "" and done.stderr == ""


def test_copilot_command_gets_root():
    done = run_hook(payload("/bib-curator:verify --only guard"), COPILOT_HOOK_DEPTH="1",
                    CLAUDE_PLUGIN_ROOT="/plugins/bib")
    assert done.returncode == 0
    context = json.loads(done.stdout)["additionalContext"]
    assert "Here that directory is /plugins/bib ." in context
    assert 'uvx --from "/plugins/bib" bib-curator verify' in context


def test_copilot_root_fallbacks(tmp_path):
    done = run_hook(payload("  /bib-curator:find law"), COPILOT_HOOK_DEPTH="1", COPILOT_PLUGIN_ROOT="/cp/root")
    assert "/cp/root" in json.loads(done.stdout)["additionalContext"]
    done = run_hook(payload("/bib-curator:find law"), COPILOT_HOOK_DEPTH="2")
    assert str(ROOT) in json.loads(done.stdout)["additionalContext"]


@pytest.mark.parametrize("prompt", ["/issue-pilot:plan x", "verify my bib", "/bib-curator/verify", "", None, 3])
def test_copilot_other_prompts_print_nothing(prompt):
    done = run_hook(payload(prompt), COPILOT_HOOK_DEPTH="1")
    assert done.returncode == 0 and done.stdout == ""


@pytest.mark.parametrize("stdin", ["", "not json", "[1, 2]", '{"prompt": ', "null"])
def test_malformed_stdin(stdin):
    for env in ({}, {"COPILOT_HOOK_DEPTH": "1"}):
        done = run_hook(stdin, **env)
        assert done.returncode == 0 and done.stdout == "" and done.stderr == ""
