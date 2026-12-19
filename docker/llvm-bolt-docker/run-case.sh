#!/bin/sh
set -eu
case "$0" in
    */*) launcher=${0%/*}/run-case ;;
    *) launcher=./run-case ;;
esac
exec "$launcher" "$@"
