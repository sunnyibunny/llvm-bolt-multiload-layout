#!/bin/sh
set -eu
cd "$(dirname "$0")"
data=measurements/exchange
sha256sum -c "$data/frozen.sha256"
sha256sum -c "$data/guarded.sha256"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
test "$(wc -l < "$data/guarded.jobs")" -eq 15
while read -r seed hot width shape mode count exe; do
    export BOLT_INPUT_SEED=$seed BOLT_HOT_ROWS=$hot BOLT_RANGE_WIDTH=$width BOLT_QUERY_SHAPE=$shape
    db="$data/$seed.db"
    for ext in wal shm journal; do test ! -e "$db-$ext"; done
    case "$mode:$exe" in
        range:./swap/bx02_26|aggregate:./swap/bx02_26|mixed:./swap/bx02_26|point:./baseline|update:./baseline) ;;
        *) exit 1 ;;
    esac
    if [ "$exe" = ./swap/bx02_26 ]; then exe=./swap/native; fi
    for program in ./baseline "$exe" ./swap/native; do
        cp "$db" "$scratch/run.db"
        chmod u+w "$scratch/run.db"
        "$program" "$mode" "$scratch/run.db" "$count" >"$scratch/actual"
        test -s "$scratch/actual"
        if [ ! -f "$scratch/ref" ]; then
            cp "$scratch/actual" "$scratch/ref"
        else
            cmp "$scratch/ref" "$scratch/actual"
        fi
    done
    rm "$scratch/ref"
done < "$data/guarded.jobs"
echo 'Exchange: direct and assigned outputs match baseline (15 jobs)'
