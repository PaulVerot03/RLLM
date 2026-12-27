# The dashboard

One web page that shows the whole system at work. A visitor types a goal, an LLM proposes
settings, the gate accepts or refuses them, and the simulated network changes. A second
part shows the trained RL agents (PPO) making their decisions one by one.

Everything is simulated in the browser, except the LLM. The LLM runs on a server, behind a
small service. Without it, the page still works and shows recorded answers.

## Files

| File | What it does |
|---|---|
| `page.html`, `style.css`, `app.js` | The page: text, looks, and what happens when you click |
| `engine.js` | The volcano and the factory, the safety floor, and the gate |
| `mountain.js` | The picture of the volcano: where it shakes, how strongly, and which sensors feel it |
| `sites.json` | Where the 24 seismic and 24 temperature sensors are |
| `rl.js`, `rlview.js` | The trained agents and their queue, and the part of the page that shows them |
| `mesh.js`, `meshview.js` | The sensor mesh with rerouting, and the part of the page that shows it |
| `agents.py` | Collects the five trained agents from `results/ppo/` into `agents.json` |
| `policy.json` | Every setting, its range and its explanation. The page and the LLM both use it |
| `intent.py` | The service between the page and the LLM |
| `intents.json`, `record.py` | Goals with the answer we expect, and the script that asks the LLM |
| `recorded.json` | The LLM's real answers, used on the page |
| `build.py` | Puts everything into one file, `index.html` |
| `server/` | Service files for the LLM and `intent.py` |

## Run it

```
python3 build.py               # writes index.html: open it in a browser
node check.mjs                 # tests the engine, the gate and the trained agents
python3 test_intent.py         # attacks the service with a stand-in for the LLM
python3 agents.py              # rebuilds agents.json, and checks it against results/ppo.md
```

With an LLM: start Ollama, run `python3 intent.py`, and let your web server pass
`/api/` to port 8765. Limit how often each visitor may ask.

## What is checked

- **The trained agents are the real ones.** The page runs the same networks as Python: the
  average cost is the same for 5 agents in 4 scenarios.
- **The floor holds.** 600,000 simulated seconds with bad agents and random settings never
  pass `Q`. Without the floor, the queue grows past it.
- **The gate refuses** malformed answers, unknown settings, wrong types and unsafe values.
- **The LLM** gives the answer we expect for 18 of 20 new goals. Asked to think aloud before
  choosing, it gets 15, so it chooses first and explains afterwards.
- **The service** checks every request, asks the LLM one question at a time, and stores
  nothing. It has no tools: its answer is only text, until the gate has checked it.
