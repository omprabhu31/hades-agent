"""The cursor is placed round him as he is drawn, not round the middle of the picture (handoff 413)."""
import math
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from agent.env import combat
from agent.env.actions import AIM_RADIUS_FRACTION, ATTACK, aim_point, decode_action
from agent.macro.driver import Macro
from tests.test_env_combat import FakeBridge, FakeClock, FakeController, HadesCombatEnv, scene

WINDOW = 1512, 982  # with bars above and below the picture
VIEW = {"x": 7634.4, "y": 8012.6, "halfWidth": 960, "halfHeight": 540}


def drawn(obs, window=WINDOW):
    """His place in the window, in points."""
    view, hero = obs["view"], obs["hero"]
    scale = min(window[0] / (2 * view["halfWidth"]), window[1] / (2 * view["halfHeight"]))
    return window[0] / 2 + (hero["x"] - view["x"]) * scale, window[1] / 2 + (hero["y"] - view["y"]) * scale


def heading(obs, aim, window=WINDOW):
    x, y = drawn(obs, window)
    return math.atan2(y - aim[1] * window[1], aim[0] * window[0] - x)


def test_the_stand_of_live152():
    """He stood right of and below the middle: the old cursor for "right" was above him."""
    obs = {"view": VIEW, "hero": {"x": 7978, "y": 8141}}
    old = decode_action((0, ATTACK, 0), WINDOW).aim
    assert math.degrees(heading(obs, old)) == pytest.approx(104.3, abs=1)  # as he faced in the log
    assert heading(obs, decode_action((0, ATTACK, 0), WINDOW, obs).aim) == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("window", [WINDOW, (1920, 1080), (2560, 1080)])
@pytest.mark.parametrize("place", [(0, 0), (344, 128), (-700, 300), (940, -520), (-955, 530)])
@pytest.mark.parametrize("sector", range(8))
def test_every_heading_is_kept_wherever_he_is_drawn(window, place, sector):
    obs = {"view": VIEW, "hero": {"x": VIEW["x"] + place[0], "y": VIEW["y"] + place[1]}}
    aim = decode_action((0, ATTACK, sector), window, obs).aim
    x, y = drawn(obs, window)
    if all(0.03 <= at / side <= 0.97 for at, side in zip((x, y), window)):
        assert all(0.03 - 1e-9 <= value <= 0.97 + 1e-9 for value in aim)
    gap = math.hypot(aim[0] * window[0] - x, aim[1] * window[1] - y)
    assert gap <= AIM_RADIUS_FRACTION * window[1] + 1e-6
    if gap > 1:
        assert math.remainder(heading(obs, aim, window) - sector * math.pi / 4, math.tau) == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("obs", [
    None, {}, {"view": None, "hero": {"x": 1, "y": 2}}, {"view": VIEW, "hero": {}},
    {"view": VIEW, "hero": {"x": VIEW["x"] + 1200, "y": VIEW["y"]}},  # not in the picture he should be in
    {"view": VIEW | {"halfWidth": 0}, "hero": {"x": 7978, "y": 8141}},
])
def test_without_his_place_in_a_picture_the_middle_counts(obs):
    assert aim_point(1.0, WINDOW, obs) == aim_point(1.0, WINDOW)
    assert aim_point(0.0, WINDOW)[0] == pytest.approx(0.5 + 0.25 * 982 / 1512)


def test_the_fight_loop_aims_round_him(monkeypatch):
    bridge, controller = FakeBridge(), FakeController()
    monkeypatch.setattr(combat, "time", FakeClock())
    env = HadesCombatEnv(bridge, controller, window_size=WINDOW)

    def fight():
        obs = scene()
        obs["view"] = VIEW
        obs["hero"].update(x=7978, y=8141)
        return obs

    bridge.publish(10, fight())
    env.reset()
    controller.actions.clear()
    controller.on_apply = lambda: bridge.publish(bridge.latest_obs.frame + 2, fight())
    env.step(np.array([0, ATTACK, 0]))
    aims = [action.aim for action in controller.actions if "attack" in action.buttons]
    assert aims and heading(fight(), aims[0]) == pytest.approx(0, abs=1e-6)


def test_a_pot_in_the_way_is_aimed_at_from_where_he_is_drawn():
    macro = Macro(Mock(), Mock(), SimpleNamespace(width=WINDOW[0], height=WINDOW[1]))
    obs = {"view": VIEW, "hero": {"x": 7978, "y": 8141}}
    assert heading(obs, macro._aim_towards(obs, 7978, 8141, 8078, 8041)) == pytest.approx(math.pi / 4, abs=1e-6)
