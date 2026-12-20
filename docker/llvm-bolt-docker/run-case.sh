#!/bin/sh
set -eu
case "$0" in
    */*) launcher=${0%/*}/run-case ;;
    *) launcher=./run-case ;;
esac
if [ "$#" -ge 7 ]; then
    export BOLT_INPUT_SEED=$4 BOLT_HOT_ROWS=$5 BOLT_RANGE_WIDTH=$6 BOLT_QUERY_SHAPE=$7
fi
exec "$launcher" "$@"
