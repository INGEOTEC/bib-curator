import socket

import pytest

from conftest import NetworkBlocked


def test_create_connection_is_blocked():
    with pytest.raises(NetworkBlocked, match="Network access is disabled"):
        socket.create_connection(("example.org", 80), timeout=1)


def test_socket_connect_is_blocked():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        with pytest.raises(NetworkBlocked, match="Network access is disabled"):
            s.connect(("127.0.0.1", 9))


def test_real_urllib_request_is_blocked():
    """With the real opener, an HTTP call fails instead of reaching the network."""
    import urllib.request

    with pytest.raises(Exception) as info:
        urllib.request.urlopen("http://127.0.0.1:9/", timeout=1)
    assert "Network access is disabled" in str(info.value)
