"""Leitura pontual de conteúdo público. Sem sessão, proxy, redirecionamentos ou repetição."""

from __future__ import annotations

import errno
import ipaddress
import queue
import re
import select
import socket
import ssl
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qsl, quote, unquote, urlsplit

import certifi
import h11

from .capabilities.policy import reject_credentials


class PublicError(Exception):
    """Erro com texto fixo para apresentação, sem reproduzir dados da rede."""


@dataclass(frozen=True, slots=True)
class Response:
    url: str
    body: bytes
    mime: str
    charset: str = "utf-8"
    headers: tuple = ()
    status: int = 200


_INVALID = "Use o endereço HTTPS final de um documento público, sem login ou dados sensíveis."
_UNAVAILABLE = "Não foi possível concluir a leitura pública com segurança."
_ROBOTS = "As regras de leitura automática da fonte não permitem confirmar o acesso."
_TOO_BIG = "O conteúdo ultrapassa o limite permitido para leitura."
_KIND = "A fonte não entregou um documento em formato aceito."
_CANCELLED = "Leitura pública interrompida."
_TIMEOUT = "A fonte não respondeu dentro do prazo de leitura."
RATE_LIMITED = "A fonte pediu para reduzir a frequência de consultas. Nova tentativa na próxima rodada."
_MAX_BODY = 2 * 1024 * 1024
_MAX_ROBOTS = 512 * 1024
_MAX_HEADERS = 32 * 1024
_ACTIVE = threading.BoundedSemaphore(4)
_DNS = threading.BoundedSemaphore(4)
_MAX_API_BODY = 8 * 1024 * 1024
_AGENT = "Moki/3.0 (public research reader)"
_ACCEPT = {
    "api": "application/json, application/rss+xml, application/atom+xml, application/xml, text/xml, text/html, application/xhtml+xml",
    "article": "text/html, application/xhtml+xml, application/pdf",
    "feed": "application/rss+xml, application/atom+xml, application/xml, text/xml",
    "asset": "text/html, application/xhtml+xml",
    "robots": "text/plain",
}
# Somente cabeçalhos declarativos do próprio site verificado. Cookies nunca são lidos.
_ASSET_HEADERS = frozenset({
    b"strict-transport-security", b"content-security-policy", b"x-content-type-options",
    b"x-frame-options", b"referrer-policy", b"permissions-policy", b"server", b"x-powered-by",
    b"cross-origin-opener-policy", b"location",
})
_INTERNAL = frozenset("""
    local localdomain localhost lan home internal intranet corp private arpa onion test
    invalid localnet metadata instance-data kubernetes privatelink docker homeassistant
""".split())
_DENY_DOMAINS = (
    "martinshome.tech", "nip.io", "sslip.io", "localtest.me", "lvh.me",
    "ngrok.io", "ngrok.app", "trycloudflare.com", "localhost.run",
)
# As APIs têm destinos e rotas definidos no adaptador. Endereços digitados pelo
# proprietário são restritos a documentos, sem áreas de conta ou de operação.
_OPERATIONS = frozenset("""
    admin administrator adminer painel dashboard account accounts conta entrar sair
    auth authenticate authentication oauth oauth2 sso sign-in sign-out sign-up signin
    signout signup login log-in logout log-out cadastro register session sessions
    token access-token password senha reset forgot-password confirmar confirm verify
    cart checkout comprar payment unsubscribe subscribe optout opt-out activate
    action actions create modify edit salvar save delete remove update enviar send
    upload export import redirect callback webhook hooks proxy fetch url preview
    profile perfil profiles user users usuario usuarios me private pessoal settings
    metadata credentials secret secrets config configuration console terminal shell
    phpmyadmin phpinfo wp-admin wp-login wp-json xmlrpc api rest graphql grpc
    debug health healthz healthcheck ready readyz metrics stats trace logs status server-status
    actuator swagger swagger-ui openapi cgi-bin git ssh well-known robots sitemap
    security whois rdap dns ping scan probe lookup ipinfo ip getip localhost
    account-settings logout-all revoke verify-email change-password reset-password
    account-recovery confirm-email optin opt-in invite invitation unsubscribe-now
    phpinfo wp-activate wp-signup wp-cron oauth2 authorize authorization connect
    authorized_keys env passwd databases shutdown reboot restart management
""".split())
_SENSITIVE = re.compile(
    r"(?:^|[._-])(?:auth|authorization|oauth|cookie|session|sessionid|pwd|pass|password|senha|"
    r"secret|token|access_token|api[-_]?key|key|signature|sig|credential|bearer|jwt|email|"
    r"callback|webhook|redirect|url|uri|proxy|host|user|username|cpf)(?:$|[._-])", re.I
)
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_BAD_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")
_OPAQUE = re.compile(r"(?:[0-9a-f]{32,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|\d{11,})", re.I)


def _host(name: str) -> bool:
    labels = name.split(".")
    return (
        len(name) <= 253 and len(labels) >= 2
        and bool(re.fullmatch(r"[a-z]{2,63}", labels[-1]))
        and all(_LABEL.fullmatch(s) and not s.startswith("xn--") for s in labels)
        and not _INTERNAL.intersection(labels)
        and not any(name == d or name.endswith("." + d) for d in _DENY_DOMAINS)
    )


def _path(raw: str, article: bool, feed: bool = False) -> str:
    if not raw.startswith("/") or "//" in raw or re.search(r"%2f", raw, re.I):
        raise PublicError(_INVALID)
    path = unicodedata.normalize("NFC", unquote(raw, errors="strict"))
    if not re.fullmatch(r"[\w./~() -]+", path) or unicodedata.normalize("NFKC", path) != path:
        raise PublicError(_INVALID)
    reject_credentials(path)
    parts = path.strip("/").split("/")
    for part in parts:
        if (not part or part.startswith((".", "~", " ")) or part.endswith((".", " "))
                or _OPAQUE.fullmatch(part) or _SENSITIVE.fullmatch(part)):
            raise PublicError(_INVALID)
    if article:
        for part in parts:
            stem = part.split(".", 1)[0].casefold()
            if (stem in _OPERATIONS or re.fullmatch(r"(?:api|rest|oauth|wp-admin)[-_]?\d+", stem)
                    or _SENSITIVE.search(stem)):
                raise PublicError(_INVALID)
        _, dot, ext = parts[-1].rpartition(".")
        allowed = {"xml", "rss", "atom"} if feed else {"html", "htm", "shtml", "xhtml", "ghtml", "pdf"}
        if dot and ext.lower() not in allowed:
            raise PublicError(_INVALID)
        if not any(c.isalpha() for c in path):
            raise PublicError(_INVALID)
    return quote(path, safe="/-_.~()")


def _api_query(raw: str, fields: frozenset[str] = frozenset()) -> str:
    if not raw:
        return ""
    if not re.fullmatch(r"[a-zA-Z0-9._~%&=+,-]+", raw):
        raise PublicError(_INVALID)
    pairs = parse_qsl(raw, strict_parsing=True, keep_blank_values=True, errors="strict", max_num_fields=24)
    seen = set()
    for name, value in pairs:
        field = name.casefold()
        if (not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9._-]{0,39}", name)
                or (_SENSITIVE.search(name) and name not in fields) or field in seen
                or not value.isprintable()
                or any(c in value for c in "@\\%#?") or "://" in value):
            raise PublicError(_INVALID)
        reject_credentials(value)
        seen.add(field)
    return "?" + raw


def _normalize(url: str, hosts: frozenset[str] | None, fields: frozenset[str] = frozenset(),
               feed: bool = False) -> str:
    try:
        if (not isinstance(url, str) or len(url) > 2048 or not url.isprintable()
                or any(c in url for c in " #\\@") or _BAD_ESCAPE.search(url)):
            raise PublicError(_INVALID)
        if hosts is None and "?" in url:
            raise PublicError(_INVALID)
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or not parsed.netloc.isascii()
                or parsed.netloc.lower() not in (host, host + ":443") or not _host(host)):
            raise PublicError(_INVALID)
        reject_credentials(host)
        if hosts is None:
            if _OPERATIONS.intersection(host.split(".")[:-1]):
                raise PublicError(_INVALID)
        elif host not in hosts:
            raise PublicError(_INVALID)
        result = ("https://" + host + _path(parsed.path, hosts is None, feed)
                  + _api_query(parsed.query, fields))
        if len(result) > 2048:
            raise PublicError(_INVALID)
        return result
    except ValueError:
        raise PublicError(_INVALID) from None


def article_url(url: str) -> str:
    """Prévia local. Não consulta o resolvedor nem estabelece conexão."""
    return _normalize(url, None)


def feed_url(url: str) -> str:
    """Feed RSS ou Atom indicado pelo proprietário. Mesmas regras do leitor de páginas."""
    return _normalize(url, None, feed=True)


def asset_host(name: str) -> str:
    """Nome de domínio sem esquema, caminho ou porta, para ativos declarados."""
    if not isinstance(name, str) or not 4 <= len(name) <= 253:
        raise PublicError(_INVALID)
    host = name.strip().lower().rstrip(".")
    if not _host(host) or _OPERATIONS.intersection(host.split(".")[:-1]):
        raise PublicError(_INVALID)
    reject_credentials(host)
    return host


@dataclass(frozen=True, slots=True)
class _Deadline:
    end: float
    cancelled: Callable[[], bool]

    def check(self) -> float:
        try:
            stop = bool(self.cancelled())
        except Exception:
            raise PublicError(_CANCELLED) from None
        if stop:
            raise PublicError(_CANCELLED)
        left = self.end - time.monotonic()
        if left <= 0:
            raise PublicError(_TIMEOUT)
        return min(0.1, left)


def _public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value)
    if (not ip.is_global or ip.is_reserved or ip.is_multicast or ip.is_loopback
            or ip.is_link_local or ip.is_unspecified or "%" in value):
        return False
    if ip.version == 4:
        return (value != "168.63.129.16" and ip not in ipaddress.ip_network("192.0.0.0/24")
                and ip not in ipaddress.ip_network("192.88.99.0/24"))
    # Só unicast global, sem mapeamentos IPv4, túneis ou prefixos de documentação.
    return (ip in ipaddress.ip_network("2000::/3") and ip.sixtofour is None
            and ip not in ipaddress.ip_network("2001::/23")
            and ip not in ipaddress.ip_network("3fff::/20"))


def _resolve(host: str, deadline: _Deadline) -> tuple[int, str]:
    """getaddrinfo não oferece cancelamento. O trabalho tardio nunca abre sockets HTTP."""
    result = queue.SimpleQueue()

    def lookup():
        try:
            records = socket.getaddrinfo(
                host + ".", 443, socket.AF_UNSPEC, socket.SOCK_STREAM, socket.IPPROTO_TCP
            )
        except Exception:
            records = []
        finally:
            _DNS.release()
        result.put(records)

    deadline.check()
    if not _DNS.acquire(blocking=False):
        raise PublicError(_UNAVAILABLE)
    try:
        threading.Thread(target=lookup, daemon=True, name="moki-public-dns").start()
    except Exception:
        _DNS.release()
        raise PublicError(_UNAVAILABLE) from None
    while True:
        try:
            records = result.get(timeout=deadline.check())
            break
        except queue.Empty:
            continue
    deadline.check()
    if not records or len(records) > 64:
        raise PublicError(_UNAVAILABLE)
    addresses = []
    for family, kind, protocol, _, addr in records:
        if (family not in (socket.AF_INET, socket.AF_INET6) or kind != socket.SOCK_STREAM
                or protocol not in (0, socket.IPPROTO_TCP) or addr[1] != 443
                or any(addr[2:]) or not _public_ip(addr[0])
                or (family == socket.AF_INET) != (ipaddress.ip_address(addr[0]).version == 4)):
            raise PublicError(_UNAVAILABLE)
        addresses.append((family, addr[0]))
    # Uma única tentativa, dando preferência a IPv4 em redes de pilha dupla.
    return min(addresses, key=lambda pair: pair[0] != socket.AF_INET)


def _ready(sock, write: bool, deadline: _Deadline) -> None:
    while True:
        reads, writes, _ = select.select(
            [] if write else [sock], [sock] if write else [], [], deadline.check()
        )
        if reads or writes:
            return


def _tls_call(sock, deadline: _Deadline, operation, *args):
    while True:
        deadline.check()
        try:
            return operation(*args)
        except ssl.SSLWantReadError:
            _ready(sock, False, deadline)
        except ssl.SSLWantWriteError:
            _ready(sock, True, deadline)


def _connect(host: str, pin: tuple[int, str], deadline: _Deadline) -> ssl.SSLSocket:
    family, ip = pin
    # Não ler SSLKEYLOGFILE, certificados de cliente ou proxies do ambiente.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cafile=certifi.where())
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.set_alpn_protocols(["http/1.1"])
    deadline.check()
    with socket.socket(family, socket.SOCK_STREAM, socket.IPPROTO_TCP) as raw:
        raw.setblocking(False)
        code = raw.connect_ex((ip, 443))
        if code in (errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY):
            _ready(raw, True, deadline)
            code = raw.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if code or raw.getpeername()[:2] != (ip, 443):
            raise PublicError(_UNAVAILABLE)
        return context.wrap_socket(
            raw, server_hostname=host, do_handshake_on_connect=False, suppress_ragged_eofs=False
        )


def _description(event: h11.Response, purpose: str, limit: int) -> tuple[str, str]:
    headers = {}
    for key, value in event.headers:
        if key == b"x-robots-tag" and purpose == "article" and re.search(
            rb"\b(noai|none|noindex|nosnippet|noarchive|max-snippet(?!\s*:\s*-1(?:\s*[,;]|\s*$)))\b", value, re.I
        ):
            raise PublicError(_ROBOTS)
        if key in headers and key in (b"content-type", b"content-encoding", b"content-length"):
            raise PublicError(_KIND)
        headers[key] = value
    if (headers.get(b"content-encoding", b"identity").lower() != b"identity"
            or b"content-range" in headers
            or (b"transfer-encoding" in headers and b"content-length" in headers)):
        raise PublicError(_KIND)
    if int(headers.get(b"content-length", b"0")) > limit:
        raise PublicError(_TOO_BIG)
    content_type = headers.get(b"content-type", b"").decode("ascii").lower()
    mime, *params = [x.strip() for x in content_type.split(";")]
    if mime not in _ACCEPT[purpose].split(", ") and not (
        purpose == "api" and re.fullmatch(r"application/[\w.+-]+\+json", mime)
    ):
        raise PublicError(_KIND)
    encodings = [p.partition("=")[2].strip(' "') for p in params if p.partition("=")[0].strip() == "charset"]
    charset = encodings[0] if encodings else "utf-8"
    if len(encodings) > 1 or charset not in {"utf-8", "utf8", "iso-8859-1", "windows-1252", "us-ascii"}:
        raise PublicError(_KIND)
    if purpose == "robots" and charset not in {"utf-8", "utf8", "us-ascii"}:
        raise PublicError(_ROBOTS)
    return mime, charset


def _request(url: str, purpose: str, pin: tuple[int, str], deadline: _Deadline,
             limit: int | None = None) -> Response:
    parsed = urlsplit(url)
    host = parsed.hostname
    target = parsed.path + ("?" + parsed.query if parsed.query else "")
    limit = _MAX_ROBOTS if purpose == "robots" else (limit or _MAX_BODY)
    stream = h11.Connection(h11.CLIENT, max_incomplete_event_size=_MAX_HEADERS)
    headers = [
        ("Host", host), ("User-Agent", _AGENT), ("Accept", _ACCEPT[purpose]),
        ("Accept-Encoding", "identity"), ("Connection", "close"),
    ]
    packet = stream.send(h11.Request(method="GET", target=target, headers=headers))
    packet += stream.send(h11.EndOfMessage())
    with _connect(host, pin, deadline) as conn:
        _tls_call(conn, deadline, conn.do_handshake)
        while packet:
            sent = _tls_call(conn, deadline, conn.send, packet)
            if sent <= 0:
                raise PublicError(_UNAVAILABLE)
            packet = packet[sent:]
        body = bytearray()
        mime = charset = ""
        wire = 0
        while True:
            deadline.check()
            event = stream.next_event()
            if event is h11.NEED_DATA:
                chunk = _tls_call(conn, deadline, conn.recv, 16384)
                wire += len(chunk)
                if wire > limit + 128 * 1024 or (not mime and wire > _MAX_HEADERS + 16384):
                    raise PublicError(_TOO_BIG)
                stream.receive_data(chunk)
            elif isinstance(event, h11.InformationalResponse) and event.status_code in (100, 102, 103):
                continue  # Não segue links antecipados.
            elif isinstance(event, h11.Response):
                if purpose == "robots" and event.status_code in (404, 410):
                    return Response(url, b"", "text/plain")
                if purpose == "asset":
                    kept = tuple(
                        (k.decode("ascii").lower(), v.decode("latin-1")[:600])
                        for k, v in event.headers if k.lower() in _ASSET_HEADERS
                    )
                    if 300 <= event.status_code < 400 or event.status_code >= 400:
                        return Response(url, b"", "", headers=kept, status=event.status_code)
                    mime, charset = _description(event, purpose, limit)
                    return Response(url, b"", mime, charset, kept, event.status_code)
                if 300 <= event.status_code < 400:
                    raise PublicError("A fonte redirecionou a leitura. Use o endereço público final.")
                if event.status_code in (429, 503) and purpose == "api":
                    raise PublicError(RATE_LIMITED)
                if event.status_code != 200:
                    raise PublicError(_ROBOTS if purpose == "robots" else _UNAVAILABLE)
                mime, charset = _description(event, purpose, limit)
            elif isinstance(event, h11.Data):
                if len(body) + len(event.data) > limit:
                    raise PublicError(_TOO_BIG)
                body.extend(event.data)
            elif isinstance(event, h11.EndOfMessage):
                if event.headers or (not body and purpose != "robots"):
                    raise PublicError(_KIND)
                if mime == "application/pdf" and not body.startswith(b"%PDF-"):
                    raise PublicError(_KIND)
                return Response(url, bytes(body), mime, charset)
            else:
                raise PublicError(_UNAVAILABLE)


def _fetch(url: str, hosts: frozenset[str] | None, cancelled: Callable[[], bool],
           limit: int | None = None, fields: frozenset[str] = frozenset(),
           purpose: str | None = None, seconds: float | None = None) -> Response:
    purpose = purpose or ("article" if hosts is None else "api")
    deadline = _Deadline(time.monotonic() + (seconds or (30 if hosts is None else 15)), cancelled)
    if not _ACTIVE.acquire(blocking=False):
        raise PublicError("Há outras leituras em andamento. Tente novamente em instantes.")
    try:
        deadline.check()
        if purpose == "asset":
            url = "https://" + asset_host(urlsplit(url).hostname or "") + "/"
        else:
            url = _normalize(url, hosts, fields, feed=purpose == "feed")
        parsed = urlsplit(url)
        pin = _resolve(parsed.hostname, deadline)
        if hosts is None:
            rules = _request("https://" + parsed.hostname + "/robots.txt", "robots", pin, deadline)
            _check_robots(rules.body, parsed.path, deadline)
        deadline.check()
        response = _request(url, purpose, pin, deadline, limit)
        deadline.check()
        return response
    except PublicError:
        raise
    except Exception:
        raise PublicError(_UNAVAILABLE) from None
    finally:
        _ACTIVE.release()


def fetch_api(url: str, *, hosts: frozenset[str], cancelled: Callable[[], bool],
              limit: int | None = None, fields: frozenset[str] = frozenset(),
              seconds: float | None = None) -> Response:
    """O adaptador autorizado fornece os nomes exatos. Nunca aceitar a lista do usuário.

    `fields` libera nomes de parâmetro fixos do adaptador que coincidem com termos sensíveis,
    como `url` na API de disponibilidade do Internet Archive. Os valores continuam conferidos.
    """
    if (not isinstance(hosts, frozenset) or not hosts or not isinstance(fields, frozenset)
            or (limit is not None and not 0 < limit <= _MAX_API_BODY)
            or (seconds is not None and not 0 < seconds <= 45)):
        raise PublicError(_INVALID)
    return _fetch(url, hosts, cancelled, limit, fields, seconds=seconds)


def fetch_feed(url: str, *, cancelled: Callable[[], bool]) -> Response:
    """Feed público indicado pelo proprietário, com robots.txt e sem redirecionamentos."""
    return _fetch(url, None, cancelled, purpose="feed")


def fetch_asset(host: str, *, cancelled: Callable[[], bool]) -> Response:
    """Somente a página inicial de um domínio próprio verificado. Retorna cabeçalhos selecionados."""
    return _fetch("https://" + asset_host(host) + "/", None, cancelled, purpose="asset")


def _robot_octets(value: str) -> str:
    """Compara por octetos. Só desfaz escapes ASCII não reservados."""
    def normalize(match: re.Match) -> str:
        char = chr(int(match[0][1:], 16))
        return char if re.fullmatch(r"[a-zA-Z0-9._~-]", char) else match[0].upper()

    return re.sub(r"%[0-9a-fA-F]{2}", normalize, quote(value, safe="/%*"))


def _matches(pattern: str, path: str) -> bool:
    # Apenas * e $ final têm significado especial. Nenhuma regex fornecida pela fonte.
    exact = pattern.endswith("$")
    parts = pattern.removesuffix("$").split("*")
    if len(parts) == 1:
        return path == parts[0] if exact else path.startswith(parts[0])
    if not path.startswith(parts[0]) or (exact and not path.endswith(parts[-1])):
        return False
    start = len(parts[0])
    end = len(path) - (len(parts[-1]) if exact else 0)
    if start > end:
        return False
    for part in (parts[1:-1] if exact else parts[1:]):
        pos = path.find(part, start, end)
        if pos < 0:
            return False
        start = pos + len(part)
    return True


def _check_robots(data: bytes, target: str, deadline: _Deadline) -> None:
    """Reúne grupos Moki ou, na ausência deles, grupos * e a regra mais específica."""
    try:
        lines = data.decode("utf-8-sig").splitlines()
    except UnicodeError:
        raise PublicError(_ROBOTS) from None
    path = _robot_octets(target)
    matches = {"*": (-1, True), "moki": (-1, True)}
    delays = {"*": 0.0, "moki": 0.0}
    selected = "*"
    active = set()
    in_rules = False
    for i, line in enumerate(lines):
        if i % 128 == 0:
            deadline.check()
        line = line.partition("#")[0].strip()
        if not line:
            continue
        key, sep, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if not sep or line.startswith("<") or "\x00" in line:
            raise PublicError(_ROBOTS)
        if key == "user-agent":
            if in_rules:
                active.clear()
                in_rules = False
            name = value.lower().partition("/")[0].strip()
            if name in matches:
                active.add(name)
                if name == "moki":
                    selected = name
        elif key in {"allow", "disallow", "crawl-delay", "request-rate"}:
            in_rules = True
            if not value or not active:
                continue
            if key in ("crawl-delay", "request-rate"):
                # Sem janela de requisições compartilhada com outros processos.
                if key == "request-rate" or not re.fullmatch(r"\d{1,4}(?:\.\d{1,6})?", value):
                    raise PublicError(_ROBOTS)
                for name in active:
                    delays[name] = max(delays[name], float(value))
                continue
            if not value.startswith(("/", "*")) or len(value) > 4096:
                raise PublicError(_ROBOTS)
            rule = _robot_octets(value.removesuffix("$")) + ("$" if value.endswith("$") else "")
            if _matches(rule, path):
                for name in active:
                    matches[name] = max(matches[name], (len(rule), key == "allow"))
    if not matches[selected][1]:
        raise PublicError(_ROBOTS)
    wait_until = time.monotonic() + delays[selected]
    if wait_until >= deadline.end:
        raise PublicError(_TIMEOUT)
    while (left := wait_until - time.monotonic()) > 0:
        time.sleep(min(left, deadline.check()))


def fetch_article(url: str, *, cancelled: Callable[[], bool]) -> Response:
    """Somente o endereço informado explicitamente e seu arquivo de regras."""
    return _fetch(url, None, cancelled)
