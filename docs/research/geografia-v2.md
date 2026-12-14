# População nacional pelo Banco Mundial

O [conector worldbank](../../server/geography.py) consulta uma série pública da categoria B. A [API Indicators V2](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation) dispensa cadastro, chave e identificação pessoal. O Moki envia apenas códigos e parâmetros fixos em uma requisição. A plataforma do Banco Mundial recebe o IP de saída e consegue inferir o país e o assunto pelos códigos.

## Perguntas atendidas

- “Qual é a população de Portugal?” seleciona a série nacional de Portugal. A resposta informa ano, estimativa de habitantes e referência consultada.
- “Quantos habitantes tem o Brasil?” seleciona a mesma série para o Brasil. O planejador pode sugerir também comunicados do IBGE. Caso essa segunda fonte seja autorizada, o IBGE recebe seus próprios termos de busca, como descrito em [fontes temáticas](fontes-v2.md).
- “População de Lisboa”, “população do Brasil em 1990”, “Portugal e Brasil”, “população por idade” e previsões não são cobertas por este conector. O usuário pode escolher outras fontes. O conector não substitui um recorte específico por outro mais amplo.

A estimativa de [população total SP.POP.TOTL](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/SP.POP.TOTL) representa residentes em meados de cada ano, independentemente de nacionalidade ou situação jurídica. A série combina estatísticas nacionais e estimativas demográficas, pode incorporar modelagem e sofre revisões. Não é uma contagem de habitantes de hoje. O ano de referência, a data de atualização da base e a data da consulta têm significados diferentes. A API não fornece a publicação individual de cada observação em dia completo. Por isso `Hit.published` fica vazio.

A cobertura ficou limitada a este indicador. Um segundo indicador de área, densidade ou crescimento exigiria reconhecer a intenção separadamente e conferir unidade, método e licença próprios.

## Países aceitos

A [consulta de países](https://datahelpdesk.worldbank.org/knowledgebase/articles/898590-country-api-queries) distingue identificadores de duas e três letras. O adaptador mantém uma lista fechada, confere os dois códigos em cada observação e não pede ao serviço uma lista de nomes. A [tabela WITS](https://wits.worldbank.org/wits/wits/witshelp/content/codes/country_codes.htm) permitiu conferir 39 códigos de três letras. O identificador de Timor-Leste foi confirmado na [própria API](https://api.worldbank.org/v2/country/TLS/indicator/SP.POP.TOTL?format=json&source=2&mrnev=3&per_page=3).

| País | Código | País | Código | País | Código | País | Código |
| --- | --- | --- | --- | --- | --- | --- | --- |
| África do Sul | ZAF | Colômbia | COL | Guiné Equatorial | GNQ | Nigéria | NGA |
| Alemanha | DEU | Egito | EGY | Índia | IND | Paraguai | PRY |
| Angola | AGO | Equador | ECU | Indonésia | IDN | Paquistão | PAK |
| Argentina | ARG | Espanha | ESP | Itália | ITA | Peru | PER |
| Austrália | AUS | Estados Unidos | USA | Japão | JPN | Portugal | PRT |
| Bangladesh | BGD | Etiópia | ETH | México | MEX | Reino Unido | GBR |
| Bolívia | BOL | França | FRA | Moçambique | MOZ | Rússia | RUS |
| Brasil | BRA | Guiana | GUY | São Tomé e Príncipe | STP | Suriname | SUR |
| Cabo Verde | CPV | Guiné-Bissau | GNB | Timor-Leste | TLS | Uruguai | URY |
| Canadá | CAN | Chile | CHL | China | CHN | Venezuela | VEN |

Use o nome do país em português. O reconhecimento ignora acentuação e caixa e aceita espaço no lugar do hífen. “EUA” e “Estados Unidos da América” também são aceitos.

## Critérios de implementação

1. `suggest(question)` reconhece perguntas breves e devolve um termo canônico local, como `população Portugal`. Uma pergunta não reconhecida devolve uma string vazia. `plan(terms)` usa o mesmo mapa e mostra o país, o indicador e o GET completo sem abrir uma conexão. Um tema fora do escopo gera `PublicError`.
2. `search("worldbank", terms, cancelled=...)` usa o [transporte autorizado](transporte-v2.md) para um único GET em `api.worldbank.org`. A [estrutura da API](https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures) permite escolher o indicador, a base World Development Indicators com `source=2`, o formato JSON e até três registros não vazios recentes com `mrnev=3` e `per_page=3`. Não há envio do texto da pergunta, paginação, preenchimento de lacunas nem repetição automática.
3. O retorno deve corresponder à URL exata consultada. O adaptador aceita até 16 KiB de JSON com cabeçalho e lista de até três registros. A API retornou `sourceid` nulo mesmo com a fonte explicitamente definida na URL. Qualquer valor informado deve ser 2. O código do indicador, os dois identificadores de país, a contagem, o ano e o formato numérico são conferidos. Títulos e textos externos não compõem a resposta.
4. O conector ignora valores ausentes, observações marcadas e anos ainda em curso ou futuros em UTC. Rejeita anos duplicados, valores fracionários e registros inconsistentes. Ordena os anos restantes do mais recente ao mais antigo. Não calcula projeções. Na ausência de observações utilizáveis, retorna lista vazia.
5. Um único recorte representa a série inteira, mesmo com três anos. A URL de referência é a resposta JSON original. O site alternativo de gráficos devolveu HTTP 403 na consulta inicial e ficou fora da integração. `validate_url` aceita somente as 40 URLs completas possíveis, sem campos adicionais. O serviço pode revisar valores posteriormente. O recorte local e seu hash registram o material lido naquele momento.

## Atribuição e uso

O [glossário do indicador](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/SP.POP.TOTL) identifica a licença CC BY 4.0. Observe as [licenças públicas](https://datacatalog.worldbank.org/public-licenses#cc-by) e os [termos adicionais do Banco Mundial](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets). Cada recorte identifica o Banco Mundial, World Development Indicators e os provedores indicados para a série, além da seleção e formatação em português. A lista de provedores se refere ao indicador como um todo. Ela não identifica qual instituição produziu cada número nacional. Preserve os créditos e os termos ao reutilizar dados, indique adaptações e não sugira endosso do Banco Mundial.

## Validação no Mac em 12 de dezembro de 2026

A documentação oficial foi lida diretamente por HTTPS após falha técnica da ferramenta de busca. Os ensaios pontuais usaram a API V2 pelo transporte do aplicativo. A coluna de tempo registra uma observação, sem garantia de disponibilidade. Os números abaixo são estimativas de habitantes em meados de cada ano, conforme a base atualizada em 11 de novembro de 2026.

| Série | 2025 | 2024 | 2023 | Verificação |
| --- | ---: | ---: | ---: | --- |
| [Portugal](https://api.worldbank.org/v2/country/PRT/indicator/SP.POP.TOTL?format=json&source=2&mrnev=3&per_page=3) | 10.804.871 | 10.694.681 | 10.578.174 | Conector completo em 0,18 s |
| [Brasil](https://api.worldbank.org/v2/country/BRA/indicator/SP.POP.TOTL?format=json&source=2&mrnev=3&per_page=3) | 212.812.405 | 211.998.573 | 211.140.729 | Conector completo em 0,43 s |
| [Timor-Leste](https://api.worldbank.org/v2/country/TLS/indicator/SP.POP.TOTL?format=json&source=2&mrnev=3&per_page=3) | 1.418.517 | 1.400.638 | 1.384.286 | Transporte e validação dos códigos em 0,47 s |

The World Bank: World Development Indicators: UN Population Division, National Statistical Offices, Eurostat, UN Statistics Division. CC BY 4.0. Seleção e formatação em português.

Os [135 testes locais](../../tests/test_geography.py) passaram com respostas sintéticas sem rede. A suíte cobre o mapa dos 40 países, os dois caminhos do planejador para Brasil e Portugal, a preservação da magnitude na resposta, a interrupção, datas, ausência de dados, escopo e consistência da série. Os outros 37 países não foram consultados ao vivo. Para repetir apenas os testes offline, execute na raiz do projeto.

```sh
TMPDIR="$PWD/.local/tmp" .venv/bin/python -B -m pytest -q tests/test_geography.py
```
