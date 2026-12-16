#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test -f esp/nagi14/main/model12.h || { echo "Missing local model12.h. See README.md or run sh tools/test_source.sh." >&2; exit 1; }
mkdir -p out
CC=${CC:-cc}
FW=esp/nagi14
FLAGS="-std=c11 -D_POSIX_C_SOURCE=200809L -O2 -Wall -Wextra -I$FW/main -I$FW/host/stubs"
$CC $FLAGS "$FW/host/core_host.c" "$FW/main/nagi_core.c" "$FW/main/lm12.c" "$FW/main/net_disabled.c" -lm -o out/nagi
$CC $FLAGS tests/test_secure_core.c "$FW/main/nagi_core.c" "$FW/main/lm12.c" "$FW/main/net_disabled.c" -lm -o out/test_secure_core
./out/test_secure_core
