"""quit_game gives up an escape attempt only on a fresh, settled bridge state."""
from types import SimpleNamespace

from scripts.quit_game import _run_state, paused, settled_state

RUN = {"screen": "InGameUI", "inRun": True, "room": {"name": "A_Combat11"}, "hero": {"dead": False}}
HOUSE = {"screen": "InGameUI", "inRun": False, "house": {"map": "DeathArea"}}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def now(self):
        return self.t

    def sleep(self, dt):
        self.t += dt


class Bridge:
    """Serves the observation script(t) returns at the clock's time."""

    def __init__(self, clock, script):
        self.clock, self.script = clock, script

    @property
    def latest_obs(self):
        got = self.script(self.clock.t)
        if got is None:
            return None
        obs, t, frame = got
        return SimpleNamespace(data={"obs": obs}, t=t, frame=frame)


def test_run_state():
    assert _run_state(None) is None
    assert _run_state(RUN) == "run"
    assert _run_state(HOUSE) == "house"
    assert _run_state({**RUN, "screen": "PauseScreen"}) is None
    assert _run_state({**RUN, "screen": "LoadScreen", "inRun": False}) is None
    assert _run_state({**RUN, "loading": True}) is None
    assert _run_state({**RUN, "hero": {"dead": True}}) is None


def test_stale_log_is_never_acted_on():
    clock = Clock()
    bridge = Bridge(clock, lambda t: (RUN, 500.0, 7))  # left over from an earlier session
    assert settled_state(bridge, clock.now, clock.sleep, timeout=5) is None


def test_fresh_run_settles_to_give_up():
    clock = Clock()
    bridge = Bridge(clock, lambda t: (RUN, t, int(t * 20)))
    assert settled_state(bridge, clock.now, clock.sleep, timeout=5) == "run"


def test_load_then_house_waits_for_the_house():
    clock = Clock()

    def script(t):
        if t < 1003:  # loading after a death
            return ({"screen": "LoadScreen", "inRun": False, "loading": True}, t, int(t * 20))
        return (HOUSE, t, int(t * 20))

    bridge = Bridge(clock, script)
    assert settled_state(bridge, clock.now, clock.sleep, timeout=10) == "house"
    assert clock.t >= 1003


def test_flicker_resets_the_settle_time():
    clock = Clock()
    bridge = Bridge(clock, lambda t: (RUN if int(t * 10) % 4 else {**RUN, "screen": "BoonMenu"}, t, 1))
    assert settled_state(bridge, clock.now, clock.sleep, timeout=5) is None


def test_paused_when_frames_stop():
    clock = Clock()
    bridge = Bridge(clock, lambda t: (RUN, 999.0, 100))
    assert paused(bridge, 100, clock.now, clock.sleep) is True


def test_not_paused_while_frames_keep_coming():
    clock = Clock()
    bridge = Bridge(clock, lambda t: (RUN, t, int(t * 20)))
    assert paused(bridge, 0, clock.now, clock.sleep) is False


def test_overlay_blocks_the_escape():
    assert _run_state({**RUN, "screens": ["BoonMenu"]}) is None
    assert _run_state({**HOUSE, "screens": ["MetaUpgrade"]}) is None


def test_frozen_frame_never_settles():
    # One cached frame, 0.1 s old when first read (e.g. the game already paused).
    clock = Clock()
    bridge = Bridge(clock, lambda t: (RUN, 999.9, 42))
    assert settled_state(bridge, clock.now, clock.sleep, timeout=5) is None
