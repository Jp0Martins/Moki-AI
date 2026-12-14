"""O transporte é substituído por fichas OpenAlex sintéticas em todos os testes."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from server import literature
from server.discovery import analysis
from server.open_sources import Hit
from server.public_http import PublicError, Response

_TERM = "energia solar"
_HOST = "api.openalex.org"
_DOI = "https://doi.org/10.1234/ensaio.123"


def _work(n=4_000_000_000, **change):
    base = {
        "id": f"https://openalex.org/W{n}",
        "title": "Estudo fictício sobre energia solar em comunidades",
        "doi": _DOI,
        "type": "article",
        "publication_date": "2024-05-10",
        "publication_date_precision": "day",
        "language": "pt",
        "is_retracted": False,
        "is_pulled": False,
        "primary_location": {
            "source": {
                "type": "journal",
                "display_name": "Revista Fictícia de Energia",
                "is_suspected_hijacked": False,
            }
        },
    }
    base.update(change)
    return base


def _body(*rows, meta=None):
    return {"meta": meta or {"page": 1, "per_page": 5, "count": len(rows)}, "results": list(rows)}


@pytest.fixture(autouse=True)
def http(monkeypatch):
    calls = []
    config = {"payload": _body(_work())}

    def get(url, *, hosts, cancelled):
        calls.append((url, hosts))
        if "error" in config:
            raise config["error"]
        body = config["payload"]
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        return Response(
            config.get("url", url), body, config.get("mime", "application/json"),
            config.get("charset", "utf-8"),
        )

    monkeypatch.setattr(literature, "fetch_api", get)
    return config, calls


def _run(http, *rows, meta=None):
    if rows or meta:
        http[0]["payload"] = _body(*rows, meta=meta)
    return literature.search("openalex", _TERM, cancelled=lambda: False)


def test_provider_and_request_contract(http):
    assert set(literature.PROVIDERS) == {"openalex"}
    provider = literature.PROVIDERS["openalex"]
    assert set(provider) == {"name", "purpose", "url", "license", "limitations", "language"}
    assert "CC0" in provider["license"] and "retrata" in provider["limitations"]
    hit, = literature.search("openalex", "  energia solar  ", cancelled=lambda: False)
    (url, hosts), = http[1]
    assert hosts == frozenset({_HOST})
    parsed = urlsplit(url)
    assert parsed.scheme == "https" and parsed.netloc == _HOST and parsed.path == "/works"
    query = parse_qs(parsed.query)
    assert query["search.title"] == [_TERM] and query["per_page"] == ["5"]
    assert "mailto" not in query and "api_key" not in query
    selected = query["select"][0].split(",")
    assert {"id", "title", "doi", "is_retracted", "is_pulled", "publication_date_precision"} <= set(selected)
    assert isinstance(hit, Hit) and hit.url == "https://openalex.org/W4000000000"
    assert hit.kind == "metadados" and hit.published == "2024-05-10"
    assert "Artigo" in hit.text and "DOI 10.1234/ensaio.123" in hit.text
    assert "Revista Fictícia de Energia" in hit.text and "português" in hit.text
    assert "O conteúdo da obra não foi lido" in hit.text


@pytest.mark.parametrize(("key", "term"), [
    ("crossref", _TERM), ("https://example.invalid", _TERM), (None, _TERM), ([], _TERM),
    ("openalex", 'solar" OR "eolica'), ("openalex", "a@b"), ("openalex", "quem é exemplo"),
    ("openalex", "senha"), ("openalex", "IP 192.0.2.1"), ("openalex", "A" * 101),
])
def test_reject_before_network(http, key, term):
    with pytest.raises(PublicError):
        literature.search(key, term, cancelled=lambda: False)
    assert not http[1]


def test_retraction_notice_survives_duplicate_merge_and_is_labeled(http):
    flagged = _work(5_000_000_001, is_retracted=True)
    ordinary = _work(5_000_000_002)
    hit, = _run(http, ordinary, flagged)
    assert hit.kind == "retratação" and hit.url.endswith("W5000000001")
    assert hit.text.startswith("O OpenAlex sinaliza retratação")


def test_distinct_dois_are_kept_and_capped(http):
    rows = [
        _work(6_000_000_000 + n, doi=f"https://doi.org/10.1234/ensaio.{n}")
        for n in range(5)
    ]
    hits = _run(http, *rows)
    assert len(hits) == 5 and len({h.url for h in hits}) == 5


@pytest.mark.parametrize("change", [
    {"is_pulled": True},
    {"is_pulled": None},
    {"is_retracted": "false"},
    {"id": "https://openalex.org/A123"},
    {"id": "https://example.org/W123"},
    {"doi": "https://doi.org/10.1234/../segredo"},
    {"doi": "10.1234/sem-prefixo"},
    {"title": "Estudo sobre energia solar: entrevista com a coordenação"},
    {"title": "In memoriam: energia solar e a obra de uma pesquisadora"},
    {"title": "Energia solar em www.example.org"},
    {"title": "Retraction: estudo de energia solar"},
    {"title": "Tema sem relação com a busca"},
    {"language": "português"},
    {"publication_date": "2023-02-30"},
    {"publication_date": "2024-5-1"},
    {"publication_date_precision": "decade"},
    {"type": "tipo-desconhecido"},
    {"primary_location": {"source": {"type": "journal", "display_name": "Fictícia", "is_suspected_hijacked": True}}},
])
def test_untrusted_rows_are_skipped_individually(http, change):
    assert _run(http, _work(**change)) == []


def test_partial_dates_are_described_without_inventing_a_day(http):
    month = _work(7_000_000_001, publication_date="2024-05-01", publication_date_precision="month")
    year = _work(7_000_000_002, publication_date="2024-01-01", publication_date_precision="year",
                 doi="https://doi.org/10.1234/ensaio.2")
    undated = _work(7_000_000_003, publication_date=None, publication_date_precision=None,
                    doi="https://doi.org/10.1234/ensaio.3")
    first, second, third = _run(http, month, year, undated)
    assert first.published == "" and "Mês de publicação indicado 2024-05." in first.text
    assert second.published == "" and "Ano de publicação indicado 2024." in second.text
    assert third.published == "" and "publicação" not in third.text.casefold().replace("publicação em", "")


@pytest.mark.parametrize("config", [
    {"payload": {"meta": {"page": 2, "per_page": 5, "count": 1}, "results": [_work()]}},
    {"payload": {"meta": {"page": 1, "per_page": 25, "count": 1}, "results": [_work()]}},
    {"payload": {"meta": {"page": 1, "per_page": 5, "count": 0}, "results": [_work()]}},
    {"payload": {"meta": {"page": 1, "per_page": 5, "count": 9}, "results": [_work(8_000_000_000 + n) for n in range(6)]}},
    {"payload": {"meta": {"page": 1, "per_page": 5, "count": 1}, "results": {}}},
    {"payload": b"\x00" * 10},
    {"payload": b"x" * (128 * 1024 + 1)},
    {"mime": "text/html"},
    {"charset": "utf-16"},
    {"url": "https://api.openalex.org/works?select=tudo"},
    {"error": PublicError("falha sintética")},
])
def test_invalid_transport_or_page_is_rejected_without_retry(http, config):
    http[0].update(config)
    with pytest.raises(PublicError):
        literature.search("openalex", _TERM, cancelled=lambda: False)
    assert len(http[1]) <= 1


def test_cancellation_before_and_after_read(http):
    with pytest.raises(PublicError):
        literature.search("openalex", _TERM, cancelled=lambda: True)
    assert not http[1]
    flips = iter([False, False, True, True, True, True])
    with pytest.raises(PublicError):
        literature.search("openalex", _TERM, cancelled=lambda: next(flips))
    assert len(http[1]) == 1


def test_validate_url_only_accepts_canonical_work_ids(http):
    good = "https://openalex.org/W123"
    assert literature.validate_url(good) == good
    for bad in ("https://openalex.org/A123", "http://openalex.org/W123",
                "https://openalex.org/W123?x=1", "https://api.openalex.org/W123", 7, None):
        with pytest.raises(PublicError):
            literature.validate_url(bad)
    assert not http[1]


def _record(hit, provider, number):
    cleaned, = analysis.clean(provider, [hit], _TERM)
    return dict(cleaned, number=number, duplicate_of=None)


def test_cross_index_deduplication_and_retraction_note_in_assessment(http):
    openalex_hit, = _run(http, _work())
    crossref_hit = Hit(
        "Estudo fictício sobre energia solar em comunidades",
        _DOI,
        "Revista Fictícia de Energia, 2024. Registro bibliográfico do ensaio de energia solar.",
        "2024-05-10",
        "metadados",
    )
    records = [_record(crossref_hit, "crossref", 1), _record(openalex_hit, "openalex", 2)]
    notes = analysis.assess(records, "Quais estudos tratam de energia solar?")
    assert records[1]["duplicate_of"] == 1
    assert any("repete" in note for note in notes)

    retracted_hit, = _run(http, _work(5_000_000_001, is_retracted=True))
    records = [_record(crossref_hit, "crossref", 1), _record(retracted_hit, "openalex", 2)]
    notes = analysis.assess(records, "Quais estudos tratam de energia solar?")
    assert records[1]["duplicate_of"] is None
    assert any("retratação" in note for note in notes)
    assert any("retratação" in flag for flag in records[1]["flags"])
    selected = analysis.select(records, "Quais estudos tratam de energia solar?", _TERM)
    assert all(item["kind"] != "retratação" for item in selected)
