# Ensaio descartável do Compose

O [roteiro de validação](../../scripts/ensaio-compose.py) cria uma instalação temporária, exercita a API local e confere a restauração de uma cópia do banco do próprio ensaio. O navegador permanece fechado. A instalação nativa, a pilha pessoal, as credenciais do Mac e o banco do proprietário ficam fora do escopo.

## Preparação

Use o terminal na raiz do Moki, com o ambiente Python instalado, Docker local em execução e a porta 8766 livre. O ensaio recusa uma porta ocupada. Não encerra o programa que a está usando.

As imagens locais esperadas são `moki-v2-api:local`, `moki-v2-parser:local` e, para o perfil de IA, `moki-v2-model:local`. O ensaio usa `--no-build` e `--pull never`. Se precisar construir ou atualizar as imagens, faça isso antes de executar o roteiro. O comando de construção requer conexão para baixar dependências públicas e atualiza as tags locais. Não inicia serviços.

```sh
./scripts/docker-local.sh compose -f compose.yaml build
```

Para incluir o modelo, use a construção abaixo em lugar da anterior. Confira primeiro a [instalação local dos pesos](../research/local-model.md). A [imagem de inferência](../research/ia-linux.md) reutiliza os nove arquivos montados em leitura e exige os recursos do perfil Linux. Nenhum peso é baixado pelo ensaio.

```sh
./scripts/docker-local.sh compose -f compose.yaml -f compose.model.yaml build
```

## Execução

A opção básica verifica o fluxo inteiramente local.

```sh
.venv/bin/python -IB scripts/ensaio-compose.py
```

As duas opções adicionais são independentes e podem ser combinadas.

| Opção | O que autoriza e verifica |
| --- | --- |
| `--com-modelo` | Carregamento dos pesos em CPU, resposta ao cálculo sintético de 64 em 80, persistência da conversa e medição de tokens sem cobrança |
| `--publico` | Uma pesquisa de *energia solar* no Ipea pela API do Moki, sem síntese ou leitura de links. O Ipea recebe o termo e o IP de saída. O ensaio valida as somas SHA-256 dos recortes e salva uma fonte no projeto de teste |

```sh
.venv/bin/python -IB scripts/ensaio-compose.py --com-modelo --publico
```

A consulta pública depende da disponibilidade do Ipea e da rede. Falhas ou ausência de resultados verificáveis encerram essa rodada com erro. O script não substitui resultados reais por exemplos. O bloqueio do provedor pago é confirmado pelo estado da aplicação e por uma requisição local sem aprovação que deve retornar HTTP 403, antes de criar qualquer registro de consumo.

## O que é conferido

1. Nome aleatório `moki-v2-ensaio-…`, sem parâmetro para escolher uma pilha existente. A prévia confere a porta, o projeto, as imagens, os nomes dos recursos e o perfil de montagem.
2. Usuário e grupo 10001 no processo de teste de cada serviço, raiz somente leitura, privilégios restritos, limites de memória e processos, publicação apenas em loopback e processamento de documentos e IA sem rede. Os serviços não recebem variáveis da OpenAI nem o socket do Docker.
3. Autenticação por ingresso de uso único mantido na memória do processo. O estado sem sessão deve ser negado e a segunda troca do mesmo ingresso deve falhar. Os testes não imprimem o ingresso, cookies ou respostas brutas.
4. Dois projetos sintéticos independentes. O segundo não pode consultar um arquivo ou retomar uma operação do primeiro. A operação inicial é pausada após duas etapas concluídas e evidências persistidas.
5. Recriação de todos os contêineres com os mesmos volumes. O roteiro exige novos identificadores de contêiner, invalidação da sessão anterior, preservação da memória e do ponto de retomada. A pesquisa deve terminar com evidências das duas fontes e um relatório único.
6. Laboratório defensivo com o arquivo sintético `headers.json`. A execução sem autorização deve falhar. Na execução autorizada, os quatro controles devem produzir evidências e a configuração HSTS da amostra deve receber indicação de revisão. O laboratório não acessa alvos.
7. Cópia online do SQLite transmitida pela saída do processo local. A [rotina de recepção](../../infraestrutura/recuperar.py) confere o tamanho declarado e recusa reservas financeiras. A [verificação por restauração](../../server/backup.py) inclui integridade, chaves estrangeiras, hashes e índices de busca. A cópia fica somente no diretório temporário do teste.

## Limpeza e diagnóstico

Cada execução identifica seus contêineres, rede e volumes pelo nome do projeto e por um segundo rótulo aleatório `org.moki.ensaio`. A lista deve estar vazia antes da criação. O bloco de encerramento confere novamente os dois identificadores e os nomes permitidos antes de remover a pilha do ensaio com seus volumes. Em seguida, verifica a ausência dos recursos e a disponibilidade da porta. As imagens são preservadas. O diretório temporário em `.local/tmp` é removido, inclusive a cópia verificada do banco.

O código de saída zero indica que as verificações e a limpeza passaram. Uma interrupção normal também aciona a limpeza. Desligamento abrupto, falha do daemon ou divergência de rótulos podem deixar recursos pendentes. Guarde o nome do projeto impresso no início para conferir a propriedade dos recursos. Não use limpeza global do Docker.

## Resultados observados em 12 de dezembro de 2026

No Mac com Docker Desktop ARM64 e as imagens locais disponíveis, as duas rodadas terminaram com a porta 8766 livre. A validação cobriu as imagens locais de ensaio. Uma reconstrução posterior ou a execução em outro hardware exige nova medição.

| Rodada | Resultado |
| --- | --- |
| Básica | 2 operações concluídas e 18 evidências na cópia restaurada |
| Modelo local e consulta pública | 54,16 s, resposta de 80% persistida, quatro recortes do Ipea verificados, um salvo, 3 operações concluídas e 20 evidências na cópia restaurada |
| Modelo local após reconstrução das três imagens com o código final da V2, inclusive OpenAlex | Sete verificações aprovadas, resposta de 80% persistida, 2 operações e 18 evidências na cópia restaurada, recursos removidos e porta livre |
| Segunda execução com a porta em uso | Recusada antes de iniciar serviços. A primeira execução concluiu normalmente |
| Simulação de volume homônimo sem o rótulo do ensaio | A preparação e a limpeza recusaram o recurso antes de qualquer comando de alteração |

O consumo da API da OpenAI foi de **US$ 0,00**. Os resultados não representam uma implantação no Mini PC.
