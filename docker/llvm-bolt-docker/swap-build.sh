#!/bin/sh
# Rebuild the frozen two-transposition experiment, preserving BOLT argv.
set -eu
cd "$(dirname "$0")"
data=measurements/exchange
mkdir -p swap
cp "$data/bx02_26.order" training/hotupdate22.fdata swap/
cd swap
for f in llvm-bolt workload; do ln -sf ../"$f" "$f"; done
./llvm-bolt workload --data=hotupdate22.fdata --reorder-functions=cdsort --reorder-blocks=ext-tsp '--pad-funcs-before=^getPageNormal/1$:16' --generate-function-order=noswap.order -o plain >plain.log
cmp noswap.order ../measurements/exchange/noswap.order
for f in replay bx02_26; do
    order=noswap.order
    if [ "$f" = bx02_26 ]; then order=bx02_26.order; fi
    ./llvm-bolt workload --data=hotupdate22.fdata --reorder-functions=user --function-order="$order" --reorder-blocks=ext-tsp '--pad-funcs-before=^getPageNormal/1$:16' -o "$f" >"$f.log"
done
echo '3399befa370db5153095fad836b79f7e47ee91afb6fbc441f35d90f1dd477972  bx02_26
f06c1949902948eb7bffe3ea5817312a5912f1b384918b7722af248b892971f5  replay' | sha256sum -c -
# Exercise native CDSort integration and atomic rejection.
native_layout() {
    ./llvm-bolt workload --data=hotupdate22.fdata --reorder-functions=cdsort \
        --reorder-blocks=ext-tsp '--pad-funcs-before=^getPageNormal/1$:16' \
        --cross-position-swaps="$1" --generate-function-order="$2.order" -o "$2" >"$2.log" 2>&1
}
plan='getCellInfo/1=pthreadMutexLeave/1,sqlite3BtreeNext.isra.0/1=pthreadMutexEnter/1'
native_layout "$plan" native
grep -F 'cross-position swaps=2' native.log
cmp native.order bx02_26.order
native_layout "$plan,missing_endpoint=main" skipped
grep -F 'skipping cross-position plan' skipped.log
cmp skipped.order noswap.order
if ./llvm-bolt workload --data=hotupdate22.fdata --reorder-functions=user \
    --function-order=noswap.order --cross-position-swaps="$plan" -o conflict >conflict.log 2>&1; then
    exit 1
fi
grep -F 'cross-position-swaps requires standalone CDSort' conflict.log
