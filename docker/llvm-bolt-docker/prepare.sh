#!/bin/sh
set -eu
cd "$(dirname "$0")"
./llvm-bolt --version | grep -F 'LLVM version 23.1.6'
./llvm-bolt workload --data=profile.fdata --reorder-functions=cdsort --reorder-blocks=ext-tsp --robust-layout-candidates=manifest.json -o optimized >build-selected.log 2>&1
grep -F 'applied layout padding plan' build-selected.log
./llvm-bolt workload --data=baseline.fdata --reorder-functions=cdsort --reorder-blocks=ext-tsp -o baseline-rebuilt >build-baseline.log 2>&1
./llvm-bolt workload --data=baseline.fdata --reorder-functions=cdsort --reorder-blocks=ext-tsp --robust-layout-candidates=manifest.json -o rejected >build-rejected.log 2>&1
grep -F 'ignored' build-rejected.log
sha256sum optimized baseline > executables.sha256
./run-case --record-input-metadata
