# Estado do Moki em 12/12/2026

**V3 validada localmente.** Missões de inteligência e contrainteligência com OSINT persistente, ensaio real sobre a Fortinet e migração do banco principal após backup verificado. Consulte [docs/v3/ESTADO.md](v3/ESTADO.md), [arquitetura](architecture/intel-v3.md) e [ensaio](testing/v3/README.md). Nenhuma chamada paga.

**V2 validada localmente.** A pesquisa em fontes abertas, a Biblioteca do projeto, o índice OpenAlex, os cálculos determinísticos e as correções de segurança do leitor foram concluídos, testados e documentados nesta data, sem nenhuma chamada paga. Consulte [docs/v2/ESTADO.md](v2/ESTADO.md), o [relatório de testes](TEST_REPORT.md) e as [limitações](KNOWN_ISSUES.md). A V1 permanece preservada em `v1-local-f895589`. Publicação e implantação continuam bloqueadas até autorização do proprietário.

Para iniciar: abra **Abrir Moki.command** na pasta Moki da Mesa ou execute `./scripts/iniciar.sh`. O serviço atende em `http://127.0.0.1:8765` e o login usa o ingresso efêmero impresso pelo lançador. Para encerrar, `./scripts/encerrar.sh`. Reprodução isolada por Compose: leia [docs/testing/compose.md](testing/compose.md).

# Estado da V1 em 12/12/2026

Candidata local em avaliação no Mac, com interface, inferência local, pesquisa, comparação, revisão crítica e laboratório defensivo integrados. Os cinco originais têm hashes registrados e ficam na raiz. Estão fora do repositório e da distribuição.

O Qwen roda com MLX no Mac. Uma chamada paga de homologação utilizou exclusivamente conteúdo sintético. O histórico e a reserva encerrada estão em .data/moki.sqlite3 no projeto arquivado. Não repetir o teste pago. IA externa somente sob confirmação e com a contabilidade preservada. A instalação não exige chave para uso local.

Sem publicação ou acesso ao servidor. O portal, Alfred e os projetos profissionais permaneceram intocados. Consulte [tarefas](TASKS.md), [testes](TEST_REPORT.md) e [limitações](KNOWN_ISSUES.md).

## Fechamento da avaliação local

- 275 testes de núcleo e distribuição, 45 execuções de navegador e 26 capturas. O [guia de avaliação](AVALIACAO.html) funciona offline. O [relatório de entrega](DELIVERY.md) organiza o escopo, os resultados e as decisões.
- A instalação preparada ocupa aproximadamente 2,8 GiB. O atalho Abrir Moki.command abre uma sessão no serviço de loopback. O estado atual pode ser conferido por scripts/status.sh. A abertura repetida conservou uma única instância.
- A pasta release guarda o ZIP do código local com SHA-256. A reinstalação em pasta isolada recuperou o trabalho após dois reinícios, validou cópia e inferência local. Os ensaios não alteraram o faturamento e as cópias de teste foram descartadas.
- A API principal confirmou uma chamada paga sintética, US$ 0,0002355 calculado, sem reserva pendente. A data de revalidação da tabela consta no relatório de consumo. O modelo do Mac funciona sem essa tabela.
