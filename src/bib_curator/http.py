"""The shared HTTP helper: standard library only.

* GET/HEAD with a timeout, retrying on 5xx responses and connection errors;
* a ``bib-curator/<version>`` User-Agent, with ``mailto:<address>`` appended
  when ``BIB_CURATOR_MAILTO`` is set;
* each service's API key placed where that service expects it (see
  :data:`SERVICES`), taken from :mod:`bib_curator.credentials` unless passed;
* **redaction**: no exception message or displayed URL contains a key; query
  parameters and headers holding one are replaced by ``***``;
* a 429 raised as :class:`RateLimitError`.

Tests replace the network with :func:`set_opener`: an opener is a callable
``opener(request: urllib.request.Request, timeout: float, follow_redirects: bool)``
returning a :class:`Response` (any status) or raising ``OSError``
(``urllib.error.URLError``, ``TimeoutError``, ...) for a connection failure.
"""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Mapping

from . import PROJECT_URL, BibCuratorError, __version__
from . import credentials

REDACTED = "***"


@dataclass(frozen=True)
class Service:
    """Where a service expects its key: ``query`` parameter or ``header``."""

    credential: str
    where: str  # "query" or "header"
    name: str  # parameter or header name
    prefix: str = ""  # e.g. "Bearer " for an Authorization header


SERVICES: dict[str, Service] = {
    "openalex": Service("OPENALEX_API_KEY", "query", "api_key"),
    "semanticscholar": Service("S2_API_KEY", "header", "x-api-key"),
    "core": Service("CORE_API_KEY", "header", "Authorization", "Bearer "),
    "springer": Service("SPRINGER_API_KEY", "query", "api_key"),
    "elsevier": Service("ELSEVIER_API_KEY", "header", "X-ELS-APIKey"),
}

# Query parameters and headers whose values are never shown.
SENSITIVE_PARAMS = frozenset({"api_key", "apikey", "key", "token", "access_token", "mailto"})
SENSITIVE_HEADERS = frozenset(
    {"authorization", "x-api-key", "x-els-apikey", "x-els-insttoken", "cookie", "proxy-authorization"}
)

DEFAULT_TIMEOUT = 20.0
DEFAULT_RETRIES = 2
DEFAULT_BACKOFF = 1.0


class RequestError(BibCuratorError):
    """A request failed. ``url`` is already redacted."""

    def __init__(self, message: str, url: str = "", status: int | None = None, reason: str = ""):
        super().__init__(message)
        self.url = url
        self.status = status
        #: For connection failures, the low-level reason (``timed out``,
        #: ``[Errno 111] Connection refused``), redacted like the message.
        self.reason = reason


class ConnectionFailed(RequestError):
    """The server could not be reached."""


class RequestTimeout(ConnectionFailed):
    """The server did not answer in time."""


class StatusError(RequestError):
    """The server answered with an error status."""


class RateLimitError(StatusError):
    """HTTP 429: too many requests. ``retry_after`` is in seconds when known."""

    def __init__(self, message: str, url: str = "", retry_after: float | None = None, body: str = ""):
        super().__init__(message, url, 429)
        self.retry_after = retry_after
        #: The start of the answer's body (redacted): some services say why.
        self.body = body


@dataclass
class Response:
    status: int
    headers: dict = field(default_factory=dict)
    body: bytes = b""
    url: str = ""  # redacted

    def header(self, name: str, default: str | None = None) -> str | None:
        lowered = {k.lower(): v for k, v in self.headers.items()}
        return lowered.get(name.lower(), default)

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.body)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


# --------------------------------------------------------------------------
# Redaction


def redact_url(url: str) -> str:
    """``url`` with the value of every sensitive query parameter replaced by ``***``."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return REDACTED
    if not parts.query and not parts.username and not parts.password:
        return url
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    redacted = [(k, REDACTED if k.lower() in SENSITIVE_PARAMS else v) for k, v in query]
    netloc = parts.netloc
    if "@" in netloc:  # user:password@host
        netloc = f"{REDACTED}@{netloc.rsplit('@', 1)[1]}"
    new_query = urllib.parse.urlencode(redacted, safe="*")
    return urllib.parse.urlunsplit((parts.scheme, netloc, parts.path, new_query, parts.fragment))


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """``headers`` with the value of every sensitive header replaced by ``***``."""
    return {k: (REDACTED if k.lower() in SENSITIVE_HEADERS else v) for k, v in headers.items()}


def redact_text(text: str, secrets) -> str:
    """``text`` with every occurrence of each secret (and its URL-encoded form) replaced."""
    for secret in secrets:
        if secret and len(secret) >= 4:
            text = text.replace(secret, REDACTED)
            quoted = urllib.parse.quote(secret, safe="")
            if quoted != secret:
                text = text.replace(quoted, REDACTED)
            plus = urllib.parse.quote_plus(secret)
            if plus not in (secret, quoted):
                text = text.replace(plus, REDACTED)
    return text


# --------------------------------------------------------------------------
# Openers


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_response(resp, status: int) -> Response:
    try:
        body = resp.read()
    except Exception:  # noqa: BLE001 - a broken body is reported as empty
        body = b""
    headers = dict(resp.headers.items()) if getattr(resp, "headers", None) else {}
    return Response(status=status, headers=headers, body=body)


def urllib_opener(request: urllib.request.Request, timeout: float, follow_redirects: bool) -> Response:
    """The real opener (``urllib.request``). Any HTTP status becomes a :class:`Response`."""
    handlers = [] if follow_redirects else [_NoRedirect()]
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(request, timeout=timeout) as resp:
            return _read_response(resp, resp.status)
    except urllib.error.HTTPError as exc:
        try:
            return _read_response(exc, exc.code)
        finally:
            exc.close()


Opener = Callable[[urllib.request.Request, float, bool], Response]

_opener: Opener = urllib_opener
_sleep: Callable[[float], None] = time.sleep


def set_opener(opener: Opener | None) -> Opener:
    """Install ``opener`` (``None`` restores the real one); returns the previous one."""
    global _opener
    previous = _opener
    _opener = opener if opener is not None else urllib_opener
    return previous


# --------------------------------------------------------------------------
# Requests


def user_agent() -> str:
    """``bib-curator/<version> (+<project url>)``, plus ``mailto:`` when configured."""
    mailto = credentials.get(credentials.MAILTO)
    extra = f"; mailto:{mailto}" if mailto else ""
    return f"bib-curator/{__version__} (+{PROJECT_URL}{extra})"


def _with_params(url: str, params: Mapping[str, object] | None) -> str:
    if not params:
        return url
    items = [(k, str(v)) for k, v in params.items() if v is not None]
    if not items:
        return url
    sep = "&" if urllib.parse.urlsplit(url).query else "?"
    return url + sep + urllib.parse.urlencode(items)


def request(
    url: str,
    *,
    method: str = "GET",
    params: Mapping[str, object] | None = None,
    headers: Mapping[str, str] | None = None,
    service: str | None = None,
    api_key: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
    backoff: float = DEFAULT_BACKOFF,
    follow_redirects: bool = True,
    user_agent_override: str | None = None,
) -> Response:
    """Send one request, retrying 5xx and connection errors ``retries`` times.

    Returns the :class:`Response` for any status below 500 other than 429
    (callers decide what a 404 means). Raises :class:`RateLimitError` on 429,
    :class:`StatusError` on a 5xx after the retries, and
    :class:`ConnectionFailed`/:class:`RequestTimeout` when the server cannot be
    reached. No message, and no ``url`` attribute, contains a key.
    """
    params = dict(params or {})
    all_headers = {"User-Agent": user_agent_override or user_agent(), "Accept": "*/*"}
    all_headers.update(headers or {})
    secrets = set()

    if service is not None:
        if service not in SERVICES:
            raise ValueError(f"unknown service {service!r}")
        spec = SERVICES[service]
        key = api_key if api_key is not None else credentials.get(spec.credential)
        if key:
            secrets.add(key)
            if spec.where == "query":
                params[spec.name] = key
            else:
                all_headers[spec.name] = spec.prefix + key
    elif api_key:
        secrets.add(api_key)
    for name, value in all_headers.items():
        if name.lower() in SENSITIVE_HEADERS and value:
            secrets.add(value)
            secrets.add(value.split(" ", 1)[-1])

    full_url = _with_params(url, params)
    shown_url = redact_text(redact_url(full_url), secrets)

    def fail(cls, message, **kwargs):
        if "reason" in kwargs:
            kwargs["reason"] = redact_text(str(kwargs["reason"]), secrets)
        return cls(redact_text(message, secrets), url=shown_url, **kwargs)

    attempts = max(0, retries) + 1
    last_error: RequestError | None = None
    for attempt in range(attempts):
        if attempt:
            _sleep(backoff * (2 ** (attempt - 1)))
        req = urllib.request.Request(full_url, headers=all_headers, method=method)
        try:
            response = _opener(req, timeout, follow_redirects)
        except (TimeoutError, socket.timeout) as exc:
            last_error = fail(RequestTimeout, f"{method} {shown_url}: no answer after {timeout:g} s",
                              reason=str(exc) or "timed out")
            continue
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                last_error = fail(RequestTimeout, f"{method} {shown_url}: no answer after {timeout:g} s",
                                  reason=str(reason) or "timed out")
            else:
                last_error = fail(ConnectionFailed, f"{method} {shown_url}: cannot connect ({reason})",
                                  reason=str(reason))
            continue
        except OSError as exc:
            last_error = fail(ConnectionFailed, f"{method} {shown_url}: cannot connect ({exc})", reason=str(exc))
            continue

        response.url = shown_url
        if response.status == 429:
            retry_after = None
            value = response.header("Retry-After")
            if value:
                try:
                    retry_after = float(value)
                except ValueError:
                    retry_after = None
            raise fail(
                RateLimitError,
                f"{method} {shown_url}: HTTP 429, too many requests (rate limit reached)",
                retry_after=retry_after,
                body=redact_text(response.text[:2000], secrets),
            )
        if response.status >= 500:
            last_error = fail(StatusError, f"{method} {shown_url}: HTTP {response.status}", status=response.status)
            continue
        return response

    assert last_error is not None
    raise last_error


def get(url: str, **kwargs) -> Response:
    return request(url, method="GET", **kwargs)


def head(url: str, **kwargs) -> Response:
    return request(url, method="HEAD", **kwargs)


def get_json(url: str, **kwargs):
    """GET and decode JSON; any non-2xx status raises :class:`StatusError`."""
    headers = {"Accept": "application/json", **(kwargs.pop("headers", None) or {})}
    response = request(url, method="GET", headers=headers, **kwargs)
    if not response.ok:
        raise StatusError(f"GET {response.url}: HTTP {response.status}", url=response.url, status=response.status)
    try:
        return response.json()
    except ValueError:
        raise StatusError(f"GET {response.url}: the answer is not valid JSON", url=response.url,
                          status=response.status) from None


# --------------------------------------------------------------------------
# Plain-words explanations


def explain(error: RequestError, service: str, credential: str | None = None) -> str:
    """A one-line explanation of ``error`` for a person: what happened and what to do.

    ``service`` is a human name (``CrossRef``); ``credential`` the key name that
    raises that service's limits, if it has one.
    """
    if isinstance(error, RateLimitError):
        wait = f" (it asks to wait {error.retry_after:g} s)" if error.retry_after else ""
        advice = "wait a few minutes and run again"
        if credential:
            advice += f", or set a key in a terminal with: bib-curator keys set {credential}"
        return f"{service} refused the request: too many requests (HTTP 429){wait}; {advice}"
    if isinstance(error, RequestTimeout):
        return f"{service} did not answer in time; try again later or raise --timeout"
    if isinstance(error, ConnectionFailed):
        return f"cannot reach {service} ({error.reason or 'connection failed'}); check the network"
    if error.status:
        return f"{service} answered HTTP {error.status}"
    return f"{service}: {error}"
