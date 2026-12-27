"""Train one PPO agent: python -m learning.train SEED

Writes results/ppo/SEED.zip (the agent) and SEED.json (how training went).
A seed that is already finished is skipped, so an interrupted run can be repeated.
"""

import json
import sys
from pathlib import Path

import torch
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv

from learning.environment import QueueEnvironment
from learning.references import DISCOUNT
from learning.setup import TRAIN_SEEDS, traffic

FOLDER = Path("results/ppo")
STEPS = 1_000_000
QUEUES_AT_ONCE = 16


def train(seed: int) -> None:
    finished = FOLDER / f"{seed}.json"
    if finished.exists():
        print(f"agent {seed}: already trained")
        return
    torch.set_num_threads(1)
    queues = [queue for group in traffic(TRAIN_SEEDS).values() for queue in group]
    environments = [QueueEnvironment(queues, seed=1000 * seed + number)
                    for number in range(QUEUES_AT_ONCE)]
    agent = PPO("MlpPolicy", DummyVecEnv([lambda e=e: e for e in environments]),
                n_steps=256, batch_size=256, gamma=DISCOUNT, seed=seed, device="cpu")
    agent.learn(STEPS)

    FOLDER.mkdir(parents=True, exist_ok=True)
    agent.save(FOLDER / f"{seed}.zip")
    steps = sum(e.steps for e in environments)
    finished.write_text(json.dumps({
        "steps": steps,
        "corrected": sum(e.corrections for e in environments) / steps,
        "highest_backlog": max(e.highest_backlog for e in environments),
    }) + "\n")
    print(f"agent {seed}: trained")


if __name__ == "__main__":
    train(int(sys.argv[1]))
