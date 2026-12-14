# Moki V2 · Pesquisa pública para avaliação no Mac

**12 de dezembro de 2026.** A V2 acrescenta à candidata V1 a pesquisa em fontes abertas com consentimento, a Biblioteca do projeto e a conversa dirigida sobre recortes, tudo validado localmente e sem consumo pago.

**Começar**: abra **Abrir Moki.command** e use **Pesquisa web** no início ou dentro de um projeto. A prévia mostra exatamente os termos, fontes e endereços que serão transmitidos; nada é enviado sem a sua autorização. O endereço local é `http://127.0.0.1:8765`.

| Área | O que o proprietário pode fazer |
| --- | --- |
| Pesquisa | Perguntar, revisar a prévia, autorizar, acompanhar, pausar, retomar e cancelar. Doze fontes com configuração individual em Ferramentas. |
| Fontes | Abrir cada recorte com hash, parecer humano, salvamento como arquivo e evidência, link externo seguro e exportação JSON. |
| Biblioteca | Consultar todos os recortes do projeto por cronologia de coleta ou publicação, com busca, filtros e versões de releitura. |
| Comparação | Comparar dois recortes ou versões da mesma página lado a lado, e perguntar à IA local sobre um ou dois recortes com resposta conferida. |
| Cálculos | População do Banco Mundial e série mensal do IPCA respondidas por cálculo local determinístico, com fontes citadas. |

Capturas da V2 em [docs/testing/v2](testing/v2). Resultados em [TEST_REPORT](TEST_REPORT.md), estado em [v2/ESTADO](v2/ESTADO.md), limitações em [KNOWN_ISSUES](KNOWN_ISSUES.md). Reprodução por Compose em [testing/compose.md](testing/compose.md). Publicação e implantação seguem bloqueadas até autorização expressa.

# Moki V1 · Entrega para avaliação no Mac

**12 de dezembro de 2026** · Mission Control · Stay curious.

Comece pelo [guia visual com 26 capturas](AVALIACAO.html). Para experimentar a aplicação, abra **Abrir Moki.command** na pasta Moki da Mesa. Escolha **Explorar exemplo**. O caso fictício Horizonte funciona com o modelo do Mac, sem precisar usar a OpenAI.

![A operação Horizonte pausada na fila do início](testing/screenshots/02-fila.png)

## 1. Resumo

O Moki reúne perguntas, documentos e trabalhos persistentes em um espaço por projeto. O primeiro caso compara duas versões de um calendário, identifica os dias 18 e 21 e permite conferir os originais. Uma leitura generativa opcional ajuda a avaliar o que falta confirmar. A entrega fica em ~/Desktop/Moki, com Git apenas local. O banco principal preserva um projeto sintético arquivado, necessário para a trilha de consumo. Não há projetos de exemplo ativos pré-preenchidos.

## 2. Funcionalidades implementadas

| Área | O que o proprietário pode fazer |
| --- | --- |
| Projetos | Criar, editar, arquivar e restaurar. Definir instruções, importar arquivos, consultar originais, registrar e remover memória e retomar conversas. |
| Agente | Conversar em português com IA real, localizar trechos relevantes e abrir o original na região fornecida ao modelo. Transformar pergunta em proposta de operação. |
| Operações | Escolher objetivo, fontes, critério e análises opcionais. Acompanhar em tempo real, pausar, cancelar, retomar ou reutilizar o plano. Interromper a execução global. |
| Investigação | Organizar fatos, alegações, inferências e hipóteses, consultar divergências entre fontes, montar relações, explorar o grafo e obter relatórios em Markdown para download ou impressão. |
| Segurança | Conferir configurações estáticas em laboratório autorizado. Controlar quatro métodos de análise e consultar eventos do projeto e das alterações globais. |
| Recursos | Ver consumo por modelo e trabalho, custo, reservas, últimas tentativas, processamento, armazenamento e fila. Exportar dados financeiros em JSON. |

## 3. Funcionalidades parciais

O planejamento é baseado no tipo de missão, arquivos e permissões. As subtarefas de análise e segunda leitura usam o mesmo modelo local com contextos diferentes. A cobertura das fontes é validada pelo sistema. O cumprimento qualitativo do objetivo requer avaliação humana. A recuperação é textual e depende da pergunta. A cronologia mostra a coleta dos registros. A única consulta pública integrada é manual, em um feed fixo da NASA. A interface se adapta ao celular em testes locais de navegador.

## 4. Fora desta versão

Sem execução ofensiva de Red Team, exploração, descoberta de falhas em alvos reais, monitoramento de terceiros ou terminal do agente. Não há busca aberta na internet, OCR, áudio, vídeo, índice vetorial, cadastro arbitrário de plugins, orquestração distribuída ou múltiplos usuários. O card, a autenticação compartilhada e o serviço do HomeLab continuam como preparação documental. Sem publicação, deploy ou acesso ao Mini PC.

## 5. Arquitetura

[Monólito modular com execução persistente](architecture/operacao.md). A mesma origem entrega o cliente e a API. O servidor gerencia a sessão e o trabalho em segundo plano. O worker adquire uma etapa por vez com prazo de execução e registra o resultado em transação. O banco preserva os originais, os índices, as operações e o livro financeiro. Parsers e modelo rodam em processos restritos. Cada consulta de conteúdo é vinculada ao projeto. Consulte o [contrato](architecture/api.md).

## 6. Tecnologias e bibliotecas

Python 3.12, FastAPI, Pydantic, Uvicorn, SQLite WAL e FTS5, HTTPX, Qwen3-4B-Instruct-2507 quantizado via MLX, React 19, TypeScript, Vite, TanStack Query, React Resizable Panels, Cytoscape.js, Motion, Lucide e Geist. Testes com pytest, Playwright e Axe. [Versões, dependências e licenças](research/dependencias.md).

## 7. Decisões

Para um host e um proprietário, optei por SQLite transacional e worker separado. Isso simplifica a manutenção e permite uma cópia consistente do estado do projeto. A fila é local e tem recuperação por etapa. O frontend estático dispensa um segundo servidor. O Qwen usa o Apple Silicon e evita consumo pago por padrão. Esses compromissos, as alternativas e a portabilidade estão em [decisões](DECISIONS.md), [pesquisa do núcleo](research/core.md), [cliente](../web/README.md) e [modelo local](research/local-model.md).

## 8. Ferramentas especializadas

O [catálogo](TOOL_INVENTORY.md) contém 35 entradas. Nove capacidades locais e uma pública foram integradas. Incluem NetworkX, comparação entre fontes, Beautiful Soup, defusedxml para DOCX, pypdf, texto e dados estruturados, RSS e Atom, perfil HTTPS, manifesto npm e importação da NASA. As outras 25 permanecem indisponíveis. Os provedores de IA têm controle separado. Veja [formatos e ensaios](research/tools.md) e [regras do comparador](research/comparacao.md).

## 9. Identidade visual

Grafite e verde-limão #D7F03A, tipografias Geist e Geist Mono, assinatura moki., símbolo, wordmark, favicon, ícones, avatar, corpo inteiro, lupa e comemoração. O cenário de floresta, os gestos e as reações respeitam a preferência por menos movimento. A preferência de tema pode acompanhar o sistema. Consulte o [guia de marca](design/marca.md) e a [prancha](../assets/brand/identidade.png). As referências originais e a autorização para publicar a arte derivada precisam de revisão antes de uso externo.

## 10. Testes

O [relatório de testes](TEST_REPORT.md) documenta 275 testes do núcleo e distribuição e 45 execuções de navegador, com 15 cenários por motor. Passaram a recuperação em dois reinícios, o laboratório, a pesquisa em oito fontes, a análise com IA real, os controles de consumo, a verificação de isolamento e a restauração. Há um aviso do adaptador de testes. A prévia e a confirmação do envio pago foram testadas com transporte simulado. A chamada paga anterior foi real.

## 11. Problemas conhecidos

O modelo pode errar, repetir a síntese e interpretar mal uma fonte. Texto digitalizado sem camada de texto requer preparação externa. O comparador reconhece padrões delimitados. O servidor precisa do Mac acordado. O teste em janela estreita e com toque emulado não comprova um aparelho físico. Confira [limites de uso](KNOWN_ISSUES.md).

## 12. Consumo da OpenAI

Uma chamada sintética ao gpt-5.4-mini-2026-03-17. O provedor informou **278 tokens de entrada, 0 em cache e 6 de saída**. O custo calculado pelas [tarifas do modelo](https://developers.openai.com/api/docs/models/gpt-5.4-mini) é **US$ 0,0002355**. A reserva máxima era US$ 0,3036. Saldo operacional calculado de US$ 4,4997645 e reserva pendente zero no fechamento. Margem externa ao limite operacional de US$ 0,50. Fatura não consultada. [Detalhamento e controles](API_USAGE.md).

## 13. Recursos instalados

Ambientes Python da API e do modelo, dependências e build do cliente, auxiliares de abertura e do Chaves, nove arquivos de pesos e banco privado no Mac. Instalações restritas à pasta do projeto. Não foi necessário criar contas ou instalar serviços no sistema. O [inventário](development/recursos.md) informa os caminhos e tamanhos aproximados.

## 14. Recursos descartáveis

Foram removidos os bancos dos cenários temporários, cópias de instalação de ensaio, perfis temporários de navegador, saídas de teste, caches locais de desenvolvimento e navegadores auxiliares. O script de limpeza conserva a instalação utilizável. Não foram criados contêineres, volumes, tarefas agendadas ou repositórios remotos. As provas selecionadas ficam em docs/testing.

## 15. Riscos

Os diretórios .data e .local são privados e não entram no pacote. A base e suas cópias usam permissões do macOS, sem camada própria de criptografia. Verifique a sincronização da Mesa e a proteção de disco antes de importar dados pessoais. A cópia no mesmo volume não cobre perda do equipamento. Confira sempre a prévia antes de enviar contexto externo. A autorização para o laboratório deve existir sobre as amostras. Leia os [controles de segurança](security/limites.md).

## 16. Como iniciar

Na instalação desta Mesa, use o atalho da raiz ou o Terminal.

```sh
cd ~/Desktop/Moki
./scripts/iniciar.sh
```

O lançador abre o navegador e fornece o ingresso temporário. Para parar, use `./scripts/encerrar.sh`. Fechar a aba permite que o trabalho prossiga. Para reproduzir em uma cópia limpa no Mac, siga a [instalação e os requisitos](../README.md). A exportação de fontes exige nova instalação e não contém a chave, os pesos ou os dados da instalação principal.

## 17. Endereço local

[http://127.0.0.1:8765/moki/](http://127.0.0.1:8765/moki/) aceita somente conexões deste Mac. Se aparecer a tela de acesso, abra novamente pelo atalho. A sessão é descartada ao encerrar o serviço.

## 18. Capturas

[Guia visual offline](AVALIACAO.html) · [Galeria com 26 telas](testing/screenshots/README.md) · [Conversa](testing/screenshots/03-projeto.png) · [Divergência](testing/screenshots/04-divergencia.png) · [Grafo](testing/screenshots/05-grafo.png) · [Síntese](testing/screenshots/08-relatorio-ia.png) · [Celular](testing/screenshots/12-celular-chat.png).

## 19. Manutenção

Use `./scripts/status.sh` para verificar o serviço. Antes de qualquer manutenção, pare o Moki, rode `./scripts/backup.sh` e confira com `./scripts/backup.sh --verificar`. Preserve o banco e a âncora de consumo. A pasta release contém um ZIP com o identificador da revisão local e checksum. O [manual de manutenção](development/manutencao.md) explica recuperação e revalidação. A [passagem de contexto](HANDOFF.md) orienta futuras alterações.

## 20. Próxima implantação

A próxima decisão é a avaliação do proprietário. O plano do HomeLab (mantido fora do repositório público) descreve o card Pessoal ao lado do Alfred, o prefixo /moki/, a autenticação pelo gateway, isolamento, backups e reversão. Antes de publicar, conferir o ambiente real com autorização, portar o isolamento e o provedor de IA para Linux e homologar a autenticação, a recuperação e os dispositivos físicos. A versão do Mac permanece local.
