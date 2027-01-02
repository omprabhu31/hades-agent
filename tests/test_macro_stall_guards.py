"""Site-specific observation-stall regressions for handoffs 079 and 088."""
from math import dist
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.bridge import BridgeMessage
from agent.input import Action
from agent.input import controller as input_controller
from agent.macro import driver
from scripts import run_agent
from test_boat_rotation import PADS, _dry_plan
from test_interruption_pause import SpeedBridge, rig as pause_rig

rig = pause_rig


@pytest.fixture
def macro_rig(rig, monkeypatch):
    monkeypatch.setattr(driver, "time", rig.clock)
    monkeypatch.setattr(driver.planner, "load", lambda _: None)
    obs = {"hero": {"x": 0, "y": 0}}
    bridge = SimpleNamespace(policy_obs=lambda: obs, latest_obs=BridgeMessage("obs", 1, {"obs": obs}, 0))
    controller = Mock()
    macro = driver.Macro(bridge, controller, rig.backend.bounds, rig.make(bridge).check_observations)
    return macro, bridge, controller, rig.clock


@pytest.mark.parametrize(("method", "args", "inputs"), [
    ("obs", (), []),
    ("_snapshot", (), []),
    ("interact", (), ["tap"]),
    ("close_screen", (), ["tap"]),
    ("wake_hud", (), ["apply", "apply"]),
    ("click_ui", (100, 200), ["apply", "tap"]),
], ids=["obs", "snapshot", "interact", "close-screen", "wake-hud", "click-ui-aim"])
def test_idle_macro_site_pauses_before_using_stale_frame(macro_rig, method, args, inputs):
    macro, bridge, controller, clock = macro_rig
    call = getattr(macro, method)
    clock.sleep(2.0)
    with pytest.raises(run_agent.ObservationStalled):
        call(*args)
    assert controller.mock_calls == []

    # A resumed caller can use the same macro with a new observation.
    bridge.latest_obs = BridgeMessage("obs", 2, bridge.latest_obs.data, clock.now)
    call(*args)
    assert [record[0] for record in controller.mock_calls] == inputs


def test_click_ui_pauses_between_aim_and_attack(macro_rig):
    macro, bridge, controller, clock = macro_rig
    # Fresh enough to aim, then the frame crosses the limit while aim settles.
    clock.sleep(1.4)
    with pytest.raises(run_agent.ObservationStalled):
        macro.click_ui(100, 200)
    controller.apply.assert_called_once()
    controller.tap.assert_not_called()

    bridge.latest_obs = BridgeMessage("obs", 2, bridge.latest_obs.data, clock.now)
    macro.click_ui(100, 200)
    controller.tap.assert_called_once_with("attack", hold_s=0.06)


@pytest.mark.parametrize("stale_at_release", [True, False], ids=["on-release", "while-waiting"])
def test_walk_timeout_checks_stream_after_releasing_input(macro_rig, stale_at_release):
    macro, bridge, controller, clock = macro_rig

    def apply(action):
        if action == Action() and stale_at_release:
            # The deadline expired just before a delay in releasing the key.
            clock.now = max(clock.now, 1.5)

    controller.apply.side_effect = apply
    # If the polling guard is removed, a fresh frame eventually arrives and
    # the walk returns False. Bound the fake wait even on that mutant.
    old_frame = bridge.latest_obs

    class RecoveringBridge:
        @property
        def latest_obs(self):
            if clock.now >= 2.0:
                return BridgeMessage("obs", int(clock.now / 0.025), {"obs": {"hero": {"x": 900, "y": 0}}},
                                     clock.now)
            return old_frame

    macro.bridge = RecoveringBridge()
    timeout = 0.01 if stale_at_release else 0.25
    with pytest.raises(run_agent.ObservationStalled):
        macro.walk_to(900, 0, radius=25, timeout=timeout)
    # The bound tells the two walk_to sites apart: the read on release stops
    # at once, the polling read up to one walk_to poll (0.025 s) later. If
    # that poll interval changes, change this lag with it.
    expected_lag = 0 if stale_at_release else 0.025
    assert 1.5 <= clock.now <= 1.5 + expected_lag
    assert controller.apply.call_args.args == (Action(),)
    clock.now = 2.0
    assert macro.walk_to(900, 0, radius=25, timeout=1)


@pytest.fixture
def batch(rig, monkeypatch, tmp_path):
    """Run the real batch loop against fake HID, focus, recorder and clock."""
    rig.backend.retarget = lambda _: None
    monkeypatch.setattr(driver, "time", rig.clock)
    monkeypatch.setattr(input_controller, "time", rig.clock)
    monkeypatch.setattr(run_agent, "Controller", lambda _: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda _: rig.backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **_: (1, rig.backend.bounds))
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    vars(rig.args).update(max_minutes=0.25, max_episodes=0, rooms=1, seed=0, max_pause_minutes=0.5)
    logs, visits, walking = [], [], {}
    monkeypatch.setattr(run_agent, "_run_log", lambda rec, name, **fields: logs.append((name, fields)))
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None, cut_clip=lambda: None,
                          start_visit=visits.append, end_visit=lambda: None)
    rig.run = lambda bridge: run_agent._loop(rig.args, bridge, rec, None, None, None, walking)
    rig.logs = logs
    rig.visits = visits
    rig.walking = walking
    return rig


class ScriptedBridge(SpeedBridge):
    def __init__(self, clock, observation):
        super().__init__()
        self.clock = clock
        self.observation = observation
        self.message = None
        self.pause_times = []

    @property
    def latest_obs(self):
        obs = self.observation()
        if obs is not None:
            frame = int(self.clock.now / 0.025)
            if self.message is None or frame != self.message.frame:
                self.message = BridgeMessage("obs", frame, {"obs": obs, "speed": 1.0}, self.clock.now)
        return self.message

    def policy_obs(self):
        return self.latest_obs.data["obs"]

    def command(self, name, *, value, timeout, check_stop):
        super().command(name, value=value, timeout=timeout, check_stop=check_stop)
        if value == run_agent.PAUSE_SPEED:
            self.pause_times.append(self.clock.now)


def test_boon_menu_close_wait_pauses_without_picking_again(batch, monkeypatch):
    room = {"name": "A_Shop01", "depth": 4, "combat": False}
    world = {"room": room, "hero": {"x": 100, "y": 100}}
    menu = {**world, "boonMenu": {"subject": "WeaponUpgrade", "options": [
        {"index": 1, "name": "SwordDoubleDashAttackTrait", "god": "WeaponUpgrade", "type": "Trait",
         "rarity": "Common", "x": 955, "y": 370, "locked": False, "duo": False},
    ]}}
    clicked_at = None

    def observation():
        nonlocal clicked_at
        now = batch.clock.now
        if clicked_at is None:
            if any(event[0] == "mouse_up" for event in batch.backend.events):
                clicked_at = now
            return menu
        elapsed = now - clicked_at
        if elapsed < 6:
            return None  # retain the menu frame from immediately after the pick
        return menu if elapsed < 6.4 else world

    # End once the recovered stream has shown the closed menu.
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [1] if (
        clicked_at is None or batch.clock.now < clicked_at + 6.5) else [])
    bridge = ScriptedBridge(batch.clock, observation)
    assert batch.run(bridge) == 0
    assert bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]
    assert bridge.pause_times == [pytest.approx(clicked_at + 1.5, abs=0.21)]
    assert sum(event[0] == "mouse_down" for event in batch.backend.events) == 1
    assert len([item for item in batch.logs if item[0] == "boons"]) == 1
    assert [row["event"] for name, row in batch.logs if name == "inputs"] == ["interrupted", "input_resync",
                                                                              "resumed"]
    assert batch.walking["macro"]._last_pick is None
    assert batch.visits == [room["name"]]


@pytest.fixture
def boat_batch(batch, monkeypatch):
    room = {"name": "B_Combat02", "depth": 8, "biome": "Asphodel", "combat": False, "exitsUnlocked": True}
    doors = [{"id": i, "x": x, "y": y, "lit": True, "reward": reward}
             for (i, (x, y, _)), reward in zip(PADS.items(), ("WeaponUpgrade", "Shop"))]
    grid = SimpleNamespace(boat_interactions=PADS, lava_ids=(), plan=_dry_plan,
                           lava_intervals=lambda *_: (), terrain_step_clear=lambda *_, **__: True,
                           arrived=lambda here, target, radius, **_: dist(here, target) <= radius)
    monkeypatch.setattr(driver.Macro, "_geometry_view", lambda self, obs: (grid, None))
    choices, presses = [], []
    initial = (0.0, 0.0)
    leg_start = initial
    movement_since = 0
    now_at = initial
    gap_at = None
    landing = initial

    def run(*, stall):
        def walk_geometry(macro, x, y, radius, deadline, *, door, boat, goal_ok):
            nonlocal leg_start, movement_since, landing
            assert door and boat
            choices.append((x, y))
            # A repeat press needs a different pose, still within the boat's
            # interaction pad. The fixture permits that route if requested.
            landing = (x, y) if goal_ok is None else (x, y + radius / 2)
            assert goal_ok is None or goal_ok(landing)
            leg_start = now_at
            movement_since = len(batch.backend.events)
            return macro.walk_to(*landing, radius=10, timeout=deadline - batch.clock.now)

        def tap(key, **kwargs):
            assert key == "interact"
            presses.append((now_at, batch.clock.now))
            # Before the press resolves, save the current miss state in this visit.
            misses = batch.walking["macro"]._door_walk_failures.get((room["name"], room["depth"]), {})
            miss_history.append(misses.copy())
            tap_button(key, **kwargs)

        def observation():
            nonlocal gap_at, now_at
            if len(presses) == (1 if stall else 2):
                return {"room": {"name": "NextRoom", "depth": 9}}
            moving = any(event[0] == "key_down" for event in batch.backend.events[movement_since:])
            if stall and len(choices) == 1 and moving:
                if gap_at is None:
                    gap_at = batch.clock.now
                if batch.clock.now > gap_at:
                    return None
            now_at = landing if moving else leg_start
            if stall and len(choices) == 1:
                now_at = leg_start
            return {"room": room, "hero": {"x": now_at[0], "y": now_at[1]}, "doors": doors, "screen": "InGameUI"}

        def recover_after_gap():
            if gap_at is not None and batch.clock.now >= gap_at + 5 and len(choices) == 1:
                assert not batch.controller._held
                return {"room": room, "hero": {"x": initial[0], "y": initial[1]}, "doors": doors, "screen": "InGameUI"}
            return observation()

        miss_history = []
        tap_button = batch.controller.tap
        monkeypatch.setattr(batch.controller, "tap", tap)
        monkeypatch.setattr(driver.Macro, "_walk_geometry", walk_geometry)
        if stall:
            monkeypatch.setattr(run_agent, "MAX_DOOR_FAILURES", 1)
        bridge = ScriptedBridge(batch.clock, recover_after_gap)
        assert batch.run(bridge) == 0
        return SimpleNamespace(choices=choices, presses=presses, miss_history=miss_history, bridge=bridge,
                               gap_at=gap_at, visits=batch.visits)

    return run


def test_refused_boat_press_rotates_to_the_other_lit_boat(boat_batch, capsys):
    run = boat_batch(stall=False)
    assert run.choices == [PADS[1][:2], PADS[2][:2]]
    assert [point for point, _ in run.presses] == run.choices
    assert run.miss_history == [{}, {(1, *PADS[1][:2]): 1}]
    assert run.bridge.speeds == []
    output = capsys.readouterr().out
    assert output.count("door press refused") == 1
    assert "done; rooms left 1 episodes 0" in output


def test_stalled_boat_walk_retries_same_boat_without_a_miss(boat_batch, capsys):
    run = boat_batch(stall=True)
    assert run.bridge.speeds == [run_agent.PAUSE_SPEED, 1.0]
    assert run.bridge.pause_times == [pytest.approx(run.gap_at + 1.5, abs=0.21)]
    assert run.choices == [PADS[1][:2], PADS[1][:2]]
    assert [point for point, _ in run.presses] == [PADS[1][:2]]
    assert run.presses[0][1] >= run.gap_at + 5
    assert run.miss_history == [{}]
    assert run.visits.count("B_Combat02") == 1
    output = capsys.readouterr().out
    assert "door press refused" not in output and "cannot reach a door" not in output
    assert "done; rooms left 1 episodes 0" in output


def test_biome_presentation_keeps_accepted_door_in_transition_wait(batch, monkeypatch, capsys):
    door = {"id": 1, "x": 100, "y": 100, "lit": True}
    postboss = {"room": {"name": "B_PostBoss01", "depth": 24}, "hero": {"x": 100, "y": 100},
                "doors": [door], "screen": "InGameUI"}
    presses = []

    def take_door(self, *, budget, before_press):
        presses.append(batch.clock.now)
        return door

    monkeypatch.setattr(driver.Macro, "take_door", take_door)
    monkeypatch.setattr(driver.Macro, "interact", lambda self: pytest.fail("pressed interact during biome map"))

    def observation():
        elapsed = batch.clock.now - presses[0] if presses else 0
        if elapsed < 0.25:
            return postboss
        if elapsed < 5:
            return postboss | {"screens": ["BiomePresentation"]}
        return {"room": {"name": "C_Intro", "depth": 25}, "hero": {"x": 100, "y": 100}, "screen": "InGameUI"}

    bridge = ScriptedBridge(batch.clock, observation)
    assert batch.run(bridge) == 0
    assert len(presses) == 1
    assert batch.visits == ["B_PostBoss01", "C_Intro"]
    assert "done; rooms left 1 episodes 0" in capsys.readouterr().out
    assert run_agent.overlay_response(["BiomePresentation"]) == "wait"
