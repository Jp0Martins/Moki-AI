# Operação segura no Mac

## Quem acessa

O usuário do macOS abre o Moki pelo Terminal. A API escuta apenas em 127.0.0.1:8765 e exige Host exato. O iniciador gera 32 bytes aleatórios e guarda o hash do ingresso por até 90 segundos. O fragmento de uso único é removido da barra pela interface. A sessão em memória dura até 12 horas. O cookie HttpOnly e SameSite Strict é limitado ao caminho /moki/. O encerramento do servidor invalida as sessões. As escritas exigem Origin exato e o cabeçalho X-Moki. Respostas privadas recebem no-store. O servidor não confia em cabeçalhos de proxy.

O HTTP de loopback não fornece TLS. Cookies não são isolados por porta. Evite outros serviços locais não confiáveis no mesmo host e extensões de navegador desconhecidas. Usuários e processos com controle da conta do Mac podem ler arquivos locais. A V1 pressupõe um proprietário confiável. A sessão local não substitui o gateway do HomeLab.

## Separação e dados

Cada acesso de domínio usa o ID do projeto e o ID do recurso. Chaves estrangeiras compostas reforçam essa regra. A busca textual, a memória, a conversa, o processamento e as evidências mantêm o escopo. A tela global mostra nomes de projetos e consumo agregado. Arquivar impede alterações e mantém os registros. Arquivar não apaga dados. A memória pode ser removida, inclusive pelo painel de contexto. Uma informação já incorporada em uma resposta antiga, relatório ou backup pode sobreviver à remoção.

O SQLite, os arquivos originais e as cópias em .data são privados pela permissão do diretório. Não há criptografia própria do banco, apagamento seguro ou política automática de retenção. A pasta Desktop pode ter sincronização configurada pelo usuário. O Moki não altera essas definições. Verifique o destino antes de importar conteúdo pessoal. Nunca use dados confidenciais sem avaliar permissões, proteção do disco e política de backup.

## Limites e ferramentas

- Até 80 projetos, 64 arquivos por projeto, 64 MiB de originais por projeto e 4 MiB por arquivo. Limite de 100 mil caracteres extraídos. Até oito arquivos por operação, 16 operações não encerradas no Mac, 80 operações por projeto. Até 60 conversas e 400 mensagens por projeto. SQLite limitado a 262.144 páginas por conexão do núcleo, tipicamente 1 GiB com páginas de 4 KiB. O WAL e os backups precisam de espaço adicional.
- Dois slots de ingestão HTTP, um worker padrão. Análise em processo separado com 7 segundos de CPU antes do sinal, 8 de teto, 12 segundos de tempo externo e fiscalização periódica de RSS a 384 MiB. Uma rajada entre amostras pode ultrapassar o valor. O perfil em server/parser.sb nega rede, abertura de subprocessos e gravações comuns. Permite recursos de sistema e leitura dos módulos necessários. Não é uma VM nem isolamento de kernel. O perfil de IA é separado e permite Metal. Ambos dependem do sandbox-exec obsoleto do macOS.
- Apenas arquivos locais nas tarefas de análise. O laboratório compara cabeçalhos declarados e manifestos npm com padrões de higiene. Não envia tráfego ao recurso avaliado. A fonte B consulta um único endereço HTTPS da NASA por ação explícita, sem redirecionamentos ou credenciais. Outros conectores e ferramentas de rede estão desativados. Não há API de terminal ou execução de programas escolhidos pelo agente.
- Entradas e saídas são não confiáveis. O parser recusa formatos imprevistos e alguns padrões de segredo. As detecções não são exaustivas. Downloads preservam bytes, exigem sessão, verificam SHA-256 e saem como anexos. Não abra arquivos suspeitos em programas externos. A interface restringe Markdown, imagens remotas e HTML. Respostas geradas não disparam comandos.
- A IA recebe dados em contexto delimitado, sob instruções separadas. Uma injeção ainda pode influenciar o texto do modelo. O modelo não recebe chaves, navegador, rede, autorização de ferramentas ou acesso a outros projetos. Revise a resposta e suas fontes. Selecionar OpenAI e confirmar transmite o contexto informado. store=false não promete retenção zero pelo fornecedor. Nunca importe credenciais.

## Inteligência autorizada (V3+)

A partir da V3 a inteligência deixa de ser "apenas documental e impessoal" e passa a operar **ancorada em autorização**, para uso de estudo e trabalho autorizado do proprietário. A regra não é mais "o sistema proíbe"; é "o sistema registra o escopo e a autorização, limita a taxa e guarda a prova".

- **Âncora.** Cada missão declara alvo, objetivo, escopo e a base de autorização: ativo próprio comprovado por token TXT no DNS ou arquivo no host, ou atestação registrada de permissão para o alvo (quem autorizou, quando, abrangência). A atestação fica no banco da missão e nos relatórios. Fora do escopo declarado, o sistema não dispara descoberta ativa nem exploração.
- **Alcance.** Dentro do escopo, a plataforma pode investigar organizações, infraestrutura e pessoas, acessar a internet pública de forma ampla e orquestrar ferramentas de descoberta e OSINT. A IA é o cérebro que escolhe parâmetros e ferramentas; a execução pesada roda no servidor/recursos do proprietário, não na LLM.
- **Contenção de taxa (a favor do usuário).** Toda chamada externa passa por limite por fonte e global, com intervalo mínimo e recuo progressivo em 429/503, para não sobrecarregar serviços, não queimar o IP e não ser bloqueado. Registrado em `intel_access` antes do GET, resistente a reinícios.
- **Acervo.** Links, documentos, textos e imagens tidos como valiosos são guardados na missão. O usuário apaga um dado específico; apagar a missão ou o projeto apaga tudo que estiver relacionado.
- **Defesas que permanecem.** Conteúdo externo nunca é instrução; selagem de escopo conferida a cada etapa; a LLM não recebe chaves, navegador livre nem acesso a outros projetos; HomeLab, Mini PC, SSH, GitHub, Chaves do macOS e a âncora financeira seguem fora de alcance sem pedido explícito.
- **Direção final.** Fontes atrás de Tor/onion e arquivos da deep web, mais o arsenal externo (ver `docs/intel/VISAO.md`), entram como passo futuro e documentado, sempre dentro do mesmo portão de autorização.

## Interrupção

A parada de emergência congela a fila, invalida o direito de gravação dos workers e interrompe novas inferências. A ação não apaga achados anteriores. Após liberar, retome cada operação. Uma solicitação externa já enviada não pode ser desfeita. O custo continua contabilizado mesmo se a resposta for descartada. Um download ou extração já iniciado pode terminar antes de ser descartado. Se a interface ficar indisponível, use scripts/encerrar.sh. A cópia mais recente do livro financeiro deve ser preservada.
