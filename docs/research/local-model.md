# IA generativa local no Mac

Em 12/12/2026 o provedor local respondeu em português no Mac com Apple Silicon, 32 GiB de RAM e macOS 26.6.2. O Moki tem acesso ao modelo sem cadastro, chave ou serviço de terceiros durante a conversa. Esta opção é da **categoria A**, com custo de API de US$ 0. Energia, disco e processamento continuam sob responsabilidade do proprietário.

## Escolha e licença

O modelo de origem é [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507). A [conversão de 4 bits do MLX Community](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/tree/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b) traz pesos em Safetensors e um modelo de conversa pronto. Ambos os catálogos declaram [Apache 2.0](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/blob/main/LICENSE). A conversão é comunitária. Fixar sua revisão e hashes protege contra alterações posteriores, mas a procedência da conversão continua relevante. A aplicação baixa os pesos diretamente da fonte e não os inclui na distribuição.

A integração Python de [MLX LM](https://github.com/ml-explore/mlx-lm) aproveita a GPU pela biblioteca [MLX](https://github.com/ml-explore/mlx). A preferência por MLX nesta V1 veio do suporte a Apple Silicon, dos testes neste equipamento e da possibilidade de manter GPU e modelo fora do processo da API. Considerei também [llama.cpp](https://github.com/ggml-org/llama.cpp), opção multiplataforma em C/C++ sob licença MIT, para um futuro provedor no WSL2. A compatibilidade ou o desempenho do mini PC não foram avaliados.

Confirmei as licenças MIT nas distribuições instaladas de MLX 0.32.5, MLX Metal 0.32.5 e MLX LM 0.32.2. O ambiente isolado contém 40 distribuições fixadas em [requirements.lock](../../server/local_model/requirements.lock), inclusive dependências indiretas. Consultei seus metadados e licenças. A consulta automatizada à [API JSON do PyPI](https://docs.pypi.org/api/json/) de cada nome e versão não retornou avisos ativos de vulnerabilidade na data da verificação. Essa fonte não detecta todos os problemas de segurança. Repetir a avaliação ao atualizar ou redistribuir dependências.

## Instalação e manutenção

No Mac, execute a configuração inicial do Moki para ter o Python 3.12 gerenciado pelo uv dentro de `.local/python` e disponível em `.venv/bin/python`. O instalador do modelo requer o comando `uv` e usa `curl`, `bash`, `realpath` e `sandbox-exec` do macOS. Reserve pelo menos 4 GiB livres para a instalação. Com o aplicativo parado, execute os comandos abaixo na pasta Moki.

```sh
./scripts/modelo-local.sh
./scripts/modelo-local.sh --verify
```

O primeiro comando aceita arquivos íntegros já presentes, baixa os que faltam e instala via [uv pip sync](https://docs.astral.sh/uv/pip/compile/) em ambiente exclusivo. Solicita apenas wheels com hashes do arquivo de versões. O acesso HTTPS aos arquivos públicos pode sofrer bloqueios temporários, inclusive HTTP 429, observado em uma consulta ao README. A instalação não contorna esses limites. Após falha, aguarde a disponibilidade normal da fonte e repita o comando. A marca de prontidão só é criada após a verificação. O segundo comando confere integridade, GPU, carregamento e formato da conversa sem fazer download ou gerar texto.

A revisão homologada é `50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b`. O SHA-256 do arquivo principal é `2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f`. Os 9 arquivos somam 2.274.521.011 bytes em `.local/model/weights`. O [manifesto completo](../../server/local_model/weights.json) registra tamanho e SHA-256. Arquivos extras, alteração de tamanho, mudança de hash e links simbólicos no conjunto de pesos causam recusa. Investigue qualquer divergência antes de isolar o item afetado e repetir a instalação. Para atualizações, revise origem, licença, modelo de conversa, tokens especiais, pesos e manifesto em conjunto.

A instalação final ocupa cerca de 2,5 GiB em `.local/model`, incluindo o ambiente `venv` de cerca de 395 MiB. Preserve `weights`, `venv`, `ready` e `tmp`. O arquivo vazio `tmp/metal.lock` protege a exclusividade da execução pelo sistema operacional. Não faça backup dos ambientes virtuais como substituto para uma instalação limpa. O Git ignora toda a pasta `.local`. Removi os ensaios de instalação e perfis de teste, arquivos temporários do pytest e cache de instalação do modelo, cerca de 398 MiB. A inferência voltou a funcionar após a limpeza.

## Contrato e proteção

O gateway da aplicação chama `scripts/modelo-local.sh --run`. A entrada é um único JSON UTF-8 transmitido pelo stdin, com `system` e `user` não vazios e `max_tokens` inteiro. A resposta no stdout contém apenas `text`, `input_tokens` e `output_tokens`. Esses contadores vêm do MLX. Uma interrupção pelo limite de geração acrescenta um aviso ao texto da interface. Os códigos de erro 2, 3 e 4 sinalizam respectivamente entrada inválida, falha técnica e ocupação do modelo. O aplicativo não deve expor esse script ao modelo como ferramenta.

- Uma inferência por vez. O processo é novo a cada solicitação, sem reutilização de histórico interno ou de cache de conversa. O contexto vem do projeto selecionado no servidor.
- Entrada de até 32.768 bytes combinados. Contexto completo de até 8.192 tokens, incluindo a saída reservada. O provedor aceita de 1 a 1.024 tokens de resposta, dentro do teto menor escolhido pelo gateway. Recusa sobrecarga em vez de cortar a pergunta.
- O subprocesso tem alarme de 130 segundos e o chamador impõe 150 segundos. O MLX recebe uma orientação de 5 GiB para alocação e limite de cache livre de 128 MiB. O primeiro valor não é uma quota rígida de memória total.
- Os marcadores especiais do modelo são neutralizados nos textos. A sequência de turnos é verificada após a tokenização. Persistem riscos de manipulação semântica e de informações incorretas. As respostas têm caráter consultivo e exigem conferência nas fontes.
- Não há execução de comandos, abertura de servidor, ferramentas do modelo, código remoto do repositório ou fallback automático para outro fornecedor. O ambiente passado ao processo exclui credenciais. [Modo offline, telemetria e tokens implícitos](https://huggingface.co/docs/huggingface_hub/en/package_reference/environment_variables) são configurados explicitamente.
- O [perfil do macOS](../../server/local_model/offline.sb) bloqueia rede, criação de processos filhos, execução de programas fora do interpretador escolhido, acesso direto aos serviços do Chaves indicados no perfil e leitura de dados em pastas de usuários, volumes e temporários fora das exceções locais. Só permite escrita em `/dev/null` e no diretório de trabalho `.local/model/tmp`. O sistema continua oferecendo os serviços e bibliotecas necessários à GPU. Trata-se de uma defesa adicional para um processo confiável. Não equivale a uma máquina virtual para executar código arbitrário.
- O próprio manual local `man sandbox-exec` marca o comando como obsoleto. A ausência do recurso interrompe o provedor. Antes de atualizar o macOS, migrar de plataforma ou expor o serviço, revisar o isolamento e executar os testes novamente.

## Validação reproduzível

Com o aplicativo parado e o modelo instalado, execute o conjunto de testes abaixo.

```sh
MOKI_TEST_LOCAL_MODEL=1 .venv/bin/python -m pytest tests/test_local_model.py -q
```

O ensaio completo aprovou 23 casos em 6,94 s. Sem a variável, três testes que requerem o motor real são omitidos. O conjunto inclui entrada inválida, limites, integridade, marcadores de controle, bloqueio concorrente, erro sem eco do conteúdo, negação de leitura, escrita e rede. Em geração real, o primeiro contexto forneceu o identificador sintético de um lote. O segundo omitiu o identificador. A resposta trouxe o valor no primeiro caso e informou sua ausência no segundo.

Em verificação manual com a configuração final, 64 entregas de uma meta de 80 produziram a resposta correta de 80% em português, em 3,60 s, com 94 tokens de entrada e 61 de saída. Uma amostra inicial de geração registrou pico de 2,51 GB no contador do MLX e aproximadamente 50 tokens por segundo. Essa medição não representa o uso total de RAM nem uma garantia de desempenho. O teste inicial com limite de 100 tokens cortou uma explicação longa. O adaptador passou a sinalizar o corte e o texto de sistema pede objetividade.

Repeti a instalação em diretório temporário com espaços e acentos, com ambiente virtual novo e uma cópia dos pesos verificados. Na primeira repetição, reinstalei as dependências pela rede e baixei novamente um arquivo de configuração. Na segunda, aproveitei os arquivos em cache. As duas repetições responderam corretamente que cinco lotes de doze itens contêm 60 itens. Todos esses ensaios usaram dados sintéticos e processamento local, fora do banco de trabalho. Nenhuma chave ou chamada à OpenAI foi usada.
