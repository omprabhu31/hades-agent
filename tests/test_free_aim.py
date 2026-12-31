"""The cast cursor can aim within the sector the policy chose (handoff 414)."""
import math

import numpy as np
import pytest

from agent.env import combat
from agent.env.actions import ATTACK, CAST, IDLE, SPECIAL, decode_action
from agent.env.navigation import CombatApproach
from agent.env.observations import nearest_units
from agent.input.watchdog import CombatInputWatchdog
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.unstick import UnstickPolicy
from tests import test_far_crystals as far
from tests.test_aim_from_him import WINDOW, heading, placed
from tests.test_env_combat import FakeBridge, FakeClock, FakeController, _frozen_hero_run, scene


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def fight(name="FreezeShotUnit", room="A_Combat03"):
    obs = scene(enemies=[{"id": 1, "name": name, "x": 510, "y": 57, "los": True}])
    obs["room"].update(name=room)
    obs["hero"].update(x=100, y=200, castAmmo=1)
    obs["view"] = {"x": 160, "y": 250, "halfWidth": 960, "halfHeight": 540}
    return obs


@pytest.mark.parametrize("name", ["FreezeShotUnit", "HeavyRanged"])
def test_ordinary_and_opening_cast_aim_at_the_drawn_target(name):
    obs = fight(name)
    policy = HeuristicPolicy()
    action = policy.act(obs)
    assert action.shape == (3,) and tuple(action[1:]) == (CAST, 0)
    sector, bearing = policy.cast_aim
    assert sector == 0 and bearing == pytest.approx(math.atan2(143, 410))
    cast = decode_action(action, WINDOW, obs, cast_bearing=bearing)
    assert heading(obs, cast.aim) == pytest.approx(bearing)


def test_a_moving_target_is_aimed_at_where_it_was_drawn():
    obs = fight()
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == CAST
    obs["hero"]["castAmmo"] = 0
    obs["elapsed_frames"] = 30  # the first cast's root has ended
    policy.act(obs)
    obs["hero"]["castAmmo"] = 1
    obs["elapsed_frames"] = 2
    obs["enemies"][0]["y"] = 71
    assert policy.act(obs)[1] == CAST
    assert policy.cast_aim == (0, pytest.approx(math.atan2(129, 410)))


def test_free_aim_wraps_and_stays_within_the_cast_sector():
    obs = fight()
    action = (0, CAST, 0)
    angle = math.tau - math.pi / 8 - 1e-7  # rounding slack at the wrapped sector edge
    assert heading(obs, decode_action(action, WINDOW, obs, cast_bearing=angle).aim) == pytest.approx(angle - math.tau)
    for invalid in (math.radians(-22.51), math.pi, math.nan, math.inf):
        assert decode_action(action, WINDOW, obs, cast_bearing=invalid) == decode_action(action, WINDOW, obs)
    for button in (ATTACK, SPECIAL):
        other = (0, button, 0)
        assert decode_action(other, WINDOW, obs, cast_bearing=0.2) == decode_action(other, WINDOW, obs)


def test_a_bearing_that_would_have_to_bend_at_the_edge_uses_the_sector():
    obs = placed(940, 0)
    action = (0, CAST, 0)
    assert decode_action(action, WINDOW, obs, cast_bearing=0.3) == decode_action(action, WINDOW, obs)


@pytest.mark.parametrize("blocker", ["fuse", "wall", "los"])
def test_obstruction_on_the_direct_bearing_preserves_the_checked_sector(monkeypatch, blocker):
    obs = fight()
    policy = HeuristicPolicy()
    if blocker == "fuse":
        # The fuse is outside the sector's padded corridor but on the bearing,
        # close enough to catch him in its blast.
        obs["breakables"] = [{"name": "BlastCubeFused", "x": 390, "y": 99}]
    elif blocker == "wall":
        monkeypatch.setattr(policy, "_adjacent_attack_clear", lambda *args: False)
    else:
        obs["enemies"][0]["los"] = False
    assert tuple(policy.act(obs)[1:]) == (CAST, 0)
    assert policy.cast_aim is None


@pytest.mark.parametrize("reason", ["remembered", "off-screen", "no picture"])
def test_an_unseen_target_never_supplies_a_bearing(reason):
    obs = fight()
    policy = HeuristicPolicy()
    if reason == "remembered":
        obs["enemies"][0]["lastSeen"] = True
    elif reason == "off-screen":
        obs["enemies"][0]["x"] += 1500
    else:
        obs.pop("view")
    policy._cue_view.apply(obs)
    row, = nearest_units(obs["hero"], obs["enemies"])
    assert policy._checked_cast_aim(obs, (100, 200), row, [row], [], 0) is None


@pytest.mark.parametrize("button, sector", [(IDLE, 0), (CAST, 1)])
def test_a_later_policy_guard_drops_the_bearing(monkeypatch, button, sector):
    obs = fight(room="C_Combat05")
    policy = HeuristicPolicy()
    original = policy._flame_wheel_guard

    def replace(raw, position, action, **kwargs):
        assert action[1:] == (CAST, 0) and policy.cast_aim is not None
        return action[0], button, sector

    monkeypatch.setattr(policy, "_flame_wheel_guard", replace)
    assert tuple(policy.act(obs)[1:]) == (button, sector)
    assert policy.cast_aim is None
    monkeypatch.setattr(policy, "_flame_wheel_guard", original)
    obs["hero"]["castAmmo"] = 0
    assert policy.act(obs)[1] != CAST and policy.cast_aim is None


@pytest.mark.parametrize("applied", [(0, CAST, 0), (0, CAST, 1), (0, ATTACK, 0)])
def test_step_consumes_the_bearing_and_checks_navigation(monkeypatch, applied):
    bridge, controller = FakeBridge(), FakeController()
    monkeypatch.setattr(combat, "time", FakeClock())
    env = combat.HadesCombatEnv(bridge, controller, window_size=WINDOW, config=combat.CombatConfig(navigate=True))
    obs = fight()
    bridge.publish(10, obs)
    env.reset()
    monkeypatch.setattr(env._navigator, "adjust", lambda *args, **kwargs: np.array(applied))
    controller.on_apply = lambda: combat.time.after(0.01, lambda: bridge.publish(bridge.latest_obs.frame + 2, obs))

    action = np.array([0, CAST, 0])
    env.cast_aim = 0, 0.3
    _, _, _, truncated, info = env.step(action)
    assert not truncated
    expected = 0.3 if applied == tuple(action) else applied[2] * math.pi / 4
    assert heading(obs, controller.actions[-1].aim) == pytest.approx(expected)
    assert info["applied_action"] == list(applied)
    assert env.cast_aim is None
    env.step(action)
    assert heading(obs, controller.actions[-1].aim) == pytest.approx(applied[2] * math.pi / 4)


def test_a_new_decision_clears_the_bearing_even_on_an_early_return():
    obs = fight()
    policy = HeuristicPolicy()
    assert policy.act(obs)[1] == CAST and policy.cast_aim is not None
    obs["hero"]["petrified"] = True
    assert policy.act(obs)[1] != CAST and policy.cast_aim is None


def test_watchdog_repeats_the_decoded_cast_cursor():
    bridge, controller = FakeBridge(), FakeController()
    events = []
    watchdog = CombatInputWatchdog(controller, lambda: None,
                                   lambda event, **fields: events.append((event, fields)))
    obs = fight()
    cast = decode_action((1, CAST, 0), WINDOW, obs, cast_bearing=0.3)
    idle = decode_action((1, IDLE, 0), WINDOW, obs)
    _frozen_hero_run(bridge, watchdog, lambda frame: cast if frame % 4 == 1 else idle,
                     hero={"castAmmo": 1}, frames=80)
    retries = [fields for event, fields in events if event == "resync_action"]
    assert retries and retries[0]["buttons"] == ["cast"]
    assert heading(obs, retries[0]["aim"]) == pytest.approx(0.3)


@pytest.mark.parametrize("wrapped", [False, True])
def test_the_runner_hands_each_step_the_bearing_of_its_own_decision(wrapped):
    from scripts.run_agent import policy_episode

    class Policy:
        cast_aim = None
        turn = 0

        def reset(self):
            pass

        def act(self, obs):
            self.turn += 1
            self.cast_aim = None if self.turn == 2 else (0, 0.2)
            return np.array([0, IDLE if self.turn == 2 else CAST, 0])

    class Env:
        cast_aim = None
        seen = ()

        def step(self, action):
            self.seen += self.cast_aim,
            return None, 0.0, len(self.seen) == 3, False, {"raw_obs": {}}

        def close(self):
            pass

    env, policy = Env(), Policy()
    policy_episode(UnstickPolicy(policy) if wrapped else policy)(env, None, {"raw_obs": {}}, lambda info: None)
    assert env.seen == ((0, 0.2), None, (0, 0.2)) and env.cast_aim is None


@pytest.mark.parametrize("mirror", [None, 3000.0])
def test_a_throw_at_a_far_crystal_has_its_bearing(monkeypatch, mirror):
    monkeypatch.setattr(CombatApproach, "terrain_view", lambda self, obs: (
        ("room", 1), obs["room"]["map"][0], (True, obs["room"]["map"][1])))
    game = far.Game((1690, 150), [far.FAR], mirror=mirror, ammo=1)
    monkeypatch.setattr(game.policy._stones, "most_held", 3)
    obs = game.obs()
    assert game.policy.act(obs)[1] == CAST
    hero, crystal = obs["hero"], obs["enemies"][0]
    sector, bearing = game.policy.cast_aim
    true = math.atan2(hero["y"] - crystal["y"], crystal["x"] - hero["x"])
    assert math.remainder(bearing - true, math.tau) == pytest.approx(0)
    assert abs(math.remainder(true - sector * math.pi / 4, math.tau)) > 0.1  # the heading alone is off
