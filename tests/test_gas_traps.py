"""The clouds of the Temple of Styx's gas traps (handoff 280)."""
import math
from pathlib import Path

import pytest
from test_snakestones import costs, policy_with_intent, scene

from agent.env.actions import DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.puddles import GasClouds

VISIT = ("D_Nowhere", 46)


def trap(ago=None, x=0.0, y=0.0, name="PoisonTrap", **kwargs):
    return {"id": 7, "name": name, "x": x, "y": y, **({"firedAgo": ago} if ago is not None else {}), **kwargs}


def test_the_cloud_grows_from_its_trap_and_is_gone_after_six_seconds():
    gas = GasClouds()
    gas.observe(VISIT, 1.0, [trap()])
    assert gas.zones(1.0) == []  # it has not gone off, as far as he saw
    gas.observe(VISIT, 2.0, [trap(0.1)])
    (place, first, _), = gas.zones(2.0)
    gas.observe(VISIT, 4.0, [trap()])  # the bridge tells for two seconds only
    (_, later, _), = gas.zones(4.0)
    assert place == (0.0, 0.0) and later - first == pytest.approx(150.0)
    assert gas.zones(7.5)[0][1] == pytest.approx(445.0)  # and no larger
    gas.observe(VISIT, 7.8, [trap()])
    assert gas.zones(7.8) == []


def test_only_gas_traps_count_and_only_in_their_room():
    gas = GasClouds()
    gas.observe(VISIT, 1.0, [trap(0.1, name="DartTrap"), trap(0.1, x=None)])
    assert gas.zones(1.0) == []
    gas.observe(VISIT, 1.0, [trap(0.1)])
    assert gas.zones(1.0)
    gas.observe(("D_Elsewhere", 47), 1.1, [])
    assert gas.zones(1.1) == []


def test_for_a_route_its_size_changes_only_now_and_then():
    gas = GasClouds()
    gas.observe(VISIT, 0.0, [trap(0.0)])
    assert len({gas.zones(k / 10, 100.0)[0][1] for k in range(50)}) <= 5
    assert all(gas.zones(k / 10, 100.0)[0][1] >= gas.zones(k / 10)[0][1] for k in range(50))


def fight(start, enemy, seconds=6.0):
    """His places from a trap's going off at (0, 0) on; the enemy stands still."""
    policy, (x, y), places = HeuristicPolicy(), start, []
    for step in range(round(seconds / 0.1)):
        t = 0.1 * step
        move, button, _ = map(int, policy.act({
            "room": {"name": "D_Nowhere", "depth": 46, "combat": True, "biome": "Styx"}, "screen": "InGameUI", "hud": True,
            "hero": {"x": x, "y": y, "angle": 0, "hp": 100, "maxHp": 100, "castAmmo": 0, "traits": []},
            "enemies": [{"id": 5, "name": "RatThug", "x": enemy[0], "y": enemy[1], "los": True, "hpFrac": 1.0, "angle": 180}],
            "doors": [], "traps": [trap(round(t, 2) if t < 2 else None)], "breakables": [], "elapsed_frames": 2,
            "interactables": [], "view": {"x": x, "y": y, "halfWidth": 1066, "halfHeight": 600}, "camera": {"time": t}}))
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
        places.append((t, (x, y)))
        if move:
            dx, dy = combat_direction(move - 1)
            x, y = x + dx * (300 if button == DASH else 54), y + dy * (300 if button == DASH else 54)
    return places


@pytest.mark.parametrize("start, enemy", [((-600.0, 0.0), (700.0, 0.0)), ((40.0, 0.0), (500.0, 0.0)), ((0.0, 90.0), (0.0, 0.0))])
def test_he_leaves_the_cloud_and_keeps_out_of_it(start, enemy):
    for t, (x, y) in fight(start, enemy):
        if 0.7 <= t <= 5.6:
            assert math.hypot(x, y / 0.58) >= min(425.0, 75 * t), t


def under_a_fan(monkeypatch, stands, move=0, cloud=None):
    """What he does who means to walk `move`, where standing under the beams costs `stands` burns."""
    policy = policy_with_intent(monkeypatch, move=move)
    costs(policy, monkeypatch, stands)
    monkeypatch.setattr(policy._gas, "zones", lambda now, step=0.0: [(cloud, 130.0, 0.58)] if cloud else [])
    return tuple(map(int, policy.act(scene(0.5, hero=(0, 0)))[:2]))


def test_the_way_out_of_a_fan_does_not_lead_into_gas(monkeypatch):
    way = under_a_fan(monkeypatch, 9)[0]
    assert way
    dx, dy = combat_direction(way - 1)
    other = under_a_fan(monkeypatch, 9, cloud=(dx * 260, dy * 260))[0]
    assert other and other != way


def test_under_a_fan_he_leaves_gas_and_enters_none(monkeypatch):
    for move in (1, 4):
        dx, dy = combat_direction(move - 1)
        assert under_a_fan(monkeypatch, 0, move) == (move, IDLE)
        assert under_a_fan(monkeypatch, 0, move, cloud=(dx * 180, dy * 180))[0] != move
        # Out of the cloud he stands in, the step he meant stays.
        assert under_a_fan(monkeypatch, 0, move, cloud=(-dx * 100, -dy * 60)) == (move, IDLE)


def test_the_way_to_a_pool_leads_round_the_cloud(monkeypatch):
    if not (Path(__file__).parents[1] / "runtime" / "geometry" / "D_Mini03.json").exists():
        pytest.skip("the room maps are not in the repository")
    at, place, ways = (7500.0, 8700.0), (6602.0, 8496.0), []
    for cloud in ([], [((7432.0, 8711.0), 160.0, 0.58)]):
        monkeypatch.setattr(GasClouds, "zones", lambda self, now, step=0.0: cloud)
        policy = HeuristicPolicy()
        obs = {"room": {"name": "D_Mini03", "depth": 40, "combat": True}, "hud": {}, "enemies": [], "traps": [],
               "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100, "maxHp": 200, "poisoned": True},
               "interactables": [{"id": 9, "kind": "curePool", "ready": True, "x": place[0], "y": place[1]}],
               "doors": [{"id": 549023, "x": 6857.4, "y": 8275.9}], "elapsed_frames": 2,
               "view": {"x": at[0], "y": at[1], "halfWidth": 1366, "halfHeight": 900}}
        policy.act(obs)
        ways.append(policy._way_to_pool(obs, at, obs["interactables"][0]))
    assert ways[0] and ways[1] != ways[0]
