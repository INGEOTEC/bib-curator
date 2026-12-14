import json
import traceback
import urllib.error

import pytest

from bib_curator import __version__, credentials, http

SECRET = "sk-SuperSecretValue-1234567890"


class FakeOpener:
    """Answers each request with the next item of ``script`` (a Response or an exception)."""

    def __init__(self, *script):
        self.script = list(script)
        self.requests = []

    def __call__(self, request, timeout, follow_redirects):
        self.requests.append((request, timeout, follow_redirects))
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, BaseException):
            raise item
        return http.Response(status=item.status, headers=dict(item.headers), body=item.body)


def ok(body=b"{}", status=200, headers=None):
    return http.Response(status=status, headers=headers or {}, body=body)


def full_text(exc: BaseException) -> str:
    """Everything a user could see of an exception: message, attributes, traceback."""
    parts = [str(exc), repr(exc), getattr(exc, "url", "")]
    parts.extend(traceback.format_exception(type(exc), exc, exc.__traceback__))
    return "\n".join(parts)


def test_user_agent_without_and_with_mailto(monkeypatch):
    assert http.user_agent() == f"bib-curator/{__version__} (+https://github.com/INGEOTEC/bib-curator)"
    monkeypatch.setenv("BIB_CURATOR_MAILTO", "contact-placeholder")
    assert http.user_agent().endswith("; mailto:contact-placeholder)")


def test_user_agent_sent():
    fake = FakeOpener(ok())
    http.set_opener(fake)
    http.get("https://api.example.org/x")
    request, timeout, follow = fake.requests[0]
    assert request.get_header("User-agent").startswith("bib-curator/")
    assert timeout == http.DEFAULT_TIMEOUT and follow is True


@pytest.mark.parametrize(
    "service, where, name, value",
    [
        ("openalex", "query", "api_key", SECRET),
        ("springer", "query", "api_key", SECRET),
        ("semanticscholar", "header", "X-api-key", SECRET),
        ("core", "header", "Authorization", f"Bearer {SECRET}"),
        ("elsevier", "header", "X-els-apikey", SECRET),
    ],
)
def test_key_placement(monkeypatch, service, where, name, value):
    monkeypatch.setenv(http.SERVICES[service].credential, SECRET)
    fake = FakeOpener(ok())
    http.set_opener(fake)
    response = http.get("https://api.example.org/works", params={"q": "law"}, service=service)
    request = fake.requests[0][0]
    if where == "query":
        assert f"{name}={SECRET}" in request.full_url
    else:
        assert request.get_header(name) == value
        assert SECRET not in request.full_url
    assert SECRET not in response.url


def test_key_from_credentials_file():
    credentials.set_value("OPENALEX_API_KEY", SECRET)
    fake = FakeOpener(ok())
    http.set_opener(fake)
    http.get("https://api.openalex.org/works", service="openalex")
    assert SECRET in fake.requests[0][0].full_url


def test_no_key_no_parameter():
    fake = FakeOpener(ok())
    http.set_opener(fake)
    http.get("https://api.openalex.org/works", service="openalex")
    assert "api_key" not in fake.requests[0][0].full_url


@pytest.mark.parametrize("service", ["openalex", "springer", "semanticscholar", "core", "elsevier"])
@pytest.mark.parametrize(
    "failure",
    [
        ok(status=500),
        ok(status=503, body=SECRET.encode()),
        urllib.error.URLError(ConnectionRefusedError("refused")),
        TimeoutError("timed out"),
        OSError("network unreachable"),
    ],
)
def test_errors_never_show_the_key(monkeypatch, service, failure):
    monkeypatch.setenv(http.SERVICES[service].credential, SECRET)
    http.set_opener(FakeOpener(failure))
    with pytest.raises(http.RequestError) as info:
        http.get("https://api.example.org/works?filter=x", service=service, retries=1)
    text = full_text(info.value)
    assert SECRET not in text
    assert "api.example.org/works" in text


def test_429_never_shows_the_key(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", SECRET)
    http.set_opener(FakeOpener(ok(status=429, headers={"Retry-After": "30"})))
    with pytest.raises(http.RateLimitError) as info:
        http.get("https://api.openalex.org/works", service="openalex")
    assert SECRET not in full_text(info.value)
    assert "api_key=***" in info.value.url
    assert info.value.retry_after == 30.0
    assert info.value.status == 429
    assert "429" in str(info.value) and "too many requests" in str(info.value)


def test_key_passed_explicitly_and_in_url_is_redacted():
    http.set_opener(FakeOpener(ok(status=502)))
    with pytest.raises(http.StatusError) as info:
        http.get(f"https://api.example.org/x?token={SECRET}&q=1", retries=0)
    assert SECRET not in full_text(info.value)
    assert "q=1" in info.value.url


def test_sensitive_header_passed_by_caller_is_redacted():
    http.set_opener(FakeOpener(OSError(f"proxy said {SECRET}")))
    with pytest.raises(http.ConnectionFailed) as info:
        http.get("https://api.example.org/x", headers={"Authorization": f"Bearer {SECRET}"}, retries=0)
    assert SECRET not in full_text(info.value)


def test_429_is_not_retried():
    fake = FakeOpener(ok(status=429), ok())
    http.set_opener(fake)
    with pytest.raises(http.RateLimitError):
        http.get("https://api.example.org/x")
    assert len(fake.requests) == 1


def test_retries_on_5xx_then_succeeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(http, "_sleep", sleeps.append)
    fake = FakeOpener(ok(status=503), ok(status=500), ok(body=b'{"a": 1}'))
    http.set_opener(fake)
    assert http.get_json("https://api.example.org/x", retries=2, backoff=0.5) == {"a": 1}
    assert len(fake.requests) == 3
    assert sleeps == [0.5, 1.0]


def test_retries_on_connection_errors_then_gives_up():
    fake = FakeOpener(urllib.error.URLError("boom"))
    http.set_opener(fake)
    with pytest.raises(http.ConnectionFailed):
        http.get("https://api.example.org/x", retries=2)
    assert len(fake.requests) == 3


def test_timeout_is_its_own_error():
    http.set_opener(FakeOpener(urllib.error.URLError(TimeoutError("timed out"))))
    with pytest.raises(http.RequestTimeout, match="no answer after 3 s"):
        http.get("https://api.example.org/x", retries=0, timeout=3)


def test_4xx_returned_not_raised_and_not_retried():
    fake = FakeOpener(ok(status=404, body=b"nope"))
    http.set_opener(fake)
    response = http.head("https://doi.org/10.1/x", follow_redirects=False)
    assert response.status == 404 and not response.ok
    assert len(fake.requests) == 1
    request, _, follow = fake.requests[0]
    assert request.get_method() == "HEAD" and follow is False


def test_redirect_status_returned():
    http.set_opener(FakeOpener(ok(status=302, headers={"Location": "https://publisher.example/x"})))
    response = http.get("https://doi.org/10.1/x", follow_redirects=False)
    assert response.status == 302
    assert response.header("location") == "https://publisher.example/x"


def test_get_json_raises_on_404_and_bad_json():
    http.set_opener(FakeOpener(ok(status=404)))
    with pytest.raises(http.StatusError) as info:
        http.get_json("https://api.example.org/x")
    assert info.value.status == 404
    http.set_opener(FakeOpener(ok(body=b"<html>")))
    with pytest.raises(http.StatusError, match="not valid JSON"):
        http.get_json("https://api.example.org/x")


def test_get_json_sends_accept_and_params():
    fake = FakeOpener(ok(body=json.dumps({"ok": True}).encode()))
    http.set_opener(fake)
    assert http.get_json("https://api.example.org/x?a=1", params={"b": "two words", "c": None}) == {"ok": True}
    request = fake.requests[0][0]
    assert request.full_url == "https://api.example.org/x?a=1&b=two+words"
    assert request.get_header("Accept") == "application/json"


def test_redact_helpers():
    assert http.redact_url(f"https://h/p?api_key={SECRET}&q=x") == "https://h/p?api_key=***&q=x"
    assert http.redact_url(f"https://user:{SECRET}@h/p") == "https://***@h/p"
    assert http.redact_url("https://h/p") == "https://h/p"
    assert http.redact_headers({"X-API-Key": SECRET, "Accept": "x"}) == {"X-API-Key": "***", "Accept": "x"}
    assert http.redact_text(f"a {SECRET} b", [SECRET]) == "a *** b"


def test_unknown_service():
    with pytest.raises(ValueError):
        http.get("https://x", service="nope")
