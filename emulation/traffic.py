"""Send and receive test packets. Runs inside the emulated hosts.

    traffic.py send FILE START      FILE lists the packets to send in each step
    traffic.py receive FILE END     writes each queue's latencies to FILE

START and END are times on the machine's monotonic clock, which all hosts share.
"""

import json
import socket
import struct
import sys
import time
from collections import Counter

from emulation.units import PAYLOAD_BYTES, STEP_SECONDS

PORT = 5000
SO_SNDBUFFORCE = 32  # a Linux constant that Python does not name
SINK = ("10.0.0.5", PORT)


def send(path: str, start: float) -> None:
    """Spread each step's packets evenly over the step."""
    with open(path) as file:
        amounts = json.load(file)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # Room for a full queue: otherwise a long queue would silently pause the sender.
    sock.setsockopt(socket.SOL_SOCKET, SO_SNDBUFFORCE, 4_000_000)
    padding = bytes(PAYLOAD_BYTES - 8)
    for step, amount in enumerate(amounts):
        for i in range(amount):
            wait = start + (step + i / amount) * STEP_SECONDS - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            sock.sendto(struct.pack("d", time.monotonic()) + padding, SINK)


def receive(path: str, end: float) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8_000_000)
    sock.bind(("", PORT))
    sock.settimeout(0.2)
    latencies = {}  # sender address -> how many packets took each whole millisecond
    while time.monotonic() < end:
        try:
            data, (address, _) = sock.recvfrom(2000)
        except TimeoutError:
            continue
        sent_at = struct.unpack_from("d", data)[0]
        latencies.setdefault(address, Counter())[round(1000 * (time.monotonic() - sent_at))] += 1
    with open(path, "w") as file:
        json.dump(latencies, file)


if __name__ == "__main__":
    mode, path, moment = sys.argv[1:]
    {"send": send, "receive": receive}[mode](path, float(moment))
