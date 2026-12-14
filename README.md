# moki. · Stay curious.

Ambiente pessoal de inteligência em fontes abertas (OSINT), contrainteligência, pesquisa documental e verificação defensiva. **V3 validada localmente no Mac.** O código-fonte está publicado em [github.com/Jp0Martins/Moki-AI](https://github.com/Jp0Martins/Moki-AI); o aplicativo roda apenas localmente, sem implantação.

[Guia visual](docs/AVALIACAO.html) · [Entrega](docs/DELIVERY.md) · [Testes](docs/TEST_REPORT.md) · [Limitações](docs/KNOWN_ISSUES.md) · [Consumo](docs/API_USAGE.md) · [Ferramentas](docs/TOOL_INVENTORY.md)

## Abrir no Mac preparado

No Finder, abra **Abrir Moki.command** com dois cliques. Pelo Terminal, execute

```sh
cd ~/Desktop/Moki
./scripts/iniciar.sh
```

O script abre o navegador padrão em [127.0.0.1:8765/moki/](http://127.0.0.1:8765/moki/) com um ingresso temporário. Não copie o link de abertura. Se a sessão expirar ou aparecer a tela de acesso, execute o mesmo comando novamente. A porta aceita apenas este Mac. Os tamanhos de celular são avaliados no navegador local.

## Primeira missão de inteligência

1. No início, escolha **Nova missão**. Defina o tipo de alvo (organização, evento ou tema, tecnologia ou produto, ativo próprio), o alvo e o objetivo da decisão. Pessoas, dados pessoais e ações ofensivas são recusados.
2. Opcionalmente, informe domínios oficiais, produtos, CVEs de interesse, feeds RSS oficiais, requisitos de inteligência (perguntas) e de duas a cinco hipóteses concorrentes. Escolha o ritmo: rodada única ou monitoramento (a cada hora até semanal), com número de rodadas e prazo.
3. Em **Ver prévia**, confira cada coleta, o teto de consultas por rodada e no total e os avisos. Nada sai do Mac antes de **Autorizar e iniciar**. As rodadas ficam na fila durável e continuam depois de reinícios do Mac ou do serviço.
4. No painel da missão, leia a **Síntese** (conclusão principal, julgamentos estimativos, requisitos respondidos, alertas e lacunas), o **Perfil e cronologia**, a **Exposição** (KEV, ransomware, CVSS, EPSS), a **Contrainteligência** (contradições, reprodução de texto, imitação de marca, picos de cobertura, conteúdo alterado), as **Entidades**, a matriz de **Hipóteses** (ACH, com seus ajustes e reavaliação sem novas consultas), as **Fontes** graduadas com SHA-256, as **Rodadas** e o **Produto** em Markdown. Exporte o JSON quando precisar arquivar.
5. Para o seu próprio domínio, em **Inteligência › Ativos próprios**, adicione o domínio, publique o registro TXT `moki-verify=…` e confira. Só então DNS, certificados públicos e cabeçalhos entram em uma missão de **Ativo próprio**.
6. Em um projeto, **Arquivos › Higiene de metadados** mostra o que seus documentos revelariam se publicados (autoria, revisões, comentários, texto oculto, endereços internos, contatos). Para documentos próprios, **Criar projeto** e importe apenas material autorizado sem credenciais.

![Início do Moki](docs/testing/screenshots/01-inicio.png)

## Instalar ou reproduzir

Ambiente validado em macOS 26.6.2, Apple Silicon e Metal, com Command Line Tools da Apple, Node 24, npm 11, uv 0.12.5 e Google Chrome para os testes. O uv instala o Python 3.12.14 no projeto. Reserve pelo menos 5 GiB livres para uma instalação com IA local. Os downloads iniciais de pacotes e pesos exigem internet. Depois da instalação, a IA local funciona sem rede e sem conta.

Na pasta extraída, com o serviço parado, use

```sh
./scripts/instalar.sh --com-modelo
./scripts/iniciar.sh
```

Use `./scripts/instalar.sh` para instalar sem baixar os pesos. A pesquisa, a gestão dos projetos e o laboratório funcionam sem inferência. Para acrescentar o modelo, encerre o Moki e execute `./scripts/modelo-local.sh`. Para validar os pesos, use `./scripts/modelo-local.sh --verify`.

**OpenAI é opcional.** A instalação principal neste Mac já passou por uma validação. Para configurar ou substituir a chave na pasta principal, execute `./scripts/configurar-openai.sh` e cole a chave na entrada oculta. O valor fica no Chaves do macOS. Não use arquivo .env. A chave não acompanha o pacote. A camada paga só funciona no caminho principal com o livro financeiro íntegro e preços revisados. O usuário autoriza cada mensagem externa na interface.

## Comandos de manutenção

| Comando | Efeito |
| --- | --- |
| `./scripts/status.sh` | Informa se o serviço está disponível. |
| `./scripts/iniciar.sh --sem-abrir` | Inicia o serviço sem emitir ingresso para o navegador. |
| `./scripts/encerrar.sh` | Encerra apenas o Moki e preserva o banco. |
| `./scripts/backup.sh` | Cria e verifica uma cópia consistente em .data/backups. |
| `./scripts/backup.sh --verificar` | Testa a restauração mais recente em área temporária. |
| `./scripts/testar.sh` | Testa o núcleo, compila a interface e roda o Chrome isolado. Com o app parado, acrescente --completo para ampliar a análise de acessibilidade. Sem uso da chave. |
| `./scripts/testar-navegadores.sh` | Reproduz a suíte estendida no Chrome, WebKit e Firefox. Baixa temporariamente os dois últimos para .local. |
| `.venv/bin/python scripts/avaliar-ia.py` | Executa seis inferências locais sobre dados fictícios e exibe as respostas para avaliação. |
| `node scripts/capturas.mjs --ia-local` | Reproduz capturas com dados fictícios após o build, usando a GPU local. |
| `node scripts/ensaio-osint.mjs --publico [--capturas]` | Ensaio OSINT real da V3 em base descartável: missão sobre a Fortinet com prévia, duas rodadas e reinício do servidor no meio da segunda. Consulta somente fontes públicas. |
| `./scripts/limpar.sh` | Remove caches de desenvolvimento com o aplicativo parado. |
| `./scripts/preparar-implantacao.sh` | Cria ZIP e SHA-256 só das fontes revisadas no Git local. Não envia arquivos. |
| `./scripts/conferir-pacote.sh --com-modelo` | Instala o ZIP em cópia descartável, confere recuperação, restauração e uma resposta local. Exige Git limpo, pesos verificados e serviço parado. |

## Organização

Os cinco originais permanecem na raiz com [somas de verificação](docs/development/originais.sha256). O restante está em web (cliente e vetores), server (núcleo e processamento), assets (prancha), scripts, tests e docs. Dados em .data, executáveis e pesos em .local, ambiente da API em .venv. Nunca remova o banco nem .local/budget-anchor ao limpar. A pasta release contém a exportação reproduzível do Git, sem dados locais.

Consulte [operação interna](docs/architecture/operacao.md), [segurança](docs/security/limites.md) e [manutenção e recuperação](docs/development/manutencao.md).
