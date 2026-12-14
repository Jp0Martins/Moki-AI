# Recursos utilizados na V1

Referência de 12/12/2026 no Mac Apple Silicon com 32 GiB de RAM e macOS 26.6.2. Caminhos relativos a ~/Desktop/Moki. Tamanhos aproximados podem mudar a cada instalação ou uso.

## Mantidos para execução e reprodução

| Recurso | Local | Observação |
| --- | --- | --- |
| Git local | .git | Histórico em main, autor local por comando, sem repositório remoto. Os originais, dados e binários de instalação são ignorados. |
| Python 3.12.14 | .local/python | Cerca de 71 MiB, instalado via uv apenas para o projeto. |
| API e testes | .venv | Cerca de 47 MiB, 28 distribuições fixadas com hashes em requirements.lock. |
| Runtime MLX | .local/model/venv | Cerca de 395 MiB, 40 distribuições fixadas com hashes. |
| Modelo Qwen | .local/model/weights | Nove arquivos, 2.274.521.011 bytes. Pesos verificados, sem inclusão no ZIP. A marca de prontidão e uma trava auxiliar permanecem no diretório do modelo. |
| Cliente | web/node_modules, web/dist | Cerca de 191 MiB em dependências e 1,5 MiB compilados. Package lock com versões e integridade e licenças no build. |
| Abertura e Chaves | .local/open e .local/keychain | Dois auxiliares compilados pelo Clang do Mac. Só os fontes em scripts são distribuídos. |
| Uso de IA paga | Chaves do macOS e .local/budget-anchor | Item local exclusivo de Moki e identificador da reserva atual. A âncora não contém a chave. Não apagar ao limpar ou reinstalar. |
| Estado privado | .data | Banco SQLite, originais dos projetos, contabilidade e backups. Travas, socket de controle, arquivos WAL/SHM e ingresso efêmero podem existir durante o uso. |
| Materiais | docs, assets, web/public/brand | Roteiro, capturas de dados fictícios, vetores, relatórios e referências. O manifesto de originais registra os cinco itens mantidos na raiz. |
| Exportação | release | ZIP local de fontes e checksum. Sem modelos, credenciais, banco de uso, backups ou arquivos autorais originais. |

## Ferramentas existentes no Mac

Foram utilizados Node 24.16, npm 11.13, uv 0.12.5, Git, clang e frameworks Apple, Google Chrome, ShellCheck e utilitários do macOS. Não foram necessárias instalações globais, novos serviços de sistema, configurações de login, permissões administrativas ou mudanças de DNS. O Moki usa apenas a porta 8765 do loopback e o socket privado de controle. Não cria contêineres, volumes Docker, túnel, LaunchAgent nem tarefa agendada.

## Descartáveis

O trabalho usou diretórios privados de ensaio sob .local, bancos de demonstração temporários, cópias para testes de reinício e recuperação, registros técnicos sem conteúdo confidencial, saídas de Playwright e caches de instalação, análise de pacotes e testes. As provas úteis estão em docs/testing e no relatório de testes. WebKit 27.2 e Firefox 162 do Playwright e o FFmpeg baixado como dependência de testes ocuparam aproximadamente 637 MiB em .local/playwright. scripts/testar-navegadores.sh reinstala esses recursos quando necessário. O script de limpeza descarta os binários auxiliares.

Os perfis de navegador e processos temporários são encerrados pelas suítes. Diretórios temporários de avaliação foram descartados após a conferência. Caches gerais mantidos pelo macOS, pelo navegador ou por gerenciadores fora do projeto podem ter recebido entradas. Não foi feita limpeza global. A instalação principal preserva dependências, pesos, build, configuração local, histórico e cópias.

## Acesso externo

Foram consultadas referências técnicas públicas, documentação de preços, repositórios, metadados e serviços de auditoria de versões. Instalação via registros de pacotes, distribuição oficial do Playwright e modelo em repositório público. A integração B consultou o RSS da NASA em um ensaio isolado. A única solicitação paga enviou dados inventados para o teste e está em [API_USAGE](../API_USAGE.md). Não houve criação de contas, publicação, acesso administrativo ao Mini PC ou envio de documentos pessoais a serviços de IA.
