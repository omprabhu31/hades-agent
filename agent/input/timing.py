"""Waits that stay accurate while a key is held.

Measured live 2026-11-28 (scripts.measure_pulses, live031): while a movement
key posted through Quartz is held down, time.sleep in the posting process
wakes late: a 0.5 ms sleep took 9-16 ms and a 4 ms sleep 70-104 ms (median
about 88), with nothing held 5.0 ms. A busy-wait stayed accurate (no stall
over 0.2 ms), and neither a latency-critical activity nor the
user-interactive QoS class removed the delay. Every wait that can run with a
key down (walk holds and pulses, taps, the combat env's frame polling)
therefore spins on the clock instead of sleeping: a late wake there keeps
the key down and carries the hero up to 100 ms further.
"""
import time

_REAL_SLEEP = time.sleep


def wait(seconds: float, sleep=None) -> None:
    """Wait `seconds` without sleeping (see the module note). `sleep` is the
    caller's own time.sleep; when a test has replaced it (or the caller's
    time module) with a fake clock, defer to that."""
    if seconds <= 0:
        return
    sleep = time.sleep if sleep is None else sleep
    if sleep is not _REAL_SLEEP:
        sleep(seconds)
        return
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        pass
