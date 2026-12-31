"""The plugin files: frontmatter, versions, and what they say about keys."""
import json
import pathlib
import re
import tomllib

import bib_curator

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMMANDS = sorted((ROOT / "commands").glob("*.md"))
SKILL = ROOT / "skills" / "bib-entry" / "SKILL.md"
CODEX_MANIFEST = ROOT / ".codex-plugin" / "plugin.json"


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
# init configures the project, review reads a document given as an argument and bug
# must work after any failure: none of them needs (nor checks for) .bib-curator.json.
EXEMPT = ("init", "review", "bug")


def test_commands():
    assert [p.stem for p in COMMANDS] == ["abstracts", "add", "bug", "find", "init", "prune", "review", "verify"]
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


def test_bug_command():
    fields, body = frontmatter(ROOT / "commands" / "bug.md")
    assert fields["allowed-tools"] == "Bash, Read"
    assert fields["argument-hint"] and "INGEOTEC/bib-curator" in fields["description"]
    # prompt only: no configuration check and no CLI subcommand of its own
    assert "config check" not in body and "bib-curator bug" not in body and "/bib-curator:init" not in body
    assert "$ARGUMENTS" in body
    # where it goes, how, and the fallback
    for topic in ("INGEOTEC/bib-curator", "--label bug", "gh issue create -R INGEOTEC/bib-curator",
                  "gh auth status", "https://github.com/INGEOTEC/bib-curator/issues/new?labels=bug&title=",
                  "urllib.parse", "8000 characters", "Never retry `gh issue create`",
                  "gh issue list -R INGEOTEC/bib-curator --label bug --state all --search"):
        assert topic in body, topic
    # consent: public repository, exact text, the question tool, nothing sent before "Send it"
    for topic in ("**public**", "exact title and body", "`AskUserQuestion`", "`question`", "`ask_user`",
                  "*Send it*", "*Change something*", "*Cancel*", "Nothing is sent before", "unattended session"):
        assert topic in body, topic
    # redaction and what is never collected
    for topic in ("`~`", "`<project>`", "hostname", "e-mail addresses", "`ghp_`", "`github_pat_`", "`api_key=`",
                  "git remote URL", "IP addresses", "manuscript file names and titles", "When in doubt, leave it out",
                  "`uname -sr`", "never `uname -a` or `uname -n`", "credentials.json", "shell history"):
        assert topic in " ".join(body.split()), topic
    # bibliographic content: the minimal entry only, asked separately
    for topic in ("**only the minimal entry or entries**", "never manuscript text", "`abstract`", "**separately**"):
        assert topic in " ".join(body.split()), topic
    assert "TMPDIR" in body and "mktemp" in body and "outside the project" in body
    assert "_Reported with /bib-curator:bug._" in body
    # the order of the steps: collect, redact, draft, consent, submit, clean up
    steps = [body.index(h) for h in ("## 1. What happened", "## 2. Environment", "## 3. Redaction",
                                     "## 4. Minimal reproducing content", "## 5. Duplicates", "## 6. Draft",
                                     "## 7. Consent", "## 8. Submit", "## 9. Clean up")]
    assert steps == sorted(steps)
    assert body.index("gh issue create") > body.index("## 7. Consent")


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
                  "`sources` or `timeout`", "You never write `.bib-curator.json` yourself",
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
        if path.stem not in ("prune", "init", "bug"):  # bug never calls a source
            assert "bib-curator keys set NAME" in text, path
            assert "Never ask the user to give you a key" in text, path
        assert not re.search(r"(paste|send|give me|tell me) (your|the) (api )?key", text, re.I), path
    readme = (ROOT / "README.md").read_text()
    assert "bib-curator keys set" in readme
    assert not re.search(r"(paste|send|give) (your|the) (api )?key to", readme, re.I)


def test_versions_are_equal():
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
    codex = json.loads(CODEX_MANIFEST.read_text())
    package = json.loads((ROOT / "package.json").read_text())
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    # The Python package's version is the literal in __init__.py, which setuptools reads:
    # pyproject.toml declares it dynamic and must not carry a second copy.
    init = (ROOT / "src" / "bib_curator" / "__init__.py").read_text()
    literal = re.search(r'^__version__ = "([^"]+)"$', init, re.MULTILINE)
    assert literal, "__version__ must be a plain literal in src/bib_curator/__init__.py"
    assert "version" not in pyproject["project"]
    assert pyproject["project"]["dynamic"] == ["version"]
    assert pyproject["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "bib_curator.__version__"}
    assert plugin["version"] == codex["version"] == package["version"] == literal.group(1) == "0.7.0"
    assert bib_curator.__version__ == "0.7.0"


def test_codex_manifest_exposes_the_commands_and_bib_entry_once():
    manifest = json.loads(CODEX_MANIFEST.read_text())
    assert manifest["name"] == "bib-curator"
    assert manifest["skills"] == "./codex/skills/"
    assert "hooks" not in manifest
    skill_dir = ROOT / manifest["skills"]
    names = []
    for path in skill_dir.rglob("SKILL.md"):
        fields, _ = frontmatter(path)
        assert path == skill_dir / fields["name"] / "SKILL.md"
        assert set(fields) == {"name", "description"} and json.loads(fields["description"])
        names.append(fields["name"])
    expected = ["bib-entry", *(f"bib-curator-{command.stem}" for command in COMMANDS)]
    assert sorted(names) == sorted(expected)
    assert SKILL.is_file()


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
