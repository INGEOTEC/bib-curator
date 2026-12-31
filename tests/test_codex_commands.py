"""Render and exercise the Codex skill instructions without starting a host."""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKILLS = Path("codex/skills")
RENDERER = Path("scripts/codex_commands.py")
CHECK = 'uvx --from "$BIB_CURATOR_ROOT" bib-curator config check'
GATED = ("abstracts", "add", "find", "prune", "verify")


def skill(name, root=ROOT):
    return root / SKILLS / f"bib-curator-{name}" / "SKILL.md"


def render(root, *args):
    return subprocess.run(
        [sys.executable, str(root / RENDERER), *args],
        capture_output=True, text=True, timeout=30,
    )


def snapshot(root):
    return {path.relative_to(root): path.read_bytes() for path in (root / SKILLS).rglob("SKILL.md")}


def test_renderer_regenerates_the_committed_skills_and_rejects_drift(tmp_path):
    for directory in ("commands", "scripts", "skills"):
        shutil.copytree(ROOT / directory, tmp_path / directory)

    out = render(tmp_path, "--check")
    assert out.returncode == 1 and "Missing or stale Codex skills" in out.stderr
    out = render(tmp_path)
    assert out.returncode == 0, out.stderr
    assert snapshot(tmp_path) == snapshot(ROOT)
    assert render(tmp_path, "--check").returncode == 0

    changed = skill("add", tmp_path)
    changed.write_text("stale", encoding="utf-8")
    out = render(tmp_path, "--check")
    assert out.returncode == 1 and str(changed.relative_to(tmp_path)) in out.stderr
    assert changed.read_text(encoding="utf-8") == "stale"
    assert render(tmp_path).returncode == 0
    assert snapshot(tmp_path) == snapshot(ROOT)

    extra = skill("duplicate", tmp_path)
    extra.parent.mkdir()
    shutil.copyfile(changed, extra)
    out = render(tmp_path, "--check")
    assert out.returncode == 1 and "Unexpected Codex skills" in out.stderr


@pytest.mark.parametrize("name", GATED)
def test_config_gate_precedes_any_command_or_bib_entry_read(name):
    text = skill(name).read_text(encoding="utf-8")
    calls = [line for line in text.splitlines() if line.startswith("uvx ") or line.startswith("cat ")]
    assert calls[0] == CHECK
    assert f'bib-curator {name} <arguments>' in text
    assert "`$bib-curator-init`, and **stop**" in text
    if name in ("add", "verify"):
        assert calls[1] == 'cat "$BIB_CURATOR_ROOT/skills/bib-entry/SKILL.md"'


def test_missing_inputs_options_and_key_privacy_are_preserved():
    for path in (ROOT / "commands").glob("*.md"):
        name = path.stem
        text = skill(name).read_text(encoding="utf-8")
        for token in ("CLAUDE_PLUGIN_ROOT", "$ARGUMENTS", "AskUserQuestion", "ask_user", "allowed-tools"):
            assert token not in text, (name, token)
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("argument-hint: "):
                assert json.loads(line.partition(":")[2]) in text
        assert "Never ask for, read, print, or write" in text

    for name, rule in (
        ("abstracts", "do not guess between several"),
        ("add", "or for the reason"),
        ("find", "ask the user what to search for"),
        ("prune", "if the output is the same file as the input `.bib`, confirm"),
        ("verify", "Without arguments it checks every manuscript"),
    ):
        assert rule in skill(name).read_text(encoding="utf-8")

    init = skill("init").read_text(encoding="utf-8")
    assert "one call with these four questions" in init
    assert "You never write `.bib-curator.json` yourself" in init
    assert init.index("## 3. Ask the user") < init.index("bib-curator config write --values-file")
    assert init.index("bib-curator config write --values-file") < init.index(CHECK)
    review = skill("review").read_text(encoding="utf-8")
    assert CHECK not in review
    assert "ask the user for the path of the document" in review
    assert "ask before adding `--overwrite`" in review


def test_bug_diagnostics_and_public_submission_consent_are_codex_specific():
    text = skill("bug").read_text(encoding="utf-8")
    assert CHECK not in text and 'uvx --from "$BIB_CURATOR_ROOT" bib-curator bug' not in text
    assert "codex --version" in text and "app version from About" in text
    assert ".codex-plugin/plugin.json" in text and ".claude-plugin/plugin.json" not in text
    assert "claude --version" not in text and "opencode --version" not in text
    assert "gh issue list" in text
    assert "**only the minimal entry or entries**" in " ".join(text.split())
    assert "e-mail addresses" in text and "shell history" in text
    consent, submit = text.split("## 7. Consent")[1].split("## 8. Submit")
    for requirement in ("**exact title and body**", "**public**", "*Send it*", "*Change something*",
                        "*Cancel*", "approving this exact title and body", "session is unattended",
                        "build a prefilled link. Print the draft path and stop"):
        assert requirement in consent
    assert "gh issue create" in submit and "issues/new?labels=bug" in submit


def test_installed_skill_uses_its_plugin_and_keeps_the_manuscript_working_directory(tmp_path):
    installed = tmp_path / "installed plugin's cache"
    for directory in (".codex-plugin", "codex", "skills", "src"):
        shutil.copytree(ROOT / directory, installed / directory)
    shutil.copyfile(ROOT / "pyproject.toml", installed / "pyproject.toml")
    manuscript = tmp_path / "manuscript project"
    manuscript.mkdir()
    tex = "main paper.tex"
    bib = "full refs.bib"
    output = "pruned refs $(touch unexpected).bib"
    fixtures = ROOT / "tests" / "fixtures"
    shutil.copyfile(fixtures / "sample.tex", manuscript / tex)
    shutil.copyfile(fixtures / "sample.bib", manuscript / bib)

    # Stand in for uvx's package installation, then run the real CLI from the
    # supplied plugin root. This uses no package index and records the argv.
    uvx = tmp_path / "uvx"
    uvx.write_text(
        '#!/bin/sh\n'
        'test "$1" = --from && test "$3" = bib-curator || exit 99\n'
        'printf "%s\\n" "$PWD" "$@" >> "$UVX_LOG"\n'
        'export PYTHONPATH="$2/src"\n'
        'shift 3\n'
        'exec "$TEST_PYTHON" -m bib_curator "$@"\n',
        encoding="utf-8",
    )
    uvx.chmod(0o755)
    log = tmp_path / "uvx.log"
    env = {
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "TEST_PYTHON": sys.executable,
        "UVX_LOG": str(log),
    }
    path = skill("prune", installed)
    text = path.read_text(encoding="utf-8")
    setup = text.split('```bash\n', 1)[1].split('\n```', 1)[0].replace(
        "'/absolute/path/to/loaded/SKILL.md'", shlex.quote(str(path))
    )
    args = [tex, bib, output, "--order", "appearance"]
    prune = next(line for line in text.splitlines() if "bib-curator prune <arguments>" in line)
    command = setup + " &&\n" + CHECK + " &&\n" + prune.replace("<arguments>", shlex.join(args))

    def run():
        return subprocess.run(
            ["sh", "-c", command], cwd=manuscript, env=env,
            capture_output=True, text=True, timeout=30,
        )

    prefix = [str(manuscript.resolve()), "--from", str(installed.resolve()), "bib-curator"]
    missing = run()
    assert missing.returncode == 2 and "is not configured" in missing.stderr
    assert log.read_text(encoding="utf-8").splitlines() == [*prefix, "config", "check"]
    assert not (manuscript / output).exists()

    (manuscript / ".bib-curator.json").write_text(
        json.dumps({"manuscripts": [{"tex": tex, "bib": bib}]}), encoding="utf-8"
    )
    log.unlink()
    success = run()
    assert success.returncode == 0, success.stderr
    assert log.read_text(encoding="utf-8").splitlines() == [
        *prefix, "config", "check", *prefix, "prune", *args,
    ]
    pruned = (manuscript / output).read_text(encoding="utf-8")
    assert pruned.index("Wong2015Learning") < pruned.index("Smith2015Data")
    assert "Uncited2010Nothing" not in pruned
    assert not (manuscript / "unexpected").exists()
    assert (manuscript / bib).read_bytes() == (fixtures / "sample.bib").read_bytes()

    (installed / "pyproject.toml").unlink()
    log.unlink()
    invalid = run()
    assert invalid.returncode != 0 and "Cannot locate the installed bib-curator plugin" in invalid.stderr
    assert not log.exists()
