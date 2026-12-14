"""Única fonte B. URL fixa, nenhuma entrada do modelo, sem cookies, redirects ou chaves."""

import os
import time

import httpx

from .db import Problem, audit, enabled, project, transaction
from .isolation import extract
from .knowledge import add_file

URL = "https://www.nasa.gov/news-release/feed/"
NAME = "nasa-news.rss"


def download():
    if os.environ.get("MOKI_BLOCK_PUBLIC") == "1":
        raise Problem(403, "O ambiente de teste não faz consultas externas.")
    start = time.monotonic()
    try:
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=8) as client:
            with client.stream(
                "GET",
                URL,
                headers={
                    "Accept-Encoding": "identity",
                    "Accept": "application/rss+xml, application/xml, text/xml",
                    "User-Agent": "Moki/1.0 (manual RSS reader)",
                },
            ) as r:
                if (
                    r.status_code != 200
                    or r.headers.get("content-encoding", "identity") != "identity"
                ):
                    raise Problem(
                        502,
                        "A NASA não entregou o feed. Importe um RSS salvo ou tente mais tarde.",
                    )
                if r.headers.get("content-type", "").split(";")[0] not in (
                    "application/rss+xml",
                    "text/xml",
                    "application/xml",
                ):
                    raise Problem(502, "A fonte pública não retornou RSS.")
                content = bytearray()
                for chunk in r.iter_raw(65536):
                    if (
                        len(content) + len(chunk) > 2 * 1024 * 1024
                        or time.monotonic() - start > 20
                    ):
                        raise Problem(502, "A fonte excedeu os limites de consulta.")
                    content.extend(chunk)
                return bytes(content)
    except httpx.HTTPError:
        raise Problem(
            502,
            "Fonte temporariamente indisponível. Não houve nova tentativa automática.",
        ) from None


def collect(path, pid):
    with transaction(path, True) as db:
        epoch = enabled(db)
        project(db, pid, True)
        last = db.execute("SELECT last FROM sources WHERE name='nasa'").fetchone()
        if last and time.time() - last[0] < 900:
            raise Problem(429, "Aguarde 15 minutos entre consultas à NASA neste Mac.")
        db.execute("INSERT OR REPLACE INTO sources VALUES('nasa',?)", (time.time(),))
        audit(db, pid, "Consulta autorizada", "NASA News Releases · RSS")
    try:
        data = download()
        text = extract(NAME, data)
        with transaction(path, True) as db:
            if enabled(db) != epoch:
                raise Problem(409, "Importação interrompida.")
            project(db, pid, True)
            return {"id": add_file(db, pid, NAME, data, text, URL)}
    except Problem as e:
        with transaction(path, True) as db:
            audit(db, pid, "Consulta NASA sem importação", e.detail)
        raise
