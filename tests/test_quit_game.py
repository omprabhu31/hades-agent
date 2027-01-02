"""quit_game gives up an escape attempt only on a fresh, settled bridge state."""
from types import SimpleNamespace

import time

import scripts.quit_game as qg
from scripts.quit_game import _run_state, paused, settled_state

_REAL_TIME, _REAL_SLEEP = time.time, time.sleep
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

    def wake(self):
        self.woken = True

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
    # Frames advance throughout; an overlay at 1001.0-1001.2 must restart the 0.6 s settle.
    clock = Clock()

    def script(t):
        obs = {**RUN, "screens": ["BoonMenu"]} if 1001.0 <= t < 1001.2 else RUN
        return (obs, t, int(t * 20))

    bridge = Bridge(clock, script)
    clock.t = 1000.5
    assert settled_state(bridge, clock.now, clock.sleep, timeout=5) == "run"
    assert clock.t >= 1001.2 + 0.6 - 1e-9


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


class FakeController:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def check_stop(self):
        pass

    def apply(self, action):
        self.log.append(("aim", tuple(action.aim)))

    def tap(self, button, hold_s=0.08):
        self.log.append(("tap", button))


def _run_main(monkeypatch, script, argv=(), profile1=False):
    """Run main() against a scripted bridge on a fake clock; return the input log."""
    clock, log = Clock(), []
    bridge = Bridge(clock, script)
    # settled_state and friends bind time.time and time.sleep as defaults at import.
    for name in ("settled_state", "paused", "next_frame"):
        f = getattr(qg, name)
        monkeypatch.setattr(f, "__defaults__", tuple(
            clock.now if d is _REAL_TIME else clock.sleep if d is _REAL_SLEEP else d
            for d in f.__defaults__))
    monkeypatch.setattr(qg.time, "monotonic", clock.now)
    monkeypatch.setattr(qg.time, "time", clock.now)
    monkeypatch.setattr(qg.time, "sleep", clock.sleep)
    monkeypatch.setattr(qg, "running_game_pids", lambda: [1])
    monkeypatch.setattr(qg, "loaded_profile1", lambda: profile1)
    monkeypatch.setattr(qg, "focus_game", lambda: (1, None))
    monkeypatch.setattr(qg, "QuartzBackend", lambda wid: None)
    monkeypatch.setattr(qg, "Controller", lambda backend: FakeController(log))
    import agent.bridge.tail as tail
    monkeypatch.setattr(tail, "LogTailBridge", lambda: bridge)
    monkeypatch.setattr(qg.sys, "argv", ["quit_game", *argv])
    return qg.main(), log, clock


def test_main_sends_nothing_when_the_log_freezes_before_escape(monkeypatch):
    # Five live House frames, then the stream stops for good (e.g. a load that logs nothing).
    def script(t):
        # main() waits 0.3 s after focusing, then settles over 0.6 s: freeze exactly then.
        f = min(int(t * 20), 1000 * 20 + 18)
        return (HOUSE, f / 20, f)

    rc, log, _ = _run_main(monkeypatch, script)
    assert rc == 1
    assert log == []


def test_main_gives_up_a_live_run_and_stops_when_frames_stop_at_escape(monkeypatch):
    pressed = {}

    def script(t):
        f = int(t * 20)
        if "escape" in pressed:
            f = min(f, pressed["escape"])
        return (RUN, f / 20, f)

    rc_log = {}

    def run():
        rc, log, clock = _run_main(monkeypatch, script)
        rc_log["rc"], rc_log["log"] = rc, log

    # Freeze the stream as Escape is tapped.
    orig = FakeController.tap

    def tap(self, button, hold_s=0.08):
        if button == "escape":
            pressed["escape"] = int(qg.time.time() * 20)
        orig(self, button, hold_s)

    monkeypatch.setattr(FakeController, "tap", tap)
    run()
    aims = [e[1] for e in rc_log["log"] if e[0] == "aim"]
    assert ("tap", "escape") in rc_log["log"]
    assert aims[:2] == [qg.PAUSE_GIVE_UP, qg.CONFIRM_OK]
    assert aims[2] == qg.MAIN_QUIT
    assert rc_log["rc"] == 1  # the fake game never exits; the script reports that


def test_main_stops_if_frames_continue_after_escape(monkeypatch):
    def script(t):
        f = int(t * 20)
        return (RUN, f / 20, f)

    rc, log, _ = _run_main(monkeypatch, script)
    assert rc == 1
    assert log == [("tap", "escape")]


def test_main_stops_if_the_state_changes_as_escape_lands(monkeypatch):
    # Settles in the House, then the last frame before the pause is a run.
    pressed = {}

    def script(t):
        f = int(t * 20)
        if "escape" in pressed:
            return (RUN, pressed["escape"] / 20, pressed["escape"])
        return (HOUSE, f / 20, f)

    orig = FakeController.tap

    def tap(self, button, hold_s=0.08):
        if button == "escape":
            pressed["escape"] = int(qg.time.time() * 20) + 1
        orig(self, button, hold_s)

    monkeypatch.setattr(FakeController, "tap", tap)
    rc, log, _ = _run_main(monkeypatch, script)
    assert rc == 1
    assert log == [("tap", "escape")]


def test_profile1_loaded_is_never_quit_through_the_menus(monkeypatch):
    # Quit saves the loaded profile; with Profile 1 active nothing is sent (review of 142).
    def script(t):
        f = int(t * 20)
        return (HOUSE, f / 20, f)

    rc, log, _ = _run_main(monkeypatch, script, profile1=True)
    assert rc == 1
    assert log == []


def test_loaded_profile1_reads_the_active_profile(tmp_path):
    path = tmp_path / "activeProfile"
    path.write_bytes(b"SGB1\x08\x00\x00\x00Profile1")
    assert qg.loaded_profile1(path)
    path.write_bytes(b"SGB1\x08\x00\x00\x00Profile2")
    assert not qg.loaded_profile1(path)
    assert not qg.loaded_profile1(tmp_path / "missing")
