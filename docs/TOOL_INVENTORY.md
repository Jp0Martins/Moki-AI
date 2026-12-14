# Inventário de capacidades do Moki

Em 12/12/2026, o [catálogo da aplicação](../server/capabilities/catalog.py) contém 35 entradas. Dez têm execução homologada no Mac. As 25 restantes documentam alternativas e limites. A classe indica a forma de acesso, enquanto o estado informa se há um adaptador executável na V1.

- **A, local**. Software gratuito sem conta. Instalação com as dependências do projeto. Uso de CPU, memória e disco do Mac.
- **B, pública**. Acesso público sem chave previsto para o recorte indicado. Sem coleta durante operações. A única importação externa é manual e opcional. A política do publicador e os direitos do material continuam aplicáveis.
- **C, autenticada**. Exige conta e credencial, mesmo em plano gratuito. Nenhuma conta foi criada. Recursos pagos requereriam avaliação separada.
- **D, comercial**. Serviço sujeito a pagamento. Integrações comerciais permanecem desligadas, ressalvada a autorização específica da IA.

As [ferramentas locais](research/tools.md) recebem bytes ou texto, com escopo definido pelo Core. Nenhuma executa comandos, abre um navegador ou acessa endereços informados por um documento. As URLs abaixo são referências manuais. As indicações de licença correspondem à edição ou ao repositório consultado. Regras, marcas, bases, anexos e outros componentes podem ter termos diferentes.

## Como utilizar

1. Verifique se a análise desejada está ativa em Ferramentas. Em um projeto, importe uma fonte de até 4 MiB. O Moki seleciona o extrator pelo formato.
2. Selecione até oito documentos do projeto em uma operação de pesquisa. Descreva a pergunta. A análise leva o objetivo em conta para ordenar os trechos.
3. Para verificar uma amostra de configuração, importe `headers.json` ou `package.json`, selecione o laboratório e autorize o uso do material. Veja os [exemplos e resultados esperados](research/tools.md#laboratório-de-configuração).
4. Confira os localizadores e o original antes de promover uma alegação a conclusão. As operações produzem evidências locais mesmo sem IA.

## V3 — Fontes de inteligência (missões)

Em 12/12/2026, a V3 acrescenta 13 coletores de inteligência às fontes da V2 (OpenAlex, Crossref, Europe PMC, Câmara, IBGE, BCB, Ipea, Arquivo.pt e GDELT de manchetes, que entram nas missões com graduação própria). Todas as consultas passam pelo transporte restrito (HTTPS, DNS fixado, sem redirecionamentos, hosts fixos por fonte), pela prévia com autorização assinada, pelo teto da missão, pelo limite global de 240 consultas por hora e pelo intervalo mínimo por fonte. Nenhuma exige conta ou chave. A coluna Grau é a confiabilidade da fonte na escala do Almirantado (A a F), usada na avaliação.

| Fonte | Grau | Finalidade | Licença ou termos | Limites |
| --- | --- | --- | --- | --- |
| [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access) | C | Identificar a entidade e reunir fatos estruturados (sede, fundação, setor, controladas, site oficial). | CC0 1.0 | 3 consulta(s) por tarefa, intervalo mínimo de 1.5 s. Base colaborativa. Pode estar desatualizada ou incompleta. Pessoas não são aceitas como alvo. |
| [Wikipedia](https://www.mediawiki.org/wiki/API:Extracts) | C | Resumo enciclopédico do verbete em inglês ou português. | CC BY-SA 4.0 · atribuição ao verbete | 1 consulta(s) por tarefa, intervalo mínimo de 1.5 s. Introdução do verbete. Texto colaborativo, sujeito a edições. |
| [RDAP · registro de domínios](https://www.icann.org/rdap) | A | Datas de registro e expiração, registrador, servidores de nomes e DNSSEC do domínio declarado. | Termos de cada registro | 1 consulta(s) por tarefa, intervalo mínimo de 3 s. Somente domínios de TLDs com servidor RDAP fixado. Contatos e titulares são descartados. |
| [Internet Archive · Wayback](https://archive.org/help/wayback_api.php) | B | Primeira e última captura arquivada do domínio declarado. | Termos do Internet Archive | 2 consulta(s) por tarefa, intervalo mínimo de 3 s. Disponibilidade da captura mais próxima. Não comprova a data de criação do site. |
| [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | A | Vulnerabilidades com exploração confirmada, uso em ransomware e prazo de correção. | CC0 1.0 · catálogo público da CISA | 1 consulta(s) por tarefa, intervalo mínimo de 10 s. Catálogo completo baixado no máximo a cada seis horas e filtrado localmente por fabricante ou produto. |
| [NVD · NIST](https://nvd.nist.gov/developers/vulnerabilities) | A | CVEs publicados nos últimos 120 dias que mencionam o termo e o total histórico. | Domínio público · NIST | 2 consulta(s) por tarefa, intervalo mínimo de 7 s. Busca por palavra-chave nas descrições. Pode incluir menções indiretas. Sem chave de API. |
| [FIRST · EPSS](https://www.first.org/epss/api) | B | Probabilidade estimada de exploração nos próximos 30 dias para os CVEs coletados. | Uso livre com atribuição ao FIRST | 1 consulta(s) por tarefa, intervalo mínimo de 2 s. Consulta derivada só com identificadores CVE validados. Modelo estatístico, não confirma exploração. |
| [GDELT · Cobertura de 3 meses](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) | C | Artigos, volume diário e tom da cobertura jornalística global. | GDELT · direitos dos veículos de origem | 3 consulta(s) por tarefa, intervalo mínimo de 10 s. Índice automático. A data é de observação pelo índice. Limite de frequência rígido do serviço. |
| [Hacker News](https://hn.algolia.com/api) | D | Discussões técnicas mais relevantes sobre o tema. | Termos da Y Combinator e da Algolia | 1 consulta(s) por tarefa, intervalo mínimo de 2 s. Comunidade técnica. Títulos e links enviados por usuários. Autores não são coletados. |
| [Feeds oficiais indicados](https://www.rssboard.org/rss-specification) | C | Comunicados e avisos de RSS ou Atom informados pelo proprietário. | Termos de cada publicador | 2 consulta(s) por tarefa, intervalo mínimo de 5 s. Até quatro feeds HTTPS. Respeita robots.txt, sem redirecionamentos ou links seguidos. |
| [DNS público · ativo próprio](https://developers.google.com/speed/public-dns/docs/doh/json) | A | SPF, DMARC, MX, CAA e servidores de nomes do domínio verificado. | Google Public DNS · termos do serviço | 5 consulta(s) por tarefa, intervalo mínimo de 1 s. Somente ativo próprio com controle comprovado. Somente domínios cujo controle foi provado por registro TXT. |
| [Certificate Transparency · ativo próprio](https://sslmate.com/help/reference/ct_search_api_v1) | A | Certificados públicos emitidos para o domínio verificado e subdomínios. | SSLMate Cert Spotter · camada gratuita | 3 consulta(s) por tarefa, intervalo mínimo de 5 s. Somente ativo próprio com controle comprovado. Até três páginas de emissões. Somente domínios verificados. |
| [Cabeçalhos de segurança · ativo próprio](https://owasp.org/www-project-secure-headers/) | A | Cabeçalhos HTTP declarativos da página inicial do domínio verificado. | Leitura do próprio site | 4 consulta(s) por tarefa, intervalo mínimo de 5 s. Somente ativo próprio com controle comprovado. Uma leitura da página inicial com robots.txt. Sem cookies, formulários ou outras rotas. |

A higiene de metadados (autoria, revisões, comentários, alterações controladas, texto oculto, endereços internos, contatos e caminhos locais em DOCX, PDF, HTML e texto) roda no processo isolado sem rede, sem alterar os originais.

O feed fixo da NASA da V1 saiu da interface e do catálogo exibido na V3. O código permanece apenas para bases antigas e para a suíte de testes (`MOKI_TEST_SEED=1`).

## A — Homologadas localmente

Bibliotecas Python e verificações do Moki integradas ao processo isolado.

| Capacidade e referência | Finalidade | Licença ou termos | Requisitos e limites |
| --- | --- | --- | --- |
| [NetworkX · Pesquisa](https://networkx.org/documentation/stable/reference/classes/multidigraph.html) | Relacionar entidades, datas e trechos por objetivo. | BSD-3-Clause | Até 12 achados e 15 relações declaradas por fonte. Requer confirmação humana. |
| [Conferência de fontes](research/comparacao.md) | Sinalizar datas e valores que precisam de conferência. | Moki · código local com Python | Duas a oito fontes, até seis indícios. Revisão humana necessária. |
| [Perfil HTTPS](https://owasp.org/www-project-secure-headers/) | Comparar uma amostra local a quatro controles declarativos. | Moki · referência OWASP Apache-2.0 | Exige autorização e headers.json. Não faz solicitações nem certifica o servidor. |
| [Manifesto npm](https://docs.npmjs.com/cli/v11/configuring-npm/package-json/) | Revisar versões diretas, publicação e rotinas de instalação. | Moki · código local | Exige autorização e package.json. Sem instalação, CVEs ou dependências transitivas. |
| [Python · Texto e dados](https://docs.python.org/3.12/library/csv.html) | Ler TXT, Markdown, CSV e JSON locais. | PSF-2.0 | UTF-8. Tabelas com cabeçalho e até 5.000 registros. JSON com chaves únicas. |
| [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/bs4/doc/) | Extrair texto de um arquivo HTML local. | MIT | Sem navegador, links, execução de scripts ou interpretação visual do CSS. |
| [DOCX · defusedxml](https://pypi.org/project/defusedxml/) | Ler parágrafos e tabelas do corpo de documentos DOCX. | PSF-2.0 | Sem OCR, mídias, cabeçalhos ou anexos. Macros e pacotes protegidos são recusados. |
| [pypdf](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) | Extrair texto e identificar páginas de PDFs locais. | BSD-3-Clause | Até 80 páginas. Não faz OCR nem garante a ordem de leitura de colunas. |
| [RSS e Atom · Importação](https://www.rssboard.org/rss-specification) | Organizar datas, títulos e resumos de feeds salvos. | PSF-2.0 e MIT | Até 500 itens RSS 2.0 ou Atom. Sem assinatura ou atualização pela rede. |

## A — Opções locais desativadas

Nenhum adaptador de operação. Os requisitos abaixo explicam as restrições antes de uma eventual avaliação.

| Capacidade e referência | Finalidade | Licença ou termos | Requisitos e limites |
| --- | --- | --- | --- |
| [ZAP](https://github.com/zaproxy/zaproxy) | Avaliações de aplicações em laboratório. | Apache-2.0 | A V1 trabalha somente com amostras estáticas de cabeçalhos. |
| [Semgrep CE](https://github.com/semgrep/semgrep) | Revisão estática de código autorizado. | LGPL-2.1 | Regras têm termos próprios. Não há execução no repositório. |
| [Trivy](https://github.com/aquasecurity/trivy) | Inventário defensivo de artefatos. | Apache-2.0 | Exige validação de bases, escopo e distribuição. |
| [Wireshark e TShark](https://www.wireshark.org/faq.html) | Revisão de capturas previamente autorizadas. | GPL-2.0 | Capturas podem conter dados sensíveis. Não há acesso à rede. |
| [Gitleaks](https://github.com/gitleaks/gitleaks) | Prevenção de segredos em versionamento. | MIT | Sem autorização para ler repositórios do host. Triagem interna é distinta. |
| [Lynis](https://github.com/CISOfy/lynis) | Revisão de configurações locais. | GPL-3.0 | Acesso ao sistema operacional fora do escopo. |
| [OWASP Dependency-Check](https://github.com/dependency-check/DependencyCheck) | Revisão de dependências. | Apache-2.0 | Depende de bases atualizadas e limites de fornecedores. |
| [YARA](https://github.com/VirusTotal/yara) | Classificação defensiva de arquivos. | BSD-3-Clause | Regras, licenças e ambientes de triagem pendentes. |
| [ClamAV](https://github.com/Cisco-Talos/clamav) | Triagem antivírus. | GPL-2.0 | Requer atualização de assinaturas. A V1 não oferece antivírus. |
| [Apache Tika](https://github.com/apache/tika) | Leitura de metadados e formatos variados. | Apache-2.0 | Requer JVM e revisão de componentes transitivos. |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) | OCR de páginas digitalizadas. | Apache-2.0 | Depende do motor e dos dados de idioma. Apenas PDFs textuais estão ativos. |
| [ExifTool](https://github.com/exiftool/exiftool) | Interpretação de metadados. | GPL-3.0 no repositório | Metadados podem identificar pessoas ou locais. |
| [DuckDB](https://github.com/duckdb/duckdb) | Análise de tabelas extensas. | MIT | O escopo atual usa CSV limitado sem SQL de usuário. |
| [pandas](https://github.com/pandas-dev/pandas) | Análise tabular. | BSD-3-Clause | A V1 usa bibliotecas padrão para tabelas pequenas. |
| [Playwright · Agente](https://github.com/microsoft/playwright) | Leitura por navegador. | Apache-2.0 | Reservado aos testes da aplicação. O agente não controla um navegador. |

## B — Fontes públicas desativadas

Apenas o conector explícito NASA tem acesso à rede. A fonte precisa permitir o uso pretendido e a coleta deve minimizar dados pessoais.

| Capacidade e referência | Finalidade | Licença ou termos | Requisitos e limites |
| --- | --- | --- | --- |
| [GDELT](https://www.gdeltproject.org/data.html) | Cobertura de acontecimentos públicos. | Termos do GDELT e das fontes | Volume, atribuição, vieses e privacidade exigem curadoria. |
| [RDAP](https://www.icann.org/rdap) | Dados públicos de registro. | Termos do operador | Campos restritos e dados pessoais ficam fora do escopo. |
| [Wayback Machine](https://archive.org/help/wayback_api.php) | Preservação de referências públicas. | Termos do Internet Archive e titulares | Cobertura histórica parcial. Direitos variam por conteúdo. |
| [CISA KEV](https://github.com/cisagov/kev-data) | Referência de priorização defensiva. | CC0-1.0 para a base | Sem sincronização. Materiais vinculados têm termos próprios. |
| [NVD](https://nvd.nist.gov/developers/start-here) | Referência de boletins públicos. | Termos do NIST | Sujeito a disponibilidade e limites de consulta. Variante com chave é classe C. |
| [RSS · Assinatura](https://www.rssboard.org/rss-specification) | Atualizar fontes abertas. | Termos de cada publicação | Sem rede. A importação de arquivos locais está disponível separadamente. |

## C — Serviços autenticados desativados

Sem clientes autenticados ou envio de artefatos.

| Capacidade e referência | Finalidade | Licença ou termos | Requisitos e limites |
| --- | --- | --- | --- |
| [VirusTotal Public](https://docs.virustotal.com/reference/public-vs-premium-api) | Informações externas de reputação. | Termos da API pública | Requer conta, chave e uso compatível. Nenhum hash ou arquivo é enviado. |
| [Shodan](https://developer.shodan.io/api/requirements) | Referência de ativos próprios. | Termos do serviço | Cadastro e limites por plano. Fora do escopo de execução. |
| [Censys](https://docs.censys.com/reference/get-started) | Referência de ativos próprios. | Termos do serviço | Autenticação e plano compatível. Fora do escopo de execução. |

## D — Serviços comerciais desativados

Sem cliente comercial ou contratação.

| Capacidade e referência | Finalidade | Licença ou termos | Requisitos e limites |
| --- | --- | --- | --- |
| [VirusTotal Premium](https://docs.virustotal.com/reference/public-vs-premium-api) | Reputação sob contrato comercial. | Licença comercial | Sem contrato ou orçamento. Desativado. |

## B — Pesquisa pública da V2

A pesquisa web da V2 tem catálogo próprio, dinâmico, exposto em `GET /state` e configurável por fonte em Ferramentas (`web_` + id). Cada consulta é aprovada numa prévia local, recebe reserva persistida e respeita os limites de frequência do [transporte restrito](research/transporte-v2.md). Detalhes, licenças e limites por conector estão em [fontes-v2.md](research/fontes-v2.md) e, para população e séries, no contrato [web-v2](architecture/web-v2.md).

| Fonte · id | Finalidade | Licença ou termos |
| --- | --- | --- |
| Agência IBGE Notícias · `ibge` | Comunicados estatísticos | Reprodução com atribuição |
| SIDRA · `sidra` | Série mensal fixa do IPCA | Termos do IBGE |
| Câmara dos Deputados · `camara` | Ementas de proposições | Dados Abertos da Câmara |
| Banco Central · `bcb` | Catálogo de conjuntos | ODbL 1.0 |
| Crossref · `crossref` | Metadados por título | Metadados factuais · CC0 |
| Europe PMC · `europepmc` | Resumos de acesso aberto | EMBL-EBI e CC do artigo |
| OpenAlex · `openalex` | Fichas bibliográficas e avisos de retratação | Metadados CC0 |
| Repositório do Ipea · `ipea` | Resumos de estudos | Reprodução não comercial com citação |
| Arquivo.pt · `arquivo` | Capturas históricas | Termos do Arquivo.pt e titulares |
| GDELT · `gdelt` | Manchetes públicas | Termos do GDELT e das fontes |
| Banco Mundial · `worldbank` | Série anual de população | CC BY 4.0 |
| Leitor de artigo · `article` | Página HTTPS indicada pelo proprietário | Direitos do editor; respeita robots e diretivas |

## Integrações de apoio

- O [modelo Qwen local com MLX](research/local-model.md), classe A, funciona no Mac com os pesos instalados. A [OpenAI](API_USAGE.md), classe D, é uma opção separada do Model Gateway que exige chave do proprietário, autorização e reserva central de custo. Nenhuma capacidade do catálogo chama um modelo.
- A [API NVD com chave](https://nvd.nist.gov/developers/request-an-api-key) é uma variante de classe C e continua desativada. A consulta pública sem chave tem política própria. O conteúdo da página do NIST não pôde ser conferido integralmente na sessão, portanto não há garantia de limites ou disponibilidade.
- [OWASP Juice Shop](https://owasp.org/www-project-juice-shop/) (MIT) e [WebGoat](https://owasp.org/www-project-webgoat/) ([GPL-2.0-or-later](https://github.com/WebGoat/WebGoat/blob/main/LICENSE.txt)) são alternativas de laboratório local de classe A, desativadas. A validação da V1 usa amostras declarativas em memória, sem abrir serviços de terceiros.
- Playwright para testes, pytest e Ruff são ferramentas de desenvolvimento de classe A. Não ficam à disposição do agente.
