#!/bin/sh
# Executar apenas pelo helper Compose. Não usar conta de registro nem host remoto.
set -eu
umask 077
case "${DOCKER_HOST:-}" in
  ""|unix://*) ;;
  *) echo 'O Moki só aceita Docker local.' >&2; exit 1;;
esac
socket_address=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
case "$socket_address" in
    unix:///*) ;;
    *) echo 'Selecione um contexto local do Docker.' >&2; exit 1;;
esac
[ -S "${socket_address#unix://}" ] || { echo "Inicie o Docker local." >&2; exit 1; }
export DOCKER_HOST="$socket_address"
unset DOCKER_CONTEXT DOCKER_TLS_VERIFY DOCKER_CERT_PATH DOCKER_AUTH_CONFIG DOCKER_DEFAULT_PLATFORM
unset BUILDX_BUILDER BUILDKIT_HOST COMPOSE_FILE COMPOSE_PROFILES COMPOSE_PROJECT_NAME COMPOSE_ENV_FILES
export COMPOSE_DISABLE_ENV_FILE=1
docker_cli=$(command -v docker)
case "$docker_cli" in /*) ;; *) echo "Docker CLI ausente." >&2; exit 1;; esac
[ -d .local/tmp ] && [ ! -L .local/tmp ]
conf=$(mktemp -d "$PWD/.local/tmp/docker-moki.XXXXXXXX")
trap 'rm -rf -- "$conf"' EXIT
export DOCKER_CONFIG="$conf"
printf '%s\n' '{"auths":{"https://index.docker.io/v1/":{}},"cliPluginsExtraDirs":["/Applications/Docker.app/Contents/Resources/cli-plugins"]}' > "$conf/config.json"
ln -s "$docker_cli" "$conf/docker"
export PATH="$conf:/usr/bin:/bin"
docker "$@"
