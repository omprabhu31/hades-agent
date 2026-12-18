"""Skull-Crusher touchdown escapes (handoff 150).

The drawn FallingCrusherShadow precedes an elliptical blast: radius 420 for
the Elite (380 regular), y scaled by 0.6. Escapes are ranked by how far out
of that ellipse a dash lands, and the footprint is kept until the blast lands.
"""
import math

import numpy as np
import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, combat_direction
from agent.policy import HeuristicPolicy


def crusher(dx, dy, *, ago=0.03, name="CrusherUnitElite", shadow=True, room="B_MiniBoss01"):
    obs = {
        "hero": {"x": 100, "y": 200, "angle": 0, "hp": 100, "castAmmo": 0},
        "enemies": [{"x": 100 + dx, "y": 200 + dy, "id": 2, "name": name}],
        "room": {"name": room, "depth": 20, "combat": True},
    }
    if shadow:
        obs["enemies"][0]["windup"] = {"kind": "fx", "name": "FallingCrusherShadow", "ago": ago}
    return obs


def test_shadow_underfoot_dashes_north_not_away_from_the_offset():
    # The old circle dashed west, away from the Crusher 40 units east, and
    # landed at an elliptical 340, inside the 420 blast. North lands at 503.
    np.testing.assert_array_equal(HeuristicPolicy(infer_stalls=False).act(crusher(40, 0)), [3, DASH, 0])


def test_shadow_north_dashes_south():
    np.testing.assert_array_equal(HeuristicPolicy(infer_stalls=False).act(crusher(0, -60)), [7, DASH, 2])


def test_east_west_edge_of_the_elite_blast_still_escapes():
    # 400 units east of the Elite: outside the old 380 circle (the hero
    # held there and was hit at 403-412 live) but inside the 420 ellipse.
    np.testing.assert_array_equal(HeuristicPolicy(infer_stalls=False).act(crusher(-400, 0)), [1, DASH, 4])


@pytest.mark.parametrize(("name", "dy", "expected"), [
    # 300 north is an elliptical 500: past the Elite's 460 guard, so hold.
    ("CrusherUnitElite", -300, [0, IDLE, 2]),
    # 230 north of a regular Crusher (383) is inside its 380 + 40 guard.
    ("CrusherUnit", -230, [7, DASH, 2]),
    # 260 north of a regular Crusher (433) is past its guard: hold.
    ("CrusherUnit", -260, [0, IDLE, 2]),
])
def test_guard_uses_the_blast_ellipse(name, dy, expected):
    np.testing.assert_array_equal(HeuristicPolicy(infer_stalls=False).act(crusher(0, dy, name=name)), expected)


def test_footprint_outlasts_the_drawn_shadow_until_the_blast_lands():
    policy = HeuristicPolicy(infer_stalls=False)
    actions = [policy.act(crusher(40, 0, ago=0.4)).tolist()]
    # The shadow fx ends at 0.5 s; the blast lands up to 0.73 s after onset
    # and is guarded to 0.8 s.
    for _ in range(4):
        actions.append(policy.act(crusher(40, 0, shadow=False)).tolist())
    assert actions[0] == [3, DASH, 0]
    assert all(button == IDLE and move for move, button, _ in actions[1:])
    # Past the remembered landing time the Crusher is an ordinary target.
    assert policy.act(crusher(40, 0, shadow=False))[1] == ATTACK


def test_footprint_is_forgotten_in_another_room():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(crusher(40, 0, ago=0.4))
    assert policy.act(crusher(40, 0, shadow=False, room="B_Combat05"))[1] == ATTACK


def test_one_dash_per_shadow_then_walks_out():
    policy = HeuristicPolicy(infer_stalls=False)
    first = policy.act(crusher(40, 0, ago=0.0))
    second = policy.act(crusher(40, 0, ago=0.1))
    np.testing.assert_array_equal(first, [3, DASH, 0])
    assert second[1] == IDLE and second[0] in (2, 3, 4)


def test_shadow_seen_while_petrified_is_escaped_after_the_stone_breaks():
    policy = HeuristicPolicy(infer_stalls=False)
    stone = crusher(40, 0, ago=0.1)
    stone["hero"]["petrified"] = True
    # The petrify escape presses are unchanged.
    np.testing.assert_array_equal(policy.act(stone), [0, ATTACK, 0])
    # The fx ends while the hero is still inside the pending blast. Before the
    # fix the first mobile decision walked west, deeper into it.
    np.testing.assert_array_equal(policy.act(crusher(40, 0, shadow=False)), [3, DASH, 0])


def _lands_in_blast(action, dy):
    move = int(action[0])
    if not move:
        return False
    ux, uy = combat_direction(move - 1)
    stride = 300 if action[1] == DASH else COMBAT_GUARD_STEP
    return math.hypot(ux * stride, (uy * stride - dy) / 0.6) <= 460


def test_walk_after_the_shadow_never_enters_the_remembered_blast():
    # 301 south of the Elite: past the hold band, so combat steers. Before the
    # fix it walked north, 54 units to an elliptical 412 (inside 420).
    policy = HeuristicPolicy(infer_stalls=False)
    actions = [policy.act(crusher(0, -301, ago=0.2))]
    actions += [policy.act(crusher(0, -301, shadow=False)) for _ in range(3)]
    assert all(not _lands_in_blast(action, -301) for action in actions)
    assert any(action[0] for action in actions)  # it still moves, round the blast


def test_swings_continue_beside_a_remembered_blast():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = crusher(0, -301, ago=0.2)
    obs["enemies"].append({"x": 180, "y": 200, "id": 5, "name": "BloodlessNaked"})
    action = policy.act(obs)
    assert action[1] == ATTACK and not _lands_in_blast(action, -301)


def test_guard_keeps_a_lava_exit_rather_than_standing_in_magma():
    # Codex re-check: with every replacement heading refused, a hero leaving
    # lava keeps its exit instead of holding in the pool.
    policy = HeuristicPolicy(infer_stalls=False)
    obs = crusher(0, -301, ago=0.2)
    policy.act(obs)
    position = (obs["hero"]["x"], obs["hero"]["y"])
    north = 3
    assert not policy._touchdown_step_safe(position, north, IDLE)
    policy._failed_moves = set(range(1, 9))  # no replacement heading passes
    policy._leaving_lava = False
    assert policy._guard_touchdowns(obs, position, north, IDLE) == (0, IDLE)
    policy._leaving_lava = True
    assert policy._guard_touchdowns(obs, position, north, IDLE) == (north, IDLE)
