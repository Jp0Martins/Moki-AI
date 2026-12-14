"""Transporte público com DNS e fio simulados. Nenhum teste abre conexão real."""

import errno
import socket
import ssl
import threading
import time

import pytest

from server import public_http as http

NEWS = "https://news.example.org"
PAGE = NEWS + "/reportagens/agua"
API = "https://api.example.org/api/v3/noticias/?busca=chuva&qtd=2"
HOSTS = frozenset({"api.example.org"})
IP = "93.184.216.34"


def _answer(ip=IP):
    v6 = ":" in ip
    addr = (ip, 443, 0, 0) if v6 else (ip, 443)
    return socket.AF_INET6 if v6 else socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", addr


def _api(url=API, **kwargs):
    return http.fetch_api(url, hosts=HOSTS, cancelled=kwargs.get("cancelled", lambda: False))


def _article(url=PAGE, **kwargs):
    return http.fetch_article(url, cancelled=kwargs.get("cancelled", lambda: False))


def _packet(body=b"ok", mime=b"text/html", *, extra=b"", status=b"200 OK"):
    return (
        b"HTTP/1.1 " + status + b"\r\nContent-Type: " + mime + b"\r\n" + extra
        + b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
    )


class _Wire:
    def __init__(self, raw):
        self.body = memoryview(raw)
        self.sent = bytearray()
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def do_handshake(self):
        pass

    def send(self, packet):
        self.sent.extend(packet[:19])
        return min(len(packet), 19)

    def recv(self, limit):
        part, self.body = self.body[:limit], self.body[limit:]
        return bytes(part)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    monkeypatch.setattr(http.socket, "getaddrinfo", lambda *a: [_answer()])
    monkeypatch.setattr(http.socket, "socket", lambda *a: pytest.fail("Conexão não simulada"))


@pytest.fixture
def gate(monkeypatch):
    calls = []

    def configure(*responses):
        wires = [_Wire(response) for response in responses]

        def connect(host, pin, deadline):
            calls.append((host, pin))
            if len(calls) > len(wires):
                pytest.fail("Nova requisição inesperada")
            return wires[len(calls) - 1]

        monkeypatch.setattr(http, "_connect", connect)
        return calls, wires

    return configure


def test_preview_no_dns(monkeypatch):
    def forbidden(*args):
        pytest.fail("A prévia deve ser estritamente local")

    monkeypatch.setattr(http.socket, "getaddrinfo", forbidden)
    assert http.article_url("HTTPS://NEWS.EXAMPLE.ORG:443/wiki/Ação") == NEWS + "/wiki/A%C3%A7%C3%A3o"
    assert http.article_url(NEWS + "/materiais/guia%20de%20campo.pdf").endswith("guia%20de%20campo.pdf")
    assert http.article_url("https://docs.python.org/3/library/ssl.html").endswith("ssl.html")


@pytest.mark.parametrize("url", [
    None, "", "http://news.example.org/tema", "file:///artigo", NEWS + ":8443/tema",
    "https://nome:senha@example.org/tema", "https://news.example.org:/tema",
    "https://localhost/tema", "https://intranet.exemplo.com/tema",
    "https://perfil.local/tema", "https://metadata.google.internal/tema",
    "https://127.0.0.1/tema", "https://[::1]/tema", "https://2130706433/tema",
    "https://0x7f000001/tema", "https://127.0.0.1.nip.io/tema",
    "https://login.example.org/tema", "https://sub.martinshome.tech/tema",
    "https://www.exemplo.com./tema", "https://docs.example.org\\@interno/tema",
    NEWS, NEWS + "/", PAGE + "?", PAGE + "?utm_source=ref", PAGE + "#secret",
    PAGE + "\r\n", PAGE + "%0d%0a", PAGE + "%2Flogin", PAGE + "%5c", PAGE + "%3Ftoken",
    PAGE + "%0", PAGE + "%FF", NEWS + "/%252e%252e/tema", NEWS + "/%2E%2E/tema",
    NEWS + "//tema", NEWS + "/.git/config", NEWS + "/.well-known/arquivo",
    NEWS + "/admin", NEWS + "/auth/tema", NEWS + "/api/v1/articles", NEWS + "/wp-login.php",
    NEWS + "/login.html", NEWS + "/users/abc", NEWS + "/reset/sessao", NEWS + "/acao/delete",
    NEWS + "/logout", NEWS + "/config.json", NEWS + "/documento.zip", NEWS + "/api-key/valor",
    PAGE + "/ghp_" + "x" * 28, PAGE + "/\u200b", PAGE + "/" + "x" * 2049,
])
def test_invalid_article(url, gate):
    calls, _ = gate()
    with pytest.raises(http.PublicError) as error:
        _article(url)
    assert not calls and "example" not in str(error.value)


@pytest.mark.parametrize("url", [
    API.replace("api.example.org", "api.example.org.evil.org"), API.replace("api.", ""),
    API.replace("api.", "auth.api."), API.replace("https", "http"),
    API + "&token=valor", API + "&api_key=valor", API + "&authorization=valor",
    API + "&q=a%40example.org", API + "&q=a%0A", API + "&q=https%3A%2F%2Fexample.org",
    API + "&q=abc%250a", API + "&busca=dois", API + "#arquivo",
])
def test_invalid_api(url, gate):
    calls, _ = gate()
    with pytest.raises(http.PublicError):
        _api(url)
    assert not calls


@pytest.mark.parametrize("ip", [
    "0.0.0.0", "10.2.3.4", "100.64.0.1", "127.0.0.1", "169.254.169.254", "168.63.129.16",
    "172.19.0.1", "192.168.2.1", "192.0.2.5", "192.0.0.9", "198.18.0.1", "224.0.0.1",
    "255.255.255.255", "::1", "::ffff:127.0.0.1", "::ffff:8.8.8.8", "fc00::1", "fe80::1",
    "ff02::1", "64:ff9b::808:808", "2001:db8::1", "2002:7f00:1::1", "3fff::10",
])
def test_one_non_public_answer_stops_everything(monkeypatch, gate, ip):
    calls, _ = gate()
    monkeypatch.setattr(http.socket, "getaddrinfo", lambda *a: [_answer(), _answer(ip)])
    with pytest.raises(http.PublicError):
        _article()
    assert not calls


def test_dns_pinned_and_article_never_follows_links(monkeypatch, gate):
    names = []

    def lookup(host, port, *args):
        names.append((host, port))
        return [_answer("2606:4700:4700::1111"), _answer()] if len(names) == 1 else [_answer("127.0.0.1")]

    monkeypatch.setattr(http.socket, "getaddrinfo", lookup)
    monkeypatch.setenv("HTTPS_PROXY", "https://mock.invalid")
    calls, wires = gate(
        _packet(b"User-agent: *\nAllow: /\n", b"text/plain", extra=b"Set-Cookie: cookie=segredo\r\n"),
        _packet(b'<img src="/asset"><a href="/outro">Outro</a>', b'text/html; charset="UTF-8"'),
    )
    response = _article()
    assert response.url == PAGE and response.mime == "text/html" and response.charset == "utf-8"
    assert names == [("news.example.org.", 443)]
    assert calls == [("news.example.org", (socket.AF_INET, IP))] * 2
    assert wires[0].sent.startswith(b"GET /robots.txt HTTP/1.1")
    assert wires[1].sent.startswith(b"GET /reportagens/agua HTTP/1.1")
    for wire in wires:
        assert wire.closed
        assert b"Host: news.example.org\r\n" in wire.sent
        assert b"User-Agent: Moki/3.0 (public research reader)" in wire.sent
        assert b"Accept-Encoding: identity" in wire.sent
        for name in (b"authorization", b"cookie", b"referer", b"segredo", b"proxy"):
            assert name not in wire.sent.lower()


def test_numeric_connection_reuses_only_hostname_for_tls(monkeypatch):
    seen = []

    class Raw(_Wire):
        def setblocking(self, mode):
            assert mode is False

        def connect_ex(self, target):
            seen.append(target)
            return errno.EINPROGRESS

        def getsockopt(self, *args):
            return 0

        def getpeername(self):
            return seen[-1]

    def wrap(context, raw, *, server_hostname, do_handshake_on_connect, suppress_ragged_eofs):
        assert not suppress_ragged_eofs
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        assert context.keylog_filename is None and context.minimum_version >= ssl.TLSVersion.TLSv1_2
        assert server_hostname == "api.example.org" and not do_handshake_on_connect
        return _Wire(_packet(b"{}", b"application/json"))

    monkeypatch.setattr(http.socket, "socket", lambda *a: Raw(b""))
    monkeypatch.setattr(http.select, "select", lambda *a: ([], [True], []))
    monkeypatch.setattr(http.ssl.SSLContext, "wrap_socket", wrap)
    assert _api().body == b"{}"
    assert seen == [(IP, 443)]


def test_valid_api_vendor_json_chunked(gate):
    calls, wires = gate(
        b"HTTP/1.1 103 Early Hints\r\nLink: </asset>\r\n\r\n"
        b"HTTP/1.1 200 OK\r\nContent-Type: application/vnd.crossref-api-message+json\r\n"
        b"Transfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n"
    )
    result = _api()
    assert len(calls) == 1 and result.body == b"{}" and result.url == API
    assert wires[0].sent.startswith(b"GET /api/v3/noticias/?busca=chuva&qtd=2 HTTP/1.1")


@pytest.mark.parametrize("packet", [
    _packet(status=b"301 Moved Permanently", extra=b"Location: https://mock.invalid/path\r\n"),
    _packet(status=b"307 Redirect"), _packet(status=b"429 Slow down"), _packet(status=b"503 Error"),
    _packet(mime=b"application/octet-stream"), _packet(mime=b"text/html; charset=utf-7"),
    _packet(extra=b"Content-Encoding: gzip\r\n"), _packet(extra=b"Content-Type: application/xml\r\n"),
    _packet(extra=b"Content-Range: bytes 0-1/10\r\n"), _packet(extra=b"Transfer-Encoding: chunked\r\n"),
    _packet(body=b""), _packet(body=b"1234")[:-2],
    b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 2097153\r\n\r\n",
    b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n" + b"x" * (http._MAX_BODY + 1),
    b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nBig: " + b"x" * 70000 + b"\r\n\r\nok",
])
def test_bad_or_oversized_responses_fail_closed(gate, packet):
    calls, wires = gate(packet)
    with pytest.raises(http.PublicError) as error:
        _api()
    assert len(calls) == 1 and wires[0].closed
    assert "mock" not in str(error.value) and "example" not in str(error.value)


@pytest.mark.parametrize("status", [b"404 Not Found", b"410 Gone"])
def test_valid_pdf_at_maximum_size_when_robots_absent(gate, status):
    raw = b"%PDF-" + b"x" * (http._MAX_BODY - 5)
    gate(_packet(status=status), _packet(raw, b"application/pdf"))
    assert _article(PAGE + ".pdf").body == raw


@pytest.mark.parametrize("first", [
    _packet(status=b"401 Unauthorized"), _packet(status=b"403 Forbidden"), _packet(status=b"429 Rate"),
    _packet(status=b"500 Error"), _packet(status=b"302 Redirect"), _packet(b"<html>", b"text/html"),
    _packet(b"\xff", b"text/plain"), _packet(b"x" * (http._MAX_ROBOTS + 1), b"text/plain"),
    _packet(b"User-agent: *\nDisallow: /", b"text/plain"),
    _packet(b"User-agent: Moki\nDisallow: /rep*gua$", b"text/plain"),
    _packet(b"User-agent: *\nDisallow: /reportagens/%61gua", b"text/plain"),
    _packet(b"User-agent: *\nCrawl-delay: 90", b"text/plain"),
])
def test_no_article_if_robots_inconclusive_or_disallow(gate, first):
    calls, wires = gate(first)
    with pytest.raises(http.PublicError):
        _article()
    assert len(calls) == 1 and wires[0].closed


def test_robots_groups_merge_and_longest_wins(gate):
    rules = b"""
    User-agent: *
    Disallow: /
    User-agent: Other
    User-agent: MOKI
    Disallow: /reportagens/
    User-agent: moki
    Allow: /reportagens/agua$ # publicacao autorizada
    Disallow: /reportagens/agua$
    """
    gate(_packet(rules, b"text/plain"), _packet())
    assert _article().body == b"ok"


@pytest.mark.parametrize("second", [
    _packet(status=b"308 Permanent"), _packet(mime=b"application/json"), _packet(mime=b"application/pdf"),
    _packet(extra=b"X-Robots-Tag: noai, noindex\r\n"),
])
def test_article_requires_permitted_format_and_usage(gate, second):
    calls, _ = gate(_packet(b"", b"text/plain"), second)
    with pytest.raises(http.PublicError):
        _article()
    assert len(calls) == 2


def test_redacts_dns_failure(monkeypatch):
    def failure(*args):
        raise OSError("dns: secret.example.org")

    monkeypatch.setattr(http.socket, "getaddrinfo", failure)
    with pytest.raises(http.PublicError) as error:
        _api()
    assert "secret" not in str(error.value) and "dns" not in str(error.value)


def test_dns_cancellation_prevents_late_connection(monkeypatch, gate):
    waiting, done = threading.Event(), threading.Event()

    def pending(*args):
        waiting.set()
        done.wait(1)
        return [_answer()]

    calls, _ = gate()
    monkeypatch.setattr(http.socket, "getaddrinfo", pending)
    try:
        with pytest.raises(http.PublicError, match="interrompida"):
            _api(cancelled=waiting.is_set)
    finally:
        done.set()
    assert not calls


def test_cancellation_while_reading_and_closed_socket(gate):
    _, wires = gate(_packet())
    with pytest.raises(http.PublicError, match="interrompida"):
        _api(cancelled=lambda: bool(wires[0].sent))
    assert wires[0].closed


def test_total_deadline_covers_both_requests(monkeypatch, gate):
    start = time.monotonic()
    tick = [start]
    calls, wires = gate(_packet(b"", b"text/plain"), _packet())
    monkeypatch.setattr(http.time, "monotonic", lambda: tick[0])

    def advance():
        if wires[1].sent:
            tick[0] = start + 31
        elif wires[0].sent:
            tick[0] = start + 29
        return False

    with pytest.raises(http.PublicError, match="prazo"):
        _article(cancelled=advance)
    assert len(calls) == 2 and all(wire.closed for wire in wires)


@pytest.mark.parametrize("scope", [None, frozenset(), "api.example.org", frozenset({"example.org"})])
def test_no_api_without_fixed_exact_host(gate, scope):
    calls, _ = gate()
    with pytest.raises(http.PublicError):
        http.fetch_api(API, hosts=scope, cancelled=lambda: False)
    assert not calls


def test_api_deadline_stops_slow_tls_exchange(monkeypatch, gate):
    tick = [0.0]
    calls, wires = gate(_packet())
    monkeypatch.setattr(http.time, "monotonic", lambda: tick[0])

    def pending(*args):
        raise ssl.SSLWantReadError()

    def poll(*args):
        tick[0] += 1
        return [], [], []

    monkeypatch.setattr(wires[0], "recv", pending)
    monkeypatch.setattr(http.select, "select", poll)
    with pytest.raises(http.PublicError, match="prazo"):
        _api()
    assert len(calls) == 1 and wires[0].closed and tick[0] == 15


def test_robots_delay_honored_inside_deadline(monkeypatch, gate):
    tick = [0.0]
    gate(_packet(b"User-agent: *\nCrawl-delay: 2\n", b"text/plain"), _packet())
    monkeypatch.setattr(http.time, "monotonic", lambda: tick[0])
    monkeypatch.setattr(http.time, "sleep", lambda delay: tick.__setitem__(0, tick[0] + delay))
    assert _article().body == b"ok" and tick[0] == 2


def test_cancellation_error_never_discloses_details(gate):
    def broken():
        raise RuntimeError("segredo-sintetico")

    calls, _ = gate()
    with pytest.raises(http.PublicError, match="interrompida") as error:
        _article(cancelled=broken)
    assert not calls and "segredo" not in str(error.value)


# V3 · feeds oficiais, ativos próprios e limites das APIs de inteligência.
@pytest.mark.parametrize("url", [
    "https://filestore.fortinet.com/fortiguard/rss/ir.xml",
    "https://www.exemplo.com.br/avisos/feed.atom",
    "https://exemplo.org/rss",
])
def test_feed_url_accepts_public_https_feeds(url):
    assert http.feed_url(url).startswith("https://")


@pytest.mark.parametrize("url", [
    "http://exemplo.org/feed.xml", "https://127.0.0.1/feed.xml", "https://usuario:senha@exemplo.org/feed.xml",
    "https://exemplo.org/../etc/feed.xml", "https://exemplo.local/feed.xml", "https://exemplo.org:8443/feed.xml",
])
def test_feed_url_rejects_unsafe_targets(url):
    with pytest.raises(http.PublicError):
        http.feed_url(url)


@pytest.mark.parametrize("name,expected", [("Exemplo.com.BR.", "exemplo.com.br"), ("www.exemplo.org", "www.exemplo.org")])
def test_asset_host_normalizes_domains(name, expected):
    assert http.asset_host(name) == expected


@pytest.mark.parametrize("name", ["localhost", "10.0.0.1", "exemplo.org/caminho", "exemplo.org:443", "a.b", "x" * 260, 7])
def test_asset_host_rejects_non_domains(name):
    with pytest.raises(http.PublicError):
        http.asset_host(name)


@pytest.mark.parametrize("kwargs", [
    dict(hosts={"api.exemplo.org"}), dict(hosts=frozenset()), dict(hosts=frozenset({"a.org"}), limit=9 * 1024 * 1024),
    dict(hosts=frozenset({"a.org"}), seconds=60), dict(hosts=frozenset({"a.org"}), fields={"url"}),
])
def test_fetch_api_rejects_out_of_contract_arguments(kwargs):
    with pytest.raises(http.PublicError):
        http.fetch_api("https://a.org/x", cancelled=lambda: False, **kwargs)
