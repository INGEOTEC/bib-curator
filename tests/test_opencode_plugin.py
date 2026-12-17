"""opencode/index.js, run under `node` with a fake `ctx`, as issue-pilot tests its plugin.

A small driver imports the plugin, calls `setup` with objects that record what it
registers (`ctx.command.transform` / `editor.add`) and what it sends
(`ctx.session.prompt`), executes commands and prints the record as JSON.

Node.js is a development requirement of this repository: these tests **fail**
when `node` is missing or too old. They are never skipped, so a plugin layer
nobody checked cannot pass as green.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "opencode" / "index.js"
NAMES = ["abstracts", "add", "bug", "find", "init", "prune", "review", "verify"]
MIN_NODE = 18

DRIVER = r"""
import { pathToFileURL } from "node:url"
const [pluginPath, rawScenario] = process.argv.slice(2)
const scenario = JSON.parse(rawScenario)
const mod = await import(pathToFileURL(pluginPath).href)
const added = []
const prompts = []
const ctx = {
  location: { directory: scenario.directory },
  command: { transform: async (callback) => { callback({ add: (command) => added.push(command) }) } },
  session: { prompt: async (message) => { prompts.push(message) } },
}
let thrown = null
let cleanup = null
try { cleanup = await mod.default.setup(ctx) } catch (error) { thrown = String(error) }
for (const call of scenario.calls || []) {
  const command = added.find((c) => c.name === call.name)
  if (!command) throw new Error("not registered: " + call.name)
  await command.execute({ sessionID: call.sessionID, prompt: call.prompt, delivery: call.delivery })
}
console.log(JSON.stringify({
  id: mod.default.id, cleanup: typeof cleanup, thrown,
  registered: added.map((c) => ({ name: c.name, description: c.description, execute: typeof c.execute })),
  prompts,
}))
"""


def node_problem():
    node = shutil.which("node")
    how = f"Node.js {MIN_NODE} or newer is a development requirement of this repository (it tests opencode/index.js)."
    if node is None:
        return "node is not on PATH. " + how
    try:
        version = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
        major = int(version.lstrip("v").split(".")[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return "`node --version` did not print a version. " + how
    if major < MIN_NODE:
        return f"node {version} is too old. " + how
    return None


@pytest.fixture(scope="module")
def node(tmp_path_factory):
    problem = node_problem()
    if problem:
        pytest.fail(problem)  # never skip
    driver = tmp_path_factory.mktemp("driver") / "driver.mjs"
    driver.write_text(DRIVER)
    return driver


def run_plugin(driver, scenario, env=None, plugin=PLUGIN):
    done = subprocess.run(["node", str(driver), str(plugin), json.dumps(scenario)], capture_output=True, text=True,
                          timeout=60, env=env)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout), done.stderr


def test_registers_every_command(node):
    result, _ = run_plugin(node, {"directory": "/project"})
    assert result["id"] == "bib-curator" and result["thrown"] is None and result["cleanup"] == "function"
    assert [c["name"] for c in result["registered"]] == [f"bib-curator/{n}" for n in NAMES]
    for command in result["registered"]:
        assert command["description"] and command["execute"] == "function"


def test_execute_sends_rendered_body_with_arguments(node):
    calls = [{"name": "bib-curator/verify", "sessionID": "ses_1", "prompt": {"text": "--only guard", "agent": "x"},
              "delivery": "immediate"}]
    result, _ = run_plugin(node, {"directory": "/project", "calls": calls})
    (prompt,) = result["prompts"]
    assert prompt["sessionID"] == "ses_1" and prompt["agent"] == "x" and prompt["delivery"] == "immediate"
    text = prompt["text"]
    assert f'uvx --from "{ROOT}" bib-curator verify --only guard' in text
    assert "${CLAUDE_PLUGIN_ROOT}" not in text and "$ARGUMENTS" not in text
    assert text.startswith("**This command runs in opencode.**")


def test_setup_survives_a_broken_renderer(node, tmp_path):
    # A copy of the plugin whose scripts/ is missing: setup must not throw.
    (tmp_path / "opencode").mkdir()
    shutil.copy(PLUGIN, tmp_path / "opencode" / "index.js")
    result, stderr = run_plugin(node, {"directory": "/p"}, plugin=tmp_path / "opencode" / "index.js")
    assert result["thrown"] is None and result["registered"] == []
    assert "could not set itself up" in stderr


def test_node_problem_message(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert node_problem().startswith("node is not on PATH")
