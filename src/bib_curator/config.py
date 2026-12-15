"""The per-project configuration file, ``.bib-curator.json``.

It lives at the root of the manuscript's project and is found by walking up
from the working directory. Every field is optional::

    {
      "manuscripts": [{"tex": "main.tex", "bib": "refs.bib"}],
      "key_pattern": null,
      "checks": null,
      "guard_ref": null,
      "sources": null,
      "timeout": 20
    }

``null`` means "the default of the subcommand that uses the field". Unknown
fields are an error, and so is any field that looks like a secret: API keys
are never stored in a project (see ``bib-curator keys set``).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import UsageError
from .credentials import KNOWN_NAMES

CONFIG_FILENAME = ".bib-curator.json"
DEFAULT_TIMEOUT = 20.0

# The checks ``verify`` can run, in the order it runs them.
KNOWN_CHECKS = ("verify-links", "verify-metadata", "key-names", "cite-order", "guard")

FIELDS = ("manuscripts", "key_pattern", "checks", "guard_ref", "sources", "timeout")

_SECRET_WORD_RE = re.compile(r"key|token|secret|password", re.IGNORECASE)


class ConfigError(UsageError):
    """``.bib-curator.json`` is invalid."""


@dataclass(frozen=True)
class Manuscript:
    tex: Path
    bib: Path


@dataclass(frozen=True)
class Config:
    """A loaded configuration. ``root`` is the directory of the file (or the
    working directory when there is no file); manuscript paths are resolved
    against it."""

    root: Path
    path: Path | None = None
    manuscripts: tuple[Manuscript, ...] = ()
    key_pattern: str | None = None
    checks: tuple[str, ...] | None = None
    guard_ref: str | None = None
    sources: tuple[str, ...] | None = None
    timeout: float = DEFAULT_TIMEOUT
    raw: dict = field(default_factory=dict, compare=False, repr=False)


def looks_like_secret(name: str) -> bool:
    """True for a known credential name or a name containing key/token/secret/password."""
    return name.upper() in KNOWN_NAMES or bool(_SECRET_WORD_RE.search(name))


def find_config(start: os.PathLike | str | None = None) -> Path | None:
    """The nearest ``.bib-curator.json`` in ``start`` or one of its parents."""
    here = Path(start if start is not None else os.getcwd()).resolve()
    for directory in (here, *here.parents):
        candidate = directory / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
    return None


def _secret_fields(data, where: str = "") -> list[str]:
    """Names (with their location, e.g. ``manuscripts[0].token``) that look like secrets."""
    found = []
    if isinstance(data, dict):
        for name, value in data.items():
            path = f"{where}.{name}" if where else str(name)
            # ``key_pattern`` (a citation-key pattern) is a real field, not a secret.
            if not (not where and name in FIELDS) and looks_like_secret(str(name)):
                found.append(path)
            found.extend(_secret_fields(value, path))
    elif isinstance(data, list):
        for i, value in enumerate(data):
            found.extend(_secret_fields(value, f"{where}[{i}]"))
    return found


def _string_list(path: Path, name: str, value) -> tuple[str, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{path}: '{name}' must be a list of non-empty strings")
    return tuple(value)


def _checks(path: Path, value) -> tuple[str, ...] | None:
    checks = _string_list(path, "checks", value)
    if checks is not None:
        unknown = [c for c in checks if c not in KNOWN_CHECKS]
        if unknown:
            raise ConfigError(
                f"{path}: unknown check(s) in 'checks': {', '.join(unknown)} "
                f"(known: {', '.join(KNOWN_CHECKS)})"
            )
    return checks


def parse_config(data, path: Path) -> Config:
    """Validate the decoded JSON of ``path`` and build a :class:`Config`."""
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the configuration must be a JSON object")

    secrets = _secret_fields(data)
    if secrets:
        raise ConfigError(
            f"{path}: refusing field(s) that look like secrets: {', '.join(secrets)}. "
            "API keys never go in a project file; store them for your user with "
            "'bib-curator keys set NAME' (the value is read from standard input)."
        )

    unknown = sorted(set(data) - set(FIELDS))
    if unknown:
        raise ConfigError(
            f"{path}: unknown field(s): {', '.join(unknown)} "
            f"(known fields: {', '.join(FIELDS)})"
        )

    root = path.parent
    manuscripts = []
    raw_manuscripts = data.get("manuscripts")
    if raw_manuscripts is not None:
        if not isinstance(raw_manuscripts, list):
            raise ConfigError(f"{path}: 'manuscripts' must be a list of {{\"tex\": ..., \"bib\": ...}}")
        for i, item in enumerate(raw_manuscripts):
            if not isinstance(item, dict) or set(item) != {"tex", "bib"}:
                raise ConfigError(
                    f"{path}: manuscripts[{i}] must be an object with exactly 'tex' and 'bib'"
                )
            if not all(isinstance(item[k], str) and item[k] for k in ("tex", "bib")):
                raise ConfigError(f"{path}: manuscripts[{i}]: 'tex' and 'bib' must be non-empty strings")
            manuscripts.append(Manuscript(tex=root / item["tex"], bib=root / item["bib"]))

    key_pattern = data.get("key_pattern")
    if key_pattern is not None:
        if not isinstance(key_pattern, str) or not key_pattern:
            raise ConfigError(f"{path}: 'key_pattern' must be a non-empty string")

    guard_ref = data.get("guard_ref")
    if guard_ref is not None and (not isinstance(guard_ref, str) or not guard_ref):
        raise ConfigError(f"{path}: 'guard_ref' must be a non-empty string")

    timeout = data.get("timeout", DEFAULT_TIMEOUT)
    if timeout is None:
        timeout = DEFAULT_TIMEOUT
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ConfigError(f"{path}: 'timeout' must be a positive number of seconds")

    return Config(
        root=root,
        path=path,
        manuscripts=tuple(manuscripts),
        key_pattern=key_pattern,
        checks=_checks(path, data.get("checks")),
        guard_ref=guard_ref,
        sources=_string_list(path, "sources", data.get("sources")),
        timeout=float(timeout),
        raw=data,
    )


def load_config(path: os.PathLike | str | None = None, start: os.PathLike | str | None = None) -> Config:
    """Load ``path``, or the nearest ``.bib-curator.json`` from ``start``.

    Without a file, every field takes its default and ``root`` is ``start``
    (the working directory by default).
    """
    if path is None:
        found = find_config(start)
        if found is None:
            return Config(root=Path(start if start is not None else os.getcwd()).resolve())
        path = found
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc.strerror or exc}") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path}: invalid JSON: {exc}") from None
    return parse_config(data, path.resolve())
