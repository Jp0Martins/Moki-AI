"""Sessões efêmeras com ingresso de uso único, restritas ao loopback."""

import os
import secrets
import threading
import time

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

from .db import Problem, sha

from .isolation import CONTAINER

COOKIE = "moki_container_v2" if CONTAINER else "moki_v1"
PREFIX = "/moki/api"
ADDRESS = "127.0.0.1:8766" if CONTAINER else "127.0.0.1:8765"
MAX_UPLOAD = 4 * 1024 * 1024


def ticket(path):
    token = secrets.token_urlsafe(32)
    tmp = path.parent / ("login-" + secrets.token_hex(10))
    tmp.write_text(sha(token.encode()))
    tmp.chmod(0o600)
    os.replace(tmp, path.parent / "login")
    return token


class Sessions:
    def __init__(self, path):
        self.file = path.parent / "login"
        self.sessions = {}
        self.lock = threading.Lock()

    def exchange(self, token):
        with self.lock:
            try:
                valid = (
                    0 <= time.time() - self.file.stat().st_mtime <= 90
                    and secrets.compare_digest(self.file.read_text(), sha(token.encode()))
                )
            except FileNotFoundError:
                valid = False
            if not valid:
                raise Problem(401, "Acesso expirado. Reabra pelo script iniciar.sh.")
            self.file.unlink()
            value = secrets.token_urlsafe(32)
            if len(self.sessions) >= 12:
                del self.sessions[next(iter(self.sessions))]
            self.sessions[sha(value.encode())] = time.monotonic() + 12 * 3600
            return value

    def valid(self, value):
        return self.sessions.get(sha(value.encode()), 0) > time.monotonic()

    def logout(self, value):
        self.sessions.pop(sha(value.encode()), None)


class Guard:
    def __init__(self, app, access, address):
        self.app, self.access, self.address = app, access, address

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        h = Headers(scope=scope)
        path = scope["path"]

        async def secured(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(
                    {
                        "Cache-Control": "no-store",
                        "Referrer-Policy": "no-referrer",
                        "Cross-Origin-Resource-Policy": "same-origin",
                        "X-Content-Type-Options": "nosniff",
                        "X-Frame-Options": "DENY",
                        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; manifest-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
                    }
                )
            await send(message)

        async def deny(status, detail):
            return await JSONResponse({"detail": detail}, status)(scope, receive, secured)

        if (
            h.getlist("host") != [self.address]
            or h.get("sec-fetch-site") == "cross-site"
            and path.startswith(PREFIX)
        ):
            return await deny(403, "Origem não autorizada.")
        if path.startswith(PREFIX) and path != PREFIX + "/session":
            if not self.access.valid(Request(scope).cookies.get(COOKIE, "")):
                return await deny(401, "Abra pelo script local.")
        if scope["method"] not in ("GET", "HEAD"):
            if h.getlist("origin") != ["http://" + self.address] or h.get("x-moki") != "1":
                return await deny(403, "Origem inválida.")
            is_upload = path.endswith("/documents")
            length = h.get("content-length", "0" if scope["method"] == "DELETE" else "")
            if (
                h.get("transfer-encoding")
                or not length.isascii()
                or not length.isdigit()
                or len(length) > 10
            ):
                return await deny(411, "Tamanho do pedido obrigatório.")
            if int(length) > (MAX_UPLOAD + 16384 if is_upload else 48000):
                return await deny(413, "Pedido acima do limite.")
            if int(length) and h.get("content-type", "").split(";")[0] != (
                "multipart/form-data" if is_upload else "application/json"
            ):
                return await deny(415, "Tipo de conteúdo inválido.")
        await self.app(scope, receive, secured)
