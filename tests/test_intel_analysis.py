"""Regras analíticas da V3: graduação, credibilidade, linguagem estimativa, reprodução e ACH."""

from server.intel import analysis, sources


def item(number, provider, title, text="", host="", grade=None, published="2026-11-01", kind="notícia", facts=(), data=None):
    return dict(number=number, provider=provider, title=title, text=text or title, host=host, url="https://" + (host or "x.org") + "/",
                grade=grade or analysis.grade(provider, host), published=published, kind=kind, facts=list(facts), data=data or {})


def test_grades_follow_source_registry_and_official_feeds():
    assert analysis.grade("kev") == "A" and analysis.grade("hackernews") == "D"
    assert analysis.grade("feed", "filestore.fortinet.com", ["fortinet.com"]) == "B"
    assert analysis.grade("feed", "blog-de-terceiro.com", ["fortinet.com"]) == sources.SOURCES["feed"]["grade"]
    assert analysis.grade("desconhecida") == "F"


def test_same_family_never_confirms_itself():
    wikidata = item(1, "wikidata", "Aurora")
    wikipedia = item(2, "wikipedia", "Aurora")
    assert analysis.family(wikidata) == analysis.family(wikipedia)
    assert analysis.credibility([wikidata, wikipedia]) == 3
    news = item(3, "gdelt_doc", "Aurora", data={"host": "jornal.com.br"})
    assert analysis.credibility([wikidata, news]) == 1


def test_estimative_language_is_monotonic_with_credibility():
    order = ["quase certo", "muito provável", "provável", "chance equilibrada", "improvável", "não avaliável"]
    words = [analysis.likelihood(c, "A")[0] for c in (1, 2, 3, 4, 6)]
    assert [order.index(w) for w in words] == sorted(order.index(w) for w in words)
    assert analysis.likelihood(1, "A") == ("quase certo", "alta")
    assert analysis.likelihood(1, "C")[0] == "muito provável"


def test_echoed_headlines_count_as_one_origin():
    mission = dict(target="Aurora Redes")
    same = "Aurora Redes confirma falha explorada em firewalls AuroraOS"
    items = [item(1, "gdelt_doc", same, data={"host": "a.com"}), item(2, "gdelt_doc", same, data={"host": "b.com"}),
             item(3, "gdelt_doc", "Aurora Redes anuncia aquisição da Aurora Labs", data={"host": "c.com"})]
    groups = analysis.claims(mission, items)
    echoed = next(g for g in groups if g["echoed"])
    assert echoed["independent"] == 1 and echoed["sources"] == [1, 2]


def test_ach_prefers_least_inconsistent_hypothesis_and_respects_owner_rating():
    mission = dict(target="Aurora", hypotheses=["falha explorada por ransomware", "falha sem exploração confirmada"])
    items = [item(1, "kev", "Falha explorada por ransomware em AuroraOS", grade="A"),
             item(2, "gdelt_doc", "Falha no AuroraOS: não há exploração por ransomware confirmada", data={"host": "j.com"})]
    matrix = analysis.ach(mission, items, {})
    assert len(matrix["scores"]) == 2 and matrix["rows"]
    first = next(r for r in matrix["rows"] if r["item"] == 1)["cells"]
    second = next(r for r in matrix["rows"] if r["item"] == 2)["cells"]
    assert first[0]["rating"] == "C" and first[1]["rating"] == "I"
    assert second[0]["rating"] == "I" and second[1]["rating"] == "C"
    owned = analysis.ach(mission, items, {(1, 0): "I"})
    cell = next(r for r in owned["rows"] if r["item"] == 1)["cells"][0]
    assert cell == {"rating": "I", "origin": "proprietário"}
    assert analysis.ach(dict(target="x", hypotheses=["só uma"]), items, {}) is None


def test_exposure_ranks_kev_ransomware_and_epss():
    items = [item(1, "kev", "a", data={"cve": "CVE-2026-0001", "ransomware": True, "added": "2026-12-01", "product": "P"}),
             item(2, "kev", "b", data={"cve": "CVE-2020-0002", "ransomware": False, "added": "2021-01-01", "product": "P"}),
             item(3, "nvd", "c", data={"cve": "CVE-2026-0003", "cvss": 9.8}),
             item(4, "epss", "d", kind="probabilidades EPSS", data={"scores": {"CVE-2020-0002": {"epss": 0.7, "percentile": 0.99}}})]
    e = analysis.exposure(items)
    assert [r["cve"] for r in e["rows"]] == ["CVE-2026-0001", "CVE-2020-0002", "CVE-2026-0003"]
    assert (e["kev"], e["ransomware"], e["critical"], e["epss_high"], e["kev_recent"]) == (2, 1, 1, 1, 1)


def test_judgments_lead_with_exposure_before_profile_facts():
    mission = dict(target="Aurora", target_type=sources.ORG, hypotheses=[], requirements=[])
    items = [item(1, "wikidata", "Aurora", facts=[("sede", "Campinas")]),
             item(2, "kev", "catálogo", kind="catálogo KEV", data={"total": 3, "matched": 1}),
             item(3, "kev", "a", data={"cve": "CVE-2026-0001", "ransomware": True, "added": "2026-12-01"})]
    result = analysis.assess(mission, items)
    assert result["judgments"][0]["text"].startswith("É quase certo que ao menos 1 vulnerabilidades")
    assert any("sede" in j["text"] or "Campinas" in j["text"] for j in result["judgments"][1:])
    assert all(n["type"] != "pessoa" for n in result["entities"])


def test_wikidata_annual_values_prefer_most_recent_year():
    from server.intel import sources

    def claim(amount, year):
        return {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"value": {"amount": amount}}},
                "qualifiers": {"P585": [{"datavalue": {"value": {"time": f"+{year}-01-01T00:00:00Z", "precision": 9}}}]}}

    values = sources._wd_values({"P2139": [claim("+1000", "2015"), claim("+6000", "2025"), claim("+3000", "2020")]})
    assert [v[2] for v in values] == ["2025", "2020", "2015"]
