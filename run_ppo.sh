#!/bin/sh
# Trains the five PPO agents and compares them. Takes about five minutes.
# Finished agents are kept: delete results/ppo/ to train them again.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
.venv/bin/python -c 'import stable_baselines3, pydantic' 2>/dev/null ||
    .venv/bin/pip install -q -r requirements.txt -r requirements-ppo.txt
mkdir -p results/ppo
for seed in 1 2 3 4 5; do .venv/bin/python -m learning.train $seed & done
wait
exec .venv/bin/python -m learning.compare
