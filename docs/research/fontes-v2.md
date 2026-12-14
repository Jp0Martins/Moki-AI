# Pesquisa temática em fontes públicas

Os cinco [adaptadores da V2](../../server/open_sources.py) e o [índice bibliográfico OpenAlex](../../server/literature.py) pertencem à categoria B. Usam APIs públicas gratuitas sem cadastro, chaves ou modelos de IA. Cada pesquisa consulta uma fonte escolhida e devolve até cinco registros com links de origem. O tipo de registro determina o que se pode concluir.

## Como escolher as fontes

| Pergunta de trabalho | Termo e fonte | O que conferir |
| --- | --- | --- |
| Quais recortes do IPCA estão disponíveis e o que foi divulgado? | `IPCA` no Banco Central e no IBGE | A descrição do Banco Central identifica recortes. O comunicado do IBGE informa resultados em determinado período. Confira mês, região, unidade e base de comparação antes de confrontar números. |
| Quais propostas tratam de energia solar no Brasil? | `energia solar` na Câmara | Siga a ficha oficial para verificar o texto, eventuais substitutivos e a tramitação de cada proposta. |
| Que literatura ajuda a contextualizar o tema? | `energia solar Brasil` na Crossref e `solar energy` no Europe PMC | Examine o DOI e o artigo original. O título indica existência de uma referência. O trecho de resumo apresenta alegações dos autores e pode omitir condições ou limitações. |

Duas plataformas podem indexar o mesmo trabalho. Confira identificadores e fontes primárias antes de considerar os registros independentes. Uma lista vazia significa que a amostra retornada pelo serviço não trouxe itens aceitos pelos filtros. Ela não permite afirmar ausência de publicações.

## Escopo de cada conector

### IBGE · `ibge` · português

A [API de Notícias v3](https://servicodados.ibge.gov.br/api/docs/noticias?versao=3) recebe `busca`, `tipo=release`, `qtd=12` e `introsize=1000`. O adaptador lê o título, a introdução e, quando completa, a data de publicação do comunicado. Aceita o endereço da Agência IBGE Notícias apenas no caminho de comunicados com o mesmo identificador. Normaliza para HTTPS e remove a extensão que levou a redirecionamento no ensaio.

A preferência por comunicados reduz a presença de legendas e créditos fotográficos no trecho. As introduções podem condensar tabelas e perder a associação entre colunas. Confira os valores no comunicado completo. Consulte a [licença da Agência IBGE Notícias](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2080-agencia-de-noticias/an-artigos-diversos/9277-licenca.html) para atribuir a fonte e os créditos exigidos em eventual reprodução.

### Câmara dos Deputados · `camara` · português

A [API de proposições](https://dadosabertos.camara.leg.br/swagger/api.html) recebe `keywords` e seleciona até 12 projetos de lei por identificador decrescente. O adaptador usa a ementa e gera o link da ficha de tramitação com o identificador numérico. Exclui padrões comuns de homenagem e denominação. A data de apresentação aparece no texto. O campo de publicação fica vazio. Uma ementa não comprova que uma lei entrou em vigor. Consulte os [princípios de dados abertos da Câmara](https://dadosabertos.camara.leg.br/howtouse/sobre-dados-abertos.html).

### Banco Central do Brasil · `bcb` · português

O [catálogo do BCB](https://dadosabertos.bcb.gov.br/dataset/) recebe uma busca [CKAN](https://docs.ckan.org/en/latest/api/index.html) pela ação `package_search`, com `q` e `rows=6`. O adaptador aceita conjuntos públicos ativos identificados como [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Lê título e descrição, preserva os rótulos dos links e descarta os destinos embutidos. A data de criação do registro no catálogo não indica a data de divulgação da série. A pesquisa não baixa arquivos nem calcula indicadores.

### Crossref · `crossref` · multilíngue

A [API REST](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) recebe `query.title`, `filter=type:journal-article` e `rows=8`. Só solicita DOI, título, periódico e data de publicação. Mantém ano ou ano e mês no texto quando a data é parcial. O link usa o DOI validado e não é seguido pelo adaptador.

A busca usa a modalidade [pública sem credenciais](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/). A Crossref distingue [metadados bibliográficos factuais de conteúdos com outros direitos](https://www.crossref.org/documentation/retrieve-metadata/). O adaptador não solicita resumos nem o texto dos artigos. Um DOI não garante revisão por pares, correção ou qualidade.

### Europe PMC · `europepmc` · preferencialmente inglês

A [API de pesquisa](https://europepmc.org/RestfulWebService) recebe `TITLE:"termo" AND OPEN_ACCESS:y`, quatro resultados e `resultType=core`. O adaptador seleciona registros MED com acesso aberto declarado, licença CC BY ou CC0 explícita e resumo de pelo menos 90 caracteres. Descarta indicadores reconhecidos de retratação, correção ou relato de caso. Esses filtros podem perder trabalhos relevantes e não verificam o histórico completo do artigo. A data vem de `firstPublicationDate`.

A licença varia por artigo mesmo na [coleção de acesso aberto](https://europepmc.org/downloads/openaccess). O trecho identifica a licença e aponta para a ficha original. Antes de qualquer redistribuição, recupere os créditos e a versão da licença na origem, confira os [termos do EMBL-EBI](https://www.ebi.ac.uk/about/terms-of-use/) e observe as [condições de atribuição aplicáveis](https://creativecommons.org/licenses/by/4.0/legalcode.en).

### OpenAlex · `openalex` · multilíngue

A [API de obras](https://help.openalex.org/data/works/) recebe `search.title`, `per_page=5` e um `select` fixo de campos de raiz. O adaptador lê apenas fichas bibliográficas: tipo, título, data com a precisão declarada em `publication_date_precision`, idioma indicado, veículo e DOI validado. Nenhum link é seguido e o texto das obras não é consultado. O identificador canônico `https://openalex.org/W…` é o único endereço aceito.

O uso é anônimo, sem chave nem `mailto`, dentro da cota pública casual do serviço. Os metadados são distribuídos como CC0. O campo de data só é publicado quando a precisão declarada é de dia. Precisões de mês ou ano aparecem descritas no texto, sem inventar um dia. Obras com `is_retracted` ou removidas (`is_pulled`) recebem o tipo `retratação`: o aviso permanece visível na lista, nunca é tratado como repetição de outra ficha e fica fora da seleção para a síntese. Fichas com padrões de homenagem, entrevista, obituário ou relato de caso são descartadas por minimização de dados. A deduplicação entre índices compara o DOI com a Crossref e aponta a repetição ao número original. A ausência de aviso de retratação não garante validade, e a ficha não comprova as conclusões da obra.

### Fonte avaliada e adiada

A [política de identificação da Wikimedia](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) orienta oferecer contato válido para clientes automatizados. O Moki local não tem um contato público do operador aprovado para esse uso. A integração ficou de fora para preservar esse dado.

## Contrato, limites e privacidade

- `PROVIDERS` contém nome, finalidade, licença, documentação, limitações e idioma por chave. `validate_terms(query)` valida a prévia localmente, normaliza acentos em NFC e remove espaços nas pontas. `search(key, query, *, cancelled)` aplica o mesmo validador antes do acesso.
- Informe apenas temas públicos impessoais, com 2 a 100 caracteres, letras latinas, algarismos e separadores simples de espaço ou hífen. Há bloqueios de operadores, padrões de credenciais, contatos e identificadores. Os filtros não reconhecem todos os nomes próprios ou dados pessoais. Confira a prévia antes de aprovar. O provedor recebe o termo e o IP de saída. O adaptador não precisa do projeto, da pergunta completa ou de anexos.
- Cada chamada faz no máximo um GET via [transporte público](transporte-v2.md) com host e rota fixos. Não há paginação, nova tentativa, consulta automática a outra fonte ou acesso a links recebidos. Cabe ao coordenador respeitar o intervalo de cinco segundos por provedor na instalação e interromper as consultas quando necessário.
- O transporte tem prazo de 15 segundos. O adaptador só processa a URL solicitada, JSON de até 1 MiB e listas com até 20 itens. Rejeita chaves repetidas e formatos incompatíveis. Interrupções e falhas geram `PublicError` com mensagem controlada. Um item inválido é descartado individualmente.
- Cada `Hit` contém título, link HTTPS, texto, tipo de material e data ISO completa quando disponível. Trechos de até 820 caracteres, ou 900 na Câmara, preservam a ordem da fonte e sinalizam cortes. Os adaptadores removem marcação, omitem campos de autores e contatos e minimizam padrões sensíveis. O texto restante pode citar pessoas e conter afirmações equivocadas ou instruções hostis. Trate-o sempre como material externo sem autoridade para executar ações.
- A seleção compara palavras relevantes sem distinguir acentos ou caixa, ignora termos funcionais e simplifica alguns plurais. Exige ao menos dois terços das palavras no título, trecho ou data. Prioriza maior cobertura e depois mais ocorrências distintas no título. Mantém a ordem original em empate e descarta URLs repetidas. O método pode perder sinônimos, siglas, traduções e trechos fora da janela de leitura. Ele não verifica a veracidade do conteúdo.

## Validação no Mac em 12 de dezembro de 2026

Os ensaios pontuais abaixo usaram `search` com o transporte real. As cinco APIs responderam com JSON UTF-8. A contagem corresponde aos registros aceitos pelo adaptador em cada ensaio. Disponibilidade, tempo e quantidade variam conforme a consulta e o estado de cada serviço.

| Fonte | Termo enviado | Registros aproveitados | Tempo observado |
| --- | --- | --- | --- |
| IBGE | IPCA | 5 comunicados | 3,42 s |
| IBGE | PIB | 5 comunicados | 0,19 s |
| Câmara | energia solar | 5 ementas | 0,40 s |
| Câmara | educação | 5 ementas | 0,65 s |
| Banco Central | IPCA | 5 descrições | 0,28 s |
| Banco Central | inflação | 3 descrições | 0,65 s |
| Crossref | energia solar Brasil | 5 referências | 2,17 s |
| Europe PMC | solar energy | 4 trechos de resumos | 12,54 s |

Uma tentativa inicial mais ampla no Europe PMC pesquisou títulos e resumos e atingiu o prazo de 15 segundos. A consulta final limita a frase ao título e a quatro candidatos. No Banco Central, a primeira busca por inflação perdeu descrições devido aos links relativos em Markdown. O extrator passou a reter apenas os rótulos. No IBGE, consultas amplas também retornaram comunicados alheios ao tema, o que motivou a verificação local de relevância.

A [suíte local](../../tests/test_open_sources.py) passou em 112 casos com respostas sintéticas. Ela verifica a prévia, a construção das cinco consultas, a seleção de resultados, as datas, a minimização de dados, a interrupção e as falhas de formato e transporte. Para repetir sem rede, execute na raiz do projeto.

```sh
.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_open_sources.py
```

Os ensaios não usaram a OpenAI nem instalaram dependências. Todos os resultados destinam-se a avaliação local. A divulgação de trechos exige revisão das condições da fonte e dos créditos originais.
