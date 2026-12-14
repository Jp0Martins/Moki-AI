# Consumo da OpenAI na validação

**V3 em 12/12/2026.** Nenhuma chamada paga foi feita no desenvolvimento e na validação da V3. A chave OpenAI não foi lida nem usada. As sínteses das missões usaram somente o modelo local MLX (Qwen3-4B) e são registradas no livro comum com custo zero. As fontes de inteligência (Wikidata, Wikipedia, RDAP, Wayback, CISA KEV, NVD, EPSS, GDELT, Hacker News, feeds oficiais e OpenAlex) são públicas, sem conta, chave ou cobrança. Consumo da V3: **US$ 0**.

**Continuação V2 em 12/12/2026.** Nenhuma chamada paga foi feita no desenvolvimento e na validação da V2. Os ensaios usaram exclusivamente o modelo local MLX e transportes simulados. O estado da aplicação ao fim de cada ensaio confirmou `budget.spent = 0` e `budget.reserved = 0`. O plano pago foi encerrado pelo proprietário; a cota histórica abaixo não autoriza novos envios.

12/12/2026. Uma única solicitação de texto ao snapshot gpt-5.4-mini-2026-03-17, via server/models.py no banco principal. O projeto sintético de homologação foi arquivado para manter o vínculo com o registro financeiro. Usou somente uma pergunta e memória de teste. Nenhum arquivo do proprietário foi transmitido.

| Métrica | Valor |
| --- | ---: |
| Teto autorizado | US$ 5,00 |
| Teto operacional | US$ 4,50 |
| Maior reserva por envio | US$ 0,3036000 |
| Tokens de entrada reportados | 278 |
| Tokens de entrada em cache | 0 |
| Tokens de saída reportados | 6 |
| Entrada calculada | US$ 0,0002085 |
| Saída calculada | US$ 0,0000270 |
| Total calculado | US$ 0,0002355 |
| Reservas pendentes | US$ 0 |
| Valor faturado | Não consultado |

O [preço padrão do modelo](https://developers.openai.com/api/docs/models/gpt-5.4-mini) é de US$ 0,75 por milhão na entrada, US$ 0,075 em cache e US$ 4,50 na saída. A medição da resposta confirma os tokens. A conta não foi acessada para conciliar descontos, impostos ou diferenças de cobrança. A diferença de US$ 0,3033645 entre reserva e custo estimado foi liberada. Tempo de 1.881 ms. Os dados de teste em outros bancos e a inferência local não consomem crédito OpenAI.

O gateway usa inteiros em bilionésimos de dólar. Cada chamada reserva a janela completa de 400 mil tokens não cacheados mais 800 tokens de saída, deliberadamente conservadora. O bloqueio pode começar antes do limite se faltar espaço para uma chamada máxima. Erros sem medição após tentativa de rede mantêm o valor reservado. Sem tentativas automáticas, imagens, embeddings pagos ou subagentes pagos. O cliente HTTP usa destino fixo, nível padrão, sem proxy de ambiente, redirects ou ferramentas. Preços válidos no código até 12/01/2027, depois o envio fica bloqueado até nova revisão.

Preserve .data/moki.sqlite3 e sua versão mais recente. Duplicar o ambiente, apagar o banco ou restaurar snapshot antigo rompe a contabilidade global. Nunca opere duas cópias com a mesma chave. Testes fora do caminho principal recusam a credencial real. O limite vale para os envios deste aplicativo.

A versão de entrega requer confirmação individual da prévia de texto e contexto, vinculada pelo servidor ao conteúdo exato. A chamada de homologação antecedeu a inclusão dessa prévia. A nova etapa foi validada com transporte simulado, sem nova cobrança. Cada tentativa paga ancora o identificador da reserva em .local/budget-anchor antes de iniciar a rede. Se essa referência faltar em uma base com cobranças ou divergir da última reserva, a aplicação bloqueia novos envios. A salvaguarda não resiste a remoção ou reversão deliberada conjunta do livro e da âncora.
