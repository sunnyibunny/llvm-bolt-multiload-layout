#!/bin/sh
set -eu
dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$dir"
image=${1:-bolt-layout-project:23.1.6}
scratch=$(mktemp -d)
container=$(docker create "$image")
cleanup() {
    docker rm "$container" >/dev/null
    rm -rf -- "$scratch"
}
trap cleanup EXIT
for file in baseline baseline-rebuilt rejected optimized; do
    docker cp "$container:/opt/l7/$file" "$scratch/$file"
done
cmp baseline "$scratch/baseline"
for section in .text .rodata .eh_frame; do
    objcopy --dump-section "$section=$scratch/baseline.bin" "$scratch/baseline" "$scratch/copy"
    objcopy --dump-section "$section=$scratch/rebuilt.bin" "$scratch/baseline-rebuilt" "$scratch/copy"
    objcopy --dump-section "$section=$scratch/rejected.bin" "$scratch/rejected" "$scratch/copy"
    objcopy --dump-section "$section=$scratch/optimized.bin" "$scratch/optimized" "$scratch/copy"
    cmp "$scratch/baseline.bin" "$scratch/rebuilt.bin"
    cmp "$scratch/rebuilt.bin" "$scratch/rejected.bin"
    printf '%s baseline rebuilt and fallback match\n' "$section"
    if [ "$section" = .text ]; then
        if cmp -s "$scratch/baseline.bin" "$scratch/optimized.bin"; then
            echo 'Expected optimized .text to differ' >&2
            exit 1
        fi
        echo 'Optimized .text differs from baseline'
    fi
done
