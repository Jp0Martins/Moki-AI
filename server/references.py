"""Pesquisa em publicações brasileiras abertas, com licença conferida por registro."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date
from urllib.parse import urlencode

from .capabilities.policy import short
from .capabilities.research import _fold
from .open_sources import (
    Hit,
    _cancel,
    _excerpt,
    _invalid_number,
    _object,
    _plain,
    _words,
    validate_terms,
)
from .public_http import PublicError, fetch_api

_HOST = "repositorio.ipea.gov.br"
_ENDPOINT = f"https://{_HOST}/server/api/discover/search/objects"
_SIZE = 8
_INVALID = "O repositório do Ipea enviou uma resposta incompatível com a pesquisa."
PROVIDERS: dict[str, dict[str, str]] = {
    "ipea": {
        "name": "Repositório do Ipea",
        "purpose": "Estudos em português sobre economia, cultura, território e políticas públicas no Brasil.",
        "license": "Termos por publicação · uso não comercial com citação da fonte",
        "url": f"https://{_HOST}/",
        "limitations": "Trechos de resumos. Use expressões curtas. Confira período, método e termos na ficha original.",
        "language": "Português",
    },
}

# Somente variantes integrais observadas. Acesso aberto sozinho não autoriza reprodução.
_LICENSE = re.compile(
    r"(?:licenca comum: )?e permitida a reproducao "
    r"(?:deste texto(?: e dos dados nele contidos)?|destes textos e dos dados neles contidos), "
    r"desde que (?:obrigatoriamente )?citada a fonte\. reproducoes para fins comerciais sao "
    r"(?:rigorosamente )?proibidas\.?"
)
_MAGAZINE = "e permitida a reproducao da revista, desde que citada a fonte."
_TYPES = {"Journal article", "Working paper", "Report", "Book", "Book part"}
_EXCLUDED = re.compile(
    r"\b(?:entrevista|obituario|homenagem|biografia|memoria de|in memoriam|"
    r"perfil pessoal|curriculo|errata|retratacao|retracted|teste repositorio)\b"
)


def _value(metadata: dict, key: str, *, localized: bool = False) -> str:
    values = metadata[key]
    if not isinstance(values, list) or not 1 <= len(values) <= 6:
        raise ValueError
    if localized:
        preferred = [x for x in values if x.get("language") in ("pt_BR", "pt-BR", "pt", "por")]
        values = preferred or [x for x in values if x.get("language") is None]
    if len(values) != 1 or type(values[0]["value"]) is not str:
        raise ValueError
    return values[0]["value"].strip()


def _issued(metadata: dict) -> tuple[str, str]:
    """Conserva a precisão indicada pela ficha. Só dias completos viram published."""
    if "dc.date.issued" not in metadata:
        return "", ""
    stamp = _value(metadata, "dc.date.issued")
    if not re.fullmatch(r"[12][0-9]{3}(?:-(?:0[1-9]|1[0-2])(?:-[0-9]{2})?)?", stamp):
        raise ValueError
    return stamp, date.fromisoformat(stamp).isoformat() if len(stamp) == 10 else ""


def _item(row: dict, terms: set[str]) -> tuple[int, int, Hit]:
    item = row["_embedded"]["indexableObject"]
    if (
        item["type"] != "item" or item["inArchive"] is not True or item["withdrawn"] is not False
        or item["discoverable"] is not True or item.get("entityType") not in ("Publication", "Book", None)
        or not re.fullmatch(r"11058/[1-9][0-9]{0,8}", item["handle"])
    ):
        raise ValueError
    md = item["metadata"]
    url = f"https://{_HOST}/handle/{item['handle']}"
    kind = _value(md, "dc.type")
    if (
        _value(md, "dc.identifier.uri") not in (url, url.replace("https:", "http:"))
        or kind not in _TYPES or _value(md, "dc.language.iso") != "por"
        or _value(md, "dc.rights") != "Acesso Aberto"
    ):
        raise ValueError
    license_text = _value(md, "dc.rights.license")
    if len(license_text) > 300:
        raise ValueError
    license_id = _fold(" ".join(license_text.split()))
    if not _LICENSE.fullmatch(license_id) and not (kind == "Journal article" and license_id == _MAGAZINE):
        raise ValueError
    title = _plain(_value(md, "dc.title", localized=True), limit=600)
    body = _plain(_value(md, "dc.description.abstract", localized=True))
    if len(body) < 100 or _EXCLUDED.search(_fold(title)):
        raise ValueError
    stamp, published = _issued(md)
    title = short(title, 180)
    excerpt = _excerpt(body, terms)
    matches = len(terms & _words(f"{title} {excerpt} {stamp}"))
    if matches * 3 < len(terms) * 2:
        raise ValueError
    when = f" ({stamp})" if stamp else ""
    text = f"Trecho do resumo no Repositório do Ipea{when}. {excerpt}"
    return matches, len(terms & _words(title)), Hit(title, url, text, published, "resumo")


def search(key: str, query: str, *, cancelled: Callable[[], bool]) -> list[Hit]:
    """Faz um GET de consulta no DSpace. Não segue links, anexos ou identificadores."""
    if type(key) is not str or key != "ipea":
        raise PublicError("Fonte de pesquisa desconhecida.")
    term = validate_terms(query)
    _cancel(cancelled)
    # O DSpace usa sintaxe Lucene. A prévia não aceita aspas, operadores ou escapes.
    expression = f'"{term}"'
    url = _ENDPOINT + "?" + urlencode({"query": expression, "dsoType": "item", "size": _SIZE})
    try:
        response = fetch_api(url, hosts=frozenset({_HOST}), cancelled=cancelled)
        _cancel(cancelled)
        if (
            response.url != url or response.mime not in {"application/json", "application/hal+json"}
            or response.charset not in {"utf-8", "utf8", "us-ascii"} or len(response.body) > 1024 * 1024
        ):
            raise PublicError(_INVALID)
        data = json.loads(
            response.body.decode("utf-8-sig"), object_pairs_hook=_object, parse_constant=_invalid_number
        )
        result = data["_embedded"]["searchResult"]
        if data["query"] != expression:
            raise PublicError(_INVALID)
        if "_embedded" not in result and result["page"]["totalElements"] == 0:
            return []
        rows = result["_embedded"]["objects"]
        if not isinstance(rows, list) or len(rows) > _SIZE:
            raise PublicError(_INVALID)
        terms = _words(term)
        ranked = []
        used = set()
        for row in rows:
            _cancel(cancelled)
            try:
                record = _item(row, terms)
            except (TypeError, ValueError, AttributeError, KeyError, IndexError, OverflowError):
                continue
            if record[2].url not in used:
                used.add(record[2].url)
                ranked.append(record)
        ranked.sort(key=lambda record: record[:2], reverse=True)
        _cancel(cancelled)
        return [hit for _, _, hit in ranked[:5]]
    except PublicError:
        raise
    except Exception:
        raise PublicError(_INVALID) from None
