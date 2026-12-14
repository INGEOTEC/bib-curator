import json

import pytest

from bib_curator import config
from bib_curator.config import ConfigError, find_config, load_config


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_discovery_walks_up(tmp_path):
    cfg = write(tmp_path / ".bib-curator.json", {"timeout": 5})
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert find_config(deep) == cfg.resolve()
    loaded = load_config(start=deep)
    assert loaded.path == cfg.resolve()
    assert loaded.root == tmp_path.resolve()
    assert loaded.timeout == 5.0


def test_defaults_without_file(tmp_path):
    loaded = load_config(start=tmp_path)
    assert loaded.path is None
    assert loaded.root == tmp_path.resolve()
    assert loaded.manuscripts == ()
    assert loaded.key_pattern is None
    assert loaded.checks is None
    assert loaded.guard_ref is None
    assert loaded.sources is None
    assert loaded.timeout == config.DEFAULT_TIMEOUT


def test_defaults_with_empty_file(tmp_path):
    write(tmp_path / ".bib-curator.json", {})
    loaded = load_config(start=tmp_path)
    assert loaded.manuscripts == () and loaded.timeout == config.DEFAULT_TIMEOUT


def test_full_file(tmp_path):
    write(
        tmp_path / ".bib-curator.json",
        {
            "manuscripts": [{"tex": "paper/main.tex", "bib": "paper/refs.bib"}],
            "key_pattern": "^[A-Z][a-z]+\\d{4}$",
            "checks": ["verify-links", "cite-order"],
            "guard_ref": "origin/main",
            "sources": ["openalex", "arxiv"],
            "timeout": 7.5,
        },
    )
    loaded = load_config(start=tmp_path)
    root = tmp_path.resolve()
    assert loaded.manuscripts == (config.Manuscript(root / "paper/main.tex", root / "paper/refs.bib"),)
    assert loaded.key_pattern == "^[A-Z][a-z]+\\d{4}$"
    assert loaded.checks == ("verify-links", "cite-order")
    assert loaded.guard_ref == "origin/main"
    assert loaded.sources == ("openalex", "arxiv")
    assert loaded.timeout == 7.5


def test_unknown_field_refused(tmp_path):
    write(tmp_path / ".bib-curator.json", {"timeout": 3, "colour": "blue"})
    with pytest.raises(ConfigError, match="unknown field.*colour"):
        load_config(start=tmp_path)


@pytest.mark.parametrize(
    "name",
    ["OPENALEX_API_KEY", "api_key", "token", "S2_API_KEY", "client_secret", "Password", "openalex_key",
     "BIB_CURATOR_MAILTO", "apiKey"],
)
def test_secret_field_refused(tmp_path, name):
    write(tmp_path / ".bib-curator.json", {name: "abcd1234"})
    with pytest.raises(ConfigError) as info:
        load_config(start=tmp_path)
    message = str(info.value)
    assert "bib-curator keys set" in message
    assert name in message
    assert "abcd1234" not in message


def test_nested_secret_field_refused(tmp_path):
    write(tmp_path / ".bib-curator.json", {"manuscripts": [{"tex": "a", "bib": "b", "token": "x"}]})
    with pytest.raises(ConfigError, match="manuscripts\\[0\\]\\.token.*bib-curator keys set"):
        load_config(start=tmp_path)


def test_key_pattern_is_not_a_secret(tmp_path):
    write(tmp_path / ".bib-curator.json", {"key_pattern": "x"})
    assert load_config(start=tmp_path).key_pattern == "x"


@pytest.mark.parametrize(
    "data, match",
    [
        ([], "JSON object"),
        ({"manuscripts": {"tex": "a"}}, "manuscripts"),
        ({"manuscripts": [{"tex": "a"}]}, "manuscripts\\[0\\]"),
        ({"manuscripts": [{"tex": "a", "bib": 3}]}, "manuscripts\\[0\\]"),
        ({"checks": "links"}, "checks"),
        ({"checks": ["verify-links", "spelling"]}, "unknown check.*spelling"),
        ({"sources": [1]}, "sources"),
        ({"timeout": 0}, "timeout"),
        ({"timeout": True}, "timeout"),
        ({"key_pattern": ""}, "key_pattern"),
        ({"guard_ref": 5}, "guard_ref"),
    ],
)
def test_invalid_values(tmp_path, data, match):
    write(tmp_path / ".bib-curator.json", data)
    with pytest.raises(ConfigError, match=match):
        load_config(start=tmp_path)


def test_invalid_json(tmp_path):
    (tmp_path / ".bib-curator.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid JSON"):
        load_config(start=tmp_path)
