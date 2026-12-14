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
