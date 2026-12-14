# Contrato de pesquisa pública · Moki V2

Todos os caminhos são relativos a /moki/api e seguem sessão, escopo e proteção já existentes. A V2 usa o worker e os controles das operações. A consulta depende de ação explícita na interface, com plano gerado sem rede. A IA de síntese é exclusivamente local. O contexto de projetos e a pergunta inteira nunca são parâmetros automáticos de busca. Os sites recebem o endereço IP e as palavras de busca confirmadas ou a URL indicada.

```ts
type Provider = {id:string; name:string; purpose:string; language:string; enabled:boolean}
type WebRequest = {
 question:string // 3..500. Ao colar um link, separar em urls e preencher a pergunta se necessário.
 project_id?:string|null // null cria novo projeto ao autorizar
 conversation_id?:string|null // conversa no projeto existente. Sem id, cria uma conversa da pesquisa.
 terms?:string // 2..100, palavras de pesquisa, em branco sugere localmente
 providers?:string[] // até quatro chaves. Omitir para sugestão. [] se apenas endereços
 urls?:string[] // até dois links HTTPS de artigos, 500 caracteres cada
 synthesize?:boolean // default conforme modelo local disponível
}
type WebPlan = Required<WebRequest> & {fingerprint:string; warnings:string[]}
type PublicResult = {
 id:string; number:number; provider:string; title:string; url:string; host:string;
 kind:string; published:string; created_at:string; excerpt:string; sha256:string;
 flags:string[]; duplicate_of:number|null; cited:boolean; document_id:string|null;
 evidence_id:string|null; verdict:'pending'|'supports'|'disputes'|'unclear'; note:string
}
type WebCase = {
 terms:string; providers:string[]; urls:string[]; synthesize:boolean; conversation_id:string;
 answer:string; generated:boolean; results:PublicResult[]; notes:string[];
 coverage:{domains:number; distinct:number; dated:number; flagged:number}
}
```

- GET /state inclui web:{providers:Provider[],reader:boolean}. Provedores de pesquisa são dinâmicos. Usar nomes via id. O leitor corresponde a provider "article", não aparece em providers. Em Ferramentas, chave "web_"+id e "web_article" para o leitor permitem configuração com PATCH /tools/{key}. Capacidade desligada não pode ser usada. Uma ação de busca em andamento ou pausada impede desativação de sua fonte.
- POST /web/plan WebRequest devolve WebPlan. Se urls contém links e providers for omitido, planeja só as leituras. Qualquer edição pede recalcular o plano em rede local. Mostrar termos, provedores e links finais antes de confirmar. A consulta privada não pode ser enviada automaticamente à internet.
- POST /web/start manda a resposta exata da prévia com approved:true, sem warnings. Retorna {project_id:string,operation_id:string,conversation_id:string}. Abrir o detalhe da operação. Sem nova mensagem manual no compositor.
- GET /projects/{pid} inclui operations com kind "web", goal é a pergunta. Em cada Operation web há web:WebCase. Progressos e controles normais de pausa, retomada, cancelamento e reutilização do pedido com nova prévia. As duas mensagens são acrescentadas à conversa no encerramento, com campo opcional operation_id. Referências no texto com [1], [2] abrem o item numerado. notes são alertas e limitações. Um domínio não comprova independência. flagged conta resultados com alertas e distinct desconta repetições detectadas. Um achado duplicado aponta ao número original. O hash cobre o recorte arquivado. A interface oferece um link externo seguro, com texto, observações e origem no próprio Moki. Nunca interpretar HTML do material.
- POST /projects/{pid}/web/{oid}/sources/{id}/save {} cria um arquivo .txt do recorte e uma evidência vinculada. Idempotente. Retorna {document_id:string,evidence_id:string}. Não baixa novamente a página.
- PATCH /projects/{pid}/web/{oid}/sources/{id} com {verdict,note} registra uma avaliação humana da fonte em relação à pergunta, até 600 caracteres, mesmo sem salvar. Após alteração, atualizar estado. O relatório automático é um registro do momento da conclusão.
- O relatório da pesquisa está em reports, por operation_id. GET /projects/{pid}/web/{oid}/export retorna um anexo JSON com posição das referências e anotações atuais, inclusive sem instalação do modelo.

## Garantias de execução

A confirmação assina, localmente, o JSON canônico da prévia, um valor aleatório, a época de parada e a expiração. A assinatura HMAC dura dez minutos e perde validade ao reiniciar a API. A operação já autorizada é durável. O identificador de uso único é protegido no banco por restrição de unicidade. A primeira etapa inclui um SHA-256 do escopo resolvido, com pergunta, termos, fontes, links, IA, projeto, conversa e operação. O worker recusa uma divergência. Essa conferência detecta inconsistências acidentais. Quem controlar o usuário do sistema ou puder reescrever o banco e todos os hashes ainda controla a instalação.

Uma consulta recebe reserva própria por etapa e persiste antes da saída de rede. Há até 60 reservas em uma hora móvel na mesma instalação. Aguarda cinco segundos entre consultas de um provedor ou servidor de artigo, sete no GDELT. SIDRA e IBGE compartilham um contador. Uma leitura inclui robots.txt e, quando permitido, o documento. A pausa interrompe a etapa ativa. Se já havia reserva sem resultado confirmado, o worker omite o reenvio e registra a lacuna. O proprietário pode refazer a pesquisa com nova prévia.

A síntese usa exclusivamente o adaptador local, uma execução com medição por operação. Um erro de conexão ou de síntese preserva outras fontes. Uma busca sem resultados deixa um relatório de tentativas sem inventar evidências ou atribuir um parecer. Se a geração referir uma fonte não selecionada, deixar um parágrafo sem referências, incluir marcadores suspeitos ou apresentar números sem base nos trechos citados, o Moki mantém a leitura direta. A checagem estrutural não garante fidelidade semântica.

## Comparação e versões

Em artigos lidos, PublicResult pode incluir content_sha256. O digest representa o JSON compacto UTF-8 do título e do texto extraído com espaços normalizados e minimização de contatos, antes da seleção do trecho. O limite do leitor é de 100 mil caracteres. A comparação não cobre scripts, mídia, anúncios removidos, apresentação nem bytes originais. O campo sha256 sempre cobre apenas o excerpt UTF-8 exportado.

WebCase inclui history. Cada elemento traz number, previous_number, operation_id, created_at da leitura anterior e status igual a same ou changed. O vínculo exige a mesma URL normalizada e o mesmo projeto. Só se considera a versão prévia mais próxima entre as leituras arquivadas. O usuário decide quando consultar de novo. Não há coleta periódica. A vista lado a lado é local e só realça diferenças. A veracidade permanece sujeita à avaliação humana.

A exportação JSON contém o estado da pesquisa, as fontes, pareceres, lista de etapas, relatório e marcação de tempo. A opção de salvar exige que o recorte confira com o SHA-256 e não contenha indício de instrução hostil. Materiais isolados continuam disponíveis para revisão no relatório e no JSON. O servidor não os coloca no contexto do chat por iniciativa própria.
