import socket

import pytest

from ai_core import fetch

PUBLIC_IP = "93.184.216.34"


def addrinfo(*ips):
    out = []
    for ip in ips:
        fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
        sockaddr = (ip, 443, 0, 0) if fam == socket.AF_INET6 else (ip, 443)
        out.append((fam, socket.SOCK_STREAM, 6, "", sockaddr))
    return out


@pytest.fixture
def dns(monkeypatch):
    """Map hostnames to IPs; unknown hosts fail to resolve."""
    table = {}

    def fake_getaddrinfo(host, port, *a, **kw):
        if host not in table:
            raise socket.gaierror("no such host")
        return addrinfo(*table[host])

    monkeypatch.setattr(fetch.socket, "getaddrinfo", fake_getaddrinfo)
    return table


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"", chunk_hook=None):
        self.status = status
        self._headers = {k.lower(): v for k, v in (headers or {}).items()}
        self._body = body
        self._pos = 0
        self.chunk_hook = chunk_hook

    def getheader(self, name, default=None):
        return self._headers.get(name.lower(), default)

    def read(self, n=-1):
        if self.chunk_hook:
            self.chunk_hook()
        if n is None or n < 0:
            n = len(self._body) - self._pos
        data = self._body[self._pos : self._pos + n]
        self._pos += len(data)
        return data

    def close(self):
        pass


@pytest.fixture
def server(monkeypatch):
    """Scripted connections: routes[(host, path)] -> FakeResponse or exception."""
    routes = {}
    seen = []
    conns = []
    server_conns = conns

    class FakeSock:
        def __init__(self):
            self.timeouts = []

        def settimeout(self, t):
            self.timeouts.append(t)

    class FakeConn:
        def __init__(self, host, ip, timeout):
            self.host, self.ip, self.timeout = host, ip, timeout
            self.connect_timeout = timeout
            self.sock = FakeSock()
            conns.append(self)

        def request(self, method, path, headers=None):
            seen.append({"host": self.host, "ip": self.ip, "path": path, "headers": headers})
            self._key = (self.host, path)

        def getresponse(self):
            out = routes[self._key]
            if isinstance(out, BaseException):
                raise out
            return out

        def close(self):
            pass

    monkeypatch.setattr(fetch, "_connection_factory", FakeConn)
    monkeypatch.setattr(fetch, "_last_conns", server_conns, raising=False)
    return routes, seen


HTML = {"Content-Type": "text/html; charset=utf-8"}


# --- IP rules -------------------------------------------------------------------


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "169.254.1.1",
        "100.64.0.1",
        "100.127.255.254",
        "0.0.0.0",  # noqa: S104
        "224.0.0.1",
        "240.0.0.1",
        "255.255.255.255",
        "::1",
        "::",
        "fe80::1",
        "fc00::1",
        "fd00:ec2::254",
        "ff02::1",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
        "::ffff:10.0.0.1",
        "64:ff9b::a9fe:a9fe",
        "2002:a9fe:a9fe::1",
    ],
)
def test_blocked_ranges(ip):
    assert fetch.is_blocked_ip(ip)


@pytest.mark.parametrize("ip", [PUBLIC_IP, "8.8.8.8", "2606:4700::1111", "::ffff:8.8.8.8"])
def test_public_addresses_allowed(ip):
    assert not fetch.is_blocked_ip(ip)


@pytest.mark.parametrize(
    "url",
    [
        "http://shop.example/p",
        "ftp://shop.example/p",
        "https://shop.example:8443/p",
        "https://user:pw@shop.example/p",
        "https://user@shop.example/p",
        "https:///nohost",
        "https://shop.example:99999/p",
        "javascript:alert(1)",
        "",
    ],
)
def test_url_rules(url, dns):
    dns["shop.example"] = [PUBLIC_IP]
    with pytest.raises(fetch.UnsafeURL):
        fetch.check_url(url)


def test_rejects_if_any_resolved_address_is_private(dns):
    dns["mixed.example"] = [PUBLIC_IP, "10.0.0.5"]
    with pytest.raises(fetch.UnsafeURL):
        fetch.resolve_safe("mixed.example")


def test_unresolvable_host_is_unsafe(dns):
    with pytest.raises(fetch.UnsafeURL):
        fetch.resolve_safe("nope.example")


def test_ip_literal_metadata_refused(dns):
    dns["169.254.169.254"] = ["169.254.169.254"]
    with pytest.raises(fetch.UnsafeURL):
        fetch.fetch_html("https://169.254.169.254/latest/meta-data/")


# --- fetching -------------------------------------------------------------------


def test_fetch_html_pins_ip_and_sends_browser_headers(dns, server):
    routes, seen = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p/1?x=1")] = FakeResponse(200, HTML, b"<html>ok</html>")
    page = fetch.fetch_html("https://shop.example/p/1?x=1")
    assert page.html == "<html>ok</html>"
    assert page.url == "https://shop.example/p/1?x=1"
    assert seen[0]["ip"] == PUBLIC_IP
    assert "Mozilla" in seen[0]["headers"]["User-Agent"]
    assert "Accept-Language" in seen[0]["headers"]


def test_redirect_to_metadata_is_refused(dns, server):
    routes, seen = server
    dns["shop.example"] = [PUBLIC_IP]
    dns["169.254.169.254"] = ["169.254.169.254"]
    routes[("shop.example", "/p")] = FakeResponse(
        302, {"Location": "https://169.254.169.254/latest/meta-data/"}
    )
    with pytest.raises(fetch.UnsafeURL):
        fetch.fetch_html("https://shop.example/p")
    assert len(seen) == 1


def test_redirect_to_host_resolving_private_is_refused(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    dns["evil.example"] = ["127.0.0.1"]
    routes[("shop.example", "/p")] = FakeResponse(301, {"Location": "https://evil.example/x"})
    with pytest.raises(fetch.UnsafeURL):
        fetch.fetch_html("https://shop.example/p")


def test_redirect_to_http_is_refused(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = FakeResponse(301, {"Location": "http://shop.example/p"})
    with pytest.raises(fetch.UnsafeURL):
        fetch.fetch_html("https://shop.example/p")


def test_relative_redirect_followed(dns, server):
    routes, seen = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/old/p")] = FakeResponse(301, {"Location": "../new/p"})
    routes[("shop.example", "/new/p")] = FakeResponse(200, HTML, b"<html>moved</html>")
    page = fetch.fetch_html("https://shop.example/old/p")
    assert page.html == "<html>moved</html>"
    assert page.url == "https://shop.example/new/p"
    assert len(seen) == 2


def test_too_many_redirects(dns, server):
    routes, seen = server
    dns["shop.example"] = [PUBLIC_IP]
    for i in range(10):
        routes[("shop.example", f"/r{i}")] = FakeResponse(302, {"Location": f"/r{i + 1}"})
    with pytest.raises(fetch.FetchFailed):
        fetch.fetch_html("https://shop.example/r0")
    assert len(seen) == 4  # first request + 3 redirects


@pytest.mark.parametrize("status", [401, 403, 429, 503])
def test_blocked_statuses(dns, server, status):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = FakeResponse(status, HTML, b"no")
    with pytest.raises(fetch.Blocked):
        fetch.fetch_html("https://shop.example/p")


def test_404_is_fetch_failed(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = FakeResponse(404, HTML, b"no")
    with pytest.raises(fetch.FetchFailed):
        fetch.fetch_html("https://shop.example/p")


def test_bot_wall_detected(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    body = b"<html><head><title>Just a moment...</title></head><body>cf</body></html>"
    routes[("shop.example", "/p")] = FakeResponse(200, HTML, body)
    with pytest.raises(fetch.Blocked):
        fetch.fetch_html("https://shop.example/p")


def test_non_html_rejected(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = FakeResponse(200, {"Content-Type": "application/pdf"}, b"x")
    with pytest.raises(fetch.NotHTML):
        fetch.fetch_html("https://shop.example/p")


def test_size_cap_by_header(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    headers = {**HTML, "Content-Length": str(3 * 1024 * 1024)}
    routes[("shop.example", "/p")] = FakeResponse(200, headers, b"x")
    with pytest.raises(fetch.TooLarge):
        fetch.fetch_html("https://shop.example/p")


def test_size_cap_while_streaming(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = FakeResponse(200, HTML, b"a" * (fetch.MAX_HTML_BYTES + 10))
    with pytest.raises(fetch.TooLarge):
        fetch.fetch_html("https://shop.example/p")


def test_socket_timeout(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = TimeoutError("timed out")
    with pytest.raises(fetch.FetchTimeout):
        fetch.fetch_html("https://shop.example/p")


def test_overall_deadline(dns, server, monkeypatch):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    clock = {"t": 1000.0}
    monkeypatch.setattr(fetch.time, "monotonic", lambda: clock["t"])

    def slow():
        clock["t"] += 3.0

    routes[("shop.example", "/p")] = FakeResponse(200, HTML, b"a" * 200_000, chunk_hook=slow)
    with pytest.raises(fetch.FetchTimeout):
        fetch.fetch_html("https://shop.example/p")


def test_connection_error_is_fetch_failed(dns, server):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = ConnectionResetError("reset")
    with pytest.raises(fetch.FetchFailed):
        fetch.fetch_html("https://shop.example/p")


def test_fetch_image(dns, server):
    routes, _ = server
    dns["cdn.example"] = [PUBLIC_IP]
    routes[("cdn.example", "/i.jpg")] = FakeResponse(200, {"Content-Type": "image/jpeg"}, b"\xff")
    data, ctype = fetch.fetch_image("https://cdn.example/i.jpg")
    assert data == b"\xff" and ctype == "image/jpeg"


def test_fetch_image_rules(dns, server):
    routes, _ = server
    dns["cdn.example"] = [PUBLIC_IP]
    routes[("cdn.example", "/a")] = FakeResponse(200, {"Content-Type": "image/svg+xml"}, b"<svg")
    routes[("cdn.example", "/b")] = FakeResponse(
        200, {"Content-Type": "image/png"}, b"a" * (fetch.MAX_IMAGE_BYTES + 1)
    )
    with pytest.raises(fetch.NotImage):
        fetch.fetch_image("https://cdn.example/a")
    with pytest.raises(fetch.TooLarge):
        fetch.fetch_image("https://cdn.example/b")
    with pytest.raises(fetch.UnsafeURL):
        fetch.fetch_image("http://cdn.example/a")


# --- pinned connection ------------------------------------------------------------


def test_pinned_connection_connects_to_ip_and_verifies_hostname(monkeypatch):
    calls = {}

    def fake_create_connection(addr, timeout=None, *a, **kw):
        calls["addr"] = addr
        return "raw-socket"

    class FakeContext:
        def wrap_socket(self, sock, server_hostname=None):
            calls["wrap"] = (sock, server_hostname)
            return "tls-socket"

    monkeypatch.setattr(fetch.socket, "create_connection", fake_create_connection)
    conn = fetch.PinnedHTTPSConnection("shop.example", PUBLIC_IP, timeout=5)
    conn._context = FakeContext()
    conn.connect()
    assert calls["addr"] == (PUBLIC_IP, 443)
    assert calls["wrap"] == ("raw-socket", "shop.example")
    assert conn.sock == "tls-socket"
    assert conn.host == "shop.example"


def test_default_context_verifies_certificates():
    import ssl

    conn = fetch.PinnedHTTPSConnection("shop.example", PUBLIC_IP, timeout=5)
    assert conn._context.verify_mode == ssl.CERT_REQUIRED
    assert conn._context.check_hostname is True


# --- request deadline ---------------------------------------------------------------


def test_expired_request_deadline_fails_before_connecting(dns, server):
    import time

    routes, seen = server
    dns["shop.example"] = [PUBLIC_IP]
    routes[("shop.example", "/p")] = FakeResponse(200, HTML, b"<html>ok</html>")
    with pytest.raises(fetch.FetchTimeout):
        fetch.fetch_html("https://shop.example/p", deadline=time.monotonic() - 1)
    assert seen == []


def test_socket_timeout_shrinks_to_time_left(dns, server, monkeypatch):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    clock = {"t": 100.0}
    monkeypatch.setattr(fetch.time, "monotonic", lambda: clock["t"])

    def tick():
        clock["t"] += 1.0

    routes[("shop.example", "/p")] = FakeResponse(200, HTML, b"a" * 100, chunk_hook=tick)
    fetch.fetch_html("https://shop.example/p", deadline=102.5)
    conn = fetch._last_conns[0]
    assert conn.connect_timeout == pytest.approx(2.5)  # min(5 s, 2.5 s left) before connect
    assert conn.sock.timeouts[0] == pytest.approx(2.5)  # before the first read
    assert all(t <= 5 for t in conn.sock.timeouts)
    assert conn.sock.timeouts[1] == pytest.approx(1.5)  # shrinks as time passes


def test_request_deadline_hit_mid_read_raises_timeout(dns, server, monkeypatch):
    routes, _ = server
    dns["shop.example"] = [PUBLIC_IP]
    clock = {"t": 100.0}
    monkeypatch.setattr(fetch.time, "monotonic", lambda: clock["t"])

    def tick():
        clock["t"] += 1.0

    big = b"a" * (fetch.CHUNK * 4)
    routes[("shop.example", "/p")] = FakeResponse(200, HTML, big, chunk_hook=tick)
    with pytest.raises(fetch.FetchTimeout):
        fetch.fetch_html("https://shop.example/p", deadline=102.0)


def test_fetch_image_honors_request_deadline(dns, server):
    import time

    dns["cdn.example"] = [PUBLIC_IP]
    with pytest.raises(fetch.FetchTimeout):
        fetch.fetch_image("https://cdn.example/i.jpg", deadline=time.monotonic() - 1)
