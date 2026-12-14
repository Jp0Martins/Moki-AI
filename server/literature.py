"""OpenAlex. Uma página de referências por título, sem consulta aos artigos."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date
from urllib.parse import urlencode

from .capabilities.policy import reject_credentials, short
from .capabilities.research import _fold, _minimize
from .open_sources import (
    _DOI,
    Hit,
    _cancel,
    _invalid_number,
    _object,
    _plain,
    _words,
    validate_terms,
)
from .public_http import PublicError, fetch_api

PROVIDERS: dict[str, dict[str, str]] = {
    "openalex": {
        "name": "OpenAlex",
        "purpose": "Localizar obras de várias áreas pelo título e verificar avisos de retratação.",
        "license": "Metadados do OpenAlex · CC0",
        "language": "Multilíngue",
        "url": "https://help.openalex.org/data/works/",
        "limitations": (
            "Até cinco fichas bibliográficas. Os metadados podem vir da Crossref e não "
            "comprovam conclusões. A ausência de aviso de retratação não garante validade."
        ),
    }
}

_HOST = "api.openalex.org"
_SELECT = (
    "id,title,doi,type,publication_date,publication_date_precision,language,"
    "is_retracted,is_pulled,primary_location"
)
_LIMIT = 5
_INVALID = "O OpenAlex não retornou uma página bibliográfica válida."
_WORK = re.compile(r"https://openalex\.org/W[1-9][0-9]{0,11}")
_PRIVATE = re.compile(
    r"\[dado omitido\]|\bwww\.|\b(?:orcid|e-?mail|linkedin|instagram|telephone|telefone|"
    r"entrevista com|interview with|homenagem a|em memoria de|in memoriam|obituary|"
    r"obituario|biography|biografia|case report|relato de caso)\b"
)
_NOTICE = re.compile(
    r"\b(?:retracted|retraction|retratacao|retratad[oa]|withdrawn|erratum|errata|"
    r"corrigendum|expression of concern)\b"
)
_TYPES = {
    "article": "Artigo",
    "book": "Livro",
    "book-chapter": "Capítulo de livro",
    "dataset": "Conjunto de dados",
    "dissertation": "Tese ou dissertação",
    "preprint": "Pré-publicação",
    "reference-entry": "Verbete",
    "report": "Relatório",
    "review": "Revisão",
    "standard": "Norma",
}
_LANGUAGES = {
    "pt": "português", "en": "inglês", "es": "espanhol", "fr": "francês",
    "it": "italiano", "de": "alemão", "zh": "chinês", "ja": "japonês",
    "ru": "russo", "ar": "árabe",
}
_VENUES = {
    "journal": "Periódico", "repository": "Repositório", "conference": "Conferência",
    "ebook platform": "Plataforma de livros", "book series": "Coleção",
}


def validate_url(url: str) -> str:
    """Só um identificador canônico de obra. Não abre o link."""
    if type(url) is not str or not _WORK.fullmatch(url):
        raise PublicError("Endereço fora do catálogo de obras do OpenAlex.")
    return url


def _label(value: str, limit: int) -> str:
    text = _plain(value, limit=limit)
    if _PRIVATE.search(_fold(text)):
        raise ValueError
    return text


def _doi(value: str | None) -> str:
    if value is None:
        return ""
    if type(value) is not str or not value.startswith("https://doi.org/"):
        raise ValueError
    doi = value.removeprefix("https://doi.org/")
    if (
        not _DOI.fullmatch(doi)
        or any(part in doi for part in ("..", "//", "/./", ":", "\\"))
        or _minimize(doi) != doi
    ):
        raise ValueError
    reject_credentials(doi)
    return doi


def _publication(value: str | None, precision: str | None) -> tuple[str, str]:
    # O provedor pode completar datas parciais com o primeiro dia do mês ou ano.
    if value is None and precision is None:
        return "", ""
    if type(value) is not str or date.fromisoformat(value).isoformat() != value:
        raise ValueError
    if precision == "day":
        return f"Publicação em {value}.", value
    if precision == "month":
        return f"Mês de publicação indicado {value[:7]}.", ""
    if precision in ("year", None):
        return f"Ano de publicação indicado {value[:4]}.", ""
    raise ValueError


def _venue(location: dict | None) -> str:
    if location is None or location.get("source") is None:
        return ""
    source = location["source"]
    if source.get("is_suspected_hijacked") not in (False, None):
        raise ValueError
    label = _VENUES.get(source.get("type"))
    if not label or not source.get("display_name"):
        return ""
    name = _label(source["display_name"], 240)
    return f"{label} {short(name, 140).rstrip('.')}."


def _entry(row: dict, terms: set[str]) -> tuple[Hit, str]:
    url = validate_url(row["id"])
    retracted = row["is_retracted"]
    if type(retracted) is not bool or row["is_pulled"] is not False:
        raise ValueError
    title = _label(row["title"], 600)
    if not retracted and _NOTICE.search(_fold(title)):
        raise ValueError
    if len(_words(title) & terms) * 3 < len(terms) * 2:
        raise ValueError
    language = row.get("language")
    if language is not None and not re.fullmatch(r"[a-z]{2,3}", language):
        raise ValueError
    when, stamp = _publication(row.get("publication_date"), row.get("publication_date_precision"))
    venue = _venue(row.get("primary_location"))
    doi = _doi(row.get("doi"))
    parts = [
        "O OpenAlex sinaliza retratação. Confira o aviso original antes de usar esta obra."
        if retracted else "Ficha bibliográfica do OpenAlex. O conteúdo da obra não foi lido.",
        f"{_TYPES[row['type']]} · {short(title, 300).rstrip('.')}.",
        when,
        f"Idioma indicado pelo índice {_LANGUAGES.get(language, language)}." if language else "",
        venue,
        f"DOI {doi}" if doi else "",
    ]
    return Hit(
        short(title, 180), url, " ".join(filter(None, parts)), stamp,
        "retratação" if retracted else "metadados",
    ), doi.casefold()


def _page(terms: str, cancelled: Callable[[], bool]) -> list:
    params = urlencode({"search.title": terms, "per_page": _LIMIT, "select": _SELECT})
    url = f"https://{_HOST}/works?{params}"
    response = fetch_api(url, hosts=frozenset({_HOST}), cancelled=cancelled)
    _cancel(cancelled)
    if (
        response.url != url
        or response.mime != "application/json"
        or response.charset not in {"utf-8", "utf8", "us-ascii"}
        or len(response.body) > 128 * 1024
    ):
        raise PublicError(_INVALID)
    data = json.loads(
        response.body.decode("utf-8-sig"),
        object_pairs_hook=_object,
        parse_constant=_invalid_number,
    )
    meta, rows = data["meta"], data["results"]
    if (
        type(rows) is not list
        or type(meta["page"]) is not int or meta["page"] != 1
        or type(meta["per_page"]) is not int or meta["per_page"] != _LIMIT
        or type(meta["count"]) is not int or meta["count"] < len(rows)
        or len(rows) > _LIMIT
    ):
        raise PublicError(_INVALID)
    return rows


def search(key: str, terms: str, *, cancelled: Callable[[], bool]) -> list[Hit]:
    """Pesquisa anônima, sem paginação, repetição ou consulta a outro provedor."""
    if type(key) is not str or key != "openalex":
        raise PublicError("Fonte bibliográfica desconhecida.")
    term = validate_terms(terms)
    _cancel(cancelled)
    try:
        rows = _page(term, cancelled)
        words = _words(term)
        entries = []
        for row in rows:
            _cancel(cancelled)
            try:
                entries.append(_entry(row, words))
            except (PublicError, AttributeError, KeyError, TypeError, ValueError, OverflowError):
                continue
        # Em duplicatas inconsistentes, preservar o aviso de retratação.
        entries.sort(key=lambda item: item[0].kind != "retratação")
        hits, ids, dois = [], set(), set()
        for hit, doi in entries:
            if hit.url not in ids and (not doi or doi not in dois):
                hits.append(hit)
            ids.add(hit.url)
            dois.add(doi)
        _cancel(cancelled)
        return hits
    except PublicError:
        raise
    except Exception:
        raise PublicError(_INVALID) from None
