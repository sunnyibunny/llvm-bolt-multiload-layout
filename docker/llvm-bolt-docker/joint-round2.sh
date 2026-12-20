#!/bin/sh
set -eu
mkdir -p joint-build
for weight in 14 22 30; do
    for variant in plain swap; do
        set --
        if [ "$variant" = swap ]; then
            set -- "--cross-position-swaps=columnMallocFailure.part.0/1=btreeParseCellPtr/1"
        fi
        ./llvm-bolt workload --data="hotupdate$weight.fdata" --reorder-functions=cdsort \
            --reorder-blocks=ext-tsp '--pad-funcs-before=^getPageNormal/1$:16' "$@" \
            -o "joint-build/$variant$weight" >"joint-build/$variant$weight.log" 2>&1
    done
    grep -F 'cross-position swaps=1' "joint-build/swap$weight.log"
done
