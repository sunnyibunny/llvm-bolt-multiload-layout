#!/bin/sh
set -eu
cd "$(dirname "$0")"
cc -O2 -Wall -Wextra run-case.c -ldl -o run-case-checked
cc -nostdlib -static -no-pie -Wl,-e,_start run-case-dispatch.S -o run-case
