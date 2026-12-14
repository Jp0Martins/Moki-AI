"""Séries sintéticas. Nenhum teste transmite um pedido ao Banco Mundial."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from server import geography, public_http
from server.discovery import analysis, planner
from server.open_sources import Hit
from server.public_http import PublicError, Response

HOST = "api.worldbank.org"
TEMPLATE = (
    "https://api.worldbank.org/v2/country/{code}/indicator/SP.POP.TOTL"
    "?format=json&source=2&mrnev=3&per_page=3"
)
PORTUGAL = TEMPLATE.format(code="PRT")
TERM = "população Portugal"
COUNTRIES = """
AGO AO Angola
BRA BR Brasil
CPV CV Cabo Verde
GNB GW Guiné-Bissau
GNQ GQ Guiné Equatorial
MOZ MZ Moçambique
PRT PT Portugal
STP ST São Tomé e Príncipe
TLS TL Timor-Leste
ARG AR Argentina
BOL BO Bolívia
CHL CL Chile
COL CO Colômbia
ECU EC Equador
GUY GY Guiana
PRY PY Paraguai
PER PE Peru
SUR SR Suriname
URY UY Uruguai
VEN VE Venezuela
CAN CA Canadá
USA US Estados Unidos
MEX MX México
DEU DE Alemanha
ESP ES Espanha
FRA FR França
ITA IT Itália
GBR GB Reino Unido
RUS RU Rússia
CHN CN China
IND IN Índia
JPN JP Japão
AUS AU Austrália
ZAF ZA África do Sul
IDN ID Indonésia
PAK PK Paquistão
BGD BD Bangladesh
NGA NG Nigéria
EGY EG Egito
ETH ET Etiópia
""".strip().splitlines()


def _row(year="2024", value=12_340_567, iso3="PRT", iso2="PT"):
    return {
        "indicator": {"id": "SP.POP.TOTL", "value": "Rótulo remoto ignorado"},
        "country": {"id": iso2, "value": "Outro rótulo remoto ignorado"},
        "countryiso3code": iso3, "date": year, "value": value,
        "obs_status": "", "decimal": 0,
    }


def _body(*rows):
    return [
        {
            "page": 1, "pages": 1, "per_page": 3, "total": len(rows),
            "sourceid": None, "lastupdated": "2026-01-31",
        },
        list(rows),
    ]


@pytest.fixture(autouse=True)
def mock_api(monkeypatch):
    config = {"data": _body(_row())}
    calls = []

    def offline(*args, **kwargs):
        pytest.fail("A suíte estatística nunca deve consultar a rede.")

    def fake_api(url, *, hosts, cancelled):
        assert not cancelled()
        calls.append((url, hosts))
        if "error" in config:
            raise config["error"]
        raw = config["data"]
        if not isinstance(raw, bytes):
            raw = json.dumps(raw).encode("utf-8")
        return Response(
            config.get("url", url), raw, config.get("mime", "application/json"),
            config.get("charset", "utf-8")
        )

    monkeypatch.setattr(public_http, "_resolve", offline)
    monkeypatch.setattr(geography, "fetch_api", fake_api)
    clock = SimpleNamespace(now=lambda tz: datetime(2026, 6, 1, tzinfo=UTC))
    monkeypatch.setattr(geography, "datetime", clock)
    return config, calls


def _search(query=TERM):
    return geography.search("worldbank", query, cancelled=lambda: False)


def test_catalog_and_description_of_exact_request(mock_api):
    assert set(geography.PROVIDERS) == {"worldbank"}
    provider = geography.PROVIDERS["worldbank"]
    assert set(provider) == {"name", "purpose", "language", "license", "url", "limitations"}
    assert "CC BY 4.0" in provider["license"] and provider["url"].endswith("SP.POP.TOTL")
    suggestion = geography.suggest("Qual é a população de Portugal?")
    assert suggestion == TERM
    plan = geography.plan(suggestion)
    assert "Portugal" in plan and "PRT" in plan and PORTUGAL in plan
    assert geography.validate_url(PORTUGAL) == PORTUGAL
    assert not mock_api[1]


@pytest.mark.parametrize(("question", "term", "providers"), [
    ("Qual é a população de Portugal?", TERM, ["worldbank"]),
    ("Qual é a população do Brasil?", "população Brasil", ["worldbank", "ibge"]),
])
def test_user_question_selects_country_before_term_reduction(mock_api, question, term, providers):
    assert planner._terms(question) == term
    assert planner._suggest(question, "") == planner._suggest(question, term) == providers
    assert not mock_api[1]


def test_final_excerpt_and_answer_preserve_magnitude_period_and_citation(mock_api):
    config, _ = mock_api
    config["data"] = _body(_row("2025", 1_345_678_901, "IND", "IN"))
    query = "população Índia"
    cleaned, = analysis.clean("worldbank", _search(query), query)
    assert not cleaned["flags"] and "CC BY 4.0" in cleaned["excerpt"]
    answer = analysis.demography([{**cleaned, "number": 2}])
    assert "1.345.678.901 habitantes" in answer and "2025" in answer and "[2]" in answer
    assert "estimad" in answer and "hoje" in answer


@pytest.mark.parametrize(("older", "sentence"), [
    (12_340_566, "A estimativa de 2024 foi 1 habitante maior que a de 2023. [2]"),
    (12_341_567, "A estimativa de 2024 foi 1.000 habitantes menor que a de 2023. [2]"),
    (12_340_567, "As estimativas de 2023 e 2024 são iguais. [2]"),
])
def test_population_change_is_computed_locally_without_ai(mock_api, older, sentence):
    config, _ = mock_api
    config["data"] = _body(_row(), _row("2023", older))
    cleaned, = analysis.clean("worldbank", _search(), TERM)
    selected = [{**cleaned, "number": 2}]
    answer = analysis.demography(selected)
    assert sentence in answer and answer.count("[2]") == 2
    # A etapa de síntese nunca substitui o cálculo determinístico da população.
    assert analysis.compose("A população segue um padrão qualquer. [2]", selected) == ""
    assert analysis.digest(selected, 1) == answer


@pytest.mark.parametrize("entry", COUNTRIES)
def test_each_country_uses_only_fixed_codes_and_one_get(mock_api, entry):
    config, calls = mock_api
    iso3, iso2, name = entry.split(" ", 2)
    terms = "população " + name
    url = TEMPLATE.format(code=iso3)
    assert geography.suggest(terms) == terms
    assert url in geography.plan(terms) and not calls
    config["data"] = _body(_row(iso3=iso3, iso2=iso2))
    hit, = _search(terms)
    assert calls == [(url, frozenset({HOST}))]
    assert isinstance(hit, Hit) and hit.url == url and name in hit.title
    assert hit.kind == "série estatística" and hit.published == ""
    assert "12.340.567 habitantes" in hit.text and "meados de 2024" in hit.text
    assert "estimada" in hit.text and "2026-01-31" in hit.text and "remoto" not in hit.text
    assert "The World Bank: World Development Indicators:" in hit.text
    assert "CC BY 4.0" in hit.text and "português" in hit.text


@pytest.mark.parametrize(("question", "expected"), [
    ("Qual é a população do Brasil?", "Brasil"),
    ("população total do Brasil", "Brasil"),
    ("Quantos habitantes tem Portugal?", "Portugal"),
    ("Quantos habitantes Portugal tem?", "Portugal"),
    ("A população atual de Portugal", "Portugal"),
    ("Quantas pessoas vivem em Moçambique?", "Moçambique"),
    ("populacao de cabo verde", "Cabo Verde"),
    ("Quantas pessoas moram na África do Sul?", "África do Sul"),
    ("Total de habitantes nos EUA", "Estados Unidos"),
    ("Estados Unidos da América população", "Estados Unidos"),
    ("Guine Bissau habitantes", "Guiné-Bissau"),
    ("Qual a população estimada de São Tomé e Príncipe atualmente?", "São Tomé e Príncipe"),
    ("O Brasil tem quantos habitantes?", "Brasil"),
    ("Qual o número de habitantes da Índia?", "Índia"),
])
def test_suggest_topic_locally(mock_api, question, expected):
    assert geography.suggest(question) == "população " + expected
    assert not mock_api[1]


@pytest.mark.parametrize("terms", [
    "", "população", "Portugal", "Brasileira", "Porto", "PIB do Brasil", "Portugal tem",
    "população PT", "população de Lisboa", "cidade de Portugal", "população de São Paulo Brasil",
    "população Portugal e Brasil", "população do Brasil em 1990", "população de Portugal 2030",
    "previsão da população do Brasil", "população urbana do Brasil", "população de crianças em Portugal",
    "densidade da população do Brasil", "variação da população da França", "população mundial",
    "população Brasil dados pessoais", "população Portugal www.exemplo.invalid",
    "população PRT&format=xml", "população https://example.invalid", "população Portugal\n",
    "população 192.0.2.1", "população Portugal " + "X" * 100, None, {},
])
def test_unsupported_or_ambiguous_question_cannot_send(mock_api, terms):
    assert geography.suggest(terms) == ""
    with pytest.raises(PublicError):
        geography.plan(terms)
    with pytest.raises(PublicError):
        _search(terms)
    assert not mock_api[1]


@pytest.mark.parametrize("url", [
    PORTUGAL.replace("https:", "http:"), PORTUGAL.replace("PRT", "ALL"),
    PORTUGAL.replace(HOST, HOST + ".example.invalid"), PORTUGAL.replace("PRT", "PT"),
    PORTUGAL.replace("SP.POP.TOTL", "SP.POP.GROW"), PORTUGAL.replace("source=2", "source=3"),
    PORTUGAL.replace("mrnev=3", "mrnev=6"), PORTUGAL + "#fragment", PORTUGAL + "&x=1",
    PORTUGAL.replace("api.", "nome@api."), PORTUGAL + "\n", [], None,
])
def test_displayed_url_is_exact(mock_api, url):
    with pytest.raises(PublicError):
        geography.validate_url(url)
    assert not mock_api[1]


def test_nonconsecutive_series_sorted_without_interpolation(mock_api):
    config, calls = mock_api
    data = _body(_row("2022", 7777), _row("2025", 9900), _row("2024", 8811))
    data[0]["sourceid"] = "2"
    config["data"] = data
    hit, = _search()
    assert hit.text.index("9.900") < hit.text.index("8.811") < hit.text.index("7.777")
    assert "2025" in hit.title and "2023" not in hit.text and not hit.published
    assert len(calls) == 1


def test_no_current_or_future_year_and_no_forecast_flag(mock_api):
    mock_api[0]["data"] = _body(_row("2027"), _row("2026"), _row("2024", 5010))
    result, = _search()
    assert "5.010" in result.text and "12.340.567" not in result.text and "2024" in result.title
    mock_api[0]["data"] = _body({**_row("2025"), "obs_status": "F"}, _row("2024", None))
    assert _search() == []


def test_no_data(mock_api):
    mock_api[0]["data"] = _body()
    assert _search() == []


@pytest.mark.parametrize("delta", [
    {"indicator": {"id": "ANOTHER"}}, {"country": {"id": "BR"}}, {"countryiso3code": "BRA"},
    {"date": "2024-06"}, {"date": 2024}, {"value": 0}, {"value": -100}, {"value": True},
    {"value": 123.9}, {"value": "123"}, {"value": 4_000_000_000}, {"decimal": 2},
])
def test_series_must_be_consistent_as_a_whole(mock_api, delta):
    mock_api[0]["data"] = _body(_row("2025"), {**_row(), **delta})
    with pytest.raises(PublicError):
        _search()
    assert len(mock_api[1]) == 1


@pytest.mark.parametrize("header", [
    {"sourceid": "3"}, {"sourceid": False}, {"total": True}, {"total": 2}, {"pages": 2},
    {"page": 2}, {"per_page": 99}, {"lastupdated": "2027-01-01"}, {"lastupdated": "2025-02-29"},
])
def test_header_and_update_date(mock_api, header):
    mock_api[0]["data"][0].update(header)
    with pytest.raises(PublicError):
        _search()


@pytest.mark.parametrize("response", [
    {"url": PORTUGAL.replace("PRT", "BRA")}, {"mime": "text/html"}, {"charset": "utf-16"},
    {"data": _body(_row(), _row())}, {"data": _body(*[_row()] * 4)},
    {"data": b"\xff"}, {"data": b"["}, {"data": b"x" * 16385},
    {"data": [{"message": "não expor"}]}, {"error": RuntimeError("não expor")},
])
def test_bad_response_sanitized_no_retry(mock_api, response):
    mock_api[0].update(response)
    with pytest.raises(PublicError) as error:
        _search()
    assert "não expor" not in str(error.value) and len(mock_api[1]) == 1


def test_unknown_provider_and_interruption(mock_api):
    with pytest.raises(PublicError):
        geography.search("other", TERM, cancelled=lambda: False)
    with pytest.raises(PublicError, match="interrompida"):
        geography.search("worldbank", TERM, cancelled=lambda: True)
    assert not mock_api[1]
    with pytest.raises(PublicError, match="interrompida"):
        geography.search("worldbank", TERM, cancelled=lambda: bool(mock_api[1]))
    assert len(mock_api[1]) == 1
