#!/bin/sh
# Compares the local models on the server. Usage: ./run_llm.sh [--rule original]
# The address, machine label and models come from server/settings (see settings.example).
# Ollama only listens on the server's localhost, so we reach it through SSH.
set -e
cd "$(dirname "$0")"
. server/settings
ssh -N -o BatchMode=yes -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes \
    -i "$RLLM_KEY" -L 127.0.0.1:11435:127.0.0.1:11434 "$RLLM_SERVER" &
TUNNEL=$!
trap 'kill $TUNNEL' EXIT
sleep 3
.venv/bin/python compare_llm.py $RLLM_MODELS --machine "$RLLM_MACHINE" "$@"
