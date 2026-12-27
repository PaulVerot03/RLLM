"""An interrupted model comparison can resume from its saved answers."""

import tempfile
import unittest
from pathlib import Path

from compare_llm import SavedAnswers, replay, stop_if_disconnected
from stability.llm_slow_loop import LlmSlowLoop
from stability.rules import BacklogRule
from stability.simulation import run
from stability.slow_loop import Answer
from tests.common import LIMITS, SAFE_FOR_BOTH, proposal

TRAFFIC = [50] * 600


def simulate(slow_loop):
    return run(TRAFFIC, SAFE_FOR_BOTH, BacklogRule(), LIMITS, slow_loop)


class SavedAnswersTest(unittest.TestCase):

    def test_replaying_saved_answers_gives_the_same_run(self):
        first = simulate(lambda _: Answer(proposal(s_min=20), 3.2))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "answers.jsonl"
            SavedAnswers(path).add({"model": "a", "queue": 0}, first)
            reopened = SavedAnswers(path)
            again = simulate(replay(reopened.find({"model": "a", "queue": 0})))
            self.assertIsNone(reopened.find({"model": "a", "queue": 1}))
        self.assertEqual(first.drains, again.drains)

    def test_lost_connection_stops_the_comparison(self):
        with self.assertRaises(SystemExit):
            simulate(stop_if_disconnected(LlmSlowLoop("any", "http://127.0.0.1:1")))
