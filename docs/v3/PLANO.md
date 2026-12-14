# Plano da V3 · Inteligência e contrainteligência

Pedido do proprietário em 12/12/2026: aplicar integralmente a área de inteligência e contrainteligência da documentação fundadora (seções 01 e 09), com foco em OSINT robusto, tarefas persistidas por longos períodos até o objetivo, remoção do roteiro genérico (exemplo Horizonte e NASA) e validação final real com um alvo escolhido.

## Escopo

- **Missões de inteligência duráveis.** Alvo tipado (organização, evento ou tema, tecnologia, ativo próprio), objetivo, requisitos de inteligência (PIR), hipóteses, fontes, cadência de monitoramento, número máximo de rodadas, prazo e orçamento de requisições. A prévia local mostra exatamente o que será consultado. A autorização é selada por HMAC e por SHA-256 do escopo.
- **Rodadas na fila existente.** Cada rodada é uma operação `intel` com etapas persistidas: conferir escopo, coletar por fonte, analisar, julgar e relatar. O agendador do worker cria a próxima rodada quando chega a hora e encerra a missão por critério atendido, limite de rodadas, prazo, orçamento ou ação do proprietário. Sobrevive a reinícios, pausa, cancelamento e parada de emergência.
- **Coleta OSINT pública e impessoal.** Wikidata, Wikipedia, RDAP, Wayback Machine, CISA KEV, NVD, EPSS, GDELT DOC (artigos, volume e tom), Hacker News, feeds RSS/Atom indicados pelo proprietário e os conectores da V2 (Crossref, OpenAlex, Europe PMC, Câmara, IBGE, BCB, Ipea, Arquivo.pt). Destinos fixos por adaptador, transporte restrito da V2, intervalos por fonte, limite global por hora e orçamento por missão.
- **Análise profissional.** Normalização e deduplicação, graduação de fontes no padrão Almirantado (A–F) e credibilidade da informação (1–6), extração de entidades sem pessoas, grafo de relações, linha do tempo, corroboração por fontes independentes, contradições, avaliação dos PIR, matriz ACH (Heuer) com ajuste do proprietário, julgamentos-chave com linguagem estimativa e lacunas que orientam a próxima rodada.
- **Contrainteligência.** Indicadores de engano e desinformação (reprodução circular, fonte única, contradições, anomalias temporais, picos de cobertura, conteúdo alterado entre rodadas, domínios imitadores, texto com instruções). Exposição de ativos próprios somente após prova de controle por registro TXT: DNS de e-mail (SPF, DMARC), CAA, certificados públicos (CT), registro e expiração, cabeçalhos de segurança. Higiene de metadados dos documentos do projeto.
- **Produto de inteligência.** Relatório com BLUF, julgamentos-chave e confiança, PIR, perfil, exposição, linha do tempo, entidades, indicadores de contrainteligência, ACH, lacunas, próximos passos de coleta e anexo de fontes com grau, data de coleta e hash. Exportação Markdown e JSON.

## Fronteiras mantidas

- Pessoas não são alvo. O alvo resolvido como ser humano no Wikidata (P31 = Q5) bloqueia a missão. Nomes de pessoas não são extraídos para o grafo. Dados de contato são minimizados.
- Sem varredura, enumeração ativa ou contato com sistemas de terceiros. Certificados, DNS e cabeçalhos só para ativos próprios verificados.
- Fontes não comandam ações. Consultas derivadas (EPSS a partir de CVEs coletados) usam destino fixo e identificadores validados, declarados na prévia.
- Sem chamadas pagas. IA local opcional para a síntese, com conferência de citações e números.

## Validação

Testes unitários sem rede (dados sintéticos), testes de interface com repetição local, ensaio real em base descartável com alvo público (organização), reinício no meio da missão, capturas desktop e celular, e execução final no app principal após backup verificado.
