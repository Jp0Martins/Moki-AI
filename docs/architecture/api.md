# Contrato de integração local

Base /moki/api, cookie HttpOnly. JSON, erros {detail:string}, POST/PATCH/DELETE sempre com header X-Moki: 1 e Origin do browser, bodies JSON exceto upload. Todos IDs string UUID, timestamps ISO UTC. GET /state e GET /projects/{pid} (Workspace), atualizar a cada ~2s se ativo. GET /events SSE opcional evento message data "refresh" para invalidar. Abertura via launcher com #token=... faça POST /session {token} e remova o fragmento imediatamente antes de buscar state. POST /logout {}. Se 401 mostre instrução ./scripts/iniciar.sh na pasta Moki, que reabre autenticada. CSP permite estilos inline e imagens data/blob.
```ts
type Row={id:string,created_at:string}
type Project=Row & {name:string,goal:string,instructions:string,archived:boolean,updated_at:string}
type State={projects:Project[], emergency:boolean,models:{local:boolean,openai:boolean}, extensions:string[],
 tools:{id:string,name:string,category:'A'|'B'|'C'|'D',purpose:string,license:string,url:string,status:'available'|'disabled',limitations:string}[],
 budget:{limit:number,spent:number,reserved:number,calls:number,input_tokens:number,output_tokens:number,usage:{model:string,operation_id:string|null,cost:number,calls:number,input_tokens:number,output_tokens:number}[]}}
type Doc=Row & {name:string,size:number,sha256:string,source:string,preview:string}
type Finding=Row & {title:string,detail:string,classification:'fact'|'claim'|'inference'|'hypothesis',source:string,confidence:'low'|'medium'|'high',severity:'info'|'low'|'medium'|'high',document_id:string|null,operation_id:string|null,tool:string,sha256:string}
type Relation=Row & {subject:string,predicate:string,object:string,document_id:string|null,operation_id:string|null}
type Message=Row & {role:'user'|'assistant',content:string,model:string}
type Conversation=Row & {title:string,messages:Message[]}
type Operation=Row & {goal:string,kind:'research'|'security',criteria:string,status:'queued'|'running'|'paused'|'completed'|'cancelled'|'failed',steps:{name:string,status:'pending'|'running'|'completed'|'failed'}[],document_ids:string[],error:string,updated_at:string,summary:string}
type Workspace={project:Project,documents:Doc[],evidence:Finding[],relations:Relation[],conversations:Conversation[],operations:Operation[],reports:(Row & {title:string,content:string,operation_id:string|null})[],memory:(Row & {content:string})[],activity:(Row & {event:string,detail:string})[]}
```
POST /projects {name,goal,instructions} -> Project (nome 1..80, objetivo 1..1000, instruções 0..3000). PATCH /projects/{pid} mesmos campos opcionais e archived boolean. POST /demo {} -> Project. POST /emergency {enabled:boolean} pausa operações globais e desativa execução se true, depois retomar individualmente.
Rotas abaixo relativas a /projects/{pid}, projetos arquivados somente leitura.
- POST /documents multipart campo file até 4MiB e source (opcional <=500). GET /documents/{id} -> Doc & {text:string}. GET /documents/{id}/download attachment.
- POST /memory {content} até 1500. DELETE /memory/{id}.
- POST /evidence {title,detail,classification,source,confidence,severity,document_id?} título até 160 detalhe 3000 fonte 500. POST /relations {subject,predicate,object} cada até 100.
- POST /conversations {title} até 100 -> Conversation. POST /conversations/{id}/messages {content,model:'local'|'openai'} até 3000, síncrono até 180s -> Message (assistant). Falha não salva usuário. Padrão local. OpenAI somente com confirmação explícita de envio do contexto a cada mensagem (objetivo, instruções, histórico, memória, trechos de docs, evidências). Sem modelo mostrar setup.
- POST /operations {goal,kind,criteria,document_ids,authorized} -> Operation. Até 8 docs distintos, objetivo e critério 1..500, authorized boolean obrigatório true para security, apenas headers.json ou package.json de laboratório. POST /operations/{id}/{pause|resume|cancel} {}. Operações locais determinísticas, relatório Markdown automático ao concluir. POST /reports {title} até 160 consolida evidências do projeto.
- Respostas de escrita não especificadas podem ser ignoradas (recarregar). Atividade, operações, relatórios, documentos e evidências em ordem mais recente primeiro. Mensagens ordem cronológica. Nenhum HTML confiável.

## Aditivos da V1 em avaliação
- As mensagens aceitam approved booleano, obrigatório true ao escolher OpenAI. A interface coleta aprovação por envio. Modelos são descritos em models_info e a reserva aparece em budget.per_call_reserve.
- Operações aceitam synthesize booleano opcional, somente para pesquisa com modelo local instalado. A execução registra o vínculo com operation_id.
- PATCH /tools/{id} com enabled booleano controla research, compare, headers e dependencies. Não habilita integrações do catálogo que não foram homologadas.
- POST /projects/{pid}/sources/nasa com objeto vazio importa uma fonte pública fixa. Nenhuma URL é aceita como parâmetro.

## Confirmação de conteúdo e referências

POST /projects/{pid}/preview com {content, conversation_id} devolve {input, instructions, fingerprint}. conversation_id pode ser nulo na primeira pergunta. A prévia é local e não inicia conversa, reserva ou pedido externo. Um envio para OpenAI requer approved true e o campo fingerprint de 64 dígitos hexadecimais. O servidor assina a seleção, o texto, o projeto, o modelo, os limites, a geração da parada e a última reserva paga do projeto com HMAC e segredo efêmero. Se qualquer um mudar, recusa com 409 antes da reserva e do acesso à chave. Reiniciar invalida prévias. Sempre gere outra antes de um novo envio.

Mensagens do assistente podem ter references, uma lista de {document_id, name, position, length}. As posições são índices de base zero em pontos de código do texto extraído, antes do mascaramento. Os marcadores indicam contexto disponível ao modelo. Não demonstram que o modelo citou corretamente as fontes. Respostas de versões anteriores continuam legíveis sem marcadores.

## Processamento e cobertura

- GET /state inclui resources, com database_bytes, documents_bytes, documents, active, paused e processing_ms. Os bytes dos originais estão incluídos no banco. processing_ms é a soma das durações registradas pelas chamadas, sem equivalência com tempo de CPU ou tempo de relógio quando há concorrência.
- Operações podem solicitar review true junto de synthesize true. Exige pesquisa com modelo local. Cada passo novo em steps identifica action. Ao iniciar registra started_at e attempt e ao salvar o trabalho registra elapsed_ms e summary. Planos legados sem action podem continuar. Alterar o método compare via PATCH /tools/compare condiciona a conferência de duas ou mais fontes em novas pesquisas.
- Um achado compare referencia document_id e uma lista related_document_ids, ambos restritos à seleção da mesma operação. O hash desse achado abrange também os IDs relacionados. O relatório faz a ponte entre o nome, o identificador abreviado da versão e o SHA-256 completo.

O orçamento inclui price_until, blocked_reason quando aplicável e recent, com até 20 medições ou tentativas em ordem cronológica inversa. Os estados reserved, measured, unknown e failed indicam, respectivamente, execução em curso, medição recebida, envio sem confirmação de custo e falha sem cobrança prevista. Nenhum prompt ou token de sessão acompanha o histórico.

O painel inicial mostra até 16 operações em aberto, o mesmo limite de admissões da fila. GET /state retorna queue com id, project_id, kind, status, completed e total. O resumo omite os textos dos objetivos, etapas e arquivos. controls expõe as 12 últimas alterações globais de ferramentas e parada de emergência, visíveis em Configurações. O histórico específico permanece na atividade de cada projeto.
