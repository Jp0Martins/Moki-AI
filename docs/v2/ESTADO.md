# Moki V2 validada localmente

Atualizado em 12/12/2026, ao fim da continuação conduzida pelo Claude Code. O ponto de retorno da V1 permanece em `v1-local-f895589`. O banco pessoal ficou separado de todos os ensaios e nenhuma chamada paga foi feita.

## O que a V2 entrega

- Pesquisa pública com prévia local, consentimento por consulta, fila durável, reservas persistidas e limites de frequência. Doze fontes configuráveis: nove índices temáticos, a série de população do Banco Mundial, o índice bibliográfico OpenAlex e o leitor de artigo HTTPS. Veja o [contrato](../architecture/web-v2.md) e [fontes-v2](../research/fontes-v2.md).
- Resposta determinística para a população, com diferença entre as duas estimativas mais recentes calculada localmente e sem geração por IA. A série mensal do IPCA mantém o cálculo com Decimal. O IPCA-15 tem termos próprios e não aciona a série fixa do SIDRA.
- Biblioteca do projeto: cronologia por coleta ou publicação, busca, filtros por fonte, parecer, ano e indicadores, marcação de versões de releitura e retorno à pesquisa de origem com estado preservado.
- OpenAlex integrado como índice bibliográfico anônimo e CC0, com descrição honesta de datas parciais, avisos de retratação visíveis e fora da síntese, e deduplicação por DOI com a Crossref.
- Conversa dirigida sobre um ou dois recortes com IA exclusivamente local, conferência de referências e valores e fallback para a leitura direta quando a geração não passa.
- Leitor endurecido: recusa `isAccessibleForFree` falso, respeita `max-snippet` em meta e no cabeçalho `X-Robots-Tag` e só descarta texto realmente oculto.

## Validações de 12/12/2026

- Suíte nativa: **1087 testes aprovados, 5 pulados** (variantes sem o recurso correspondente), com o modelo local instalado. Hashes dos cinco originais conferidos.
- Suíte web: 32 cenários no Chrome, incluindo 6 da Biblioteca. O resultado dos três motores consta do [relatório de testes](../TEST_REPORT.md).
- Ensaio público ao vivo no Chrome: cinco pesquisas fixas e impessoais (IPCA, energia solar, artigo da NASA com releitura, população de Portugal), pergunta dirigida aprovada na conferência, 26 telas desktop e celular sem violações Axe, hashes dos recortes conferidos, orçamento zero. Capturas em [docs/testing/v2](../testing/v2). Log do ensaio preservado em `.local/tmp/live-4.log`.
- Pergunta dirigida também revalidada offline com o modelo real sobre os recortes gravados do caso IPCA: duas respostas aprovadas na conferência, sem fallback.
- Compose descartável na porta 8766 com as três imagens reconstruídas a partir do código final: sete verificações aprovadas, IA em CPU respondeu o cálculo sintético, cópia verificada por restauração e recursos removidos. Veja [compose.md](../testing/compose.md).
- OpenAlex: esquema conferido na documentação pública de dezembro de 2026 (`search.title`, `publication_date_precision`, `is_pulled`, uso anônimo permitido, metadados CC0); 46 testes sintéticos sem rede.

## O que não foi validado

- A qualidade semântica das sínteses e respostas locais tem conferência estrutural de referências e valores, não prova de fidelidade. A avaliação é humana.
- Disponibilidade, cobertura e licenças dos provedores variam por consulta. O ensaio ao vivo registra um momento.
- Não houve conciliação de fatura (não houve consumo). Nenhuma validação em produção, Linux ou aparelho físico. Publicação e implantação continuam bloqueadas até aprovação do proprietário.

Limitações completas em [KNOWN_ISSUES](../KNOWN_ISSUES.md). Próximos passos e pendências em [TASKS](../TASKS.md).
