"""The per-project configuration file, ``.bib-curator.json``.

It lives at the root of the manuscript's project and is found by walking up
from the working directory. Every field is optional::

    {
      "manuscripts": [{"tex": "main.tex", "bib": "refs.bib"}],
      "checks": null,
      "guard_ref": null,
      "sources": null,
      "timeout": 20
    }

``null`` means "the default of the subcommand that uses the field". Unknown
fields are an error, and so is any field that looks like a secret: API keys
are never stored in a project (see ``bib-curator keys set``).

Two things of older versions are still accepted, ignored and warned about, so
existing projects keep working: ``"key-names"`` inside ``checks`` and the
``key_pattern`` field (the key-names check was removed in 0.4.0).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import UsageError
from .credentials import KNOWN_NAMES

CONFIG_FILENAME = ".bib-curator.json"
DEFAULT_TIMEOUT = 20.0

# The checks ``verify`` can run, in the order it runs them.
KNOWN_CHECKS = ("verify-links", "verify-metadata", "cite-order", "guard")

FIELDS = ("manuscripts", "checks", "guard_ref", "sources", "timeout")

# Removed in 0.4.0 (the key-names check). Old files that still have them load: the
# entries are ignored, and ``Config.obsolete`` records them so the user is warned.
OBSOLETE_FIELDS = ("key_pattern",)
OBSOLETE_CHECKS = ("key-names",)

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
    checks: tuple[str, ...] | None = None
    guard_ref: str | None = None
    sources: tuple[str, ...] | None = None
    timeout: float = DEFAULT_TIMEOUT
    # obsolete entries of the file that were ignored, e.g. "key_pattern", "checks: key-names"
    obsolete: tuple[str, ...] = ()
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
            # ``key_pattern`` (an obsolete field whose name contains "key") is not a secret.
            known = not where and (name in FIELDS or name in OBSOLETE_FIELDS)
            if not known and looks_like_secret(str(name)):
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


def _checks(path: Path, value) -> tuple[tuple[str, ...] | None, list[str]]:
    """``(checks, obsolete)``: the obsolete checks are dropped; a list that was only
    obsolete checks means "no checks configured" (``None``, the default)."""
    checks = _string_list(path, "checks", value)
    obsolete = []
    if checks is not None:
        obsolete = [c for c in dict.fromkeys(checks) if c in OBSOLETE_CHECKS]
        had = bool(checks)
        checks = tuple(c for c in checks if c not in OBSOLETE_CHECKS)
        if had and not checks:
            checks = None
        unknown = [c for c in checks or () if c not in KNOWN_CHECKS]
        if unknown:
            raise ConfigError(
                f"{path}: unknown check(s) in 'checks': {', '.join(unknown)} "
                f"(known: {', '.join(KNOWN_CHECKS)})"
            )
    return checks, [f"checks: {c}" for c in obsolete]


def warn_obsolete(config: Config) -> None:
    """One line on stderr when the file has entries that are ignored since 0.4.0."""
    if config.obsolete:
        print(
            f"warning: {config.path}: ignoring obsolete {', '.join(config.obsolete)} "
            "(the key-names check was removed in 0.4.0); run /bib-curator:init or "
            "'bib-curator config write' to clean it up",
            file=sys.stderr,
        )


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

    unknown = sorted(set(data) - set(FIELDS) - set(OBSOLETE_FIELDS))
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

    checks, obsolete_checks = _checks(path, data.get("checks"))
    obsolete = [f for f in OBSOLETE_FIELDS if f in data] + obsolete_checks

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
        checks=checks,
        guard_ref=guard_ref,
        sources=_string_list(path, "sources", data.get("sources")),
        timeout=float(timeout),
        obsolete=tuple(obsolete),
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


# ---------------------------------------------------------------------------
# ``bib-curator config``: what ``/bib-curator:init`` is built on.
# ---------------------------------------------------------------------------

NOT_CONFIGURED_HINT = "Run /bib-curator:init."


def project_root(start: os.PathLike | str | None = None) -> Path:
    """The directory of the nearest ``.bib-curator.json``, else ``start`` (the working directory)."""
    found = find_config(start)
    if found is not None:
        return found.parent
    return Path(start if start is not None else os.getcwd()).resolve()


def _git(root: Path, *args: str) -> tuple[int, str]:
    """``(exit code, stdout)`` of a git command run in ``root``; ``(127, "")`` without git."""
    try:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return done.returncode, done.stdout


def _project_files(root: Path, suffix: str) -> list[str]:
    """Files under ``root`` ending in ``suffix``, as forward-slash relative paths: the ones git
    tracks, else (no git, or not a repository) a walk that skips hidden directories."""
    code, out = _git(root, "ls-files", "-z")
    if code == 0:
        names = [n for n in out.split("\0") if n.endswith(suffix) and (root / n).is_file()]
        return sorted(names)
    names = []
    for here, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in files:
            if name.endswith(suffix):
                names.append(Path(here, name).relative_to(root).as_posix())
    return sorted(names)


_COMMENT_RE = re.compile(r"(?<!\\)%.*")
_DOCUMENTCLASS_RE = re.compile(r"\\documentclass\b")
_BIB_REFERENCE_RE = re.compile(r"\\(?:bibliography|addbibresource)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")


def _uncommented(text: str) -> str:
    return "\n".join(_COMMENT_RE.sub("", line) for line in text.split("\n"))


def _bib_references(tex_text: str) -> list[str]:
    """The names in every uncommented ``\\bibliography{a,b}`` / ``\\addbibresource{x.bib}``."""
    names = []
    for match in _BIB_REFERENCE_RE.finditer(_uncommented(tex_text)):
        for name in match.group(1).split(","):
            name = name.strip()
            if name and name not in names:
                names.append(name)
    return names


def _resolve_bib(root: Path, tex: str, reference: str) -> str | None:
    """The ``.bib`` a reference names, relative to ``root``: looked for from the project root
    first (Overleaf compiles from it), then from the ``.tex``'s directory."""
    name = reference if reference.endswith(".bib") else reference + ".bib"
    for base in (root, (root / tex).parent):
        candidate = base / name
        if candidate.is_file():
            try:
                return candidate.resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                return candidate.as_posix()
    return None


def guard_ref_proposal(root: Path) -> str | None:
    """``origin/<branch>`` that ``origin/HEAD`` points to, else ``origin/<current branch>``
    when there is an origin, else ``None``."""
    code, out = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if code == 0 and out.strip():
        return out.strip()
    code, out = _git(root, "remote")
    if code != 0 or "origin" not in out.split():
        return None
    code, out = _git(root, "symbolic-ref", "-q", "--short", "HEAD")
    if code == 0 and out.strip():
        return f"origin/{out.strip()}"
    return None


_DOCUMENT_SUFFIXES = (".qmd", ".md", ".markdown", ".Rmd")


def _relative(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _quarto_pairs(root: Path, manuscripts: list, unresolved: list, skipped: list) -> set[str]:
    """Add the Quarto/Pandoc manuscripts of ``root`` to the lists; returns the ``.bib`` they use.

    A ``_quarto.yml`` at the root is one manuscript for each ``.bib`` it names, plus one for each
    of its documents that declares a ``bibliography:`` of its own. Without a project, every
    ``.qmd``/``.md``/``.Rmd`` that declares one is a manuscript. Rendering output (``_book/``,
    ``_site/``, ``_freeze/``, the ``output-dir``) and the ``_quarto-<profile>.yml`` profiles are
    ignored.
    """
    from . import quarto

    used: set[str] = set()

    def add(tex: str, names: list[str], kind: str, document: str | None = None) -> None:
        for name in names:
            if not name.lower().endswith(".bib"):
                skipped.append({"path": tex, "reason": f"bibliography {name} is not a BibTeX file"})
                continue
            bib = _resolve_bib(root, document or tex, name)
            if bib is None:
                unresolved.append({"tex": tex, "reference": name})
            else:
                manuscripts.append({"tex": tex, "bib": bib, "kind": kind})
                used.add(bib)

    project_file = quarto.find_project_file(root)
    if project_file is not None:
        tex = project_file.name
        try:
            project = quarto.load_project(project_file, strict=False)
        except ConfigError as exc:
            skipped.append({"path": tex, "reason": str(exc)})
            return used
        project_names = [p.as_posix() for p in project.bibliographies]
        add(tex, project_names, "quarto-project")
        for notebook in project.skipped:
            skipped.append({"path": _relative(root, notebook), "reason": "notebooks are not read"})
        for document in project.documents:
            own = quarto.declared_bibliographies(document)
            relative = _relative(root, document)
            # a bibliography the project already has adds nothing
            add(relative, [n for n in own if n not in project_names], "pandoc")
        return used

    for suffix in _DOCUMENT_SUFFIXES:
        for relative in _project_files(root, suffix):
            if any(part.startswith(("_", ".")) for part in relative.split("/")):
                continue  # rendering output, partials and hidden directories
            add(relative, quarto.declared_bibliographies(root / relative), "pandoc")
    return used


def detect(root: os.PathLike | str) -> dict:
    """A proposal of ``.bib-curator.json`` for the project at ``root`` (nothing is written).

    Each manuscript carries a ``kind`` (``latex``, ``quarto-project`` or ``pandoc``) so that
    ``/bib-curator:init`` can describe it. It exists only here: ``write`` is given ``tex`` and
    ``bib`` alone, and ``parse_config`` refuses any other key. ``skipped`` lists what was set
    aside (notebooks, an unreadable ``_quarto.yml``).
    """
    root = Path(root).resolve()
    manuscripts, unresolved, referenced, skipped = [], [], set(), []
    for tex in _project_files(root, ".tex"):
        try:
            text = (root / tex).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not _DOCUMENTCLASS_RE.search(_uncommented(text)):
            continue
        for reference in _bib_references(text):
            bib = _resolve_bib(root, tex, reference)
            if bib is None:
                unresolved.append({"tex": tex, "reference": reference})
            else:
                manuscripts.append({"tex": tex, "bib": bib, "kind": "latex"})
                referenced.add(bib)
    referenced |= _quarto_pairs(root, manuscripts, unresolved, skipped)
    manuscripts.sort(key=lambda m: (m["tex"], m["bib"]))
    unresolved.sort(key=lambda m: (m["tex"], m["reference"]))
    proposal = {
        "manuscripts": manuscripts,
        "unresolved": unresolved,
        "unreferenced_bibs": sorted(set(_project_files(root, ".bib")) - referenced),
    }
    if skipped:
        proposal["skipped"] = skipped
    proposal["guard_ref"] = guard_ref_proposal(root)
    proposal["checks"] = list(KNOWN_CHECKS)
    return proposal


def _without_obsolete(raw: dict) -> tuple[dict, list[str]]:
    """``raw`` without the obsolete fields and checks, and a report line for each thing dropped.
    ``checks`` that held only obsolete checks is dropped too (it means "the default")."""
    clean = dict(raw)
    report = []
    for name in OBSOLETE_FIELDS:
        if name in clean:
            del clean[name]
            report.append(f"removed {name} (obsolete)")
    checks = clean.get("checks")
    if isinstance(checks, list) and any(c in OBSOLETE_CHECKS for c in checks):
        kept = [c for c in checks if c not in OBSOLETE_CHECKS]
        if kept:
            clean["checks"] = kept
            report.append(f"changed checks: {_dump(checks)} -> {_dump(kept)} (obsolete check removed)")
        else:
            del clean["checks"]
            report.append(f"removed checks: {_dump(checks)} (only obsolete checks; the default applies)")
    return clean, report


def current(start: os.PathLike | str | None = None) -> dict:
    """The fields the existing ``.bib-curator.json`` contains (``{}`` without one)."""
    found = find_config(start)
    if found is None:
        return {}
    return _without_obsolete(dict(load_config(found).raw))[0]


def _read_raw(path: Path) -> dict:
    """The decoded JSON object of ``path`` (``{}`` if it does not exist), key order kept."""
    if not path.is_file():
        return {}
    return dict(load_config(path).raw)


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _field_order(name: str) -> tuple[int, str]:
    return (FIELDS.index(name), name) if name in FIELDS else (len(FIELDS), name)


def write_values(path: os.PathLike | str, values) -> list[str]:
    """Merge the JSON object ``values`` over the file at ``path`` (created when missing).

    A field given as ``None`` is removed; fields not given stay as they are. The merged
    result is validated with :func:`parse_config` before anything is touched, and written
    atomically. Returns one line per field given: ``added``, ``changed``, ``removed`` or
    ``unchanged``. Raises :class:`ConfigError`, leaving the file as it was.
    """
    path = Path(path)
    if not isinstance(values, dict):
        raise ConfigError("the values must be a JSON object of the fields to set (null removes one)")
    original = _read_raw(path)
    # The obsolete entries of the file (and of ``values``) are dropped before anything is merged.
    existing, report = _without_obsolete(original)
    values = _without_obsolete(values)[0]
    merged = dict(existing)
    for name in sorted(values, key=_field_order):
        new = values[name]
        if new is None:
            if name in merged:
                report.append(f"removed {name}")
                del merged[name]
            else:
                report.append(f"unchanged {name}")
        elif name not in merged:
            report.append(f"added {name}: {_dump(new)}")
            merged[name] = new
        elif merged[name] == new and type(merged[name]) is type(new):
            report.append(f"unchanged {name}")
        else:
            report.append(f"changed {name}: {_dump(merged[name])} -> {_dump(new)}")
            merged[name] = new
    # New fields go at the end, in the order of FIELDS; the existing ones keep theirs.
    ordered = {k: merged[k] for k in existing if k in merged}
    for name in sorted((k for k in merged if k not in ordered), key=_field_order):
        ordered[name] = merged[name]
    parse_config(ordered, path.resolve())  # refuses an invalid result before touching the file
    if path.is_file() and ordered == original and list(ordered) == list(original):
        return report
    _write_atomically(path, json.dumps(ordered, indent=2, ensure_ascii=False) + "\n")
    return report


def _write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = path.stat().st_mode & 0o777
    except OSError:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def check(start: os.PathLike | str | None = None) -> Path:
    """The nearest ``.bib-curator.json`` when it is valid, lists at least one manuscript and
    every listed file exists. Raises :class:`ConfigError` otherwise."""
    here = Path(start if start is not None else os.getcwd()).resolve()
    found = find_config(here)
    if found is None:
        raise ConfigError(
            f"bib-curator is not configured for this project (no {CONFIG_FILENAME} in {here} or its "
            f"parents). {NOT_CONFIGURED_HINT}"
        )
    loaded = load_config(found)
    if not loaded.manuscripts:
        raise ConfigError(f"{found}: no manuscripts listed. {NOT_CONFIGURED_HINT}")
    missing = []
    for manuscript in loaded.manuscripts:
        for file in (manuscript.tex, manuscript.bib):
            if not file.is_file():
                shown = file.relative_to(loaded.root).as_posix() if file.is_relative_to(loaded.root) else str(file)
                if shown not in missing:
                    missing.append(shown)
    if missing:
        raise ConfigError(
            f"{found}: file(s) listed in 'manuscripts' do not exist: {', '.join(missing)}. "
            f"Fix them or run /bib-curator:init again."
        )
    from . import quarto

    for manuscript in loaded.manuscripts:
        if quarto.is_project_file(manuscript.tex):
            try:  # an invalid _quarto.yml, or a document it lists that does not exist
                quarto.load_project(manuscript.tex)
            except ConfigError as exc:
                raise ConfigError(f"{found}: {exc}. Fix it or run /bib-curator:init again.") from None
    return found


def tracking(path: str, root: os.PathLike | str) -> str:
    """``versioned`` (tracked by git), ``ignored`` (git ignores it) or ``untracked``."""
    root = Path(root)
    if _git(root, "ls-files", "--error-unmatch", "--", path)[0] == 0:
        return "versioned"
    if _git(root, "check-ignore", "-q", "--", path)[0] == 0:
        return "ignored"
    return "untracked"


def exclude(path: str, root: os.PathLike | str) -> str:
    """Add ``path`` to ``.git/info/exclude`` (once). Refuses a path git already tracks."""
    root = Path(root)
    code, out = _git(root, "rev-parse", "--git-path", "info/exclude")
    if code != 0 or not out.strip():
        raise ConfigError(f"{root} is not in a git repository: there is no .git/info/exclude to write to")
    if tracking(path, root) == "versioned":
        raise ConfigError(
            f"{path} is already versioned, so excluding it would do nothing: "
            f"'git rm --cached {path}' is how a versioned file becomes an ignored one"
        )
    target = Path(out.strip())
    if not target.is_absolute():
        target = root / target
    lines = target.read_text(encoding="utf-8").splitlines() if target.is_file() else []
    if path in (line.strip() for line in lines):
        return f"{path} is already in {target}"
    target.parent.mkdir(parents=True, exist_ok=True)
    text = target.read_text(encoding="utf-8") if target.is_file() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    target.write_text(text + path + "\n", encoding="utf-8")
    return f"added {path} to {target}"
