"""scripts/opencode_commands.py: commands/*.md rendered for opencode."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "opencode_commands.py"
NAMES = ["abstracts", "add", "bug", "find", "init", "prune", "review", "verify"]
PREAMBLE = (ROOT / "scripts" / "prompts" / "opencode-preamble.md").read_text().strip()


def listing(root="/opt/plugins/bib-curator"):
    done = subprocess.run([sys.executable, str(SCRIPT), "list", "--root", root], capture_output=True,
                          text=True, check=True, timeout=30)
    return json.loads(done.stdout)


def test_every_command_rendered():
    commands = listing()
    assert [c["name"] for c in commands] == NAMES
    assert sorted(p.stem for p in (ROOT / "commands").glob("*.md")) == NAMES


def test_root_substituted_and_preamble_present():
    for command in listing():
        body = command["body"]
        assert "${CLAUDE_PLUGIN_ROOT}" not in body
        assert 'uvx --from "/opt/plugins/bib-curator" bib-curator ' + command["name"] in body or command["name"] in ("init", "bug")
        # review reviews a document given as an argument and bug reports a failure: neither checks the configuration, like init
        assert 'uvx --from "/opt/plugins/bib-curator" bib-curator config ' in body or command["name"] in ("review", "bug")
        assert body.startswith(PREAMBLE)
        assert "/bib-curator/<name>" in body and "`question`" in body
        assert "$ARGUMENTS" in body or command["name"] == "init"
        assert "---" not in body.split("\n")[0]
        assert command["description"] and not command["description"].startswith("description:")


def test_skill_path_substituted():
    by_name = {c["name"]: c["body"] for c in listing("/r")}
    for name in ("add", "verify"):
        assert '"/r/skills/bib-entry/SKILL.md"' in by_name[name]


def test_render_one_file():
    done = subprocess.run([sys.executable, str(SCRIPT), "render", "--root", "/r", str(ROOT / "commands" / "add.md")],
                          capture_output=True, text=True, check=True, timeout=30)
    assert done.stdout.startswith("---\ndescription: ")
    assert "${CLAUDE_PLUGIN_ROOT}" not in done.stdout and PREAMBLE in done.stdout


def test_bad_directory(tmp_path):
    done = subprocess.run([sys.executable, str(SCRIPT), "list", "--root", "/r", str(tmp_path / "nope")],
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 1 and "not a directory" in done.stderr
    (tmp_path / "bad.md").write_text("no frontmatter\n")
    done = subprocess.run([sys.executable, str(SCRIPT), "list", "--root", "/r", str(tmp_path)],
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 1 and "no frontmatter" in done.stderr


def test_init_is_listed_and_gates_come_first():
    by_name = {c["name"]: c["body"] for c in listing("/r")}
    assert "init" in by_name
    check = 'uvx --from "/r" bib-curator config check'
    for name in ("abstracts", "add", "find", "prune", "verify"):
        assert by_name[name].index(check) < by_name[name].index(f'bib-curator {name} $ARGUMENTS'), name
