#!/usr/bin/env bash
set -euo pipefail
cd -P "$(dirname "${BASH_SOURCE[0]}")"
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) os=windows ;;
    Darwin*) os=mac ;;
    *) os=linux ;;
esac
for py in python3 py python; do
    if command -v "$py" >/dev/null && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
        exec "$py" -B agent_sync.py "$os" apply "$@"
    fi
done
echo "[dotsync] Python 3.9+ is required" >&2
exit 1
