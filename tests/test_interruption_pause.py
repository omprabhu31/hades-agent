import json
import signal
from types import SimpleNamespace

import pytest

from agent import runs
from agent.input import Action, Bounds, Controller, FakeBackend, InputStopped
from agent.input.controller import DEFAULT_BINDINGS, InputOverride
from agent.input.quartz import FocusUnavailable, GameWindowNotFound
from agent.learn import live
from agent.macro.house import DUSTER, SPEARPOINT
from scripts import compare_cycles, eval_policy, run_agent, train_ppo


class Clock:
    now = 0.0

    def monotonic(self):
        return self.now

    time = monotonic

    def sleep(self, seconds):
        self.now += seconds


class SpeedBridge:
    latest_obs = SimpleNamespace(t=0.0, frame=0, data={"obs": {"hero": {}, "screen": "InGameUI"}})

    def __init__(self, slow_timeout=False, restore_timeout=False):
        self.speeds = []
        self.slow_timeout = slow_timeout
        self.restore_timeout = restore_timeout

    def command(self, name, *, value, timeout, check_stop):
        assert name == "speed"
        assert timeout > 0
        check_stop()
        self.speeds.append(value)
        if (self.slow_timeout and value == run_agent.PAUSE_SPEED) or (self.restore_timeout and value != run_agent.PAUSE_SPEED):
            raise TimeoutError("no ack for speed")


@pytest.fixture
def rig(monkeypatch, tmp_path):
    backend = FakeBackend(Bounds(0, 0, 200, 200))
    stop = tmp_path / "STOP"
    controller = Controller(backend, stop_file=stop)
    args = SimpleNamespace(speed=1.0, resume_idle_s=0.3, max_pause_minutes=0.02, use_special=False)
    clock = Clock()
    events = []
    cleanup = {}
    monkeypatch.setattr(run_agent, "time", clock)
    monkeypatch.setattr("agent.macro.house.time", clock)  # the wait after a press at a House door
    monkeypatch.setattr("agent.input.controller.time", clock)
    monkeypatch.setattr(run_agent, "hid_idle_seconds", clock.monotonic)
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [1])
    monkeypatch.setattr(run_agent, "FOCUS_SETTLE_S", 0.0)  # has its own test
    monkeypatch.setattr(run_agent, "open_system_prompt", lambda: None)  # not the prompts of this Mac

    def refocus(check_stop):
        check_stop()
        events.append("refocus")
        return {}

    def make(bridge):
        watchdog = SimpleNamespace(reset=lambda: events.append("watchdog reset"))
        return run_agent.InterruptionPause(args, controller, bridge, refocus, watchdog,
                                           lambda event, **_: events.append(event), cleanup)

    return SimpleNamespace(backend=backend, stop=stop, controller=controller, args=args, clock=clock,
                           events=events, cleanup=cleanup, make=make)


def assert_resynced(events):
    """Every bound input is sent up last; only movement keys are pressed."""
    last = {event[1]: event[0] for event in events}
    assert last == {binding: "mouse_up" if isinstance(binding, str) else "key_up"
                    for binding in DEFAULT_BINDINGS.values()}
    assert {event[1] for event in events if event[0].endswith("down")} == {0x0D, 0x00, 0x01, 0x02}


def test_resume_frees_a_key_whose_release_the_game_missed(rig):
    """live083, B_Combat04: "down" stayed held in the game after a pause."""
    backend = rig.backend
    in_game = set()
    deaf = False

    def key(code, pressed):
        if not deaf:
            (in_game.add if pressed else in_game.discard)(code)

    backend.key = key
    with rig.controller as c:
        c.apply(Action("down"))
        deaf = True
        c.apply(Action())
        deaf = False
        assert in_game == {0x01}
        rig.make(SpeedBridge()).wait(InputOverride("cursor"))
        assert in_game == set()


def test_resync_sends_nothing_without_focus_and_the_pause_retries(rig, monkeypatch):
    backend, bounds, calls = rig.backend, rig.backend.window_bounds, []

    def window_bounds():
        calls.append(len(backend.events))
        if len(calls) == 1:
            raise InputOverride("Hades is no longer the foreground application.")
        return bounds()

    monkeypatch.setattr(backend, "window_bounds", window_bounds)
    rig.make(SpeedBridge()).wait(InputOverride("foreground"))
    assert calls[:2] == [0, 0]
    assert rig.events.count("refocus") == 2
    assert_resynced(backend.events)


def test_focus_lost_during_the_resync_leaves_nothing_held(rig, monkeypatch):
    backend, bounds, calls = rig.backend, rig.backend.window_bounds, []

    def window_bounds():
        calls.append(None)
        if len(calls) == 4:
            raise InputOverride("Hades is no longer the foreground application.")
        return bounds()

    monkeypatch.setattr(backend, "window_bounds", window_bounds)
    with pytest.raises(InputOverride):
        rig.controller.resync(hold_s=0)
    downs = [code for kind, code in backend.events if kind == "key_down"]
    assert len(downs) == 2
    assert sorted(code for kind, code in backend.events if kind == "key_up") == sorted(downs)


@pytest.mark.parametrize("menu", [{"screens": ["Dialog"]}, {"boonMenu": {}}, {"screen": "PauseScreen"}, None],
                         ids=["dialogue", "boons", "paused", "unknown"])
def test_no_movement_press_with_a_menu_open_or_unknown(rig, menu):
    """A movement press in a menu turns the game's mouse mode off."""
    bridge = SpeedBridge()
    bridge.latest_obs = None if menu is None else SimpleNamespace(
        t=0.0, frame=0, data={"obs": {"hero": {}, "screen": "InGameUI", **menu}})
    rig.make(bridge).wait(InputOverride("foreground"))
    assert {event[0] for event in rig.backend.events} == {"key_up", "mouse_up"}


def test_no_mouse_release_outside_the_game_window(rig):
    rig.backend.cursor = (500, 500)
    rig.controller.resync(hold_s=0)
    assert {event[0] for event in rig.backend.events} == {"key_down", "key_up"}


def test_keys_wait_for_focus_to_settle_after_the_refocus(rig, monkeypatch):
    monkeypatch.setattr(run_agent, "FOCUS_SETTLE_S", 0.2)
    times = []
    key = rig.backend.key
    monkeypatch.setattr(rig.backend, "key", lambda *a: (times.append(rig.clock.now), key(*a)))
    rig.make(SpeedBridge()).wait(InputOverride("foreground"))
    assert times[0] >= rig.args.resume_idle_s + 0.2


def stall_rig(rig, back_at=0.0):
    """A stalled stream, 20 s of quiet asked for, new frames from `back_at` on."""
    rig.args.resume_idle_s, rig.args.max_pause_minutes = 20.0, 1.0
    bridge = SpeedBridge()
    old = SimpleNamespace(t=-2.0, frame=7, data=SpeedBridge.latest_obs.data)
    type(bridge).latest_obs = property(lambda self: old if rig.clock.now < back_at else SimpleNamespace(
        t=rig.clock.now, frame=8, data=old.data))
    return rig.make(bridge)


@pytest.fixture
def restore_bridge():
    obs = SpeedBridge.latest_obs
    yield
    SpeedBridge.latest_obs = obs


@pytest.mark.parametrize("back_at, longest", [(0.0, 3.0), (5.0, 7.0)], ids=["at once", "after 5 s"])
def test_a_stall_nobody_caused_ends_soon_after_the_stream_is_back(rig, restore_bridge, back_at, longest):
    """live114, B_Combat03: 23 s in lava at a tenth of the speed cost 31 health."""
    paused = stall_rig(rig, back_at).wait(run_agent.ObservationStalled(7, 2.0))
    assert max(back_at, run_agent.STALL_QUIET_S) <= paused < longest


@pytest.mark.parametrize("sign", ["cursor", "covered"])
def test_a_stall_with_someone_at_the_mac_waits_the_full_time(rig, restore_bridge, monkeypatch, sign):
    pause = stall_rig(rig)
    rig.controller.reset_cursor()
    if sign == "cursor":
        rig.backend.cursor = (10, 10)
    else:
        bounds = rig.backend.window_bounds

        def window_bounds():
            if rig.clock.now < 0.5:
                raise InputOverride("The Hades window is no longer visible.")
            return bounds()

        monkeypatch.setattr(rig.backend, "window_bounds", window_bounds)
    assert pause.wait(run_agent.ObservationStalled(7, 2.0)) >= 20.0


@pytest.mark.parametrize("last_key", [0.1, 0.6, 4.0], ids=["a tap at once", "one tap", "typing"])
def test_a_key_pressed_during_a_stall_counts_as_someone_at_the_mac(rig, restore_bridge, monkeypatch, last_key):
    def idle():
        return rig.clock.now if rig.clock.now < min(last_key, 0.5) else max(0.0, rig.clock.now - last_key)

    monkeypatch.setattr(run_agent, "hid_idle_seconds", idle)
    assert stall_rig(rig).wait(run_agent.ObservationStalled(7, 2.0)) >= 20.0


def test_a_key_pressed_while_the_focus_settles_after_a_stall(rig, restore_bridge, monkeypatch):
    monkeypatch.setattr(run_agent, "FOCUS_SETTLE_S", 0.5)
    monkeypatch.setattr(run_agent, "hid_idle_seconds",
                        lambda: rig.clock.now if rig.clock.now < 1.2 else rig.clock.now - 1.2)
    assert stall_rig(rig).wait(run_agent.ObservationStalled(7, 2.0)) >= 20.0


def test_hades_kept_from_the_front_after_a_stall_waits_the_full_time(rig, restore_bridge):
    pause = stall_rig(rig)
    refocus, tries = pause.refocus, []

    def once_unavailable(check_stop):
        tries.append(rig.clock.now)
        if len(tries) == 1:
            raise FocusUnavailable("another application is in front")
        return refocus(check_stop)

    pause.refocus = once_unavailable
    assert pause.wait(run_agent.ObservationStalled(7, 2.0)) >= 20.0
    assert len(tries) == 2


def test_other_interruptions_still_wait_the_full_time(rig, restore_bridge):
    assert stall_rig(rig).wait(InputOverride("cursor")) >= 20.0


def test_drift_releases_input_without_sending_more_until_resume(rig, monkeypatch):
    bridge = SpeedBridge(slow_timeout=True)
    pause = rig.make(bridge)
    backend = rig.backend
    with rig.controller as c:
        c.apply(Action("up"))
        backend.cursor = (10, 10)
        with pytest.raises(InputOverride) as override:
            c.apply(Action("right"))
        expected = [("key_down", 0x0D), ("key_up", 0x0D)]
        assert backend.events == expected

        def idle():
            assert backend.events == expected
            return rig.clock.now

        monkeypatch.setattr(run_agent, "hid_idle_seconds", idle)
        assert pause.wait(override.value) >= 0.3
        assert_resynced(backend.events[len(expected):])
        c.apply(Action("right"))
        assert backend.events[-1] == ("key_down", 0x02)

    assert bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]
    assert rig.events == ["interrupted", "pause_speed_unacknowledged", "refocus", "input_resync",
                          "watchdog reset", "resumed"]


def test_stop_file_during_pause(rig, monkeypatch):
    bridge = SpeedBridge()

    def idle():
        rig.stop.touch()
        return 0.0

    monkeypatch.setattr(run_agent, "hid_idle_seconds", idle)
    with pytest.raises(InputStopped, match="Stop file"):
        rig.make(bridge).wait(InputOverride("foreground"))
    assert bridge.speeds == [run_agent.PAUSE_SPEED]
    assert rig.backend.events == []
    assert rig.events == ["interrupted", "pause_stopped"]


def test_pause_cap_is_cumulative(rig, monkeypatch):
    bridge = SpeedBridge()
    pause = rig.make(bridge)
    pause.wait(InputOverride("foreground"))
    monkeypatch.setattr(run_agent, "hid_idle_seconds", lambda: 0.0)
    with pytest.raises(run_agent.PauseStopped, match="time limit"):
        pause.wait(InputOverride("foreground"))
    assert pause.total_s == pytest.approx(rig.args.max_pause_minutes * 60)
    assert bridge.speeds == [run_agent.PAUSE_SPEED, 1.0, run_agent.PAUSE_SPEED]
    assert_resynced(rig.backend.events)


def test_sigint_during_pause(rig, monkeypatch):
    bridge = SpeedBridge()

    def idle():
        signal.raise_signal(signal.SIGINT)

    monkeypatch.setattr(run_agent, "hid_idle_seconds", idle)
    with rig.controller, pytest.raises(KeyboardInterrupt, match="SIGINT"):
        rig.make(bridge).wait(InputOverride("foreground"))
    assert bridge.speeds == [run_agent.PAUSE_SPEED]
    assert rig.backend.events == []
    assert rig.events[-1] == "pause_stopped"


def test_quartz_focus_loss_is_an_override():
    from agent.input.quartz import QuartzBackend

    backend = QuartzBackend.__new__(QuartzBackend)
    backend._workspace = SimpleNamespace(frontmostApplication=lambda: None)
    with pytest.raises(InputOverride, match="foreground"):
        backend.window_bounds()


def quartz_with_windows(monkeypatch, windows):
    """A backend with Hades (process 7) in front and `windows` on the screen."""
    from agent.input import quartz

    game = {"kCGWindowOwnerPID": 7, "kCGWindowIsOnscreen": True, "kCGWindowOwnerName": "Hades",
            "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 10, "Height": 10}}
    monkeypatch.setattr("Quartz.CGWindowListCopyWindowInfo", lambda options, window: windows + [game])
    clock = Clock()
    monkeypatch.setattr(quartz, "time", clock)
    backend = quartz.QuartzBackend.__new__(quartz.QuartzBackend)
    backend._workspace = SimpleNamespace(
        frontmostApplication=lambda: SimpleNamespace(processIdentifier=lambda: 7))
    backend._pid, backend._prompt_checked = 7, float("-inf")
    backend._window_info = lambda: game
    return backend, clock


def test_a_system_prompt_is_an_override_though_hades_is_in_front(monkeypatch):
    """live140: "Allow accessory to connect?" took every key for a minute."""
    windows = []
    backend, clock = quartz_with_windows(monkeypatch, windows)
    backend.window_bounds()
    windows.append({"kCGWindowOwnerName": "UserNotificationCenter", "kCGWindowLayer": 8})
    clock.now += 0.11
    for _ in range(2):  # an open prompt is never remembered as a clear look
        with pytest.raises(InputOverride, match="macOS prompt"):
            backend.window_bounds()
    windows.clear()
    backend.window_bounds()


@pytest.mark.parametrize("window", [
    {"kCGWindowOwnerName": "Notification Centre", "kCGWindowLayer": 23},
    {"kCGWindowOwnerName": "Plip Overlay", "kCGWindowLayer": 3},
    {"kCGWindowOwnerName": "UserNotificationCenter", "kCGWindowLayer": 8, "kCGWindowAlpha": 0.0},
])
def test_windows_that_take_no_keys_do_not_pause_the_run(monkeypatch, window):
    backend, _ = quartz_with_windows(monkeypatch, [window])
    backend.window_bounds()


def test_the_focus_is_not_pulled_from_under_a_prompt(monkeypatch):
    """The watchdog's refocus and the menu tools go through focus_game."""
    from agent.input import quartz

    quartz_with_windows(monkeypatch, [{"kCGWindowOwnerName": "UserNotificationCenter", "kCGWindowLayer": 8}])
    activated = []
    app = SimpleNamespace(activateWithOptions_=activated.append)
    monkeypatch.setattr("AppKit.NSRunningApplication", SimpleNamespace(
        runningApplicationWithProcessIdentifier_=lambda pid: app))
    monkeypatch.setattr("AppKit.NSWorkspace", SimpleNamespace(sharedWorkspace=lambda: SimpleNamespace(
        frontmostApplication=lambda: SimpleNamespace(processIdentifier=lambda: 7))))
    monkeypatch.setattr(quartz, "_find_game_window", lambda on_screen_only=True: {"kCGWindowOwnerPID": 7})
    with pytest.raises(InputOverride, match="macOS prompt"):
        quartz.focus_game(force=True)
    assert activated == []


def test_the_pause_lasts_until_the_prompt_is_answered(rig, monkeypatch):
    monkeypatch.setattr(run_agent, "open_system_prompt",
                        lambda: "UserNotificationCenter" if rig.clock.now < 0.9 else None)
    refocused = []
    pause = rig.make(SpeedBridge())
    refocus = pause.refocus
    pause.refocus = lambda check: refocused.append(rig.clock.now) or refocus(check)
    with rig.controller:
        assert pause.wait(InputOverride("prompt")) >= 0.9
    assert len(refocused) == 1 and refocused[0] >= 0.9
    assert rig.events.count("system_prompt") == 1
    assert_resynced(rig.backend.events)


def test_a_prompt_that_opens_during_the_refocus_sends_no_keys(rig, monkeypatch):
    prompt = []
    monkeypatch.setattr(run_agent, "open_system_prompt", lambda: prompt[0] if prompt else None)
    pause = rig.make(SpeedBridge())
    refocus, tries = pause.refocus, []

    def refocus_and_prompt(check):
        tries.append(rig.clock.now)
        if len(tries) == 1:
            prompt.append("UserNotificationCenter")
        elif prompt:
            pytest.fail("refocused under a prompt")
        return refocus(check)

    pause.refocus = refocus_and_prompt
    sleep = rig.clock.sleep

    def sleep_and_answer(seconds):
        sleep(seconds)
        if prompt and rig.clock.now > tries[0] + 0.3:
            assert rig.backend.events == []
            prompt.clear()

    rig.clock.sleep = sleep_and_answer
    with rig.controller:
        pause.wait(InputOverride("cursor"))
    assert len(tries) == 2
    assert_resynced(rig.backend.events)


def test_a_press_takes_a_fresh_look_and_a_release_none(monkeypatch):
    windows, posted = [], []
    backend, _ = quartz_with_windows(monkeypatch, windows)
    backend._q = SimpleNamespace(CGEventCreateKeyboardEvent=lambda source, code, pressed: (code, pressed))
    backend._post = posted.append
    backend.window_bounds()  # a clear look, remembered for 0.1 s
    windows.append({"kCGWindowOwnerName": "UserNotificationCenter", "kCGWindowLayer": 8})
    with pytest.raises(InputOverride, match="macOS prompt"):
        backend.key(0x31, True)
    with pytest.raises(InputOverride, match="macOS prompt"):
        backend.mouse_button("left", True, (5, 5))
    backend.key(0x31, False)
    assert posted == [(0x31, False)]


def test_missing_restore_ack_stops_before_resuming(rig):
    bridge = SpeedBridge(restore_timeout=True)
    with pytest.raises(run_agent.PauseStopped, match="restored game speed"):
        rig.make(bridge).wait(InputOverride("foreground"))
    assert bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]
    assert_resynced(rig.backend.events)
    assert rig.cleanup["pause_speed_pending"]
    assert rig.events[-1] == "pause_stopped"


@pytest.mark.parametrize(("ends_during_pause", "window_loss", "stop_during_pause"), [
    (False, False, False),
    (True, False, False),
    (False, True, False),
    (False, True, True),
], ids=["mouse-resume", "fight-ended", "window-resume", "window-stop"])
def test_combat_resumes_same_record_and_skips_training_callback(
        rig, monkeypatch, tmp_path, ends_during_pause, window_loss, stop_during_pause):
    class Bridge(SpeedBridge):
        latest_obs = SimpleNamespace(frame=1, data={}, t=0.0)

        def policy_obs(self):
            combat = not records and not (ends_during_pause and self.speeds == [run_agent.PAUSE_SPEED, 1.0])
            return {"room": {"name": "A_Combat01", "depth": 1, "combat": combat}}

    class Env:
        metrics_message = Bridge.latest_obs

        def metrics_enemy_progress(self):
            return None

        def reset(self, *, seed):
            seeds.append(seed)
            return object(), {"raw_obs": {}}

    class Recorder:
        dir = tmp_path

        def start_episode(self, index):
            started.append(index)

        def end_episode(self, record):
            records.append(record)

        def __getattr__(self, name):
            return lambda *args: None

    started, records, seeds, updates, focus_attempts = [], [], [], [], []
    bridge = Bridge()
    controller = rig.controller
    backend = rig.backend
    hidden = False
    retargeted = []
    backend.retarget = retargeted.append

    def window_bounds():
        if hidden:
            raise GameWindowNotFound("The Hades window is no longer visible.")
        return backend.bounds

    def focus_game(*, force=False, check_stop=None):
        nonlocal hidden
        if not force:
            return 1, backend.bounds
        check_stop()
        focus_attempts.append(rig.clock.now)
        if hidden and len(focus_attempts) == 1:
            assert backend.events == [("key_down", 0x0D), ("key_up", 0x0D)]
            if stop_during_pause:
                rig.stop.touch()
            raise GameWindowNotFound("window still hidden")
        hidden = False
        return 2, backend.bounds

    monkeypatch.setattr(backend, "window_bounds", window_bounds)
    monkeypatch.setattr(run_agent, "Controller", lambda backend: controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", focus_game)
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [1] if not records else [])
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: Env())
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, fishing_until=0.0, pause_shop_budget=lambda _: None))
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    vars(rig.args).update(max_minutes=1, max_episodes=0, rooms=1, seed=0)

    def episode_fn(env, obs, initial, after_step):
        nonlocal hidden
        initial["sword_arm"] = "weave"
        if len(seeds) == 1:
            controller.apply(Action("up"))
            if window_loss:
                hidden = True
            else:
                backend.cursor = (10, 10)
            controller.apply(Action("right"))
        controller.apply(Action("right"))
        return {"outcome": "cleared", "raw_obs": {}}, 2.0, 1

    def run():
        return run_agent._loop(rig.args, bridge, Recorder(), None, episode_fn, lambda *a: updates.append(a))

    if stop_during_pause:
        with pytest.raises(InputStopped, match="Stop file present"):
            run()
        assert focus_attempts == [rig.clock.now]
        assert retargeted == []
        assert backend.events == [("key_down", 0x0D), ("key_up", 0x0D)]
    else:
        assert run() == 0
        assert len(focus_attempts) == (2 if window_loss else 1)
        assert retargeted == [2]
    assert seeds == ([1] if ends_during_pause or stop_during_pause else [1, 1])
    assert started == [1]
    assert len(records) == 1
    assert records[0]["outcome"] == ("interrupted" if ends_during_pause or stop_during_pause else "cleared")
    assert records[0]["interrupted"] is True
    assert records[0]["sword_arm"] == "weave"  # also without a final info (handoff 218)
    assert records[0]["paused_seconds"] >= 0.3
    assert records[0]["return"] is None
    assert updates == []
    assert bridge.speeds == ([run_agent.PAUSE_SPEED] if stop_during_pause else [run_agent.PAUSE_SPEED, 1.0])


@pytest.mark.parametrize("entrypoint", [eval_policy, train_ppo])
def test_learned_entrypoints_forward_pause_flags(entrypoint, monkeypatch):
    monkeypatch.setattr(entrypoint, "resolve_device", lambda _: "cpu")
    monkeypatch.setattr(entrypoint, "checkpoint_reference", lambda _: {})
    monkeypatch.setattr(entrypoint, "seed_training", lambda _: None)
    policy = SimpleNamespace(config=run_agent.HeuristicConfig())
    monkeypatch.setattr(entrypoint, "load_checkpoint", lambda *_: (policy, None))
    if entrypoint is train_ppo:
        monkeypatch.setattr(entrypoint, "PPOTrainer", lambda *_, **__: None)
    monkeypatch.setattr(live, "running_game_pids", lambda: [1])
    monkeypatch.setattr(live, "require_training_slot", lambda _: None)
    monkeypatch.setattr(live.shutil, "copytree", lambda *_: None)
    forwarded = []
    monkeypatch.setattr(run_agent, "main", lambda argv, **_: forwarded.extend(argv) or 0)

    assert entrypoint.main(["test.pt", "--resume-idle-s", "7", "--max-pause-minutes", "2"]) == 0
    assert forwarded[forwarded.index("--resume-idle-s") + 1] == "7.0"
    assert forwarded[forwarded.index("--max-pause-minutes") + 1] == "2.0"


def test_game_quits_while_waiting_for_idle(rig, monkeypatch):
    bridge = SpeedBridge()
    pause = rig.make(bridge)
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [1] if rig.clock.now < 0.15 else [])
    with pytest.raises(run_agent.PauseStopped, match="Hades exited"):
        pause.wait(InputOverride("foreground"))
    assert pause.total_s <= 0.3 + 1e-9
    assert bridge.speeds == [run_agent.PAUSE_SPEED]
    assert rig.events == ["interrupted", "pause_stopped"]


@pytest.mark.parametrize("error", [run_agent.PauseStopped("cap"), InputStopped("STOP"), KeyboardInterrupt()])
def test_terminal_refocus_error_propagates_without_retry(rig, error):
    pause = rig.make(SpeedBridge())

    def refocus(check):
        raise error

    pause.refocus = refocus
    with pytest.raises(type(error)) as actual:
        pause.wait(InputOverride("foreground"))
    assert actual.value is error
    assert pause.total_s == pytest.approx(0.3)


@pytest.mark.parametrize("activity_during_focus", [False, True])
def test_hid_activity_during_or_just_after_refocus_delays_resume(rig, monkeypatch, activity_during_focus):
    bridge = SpeedBridge()
    pause = rig.make(bridge)
    last_activity = 0.0
    attempts = []
    monkeypatch.setattr(run_agent, "hid_idle_seconds", lambda: rig.clock.now - last_activity)

    def refocus(check):
        nonlocal last_activity
        check()
        attempts.append(rig.clock.now)
        assert bridge.speeds == [run_agent.PAUSE_SPEED]
        if len(attempts) == 1:
            last_activity = rig.clock.now
            if activity_during_focus:
                check()
                pytest.fail("refocus must be interrupted when HID idleness drops")
        return {}

    pause.refocus = refocus
    pause.wait(InputOverride("foreground"))
    assert len(attempts) == 2
    assert attempts[1] - attempts[0] >= rig.args.resume_idle_s
    assert bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]


def test_focus_unavailable_can_be_retried(rig):
    pause = rig.make(SpeedBridge())
    refocus = pause.refocus

    def temporarily_unavailable(check):
        pause.refocus = refocus
        raise FocusUnavailable("another app still has focus")

    pause.refocus = temporarily_unavailable
    assert pause.wait(InputOverride("foreground")) == pytest.approx(0.5)  # with the resync's hold
    assert rig.events == ["interrupted", "refocus", "input_resync",
                          "watchdog reset", "resumed"]


def test_run_recorder_and_cycle_summary_exclude_interrupted_and_input_lost(monkeypatch, tmp_path):
    monkeypatch.setattr(runs, "RUNS", tmp_path)
    monkeypatch.setattr(runs, "GAME_RES", tmp_path / "game")
    recorder = runs.RunRecorder("summary", {}, {}, 0, None, clips=False)
    sample = {"room": "A_Combat01", "depth": 1, "return": 2, "damage_taken": 3,
              "damage_dealt": 8, "kills": 2, "game_seconds": 9, "_speed": 1.0}
    recorder.end_episode({**sample, "outcome": "cleared"})
    recorder.end_episode({**sample, "outcome": "dead", "depth": 2})
    recorder.end_episode({**sample, "outcome": "cleared", "interrupted": True, "return": 99,
                          "damage_taken": 99, "damage_dealt": 99, "kills": 99, "game_seconds": 99})
    recorder.end_episode({"room": "A_Combat01", "outcome": "interrupted", "_speed": 1.0})
    recorder.end_episode({**sample, "outcome": "dead", "depth": 8, "input_lost": True})
    summary = json.loads((recorder.dir / "summary.json").read_text())
    assert summary["episodes"] == 5
    assert summary["interrupted"] == 2
    assert summary["input_lost"] == 1
    assert summary["cleared"] == summary["deaths"] == 1
    assert summary["clear_rate"] == 0.5
    for key in ("return", "damage_taken", "damage_dealt", "kills", "game_seconds"):
        assert summary[f"mean_{key}"] == sample[key]

    cycle = compare_cycles.summarise(recorder.episodes)
    assert cycle["episodes"] == 5
    assert cycle["interrupted"] == cycle["combat_rooms"] == 2
    assert cycle["clear_rate"] == 0.5
    assert cycle["death_depths"] == [2]
    assert cycle["damage_dealt_per_room"] == 8
    assert cycle["kills_per_room"] == 2
    interrupted_only = compare_cycles.summarise([recorder.episodes[3]])
    assert interrupted_only["interrupted"] == 1
    assert interrupted_only["clear_rate"] is None


def test_macro_replans_from_new_screen_after_pause(rig, monkeypatch, tmp_path):
    class Bridge(SpeedBridge):
        latest_obs = SimpleNamespace(frame=1, data={}, t=0.0)

        def policy_obs(self):
            screens = ["Dialog"] if not self.speeds else ["Store"]
            return {"room": {"name": "A_Combat01", "depth": 1, "combat": False}, "screens": screens}

    bridge = Bridge()
    actions = []
    backend = rig.backend
    backend.retarget = lambda wid: None

    def click_dialog(*_):
        actions.append("dialog")
        backend.cursor = (10, 10)
        rig.controller.apply(Action(aim=(0.9, 0.9)))

    def close_shop():
        actions.append("shop")
        assert bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]
        rig.controller.tap("escape", hold_s=0)

    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if actions == ["dialog", "shop"] else [1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, fishing_until=0.0, pause_shop_budget=lambda _: None, click_ui=click_dialog, close_screen=close_shop))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, start_visit=lambda _: None)
    vars(rig.args).update(max_minutes=1, max_episodes=0, rooms=1, seed=0)

    assert run_agent._loop(rig.args, bridge, rec, None, None, None) == 0
    assert actions == ["dialog", "shop"]
    # A dialogue is open, so the resume sends releases only.
    assert {event[0] for event in backend.events[:-2]} == {"key_up", "mouse_up"}
    assert backend.events[-2:] == [("key_down", 0x35), ("key_up", 0x35)]
    events = [json.loads(line) for line in (tmp_path / "inputs.jsonl").read_text().splitlines()]
    assert [event["event"] for event in events] == ["interrupted", "input_resync", "resumed"]
    assert all(event["room"] == "A_Combat01" for event in events)


def test_house_dialogue_is_clicked_although_the_hero_counts_as_dead(rig, monkeypatch, tmp_path):
    # live082: buying the Fated List started a narrator line in the bedroom.
    class Bridge(SpeedBridge):
        latest_obs = SimpleNamespace(frame=1, data={}, t=0.0)

        def policy_obs(self):
            return {"room": {"name": "DeathAreaBedroom", "house": True, "combat": False}, "hero": {"dead": True},
                    "house": {"map": "DeathAreaBedroom", "exits": []}, "screens": ["Dialog"], "screen": "InGameUI"}

    clicks = []
    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if clicks else [1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, reset_boon_rerolls=lambda: None,
        fishing_until=0.0, pause_shop_budget=lambda _: None, click_ui=lambda *at: clicks.append(at)))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, start_visit=lambda _: None,
                          end_visit=lambda: None)
    vars(rig.args).update(max_minutes=1, max_episodes=0, rooms=1, runs=1, seed=0)

    assert run_agent._loop(rig.args, Bridge(), rec, None, None, None) == 0
    assert clicks == [(1150, 850)]


def test_a_hud_hidden_for_good_does_not_hold_the_hero_in_the_bedroom(rig, monkeypatch, tmp_path):
    # live096: the HUD never came back after a bedroom dialogue; 240 s later the batch ended.
    class Bridge(SpeedBridge):
        @property
        def latest_obs(self):
            return SimpleNamespace(frame=int(run_agent.time.time() * 20), data={}, t=run_agent.time.time())

        def policy_obs(self):
            # A pause menu after the third step: the count has to start again.
            paused = len(wakes) == 3 and len(pauses) < 5
            if paused:
                pauses.append(1)
            return {"room": {"name": "DeathAreaBedroom", "house": True, "combat": False}, "hero": {"dead": True},
                    "house": {"map": "DeathAreaBedroom", "exits": [
                        {"kind": "room", "to": "RoomPreRun", "x": 5977.6, "y": 4123.9}]},
                    "screens": [], "screen": "PauseScreen" if paused else "InGameUI", "hud": False}

    wakes, walks, presses, logged, pauses = [], [], [], [], []
    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if presses else [1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "spend_darkness", lambda *args, **kwargs: [])
    monkeypatch.setattr(run_agent, "_house_log",
                        lambda *args, **kwargs: logged.append(kwargs["hud"]) if "hud" in kwargs else None)
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, reset_boon_rerolls=lambda: None,
        fishing_until=0.0, pause_shop_budget=lambda _: None, wake_hud=wakes.append,
        hero_xy=lambda: (6033.0, 5010.0), interact=lambda: presses.append(1),
        walk_with_detours=lambda x, y, **kwargs: walks.append((x, y)) or True))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, start_visit=lambda _: None,
                          end_visit=lambda: None)
    vars(rig.args).update(max_minutes=2, max_episodes=0, rooms=1, runs=1, seed=0)

    assert run_agent._loop(rig.args, Bridge(), rec, None, None, None) == 0
    assert wakes == ["down", "up", "down"] + ["down", "up", "down", "up", "down", "up", "down"]
    assert logged == ["stays hidden"]
    assert walks[-1] == (5977.6, 4123.9) and presses


@pytest.mark.parametrize("opens_on, loading, stalls", [
    (1, 0, False), (5, 0, False), (5, 1, False), (None, 0, False), (None, 0, True)])
def test_no_press_when_the_door_opened_during_the_walk(rig, monkeypatch, tmp_path, opens_on, loading, stalls):
    # live096 and live103: the bedroom loaded while he still walked to its door
    # in the hall; the press then landed on the bed and started a flashback.
    # Walks 1 to 4 are corridor points, walk 5 is the door itself.
    class Bridge(SpeedBridge):
        @property
        def latest_obs(self):
            return SimpleNamespace(frame=int(run_agent.time.time() * 20), data={}, t=run_agent.time.time())

        def policy_obs(self):
            if place[0] == "DeathAreaBedroom" and len(frames) < loading:
                frames.append(1)  # the mod sends no House while the next room loads
                return {"screen": "LoadScreen", "screens": [], "inRun": False}
            return {"room": {"name": place[0], "house": True, "combat": False}, "hero": {"dead": True},
                    "house": {"map": place[0], "exits": [
                        {"kind": "room", "to": "DeathAreaBedroom", "x": 6203.9, "y": 4741.2},
                        {"kind": "room", "to": "RoomPreRun", "x": 5977.6, "y": 4123.9}]},
                    "screens": [], "screen": "InGameUI", "hud": True}

    place, walks, presses, frames = ["DeathArea"], [], [], []

    def walk(x, y, **kwargs):
        walks.append((x, y))
        if len(walks) == opens_on:
            place[0] = "DeathAreaBedroom"
        return not (stalls and len(walks) == 5)  # the first walk to the door gets stuck

    def press():
        presses.append((place[0], walks[-1]))
        place[0] = "DeathAreaBedroom"

    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids",
                        lambda: [] if walks and walks[-1] == (5977.6, 4123.9) else [1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "spend_darkness", lambda *args, **kwargs: [])
    monkeypatch.setattr(run_agent, "HallCompany", lambda: SimpleNamespace(
        visit=lambda macro, bridge, visits, **kwargs: visits.record("company", True)))
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *args: {"status": "no_affordable_order"})
    monkeypatch.setattr(run_agent, "_house_log", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, reset_boon_rerolls=lambda: None,
        fishing_until=0.0, pause_shop_budget=lambda _: None, hero_xy=lambda: (1915.0, 5293.0),
        interact=press, walk_with_detours=walk))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, start_visit=lambda _: None,
                          end_visit=lambda: None)
    vars(rig.args).update(max_minutes=2, max_episodes=0, rooms=1, runs=1, seed=0)

    assert run_agent._loop(rig.args, Bridge(), rec, None, None, None) == 0
    bedroom_door = (6203.9, 4741.2)
    assert [at for at in presses if at[1] != (5977.6, 4123.9)] == (
        [("DeathArea", bedroom_door)] if opens_on is None else [])
    assert walks.count(bedroom_door) == (0 if opens_on == 1 else 2 if stalls else 1)
    assert walks[-1] == (5977.6, 4123.9)  # and on to the courtyard


@pytest.mark.parametrize("owned, then", [
    (["MaxHealthKeepsakeTrait"], "NPC_Achilles_01"),
    (["MaxHealthKeepsakeTrait", SPEARPOINT], "NPC_Dusa_01"),
    (["MaxHealthKeepsakeTrait", SPEARPOINT, DUSTER], None),
    (None, None)])
def test_he_talks_to_achilles_then_dusa_until_he_owns_their_keepsakes(rig, monkeypatch, tmp_path, owned, then):
    class Bridge(SpeedBridge):
        @property
        def latest_obs(self):
            return SimpleNamespace(frame=int(run_agent.time.time() * 20), data={}, t=run_agent.time.time())

        def policy_obs(self):
            # The next hall visit follows at once; the attempt in between is left out.
            to = {"RoomPreRun": "DeathArea", "DeathArea": "DeathAreaBedroom", "DeathAreaBedroom": "RoomPreRun"}[place[0]]
            return {"room": {"name": place[0], "house": True, "combat": False}, "hero": {"dead": True},
                    "house": {"map": place[0], "exits": [{"kind": "room", "to": to, "x": 10.0, "y": 20.0}]},
                    "screens": [], "screen": "InGameUI", "hud": True}

    place, order = ["RoomPreRun"], []

    def press():
        place[0] = {"RoomPreRun": "DeathArea", "DeathArea": "DeathAreaBedroom", "DeathAreaBedroom": "DeathArea"}[place[0]]

    def rack(*args):
        place[0] = "DeathArea"  # the attempt in between is left out
        return {"status": "already_equipped", **({"owned": owned} if owned else {})}

    def mirror(*args, survey):
        order.append("mirror")
        survey["swaps"] = True
        return ["bought"]

    class Company:
        def visit(self, macro, bridge, visits, *, talk_first, **kwargs):
            visits.record("company", True)
            order.append(talk_first)

    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if order.count("mirror") == 2 else [1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "spend_darkness", mirror)
    monkeypatch.setattr(run_agent, "HallCompany", Company)
    monkeypatch.setattr(run_agent, "equip_keepsake", rack)
    monkeypatch.setattr(run_agent, "gift_nectar", lambda *args, **kwargs: {"status": "no_eligible_target"})
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *args: {"status": "no_affordable_order"})
    monkeypatch.setattr(run_agent, "_house_log", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, reset_boon_rerolls=lambda: None,
        fishing_until=0.0, pause_shop_budget=lambda _: None, hero_xy=lambda: (0.0, 0.0),
        interact=press, walk_with_detours=lambda *args, **kwargs: True))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, start_visit=lambda _: None,
                          end_visit=lambda: None)
    vars(rig.args).update(max_minutes=2, max_episodes=0, rooms=1, runs=1, seed=0)

    assert run_agent._loop(rig.args, Bridge(), rec, None, None, None) == 0
    # One stop a visit: Nyx goes first until the Mirror has been read.
    assert order == ["NPC_Nyx_01", "mirror", then, "mirror"]


@pytest.mark.parametrize("offered", [True, False])
def test_he_talks_to_nyx_once_a_visit_until_the_mirror_can_be_turned(rig, monkeypatch, tmp_path, offered):
    class Bridge(SpeedBridge):
        @property
        def latest_obs(self):
            return SimpleNamespace(frame=int(run_agent.time.time() * 20), data={}, t=run_agent.time.time())

        def policy_obs(self):
            # The next hall visit follows at once; the attempt in between is left out.
            to = {"DeathArea": "DeathAreaBedroom", "DeathAreaBedroom": "RoomPreRun"}[place[0]]
            return {"room": {"name": place[0], "house": True, "combat": False}, "hero": {"dead": True},
                    "house": {"map": place[0], "exits": [{"kind": "room", "to": to, "x": 10.0, "y": 20.0}]},
                    "screens": [], "screen": "InGameUI", "hud": True}

    place, order = ["DeathArea"], []

    def press():
        place[0] = {"DeathArea": "DeathAreaBedroom", "DeathAreaBedroom": "DeathArea"}[place[0]]

    def mirror(*args, survey):
        order.append("mirror")
        survey["swaps"] = offered
        return ["bought"]

    class Company:
        def visit(self, macro, bridge, visits, *, talk_first, **kwargs):
            visits.record("company", True)
            order.append(talk_first)

    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if order.count("mirror") == 2 else [1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "spend_darkness", mirror)
    monkeypatch.setattr(run_agent, "HallCompany", Company)
    monkeypatch.setattr(run_agent, "gift_nectar", lambda *args, **kwargs: {"status": "no_eligible_target"})
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *args: {"status": "no_affordable_order"})
    monkeypatch.setattr(run_agent, "_house_log", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, reset_boon_rerolls=lambda: None,
        fishing_until=0.0, pause_shop_budget=lambda _: None, hero_xy=lambda: (0.0, 0.0),
        interact=press, walk_with_detours=lambda *args, **kwargs: True))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, start_visit=lambda _: None,
                          end_visit=lambda: None)
    vars(rig.args).update(max_minutes=2, max_episodes=0, rooms=1, runs=1, seed=0)

    assert run_agent._loop(rig.args, Bridge(), rec, None, None, None) == 0
    assert order == ["NPC_Nyx_01", "mirror", None if offered else "NPC_Nyx_01", "mirror"]


@pytest.mark.parametrize("case", ["failed", "left open", "interrupted"])
def test_the_fated_list_is_tried_once_after_the_mirror_and_never_left_open(rig, monkeypatch, tmp_path, case):
    left_open = case == "left open"

    class Bridge(SpeedBridge):
        @property
        def latest_obs(self):
            return SimpleNamespace(frame=int(run_agent.time.time() * 20), data={}, t=run_agent.time.time())

        def policy_obs(self):
            return {"room": {"name": "DeathAreaBedroom", "house": True, "combat": False}, "hero": {"dead": True},
                    "house": {"map": "DeathAreaBedroom", "fatedList": {"id": 421158, "notice": True},
                              "exits": [{"kind": "room", "to": "RoomPreRun", "x": 10.0, "y": 20.0}]},
                    "screens": list(screens), "screen": "InGameUI", "hud": True}

    screens, order, logged = [], [], []

    def collect(macro, bridge, collected):
        assert "list" not in order, "a second try in the same visit"
        order.append("list")
        if case == "interrupted":
            collected.append("FirstProphecy")
            raise KeyboardInterrupt
        screens[:] = ["QuestLog"] if left_open else []
        return {"status": "close_unconfirmed" if left_open else "prompt_unavailable", "collected": [], "seconds": 1.0}

    def close():
        order.append("close")
        screens.clear()

    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if "exit" in order else [1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "spend_darkness", lambda *args, **kwargs: order.append("mirror") or ["bought"])
    monkeypatch.setattr(run_agent.fated_list, "collect_prophecies", collect)
    monkeypatch.setattr(run_agent, "_house_log", lambda *args, **row: logged.append(row))
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, reset_boon_rerolls=lambda: None, close_screen=close,
        fishing_until=0.0, pause_shop_budget=lambda _: None, hero_xy=lambda: (0.0, 0.0),
        interact=lambda: order.append("exit"), walk_with_detours=lambda *args, **kwargs: True))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, start_visit=lambda _: None,
                          end_visit=lambda: None)
    vars(rig.args).update(max_minutes=2, max_episodes=0, rooms=1, runs=1, seed=0)

    if case == "interrupted":
        with pytest.raises(KeyboardInterrupt):
            run_agent._loop(rig.args, Bridge(), rec, None, None, None)
        row, = (row["fated_list"] for row in logged if "fated_list" in row)
        assert row["status"] == "interrupted" and row["collected"] == ["FirstProphecy"] and "seconds" in row
        return
    assert run_agent._loop(rig.args, Bridge(), rec, None, None, None) == 0
    assert order == ["mirror", "list"] + ["close"] * left_open + ["exit"]
    assert [row["fated_list"]["collected"] for row in logged if "fated_list" in row] == [[]]


@pytest.mark.parametrize("interruption", ["brief", "resume", "stop", "exit", "revive-freeze"])
def test_combat_observation_stall_in_frontmost_game(rig, monkeypatch, tmp_path, interruption):
    import numpy as np

    from agent.bridge import BridgeMessage
    from agent.env import CombatConfig, combat

    # The backend never reports a lost window or an unexpected cursor.
    zero_hp_at = 0.4  # after the runner's 0.3 s startup wait and first action
    live_at = {"brief": 1.8, "revive-freeze": zero_hp_at + 359.9}.get(interruption, 7.0)
    resumes = interruption in ("brief", "resume", "revive-freeze")
    started, records, seeds, focus_times, updates = [], [], [], [], []
    pause_times = []

    class Bridge(SpeedBridge):
        message = BridgeMessage("obs", 1, {"obs": {
            "room": {"name": "A_Combat01", "depth": 1, "combat": True},
            "hero": {"x": 100, "y": 100},
        }}, 0.0)

        @property
        def latest_obs(self):
            now = rig.clock.now
            if interruption == "revive-freeze" and now >= zero_hp_at and self.message.frame == 1:
                obs = {**self.message.data["obs"], "hero": {"x": 100, "y": 100, "hp": 0, "dead": False}}
                self.message = BridgeMessage("obs", 2, {"obs": obs}, now)
            if resumes and now >= live_at:
                frame = 3 + int((now - live_at) / 0.05)
                if frame > self.message.frame:
                    obs = self.message.data["obs"]
                    if interruption == "revive-freeze":
                        obs = {**obs, "hero": {**obs["hero"], "hp": 88}}
                    if len(seeds) > 1:
                        obs = {**obs, "room": {**obs["room"], "combat": False}}
                    self.message = BridgeMessage("obs", frame, {"obs": obs}, now)
            return self.message

        def policy_obs(self):
            return self.latest_obs.data["obs"]

        def command(self, name, *, value, timeout, check_stop=None):
            self.speeds.append(value)
            if value == run_agent.PAUSE_SPEED:
                pause_times.append(rig.clock.now)
                deadline = rig.clock.now + timeout
                while rig.clock.now < deadline and rig.clock.now < live_at:
                    check_stop()
                    rig.clock.sleep(0.05)
                if rig.clock.now < live_at:
                    raise TimeoutError("no ack while observations are stalled")

    bridge = Bridge()
    backend = rig.backend
    backend.retarget = lambda wid: None

    def focus_game(*, force=False, check_stop=None):
        if force:
            check_stop()
            focus_times.append(rig.clock.now)
            assert bridge.latest_obs.frame > 1
            assert [event for event in backend.events if event[0].startswith("key_")] == [
                ("key_down", 0x02), ("key_up", 0x02)]
        return 1, backend.bounds

    class Recorder:
        dir = tmp_path

        def start_episode(self, index):
            started.append(index)

        def end_episode(self, record):
            records.append(record)

        def __getattr__(self, name):
            return lambda *args: None

    def running_game_pids():
        return ([] if records or (interruption == "exit" and rig.clock.now >= 3.5) else [1])

    sleep = rig.clock.sleep

    def advance(seconds):
        sleep(seconds)
        if interruption == "stop" and rig.clock.now >= 3.5:
            rig.stop.touch()

    monkeypatch.setattr(rig.clock, "sleep", advance)
    monkeypatch.setattr(combat, "time", rig.clock)
    monkeypatch.setattr(run_agent, "Controller", lambda _: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda _: backend)
    monkeypatch.setattr(run_agent, "focus_game", focus_game)
    monkeypatch.setattr(run_agent, "running_game_pids", running_game_pids)
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
        new_visit=lambda: None, fishing_until=0.0, pause_shop_budget=lambda _: None))
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    vars(rig.args).update(max_minutes=1, max_episodes=0, rooms=1, seed=0, max_pause_minutes=0.2)
    if interruption == "revive-freeze":
        rig.args.max_pause_minutes = 7

    def episode_fn(env, obs, initial, after_step):
        seeds.append((env.np_random_seed, initial["retry_room"]))
        _, reward, _, _, info = env.step(np.array([1, 0, 0]))
        after_step(info)
        return info, reward, 1

    def run():
        cfg = CombatConfig(game_speed=1.0, navigate=False)
        return run_agent._loop(rig.args, bridge, Recorder(), cfg, episode_fn, lambda *a: updates.append(a))

    if interruption == "stop":
        with pytest.raises(InputStopped, match="Stop file present"):
            run()
    elif interruption == "exit":
        with pytest.raises(run_agent.PauseStopped, match="Hades exited"):
            run()
    else:
        assert run() == 0

    assert started == [1]
    assert len(records) == 1 and records[0]["interrupted"]
    assert records[0]["episode"] == 1
    assert updates == []
    if resumes:
        assert seeds == [(1, False), (1, True)]
        assert len(focus_times) == 1 and focus_times[0] >= live_at
        assert records[0]["outcome"] == "cleared"
        assert bridge.speeds == [1.0, run_agent.PAUSE_SPEED, 1.0]
        if interruption == "revive-freeze":
            assert zero_hp_at + 2.7 < pause_times[0] < 5.0
    else:
        assert seeds == [(1, False)]
        assert not focus_times
        assert records[0]["outcome"] == "interrupted"
        assert bridge.speeds == [1.0, run_agent.PAUSE_SPEED]


@pytest.mark.parametrize(("bank", "guard"), [(False, True), (True, True), (True, False)])
def test_death_defiance_does_not_expire_step(rig, monkeypatch, bank, guard):
    import numpy as np

    from agent.bridge import BridgeMessage
    from agent.env import CombatConfig, combat

    class Bridge(SpeedBridge):
        message = None

        @property
        def latest_obs(self):
            now = rig.clock.now
            if now < 0.3:
                frame, hp = 1 + int(now / 0.05), 50
            elif now < 2.9:
                frame, hp = 7, 0
            else:
                frame, hp = 8 + int((now - 2.9) / 0.05), 88
            if self.message is None or frame != self.message.frame:
                obs = {"room": {"name": "B_Combat06", "combat": True},
                       "hero": {"x": min(frame, 7) * 2, "y": 100, "hp": hp, "dead": False}}
                self.message = BridgeMessage("obs", frame, {"obs": obs}, now)
            return self.message

        def policy_obs(self):
            return self.latest_obs.data["obs"]

    monkeypatch.setattr(combat, "time", rig.clock)
    bridge = Bridge()
    pause = rig.make(bridge)
    config = CombatConfig(game_speed=1.0, navigate=bank, frames_per_step=11)
    env = combat.HadesCombatEnv(bridge, rig.controller, config=config,
                               check_observations=pause.check_observations if guard else None)
    # Speed is already configured. No speed acknowledgement is needed here.
    env._speed_set = True
    env.reset()
    env.short_bank_pulse = bank
    _, _, terminated, truncated, info = env.step(np.array([0, 0, 0]))

    assert not terminated and not truncated
    assert info["raw_obs"]["hero"]["hp"] == 88
    assert rig.clock.now > config.step_timeout
    assert pause.count == 0 and bridge.speeds == []


def test_missing_observation_respects_caller_timeout(rig):
    from agent.bridge import BridgeMessage

    pause = rig.make(SpeedBridge())
    pause.check_observations(None, timeout=3.0)
    rig.clock.sleep(2.9)
    pause.check_observations(None, timeout=3.0)
    rig.clock.sleep(0.1)
    with pytest.raises(run_agent.ObservationStalled, match="no observation received"):
        pause.check_observations(None, timeout=3.0)

    pause.check_observations(BridgeMessage("obs", 1, {"obs": {}}, rig.clock.now), timeout=3.0)
    pause.check_observations(None, timeout=3.0)


@pytest.mark.parametrize(("target", "interruption"), [
    ("pickup", "resume"),
    ("door", "resume"),
    ("door", "short-walk"),
    ("door", "stop"),
    ("door", "exit"),
    ("door", "revive"),
    ("door", "load"),
    ("door", "after-press"),
    ("story", "resume"),
    ("ware", "resume"),
])
def test_blocking_macro_observation_stall(rig, monkeypatch, tmp_path, capsys, target, interruption):
    from agent.bridge import BridgeMessage
    from agent.input import controller as input_controller
    from agent.macro import driver

    # Exercise the real macro and runner against the same scripted stream.
    # The controller's backend always reports the game as frontmost.
    room = {"name": "TestRoom", "depth": 2}
    pickup = {"id": 1, "x": 800, "y": 100, "kind": "consumable", "blocking": True}
    door = {"id": 2, "x": 800, "y": 100, "lit": True, "reward": "Boon"}
    npc = {"id": 3, "x": 800, "y": 100}
    load = interruption == "load"
    after_press = interruption == "after-press"
    revive = interruption == "revive"
    if target == "ware":
        room.update(name="Test_Shop")
        pickup.update(ware=True, cost=20, kind="StoreRewardRandomStack", blocking=False)
    if target == "story":
        room.update(name="Test_Story", exitsUnlocked=False)

    backend = rig.backend
    backend.retarget = lambda _: None
    walk_starts = []
    pauses = []
    visits = []
    macros = []
    recovery_pos = 0
    gap_duration = 2.6 if revive else 20.0
    if interruption in ("exit", "stop"):
        gap_duration = 40.0
    starts_at_press = load or after_press

    class Bridge(SpeedBridge):
        message = None
        gap_at = None
        used_at = None

        @property
        def latest_obs(self):
            nonlocal recovery_pos
            now = rig.clock.now
            moved = ("key_down", 0x02) in backend.events
            # The resume releases every bound key, so an up alone is no use.
            used = (("key_down", 0x0E) in backend.events
                    and ("key_up", 0x0E) in backend.events[backend.events.index(("key_down", 0x0E)):])
            if used and self.used_at is None:
                self.used_at = now
            starts_gap = used if starts_at_press else moved
            if starts_gap and self.gap_at is None:
                self.gap_at = now
            gap_age = now - self.gap_at if self.gap_at is not None else 0.0
            if 0 < gap_age < gap_duration:
                return self.message
            recovered = self.gap_at is not None and gap_age >= gap_duration
            # Resume a walk from an updated position, still outside use range.
            if recovered and not starts_at_press:
                if recovery_pos == 0:
                    recovery_pos = len(backend.events)
                walked_again = ("key_down", 0x02) in backend.events[recovery_pos:]
                x = 800 if walked_again else 400
            else:
                x = 800 if starts_at_press else 100
            obs = {"room": room, "hero": {"x": x, "y": 100, "hp": 20, "maxHp": 100,
                                        "money": 100, "dead": False}}
            if revive and starts_gap and not recovered:
                obs["hero"]["hp"] = 0
            if target == "door":
                obs["doors"] = [door]
                if starts_gap and load and not recovered:
                    obs = {"screen": "LoadScreen"}
                elif used and (not starts_at_press or recovered):
                    obs = {"room": {"name": "NextRoom", "depth": 3}}
            elif target == "story":
                obs["doors"] = [{**door, "lit": False}]
                obs["view"] = {"x": x, "y": 100, "halfWidth": 1129, "halfHeight": 635}
                obs["npcs"] = [{**npc, "usePrompt": x == 800}]
                if used:
                    obs["screens"] = ["Dialog"]
            else:
                obs["pickups"] = [] if used else [{**pickup, "usePrompt": x == 800}]
            # Keep receipt time stable between arrivals, including during loads.
            frame = int(now / 0.05)
            if self.message is None or frame != self.message.frame or self.gap_at == now or self.used_at == now:
                self.message = BridgeMessage("obs", frame, {"obs": obs, "speed": 1.0}, now)
            return self.message

        def policy_obs(self):
            return self.latest_obs.data["obs"]

        def command(self, name, *, value, timeout, check_stop):
            nonlocal recovery_pos
            super().command(name, value=value, timeout=timeout, check_stop=check_stop)
            if value != run_agent.PAUSE_SPEED:  # the resume has tapped the movement keys by now
                recovery_pos = len(backend.events)
            if value == run_agent.PAUSE_SPEED:
                pauses.append(rig.clock.now)
                assert ("key_up", 0x02) in backend.events or after_press
                assert not rig.controller._held
                assert not macros[0].__dict__.get("_door_walk_failures")
                assert not any(macros[0].__dict__.get("_pickup_tries", {}).values())
                if interruption == "stop":
                    rig.stop.touch()

    class Macro(driver.Macro):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            macros.append(self)

        def walk_to(self, *args, **kwargs):
            walk_starts.append(rig.clock.now)
            return super().walk_to(*args, **kwargs)

    bridge = Bridge()

    def running():
        if interruption == "exit" and pauses:
            return []
        if target != "door" and bridge.used_at is not None:
            return []
        return [1]

    def focus_game(*, force=False, check_stop=None):
        if force:
            check_stop()
            assert rig.clock.now >= bridge.gap_at + gap_duration
        return 1, backend.bounds

    monkeypatch.setattr(input_controller, "time", rig.clock)
    monkeypatch.setattr(driver, "time", rig.clock)
    monkeypatch.setattr(driver.planner, "load", lambda _: None)
    monkeypatch.setattr(run_agent, "Controller", lambda _: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda _: backend)
    monkeypatch.setattr(run_agent, "Macro", Macro)
    monkeypatch.setattr(run_agent, "focus_game", focus_game)
    monkeypatch.setattr(run_agent, "running_game_pids", running)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent, "MAX_DOOR_FAILURES", 1)
    monkeypatch.setattr(run_agent, "MAX_STORY_APPROACHES", 1)
    if interruption == "short-walk":
        monkeypatch.setattr(run_agent, "DOOR_ATTEMPT_S", 1.0)
    monkeypatch.setattr(driver, "SHOP_VISIT_S", 3.0)
    vars(rig.args).update(max_minutes=0.25, max_episodes=0, rooms=1, seed=0, max_pause_minutes=0.5)
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, cut_clip=lambda: None,
                          start_visit=visits.append)

    def run():
        return run_agent._loop(rig.args, bridge, rec, None, None, None)

    if interruption == "stop":
        with pytest.raises(InputStopped, match="Stop file present"):
            run()
    elif interruption == "exit":
        with pytest.raises(run_agent.PauseStopped, match="Hades exited"):
            run()
    else:
        assert run() == 0
        assert backend.events.count(("key_down", 0x0E)) == 1

    said = capsys.readouterr().out
    assert "door press refused" not in said and "cannot reach a door" not in said
    if load or revive:
        assert bridge.speeds == []
        if revive:
            assert len(walk_starts) == 1
    else:
        assert len(pauses) == 1
        assert pauses[0] - bridge.gap_at == pytest.approx(1.5, abs=0.21)
        if interruption in ("stop", "exit"):
            assert bridge.speeds == [run_agent.PAUSE_SPEED]
            assert ("key_down", 0x0E) not in backend.events
        else:
            assert bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]
            if not starts_at_press:
                assert walk_starts[0] < pauses[0] < walk_starts[-1]
    assert visits.count(room["name"]) == 1
    if target == "door" and interruption not in ("stop", "exit"):
        assert "done; rooms left 1 episodes 0" in said


def test_macro_presses_and_clicks_check_the_stream_first():
    # Handoff 079: a press or a boon-card click must not go into a frozen
    # game, where it would also be counted as a spent attempt.
    from agent.macro import driver

    sent = []
    controller = SimpleNamespace(tap=lambda name, **kw: sent.append(name), apply=sent.append)
    bridge = SimpleNamespace(latest_obs=None)

    def check(message):
        raise run_agent.ObservationStalled(None, None)

    macro = driver.Macro(bridge, controller, Bounds(0, 0, 200, 200), check)
    for press in (macro.interact, macro.close_screen, lambda: macro.click_ui(100, 100), macro.obs):
        with pytest.raises(run_agent.ObservationStalled):
            press()
    assert sent == []


def test_a_starved_process_does_not_take_its_own_release_for_a_persons(rig, restore_bridge, monkeypatch):
    """live121, A_Combat15: 23 s of waiting on an overloaded Mac cost 29 health.

    Here it is held up for 0.1 s before its first readings of the idle time."""
    def idle():
        if rig.clock.now < 0.15:
            rig.clock.now += 0.1
        return rig.clock.now

    monkeypatch.setattr(run_agent, "hid_idle_seconds", idle)
    assert stall_rig(rig).wait(run_agent.ObservationStalled(7, 2.0)) < 3.0


@pytest.mark.parametrize("late", [0.0, 0.3, 0.8, 1.6])
@pytest.mark.parametrize("released", [False, True], ids=["held", "released before the pause"])
def test_the_agents_own_release_may_count_as_input_late(rig, restore_bridge, monkeypatch, late, released):
    rig.controller.apply(Action("left"))
    if released:
        rig.controller.release_all()
    monkeypatch.setattr(run_agent, "hid_idle_seconds",
                        lambda: rig.clock.now - late if rig.clock.now >= late else rig.clock.now + 30.0)
    pause = stall_rig(rig, back_at=3.0)  # still down when the release counts
    assert pause.wait(run_agent.ObservationStalled(7, 2.0)) < 4.5
    assert pause.bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]


def test_the_game_is_slowed_down_at_once(rig, restore_bridge, monkeypatch):
    rig.controller.apply(Action("left"))
    monkeypatch.setattr(run_agent, "hid_idle_seconds", lambda: rig.clock.now + 30.0)
    pause = stall_rig(rig)
    slowed = []
    command = pause.bridge.command
    pause.bridge.command = lambda *a, **k: (slowed.append(rig.clock.now), command(*a, **k))
    pause.wait(run_agent.ObservationStalled(7, 2.0))
    assert slowed[0] == 0.0


def test_a_resync_cut_short_is_the_agents_own_input_too(rig, restore_bridge, monkeypatch):
    """Hades loses the focus for a moment while the movement keys go down."""
    sent, resync, cut = [0.0], rig.controller.resync, []
    key = rig.backend.key
    monkeypatch.setattr(rig.backend, "key", lambda *a: (sent.append(rig.clock.now), key(*a)))
    monkeypatch.setattr(run_agent, "hid_idle_seconds", lambda: rig.clock.now - sent[-1])

    def cut_short(**options):
        resync(**options)
        if not cut:
            cut.append(rig.clock.now)
            raise InputOverride("Hades is no longer the foreground application.")

    monkeypatch.setattr(rig.controller, "resync", cut_short)
    assert stall_rig(rig).wait(run_agent.ObservationStalled(7, 2.0)) < 5.0
    assert cut


def test_a_key_pressed_during_the_stall_before_the_pause(rig, restore_bridge, monkeypatch):
    rig.controller.apply(Action("left"))
    rig.controller.release_all()
    rig.clock.now = 5.0  # the stall is seen 5 s later, 2 s after someone typed
    monkeypatch.setattr(run_agent, "hid_idle_seconds", lambda: rig.clock.now - 3.0)
    assert stall_rig(rig).wait(run_agent.ObservationStalled(7, 2.0)) >= 17.0


@pytest.mark.parametrize("tap, why", [(0.0, None), (0.6, "input")])
def test_the_log_says_why_the_full_quiet_was_asked_for(rig, restore_bridge, monkeypatch, tap, why):
    monkeypatch.setattr(run_agent, "hid_idle_seconds",
                        lambda: rig.clock.now if rig.clock.now < tap else rig.clock.now - tap)
    logged = {}
    pause = stall_rig(rig)
    pause.log = lambda event, **fields: logged.update({event: fields})
    pause.wait(run_agent.ObservationStalled(7, 2.0))
    assert logged["resumed"]["disturbed"] == why
