# The model server

The LLM runs with [Ollama](https://ollama.com) on a separate machine. Everything is
installed in `~/rllm-ollama` by a normal user. Nothing needs root, and no system
service or firewall rule is changed.

## Commands, on the server

Copy `server/ollama.sh` to the server, then:

| Command | What it does |
|---|---|
| `./ollama.sh install` | Downloads a fixed Ollama version and checks its checksum |
| `./ollama.sh start` | Starts it in the background. It does not restart after a reboot |
| `./ollama.sh pull MODEL` | Downloads a model |
| `./ollama.sh status` | Shows the installed and loaded models |
| `./ollama.sh stop` | Stops it |
| `./ollama.sh remove` | Stops it and deletes `~/rllm-ollama`, models included |

Allow about 9 GB of disk for Ollama and the two models:

- `qwen2.5:3b-instruct-q4_K_M` (1.9 GB)
- `qwen2.5:7b-instruct-q4_K_M` (4.7 GB)

## Connecting to it

Ollama listens only on the server's own `127.0.0.1`, so the network cannot reach it.
`run_llm.sh` opens an SSH tunnel to it and closes the tunnel at the end.

Copy `server/settings.example` to `server/settings` and fill in the address, the key
file, a label for the machine and the models to test. Git ignores that file: never
commit it. To test another machine, change those settings; its results go to separate
files, named after its label.
