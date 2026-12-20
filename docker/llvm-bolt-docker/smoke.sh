#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c executables.sha256
sh ./check-layout.sh
sh fixed.sh test
sh swap-smoke.sh
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
check() {
    expected=$1
    shift
    mode=$1 db=$2 count=$3
    if [ -e "$scratch/reference.db" ]; then chmod u+w "$scratch/reference.db"; fi
    cp -- "$db" "$scratch/reference.db"
    chmod u+w "$scratch/reference.db"
    BOLT_INPUT_SEED=$4 BOLT_HOT_ROWS=$5 BOLT_RANGE_WIDTH=$6 BOLT_QUERY_SHAPE=$7 \
        ./baseline "$mode" "$scratch/reference.db" "$count" >"$scratch/reference.out"
    actual_db=$scratch/actual.db
    if [ "$mode" = range ]; then actual_db=$db; else
        if [ -e "$actual_db" ]; then chmod u+w "$actual_db"; fi
        cp -- "$db" "$actual_db"
        chmod u+w "$actual_db"
    fi
    BOLT_LAYOUT_TRACE=1 ./run-case.sh "$mode" "$actual_db" "$count" \
        "$4" "$5" "$6" "$7" >"$scratch/actual.out" 2>"$scratch/decision"
    if [ "$mode" = range ] && [ "$count" = 6000 ]; then
        grep -Fxq "L7 selected: $expected" "$scratch/decision"
    fi
    cmp "$scratch/reference.out" "$scratch/actual.out"
    cp -- "$db" "$scratch/reference.db"
    BOLT_INPUT_SEED=$4 BOLT_HOT_ROWS=$5 BOLT_RANGE_WIDTH=$6 BOLT_QUERY_SHAPE=$7 ./rejected "$mode" "$scratch/reference.db" "$count" >"$scratch/rejected.out"
    cmp "$scratch/reference.out" "$scratch/rejected.out"
}
while read -r seed hot width shape digest; do
    check optimized range "$seed.db" 6000 "$seed" "$hot" "$width" "$shape"
    check baseline range "$seed.db" 6001 "$seed" "$hot" "$width" "$shape"
    check baseline point "$seed.db" 40000 "$seed" "$hot" "$width" "$shape"
    check baseline update "$seed.db" 25000 "$seed" "$hot" "$width" "$shape"
    check baseline aggregate "$seed.db" 2000 "$seed" "$hot" "$width" "$shape"
    check baseline mixed "$seed.db" 12000 "$seed" "$hot" "$width" "$shape"
    check baseline range "$seed.db" 6000 "$seed" "$hot" "$((width+1))" "$shape"
done < validated-inputs.txt
check baseline range 372012.db 6000 372011 45000 260 3
check baseline range mismatch-small.db 6000 372011 45000 260 3
cp 372011.db "$scratch/sidecar.db"
touch "$scratch/sidecar.db-wal"
check baseline range "$scratch/sidecar.db" 6000 372011 45000 260 3
echo 'Validated layout, baseline fallback and output checks passed'
