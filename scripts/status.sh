#!/bin/sh
. "$(dirname "$0")/common.sh"
exec .venv/bin/python -B -m server.runtime status "$@"
