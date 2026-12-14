#!/bin/sh
. "$(dirname "$0")/common.sh"
moki_require_stopped
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/playwright" MOKI_A11Y_EXTENDED=1 MOKI_BROWSERS=1
web/node_modules/.bin/playwright install webkit firefox
(cd web && npm run build && npm test)
