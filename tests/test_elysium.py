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


def _catcher_room(catcher="FlurrySpawnerElite", distance=170, **shade):
    """The Soul Catcher to his right, a Shade above him."""
    enemies = [{"id": 2, "name": "ShadeNakedElite", "x": 0, "y": -120, "armorFrac": 1, "los": True, **shade}]
    if catcher:
        enemies.append({"id": 1, "name": catcher, "x": distance, "y": 0, "armorFrac": 0.8, "elite": True, "los": True})
    return {"room": {"name": "C_MiniBoss02", "depth": 31, "combat": True},
            "hero": {"x": 0, "y": 0, "angle": 0}, "enemies": enemies}


def test_the_endless_spawner_comes_before_the_shades_it_sends():
    """live114: 35 unarmed Shades killed in 140 s, the Soul Catcher still at 29%."""
    _, button, aim = HeuristicPolicy().act(_catcher_room())
    assert (button, aim) == (ATTACK, 0)


@pytest.mark.parametrize("shade", [
    {}, {"name": "ShadeSwordUnitElite", "angle": 270,
         "windup": {"name": "ShadeSword_AttackSwordOverHeadPreAttack", "ago": 0.3}},
], ids=["unarmed", "winding up"])
def test_he_walks_past_a_shade_in_reach_to_the_endless_spawner(shade):
    move, button, _ = HeuristicPolicy().act(_catcher_room(distance=700, **shade))
    assert button != ATTACK and move - 1 in (7, 0, 1)


@pytest.mark.parametrize("catcher", [None, "FlurrySpawner"], ids=["dead", "an ordinary one"])
def test_without_the_endless_spawner_a_near_unarmed_shade_still_comes_first(catcher):
    _, button, aim = HeuristicPolicy().act(_catcher_room(catcher))
    assert (button, aim) == (ATTACK, 2)
