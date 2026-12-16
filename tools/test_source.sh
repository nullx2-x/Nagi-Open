#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p out
fw=esp/nagi14
"${CC:-cc}" -std=c11 -D_POSIX_C_SOURCE=200809L -O2 -Wall -Wextra -Werror \
    -I"$fw/main" -I"$fw/host/stubs" tests/test_secure_core.c tests/stub_lm.c \
    "$fw/main/nagi_core.c" "$fw/main/net_disabled.c" -o out/test_source
./out/test_source
