"""The checked combat approach through the spear passage in C_Combat06."""

import pytest

from agent.env.actions import IDLE
from agent.env.navigation import MAX_SPEAR_GAP_SEARCH_HOLDS, CombatApproach
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy


def spear(**fields):
    return {"name": "PhalanxTrap", "id": 7, "x": 120, "y": 0, "angle": 0, **fields}


def test_pending_widened_search_waits_at_the_gap_then_releases(monkeypatch):
    class Wall:
        lava_ids = ()

        def walk_clear(self, *args, **kwargs):
            return False

        def combat_search(self, *args, on_widen, **kwargs):
            on_widen()
            while True:
                yield planner.SEARCH_PENDING

    approach = CombatApproach()
    grid = Wall()
    monkeypatch.setattr(approach, "terrain_view", lambda obs: (("C_Combat06", 1), grid, (True, None)))
    obs = {"room": {"name": "C_Combat06", "combat": True}, "traps": [spear()]}
    enemy = {"id": 42, "x": 800, "y": 0}

    def move_at_gap():
        return approach.move(obs, (0, 0), enemy, 200, False, infer_stalls=False, spear_gap=True)

    for _ in range(MAX_SPEAR_GAP_SEARCH_HOLDS):
        assert move_at_gap() == 0
    assert move_at_gap() is None


@pytest.mark.parametrize("room,fired,escapes", [
    ("C_Combat06", 0.16, False),
    ("C_Combat06", 0.15, True),
    ("C_Combat02", 0.16, True),
])
def test_exit_yields_to_crossing_only_after_the_drawn_spear(room, fired, escapes):
    policy = HeuristicPolicy()
    obs = {"room": {"name": room, "depth": 1, "combat": True},
           "hero": {"x": 240, "y": 0, "angle": 0},
           "traps": [spear(firedAgo=fired)], "elapsed_frames": 2}
    policy.act(obs)
    assert (policy.escape_reason is not None and policy.escape_reason[0] == "spear") == escapes


@pytest.mark.parametrize("room,extra,expected", [
    ("C_Combat06", {}, 1),
    ("C_Combat06", {"disabled": True}, 3),
    ("C_Combat02", {}, 3),
])
def test_pickup_does_not_turn_the_hero_back_near_the_gap(monkeypatch, room, extra, expected):
    monkeypatch.setattr(planner, "load", lambda _: None)
    obs = {
        "hero": {"x": 0, "y": 0, "angle": 0, "hp": 100, "castAmmo": 0,
                 "traits": [{"name": "DionysusRangedTrait"}]},
        "room": {"name": room, "depth": 1, "combat": True},
        "view": {"x": 0, "y": 0, "halfWidth": 1000, "halfHeight": 550},
        "elapsed_frames": 2,
        "enemies": [{"id": 42, "name": "Thug", "x": 400, "y": 0, "hpFrac": 1, "los": True}],
        "pickups": [{"id": 10, "name": "AmmoPack", "x": 0, "y": -230}],
        "traps": [spear(**extra)],
    }
    assert tuple(HeuristicPolicy().act(obs))[:2] == (expected, IDLE)
