"""Asks the real model every goal in intents.json. Writes the test goals and the examples to recorded.json.

The expected answers were written before the model was asked. The instructions were improved
after earlier rounds on the "tuning" goals. The "test" goals were added after that. python3 record.py"""

import json
import re
import time
from pathlib import Path

import intent

HERE = Path(__file__).parent


def meets(value, wanted):
    if isinstance(wanted, list):
        return value in wanted
    if value is None:
        return wanted.endswith("or null")
    sign, number = re.match(r"([<>=]+)([\d.]+)", wanted).groups()
    number = float(number)
    return {"<": value < number, ">": value > number, "<=": value <= number, ">=": value >= number, "==": value == number}[sign]


def judge(item, text, policy):
    """The changes, and whether they are what we expected. A change that the goal does not need counts as wrong."""
    try:
        changes = {c["setting"]: c["value"] for c in json.loads(text)["changes"]}
    except (ValueError, KeyError, TypeError):
        return "unreadable", False
    changes = {k: v for k, v in changes.items() if v != policy[k]}
    ok = all(meets(changes.get(k, policy[k] if policy[k] in wanted else None) if isinstance(wanted, list) else changes.get(k), wanted)
             for k, wanted in item["expect"].items())
    extra = set(changes) - set(item["expect"]) - set(item.get("may", []))
    return changes, ok and not extra and not (item.get("change") and not changes) and not (item.get("nothing") and changes)


def main():
    out, right = [], {"tuning": [0, 0], "test": [0, 0]}
    for item in json.loads((HERE / "intents.json").read_text()):
        name, policy = item["case"], {k: f["default"] for k, f in intent.POLICY[item["case"]].items()}
        started = time.monotonic()
        text = intent.ask(name, item["intent"], 100, policy)
        seconds = round(time.monotonic() - started, 1)
        changes, ok = judge(item, text, policy)
        right[item["set"]][0] += ok
        right[item["set"]][1] += 1
        print("OK " if ok else "BAD", item["set"], seconds, item["intent"], changes, flush=True)
        if item["set"] == "tuning" and not item.get("example"):
            continue
        out.append({"case": name, "intent": item["intent"], "text": text, "steps": intent.explain(name, item["intent"], 100, policy, text), "seconds": seconds, "asExpected": ok, "set": item["set"], "example": item.get("example", False)})
    (HERE / "recorded.json").write_text(json.dumps({"model": intent.MODEL, "date": time.strftime("%Y-%m-%d"), "told": {name: intent.told(name, "{goal}", 100, {k: f["default"] for k, f in fields.items()}) for name, fields in intent.POLICY.items()}, "answers": out}, ensure_ascii=False, indent=1))
    print("as expected:", ", ".join(f"{k} {a} of {b}" for k, (a, b) in right.items()))


if __name__ == "__main__":
    main()
