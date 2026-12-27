#!/bin/sh
# Run this on the server, as a normal user. Everything lives in ~/rllm-ollama.
#   ./ollama.sh install | start | stop | status | pull MODEL | remove
set -e
HOME_DIR="$HOME/rllm-ollama"
VERSION=v0.40.26
SHA256=af4d3fd9162092b20626fcf1c28903d45fffe4b32a58a10343121467122a802d
URL="https://github.com/ollama/ollama/releases/download/$VERSION/ollama-linux-amd64.tar.zst"

export OLLAMA_HOST=127.0.0.1:11434   # localhost only: not reachable from the network
export OLLAMA_MODELS="$HOME_DIR/models"

is_running() {
    [ -f "$HOME_DIR/pid" ] && [ "$(readlink "/proc/$(cat "$HOME_DIR/pid")/exe")" = "$HOME_DIR/bin/ollama" ]
}

case "$1" in
install)
    mkdir -p "$HOME_DIR"
    curl -fL --silent --show-error -o "$HOME_DIR/ollama.tar.zst" "$URL"
    echo "$SHA256  $HOME_DIR/ollama.tar.zst" | sha256sum -c -
    tar --zstd -xf "$HOME_DIR/ollama.tar.zst" -C "$HOME_DIR"
    rm "$HOME_DIR/ollama.tar.zst"
    ;;
start)
    if is_running; then echo "already running"; exit 0; fi
    nohup "$HOME_DIR/bin/ollama" serve >"$HOME_DIR/log" 2>&1 </dev/null &
    echo $! >"$HOME_DIR/pid"
    sleep 3
    is_running && echo "started" || { tail "$HOME_DIR/log"; exit 1; }
    ;;
stop)
    if is_running; then kill "$(cat "$HOME_DIR/pid")"; echo "stopped"; else echo "not running"; fi
    rm -f "$HOME_DIR/pid"
    ;;
status)
    if is_running; then echo "running"; "$HOME_DIR/bin/ollama" list; "$HOME_DIR/bin/ollama" ps
    else echo "not running"; fi
    ;;
pull)
    "$HOME_DIR/bin/ollama" pull "$2"
    ;;
remove)
    "$0" stop
    rm -rf "$HOME_DIR"
    echo "removed $HOME_DIR"
    ;;
*)
    echo "usage: $0 install | start | stop | status | pull MODEL | remove"; exit 1
    ;;
esac
