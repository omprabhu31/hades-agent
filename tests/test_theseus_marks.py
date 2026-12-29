"""The passive's calibration rows and the action once a kind is allowed."""

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.lightning import VISIBLE_AGE, visible_lightning
from agent.macro import planner
from agent.policy import HeuristicPolicy


KIND = "TheseusAthenaUpgradePassive"
HERO = {"x": 6500, "y": 9000, "angle": 0, "weapon": "SwordWeapon"}
VIEW = {"x": 6500, "y": 9000, "halfWidth": 1200, "halfHeight": 650}


def warning(age, x=6500, y=9000):
    return {"kind": KIND, "x": x, "y": y, "age": age}


def test_calibration_rows_stay_in_info_until_enabled(monkeypatch):
    kind = "TheseusDemeterUpgradePassive"
    clear = dict(warning(0.95), kind=kind)
    row = dict(clear, volley=3, owner=12)
    assert visible_lightning([row], HERO, VIEW) == []
    monkeypatch.setitem(VISIBLE_AGE, kind, 0.30)
    assert visible_lightning([dict(clear, age=0.29), row, dict(clear, age=1.5), dict(clear, x=9000)],
                             HERO, VIEW) == [clear]


def act(monkeypatch, mark=None, action=(0, ATTACK, 0), urgent=False, wrath=False):
    monkeypatch.setitem(VISIBLE_AGE, KIND, 0.30)
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    policy = HeuristicPolicy()

    def choose(*args):
        policy._throw_due = urgent
        return action

    monkeypatch.setattr(policy, "_choose", choose)
    if wrath:
        monkeypatch.setattr(policy._wrath, "live", lambda now: True)
        monkeypatch.setattr(policy._wrath, "strikes", lambda *args: 0)
    obs = {"hero": dict(HERO), "room": {"name": "C_Boss01", "depth": 36, "combat": True},
           "screen": "InGameUI", "view": VIEW, "enemies": []}
    if mark:
        obs["groundWarnings"] = [mark]
    return tuple(policy.act(obs)[:2])


def test_steps_off_an_imminent_mark_when_walking_can_clear_it(monkeypatch):
    assert act(monkeypatch) == (0, ATTACK)
    assert act(monkeypatch, warning(0.6, x=7400)) == (0, ATTACK)
    movement, button = act(monkeypatch, warning(0.60, y=8860))
    assert movement and button == IDLE


def test_uses_dash_when_walking_would_leave_too_late(monkeypatch):
    movement, button = act(monkeypatch, warning(0.63))
    assert movement and button == DASH


def test_walk_turns_before_entering_a_mark_about_to_strike(monkeypatch):
    action = (1, IDLE, 0)
    assert act(monkeypatch, action=action) == (1, IDLE)
    move, button = act(monkeypatch, warning(0.52, x=6790), action=action)
    assert move != 1 and button == IDLE


@pytest.mark.parametrize("priority", [{"urgent": True}, {"wrath": True}, {"action": (1, DASH, 0)}])
def test_existing_emergency_keeps_priority(monkeypatch, priority):
    assert act(monkeypatch, warning(0.63))[1] == DASH
    assert act(monkeypatch, warning(0.63), **priority) == act(monkeypatch, **priority)
