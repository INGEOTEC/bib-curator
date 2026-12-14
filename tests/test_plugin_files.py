"""The plugin files: frontmatter, versions, and what they say about keys."""
import json
import pathlib
import re
import tomllib

import bib_curator

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMMANDS = sorted((ROOT / "commands").glob("*.md"))
SKILL = ROOT / "skills" / "bib-entry" / "SKILL.md"


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), path
    head, body = text[4:].split("\n---\n", 1)
    fields = {}
    for line in head.splitlines():
        key, sep, value = line.partition(":")
        assert sep and re.fullmatch(r"[a-z-]+", key), (path, line)
        fields[key] = value.strip()
    return fields, body


def test_commands():
    assert [p.stem for p in COMMANDS] == ["abstracts", "add", "find", "prune", "verify"]
    for path in COMMANDS:
        fields, body = frontmatter(path)
        assert fields["description"], path
        assert set(fields) <= {"description", "argument-hint", "allowed-tools"}, path
        assert f'uvx --from "${{CLAUDE_PLUGIN_ROOT}}" bib-curator {path.stem} $ARGUMENTS' in body, path


def test_add_and_verify_read_the_skill():
    for name in ("add", "verify"):
        assert '"${CLAUDE_PLUGIN_ROOT}/skills/bib-entry/SKILL.md"' in (ROOT / "commands" / f"{name}.md").read_text()


def test_skill():
    fields, body = frontmatter(SKILL)
    assert fields["name"] == "bib-entry"
    assert fields["description"]
    for rule in ("Verify before adding", "LastnameYearFirstwordLastword", "% Added for <reason>; verified against",
                 "Never delete or rename", "original title spelling", "Use `add`", "API keys"):
        assert rule in body, rule


def test_keys_are_handed_to_the_user():
    """Commands that can meet a missing key tell the user to run `keys set`; none asks for a key."""
    for path in COMMANDS:
        text = path.read_text()
        if path.stem != "prune":
            assert "bib-curator keys set NAME" in text, path
            assert "Never ask the user to give you a key" in text, path
        assert not re.search(r"(paste|send|give me|tell me) (your|the) (api )?key", text, re.I), path
    readme = (ROOT / "README.md").read_text()
    assert "bib-curator keys set" in readme
    assert not re.search(r"(paste|send|give) (your|the) (api )?key to", readme, re.I)


def test_versions_are_equal():
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
    package = json.loads((ROOT / "package.json").read_text())
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert plugin["version"] == package["version"] == pyproject["project"]["version"] == "0.1.0"
    assert bib_curator.__version__ == "0.1.0"


def test_package_json():
    package = json.loads((ROOT / "package.json").read_text())
    assert package["type"] == "module" and package["private"] is True
    assert package["exports"] == {".": "./opencode/index.js"}
    assert "dependencies" not in package


def test_hooks_json():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())
    assert list(hooks["hooks"]) == ["UserPromptSubmit"]
    (entry,) = hooks["hooks"]["UserPromptSubmit"]
    (hook,) = entry["hooks"]
    assert hook["command"] == 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/plugin_root.py"'


def test_test_command():
    settings = json.loads((ROOT / ".issue-pilot.json").read_text())
    assert settings["test_command"] == "uv run pytest -q && claude plugin validate ."
