"""API keys and the contact address, resolved per name.

Resolution order for each name:

1. the environment variable of that name (when not empty);
2. the user's credentials file, ``$XDG_CONFIG_HOME/bib-curator/credentials.json``
   (default ``~/.config/bib-curator/credentials.json``; ``BIB_CURATOR_CREDENTIALS``
   overrides the path), a flat JSON object ``{"OPENALEX_API_KEY": "..."}``;
3. nothing: the caller degrades and says so.

The file is ignored, with a warning on standard error, when group or others
can read it (POSIX) or when it is inside a git working tree. Keys are never
read from a project file, a ``.env`` or the command line.
"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
from pathlib import Path

from . import BibCuratorError, UsageError

MAILTO = "BIB_CURATOR_MAILTO"

# name -> one line: what it unlocks and where to get it.
KNOWN_NAMES: dict[str, str] = {
    "OPENALEX_API_KEY": (
        "OpenAlex: ~1,000 searches/day instead of a shared ~100/day per IP; "
        "free key at https://openalex.org/settings/api"
    ),
    "S2_API_KEY": (
        "Semantic Scholar: avoids 429 responses for anonymous requests; "
        "request one at https://www.semanticscholar.org/product/api"
    ),
    "CORE_API_KEY": (
        "CORE: required for its abstract search; free key at https://core.ac.uk/services/api"
    ),
    "SPRINGER_API_KEY": (
        "Springer Nature metadata API (abstracts); key at https://dev.springernature.com"
    ),
    "ELSEVIER_API_KEY": (
        "Elsevier/Scopus APIs (abstracts); key at https://dev.elsevier.com"
    ),
    MAILTO: (
        "contact e-mail for the OpenAlex and CrossRef polite pool "
        "(personal data, not a secret)"
    ),
}

ENV_PATH = "BIB_CURATOR_CREDENTIALS"

_warned: set[str] = set()


class CredentialsError(BibCuratorError):
    """The credentials file cannot be read or written safely."""


def _warn(message: str) -> None:
    if message not in _warned:
        _warned.add(message)
        print(f"bib-curator: warning: {message}", file=sys.stderr)


def check_name(name: str) -> str:
    """Return ``name`` if it is a known credential name, else raise :class:`UsageError`."""
    if name not in KNOWN_NAMES:
        raise UsageError(
            f"unknown credential name {name!r}; known names: {', '.join(KNOWN_NAMES)}"
        )
    return name


def credentials_path() -> Path:
    """Where the credentials file is (whether or not it exists)."""
    override = os.environ.get(ENV_PATH)
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(Path.home(), ".config")
    return Path(base) / "bib-curator" / "credentials.json"


def git_work_tree(path: Path) -> Path | None:
    """The root of the git working tree containing ``path``, if any."""
    path = Path(os.path.abspath(path))
    for directory in (path.parent, *path.parent.parents):
        if (directory / ".git").exists():
            return directory
    return None


def file_problem(path: Path) -> str | None:
    """Why the credentials file at ``path`` must not be used, or ``None``."""
    tree = git_work_tree(path)
    if tree is not None:
        return (
            f"ignoring {path}: it is inside the git working tree {tree}, one 'git add' "
            "away from being published; move it outside any repository "
            "(or point BIB_CURATOR_CREDENTIALS elsewhere)"
        )
    if os.name == "posix":
        try:
            mode = path.stat().st_mode
        except OSError:
            return None
        if mode & (stat.S_IRGRP | stat.S_IROTH | stat.S_IWGRP | stat.S_IWOTH):
            return (
                f"ignoring {path}: it is readable or writable by group or others; "
                f"fix it with: chmod 600 {path}"
            )
    return None


def read_file(path: Path | None = None) -> dict[str, str]:
    """The values stored in the credentials file, or ``{}`` if it is missing or refused."""
    path = credentials_path() if path is None else path
    if not path.is_file():
        return {}
    problem = file_problem(path)
    if problem:
        _warn(problem)
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _warn(f"ignoring {path}: cannot read it as JSON ({type(exc).__name__})")
        return {}
    if not isinstance(data, dict):
        _warn(f"ignoring {path}: it must be a JSON object of NAME: value")
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str) and v}


def lookup(name: str, file_values: dict[str, str] | None = None) -> tuple[str | None, str]:
    """``(value, source)`` for ``name``; source is ``env``, ``file`` or ``missing``."""
    value = os.environ.get(name)
    if value:
        return value, "env"
    values = read_file() if file_values is None else file_values
    value = values.get(name)
    if value:
        return value, "file"
    return None, "missing"


def get(name: str) -> str | None:
    """The value of ``name`` (environment first, then the credentials file)."""
    return lookup(name)[0]


def all_values() -> dict[str, str]:
    """Every known name that has a value, resolved as in :func:`get`."""
    file_values = read_file()
    out = {}
    for name in KNOWN_NAMES:
        value, _ = lookup(name, file_values)
        if value:
            out[name] = value
    return out


def mask(name: str, value: str | None) -> str:
    """A value fit for display: the contact address in full, keys as ``****`` + last 4."""
    if not value:
        return ""
    if name == MAILTO:
        return value
    if len(value) < 8:
        return "****"
    return "****" + value[-4:]


def _load_for_update(path: Path) -> dict:
    tree = git_work_tree(path)
    if tree is not None:
        raise CredentialsError(
            f"refusing to write {path}: it is inside the git working tree {tree}; "
            "set BIB_CURATOR_CREDENTIALS to a path outside any repository"
        )
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CredentialsError(f"cannot read {path} as JSON ({type(exc).__name__}); fix or remove it") from None
    if not isinstance(data, dict):
        raise CredentialsError(f"{path} must be a JSON object of NAME: value; fix or remove it")
    return data


def _write_atomic(path: Path, data: dict) -> None:
    directory = path.parent
    if not directory.exists():
        os.makedirs(directory, mode=0o700, exist_ok=True)
        os.chmod(directory, 0o700)
    fd, tmp = tempfile.mkstemp(prefix=".credentials-", suffix=".tmp", dir=directory)
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.chmod(path, 0o600)


def set_value(name: str, value: str, path: Path | None = None) -> Path:
    """Store ``name`` in the credentials file (created 0600, directory 0700)."""
    check_name(name)
    if not value:
        raise UsageError(f"empty value for {name}; nothing stored")
    path = credentials_path() if path is None else path
    data = _load_for_update(path)
    data[name] = value
    _write_atomic(path, data)
    return path


def unset_value(name: str, path: Path | None = None) -> bool:
    """Remove ``name`` from the credentials file; True if it was there."""
    check_name(name)
    path = credentials_path() if path is None else path
    data = _load_for_update(path)
    if name not in data:
        return False
    del data[name]
    _write_atomic(path, data)
    return True
