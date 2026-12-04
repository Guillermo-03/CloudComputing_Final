"""SSRF-safe fetcher for user-supplied store URLs (standard library only).

Rules, checked on the first URL and on every redirect:
- https only, port 443 only, no credentials in the URL.
- Every address the host resolves to must be public. Private, loopback, link-local,
  multicast, reserved, unspecified, CGNAT (100.64.0.0/10) and the cloud metadata
  addresses are refused, including IPv4 hidden inside IPv6 (mapped, NAT64, 6to4, Teredo).
- The TCP connection goes to the vetted IP (no second DNS lookup, so no DNS rebinding),
  while TLS uses the real hostname for SNI and certificate verification.
- Redirects are followed by hand, at most 3.
- 5 s per socket operation, 8 s overall, 2 MB of HTML or 5 MB of image, streamed.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

MAX_REDIRECTS = 3
SOCKET_TIMEOUT = 5.0
OVERALL_DEADLINE = 8.0
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024
CHUNK = 64 * 1024
HTML_TYPES = ("text/html", "application/xhtml+xml")
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_METADATA = {ipaddress.ip_address("169.254.169.254"), ipaddress.ip_address("fd00:ec2::254")}

# Markers of bot walls / challenge pages that answer 200 instead of 403.
_BOT_WALL_MARKERS = (
    "<title>just a moment...</title>",
    "attention required! | cloudflare",
    "_cf_chl_opt",
    "px-captcha",
    "captcha-delivery.com",
    "pardon our interruption",
    "<title>access denied</title>",
    "are you a robot",
    "please verify you are a human",
)


class FetchError(Exception):
    """Base class for fetch failures."""


class UnsafeURL(FetchError):
    """Not https/443, has credentials, or resolves to a non-public address."""


class Blocked(FetchError):
    """The site refused us (401/403/429/503 or a bot wall)."""


class NotHTML(FetchError):
    """The page is not HTML."""


class NotImage(FetchError):
    """The image URL did not return a JPEG, PNG or WebP image."""


class TooLarge(FetchError):
    """The response is over the size cap."""


class FetchTimeout(FetchError):
    """A socket timeout or the overall deadline was hit."""


class FetchFailed(FetchError):
    """Any other network or HTTP failure."""


@dataclass
class Page:
    url: str
    html: str


# --- address and URL checks --------------------------------------------------------


def _embedded_ipv4(ip: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    out = []
    if ip.ipv4_mapped:
        out.append(ip.ipv4_mapped)
    if ip.sixtofour:
        out.append(ip.sixtofour)
    if ip.teredo:
        out.extend(ip.teredo)
    if ip in _NAT64:
        out.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return out


def is_blocked_ip(addr: str) -> bool:
    """True if `addr` must never be fetched."""
    try:
        ip = ipaddress.ip_address(addr.split("%", 1)[0])
    except ValueError:
        return True
    candidates: list = [ip]
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            candidates = [ip.ipv4_mapped]  # judge ::ffff:a.b.c.d as a.b.c.d
        else:
            candidates.extend(_embedded_ipv4(ip))
    for c in candidates:
        if (
            c in _METADATA
            or c.is_private
            or c.is_loopback
            or c.is_link_local
            or c.is_multicast
            or c.is_reserved
            or c.is_unspecified
            or not c.is_global
            or (isinstance(c, ipaddress.IPv4Address) and c in _CGNAT)
        ):
            return True
    return False


def check_url(url: str) -> tuple[str, str]:
    """Validate the URL's shape. Returns (host, path_with_query)."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except (ValueError, TypeError) as exc:
        raise UnsafeURL("Malformed URL.") from exc
    if parts.scheme.lower() != "https":
        raise UnsafeURL("Only https links are allowed.")
    if parts.username is not None or parts.password is not None:
        raise UnsafeURL("Links with credentials are not allowed.")
    if port not in (None, 443):
        raise UnsafeURL("Only the standard https port is allowed.")
    host = (parts.hostname or "").rstrip(".")
    if not host:
        raise UnsafeURL("The link has no host.")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return host, path


def resolve_safe(host: str) -> str:
    """Resolve `host`; refuse if ANY address is non-public. Returns one vetted IP."""
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError) as exc:
        raise UnsafeURL("The host could not be resolved.") from exc
    ips = [info[4][0] for info in infos]
    if not ips:
        raise UnsafeURL("The host could not be resolved.")
    for ip in ips:
        if is_blocked_ip(ip):
            raise UnsafeURL("The link points to a private or reserved address.")
    return ips[0]


# --- pinned TLS connection -----------------------------------------------------------


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS to a vetted IP; SNI, certificate check and Host header use the hostname."""

    def __init__(self, host: str, ip: str, timeout: float, context: ssl.SSLContext | None = None):
        super().__init__(
            host, 443, timeout=timeout, context=context or ssl.create_default_context()
        )
        self._pinned_ip = ip

    def connect(self) -> None:
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


_connection_factory = PinnedHTTPSConnection


# --- request loop -----------------------------------------------------------------


def _media_type(value: str | None) -> tuple[str, str | None]:
    if not value:
        return "", None
    parts = [p.strip() for p in value.split(";")]
    charset = None
    for p in parts[1:]:
        if p.lower().startswith("charset="):
            charset = p.split("=", 1)[1].strip("\"' ")
    return parts[0].lower(), charset


def _op_timeout(deadline: float) -> float:
    """Per-operation socket timeout: min(5 s, time left). Raises once the deadline passed."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise FetchTimeout("The page took too long.")
    return min(SOCKET_TIMEOUT, left)


def _set_timeout(conn, timeout: float) -> None:
    conn.timeout = timeout
    sock = getattr(conn, "sock", None)
    if sock is not None:
        sock.settimeout(timeout)


def _get(
    url: str,
    accept: str,
    allowed_types: tuple[str, ...],
    max_bytes: int,
    wrong_type,
    request_deadline: float | None = None,
):
    deadline = time.monotonic() + OVERALL_DEADLINE
    if request_deadline is not None:
        deadline = min(deadline, request_deadline)
    for _hop in range(MAX_REDIRECTS + 1):
        host, path = check_url(url)
        _op_timeout(deadline)
        ip = resolve_safe(host)
        conn = _connection_factory(host, ip, timeout=_op_timeout(deadline))
        try:
            try:
                conn.request(
                    "GET",
                    path,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": accept,
                        "Accept-Language": "en-US,en;q=0.9",
                        "Accept-Encoding": "identity",
                    },
                )
                resp = conn.getresponse()
                status = resp.status
                if status in (301, 302, 303, 307, 308):
                    location = resp.getheader("Location")
                    if not location:
                        raise FetchFailed("Redirect without a Location.")
                    url = urljoin(url, location.strip())
                    continue
                if status in (401, 403, 429, 503):
                    raise Blocked(f"The site refused the request (HTTP {status}).")
                if status != 200:
                    raise FetchFailed(f"The site answered HTTP {status}.")
                ctype, charset = _media_type(resp.getheader("Content-Type"))
                if ctype not in allowed_types:
                    raise wrong_type(f"Unexpected content type {ctype or 'none'}.")
                length = resp.getheader("Content-Length")
                if length and length.isdigit() and int(length) > max_bytes:
                    raise TooLarge("The response is too large.")
                chunks: list[bytes] = []
                total = 0
                while True:
                    _set_timeout(conn, _op_timeout(deadline))
                    chunk = resp.read(CHUNK)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise TooLarge("The response is too large.")
                    chunks.append(chunk)
                if time.monotonic() > deadline:
                    raise FetchTimeout("The page took too long.")
                return url, ctype, charset, b"".join(chunks)
            except FetchError:
                raise
            except TimeoutError as exc:
                raise FetchTimeout("The page took too long.") from exc
            except (OSError, http.client.HTTPException, ValueError) as exc:
                raise FetchFailed(f"Could not load the page ({type(exc).__name__}).") from exc
        finally:
            conn.close()
    raise FetchFailed("Too many redirects.")


def looks_like_bot_wall(html: str) -> bool:
    low = html[:200_000].lower()
    if not any(m in low for m in _BOT_WALL_MARKERS):
        return False
    # A real product page that merely mentions a marker still has product data.
    return "application/ld+json" not in low and "og:title" not in low


def fetch_html(url: str, deadline: float | None = None) -> Page:
    """Fetch a page. `deadline` (time.monotonic()) caps the whole fetch, on top of 8 s."""
    final, _ctype, charset, body = _get(
        url,
        "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        HTML_TYPES,
        MAX_HTML_BYTES,
        NotHTML,
        deadline,
    )
    try:
        html = body.decode(charset or "utf-8", errors="replace")
    except LookupError:
        html = body.decode("utf-8", errors="replace")
    if looks_like_bot_wall(html):
        raise Blocked("The site showed a bot check.")
    return Page(url=final, html=html)


def fetch_image(url: str, deadline: float | None = None) -> tuple[bytes, str]:
    _final, ctype, _charset, body = _get(
        url,
        "image/webp,image/png,image/jpeg;q=0.9",
        IMAGE_TYPES,
        MAX_IMAGE_BYTES,
        NotImage,
        deadline,
    )
    if not body:
        raise NotImage("Empty image.")
    return body, ctype
