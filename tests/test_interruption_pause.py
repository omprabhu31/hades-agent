from types import SimpleNamespace
import signal

import pytest

from agent.input import Action, Bounds, Controller, FakeBackend, InputStopped
from agent.input.controller import InputOverride
from agent.learn import live
from scripts import eval_policy, run_agent, train_ppo


class Clock:
    now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class SpeedBridge:
    def __init__(self, slow_timeout=False, restore_timeout=False):
        self.speeds = []
        self.slow_timeout = slow_timeout
        self.restore_timeout = restore_timeout

    def command(self, name, *, value, timeout, check_stop):
        assert name == "speed"
        assert timeout > 0
        check_stop()
        self.speeds.append(value)
        if (self.slow_timeout and value == 0.1) or (self.restore_timeout and value != 0.1):
            raise TimeoutError("no ack for speed")


@pytest.fixture
def rig(monkeypatch, tmp_path):
    backend = FakeBackend(Bounds(0, 0, 200, 200))
    stop = tmp_path / "STOP"
    controller = Controller(backend, stop_file=stop)
    args = SimpleNamespace(speed=1.0, resume_idle_s=0.3, max_pause_minutes=0.02)
    clock = Clock()
    events = []
    cleanup = {}
    monkeypatch.setattr(run_agent, "time", clock)
    monkeypatch.setattr(run_agent, "hid_idle_seconds", clock.monotonic)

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
        assert backend.events == expected
        c.apply(Action("right"))
        assert backend.events[-1] == ("key_down", 0x02)

    assert bridge.speeds == [0.1, 1.0]
    assert rig.events == ["interrupted", "pause_speed_unacknowledged", "refocus", "watchdog reset", "resumed"]


def test_stop_file_during_pause(rig, monkeypatch):
    bridge = SpeedBridge()

    def idle():
        rig.stop.touch()
        return 0.0

    monkeypatch.setattr(run_agent, "hid_idle_seconds", idle)
    with pytest.raises(InputStopped, match="Stop file"):
        rig.make(bridge).wait(InputOverride("foreground"))
    assert bridge.speeds == [0.1]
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
    assert bridge.speeds == [0.1, 1.0, 0.1]
    assert rig.backend.events == []


def test_sigint_during_pause(rig, monkeypatch):
    bridge = SpeedBridge()

    def idle():
        signal.raise_signal(signal.SIGINT)

    monkeypatch.setattr(run_agent, "hid_idle_seconds", idle)
    with rig.controller, pytest.raises(KeyboardInterrupt, match="SIGINT"):
        rig.make(bridge).wait(InputOverride("foreground"))
    assert bridge.speeds == [0.1]
    assert rig.backend.events == []
    assert rig.events[-1] == "pause_stopped"


def test_quartz_focus_loss_is_an_override():
    from agent.input.quartz import QuartzBackend

    backend = QuartzBackend.__new__(QuartzBackend)
    backend._workspace = SimpleNamespace(frontmostApplication=lambda: None)
    with pytest.raises(InputOverride, match="foreground"):
        backend.window_bounds()


def test_missing_restore_ack_stops_before_resuming(rig):
    bridge = SpeedBridge(restore_timeout=True)
    with pytest.raises(run_agent.PauseStopped, match="restored game speed"):
        rig.make(bridge).wait(InputOverride("foreground"))
    assert bridge.speeds == [0.1, 1.0]
    assert rig.backend.events == []
    assert rig.cleanup["pause_speed_pending"]
    assert rig.events[-1] == "pause_stopped"


def test_combat_resumes_same_record_and_skips_training_callback(rig, monkeypatch, tmp_path):
    class Bridge(SpeedBridge):
        latest_obs = SimpleNamespace(frame=1, data={})

        def policy_obs(self):
            return {"room": {"name": "A_Combat01", "depth": 1, "combat": not records}}

    class Env:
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

    started, records, seeds, updates = [], [], [], []
    bridge = Bridge()
    controller = rig.controller
    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [1] if not records else [])
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: Env())
    monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(new_visit=lambda: None))
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    vars(rig.args).update(max_minutes=1, max_episodes=0, rooms=1, seed=0)

    def episode_fn(*_):
        if len(seeds) == 1:
            controller.apply(Action("up"))
            backend.cursor = (10, 10)
            controller.apply(Action("right"))
        controller.apply(Action("right"))
        return {"outcome": "cleared", "raw_obs": {}}, 2.0, 1

    assert run_agent._loop(rig.args, bridge, Recorder(), None, episode_fn, lambda *a: updates.append(a)) == 0
    assert seeds == [1, 1]
    assert started == [1]
    assert len(records) == 1
    assert records[0]["outcome"] == "cleared"
    assert records[0]["interrupted"] is True
    assert records[0]["paused_seconds"] >= 0.3
    assert records[0]["return"] is None
    assert updates == []
    assert bridge.speeds == [0.1, 1.0]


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
