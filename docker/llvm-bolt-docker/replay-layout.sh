#!/bin/sh
# Recreate the measured binaries without tuning on the validation inputs.
set -eu
cd "$(dirname "$0")"
out=${1:?supply a new output directory}
mkdir "$out"
profiles=training/range-multi.fdata,training/point.fdata,training/update.fdata
build() {
    name=$1
    profile=$2
    shift 2
    ./llvm-bolt workload --data="$profile" --reorder-functions=cdsort \
        --reorder-blocks=ext-tsp --generate-function-order="$out/$name.order" \
        "$@" -o "$out/$name" >"$out/$name.log" 2>&1
    cmp "$out/$name.order" "measurements/$name.order"
}
build control profile.fdata
build refined profile.fdata --multi-workload-layout="$profiles"
build adaptive training/frozen-adaptive.fdata --multi-workload-layout="$profiles"
build pad16 training/frozen-adaptive.fdata --multi-workload-layout="$profiles" \
    '--pad-funcs-before=^columnMallocFailure\.part\.0/1$:16,^columnMem/1$:16'
grep 'multi-workload swaps=' "$out/refined.log" "$out/adaptive.log" "$out/pad16.log"
