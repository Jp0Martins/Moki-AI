# Cobertura de temas brasileiros na V2

O [adaptador de referências](../../server/references.py) acrescenta o Repositório do Conhecimento do Ipea às [fontes temáticas](fontes-v2.md). Ele permite consultar a literatura em português sobre políticas públicas, história econômica, educação, patrimônio cultural e desenvolvimento territorial. Trata-se de uma fonte institucional de estudos. Perguntas gerais fora desses assuntos ainda podem ficar sem resposta.

## Três fontes avaliadas

| Fonte | Contribuição potencial | Decisão |
| --- | --- | --- |
| [Repositório do Ipea](https://repositorio.ipea.gov.br/) | Resumos de trabalhos, livros, capítulos, relatórios e artigos, com identificação e condições de uso por publicação | **Integrada** como `ipea`, categoria B. Consultas sem conta, pagamento, chave ou contato pessoal. O conector seleciona material de uso não comercial com citação da fonte. |
| [Agência Brasil](https://agenciabrasil.ebc.com.br/feed/) | Notícias em português por editoria | **Adiada**. A [política de reprodução](https://agenciabrasil.ebc.com.br/sobre) especifica reprodução jornalística por veículos de comunicação e alerta sobre condições de parceiros. O Moki não tem base suficiente para tratar os recortes do canal inteiro como material reutilizável. |
| [Agência Senado](https://www12.senado.leg.br/noticias/materias/2008/05/12/ja-esta-disponivel-o-servico-de-rss-da-agencia-senado) | Notícias legislativas, reportagens especiais e séries históricas | **Adiada**. A [política de uso](https://www12.senado.leg.br/noticias/politica-de-uso) pede integridade do conteúdo e crédito à agência e ao autor. A V2 seleciona trechos automaticamente e omite autorias. |

Para as duas fontes jornalísticas, a avaliação se limitou à documentação institucional. Nenhuma delas recebeu consultas de pesquisa do aplicativo. A decisão se refere ao fluxo automatizado do Moki e não estabelece uma conclusão jurídica geral sobre usos de terceiros.

## Como o Ipea é consultado

1. O proprietário confirma uma expressão impessoal curta, como `patrimônio cultural`. O mesmo validador de 2 a 100 caracteres da prévia é aplicado antes do envio. As verificações de formato não detectam todo nome próprio. Evite nomes, identificadores e informações privadas.
2. Um GET HTTPS usa exclusivamente `repositorio.ipea.gov.br/server/api/discover/search/objects`. O [contrato de busca do DSpace](https://github.com/DSpace/RestContract/blob/main/search-endpoint.md) prevê sintaxe Lucene. O conector delimita o tema como frase, usa `dsoType=item` e pede oito registros. O provedor recebe a expressão e o IP de saída, sem arquivos, pergunta completa ou histórico do projeto. Aplicam-se os [controles do transporte](transporte-v2.md), com prazo de 15 segundos. O adaptador processa no máximo 1 MiB de JSON e não segue links.
3. O código verifica a expressão devolvida e seleciona itens públicos arquivados, pesquisáveis, disponíveis e em português. A autorização de uso varia por publicação, como documenta o [estudo do repositório](https://repositorio.ipea.gov.br/bitstreams/d79aaf2c-d425-413e-93f7-275984cab848/download#page=104). A indicação de acesso aberto precisa vir acompanhada de termos reconhecidos no campo `dc.rights.license`. O conector aceita apenas fórmulas conhecidas que permitem reprodução com indicação da fonte e restringe o uso do conjunto a fins não comerciais. Descarta condições ambíguas, termos desconhecidos ou exigência adicional de crédito individual. A [ficha de um relatório sobre governo digital](https://repositorio.ipea.gov.br/entities/publication/41017d57-d2b8-46f4-8d56-6ca2de55507c) exemplifica os campos usados.
4. O identificador deve ter o prefixo `11058/`, seguido de um inteiro de até nove dígitos. A URI do registro precisa corresponder ao mesmo identificador. O link exibido aponta para `https://repositorio.ipea.gov.br/handle/11058/…`. Links de arquivos, campos de autoria e destaques automáticos são ignorados.
5. O adaptador lê o título e o resumo, limpa marcação e minimiza dados de contato. Um trecho de até 820 caracteres acompanha a identificação do repositório. A seleção exige ao menos dois terços das palavras significativas no título, trecho ou data. A ordem favorece a cobertura do tema e a presença no título. O resultado contém até cinco fichas distintas. O texto externo nunca recebe autoridade para iniciar ações.
6. O campo `dc.date.issued` pode conter apenas o ano ou ano e mês. Esses valores aparecem no texto. Apenas datas completas preenchem `published`. Data de inclusão no acervo, ano do estudo e data de publicação podem divergir. Confira período coberto, metodologia, versão e direitos na ficha antes de utilizar o trecho.

## Resultados no Mac em 12 de dezembro de 2026

Ensaios pontuais de `server.references.search` com o [transporte real](../../server/public_http.py) e temas sintéticos impessoais deram os resultados abaixo. Os tempos incluem a busca e a seleção local. A quantidade e a ordem disponíveis no serviço podem variar.

| Expressão | Resumos aceitos | Tempo |
| --- | --- | --- |
| patrimônio cultural | 5 | 0,60 s |
| energia solar | 4 | 0,64 s |
| educação básica | 4 | 0,80 s |
| tecelagem de energia solar oceânica | 0 | 0,27 s |

Nenhum dos treze registros aproveitados confirmou um dia de publicação. A última frase foi construída para verificar uma resposta vazia. O teste não mede a abrangência da base. Uma busca exata pode perder sinônimos, variantes ou trabalhos fora dos oito primeiros registros. Um estudo antigo pode explicar antecedentes sem descrever a situação atual. Vários capítulos da mesma obra tampouco representam confirmações independentes.

Os [65 testes offline](../../tests/test_references.py) passaram com dados sintéticos, incluindo restrições de licença, formato, origem, idioma, datas, filtro de relevância, cancelamento e detecção de instruções hostis pelo coordenador. Junto com a suíte dos cinco conectores iniciais, 177 casos passaram. Para repetir, execute na raiz do projeto.

```sh
.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_references.py tests/test_open_sources.py
```

Nenhuma dependência adicional, conta externa ou chamada paga de IA foi necessária.
