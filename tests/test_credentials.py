import io
import json
import os
import stat

import pytest

from bib_curator import UsageError, credentials
from bib_curator.cli import main
from bib_curator.commands import keys as keys_cmd

posix_only = pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")


def write_file(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(path, mode)
    return path


def test_default_path_uses_xdg(isolated_credentials):
    assert credentials.credentials_path() == isolated_credentials / "bib-curator" / "credentials.json"


def test_override_path(monkeypatch, tmp_path):
    monkeypatch.setenv("BIB_CURATOR_CREDENTIALS", str(tmp_path / "c.json"))
    assert credentials.credentials_path() == tmp_path / "c.json"


def test_default_path_without_xdg(monkeypatch, tmp_path):
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert credentials.credentials_path() == tmp_path / ".config" / "bib-curator" / "credentials.json"


def test_resolution_order(monkeypatch):
    write_file(credentials.credentials_path(), {"OPENALEX_API_KEY": "file-openalex", "S2_API_KEY": "file-s2"})
    monkeypatch.setenv("OPENALEX_API_KEY", "env-openalex")
    assert credentials.lookup("OPENALEX_API_KEY") == ("env-openalex", "env")
    assert credentials.lookup("S2_API_KEY") == ("file-s2", "file")
    assert credentials.lookup("CORE_API_KEY") == (None, "missing")
    assert credentials.get("S2_API_KEY") == "file-s2"


def test_empty_env_falls_back_to_file(monkeypatch):
    write_file(credentials.credentials_path(), {"S2_API_KEY": "file-s2"})
    monkeypatch.setenv("S2_API_KEY", "")
    assert credentials.lookup("S2_API_KEY") == ("file-s2", "file")


@posix_only
@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644, 0o660])
def test_shared_file_ignored_with_warning(capsys, mode):
    path = write_file(credentials.credentials_path(), {"S2_API_KEY": "file-s2-secret"}, mode)
    assert credentials.get("S2_API_KEY") is None
    err = capsys.readouterr().err
    assert f"chmod 600 {path}" in err
    assert "group or others" in err
    assert "file-s2-secret" not in err


def test_file_in_git_tree_ignored_with_warning(monkeypatch, tmp_path, capsys):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    path = write_file(repo / "secrets" / "credentials.json", {"S2_API_KEY": "abc12345"})
    monkeypatch.setenv("BIB_CURATOR_CREDENTIALS", str(path))
    assert credentials.get("S2_API_KEY") is None
    err = capsys.readouterr().err
    assert "git working tree" in err and str(repo) in err
    assert "abc12345" not in err


def test_warning_printed_once(capsys):
    write_file(credentials.credentials_path(), {"S2_API_KEY": "x" * 10}, 0o644)
    credentials.all_values()
    credentials.get("S2_API_KEY")
    assert capsys.readouterr().err.count("warning") == 1


def test_invalid_json_ignored(capsys):
    path = credentials.credentials_path()
    path.parent.mkdir(parents=True)
    path.write_text("{nope", encoding="utf-8")
    os.chmod(path, 0o600)
    assert credentials.get("S2_API_KEY") is None
    assert "cannot read it as JSON" in capsys.readouterr().err


def test_set_creates_private_dir_and_file():
    path = credentials.set_value("CORE_API_KEY", "core-value-1234")
    assert json.loads(path.read_text()) == {"CORE_API_KEY": "core-value-1234"}
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    credentials.set_value("S2_API_KEY", "s2-value")
    assert json.loads(path.read_text()) == {"CORE_API_KEY": "core-value-1234", "S2_API_KEY": "s2-value"}
    assert [p.name for p in path.parent.iterdir()] == ["credentials.json"]  # no temp files left


def test_set_refuses_git_tree(monkeypatch, tmp_path):
    (tmp_path / ".git").mkdir()
    monkeypatch.setenv("BIB_CURATOR_CREDENTIALS", str(tmp_path / "c.json"))
    with pytest.raises(credentials.CredentialsError, match="git working tree"):
        credentials.set_value("S2_API_KEY", "value")
    assert not (tmp_path / "c.json").exists()


def test_unknown_name_refused():
    with pytest.raises(UsageError, match="unknown credential name"):
        credentials.set_value("GITHUB_TOKEN", "x")
    with pytest.raises(UsageError):
        credentials.unset_value("NOPE")


def test_unset():
    credentials.set_value("CORE_API_KEY", "core-value-1234")
    assert credentials.unset_value("CORE_API_KEY") is True
    assert credentials.unset_value("CORE_API_KEY") is False
    assert credentials.get("CORE_API_KEY") is None


@pytest.mark.parametrize(
    "name, value, shown",
    [
        ("OPENALEX_API_KEY", "abcdefgh12345678", "****5678"),
        ("S2_API_KEY", "short", "****"),
        ("BIB_CURATOR_MAILTO", "contact-placeholder", "contact-placeholder"),
        ("CORE_API_KEY", None, ""),
    ],
)
def test_mask(name, value, shown):
    assert credentials.mask(name, value) == shown


# --- the keys subcommand ---------------------------------------------------


class FakeStdin(io.StringIO):
    def __init__(self, text, tty=False):
        super().__init__(text)
        self._tty = tty

    def isatty(self):
        return self._tty


def test_keys_set_reads_stdin(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", FakeStdin("from-stdin-value-9876\n"))
    assert main(["keys", "set", "OPENALEX_API_KEY"]) == 0
    assert credentials.get("OPENALEX_API_KEY") == "from-stdin-value-9876"
    out = capsys.readouterr().out
    assert "from-stdin-value" not in out


def test_keys_set_uses_hidden_prompt_on_terminal(monkeypatch):
    prompts = []

    def fake_getpass(prompt):
        prompts.append(prompt)
        return "typed-value-4321"

    monkeypatch.setattr(keys_cmd.getpass, "getpass", fake_getpass)
    monkeypatch.setattr("sys.stdin", FakeStdin("", tty=True))
    assert main(["keys", "set", "S2_API_KEY"]) == 0
    assert prompts == ["S2_API_KEY: "]
    assert credentials.get("S2_API_KEY") == "typed-value-4321"


def test_keys_set_never_takes_value_from_command_line(monkeypatch):
    monkeypatch.setattr("sys.stdin", FakeStdin("x"))
    with pytest.raises(SystemExit) as info:
        main(["keys", "set", "S2_API_KEY", "value-on-command-line"])
    assert info.value.code == 2
    assert credentials.get("S2_API_KEY") is None


def test_keys_set_empty_stdin_is_refused(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", FakeStdin("\n"))
    assert main(["keys", "set", "S2_API_KEY"]) == 2
    assert "nothing stored" in capsys.readouterr().err


def test_keys_set_unknown_name(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", FakeStdin("x"))
    assert main(["keys", "set", "GITHUB_TOKEN"]) == 2
    assert "unknown credential name" in capsys.readouterr().err


def test_keys_list_masks(monkeypatch, capsys):
    credentials.set_value("OPENALEX_API_KEY", "file-openalex-secret-AAAA")
    credentials.set_value("BIB_CURATOR_MAILTO", "contact-placeholder")
    monkeypatch.setenv("S2_API_KEY", "env-s2-secret-value-BBBB")
    assert main(["keys", "list"]) == 0
    out = capsys.readouterr().out
    lines = {line.split()[0]: line for line in out.splitlines() if line.split()}
    assert "file" in lines["OPENALEX_API_KEY"] and "****AAAA" in lines["OPENALEX_API_KEY"]
    assert "env" in lines["S2_API_KEY"] and "****BBBB" in lines["S2_API_KEY"]
    assert "missing" in lines["CORE_API_KEY"]
    assert "contact-placeholder" in lines["BIB_CURATOR_MAILTO"]
    assert "file-openalex-secret" not in out and "env-s2-secret" not in out
    for name in credentials.KNOWN_NAMES:
        assert name in out


def test_keys_unset_and_path(capsys):
    credentials.set_value("CORE_API_KEY", "core-value-1234")
    assert main(["keys", "unset", "CORE_API_KEY"]) == 0
    assert main(["keys", "path"]) == 0
    out = capsys.readouterr().out
    assert "CORE_API_KEY removed" in out
    assert str(credentials.credentials_path()) in out
    assert credentials.get("CORE_API_KEY") is None


def test_keys_without_action_prints_help(capsys):
    assert main(["keys"]) == 2
    assert "set" in capsys.readouterr().err
