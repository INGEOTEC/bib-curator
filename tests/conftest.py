"""Shared test setup.

* The suite is offline by construction: any real network connection fails
  the test with a clear message (``socket.socket.connect``/``connect_ex`` and
  ``socket.create_connection`` are patched). HTTP goes through a fake opener
  installed with ``bib_curator.http.set_opener``.
* The developer's own API keys never reach a test: every known credential
  variable is removed from the environment and the credentials file points
  to a path inside the test's temporary directory.
"""

from __future__ import annotations

import socket
from pathlib import Path

import pytest

from bib_curator import credentials, http

FIXTURES = Path(__file__).parent / "fixtures"


class NetworkBlocked(RuntimeError):
    pass


def _blocked(*args, **kwargs):
    raise NetworkBlocked(
        "Network access is disabled in the test suite: a test tried to open a real "
        f"connection ({args[1:] or args or kwargs}). Install a fake opener with "
        "bib_curator.http.set_opener instead."
    )


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)
    yield


@pytest.fixture(autouse=True)
def isolated_credentials(monkeypatch, tmp_path_factory):
    for name in credentials.KNOWN_NAMES:
        monkeypatch.delenv(name, raising=False)
    home = tmp_path_factory.mktemp("config")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    monkeypatch.delenv(credentials.ENV_PATH, raising=False)
    credentials._warned.clear()
    previous = http.set_opener(None)
    monkeypatch.setattr(http, "_sleep", lambda seconds: None)
    yield home
    http.set_opener(previous)
    credentials._warned.clear()


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


class RouteOpener:
    """A fake ``http`` opener answering from a table.

    ``routes`` maps ``"METHOD URL"`` (or just ``"URL"`` for any method) to an
    int status, a :class:`bib_curator.http.Response`, ``"refused"``,
    ``"timeout"``, or bytes/str (a 200 with that body). The URL is matched
    without its query string first, then in full. Every request is recorded in
    ``requests`` as ``(method, full_url, headers)``.
    """

    def __init__(self, routes):
        self.routes = dict(routes)
        self.requests = []

    def _lookup(self, method, url):
        base = url.split("?", 1)[0]
        for key in (f"{method} {url}", url, f"{method} {base}", base):
            if key in self.routes:
                return self.routes[key]
        if "*" in self.routes:  # a default answer for everything else
            return self.routes["*"]
        raise AssertionError(f"unexpected request in test: {method} {url}")

    def __call__(self, request, timeout, follow_redirects):
        import urllib.error

        method = request.get_method()
        self.requests.append((method, request.full_url, dict(request.header_items())))
        value = self._lookup(method, request.full_url)
        if value == "refused":
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        if value == "timeout":
            raise TimeoutError("timed out")
        if isinstance(value, int):
            return http.Response(status=value)
        if isinstance(value, (bytes, str)):
            body = value.encode() if isinstance(value, str) else value
            return http.Response(status=200, body=body)
        return http.Response(status=value.status, headers=dict(value.headers), body=value.body)


@pytest.fixture
def web():
    """Install a :class:`RouteOpener`; call ``web(routes)`` to set its table."""
    opener = RouteOpener({})

    def install(routes):
        opener.routes = dict(routes)
        return opener

    http.set_opener(opener)
    install.opener = opener
    return install


def run_git(directory, *args):
    """git in ``directory`` that does not depend on the developer's own configuration."""
    import subprocess

    env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "PATH": __import__("os").environ["PATH"],
           "HOME": str(directory)}
    return subprocess.run(["git", *args], cwd=directory, env=env, capture_output=True, text=True, check=True).stdout


def git_init(directory):
    directory.mkdir(parents=True, exist_ok=True)
    run_git(directory, "init", "-q")
    run_git(directory, "config", "user.name", "Test")
    run_git(directory, "config", "user.email", "test@example.com")
    return directory


def make_overleaf_project(root, git=True):
    """A project laid out like an Overleaf one: root-level documents sharing one
    ``mybibliography.bib``, a document in ``software/`` that names its .bib from the
    project root, one document whose only ``\\bibliography`` is commented out, and a
    ``references.bib`` that no document uses."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "software").mkdir(exist_ok=True)
    plain = "\\documentclass{article}\n\\begin{document}\nText \\cite{a}.\n\\bibliography{mybibliography}\n\\end{document}\n"
    for name in ("main", "arXiv", "arXiv-ES", "arXiv-letters", "arXiv-letters-ES", "MCPR2023",
                 "Marked_manuscript", "v1-noeditar"):
        (root / f"{name}.tex").write_text(plain, encoding="utf-8")
    (root / "software" / "CompStats.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\n\\bibliography{software/CompStats}\n\\end{document}\n",
        encoding="utf-8")
    (root / "description_of_changess.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\n%\\bibliography{bibliography}\n\\end{document}\n",
        encoding="utf-8")
    (root / "chapter.tex").write_text("No document class: a fragment.\n\\bibliography{mybibliography}\n",
                                      encoding="utf-8")
    for name in ("mybibliography", "references", "software/CompStats"):
        (root / f"{name}.bib").write_text("@article{a,\n  title={A},\n}\n", encoding="utf-8")
    if git:
        git_init(root)
        run_git(root, "add", ".")
    return root
