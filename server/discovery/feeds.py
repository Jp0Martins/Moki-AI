"""Fontes públicas de índices, notícias e páginas preservadas. Sem destinos dinâmicos."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from html import unescape
import json
import re
from urllib.parse import urlencode, urlsplit

from ..isolation import parse
from ..open_sources import _object, _invalid_number, validate_terms
from ..public_http import PublicError, article_url, fetch_api, fetch_article

METRICS_URL = (
    "https://servicodados.ibge.gov.br/api/v3/agregados/7060/periodos/-3/variaveis/63?"
    + urlencode({"localidades": "N1[all]"})
)
SOURCES = {
    "sidra": {
        "name": "IBGE · IPCA mensal",
        "language": "Português",
        "purpose": "Ver a variação mensal do IPCA do Brasil nos três últimos períodos disponíveis.",
        "license": "IBGE · SIDRA, dar crédito à fonte",
        "url": "https://servicodados.ibge.gov.br/api/docs/agregados?versao=3",
        "limitations": "Tabela 7060, variável 63. Consulta nacional fixa, sem enviar os termos. Não é variação anual ou regional.",
    },
    "gdelt": {
        "name": "GDELT · Notícias",
        "language": "Busca em inglês",
        "purpose": "Localizar manchetes recentes em veículos internacionais sobre um tema.",
        "license": "GDELT · direitos dos veículos de origem",
        "url": "https://blog.gdeltproject.org/announcing-the-gdelt-context-2-0-api/",
        "limitations": "Índice das últimas 48 horas, até cinco manchetes. Prefira termos em inglês. Data de observação não é data de publicação.",
    },
    "arquivo": {
        "name": "Arquivo.pt · Histórico",
        "language": "Português",
        "purpose": "Encontrar menções históricas em recortes de páginas preservadas na web portuguesa.",
        "license": "Arquivo.pt · direitos de cada publicação",
        "url": "https://github.com/arquivo/pwa-technologies/wiki/Arquivo.pt-API",
        "limitations": "Até cinco excertos. A data identifica captura. Não usar um recorte histórico como confirmação atual.",
    },
}
ARTICLE = {
    "name": "Leitor de páginas públicas",
    "language": "Vários idiomas",
    "purpose": "Ler o texto de uma página editorial HTTPS ou PDF público indicado pelo proprietário.",
    "license": "Termos do editor da página. Guarde somente recortes de uso autorizado.",
    "url": "https://www.rfc-editor.org/rfc/rfc9309",
    "limitations": "Até dois links explícitos por pesquisa. Respeita robots.txt, limita cada arquivo a 2 MiB, sem login, parâmetros, redirecionamento ou navegação automática.",
}


@dataclass(frozen=True)
class Record:
    title: str
    url: str
    text: str
    published: str = ""
    kind: str = "resumo"


def _get(url, host, cancelled):
    response = fetch_api(url, hosts=frozenset({host}), cancelled=cancelled)
    if (
        response.mime != "application/json"
        or response.url != url
        or len(response.body) > 2 * 1024 * 1024
    ):
        raise PublicError("A fonte não retornou dados estruturados. Tente outro índice.")
    try:
        return json.loads(
            response.body.decode("utf-8-sig"),
            object_pairs_hook=_object,
            parse_constant=_invalid_number,
        )
    except (ValueError, RecursionError):
        raise PublicError(
            "A fonte devolveu uma resposta que não pôde ser interpretada."
        ) from None


def _public_date(raw, fmt):
    try:
        observed = datetime.strptime(raw, fmt)
        return observed.strftime("%d/%m/%Y") if observed.strftime(fmt) == raw else ""
    except (ValueError, TypeError):
        return ""


def _sidra(data):
    # Verificar unidade, série, localidade e categoria antes de rotular os valores.
    if not isinstance(data, list) or len(data) != 1:
        raise ValueError()
    row = data[0]
    (group,) = row["resultados"]
    (classification,) = group["classificacoes"]
    (item,) = group["series"]
    loc = item["localidade"]
    if not (
        row["id"] == "63"
        and row["unidade"] == "%"
        and row["variavel"] == "IPCA - Variação mensal"
        and classification["id"] == "315"
        and classification["categoria"] == {"7169": "Índice geral"}
        and loc["nivel"]["id"] == "N1"
        and loc["id"] == "1"
        and loc["nome"] == "Brasil"
    ):
        raise ValueError()
    periods = item["serie"]
    if not 1 <= len(periods) <= 3:
        raise ValueError()
    lines = []
    for month, raw in sorted(periods.items(), reverse=True):
        if not re.fullmatch(r"20\d{2}(?:0[1-9]|1[0-2])", month) or not re.fullmatch(
            r"-?\d{1,3}(?:\.\d{1,4})?", raw
        ):
            raise ValueError()
        value = str(Decimal(raw)).replace(".", ",")
        lines.append(f"{month[4:]}/{month[:4]} registrou {value}%")
    return [
        Record(
            "IPCA · Variação mensal no Brasil",
            METRICS_URL,
            "IBGE, SIDRA, tabela 7060, variável 63. IPCA, índice geral do Brasil, variação em relação ao mês anterior. "
            + ". ".join(lines)
            + ". Os meses indicam o período de referência, sem representar a data de divulgação.",
            kind="série oficial",
        )
    ]


def _gdelt(data):
    results = []
    seen = set()
    if not isinstance(data["articles"], list):
        raise ValueError()
    for record in data["articles"][:16]:
        if not isinstance(record, dict):
            continue
        url = record.get("url", "")
        title = record.get("title", "")
        if (
            not isinstance(url, str)
            or not url.startswith("https://")
            or not isinstance(title, str)
            or len(title.strip()) < 12
        ):
            continue
        try:
            url = article_url(url)
            host = urlsplit(url).hostname
        except (PublicError, ValueError):
            continue
        if not host or host in seen:
            continue
        seen.add(host)
        date = _public_date(record.get("seendate"), "%Y%m%dT%H%M%SZ")
        title = unescape(title).strip()
        stamp = f"O índice observou a manchete em {date}. " if date else ""
        results.append(Record(title, url, stamp + title, kind="manchete"))
        if len(results) == 5:
            break
    return results


def _archive(data):
    out = []
    seen = set()
    if not isinstance(data["response_items"], list):
        raise ValueError()
    for item in data["response_items"][:14]:
        if not isinstance(item, dict):
            continue
        path = item.get("linkToArchive", "")
        title = item.get("title") or ""
        raw = item.get("snippet") or ""
        stamp = item.get("tstamp", "")
        if not all(isinstance(i, str) for i in (path, raw, stamp, title)):
            continue
        if not re.fullmatch(r"\d{14}", stamp) or not path.startswith(
            "https://arquivo.pt/wayback/" + stamp + "/"
        ):
            continue
        original = path.split("/", 5)[-1]
        if (
            not original.startswith(("https://", "http://"))
            or original in seen
            or "?" in original
        ):
            continue
        capture = _public_date(stamp, "%Y%m%d%H%M%S")
        text = unescape(re.sub(r"</?em>", "", raw[:1400], flags=re.I)).strip()
        if not capture or len(text) < 30 or not title:
            continue
        seen.add(original)
        out.append(
            Record(
                unescape(title),
                path,
                "Captura de " + capture + ". " + text,
                kind="arquivo histórico",
            )
        )
        if len(out) == 5:
            break
    return out


def fetch(key, query, cancelled):
    query = validate_terms(query)
    if cancelled():
        raise PublicError("Consulta interrompida.")
    if key == "sidra":
        return _sidra(_get(METRICS_URL, "servicodados.ibge.gov.br", cancelled))
    if key == "arquivo":
        url = "https://arquivo.pt/textsearch?" + urlencode({"q": query, "maxItems": 12})
        return _archive(_get(url, "arquivo.pt", cancelled))
    if key == "gdelt":
        # A frase é delimitada pelo adaptador. O usuário não fornece operadores ou filtros técnicos.
        url = "https://api.gdeltproject.org/api/v2/context/context?" + urlencode(
            {
                "format": "json",
                "mode": "artlist",
                "query": '"' + query + '"',
                "timespan": "48h",
                "maxrecords": 5,
            }
        )
        return _gdelt(_get(url, "api.gdeltproject.org", cancelled))
    raise PublicError("Fonte indisponível. Escolha outra fonte na prévia.")


def article(url, cancelled):
    response = fetch_article(url, cancelled=cancelled)
    if response.url != url:
        raise PublicError("O endereço da página mudou. Revise o link.")
    content = parse(
        "page",
        cancelled,
        data=base64.b64encode(response.body).decode(),
        mime=response.mime,
        charset=response.charset,
    )
    return [
        Record(content["title"], url, content["text"], content["published"], content["kind"])
    ]
