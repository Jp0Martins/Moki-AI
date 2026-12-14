# Estado do Moki após a continuação

Registro feito em 12/12/2026, ao fim da continuação conduzida pelo Claude Code nesta máquina. O retrato anterior desta transferência foi cumprido; confira sempre o estado vivo antes de modificar qualquer coisa.

**V3 (inteligência e contrainteligência) concluída em 12/12/2026.** Veja `docs/v3/ESTADO.md`. O app principal roda a V3 após backup verificado e migração aditiva.

## Identificação do repositório

- Raiz local: `~/Desktop/Moki`, branch `main`, repositório somente local, sem remoto.
- A V1 permanece preservada no tag `v1-local-f895589`.
- A V2 foi concluída e validada localmente em 12/12/2026. Publicação e implantação continuam bloqueadas até autorização expressa do proprietário.

## O que foi feito nesta continuação

1. Trabalho preexistente da árvore revisado, entendido e preservado; nada foi revertido.
2. Biblioteca do projeto concluída e coberta por seis cenários de Playwright (vazio, cronologia, filtros, navegação com retorno, versões, celular e paleta).
3. `server/literature.py` revisado, conferido contra a documentação pública do OpenAlex de dezembro de 2026 e integrado: catálogo, sugestão, prévia, consentimento, isolamento, deduplicação por DOI com a Crossref, avisos de retratação e 46 testes offline.
4. Correções de segurança do leitor e validação dos feeds commitadas com testes determinísticos.
5. Cálculo determinístico da população concluído, com variação entre estimativas; o roteiro de ensaio espera `generated=false` nesse caso, e o ensaio ao vivo passou de ponta a ponta (a falha registrada na transferência foi resolvida).
6. Conversa dirigida sobre dois recortes aprovada na conferência de referências e valores, ao vivo e em replay offline com o modelo real.
7. Suítes completas: 1087 testes nativos aprovados e 5 pulados; suíte web nos motores disponíveis; ensaio público com 26 capturas em `docs/testing/v2`; Compose descartável aprovado com as três imagens reconstruídas do código final.
8. Documentação de estado, tarefas, testes, limitações, inventário, consumo e entrega atualizada. Histórico em `git log`.

## Consumo e limites

- Nenhuma chamada paga na continuação. `budget.spent = 0` confirmado ao fim de cada ensaio. A chave OpenAI não foi lida nem usada.
- Pesquisas ao vivo usaram somente os temas fixos e impessoais do roteiro, com prévia visível: IPCA, energia solar, o artigo da NASA indicado pelo proprietário e a população de Portugal. Uma conferência de documentação consultou `help.openalex.org`.
- Banco principal, backups, âncora, originais e serviços Docker alheios intocados. O app principal foi encerrado por `scripts/encerrar.sh` para os ensaios e religado ao final.

## Para retomar

Leia `docs/PROJECT_STATE.md`, `docs/v2/ESTADO.md` e `docs/TASKS.md`. As proteções do `CLAUDE.md` da raiz continuam valendo integralmente.
