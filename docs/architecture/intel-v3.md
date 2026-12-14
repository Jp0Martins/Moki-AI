# Arquitetura da V3 · Missões de inteligência

## Fluxo

```
Assistente (web/src/views/Intel.tsx)
  └─ POST /intel/plan ── missions.check → plano: tarefas, teto por rodada, avisos
       └─ prévia assinada (HMAC, 15 min, uso único) exibida ao proprietário
  └─ POST /intel/start ── confere assinatura e campos → intel_missions (scope_sha256)
Worker (operations.work)
  └─ missions.schedule (a cada 2 s, se a fila está ociosa e sem pausa de emergência)
       └─ operação kind=intel + intel_rounds, quando next_round ≤ agora
  └─ operations.tick → engine.perform / engine.finish por etapa
       intel_scope   confere escopo selado e etapas idênticas ao plano
       intel_collect coletor da fonte → get() com portão por consulta → itens
       intel_analyze analysis.assess sobre o acervo atual → intel_assessments
       intel_brief   IA local opcional, conferida por grounded()
       intel_report  report.markdown → reports; missions.after_round
```

## Módulos

| Arquivo | Papel |
| --- | --- |
| `server/intel/sources.py` | Registro das fontes (hosts fixos, graus, intervalos, consultas por tarefa) e coletores puros. Cada coletor recebe `get()` do motor e nunca abre a rede por conta própria. |
| `server/intel/missions.py` | Validação do pedido, recusa de pessoas e de ações ofensivas, plano de tarefas, prévia assinada, criação, agendador, critérios de parada e sinais (pausar, retomar, encerrar, coletar agora). Ativos próprios e token TXT. |
| `server/intel/engine.py` | Execução das etapas. Portão por consulta: arrendamento válido, missão ativa, fonte ligada, teto da missão, 240 consultas por hora no total e intervalo mínimo por fonte, registrados em `intel_access` antes do GET. Cache do KEV por 6 h. Deduplicação por identidade, versões quando o conteúdo muda, alertas, bloqueio de pessoa. |
| `server/intel/analysis.py` | Avaliação determinística: graus do Almirantado, famílias de fontes, credibilidade 1–6, linguagem estimativa, perfil com contradições, alegações e reprodução, linha do tempo, cobertura e picos, exposição (KEV, NVD, EPSS), entidades sem pessoas, indicadores de contrainteligência, requisitos (padrão e do proprietário, com raízes pt/en), ACH com escopo e polaridade, julgamentos, lacunas e BLUF. |
| `server/intel/report.py` | Produto de inteligência em Markdown com todo texto externo escapado. |
| `server/intel/routes.py` | API autenticada: índice, prévia, início, detalhe, sinais, ACH, reavaliação sem rede, exportação JSON com conferência de integridade, ativos e higiene de metadados. |
| `server/intel/replay.py` | Respostas sintéticas do alvo fictício Aurora Redes para testes sem rede (`MOKI_BLOCK_PUBLIC=1` e `MOKI_INTEL_REPLAY=sintetico`). |
| `server/capabilities/hygiene.py` | Higiene de metadados no processo isolado do parser (sandbox do macOS, sem rede). |
| `server/public_http.py` | Transporte restrito da V2 ampliado: API com limite de 8 MiB e 45 s, feeds com robots.txt, leitura de cabeçalhos de ativo próprio e erro dedicado para HTTP 429/503. |
| `server/intel/tools.py` | Catálogo **inerte** do arsenal OSINT/recon (subfinder, nuclei, amass, naabu, maigret, sherlock, SpiderFoot, Nmap, Shodan). Declara licença, tipo passivo/ativo e binário; detecta presença por `shutil.which` sem executar. `arm(verified_asset, attestation)` é um gate puro; `EXECUTION_IMPLEMENTED=False`. Servido em `GET /intel/tools`. |
| Acervo (`intel_archive`) | `POST/DELETE {projeto}/intel/{mid}/archive`: o usuário guarda links e notas e remove item a item; a IA guarda as fontes A/B que embasam julgamentos e requisitos (`engine._curate`). `DELETE {projeto}/intel/{mid}` apaga a missão e todos os dados de inteligência; operações e o livro financeiro (`calls`) são preservados. |

## Dados (SQLite, aditivo, `user_version` 1)

`intel_missions`, `intel_rounds`, `intel_items` (texto, SHA-256, grau, fatos, versão anterior), `intel_access` (cada consulta reservada), `intel_assessments` (avaliação e SHA-256), `intel_alerts`, `intel_ratings` (ajustes ACH), `intel_cache` (KEV), `intel_assets` (domínios e prova TXT) e `intel_archive` (acervo curado pela IA e pelo usuário). A cópia de segurança confere os hashes dos itens e das avaliações.

## Garantias

- A IA não escolhe destinos nem aciona coletas. Hosts são fixos por fonte; feeds e domínios vêm da autorização; consultas derivadas (EPSS) usam só CVEs validados.
- O escopo é selado (`scope_sha256`) e conferido a cada etapa; etapas divergentes do plano falham.
- Consultas são contadas antes do envio e respeitam teto, limite global e intervalo mesmo após reinícios.
- Pessoas não são alvo nem entidade. DNS, CT e cabeçalhos exigem prova de controle do domínio.

> **Direção (em revisão para a próxima versão).** As duas últimas garantias descrevem o comportamento **como construído na V3**. A nova visão (`docs/intel/VISAO.md`) troca a âncora: de "impessoal e só domínio próprio" para "autorização declarada e registrada". Nela a IA pode escolher fontes e ferramentas dentro do escopo, pessoas passam a ser entidade válida sob autorização, e o portão deixa de ser só a prova TXT para incluir a atestação de permissão. O limite de taxa, a selagem de escopo e a defesa contra injeção permanecem. A troca ainda não está implementada no código (`missions.py`/`engine.py` ainda recusam pessoa e ação ofensiva).
