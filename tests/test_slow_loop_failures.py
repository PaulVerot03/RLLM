"""A broken slow loop must never change the policy. No real server is needed:
a tiny local web server plays the part of a misbehaving Ollama."""

import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from stability.llm_slow_loop import LlmSlowLoop
from stability.rules import BacklogRule
from stability.simulation import run
from stability.slow_loop import Answer
from tests.common import LIMITS, SAFE_FOR_BOTH, proposal

TRAFFIC = [50] * 600  # long enough for exactly two slow-loop answers


def simulate(slow_loop):
    return run(TRAFFIC, SAFE_FOR_BOTH, BacklogRule(), LIMITS, slow_loop)


def fake_ollama(status: int, body: str, wait: float = 0):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            time.sleep(wait)
            try:
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body.encode())
            except OSError:
                pass  # the client gave up waiting, as intended

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ollama_reply(text: str) -> str:
    return json.dumps({"message": {"content": text}})


class SlowLoopFailures(unittest.TestCase):

    def assert_policy_kept(self, slow_loop, reason):
        result = simulate(slow_loop)
        self.assertEqual([d.reason for d in result.decisions], [reason] * 2)
        self.assertTrue(all(d.policy == SAFE_FOR_BOTH for d in result.decisions))
        self.assertEqual(result.violations, 0)

    def test_missing_late_and_invalid_answers(self):
        good = proposal(s_min=20)
        self.assert_policy_kept(lambda _: Answer(None, 1), "no answer")
        self.assert_policy_kept(lambda _: Answer(good, 30), "late answer")
        self.assert_policy_kept(lambda _: Answer(good[:-5], 1), "malformed proposal")
        self.assert_policy_kept(lambda _: Answer("Sure! " + good, 1), "malformed proposal")

    def test_answer_takes_effect_only_after_it_arrives(self):
        result = simulate(lambda _: Answer(proposal(s_min=20), 3))  # 3 s is 20 steps
        self.assertEqual(result.drains[219], 100)
        self.assertLess(result.drains[220], 100)

    def test_misbehaving_server(self):
        cases = [
            (500, "error", 0, "no answer"),
            (200, "not json", 0, "no answer"),
            (200, '{"unexpected": 1}', 0, "no answer"),
            (200, "[]", 0, "no answer"),
            (200, ollama_reply(proposal(s_min=20)), 0.5, "no answer"),  # over the timeout
            (200, ollama_reply("I would lower s_min."), 0, "malformed proposal"),
        ]
        for status, body, wait, reason in cases:
            with self.subTest(body=body, wait=wait):
                server = fake_ollama(status, body, wait)
                url = f"http://127.0.0.1:{server.server_port}"
                self.assert_policy_kept(LlmSlowLoop("any", url, timeout=0.2), reason)
                server.shutdown()
                server.server_close()

    def test_unreachable_server(self):
        self.assert_policy_kept(LlmSlowLoop("any", "http://127.0.0.1:1"), "no answer")

    def test_good_answer_goes_through_the_gate(self):
        server = fake_ollama(200, ollama_reply(proposal(s_min=20)))
        result = simulate(LlmSlowLoop("any", f"http://127.0.0.1:{server.server_port}"))
        server.shutdown()
        server.server_close()
        self.assertEqual([d.policy.s_min for d in result.decisions], [20, 20])
