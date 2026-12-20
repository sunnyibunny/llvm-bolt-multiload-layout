#!/bin/sh
# Compile an immutable job list at image build time, before any timed calls.
set -eu
cd "$(dirname "$0")"
data=measurements/stability
build_fixed() {
    mkdir fixed
    cp training/hotupdate22.fdata fixed/
    ln -s ../training fixed/training
    ln -s ../workload fixed/workload
    ln -s ../llvm-bolt fixed/llvm-bolt
    (
        cd fixed
        ./llvm-bolt workload --data=hotupdate22.fdata \
            --reorder-functions=cdsort --reorder-blocks=ext-tsp \
            --multi-workload-layout=training/range-multi.fdata,training/point.fdata,training/update.fdata,training/aggregate-0.fdata,training/mixed-0.fdata \
            '--pad-funcs-before=^getPageNormal/1$:16' -o shift2_16 >build.log
        grep -F 'multi-workload swaps=4' build.log
        echo 'ed8296a11edfb47bff44d9f67278795d3f0c2c13ce530b37a725f20ae798c3a9  shift2_16' | sha256sum -c -
    )
    sha256sum -c "$data/jobs.sha256"
    while read -r seed hot width shape digest; do
        db="$data/$seed.db"
        echo "$digest  $db" | sha256sum --quiet -c -
        chmod 0444 "$db"
        for ext in wal shm journal; do test ! -e "$db-$ext"; done
        for mode in range point update aggregate mixed; do
            exe=./baseline
            case "$mode" in
                range) count=6000; exe=./fixed/shift2_16 ;;
                point) count=40000 ;;
                update) count=25000 ;;
                aggregate) count=2000 ;;
                mixed) count=12000 ;;
            esac
            echo "$seed $hot $width $shape $mode $count $exe"
        done
    done < "$data/inputs.txt" > fixed/jobs
}
test_fixed() {
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    test "$(wc -l < fixed/jobs)" -eq 15
    while read -r seed hot width shape mode count exe; do
        export BOLT_INPUT_SEED=$seed BOLT_HOT_ROWS=$hot BOLT_RANGE_WIDTH=$width BOLT_QUERY_SHAPE=$shape
        db="$data/$seed.db"
        if [ "$mode" = range ]; then
            test "$exe" = ./fixed/shift2_16
        else
            test "$exe" = ./baseline
        fi
        cp "$db" "$tmp/ref.db"
        chmod u+w "$tmp/ref.db"
        ./baseline "$mode" "$tmp/ref.db" "$count" >"$tmp/expected"
        if [ "$mode" != range ]; then
            cp "$db" "$tmp/run.db"
            chmod u+w "$tmp/run.db"
            db="$tmp/run.db"
        fi
        "$exe" "$mode" "$db" "$count" >"$tmp/actual"
        cmp "$tmp/expected" "$tmp/actual"
    done < fixed/jobs
    echo '15 fixed jobs: executable and output checks passed'
}
case "${1:-test}" in
    build) build_fixed ;;
    test) test_fixed ;;
    *) exit 2 ;;
esac
