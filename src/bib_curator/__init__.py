"""bib-curator: curate the bibliography of a LaTeX manuscript."""

# A plain literal, on purpose: setuptools reads it without importing the package
# (``[tool.setuptools.dynamic]`` in pyproject.toml) and so does
# ``.github/scripts/release.py``. It is the one place the Python package's version
# lives; the plugin's ``.claude-plugin/plugin.json`` and ``package.json`` carry the same.
__version__ = "0.7.0"

PROJECT_URL = "https://github.com/INGEOTEC/bib-curator"


class BibCuratorError(Exception):
    """An error reported to the user as a plain message, without a traceback.

    ``exit_code`` is the status the command-line interface exits with.
    """

    exit_code = 1


class UsageError(BibCuratorError):
    """The user asked for something invalid (bad configuration, unknown name)."""

    exit_code = 2
