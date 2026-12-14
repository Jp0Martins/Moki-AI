# Inferência em CPU no Linux

A imagem [model.Dockerfile](../../infraestrutura/model.Dockerfile) executa o mesmo Qwen3-4B-Instruct-2507 de [IA local do Mac](local-model.md). O serviço é categoria A. A geração dispensa conta, chave e rede. O Docker precisa baixar os pacotes públicos **durante a construção**. Não inclui nem baixa pesos. Os nove arquivos do [manifesto](../../server/local_model/weights.json) são montados em leitura em `/app/.local/model/weights`.

## Por que usar llama.cpp

A [documentação do MLX](https://ml-explore.github.io/mlx/build/html/install.html) oferece a opção `mlx[cpu]` no Linux. O ensaio no Docker Desktop ARM64 carregou MLX 0.32.5 e MLX LM 0.32.2 em 1,55 s. A geração com os valores BF16 originais manteve uma única CPU ocupada e não produziu o primeiro token em mais de 90 s. O teste com parâmetros flutuantes convertidos para FP32 também não produziu o primeiro token em cerca de um minuto. Interrompi os dois contêineres de teste. O adaptador Metal no Mac foi mantido.

A alternativa homologada usa a [API C do llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/include/llama.h) pelos [binários e bindings oficiais do llama-cpp-python 0.3.38](https://github.com/abetlen/llama-cpp-python/releases/tag/v0.3.38). A [lista de hashes](../../server/local_model/linux-bindings.lock) separa ARM64 e x86-64. O Docker extrai somente os bindings de baixo nível, as bibliotecas ligadas a eles e a licença MIT. O módulo de cache persistente não é utilizado. A instalação desse módulo exigiria DiskCache, com [aviso de desserialização insegura](https://github.com/advisories/GHSA-w8v5-vhqr-4h9v).

A base é [Python 3.12.14 slim Bookworm](https://hub.docker.com/_/python), fixada pelo digest da lista de arquiteturas. O [lock Linux](../../server/local_model/linux.lock) contém dez distribuições adicionais, com hashes. O arquivo gerado com uv 0.12.5 para `aarch64-manylinux_2_36` foi idêntico ao de `x86_64-manylinux_2_36`. Em 12 de dezembro de 2026, a [API de metadados do PyPI](https://pypi.org/pypi/llama-cpp-python/0.3.38/json) não devolveu avisos ativos para essas versões, nem para llama-cpp-python 0.3.38. Essa verificação não cobre todas as bibliotecas nativas ou vulnerabilidades possíveis. Antes de redistribuir binários, conferir também licenças dos componentes nativos, inclusive libgomp, e as condições de distribuição dos pesos.

## Formato e isolamento

1. [runtime.py](../../server/local_model/runtime.py) recebe por stdin um JSON com `system`, `user` e `max_tokens`. A mesma validação do Mac verifica arquivos extras, links, tamanhos e SHA-256 antes de importar o motor Linux. O limite estrutural continua em 8.192 tokens totais, 1.024 de saída e 32.768 bytes UTF-8 combinados de entrada.
2. [linux_cpu.py](../../server/local_model/linux_cpu.py) adapta a revisão exata de 36 camadas e vocabulário de 151.936 posições. Os [grupos afins de 64 pesos MLX](https://ml-explore.github.io/mlx/build/html/python/_autosummary/mlx.core.quantize.html) viram dois [blocos Q4_1 de 32 valores](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-quants.c). Reordena os códigos de 4 bits sem escolher novos níveis, repetindo escala e origem em FP16. Vetores de normalização são convertidos de BF16 para FP32. As diferenças de representação e de cálculo entre os motores podem mudar o texto gerado.
3. O [escritor GGUF](https://pypi.org/project/gguf/0.19.0/) grava metadados e tensores em um [arquivo anônimo de memória do Linux](https://man7.org/linux/man-pages/man2/memfd_create.2.html). O descritor é selado contra alterações e mapeado para leitura. Cada chamada tem modelo, contexto e histórico próprios. Encerrar o processo libera a cópia em RAM. O formato gerado nunca é colocado na pasta do projeto, no contêiner persistente ou na imagem.
4. O tokenizador usa o vocabulário e as combinações do arquivo verificado. Os dois turnos têm o formato do template Qwen3 homologado. O runtime neutraliza marcadores especiais no texto e confere a sequência de turnos. A geração usa quatro threads, seleção gulosa e penalidade de repetição 1,05. Nenhuma ferramenta é disponibilizada ao modelo.
5. O processo Linux tem alarme de 145 s. O [serviço local](../../infraestrutura/peer.py) controla uma geração por vez, limita a chamada a 150 s e interrompe o subprocesso se o cliente desconectar. O perfil requer rede desativada, usuário 10001, sistema de arquivos somente leitura, memória temporária em `/tmp`, diretório privado de socket em `/run/moki` e ausência de chaves e permissões adicionais. O kernel precisa permitir `memfd_create`, selos e acesso aos próprios descritores em `/proc/self/fd`.

## Ensaio reproduzível

Na raiz do Moki, em um Docker local com o contexto da aplicação e os pesos já homologados, use os comandos abaixo. O primeiro requer conexão para obter a base e as dependências. A suíte usa somente imagens locais, contêineres descartáveis sem rede e montagem dos pesos em leitura. O último comando executa também o teste longo.

```sh
docker build -f infraestrutura/model.Dockerfile -t moki-v2-model:local .
MOKI_TEST_LINUX_AI=1 .venv/bin/python -B -m pytest tests/test_linux_ai.py -q -p no:cacheprovider
MOKI_TEST_LINUX_AI=1 MOKI_TEST_LINUX_LONG=1 .venv/bin/python -B -m pytest tests/test_linux_ai.py -q -p no:cacheprovider
```

Para atualizar as dependências, conferir as publicações oficiais, gerar o lock para ambas as arquiteturas e comparar os dois arquivos antes da troca. O comando de referência usa `uv pip compile --python-version 3.12.14 --python-platform aarch64-manylinux_2_36 --only-binary :all: --generate-hashes --no-header --no-emit-index-url server/local_model/linux.in`. Rever separadamente as duas URLs, as somas dos binários e os símbolos da API C. A troca de revisão dos pesos exige revisar manifesto, formato, nomes dos tensores, vocabulário e template em conjunto.

## Medições locais

Host Apple Silicon com Docker Desktop Linux ARM64, dez CPUs e 7,75 GiB disponíveis ao daemon. Limite dos testes em 5,5 GiB de memória, sem expansão por swap. O motor usou quatro threads. A medição de pico foi obtida de `memory.peak` do cgroup. Os tempos variam com a carga do computador e o tamanho do contexto.

| Ensaio com dados sintéticos | Entrada | Saída | Resultado |
| --- | ---: | ---: | --- |
| Cálculo de entregas | 55 | 18 | 64 de 80 = 80%, 8,58 s e pico de 2,52 GiB |
| Lista de atividades de astronomia | 58 | 128 | 18,36 s e aviso de limite de geração |
| Atividades para um museu fictício | 218 | 800 | 86,01 s totais, pico de 2,65 GiB |
| Identificador entre 24 registros pela CLI | 691 | 6 | Identificador correto em 48,59 s |
| Identificador entre 75 registros pela CLI | Sem contador final | Sem resposta | Alarme aos 145 s, código 142, sem saída parcial |

O limite estrutural do contexto não garante que toda consulta termine no prazo. Para este perfil local, começar com cerca de 1.100–1.300 tokens **somando entrada e saída** e ajustar conforme o hardware e o objetivo. O prazo continua obrigatório. A arquitetura x86-64 tem artefatos fixados, mas não foi executada. Não houve acesso ao Mini PC, ao HomeLab ou à OpenAI.

A [suíte Linux](../../tests/test_linux_ai.py) foi executada em duas etapas na imagem final. Os seis testes rápidos passaram em 24,67 s, incluindo ida e volta de blocos numéricos com todos os 16 códigos, validação de permissões do processo, leitura dos pesos, recusa de JSON inválido sem eco, isolamento de contexto entre duas gerações e seleção dos dois motores com stubs. Em seguida, a CLI real entregou 800 tokens com aviso de corte em 79,14 s no teste longo. Os 20 testes independentes de GPU do contrato anterior também passaram. Nesta etapa não foi iniciado um cliente Metal concorrente com a instalação de uso pessoal.

O ensaio manteve a imagem local ARM64 `moki-v2-model:local`. O digest observado após a construção foi `sha256:f3b66376d828ef627b5d6d5bbe04b1442298f3744466a8fdfc2f1d9a730ef65d`. Os contêineres de teste foram descartados. A configuração temporária do cliente Docker, os dois locks intermediários, os arquivos de trabalho, o contexto mínimo de construção e o cache temporário do uv foram criados em um subdiretório próprio de `.local` e removidos ao final do ensaio. Não há necessidade de alterar preferências globais, de apagar imagens de terceiros ou de limpar o cache compartilhado do Docker.
