"""A blocked walk can give way to a dry dash into sword reach."""

import pytest

from agent.env.actions import DASH, IDLE
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy


def scene(monkeypatch, *, lava_x=800, shot=True):
    grid = planner.RoomGrid({
        "room": "B_Combat10",
        "blocking_polygons": [],
        "gap_polygons": [],
        "lava_polygons": [{"id": 1, "vertices": [
            (lava_x, -40), (lava_x + 50, -40), (lava_x + 50, 40), (lava_x, 40)
        ]}],
        "anchors": {10: (1000, 0)},
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "B_Combat10", "depth": 18, "combat": True},
        "doors": [{"id": 10, "x": 1000, "y": 0}],
        "hero": {"x": 0, "y": 0, "angle": 0, "hp": 100, "castAmmo": 0, "weapon": "SwordWeapon"},
        "enemies": [{"id": 1, "name": "SpreadShotUnitElite", "x": 425, "y": 0,
                     "angle": 180, "hpFrac": 1, "los": True}],
        "elapsed_frames": 2,
        "shots": [{"kind": "bolt", "x": 108, "y": -175, "direction": 270, "age": 0}] if shot else [],
    }
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy._combat_approach, "move", lambda *args, **kwargs: 1)
    return obs, policy


def test_blocked_walk_dashes_past_the_lane_into_sword_reach(monkeypatch):
    obs, policy = scene(monkeypatch)
    assert tuple(policy.act(obs)[:2]) == (1, DASH)
    assert policy.reflex_movement


def test_open_walk_keeps_the_dash_in_reserve(monkeypatch):
    obs, policy = scene(monkeypatch, shot=False)
    assert tuple(policy.act(obs)[:2]) == (1, IDLE)


@pytest.mark.parametrize("blocked", ["lava", "reach", "cooldown", "other_target"])
def test_a_blocked_walk_does_not_force_a_dash(monkeypatch, blocked):
    obs, policy = scene(monkeypatch, lava_x=250 if blocked == "lava" else 800)
    if blocked == "reach":
        obs["enemies"][0]["x"] = 510  # nominal landing in reach, short landing out of reach
    if blocked == "cooldown":
        monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", property(lambda self: False))
    if blocked == "other_target":
        obs["enemies"].append({"id": 2, "name": "SwarmerElite", "x": -150, "y": 0,
                               "angle": 0, "hpFrac": 1, "los": True})
    assert policy.act(obs)[1] != DASH
