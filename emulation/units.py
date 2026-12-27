"""One place for every conversion between the proof's units and the network's.

The proof counts packets per step. Linux counts bytes and bits per second.
Every test packet is exactly 1000 bytes, headers included.
"""

STEP_SECONDS = 0.15
PACKET_BYTES = 1000
HEADER_BYTES = 14 + 20 + 8  # Ethernet, IP, UDP
PAYLOAD_BYTES = PACKET_BYTES - HEADER_BYTES

# The limiter does not count the 14 Ethernet bytes; the queues do.
LIMITER_BYTES = PACKET_BYTES - 14


def bits_per_second(packets_per_step: float, packet_bytes: int = PACKET_BYTES) -> int:
    return round(packets_per_step * packet_bytes * 8 / STEP_SECONDS)


def packets(byte_count: int) -> int:
    whole, rest = divmod(byte_count, PACKET_BYTES)
    if rest:
        raise ValueError(f"{byte_count} bytes is not a whole number of test packets")
    return whole
