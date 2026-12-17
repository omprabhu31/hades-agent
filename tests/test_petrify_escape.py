"""Break out of petrification with presses the game counts (handoff 111)."""

import time

import numpy as np
import pytest

from agent.bridge import BridgeMessage
from agent.env import CombatConfig, HadesCombatEnv, combat
from agent.env.actions import ATTACK, IDLE, SPECIAL, decode_action
from agent.input.controller import Bounds, Controller
from agent.input.watchdog import CombatInputWatchdog
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy


@pytest.fixture(autouse=True)
def floor(monkeypatch):
    # Solid lava under the hero, as in live077 (B_Combat01).
    wall = {"id": 30, "vertices": [(1900, 1900), (2000, 1900), (2000, 2000), (1900, 2000)]}
    lava = {"id": 31, "vertices": [(-300, -300), (300, -300), (300, 300), (-300, 300)]}
    grid = planner.RoomGrid({"blocking_polygons": [wall], "gap_polygons": [], "lava_polygons": [lava],
                             "anchors": {10: (0, 0)}})
    monkeypatch.setattr(planner, "load", lambda _: grid)


def scene(petrified, *, hp=60, lava=True, x=0):
    return {"room": {"name": "B_Combat01", "combat": True}, "doors": [{"id": 10, "x": 0, "y": 0}],
            "hero": {"x": x, "y": 0, "angle": 180, "hp": hp, "maxHp": 175, "lava": lava, "petrified": petrified},
            "enemies": [{"name": "FreezeShotUnit", "id": 1, "x": -600, "y": 0, "angle": 0}]}


class Keys:
    """Count key-down events the way the game's NotifyOnControlPressed does."""

    def __init__(self):
        self.downs = []

    def window_bounds(self):
        return Bounds(0, 0, 1000, 600)

    def cursor_position(self):
        return self.cursor if hasattr(self, "cursor") else (500, 300)

    def move_cursor(self, point, dragging):
        self.cursor = point

    def key(self, code, pressed):
        if pressed:
            self.downs.append(code)

    def mouse_button(self, button, pressed, point):
        if pressed:
            self.downs.append(button)


def test_every_decision_while_petrified_is_a_fresh_counted_press(tmp_path):
    policy = UnstickPolicy(HeuristicPolicy())
    policy.act(scene(False, lava=False))
    keys = Keys()
    actions = []
    with Controller(keys, stop_file=tmp_path / "STOP") as controller:
        for step in range(10):
            action = policy.act(scene(True, hp=60 - step))
            assert policy.reflex_movement and not policy.short_bank_pulse
            controller.apply(decode_action(action, (1000, 600)))
            actions.append(tuple(map(int, action[:2])))
    assert all(move == 0 for move, _ in actions)
    assert {button for _, button in actions} == {ATTACK, SPECIAL}
    assert len(keys.downs) == 10  # 5 are enough for the nominal 6 s


@pytest.mark.parametrize("presses", [1, 2, 3, 4])
def test_decisions_resume_when_the_stone_breaks(presses):
    policy = HeuristicPolicy()
    policy.act(scene(False, lava=False))
    for _ in range(presses):
        last = policy.act(scene(True))
    move, button, _ = policy.act(scene(False))
    assert move  # off the lava at once
    assert button == IDLE or button != last[1]  # never a held escape press


def test_standing_petrified_teaches_no_wall():
    policy = HeuristicPolicy()
    policy.act(scene(False))
    for _ in range(30):
        policy.act(scene(True))
    assert policy._stall_origin is None and not policy._stall_headings
    assert policy._sidestep is None


def test_free_hero_is_unaffected():
    plain, flagged = HeuristicPolicy(), HeuristicPolicy()
    for x in range(0, 200, 20):
        without = scene(False, x=x)
        del without["hero"]["petrified"]
        assert list(plain.act(without)) == list(flagged.act(scene(False, x=x)))


@pytest.mark.parametrize("petrified", [0, 1, 5])
def test_unmapped_lava_is_left_the_way_it_was_entered(monkeypatch, petrified):
    # Walked east onto lava while facing west, then turned to stone there.
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy()
    policy.act(scene(False, lava=False, x=0))
    for _ in range(petrified):
        policy.act(scene(True, x=40))
    move, _, _ = policy.act(scene(False, x=40))
    assert move in (4, 5, 6)  # west, or a diagonal next to it


def test_presses_reach_the_keys_through_the_environment(monkeypatch, tmp_path):
    """From a bank pulse's released keys, through navigator and watchdog."""
    class Bridge:
        def publish(self, frame, obs):
            self.latest_obs = BridgeMessage("obs", frame, {"obs": obs, "info": {}}, time.time())

        def policy_obs(self):
            return self.latest_obs.data["obs"]

    bridge, keys, policy = Bridge(), Keys(), UnstickPolicy(HeuristicPolicy())
    bridge.publish(1, scene(True))
    monkeypatch.setattr(combat, "wait", lambda *a, **k: bridge.publish(bridge.latest_obs.frame + 1, scene(True)))
    with Controller(keys, stop_file=tmp_path / "STOP") as controller:
        watchdog = CombatInputWatchdog(controller, lambda: None, lambda *a, **k: None)
        env = HadesCombatEnv(bridge, controller, window_size=(1000, 600),
                             config=CombatConfig(navigate=True, game_speed=None), input_watchdog=watchdog)
        _, info = env.reset()
        env.short_bank_pulse = True  # left over from the decision before
        env._mark_bank_release()
        for step in range(6):
            keys.downs.clear()
            action = policy.act(info["raw_obs"])
            env.navigation_paused = policy.reflex_movement
            env.approach_pulse, env.short_bank_pulse = policy.approach_pulse, policy.short_bank_pulse
            _, _, _, _, info = env.step(np.asarray(action))
            button = controller._bindings["attack" if action[1] == ATTACK else "special"]
            assert button in keys.downs, step
