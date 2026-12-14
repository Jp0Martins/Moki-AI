"""Catálogo inerte do arsenal: unicidade, metadados e portão de autorização."""

from server.intel import tools


def test_registry_is_consistent():
    ids = [t.id for t in tools.TOOLS]
    assert len(ids) == len(set(ids)), "ids de ferramenta devem ser únicos"
    expected = {"spiderfoot", "subfinder", "nuclei", "amass", "naabu", "maigret", "sherlock", "nmap", "shodan"}
    assert set(ids) == expected
    for t in tools.TOOLS:
        assert t.kind in ("passive", "active")
        assert t.needs_scope is True
        if t.kind == "active":
            assert t.binary, f"{t.id} ativo precisa de binário"
            assert t.needs_active_auth is True


def test_shodan_is_api_only_and_passive():
    shodan = next(t for t in tools.TOOLS if t.id == "shodan")
    assert shodan.binary is None
    assert shodan.kind == "passive"
    assert shodan.needs_active_auth is False


def test_nmap_is_not_permissive():
    nmap = next(t for t in tools.TOOLS if t.id == "nmap")
    assert nmap.permissive is False
    assert nmap.license == "NPSL"


def test_permissive_tools_are_mit_or_apache():
    for t in tools.TOOLS:
        if t.permissive:
            assert "MIT" in t.license or "Apache" in t.license


def test_available_reports_installed_without_executing():
    assert tools.EXECUTION_IMPLEMENTED is False
    catalog = tools.available()
    assert len(catalog) == len(tools.TOOLS)
    by_id = {c["id"]: c for c in catalog}
    for c in catalog:
        assert isinstance(c["installed"], bool)
    # shodan é só API: nunca marcado como instalado por binário
    assert by_id["shodan"]["api_only"] is True
    assert by_id["shodan"]["installed"] is False
    assert by_id["subfinder"]["api_only"] is False


def test_arm_requires_authorization():
    assert tools.arm(False, False) == []


def test_arm_passive_with_any_authorization():
    passive = {t.id for t in tools.TOOLS if not t.needs_active_auth}
    for verified, attest in ((True, False), (False, True), (True, True)):
        armed = set(tools.arm(verified, attest))
        assert passive <= armed, f"passivas devem estar liberadas para ({verified},{attest})"


def test_arm_active_only_with_authorization():
    active = {"nuclei", "nmap", "naabu"}
    assert active.isdisjoint(tools.arm(False, False))
    assert active <= set(tools.arm(True, False))
    assert active <= set(tools.arm(False, True))
