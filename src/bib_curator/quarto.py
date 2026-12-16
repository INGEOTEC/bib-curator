"""Quarto projects: ``_quarto.yml`` as a manuscript, and YAML front matter.

A Quarto project (a book, a website, ...) lists its documents in
``_quarto.yml``. ``bib-curator`` treats the whole project as one manuscript
(``{"tex": "_quarto.yml", "bib": "references.bib"}``): the keys cited are those
of every document of the project that uses that ``.bib``.

Everything here is static: nothing is rendered, no chunk is run, and the
``_quarto-<profile>.yml`` profiles are not read.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .config import ConfigError

PROJECT_FILENAMES = ("_quarto.yml", "_quarto.yaml")

# Documents read with the Pandoc syntax, and notebooks (listed, never read).
DOCUMENT_SUFFIXES = (".qmd", ".md", ".markdown", ".rmd")
NOTEBOOK_SUFFIX = ".ipynb"

DEFAULT_OUTPUT_DIRS = {"book": "_book", "website": "_site"}

_PART_FILE_RE = re.compile(r"\.(?:qmd|md|markdown|rmd|ipynb)$", re.IGNORECASE)


class _Loader(yaml.SafeLoader):
    """``yaml.safe_load`` that reads Quarto's ``!expr`` (and any other tag) as plain data."""


def _construct_tagged(loader, tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_mapping(node, deep=True)


_Loader.add_multi_constructor("!", _construct_tagged)


def _one_line(error: Exception) -> str:
    return " ".join(str(error).split())


# ---------------------------------------------------------------------------
# Front matter
# ---------------------------------------------------------------------------


def split_front_matter(text: str) -> tuple[str, str]:
    """``(front_matter, rest)``: the YAML block at the very start, delimiters
    included (``""`` when there is none)."""
    first = text.split("\n", 1)[0].lstrip("﻿")
    if first.rstrip() != "---":
        return "", text
    offset = len(text.split("\n", 1)[0]) + 1
    for line in text[offset:].splitlines(keepends=True):
        offset += len(line)
        if line.strip() in ("---", "..."):
            return text[:offset], text[offset:]
    return "", text


def parse_front_matter(front: str) -> dict:
    """The mapping of a front matter block (as :func:`split_front_matter` returns it).

    Raises ``yaml.YAMLError`` when it is not valid YAML; ``{}`` when it is empty
    or not a mapping.
    """
    lines = front.lstrip("﻿").splitlines()
    if not lines:
        return {}
    body = lines[1:-1] if len(lines) > 1 and lines[-1].strip() in ("---", "...") else lines[1:]
    data = yaml.load("\n".join(body), Loader=_Loader)
    return data if isinstance(data, dict) else {}


def read_front_matter(path) -> dict:
    """The front matter of a document. Raises :class:`ConfigError` if it is invalid YAML."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc.strerror or exc}") from None
    front, _ = split_front_matter(text)
    try:
        return parse_front_matter(front)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML in the front matter: {_one_line(exc)}") from None


def _names(value) -> list[str]:
    """``bibliography:`` as a list of names (it can be a string or a list)."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [v.strip() for v in value if isinstance(v, str) and v.strip()]


def declared_bibliographies(path) -> list[str]:
    """The names a document's own front matter gives in ``bibliography:`` (``[]`` if none
    or if the front matter cannot be read)."""
    try:
        return _names(read_front_matter(path).get("bibliography"))
    except ConfigError:
        return []


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Project:
    """A loaded ``_quarto.yml``.

    ``path`` is the ``_quarto.yml`` as given and ``root`` its directory;
    ``documents`` are the paths (``root / relative``, in the form of ``path``)
    that are rendered, in order; ``bibliographies`` are the project's
    ``bibliography:`` as paths relative to ``root``; ``skipped`` are listed
    documents that are not read (notebooks).
    """

    path: Path
    root: Path
    type: str
    documents: tuple[Path, ...]
    bibliographies: tuple[Path, ...]
    skipped: tuple[Path, ...] = ()


def is_project_file(path) -> bool:
    """Whether ``path`` is a ``_quarto.yml`` / ``_quarto.yaml``."""
    return Path(path).name in PROJECT_FILENAMES


def find_project_file(root) -> Path | None:
    """The ``_quarto.yml`` (or ``_quarto.yaml``) directly in ``root``, if any."""
    for name in PROJECT_FILENAMES:
        candidate = Path(root) / name
        if candidate.is_file():
            return candidate
    return None


def _is_document(name: str) -> bool:
    return name.lower().endswith(DOCUMENT_SUFFIXES)


def _hidden(part: str) -> bool:
    return part.startswith(("_", "."))


def _discover(root: Path, output_dir: str | None) -> list[str]:
    """Every document under ``root`` except under (or named) ``_*``/``.*`` and the output
    directory, sorted by path, plus notebooks (the caller sets them aside)."""
    output = (output_dir or "").strip("/")
    found = []
    for here, dirs, files in os.walk(root):
        relative_here = Path(here).relative_to(root).as_posix()
        dirs[:] = sorted(
            d for d in dirs
            if not _hidden(d) and (f"{relative_here}/{d}" if relative_here != "." else d) != output
        )
        for name in sorted(files):
            if _hidden(name) or not (_is_document(name) or name.lower().endswith(NOTEBOOK_SUFFIX)):
                continue
            found.append(name if relative_here == "." else f"{relative_here}/{name}")
    return sorted(found)


def _book_files(items, out: list[str]) -> None:
    """The documents of ``book.chapters``/``book.appendices``: paths, objects with
    ``href``/``file``, and parts ``{part: ..., chapters: [...]}``."""
    if isinstance(items, str):
        items = [items]
    if not isinstance(items, list):
        return
    for item in items:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            part = item.get("part")
            if isinstance(part, str) and _PART_FILE_RE.search(part):
                out.append(part)  # a part may be a document; otherwise it is a title
            for key in ("href", "file"):
                if isinstance(item.get(key), str):
                    out.append(item[key])
                    break
            if "chapters" in item:
                _book_files(item["chapters"], out)


def _expand(root: Path, pattern: str) -> tuple[list[str], bool]:
    """``(relative paths, is_a_glob)`` of a ``render``/``chapters`` entry."""
    if any(c in pattern for c in "*?["):
        found = sorted(p.relative_to(root).as_posix() for p in root.glob(pattern) if p.is_file())
        return found, True
    return [Path(pattern).as_posix()], False


def _listed(root: Path, data: dict, output_dir: str | None) -> list[str] | None:
    """The documents the project lists itself (``None``: it does not, so discover them)."""
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    names: list[str] = []
    if isinstance(data.get("book"), dict):  # chapters win even when project.type is missing
        book = data["book"]
        for key in ("chapters", "appendices"):
            _book_files(book.get(key), names)
        if not names:
            return None
        ordered = []
        for name in names:
            if name.startswith(("http://", "https://")):
                continue
            ordered.extend(_expand(root, name)[0])
        return ordered
    render = project.get("render")
    if isinstance(render, str):
        render = [render]
    if not isinstance(render, list) or not render:
        return None
    included, excluded = [], []
    for entry in render:
        if not isinstance(entry, str):
            continue
        if entry.startswith("!"):
            excluded.extend(_expand(root, entry[1:])[0])
        else:
            included.extend(_expand(root, entry)[0])
    if not included:  # only exclusions: they apply to what is discovered
        included = _discover(root, output_dir)
    return [name for name in included if name not in set(excluded)]


def load_project(path, strict: bool = True) -> Project:
    """Read a ``_quarto.yml``.

    A book's documents are its chapters then its appendices (parts and objects
    included); any other project's are ``project.render`` (globs and ``!``
    exclusions included) or, without it, every document of the directory except
    those under ``_*``/``.*`` and the output directory. Notebooks are set aside.

    Raises :class:`ConfigError` for invalid YAML and, when ``strict``, for a
    listed document that does not exist (otherwise it is left out).
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc.strerror or exc}") from None
    try:
        data = yaml.load(text, Loader=_Loader)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {_one_line(exc)}") from None
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: invalid _quarto.yml: expected a mapping at the top level")

    root = path.parent
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    kind = project.get("type") if isinstance(project.get("type"), str) else "default"
    output_dir = project.get("output-dir")
    output_dir = output_dir if isinstance(output_dir, str) else DEFAULT_OUTPUT_DIRS.get(kind)

    listed = _listed(root, data, output_dir)
    names = _discover(root, output_dir) if listed is None else listed

    documents, skipped, missing, seen = [], [], [], set()
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        if not (_is_document(name) or name.lower().endswith(NOTEBOOK_SUFFIX)):
            continue  # an HTML page, an image...: not a document of ours
        if not (root / name).is_file():
            missing.append(name)
        elif name.lower().endswith(NOTEBOOK_SUFFIX):
            skipped.append(root / name)
        else:
            documents.append(root / name)
    if missing and strict:
        raise ConfigError(f"{path}: document(s) it lists do not exist: {', '.join(missing)}")

    return Project(
        path=path,
        root=root,
        type=kind,
        documents=tuple(documents),
        bibliographies=tuple(Path(n) for n in _names(data.get("bibliography"))),
        skipped=tuple(skipped),
    )


def resolve_bibliography(project: Project, document: Path | None, name: str) -> Path:
    """The ``.bib`` a ``bibliography:`` entry names: from the project root first, else
    from the document's directory (when the file exists there), as ``config detect`` does."""
    from_root = project.root / name
    if document is not None and not from_root.is_file():
        beside = Path(document).parent / name
        if beside.is_file():
            return beside
    return from_root


def document_bibliographies(project: Project, document) -> list[Path]:
    """The ``.bib`` files a document uses: its own front matter's ``bibliography:`` if it
    has one (it replaces the project's), else the project's. ``[]`` when neither declares one."""
    document = Path(document)
    own = declared_bibliographies(document)
    names = own if own else [str(b) for b in project.bibliographies]
    return [resolve_bibliography(project, document, name) for name in names]


def uses_bibliography(project: Project, document, bib) -> bool:
    """Whether ``document`` cites against ``bib``. A document that declares no bibliography
    anywhere (neither its own nor the project's) counts for any ``.bib``."""
    used = document_bibliographies(project, document)
    if not used:
        return True
    target = Path(bib).resolve()
    return any(candidate.resolve() == target for candidate in used)
