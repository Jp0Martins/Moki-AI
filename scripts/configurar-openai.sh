#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
[ "$(uname -s)" = Darwin ] || { echo 'Requer macOS.' >&2; exit 1; }
if [ -L .local ] || [ -L .local/keychain ] || [ -L .local/keychain.tmp ]; then
    echo 'Caminho local inesperado. Confira a instalação.' >&2; exit 1
fi
mkdir -p .local
if [ ! -x .local/keychain ] || [ scripts/keychain.m -nt .local/keychain ]; then
    /usr/bin/clang -fobjc-arc -framework Foundation -framework Security scripts/keychain.m -o .local/keychain.tmp
    mv .local/keychain.tmp .local/keychain
fi
case "${1-}" in
 --build) exit 0;;
 '')
    [ "$(pwd -P)" = "$HOME/Desktop/Moki" ] || {
        echo 'Configure a chave somente na instalação principal em ~/Desktop/Moki.' >&2
        exit 1
    }
    exec .local/keychain set;;
 *) exit 2;;
esac
