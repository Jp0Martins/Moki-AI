"""Catálogo inerte do arsenal OSINT/reconhecimento da V3.

Este módulo apenas **declara** as ferramentas que o Moki poderá orquestrar e
**decide quais ficam liberadas** conforme a base de autorização da missão
(ativo próprio comprovado ou atestação de permissão registrada). Ele não executa
nenhuma ferramenta: não abre subprocesso, não dispara varredura, não toca a rede.
A detecção de instalação usa apenas `shutil.which`, que localiza o binário no PATH
sem executá-lo.

Ligar a execução de verdade (rodar subfinder/nuclei/nmap contra um alvo real) é um
passo futuro, feito só com o proprietário presente e um alvo autorizado. Enquanto
`EXECUTION_IMPLEMENTED` for False, este catálogo é consultivo e serve ao plano e à
interface, nunca à coleta ativa.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass

# Enquanto False, nenhuma ferramenta deste catálogo é executada pelo sistema.
EXECUTION_IMPLEMENTED = False


@dataclass(frozen=True)
class Tool:
    """Descritor imutável de uma ferramenta do arsenal. Puro metadado."""

    id: str
    name: str
    license: str
    permissive: bool  # True só para MIT/Apache-2.0; NPSL/AGPL/GPL => False
    kind: str  # 'passive' | 'active'
    binary: str | None  # None para ferramentas só de API (ex.: shodan)
    needs_scope: bool  # sempre True: exige escopo declarado
    needs_active_auth: bool  # True para varredura ativa
    url: str
    summary: str


TOOLS: tuple[Tool, ...] = (
    Tool(
        id="spiderfoot",
        name="SpiderFoot",
        license="MIT",
        permissive=True,
        kind="passive",
        binary="sf.py",
        needs_scope=True,
        needs_active_auth=False,
        url="https://github.com/smicallef/spiderfoot",
        summary="Automação de OSINT e mapeamento de superfície com 200+ módulos; muitos pedem chave de API.",
    ),
    Tool(
        id="subfinder",
        name="subfinder",
        license="MIT",
        permissive=True,
        kind="passive",
        binary="subfinder",
        needs_scope=True,
        needs_active_auth=False,
        url="https://github.com/projectdiscovery/subfinder",
        summary="Descobre subdomínios por fontes passivas, sem tocar o alvo.",
    ),
    Tool(
        id="amass",
        name="OWASP Amass",
        license="Apache-2.0",
        permissive=True,
        kind="passive",
        binary="amass",
        needs_scope=True,
        needs_active_auth=False,
        url="https://github.com/owasp-amass/amass",
        summary="Mapeia a superfície externa e enumera subdomínios por fontes abertas.",
    ),
    Tool(
        id="maigret",
        name="Maigret",
        license="MIT",
        permissive=True,
        kind="passive",
        binary="maigret",
        needs_scope=True,
        needs_active_auth=False,
        url="https://github.com/soxoj/maigret",
        summary="Monta um dossiê a partir de um nome de usuário, sem chave de API.",
    ),
    Tool(
        id="sherlock",
        name="Sherlock",
        license="MIT",
        permissive=True,
        kind="passive",
        binary="sherlock",
        needs_scope=True,
        needs_active_auth=False,
        url="https://github.com/sherlock-project/sherlock",
        summary="Procura um nome de usuário em muitas redes sociais.",
    ),
    Tool(
        id="shodan",
        name="Shodan",
        license="API comercial",
        permissive=False,
        kind="passive",
        binary=None,
        needs_scope=True,
        needs_active_auth=False,
        url="https://www.shodan.io",
        summary="Consulta passiva de dados já públicos da varredura da internet; só por API (tem camada gratuita).",
    ),
    Tool(
        id="nuclei",
        name="Nuclei",
        license="MIT",
        permissive=True,
        kind="active",
        binary="nuclei",
        needs_scope=True,
        needs_active_auth=True,
        url="https://github.com/projectdiscovery/nuclei",
        summary="Varredura por templates que envia requisições ao alvo; exige autorização ativa.",
    ),
    Tool(
        id="naabu",
        name="naabu",
        license="MIT (conferir)",
        permissive=True,
        kind="active",
        binary="naabu",
        needs_scope=True,
        needs_active_auth=True,
        url="https://github.com/projectdiscovery/naabu",
        summary="Varredura de portas que toca o alvo; exige autorização ativa.",
    ),
    Tool(
        id="nmap",
        name="Nmap",
        license="NPSL",
        permissive=False,
        kind="active",
        binary="nmap",
        needs_scope=True,
        needs_active_auth=True,
        url="https://nmap.org",
        summary="Descoberta de rede e serviços que envia pacotes ao alvo; exige autorização ativa.",
    ),
)


def available() -> list[dict]:
    """Lista o catálogo com um flag `installed` (via shutil.which, sem executar nada)."""
    out: list[dict] = []
    for t in TOOLS:
        api_only = t.binary is None
        installed = False if api_only else shutil.which(t.binary) is not None
        out.append(
            {
                "id": t.id,
                "name": t.name,
                "license": t.license,
                "permissive": t.permissive,
                "kind": t.kind,
                "binary": t.binary,
                "needs_scope": t.needs_scope,
                "needs_active_auth": t.needs_active_auth,
                "url": t.url,
                "summary": t.summary,
                "api_only": api_only,
                "installed": installed,
            }
        )
    return out


def arm(verified_asset: bool, attestation: bool) -> list[str]:
    """Portão puro: quais ferramentas ficam liberadas para a base de autorização dada.

    Sem autorização alguma (nenhum ativo comprovado e nenhuma atestação), nada é
    liberado. Havendo qualquer autorização, as ferramentas passivas ficam liberadas.
    As ferramentas ativas (varredura que toca o alvo) só ficam liberadas quando há
    ativo próprio comprovado ou atestação de permissão — nunca sem nenhum dos dois.
    """
    authorized = bool(verified_asset) or bool(attestation)
    if not authorized:
        return []
    return [t.id for t in TOOLS if not t.needs_active_auth or verified_asset or attestation]
