"""Offline checks for early Elysium progression."""

import os
from pathlib import Path

import pytest

from agent.env.actions import ATTACK
from agent.env.observations import hazard_class
from agent.macro import planner
from agent.macro.rules import choose_door
from agent.policy import HeuristicPolicy


@pytest.mark.parametrize("name", [
    "C_Intro", "C_Combat01", "C_Combat02", "C_Combat03", "C_Story01", "C_Reprieve01",
    "C_Shop01", "C_MiniBoss01", "C_MiniBoss02", "C_MiniBoss03", "C_Boss01",
])
def test_elysium_walk_routes_from_entry(name):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load(name, runtime / "geometry")
    if grid is None:
        pytest.skip(f"requires {name} geometry")
    for target in grid.geometry["exits"].values():
        assert grid.plan(grid.geometry["entrances"][0], target, 120, approach=True,
                         door=True, allow_dash=False) is not None


def test_unknown_room_and_reward_have_generic_fallbacks(tmp_path):
    assert planner.load("Q_Unknown01", tmp_path) is None
    door = {"id": 1, "x": 50, "y": 0, "lit": True, "reward": "UnknownReward"}
    obs = {"room": {"name": "Q_Unknown01", "biome": "Unknown"}, "doors": [door]}
    assert choose_door(obs) == door


@pytest.mark.parametrize("name,kind", [
    ("ArcherTrap", "lane"), ("BlastCubeFusedRegenerating", "fuse"), ("BreakableElysium", "pot"),
])
def test_elysium_hazards_use_generic_navigation_classes(name, kind):
    assert hazard_class({"name": name}) == kind


def test_elysium_sword_prioritises_nearby_unarmed_shade():
    obs = {"room": {"name": "C_Combat01", "depth": 26, "combat": True},
           "hero": {"x": 0, "y": 0, "angle": 90}}
    obs["enemies"] = [
        {"id": 1, "name": "ShadeSwordUnit", "x": 100, "y": 0, "hpFrac": 1},
        {"id": 2, "name": "ShadeNakedElite", "x": 0, "y": -150, "armorFrac": 1},
    ]
    _, button, aim = HeuristicPolicy().act(obs)
    assert (button, aim) == (ATTACK, 2)
