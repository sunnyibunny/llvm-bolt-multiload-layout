#!/bin/sh
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
build_order() {
    name=$1
    shift
    ./llvm-bolt workload --data=profile.fdata --reorder-functions=cdsort \
        --reorder-blocks=ext-tsp --generate-function-order="$work/$name.order" \
        "$@" -o "$work/$name" >"$work/$name.log" 2>&1
}
build_order control
build_order refined --multi-workload-layout=training/range-multi.fdata,training/point.fdata,training/update.fdata
grep 'multi-workload swaps=[1-4]' "$work/refined.log"
if cmp -s "$work/control.order" "$work/refined.order"; then exit 1; fi
build_order missing --multi-workload-layout=training/range-multi.fdata,"$work/absent"
cmp "$work/control.order" "$work/missing.order"
printf 'malformed\n' >"$work/bad"
build_order invalid --multi-workload-layout=training/range-multi.fdata,"$work/bad"
cmp "$work/control.order" "$work/invalid.order"
while read -r seed hot width shape digest; do
    export BOLT_INPUT_SEED=$seed BOLT_HOT_ROWS=$hot BOLT_RANGE_WIDTH=$width BOLT_QUERY_SHAPE=$shape
    "$work/control" range "$seed.db" 6000 >"$work/expected"
    "$work/refined" range "$seed.db" 6000 >"$work/observed"
    cmp "$work/expected" "$work/observed"
done <validated-inputs.txt
echo "Multi-workload order, invalid profile and output checks passed"
