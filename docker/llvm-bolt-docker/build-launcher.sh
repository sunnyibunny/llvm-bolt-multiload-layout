#!/bin/sh
set -eu
cd "$(dirname "$0")"
cc -O2 -Wall -Wextra run-case.c -l:libcrypto.so.3 -o run-case
