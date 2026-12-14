# Mission Control do Moki V2

A interface usa React 19, TypeScript e Vite. O servidor do Moki entrega o build em `/moki/` e recebe operações em `/moki/api`. Abra pelo [inicializador](../scripts/iniciar.sh) da pasta principal. Um servidor Vite sozinho não tem os dados nem emite a sessão. A instalação nativa do Mac usa a porta 8765. Na instalação local em Docker, abra pelo comando `./scripts/compose.sh abrir` a partir da raiz. O Docker usa a porta 8766 e mantém a IA paga desligada. Confira a disponibilidade do modelo local em **Configurações**.

## Uso diário

- **Criar projeto** abre um espaço separado. Os modelos oferecem objetivos e instruções editáveis. **Explorar exemplo** cria um projeto com materiais fictícios e inicia uma pesquisa local real.
- **Arquivos** recebe material autorizado. O texto extraído pode ser consultado sem executar HTML. O download preserva o original. A opção de importação pública pede confirmação antes de contatar a NASA.
- **Operações** acompanha a fila. Para testar o laboratório no projeto de exemplo, escolha **Auditoria defensiva**, selecione `headers.json`, defina objetivo e critério e confirme a autorização sobre o arquivo. Para pesquisa, a síntese local opcional depende do modelo instalado.
- **Evidências** inclui a linha do tempo de coleta. **Grafo** separa grupos desconectados. Clique em uma entidade ou escolha seu nome no seletor para filtrar. O desenho mostra até as primeiras 80 relações filtradas, organizadas por grupo. A lista abaixo contém todas as relações do filtro e permite consultar a origem.
- **Relatórios** permite ler, baixar Markdown e imprimir. **Contexto** dá acesso às memórias, instruções e arquivamento. Arquivar deixa o projeto disponível para leitura. A restauração libera a edição.
- **Conversa** dá prioridade à IA local quando disponível. Ao selecionar OpenAI, confira a mensagem, o contexto e as instruções na prévia preparada no Mac. Expanda as seções para ler o texto. O mascaramento é parcial. Cancele e edite se encontrar informações sensíveis. Um envio externo depende de aprovação individual e de reserva financeira no servidor. A ação **Usar como objetivo** nas mensagens do proprietário abre um rascunho de operação com até 500 caracteres. Confira o objetivo, as fontes, o escopo e o critério antes de iniciar.
- A seção **Trechos de contexto** nas respostas identifica arquivos que estavam disponíveis ao modelo. Uma referência não comprova que o modelo usou o trecho. Clique para abrir o texto extraído com o intervalo destacado. A posição começa em zero e conta pontos de código Unicode. Após uma busca, use **Voltar ao trecho** para restaurar o destaque.
- **Ferramentas** diferencia integrações utilizáveis de candidatas. Abra os detalhes de uma capacidade configurável para definir se ela pode participar de novas operações. **Recursos** separa valores reservados do custo calculado.
- O botão de pausa no topo suspende a execução em todos os projetos. Após liberar, retome cada operação desejada.

| Tecla | Ação |
| --- | --- |
| ⌘ K | Buscar projetos, fontes e ações |
| ⌘ B | Alternar a navegação |
| ⌘ J | Alternar a conversa do projeto |
| ? | Abrir os atalhos |
| Esc | Fechar uma janela |
| Enter | Enviar mensagem no computador |
| Shift Enter | Quebrar a linha da mensagem |

Ctrl também funciona no lugar de ⌘. Em telas estreitas, deslize as abas horizontalmente. Use a gaveta de conversa para abrir o chat sem perder o projeto. No desktop, arraste os divisores verticais ou selecione o divisor pelo teclado e use as setas.

## Pesquisa web

Esta função consulta um conjunto selecionado de fontes públicas ou lê artigos indicados pelo usuário. A cobertura depende da fonte, do idioma, da data e da disponibilidade do site. O navegador não pesquisa em segundo plano.

1. Em **Início**, escreva uma pergunta ou cole o endereço HTTPS de um artigo público. Clique em **Planejar**. Sem projeto escolhido, a consulta cria um projeto quando você a autorizar. Para escolher um projeto existente, abra o planejador em branco ou use o lápis da prévia. Dentro do projeto, use **Pesquisa web** na visão geral, em **Operações** ou na paleta de comandos.
2. Na conversa, escolha **Web** junto ao seletor de IA. Se não houver modelo disponível, esse modo continua funcionando. O Moki também sugere o planejador ao reconhecer uma URL ou palavras de busca no rascunho. A sugestão não envia o texto. Em **Ler por link**, deixe a pergunta vazia para receber uma pergunta de leitura. Use até dois artigos por pesquisa. Informe o endereço HTTPS final da publicação, com até 500 caracteres, sem parâmetros de consulta nem fragmentos. O leitor não segue redirecionamentos.
3. Leia a prévia local. O campo **Termos de busca** é editável. Selecione até quatro fontes, confira a finalidade de cada uma em **O que cada fonte cobre** e use **Atualizar prévia** após editar. Na leitura de artigos, a busca adicional por tema é opcional.
4. Confira os termos, os destinos e os endereços em **O que será transmitido**. O SIDRA recebe a consulta fixa dos três últimos meses do IPCA nacional, sem seus termos de busca. Os sites podem ver seu IP. Retire dados pessoais e nunca informe links privados, de convite, de sessão ou com credenciais. Somente **Autorizar e pesquisar** inicia a consulta. A pesquisa web não usa a OpenAI. A síntese opcional depende de um modelo local disponível.
5. Acompanhe as etapas em **Operações**. Você pode pausar, retomar e cancelar. Ao sair da tela, a pesquisa continua enquanto o Moki estiver ativo. Abra a conversa da pesquisa para acompanhar seu andamento ou voltar à resposta.
6. Escolha uma referência numérica na resposta, no chat ou no relatório. Confira o recorte, o tipo do material, a procedência, a data e os alertas. A contagem de datas completas só inclui publicações com dia, mês e ano. Um resumo do Ipea pode informar só o ano. O link HTTPS abre o site externo no navegador e revela seu IP ao site. **Ler esta página** propõe uma nova prévia de leitura para links diretos de notícias do IBGE ou do GDELT, sem consulta automática. Fichas, busca em arquivos e outros registros bibliográficos mantêm o link externo quando disponível.
7. Filtre os recortes por texto, fonte, repetição, alertas e parecer. Domínios diferentes podem publicar a mesma notícia. Uma coincidência ou um alerta exige revisão. O SHA-256 identifica o recorte arquivado, sem atestar a veracidade do conteúdo. Registre seu parecer com até 600 caracteres de anotação ou salve o recorte como arquivo e evidência. Nenhuma dessas duas ações baixa a página novamente.
8. **Comparar recortes** reúne duas fontes da mesma pesquisa. Escolha os trechos A e B. Mesmo com filtros na lista, os seletores oferecem todos os recortes da operação e preservam a seleção ao abrir uma fonte. Os destaques comparam a escrita de números, siglas e possíveis nomes no texto. A comparação local ignora diferenças entre maiúsculas e minúsculas e procura sequências de iniciais maiúsculas e siglas. Pode omitir nomes ou marcar títulos. Diferenças de forma, unidade ou período pedem leitura do contexto. O destaque por si só não comprova contradição nem veracidade.
9. **Reler esta página** prepara outra consulta individual de um artigo e solicita autorização. **Versões de [n]** aparece quando há outra coleta de uma mesma página no projeto. O indicador de mudança compara o SHA-256 do conteúdo público normalizado. O SHA-256 do recorte identifica o trecho selecionado, que pode variar com a pergunta. Confira as duas datas de coleta e abra a versão anterior ou atual para registrar seu parecer na pesquisa correspondente. Esta comparação usa apenas os dados locais existentes.
10. **Refinar pesquisa** reutiliza a pergunta e o plano. **Nova pesquisa** abre outro pedido na mesma conversa. Cada consulta exige nova prévia e autorização. **Exportar JSON** inclui os pareceres atuais. O relatório em Markdown preserva o estado da pesquisa no encerramento.

O [contrato de pesquisa](../docs/architecture/web-v2.md) descreve os campos e os caminhos. O cliente solicita o plano com `POST /web/plan` pela mesma origem. Qualquer alteração invalida o plano anterior. A confirmação usa somente os campos devolvidos na prévia, exceto os avisos, e inclui `approved` em `POST /web/start`. O navegador associa as referências a registros da operação no projeto atual. Se um número não corresponder a uma fonte disponível, ele permanece como texto.

## Decisões de interface e segurança

O build estático usa a mesma origem do servidor. O endereço inicial contém um ingresso local de uso único no fragmento. `src/api.ts` retira o fragmento e troca o ingresso por uma sessão HttpOnly. O armazenamento local do navegador retém somente preferências visuais. Rascunhos de conversa são voláteis e deixam de existir ao sair do projeto ou recarregar a página. O conteúdo persistente é responsabilidade do servidor.

O [contrato](../docs/architecture/api.md) orienta os tipos de `src/model.ts`. Cada consulta de projeto tem chave própria. O cache fica em memória, descarta consultas inativas e usa eventos do servidor para atualizar a tela. A consulta periódica mantém o painel funcional em caso de perda dos eventos. Operações ativas são consultadas a cada dois segundos enquanto a janela está visível. O cliente evita novas tentativas automáticas de escrita ou inferência.

Antes do envio externo, o navegador solicita ao servidor local uma prévia via `POST /projects/{id}/preview` com a pergunta e o identificador da conversa, quando existente. Cancelar descarta a prévia sem criar uma conversa. A confirmação inclui o identificador de integridade da prévia. Se o contexto mudar antes da autorização, o servidor rejeita o envio com HTTP 409 antes da cobrança. O navegador mantém o rascunho para nova revisão. Outras interrupções, inclusive após o envio, também podem retornar 409. Confira a mensagem de erro e os recursos antes de repetir.

O Markdown exibido aceita uma lista restrita de elementos. Imagens, links clicáveis, formulários, scripts e objetos embutidos nas respostas ficam desabilitados. Links explícitos em metadados de fontes e do catálogo usam HTTPS com separação da janela e supressão do referenciador. A interface não registra service worker. Fontes, SVGs e ícones são locais. O manifesto descreve o aplicativo web.

A ilustração de abertura em `src/components/Field.tsx` usa árvores, montanhas e uma lua verde em camadas com as poses desenhadas a partir das referências locais. A animação respeita a preferência de movimento reduzido. A publicação externa depende de revisão de direitos dos materiais originais e derivados.

## Verificação reproduzível

No Mac, com o ambiente Python do projeto, Node 24 e Chrome disponíveis, execute os comandos a partir de `web/`.

### Verificar em paralelo sem substituir a interface em uso

Com as dependências já instaladas, gere uma versão isolada em `.local/preview-ui` e execute a suíte contra o servidor descartável. A pasta `web/dist` fica preservada.

```sh
npm run check
./node_modules/.bin/vite build --outDir ../.local/preview-ui
MOKI_TEST_FRONTEND=preview-ui MOKI_A11Y_EXTENDED=1 ./node_modules/.bin/playwright test
```

Os cenários de `tests/web.spec.ts` usam respostas sintéticas de `tests/web-mocks.ts` nas rotas da pesquisa e nas telas de resultados. O servidor de teste mantém o acesso a fontes públicas bloqueado. Estes cenários validam a interface, o consentimento, os atalhos, as referências, a leitura móvel, os pareceres, a comparação de versões e o download. O caso de `tests/web-local.spec.ts` usa o servidor real em uma base temporária, com `MOKI_BLOCK_PUBLIC=1`. Verifica a prévia do IPCA, a execução até o bloqueio de rede, a persistência após recarregar a página, a exportação e o relatório. A homologação dos provedores reais é separada.

### Compilar para a instalação local

A sequência a seguir reinstala as dependências do cliente e substitui `web/dist`. Use em uma cópia de desenvolvimento ou ao atualizar a instalação. O comando adicional `npm audit` consulta o registro de dependências.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run build
npm test
MOKI_A11Y_EXTENDED=1 npm test
npm audit
```

O build verifica TypeScript e gera `dist/licenses.md` com as licenças das dependências empacotadas. O grafo e o Markdown são carregados sob demanda. O navegador usa Playwright, o [servidor efêmero de teste](../scripts/browser-test.py) e um SQLite separado em cada cenário. Os testes bloqueiam chamadas de IA e importação pela rede. A primeira prova usa o servidor local real para preparar a prévia. Os envios de mensagens são interceptados. As respostas sintéticas dos casos de consentimento são identificadas em `tests/consent.spec.ts`. As provas reais dos provedores pertencem à validação do servidor.

O modo estendido aplica regras automatizadas WCAG 2.0 e 2.1 A e AA do Axe a telas adicionais. A análise automática tem alcance parcial. Testar em Chrome com larguras de celular também não comprova comportamento em aparelho físico ou em Safari.

## Referências consultadas

- [React para aplicações cliente](https://react.dev/learn/build-a-react-app-from-scratch) e [build de produção do Vite](https://vite.dev/guide/build.html) embasam a entrega estática sob prefixo específico. As [opções do build](https://vite.dev/config/build-options.html#build-license) permitem incluir as licenças.
- [TanStack Query](https://tanstack.com/query/latest/docs/framework/react/guides/important-defaults), [invalidação de consultas](https://tanstack.com/query/latest/docs/framework/react/guides/query-invalidation) e [eventos enviados pelo servidor](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events) orientam a atualização do estado.
- [Geist local](https://fontsource.org/fonts/geist/use), [Lucide](https://lucide.dev/guide/react), [Motion acessível](https://motion.dev/docs/react-accessibility) e [LazyMotion](https://motion.dev/docs/react-lazy-motion) orientam tipografia, ícones e carregamento das animações.
- [Raycast](https://manual.raycast.com/navigation) serviu como referência para busca e teclado. [React Resizable Panels](https://github.com/bvaughn/react-resizable-panels), [divisores acessíveis](https://www.w3.org/WAI/ARIA/apg/patterns/windowsplitter/) e [diálogos nativos](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog) sustentam o controle de painéis e foco.
- [Cytoscape.js](https://js.cytoscape.org/#eles.components) separa os componentes conexos do grafo. [React Markdown](https://github.com/remarkjs/react-markdown) permite limitar os elementos renderizados.
- [Playwright](https://playwright.dev/docs/test-configuration) orienta configuração do navegador e validação de fluxos.

## Validação adicional no Mac

A partir da raiz, scripts/testar-navegadores.sh instala as versões de WebKit e Firefox correspondentes ao Playwright em .local/playwright, compila o cliente e repete os cenários nos dois motores e no Chrome. Há um roteiro por toque em 390 × 844 e validação de abertura de arquivos, retomada, observação de divergências, grafo e reutilização do plano. O WebKit do Playwright não equivale ao Safari instalado nem a um iPhone físico.

A página e seus links externos conservam a política no-referrer. As requisições privadas têm referrerPolicy same-origin para preservar a origem do POST no WebKit e Firefox. A API verifica Origin, Host, sessão e o cabeçalho de escrita.

No laboratório, reutilizar um plano exige nova autorização. Uma pesquisa de duas a oito fontes executa a conferência de divergências quando ativa em Ferramentas. A revisão crítica opcional é uma segunda leitura local, com o mesmo modelo e um contexto próprio. O motivo de uma eventual omissão fica indicado no relatório e no plano.
