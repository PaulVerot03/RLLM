#!/bin/bash
# Runs on the server, as root: every scenario, then the stress tests.
#   run_all.sh OWNER      OWNER gets the result files
# Takes about four minutes. Each run has its own sandbox, so they do not mix.
cd "$(dirname "$0")/.."
export PATH=/usr/sbin:/usr/bin:/sbin:/bin PYTHONDONTWRITEBYTECODE=1
rm -rf raw && mkdir raw

run() { emulation/sandbox.sh .venv/bin/python -m emulation.run "$1" "raw/$1.json"; }

for name in "sudden surge" "competing classes" "shifting load" "node failure"; do run "$name" & done
wait
for name in "steady stress, s_min = 1" "steady stress, s_min = 10" \
            "stress with pauses, s_min = 1" "stress with pauses, s_min = 10"; do run "$name" & done
wait
emulation/sandbox.sh .venv/bin/python -m emulation.drain_delay raw/drain_delay.json
chown -R "$1:" raw
[ "$(ls raw | wc -l)" = 9 ] || { echo "Some runs failed"; exit 1; }
