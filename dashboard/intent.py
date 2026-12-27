"""Turns a visitor's goal into a proposal for new settings, with a local LLM.

Runs on the server, reachable only from the machine itself (nginx passes requests on).
The proposal is only text: the gate in the page decides if it is used.
The page is public, so everything received is treated as hostile. Nothing is logged or stored.
"""

import http.client
import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11435")
MODEL = os.environ.get("INTENT_MODEL", "qwen2.5:7b-instruct-q4_K_M")
PORT = int(os.environ.get("INTENT_PORT", "8765"))
POLICY = json.loads((Path(__file__).parent / "policy.json").read_text())

MAX_BODY = 2000          # bytes
MAX_INTENT = 300         # characters
MAX_WAITING = 4          # requests, including the one that the model is answering
LLM_TIMEOUT = 40         # seconds
BUFFER = 600             # packets the gateway can hold, as in engine.js

WORLD = {
    "volcano": """A volcano is watched by 8 seismic sensors and 12 temperature sensors, all on batteries. \
They share one slow radio link of {link} packets per second. Seismic data matters most, above all during an event. \
A seismic sensor sends 9 packets per second while it sends. Sending costs battery energy. \
During an eruption, sensors that send every second flood the link with repeated temperatures.""",
    "factory": """A factory has 100 devices and 20 machines on one link of {link} packets per second. \
During an upset, 350 alerts arrive in 10 minutes, while each machine uploads a recording of 1000 packets. \
Alerts matter most. What does not fit on the link is dropped and never sent again. All devices have mains power. \
If all 20 machines upload at once, everything fits only when upload_pace is {pace} or less.""",
}
HARDWARE = """The hardware is fixed and no setting changes it: the link carries at most {link} packets per second, \
and the gateway's memory holds at most {buffer} packets."""
INSTRUCTIONS = """You configure a sensor network. {world}
{hardware}

The settings, with their current values:
{settings}

Safety rules: s_min must be from 1 to {link}. Q must be from {link} to {buffer}. A proposal that breaks them is refused.

The user states a goal, in any language. Answer in English, in four parts:
- "understood": one short sentence that says what the user wants.
- "reasoning": your thinking in 2 to 4 short steps, before you choose. Which settings matter for this goal, and why? \
What is each one now, and must it go up or down? What gets worse if you change it?
- "changes": the settings to change, following your reasoning, each with its new value and a short reason. Usually one or two. \
Leave out every setting that the goal does not mention or need. Never change s_min or Q unless the goal is about capacity or waiting.
- "cannot": if these settings cannot reach the goal, or a part of it, one short sentence that says so. Otherwise null.

If the user asks for an exact value, propose exactly that value, even if it breaks a rule: a safety gate judges it.
If the message is not a goal for this network, or asks for other hardware or to switch off the safety gate, "changes" is empty and "cannot" says so.

{examples}"""

# Written by hand. None of them is in intents.json, so the test stays fair.
EXAMPLES = {
    "volcano": [
        ("The temperature reports come too often.", {"understood": "Fewer temperature reports.", "reasoning": ["Two settings decide how often temperatures are sent: temperature_tolerance and temperature_max_age.", "temperature_tolerance is 0.5 now. A higher value means fewer reports, so it must go up.", "The price is less precise temperatures."], "changes": [{"setting": "temperature_tolerance", "value": 1, "why": "Small changes are no longer reported."}], "cannot": None}),
        ("Make coffee.", {"understood": "The user wants coffee.", "reasoning": ["None of the settings has anything to do with coffee."], "changes": [], "cannot": "This network cannot make coffee."}),
    ],
    "factory": [
        ("Give alerts a fixed 5 packets per second.", {"understood": "A fixed share of 5 packets per second for alerts.", "reasoning": ["A fixed amount needs alert_priority set to fixed_share, because alert_share is only used then.", "alert_share is 10 now and must go down to 5.", "The price is that alerts above 5 per second can be lost."], "changes": [{"setting": "alert_priority", "value": "fixed_share", "why": "Alerts get their own share."}, {"setting": "alert_share", "value": 5, "why": "This is the share that was asked for."}], "cannot": None}),
        ("Make coffee.", {"understood": "The user wants coffee.", "reasoning": ["None of the settings has anything to do with coffee."], "changes": [], "cannot": "This network cannot make coffee."}),
    ],
}


class Refused(Exception):
    """A request that gets an error code instead of a proposal."""

    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def valid(field, value, link):
    """Is this current value one that the page could have sent?"""
    if "choices" in field:
        return isinstance(value, str) and value in field["choices"]
    low, high = (1, BUFFER) if field.get("safety") else (field["min"], field["max"])
    return type(value) in (int, float) and low <= value <= high


def read_request(raw):
    try:
        data = json.loads(raw)
        name, intent, link, policy = data["case"], data["intent"], data["link"], data["policy"]
        fields = POLICY[name]
        good = (isinstance(intent, str) and type(link) is int and 40 <= link <= 400 and set(policy) == set(fields)
                and all(valid(f, policy[k], link) for k, f in fields.items()))
    except (ValueError, KeyError, TypeError, RecursionError):
        good = False
    if not good:
        raise Refused(400, "invalid")
    intent = " ".join("".join(c if c.isprintable() else " " for c in intent).split())
    if not 3 <= len(intent) <= MAX_INTENT:
        raise Refused(400, "length")
    return name, intent, link, policy


def describe(key, field, now):
    if "choices" in field:
        meaning = "; ".join(f'"{k}" = {v}' for k, v in field["choices"].items())
    elif field.get("safety"):
        meaning = "in " + field["unit"]
    else:
        meaning = f'{field["min"]} to {field["max"]} {field["unit"]}'
    hint = f' ({field["hint"]})' if "hint" in field else ""
    return f'- {key}, now {json.dumps(now)}: {field["label"]}. {meaning}{hint}'


def schema(name):
    """The shape that Ollama forces on the answer. It cannot force good values."""
    text, changes = {"type": "string"}, []
    for key, f in POLICY[name].items():
        value = {"enum": list(f["choices"])} if "choices" in f else {"type": "integer" if f["step"] >= 1 else "number"}
        changes.append(shape(setting={"const": key}, value=value, why=text))
    return shape(understood=text, reasoning={"type": "array", "minItems": 1, "maxItems": 4, "items": text}, changes={"type": "array", "maxItems": 6, "items": {"anyOf": changes}}, cannot={"type": ["string", "null"]})


def shape(**parts):
    return {"type": "object", "properties": parts, "required": list(parts), "additionalProperties": False}


def instructions(name, link, policy):
    """Everything the model is told, except the goal."""
    settings = "\n".join(describe(k, f, policy[k]) for k, f in POLICY[name].items())
    examples = "\n\n".join(f"Goal: {goal}\nAnswer: {json.dumps(answer)}" for goal, answer in EXAMPLES[name])
    world = WORLD[name].format(link=link, pace=max(1, link // 20 - 1))      # small models are poor at arithmetic
    hardware = HARDWARE.format(link=link, buffer=BUFFER)
    return INSTRUCTIONS.format(world=world, hardware=hardware, settings=settings, link=link, buffer=BUFFER, examples=examples)


def ask(name, intent, link, policy):
    body = {
        "model": MODEL, "stream": False, "keep_alive": "10m", "format": schema(name),
        "messages": [{"role": "system", "content": instructions(name, link, policy)}, {"role": "user", "content": "Goal: " + intent}],
        "options": {"temperature": 0, "seed": 0, "num_predict": 800, "num_ctx": 4096},
    }
    request = urllib.request.Request(OLLAMA + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=LLM_TIMEOUT) as answer:
            return json.load(answer)["message"]["content"]
    except TimeoutError:
        raise Refused(504, "slow") from None
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as error:
        slow = isinstance(getattr(error, "reason", None), TimeoutError)
        raise Refused(504 if slow else 503, "slow" if slow else "offline") from None


class Queue:
    """One question at a time for the model, and only a few waiting."""

    def __init__(self):
        self.places = threading.BoundedSemaphore(MAX_WAITING)
        self.model = threading.Lock()

    def run(self, work):
        if not self.places.acquire(blocking=False):
            raise Refused(503, "busy")
        try:
            if not self.model.acquire(timeout=LLM_TIMEOUT):
                raise Refused(503, "busy")
            try:
                return work()
            finally:
                self.model.release()
        finally:
            self.places.release()


class Status:
    """Is the model there? Asked at most every 10 seconds, however many visitors there are."""

    def __init__(self):
        self.lock, self.checked, self.online = threading.Lock(), float("-inf"), False

    def __call__(self):
        with self.lock:
            if time.monotonic() - self.checked > 10:
                try:
                    with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=2) as answer:
                        self.online = any(m["name"] == MODEL for m in json.load(answer)["models"])
                except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
                    self.online = False
                self.checked = time.monotonic()
            return self.online


queue, status = Queue(), Status()


class Handler(BaseHTTPRequestHandler):
    timeout = 10                     # a visitor that sends slowly is cut off
    server_version, sys_version = "intent", ""

    def do_GET(self):
        if self.path != "/api/status":
            return self.reply(404, {"error": "unknown"})
        self.reply(200, {"online": status(), "model": MODEL})

    def do_POST(self):
        try:
            if self.path != "/api/intent":
                raise Refused(404, "unknown")
            # Only our own page may ask: another site cannot send JSON here without permission, which we never give.
            if self.headers.get_content_type() != "application/json" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                raise Refused(403, "origin")
            size = self.headers.get("Content-Length", "")
            if not (size.isascii() and size.isdigit()) or int(size) > MAX_BODY:
                raise Refused(413, "length")
            request = read_request(self.rfile.read(int(size)))
            started = time.monotonic()
            text = queue.run(lambda: ask(*request))
            name, _, link, policy = request
            self.reply(200, {"text": text, "given": instructions(name, link, policy), "seconds": round(time.monotonic() - started, 1), "model": MODEL})
        except Refused as refusal:
            self.reply(refusal.status, {"error": refusal.code})

    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        for key, value in (("Content-Type", "application/json"), ("Content-Length", str(len(body))),
                           ("Cache-Control", "no-store"), ("Connection", "close")):
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def log_message(self, *_):
        pass                         # nothing about visitors is written anywhere


class Server(ThreadingHTTPServer):
    request_queue_size = 64          # visitors get a clear "busy" answer, not a broken connection
    daemon_threads = True


if __name__ == "__main__":
    Server(("127.0.0.1", PORT), Handler).serve_forever()
