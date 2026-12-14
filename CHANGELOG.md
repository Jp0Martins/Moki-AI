# Histórico do Moki

## 3.1.0 · Reatualização da inteligência · 13/12/2026

- Doutrina reancorada em **autorização** (não mais "impessoal"): cada missão declara alvo, objetivo, escopo e base de autorização (ativo próprio por TXT, ou atestação registrada). Visão final em [`docs/intel/VISAO.md`](docs/intel/VISAO.md); limites em [`docs/security/limites.md`](docs/security/limites.md).
- **Criação de missão simples**: alvo e objetivo na frente; campos técnicos recolhidos em "Detalhes avançados" com dicas explicativas (ícone `i`) em linguagem simples.
- **Acervo da missão** (`intel_archive`): a IA guarda as fontes A/B que embasam julgamentos e requisitos; o usuário adiciona links e notas, remove item a item, e apagar a missão remove todo o acervo e dados de inteligência (operações e livro financeiro preservados).
- **Arsenal de ferramentas** declarado e inerte (`server/intel/tools.py`): catálogo MIT/permissivo (subfinder, nuclei, amass, naabu, maigret, sherlock, SpiderFoot; Nmap/Shodan marcados) com detecção de binário por `shutil.which`, gate por autorização e **execução desligada** (`GET /intel/tools`). Nenhuma varredura é disparada.
- **Projeto → missão** explícito na visão global: missões agrupadas por projeto.
- Abertura passa a usar o logo principal (Moki de boca aberta). 1144 testes nativos, 37 Chrome. Backup conferido antes da migração do banco.

## 3.0.0 · Inteligência e contrainteligência · 12/12/2026

- Missões de inteligência duráveis (organização, tema, tecnologia, ativo próprio) com prévia assinada, escopo selado, rodadas na fila, monitoramento por cadência, pausa, retomada, coleta imediata, encerramento por critério, prazo ou teto e parada de emergência.
- OSINT público: Wikidata, Wikipedia, RDAP, Wayback, CISA KEV, NVD, EPSS, GDELT (com retorno pela API de contexto), Hacker News, feeds oficiais e as fontes da V2. Ativo próprio (DNS, CAA, CT, cabeçalhos) somente com prova TXT.
- Análise: graus do Almirantado, credibilidade, famílias de fontes, contradições, reprodução, cronologia, exposição, entidades sem pessoas, requisitos com raízes pt/en, ACH com ajuste manual, julgamentos estimativos, lacunas e BLUF. Produto em Markdown e JSON, síntese local conferida.
- Contrainteligência: engano, imitação, conteúdo alterado, picos de cobertura e higiene de metadados de documentos.
- Remoção do exemplo Horizonte, da importação NASA e do roteiro genérico de ensaio; novo ensaio OSINT real (`scripts/ensaio-osint.mjs`).
- Cópia de segurança confere hashes de itens e avaliações de inteligência.

## 2.0.0 · Pesquisa pública validada localmente · 12/12/2026

- Pesquisa web com prévia local e consentimento por consulta, plano assinado, fila durável, reservas persistidas, limites de frequência e exportação JSON. Doze fontes configuráveis, incluindo SIDRA, IBGE, Câmara, BCB, Crossref, Europe PMC, OpenAlex, Ipea, Arquivo.pt, GDELT, Banco Mundial e leitor de artigo HTTPS.
- Biblioteca do projeto: recortes de todas as pesquisas em cronologia por coleta ou publicação, com busca, filtros, marcação de versões e retorno à pesquisa de origem.
- Respostas determinísticas para população (com variação entre estimativas) e série mensal do IPCA, com IA local opcional apenas onde agrega. Conversa dirigida sobre um ou dois recortes com conferência de referências e valores.
- OpenAlex como índice bibliográfico anônimo e CC0, com avisos de retratação visíveis e deduplicação por DOI com a Crossref. IPCA-15 distinguido da série fixa do SIDRA.
- Leitor endurecido contra acesso restrito declarado e texto oculto; diretivas de editores respeitadas também no cabeçalho. Lista de recusas ampliada contra identificação de pessoas e levantamentos de segurança.
- Validação com 1087 testes nativos, suíte web em três motores, ensaio público ao vivo com 26 capturas e Compose descartável com imagens reconstruídas. Zero consumo de API paga. [Estado](docs/v2/ESTADO.md), [resultados](docs/TEST_REPORT.md) e [limitações](docs/KNOWN_ISSUES.md).

Versão para avaliação local. Publicação e implantação permanecem bloqueadas até autorização do proprietário.

## 1.0.0 · Candidata local · 12/12/2026

- Primeira versão navegável no Mac com abertura pelo Finder, sessão local, aparência clara e escura, ícones, quatro poses e guia ilustrado de avaliação.
- Projetos com objetivos, instruções, memória, conversas persistentes, originais e busca com contexto do projeto. Respostas com trechos consultáveis e ação de transformar uma pergunta em objetivo.
- Inferência no Mac por MLX, OpenAI opcional sob confirmação individual, chave no Chaves e teto operacional de US$ 4,50 para a V1.
- Fila durável, planos finitos e reutilizáveis, pausa, cancelamento, parada de emergência e retorno a operações em aberto a partir do início.
- Pesquisa em até oito fontes, análise de divergências, síntese e revisão local opcionais, evidências vinculadas, relações, grafo, linha de coleta e relatórios em Markdown.
- Laboratório de verificação de configurações por amostra autorizada e opção de importar comunicados da NASA. Registro de dez capacidades integradas.
- Isolamento de processamento, acompanhamento de recursos e auditoria. Cópia consistente com prova de restauração e exportação de fontes sem dados privados.
- Validação em três motores de navegador, instalação limpa e recuperação após reinício. [Resultados](docs/TEST_REPORT.md) e [limitações](docs/KNOWN_ISSUES.md).

Esta versão é destinada à avaliação local. Publicação e integração ao Martins HomeLab dependem de autorização posterior.
