#!/bin/sh
# Runs the emulated network on the server and writes results/emulation.md.
# Asks for the server's root password: Open vSwitch and Mininet need it.
# The address comes from server/settings (see server/settings.example).
set -e
cd "$(dirname "$0")"
. server/settings
SSH="ssh -i $RLLM_KEY -o IdentitiesOnly=yes"
FOLDER=rllm-emulation  # in the home folder on the server

tar -cf - run_all.py requirements.txt stability emulation | $SSH "$RLLM_SERVER" "
    mkdir -p $FOLDER && cd $FOLDER && tar -xf - &&
    { [ -d .venv ] || python3 -m venv --system-site-packages .venv; } &&
    .venv/bin/pip install -q -r requirements.txt"
$SSH -t "$RLLM_SERVER" "su -c \"\$HOME/$FOLDER/emulation/run_all.sh \$USER\""
mkdir -p raw
$SSH "$RLLM_SERVER" "tar -C $FOLDER/raw -cf - ." | tar -C raw -xf -
.venv/bin/python -m emulation.report raw
