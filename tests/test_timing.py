"""agent.input.timing.wait: a spin that stays accurate while a key is held."""
import time

from agent.input import timing


def test_wait_spins_for_at_least_the_time_asked():
    t = time.perf_counter()
    timing.wait(0.003)
    elapsed = time.perf_counter() - t
    assert 0.003 <= elapsed < 0.05


def test_wait_ignores_non_positive_times():
    t = time.perf_counter()
    timing.wait(0)
    timing.wait(-1)
    assert time.perf_counter() - t < 0.01


def test_wait_defers_to_a_fake_sleep():
    calls = []
    timing.wait(0.5, sleep=calls.append)
    assert calls == [0.5]


def test_wait_defers_to_a_patched_time_sleep(monkeypatch):
    calls = []
    monkeypatch.setattr(timing.time, "sleep", calls.append)
    timing.wait(0.25)
    assert calls == [0.25]
