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


CHECK = 'uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config check'
GATED = ("abstracts", "add", "find", "prune", "verify")
# init configures the project and review reads a document given as an argument:
# neither needs (nor checks for) .bib-curator.json.
EXEMPT = ("init", "review")


def test_commands():
    assert [p.stem for p in COMMANDS] == ["abstracts", "add", "find", "init", "prune", "review", "verify"]
    for path in COMMANDS:
        fields, body = frontmatter(path)
        assert fields["description"], path
        assert set(fields) <= {"description", "argument-hint", "allowed-tools"}, path
        if path.stem not in EXEMPT:
            assert f'uvx --from "${{CLAUDE_PLUGIN_ROOT}}" bib-curator {path.stem} $ARGUMENTS' in body, path


def test_every_command_but_init_starts_with_config_check():
    """The check comes before the command's main call and before anything is read."""
    for name in GATED:
        _, body = frontmatter(ROOT / "commands" / f"{name}.md")
        assert body.count(CHECK) == 1, name
        main_call = f'uvx --from "${{CLAUDE_PLUGIN_ROOT}}" bib-curator {name} $ARGUMENTS'
        assert body.index(CHECK) < body.index(main_call), name
        assert body.index(CHECK) < body.find("cat ", 0) if "cat " in body else True, name
        assert body.count("```bash") >= 2 and body.index("```bash") < body.index(CHECK), name  # the first bash block
        assert body[body.index("```bash"):].startswith("```bash\n" + CHECK), name  # ... is the check
        assert "/bib-curator:init" in body and "**stop**" in body, name
        assert "do not suggest passing\nfiles" in body, name
        assert "give a `.tex` and a `.bib`" not in body and "create `.bib-curator.json` with" not in body, name


def test_review_command():
    fields, body = frontmatter(ROOT / "commands" / "review.md")
    assert fields["allowed-tools"] == "Bash, Read"
    main_call = 'uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator review $ARGUMENTS'
    assert main_call in body
    assert CHECK not in body and "/bib-curator:init" not in body  # needs no configuration
    assert "ask the user for the path of the document" in body
    # the references not found come first in the report
    assert body.index("The references not found first") < body.index("Then the mismatches and broken links")
    assert "do not edit the document or the generated `.bib`" in body.replace("**", "")
    assert "bib-curator keys set NAME" in body and "Never ask the user to give you a key" in body


def test_init_command():
    fields, body = frontmatter(ROOT / "commands" / "init.md")
    assert fields["allowed-tools"] == "Bash, Read"
    for action in ("detect", "current", "write --values-file", "check", "show", "exclude .bib-curator.json",
                   "tracking .bib-curator.json"):
        assert f'uvx --from "${{CLAUDE_PLUGIN_ROOT}}" bib-curator config {action}' in body, action
    call = 'uvx --from "${CLAUDE_PLUGIN_ROOT}" bib-curator config '
    assert body.index(call + "detect") < body.index(call + "write") < body.index(call + "check")
    for topic in ("`AskUserQuestion`", "`question`", "`ask_user`", "Manuscripts", "Checks", "`guard_ref`",
                  "Versioned or kept out of git", "one representative `.tex` per `.bib`", "`cite-order`",
                  "`key_pattern`, `sources` or `timeout`", "You never write `.bib-curator.json` yourself",
                  "never commits or pushes"):
        assert topic in body, topic
    assert "TMPDIR" in body and "mktemp" in body and "outside the project" in body
    # Quarto: what detect proposes and how init has to treat it
    for topic in ("`quarto-project`", "`pandoc`", "`kind`", "Never pass it to `config write`", "`_quarto.yml`",
                  "still called `tex`", "**not** one pair per chapter", "`skipped`"):
        assert topic in body, topic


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
        if path.stem not in ("prune", "init"):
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
    assert plugin["version"] == package["version"] == pyproject["project"]["version"] == "0.3.0"
    assert bib_curator.__version__ == "0.3.0"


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
