"""``guard``: entries are never deleted or renamed.

Compares the ``.bib`` with the same file at a git ref (``--ref``; default
``guard_ref`` of ``.bib-curator.json``, else the branch ``origin/HEAD`` points
to, else ``main``). Fails if an entry that exists at the ref was deleted or
had its key changed; a key change is reported as a rename when a new entry
has the same DOI or title. Adding entries is always fine. If the file does
not exist at the ref, there is nothing to guard.
"""

from __future__ import annotations

import argparse
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .. import BibCuratorError, bib, titles
from . import _common

HELP = "fail if an entry present at a git ref was deleted or renamed"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "guard", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _common.add_files(parser, tex=False)
    parser.add_argument("--ref", help="git ref to compare with")
    parser.set_defaults(func=run)
    return parser


def _git(directory: Path, *args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", "-C", str(directory), *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise BibCuratorError("git is not installed; guard needs it") from None


def default_ref(directory: Path, configured: str | None) -> str:
    if configured:
        return configured
    result = _git(directory, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip()
    return "main"


def old_text(bib_path: Path, ref: str) -> str | None:
    """The content of ``bib_path`` at ``ref``, or ``None`` if it did not exist there."""
    directory = bib_path.resolve().parent
    check = _git(directory, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if check.returncode != 0:
        raise BibCuratorError(f"guard: unknown git ref {ref!r} (in {directory}); use --ref or guard_ref")
    result = _git(directory, "show", f"{ref}:./{bib_path.name}")
    if result.returncode != 0:
        return None
    return result.stdout


def compare(old_entries: list[dict], new_entries: list[dict]):
    """``(deleted, renamed)``: keys gone, and ``(old_key, new_key)`` pairs."""
    new_keys = {e["ID"] for e in new_entries}
    old_keys = {e["ID"] for e in old_entries}
    candidates = [e for e in new_entries if e["ID"] not in old_keys]
    deleted, renamed = [], []
    for entry in old_entries:
        if entry["ID"] in new_keys:
            continue
        doi = bib.doi_of(entry).lower()
        match = None
        for cand in candidates:
            if (doi and bib.doi_of(cand).lower() == doi) or titles.same_title(entry.get("title"), cand.get("title")):
                match = cand
                break
        if match is not None:
            renamed.append((entry["ID"], match["ID"]))
        else:
            deleted.append(entry["ID"])
    return deleted, renamed


@dataclass
class Result:
    """What :func:`compare_with_ref` found."""

    ref: str  # the git ref the file was compared with
    exists: bool  # whether the file exists at the ref (if not, there is nothing to guard)
    old_count: int = 0  # entries at the ref
    deleted: list[str] = field(default_factory=list)  # keys that are gone
    renamed: list[tuple[str, str]] = field(default_factory=list)  # (old key, new key)
    added: int = 0  # entries that are new (renames not counted)

    @property
    def ok(self) -> bool:
        return not self.deleted and not self.renamed


def compare_with_ref(bib_path, ref: str | None = None, configured: str | None = None) -> Result:
    """Compare ``bib_path`` with the same file at a git ref; nothing is printed.

    ``ref`` defaults to ``configured``, else the branch ``origin/HEAD`` points to,
    else ``main``. Raises :class:`BibCuratorError` for an unknown ref or when git
    is not installed.
    """
    bib_path = Path(bib_path)
    ref = ref or default_ref(bib_path.resolve().parent, configured)
    text = old_text(bib_path, ref)
    if text is None:
        return Result(ref, exists=False)
    old_entries = bib.loads_bibliography(text).entries
    new_entries = bib.load_bibliography(bib_path).entries
    deleted, renamed = compare(old_entries, new_entries)
    added = len({e["ID"] for e in new_entries} - {e["ID"] for e in old_entries}) - len(renamed)
    return Result(ref, True, len(old_entries), deleted, renamed, max(added, 0))


def check(bib_path, ref: str | None, configured: str | None = None) -> int:
    bib_path = Path(bib_path)
    result = compare_with_ref(bib_path, ref, configured)
    if not result.exists:
        print(f"{bib_path} does not exist at {result.ref}: nothing to guard")
        return 0
    for old, new in result.renamed:
        print(f"RENAMED {old} -> {new}")
    for key in result.deleted:
        print(f"DELETED {key}")
    print(f"\ncompared with {result.ref}: {result.old_count} entries there, {len(result.deleted)} deleted, "
          f"{len(result.renamed)} renamed, {result.added} added")
    return 0 if result.ok else 1


def run(args) -> int:
    config = _common.load(args)
    status = 0
    for manuscript in _common.manuscripts(args, config, tex=False):
        status = max(status, check(manuscript.bib, args.ref, config.guard_ref))
    return status
