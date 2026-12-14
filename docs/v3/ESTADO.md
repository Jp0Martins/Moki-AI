# Moki V3 · Inteligência e contrainteligência

Atualizado em 12/12/2026. Pedido do proprietário: aplicar integralmente a área de inteligência e contrainteligência da documentação fundadora, com OSINT robusto, tarefas persistidas até o objetivo, sem o roteiro genérico (Horizonte/NASA) e com validação final real. Nenhuma chamada paga; a chave OpenAI não foi lida. V1 em `v1-local-f895589`; V2 preservada no histórico Git.

## O que a V3 entrega

- **Missões de inteligência duráveis** para organização, evento ou tema, tecnologia ou produto e ativo próprio. Objetivo, requisitos de inteligência (até 8), hipóteses concorrentes (2 a 5), domínios, produtos, CVEs e feeds oficiais. Rodada única ou monitoramento (1 h a semanal), até 30 rodadas, prazo de até 90 dias, encerramento automático quando os requisitos são respondidos.
- **Prévia e autorização**: cada coleta, o teto por rodada e no total e os avisos aparecem antes do envio; a autorização é assinada, expira em 15 minutos, vale uma vez e sela o escopo por SHA-256.
- **Persistência**: cada rodada é uma operação da fila durável. Pausa, retomada, encerramento, coleta imediata, parada de emergência, reinício do serviço e queda do worker no meio da rodada foram exercitados.
- **OSINT**: Wikidata, Wikipedia (en e pt), RDAP, Wayback, CISA KEV (cache de 6 h), NVD, EPSS, GDELT (artigos, volume e tom, com retorno pela API de contexto), Hacker News, feeds oficiais e as fontes da V2 (OpenAlex, Crossref, Europe PMC, Câmara, IBGE, BCB, Ipea, Arquivo.pt). Ativo próprio: DNS de e-mail, CAA, Certificate Transparency e cabeçalhos, somente com prova TXT.
- **Análise**: graus do Almirantado (A–F) e credibilidade (1–6), famílias de fontes, perfil com contradições, alegações com detecção de reprodução, cronologia, picos de cobertura e tom, exposição (KEV, ransomware, CVSS, EPSS), entidades e relações sem pessoas, requisitos padrão e do proprietário (raízes pt/en), matriz ACH com escopo, polaridade e ajuste manual, julgamentos com linguagem estimativa, lacunas e BLUF.
- **Contrainteligência**: reprodução circular, fonte única, contradições, possíveis domínios imitadores, picos atípicos, conteúdo alterado entre rodadas, texto com padrões de instrução, exposição do ativo próprio e higiene de metadados de documentos do projeto (processo isolado).
- **Produto**: relatório Markdown (BLUF, julgamentos, requisitos, alertas, perfil, exposição, contrainteligência, alegações, cronologia, entidades, ACH, lacunas, metodologia e anexo de fontes com grau, datas e SHA-256), exportação JSON com conferência de integridade e síntese opcional por IA local conferida.
- **Interface**: página Inteligência (missões, ativos próprios, graduação das fontes), assistente com prévia, painel da missão em nove seções, item com metadados e hash, desktop e celular.
- **Roteiro genérico removido**: o botão Explorar exemplo, a importação da NASA e o ensaio de temas fixos saíram. O caso Horizonte ficou apenas como base da suíte (`MOKI_TEST_SEED=1`).

Arquitetura: [intel-v3](../architecture/intel-v3.md). Plano: [PLANO](PLANO.md). Limitações: [KNOWN_ISSUES](../KNOWN_ISSUES.md).

## Validações de 12/12/2026

| Verificação | Resultado |
| --- | --- |
| Suíte Python (`pytest`) | 1133 aprovados, 10 ignorados (dependem de recursos ausentes, como na V2) |
| Lint (`ruff`) | Sem apontamentos |
| Interface, Chromium, WebKit e Firefox (`scripts/testar-navegadores.sh`) | 105 aprovados, incluindo fluxo completo de missão, ativo próprio, parada de emergência e axe |
| Ensaio OSINT real (Fortinet) | 2 rodadas, 44 consultas, 210 itens, 7 de 7 requisitos, reinício recuperado, 0 falhas de interface. Veja [testing/v3](../testing/v3/README.md) |
| Cópia de segurança do banco principal | Criada e verificada por restauração isolada antes da migração |
| Migração do banco principal | Integridade ok, contagens preservadas (3 projetos, 6 documentos, 2 operações, 2 relatórios, 28 evidências), 9 tabelas de inteligência criadas |
| Originais (`docs/development/originais.sha256`) | 5 de 5 conferem |
| Consumo pago | US$ 0. A chave OpenAI não foi lida |

## Não validado

- Ativo próprio com domínio real: só com respostas sintéticas.
- Monitoramento contínuo por dias: a cadência foi exercitada por agendamento e "Coletar agora", não por 24 h reais.
- Qualidade semântica da análise em outros alvos: só a Fortinet foi ensaiada ao vivo. Os julgamentos são regras estruturais e exigem revisão humana.

## Bloqueios mantidos

Implantação e HomeLab continuam bloqueados até aprovação do proprietário. Em 14/12/2026 o proprietário autorizou a publicação do código-fonte em `github.com/Jp0Martins/Moki-AI` (commit único, sem o histórico local). O app principal roda em loopback (`http://127.0.0.1:8765/moki/`).

