# Manutenção local

## Rotina

- Use scripts/status.sh e o indicador de conexão da interface. Em caso de perda de acesso, abra nova janela com scripts/iniciar.sh. Ao trocar o código, encerre pelo script, crie o backup, confira o Git e execute a instalação e os testes antes de iniciar.
- Se a porta 8765 estiver ocupada, confira se outro Moki está ativo. Não encerre processos desconhecidos. A versão local usa Host e Origin exatos. Não edite a porta em um único arquivo.
- A parada pela interface permite reabrir a fila depois. O encerramento do serviço libera a porta. Operações em curso continuam do último checkpoint quando o serviço volta. Conversas interrompidas não são repetidas automaticamente. Uma reserva de rede desconhecida fica retida.
- Use o painel Recursos e [o registro financeiro](../API_USAGE.md). Se a fonte de preços vencer ou a âncora divergir, mantenha a IA local e reconcilie o histórico antes de liberar novas cobranças. Não apague o registro para obter saldo.
- A atualização de pacotes requer revisão dos arquivos de versões, hashes, licenças, changelogs e testes. Não use atualizações globais como correção para o projeto. Para conferir versões instaladas, execute `.venv/bin/python scripts/dependencias.py` após instalar os dois ambientes.
- Use `./scripts/limpar.sh` somente quando não houver instalação ou teste em curso. Não exclui dados, cópias, pacotes ou pesos.

## Backup e recuperação

Use `./scripts/backup.sh` antes de manutenção e periodicamente. O banco inclui originais como BLOBs, conversas, contexto, memória, evidências, estado da fila, controles e consumo. Cada snapshot tem checksum independente. A verificação restaura em um novo diretório, faz integrity_check, confere chaves estrangeiras, o índice textual e todos os hashes dos originais. A cópia é local no mesmo disco. Sem rotação, replicação ou agendamento automático. Não compartilhe a pasta .data ou a âncora.

Para recuperar sem sobrescrever o banco atual, pare o servidor. Preserve .data inteira, inclusive eventuais WAL/SHM, e .local/budget-anchor. Selecione um arquivo específico e verifique-o antes de criar uma cópia independente. Para ensaiar a cópia mais recente em um diretório novo, execute na raiz

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
from tempfile import mkdtemp
from server.backup import BACKUPS, verify, copy_database
source = sorted(BACKUPS.glob("moki-*.sqlite3"))[-1]
print(verify(source))
dest = Path(mkdtemp(dir=BACKUPS, prefix="recuperacao-")) / "moki.sqlite3"
copy_database(source, dest)
dest.chmod(0o600)
print(dest)
PY
```

Esse comando deixa apenas uma cópia para inspeção. Não troca o banco ativo. Antes de promover uma restauração, reconcilie o livro de chamadas e a âncora com as cobranças mais recentes, confirme reservas e operações pendentes, preserve a versão anterior fora do destino e mantenha o envio pago desligado em caso de dúvida. Não misture um banco restaurado com arquivos -wal e -shm de outra instância. A chave do macOS não faz parte do snapshot. Uma reversão de aplicação exige conferir também a compatibilidade do schema.

## Ensaio de reinício

Em uma instalação descartável separada, sem o Moki principal rodando, após scripts/instalar.sh, crie um marcador vazio `.ensaio-isolado` e execute `.venv/bin/python scripts/ensaio-reinicio.py`. O ensaio usa o mesmo endereço local, recusa a pasta real, requer banco vazio, faz dois reinícios, verifica dados, testa uma cópia e encerra. Não é rotina da aplicação.

## Conferência da distribuição local

No repositório Git limpo e com o serviço parado, rode `./scripts/preparar-implantacao.sh`. O empacotador verifica nomes e conteúdo dos arquivos versionados e inspeciona o ZIP de HEAD. Cada destino é exclusivo. Se o arquivo de mesma revisão tiver conteúdo diferente, a exportação é interrompida e a cópia existente fica intacta. O arquivo .sha256 permite conferir a integridade. O pacote não contém o histórico Git, credenciais, banco, originais da Mesa ou executáveis do ambiente instalado. Use uma pasta separada para extrair. Não extraia sobre a instalação em uso.

O comando `./scripts/conferir-pacote.sh` gera ou confere o ZIP da revisão atual, instala as dependências em uma pasta temporária de .local, verifica a abertura isolada, reinicia duas vezes, confere o backup e encerra a cópia de teste. O terminal mostra uma recusa esperada do configurador de chave nessa cópia. Com `--com-modelo`, o script também verifica os pesos da instalação, copia por clonagem local no APFS, instala o ambiente de IA e executa uma inferência com uma memória inventada. Os registros de teste não entram no banco real. O ensaio requer acesso aos pacotes públicos para instalar as dependências e não usa a API da OpenAI.
