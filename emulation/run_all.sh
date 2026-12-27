#!/bin/bash
# Runs on the server, as root: every scenario and stress test, with five seeds each.
#   run_all.sh OWNER      OWNER gets the result files
# Takes about 17 minutes. Four runs at a time, each in its own sandbox.
cd "$(dirname "$0")/.."
export PATH=/usr/sbin:/usr/bin:/sbin:/bin PYTHONDONTWRITEBYTECODE=1
rm -rf raw && mkdir raw

{
    for seed in 0 1 2 3 4; do
        for name in "sudden surge" "competing classes" "shifting load" "node failure" \
                    "steady" "pauses" "late start"; do
            echo "'$name' $seed margins"
        done
        # The old setup, which should still fail.
        echo "'pauses' $seed control"
        echo "'late start' $seed control"
    done
} | xargs -P 4 -L 1 emulation/sandbox.sh .venv/bin/python -m emulation.run
emulation/sandbox.sh .venv/bin/python -m emulation.drain_delay raw/drain_delay.json

chown -R "$1:" raw
[ "$(ls raw | wc -l)" = 46 ] || { echo "Some runs failed"; exit 1; }
