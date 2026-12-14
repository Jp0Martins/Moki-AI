# Ferramentas locais, pesquisa e limites

A V1 trata cada documento como uma fonte não confiável. As escolhas preservam uso offline, isolamento por operação e verificação no mesmo computador. A [lista de ferramentas e referências](../TOOL_INVENTORY.md) separa integrações em uso de opções pesquisadas.

## Contrato

O [Core](../../server/isolation.py) inicia o [processo de análise](../../server/parser.py) com entradas por canal privado e perfil de isolamento do macOS. O Core controla projeto, IDs dos documentos, autorização, auditoria, cancelamento e tempo do processo. As funções Python de análise assumem essa validação de acesso. Não devem ser expostas como endpoints autônomos. Não há cookies, chaves ou variáveis de provedor na entrada.

- `extract(name, data)` valida nome, formato e bytes. Retorna texto com no máximo 100.000 caracteres. Arquivos acima de 4 MiB, texto vazio, dados incompatíveis, caracteres de controle e padrões comuns de credenciais geram erro sem repetição do conteúdo. A verificação é heurística. Nunca importe segredos ou materiais sem autorização.
- `analyze(kind, name, text, goal)` recebe texto extraído e objetivo de até 500 caracteres. Devolve `summary`, `tool`, `findings` e `relations`. Cada achado inclui título, detalhe, localizador, classificação, nível de revisão e confiança. Uma operação válida produz de 1 a 12 achados e até 15 relações por documento.
- Os nomes das ferramentas são fixos. O modelo não envia nomes de programas, expressões, SQL, caminhos, endereços externos ou opções de execução. Histórico, origem e integridade do arquivo ficam no Core. Um hash identifica bytes e não atesta a veracidade do conteúdo.

## Formatos e escolhas

| Formato | Implementação | Cobertura |
| --- | --- | --- |
| TXT e Markdown | [Python](https://docs.python.org/3.12/library/stdtypes.html#str.splitlines) | UTF-8 com BOM opcional, linhas normalizadas, sem interpretação de HTML ou código. |
| JSON | [Python json](https://docs.python.org/3.12/library/json.html) | Chaves únicas, valores finitos e até 40 níveis. O documento é revalidado no processo de análise. |
| CSV | [Python csv](https://docs.python.org/3.12/library/csv.html) | Vírgula, ponto e vírgula ou tabulação. Entre 2 e 80 colunas com cabeçalhos únicos. Até 5.000 registros além do cabeçalho. Sem avaliação de fórmulas. |
| HTML e HTM | [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/bs4/doc/) | Texto estático, até 100 níveis. Ignora scripts, formulários, alguns blocos ocultos e atributos. Pode incluir texto invisível por CSS. Não segue links. |
| XML, RSS e Atom | [RSS 2.0](https://www.rssboard.org/rss-specification), [RFC 4287](https://www.rfc-editor.org/info/rfc4287/) e [defusedxml](https://pypi.org/project/defusedxml/) | 1 a 500 itens. Lê data, título e resumo em arquivo UTF-8, sem DTD ou entidades externas. Não verifica a autenticidade do feed. |
| DOCX | [zipfile](https://docs.python.org/3.12/library/zipfile.html) e defusedxml | Apenas corpo e tabelas, em memória. Até 500 entradas e 24 MiB descompactados declarados. Partes XML lidas limitadas a 4 MiB e expansão de 200 vezes, com rejeição de componentes binários não aceitos. Sem macros executáveis, imagens ou anexos processados. |
| PDF | [pypdf](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) | Até 80 páginas. Apenas páginas com texto extraível, marcadas pelo número físico. Rejeita arquivos protegidos ou sem texto. Sem OCR nem promessa de reconstrução do layout. |

As [orientações de upload da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) motivaram lista de formatos, conferência de assinaturas binárias, limites e processamento isolado. A [configuração de segurança do pypdf](https://pypdf.readthedocs.io/en/stable/user/security.html) permite limitar filtros, descompressão e trabalho do parser. O decodificador externo de JBIG2 foi desabilitado. Um arquivo legítimo incomum pode ser recusado. Faça a conversão local com software de confiança antes de tentar novamente.

## Como ler uma pesquisa

O analisador normaliza espaços para comparação, deduplica segmentos e prioriza termos da pergunta, datas e indicadores explícitos. As datas reconhecidas usam `AAAA-MM-DD` e `DD/MM/AAAA`. Um achado de intervalo resume a menor e a maior data mencionadas. Em CSV há contagem de repetições exatas e intervalo de até três colunas numéricas, considerando ponto ou vírgula como separador decimal. Os trechos se referem a linhas do texto extraído, parágrafos úteis, itens ou registros.

Fatos automáticos descrevem o material, por exemplo quantidade de registros. Afirmações da fonte continuam alegações, mesmo quando o autor usa a palavra “fato”. Prefixos “Hipótese” e “Inferência” diferenciam a interpretação da fonte. Medidas diferentes com o mesmo rótulo e unidade geram uma hipótese de divergência a revisar. A [conferência entre fontes](comparacao.md) também sinaliza datas e valores em padrões compatíveis. A confirmação depende do contexto. Confiança é um indicador qualitativo da leitura, sem valor estatístico calibrado.

O [MultiDiGraph do NetworkX](https://networkx.org/documentation/stable/reference/classes/multidigraph.html) representa relações dirigidas e agrupa componentes conectados. Para reproduzir, crie um TXT com as linhas abaixo.

```text
2026-11-02 — Instituto Aurora coordena Projeto Horizonte.
2026-11-07 — Fundação Lume financia Projeto Horizonte.
2026-11-09 — Projeto Horizonte publicou Boletim Farol.
Hipótese: O atraso pode afetar a segunda etapa.
```

O resultado esperado inclui quatro entidades e três relações. O extrator aceita um vocabulário limitado de organizações, projetos e verbos em frases simples. Para uma ligação explícita use uma linha como `Relação: Instituto Aurora | apoia | Projeto Horizonte`. O grafo reproduz menções. Confira a fonte antes de aceitar o vínculo. A ausência de uma aresta não indica ausência de uma relação real.

Há redução heurística de URLs, e-mails e números compatíveis com telefone brasileiro ou CPF nos trechos de pesquisa. Pode omitir números legítimos ou deixar passar dados. O original, o texto extraído e o contexto de conversa continuam sensíveis. A minimização do material antes da importação é indispensável.

## Laboratório de configuração

Amostra sintética de `headers.json` para um projeto próprio, com autorização explícita.

```json
{
  "transport": "https",
  "headers": {
    "Content-Security-Policy": "default-src 'self'",
    "Strict-Transport-Security": "max-age=0",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer"
  }
}
```

O perfil compara os quatro campos da amostra com um subconjunto das [referências OWASP](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html). Três verificações passam e a de prazo HSTS pede revisão. Só são admitidos esses quatro nomes sem repetição. O teste considera a base de CSP, prazo HSTS positivo, opção de MIME e um grupo restrito de políticas de referência. Não verifica outras diretivas nem observa o tráfego efetivo. Os resultados são indicadores de aderência ao perfil local.

Amostra sintética de `package.json`.

```json
{
  "private": true,
  "dependencies": { "alfa": "1.2.3", "beta": "^1.0.0" }
}
```

O verificador classifica uma das duas declarações como versão numérica exata e indica revisão da outra. Considera `dependencies`, `devDependencies` e `optionalDependencies`, até 500 entradas por grupo, além de `private` e da presença de rotinas usuais de instalação. [A documentação do npm](https://docs.npmjs.com/cli/v11/configuring-npm/package-json/) prevê outras formas válidas de versão. Faixas não demonstram problema por si só. O perfil não processa lockfiles, scripts, bancos de vulnerabilidades ou repositórios.

## Dependências e reprodução

Consulte [dependências diretas](../../requirements-tools.in) e [versões fixadas com hashes](../../requirements.lock). Em 12/12/2026 os metadados das distribuições instaladas indicaram Beautiful Soup 4.15.0 (MIT), defusedxml 0.7.1 (PSFL), NetworkX 3.7 e pypdf 7.3.1 (BSD-3-Clause). As transitivas usadas por Beautiful Soup foram soupsieve 4.1.4 (MIT) e typing-extensions 4.16.0 (PSF-2.0). Consultei a [API JSON do PyPI](https://docs.pypi.org/api/json/) com os seis nomes e versões. Nenhum veio retirado ou com avisos no campo `vulnerabilities` nessa data. O resultado tem cobertura limitada e deve ser reavaliado em atualizações.

Na raiz com dependências instaladas, execute a bateria isolada.

```sh
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_capabilities.py -q
```

A suíte usa amostras sintéticas em memória, verifica rejeições, resultados, limites, localizadores e o caminho real pelo processo isolado do Mac. Em outros sistemas o último cenário é pulado. Nenhuma chamada de IA é necessária.
