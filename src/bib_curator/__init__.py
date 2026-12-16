"""bib-curator: curate the bibliography of a LaTeX manuscript."""

from importlib import metadata as _metadata

try:
    __version__ = _metadata.version("bib-curator")
except _metadata.PackageNotFoundError:  # pragma: no cover - running from a bare checkout
    __version__ = "0.4.0"

PROJECT_URL = "https://github.com/INGEOTEC/bib-curator"


class BibCuratorError(Exception):
    """An error reported to the user as a plain message, without a traceback.

    ``exit_code`` is the status the command-line interface exits with.
    """

    exit_code = 1


class UsageError(BibCuratorError):
    """The user asked for something invalid (bad configuration, unknown name)."""

    exit_code = 2
