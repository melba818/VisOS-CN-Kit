#!/bin/sh
set -eu
cd "$(dirname "$0")"
for python in python3 python; do
    if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        exec "$python" run.py "$@"
    fi
done
echo "Python 3.10 or newer is required." >&2
exit 1
