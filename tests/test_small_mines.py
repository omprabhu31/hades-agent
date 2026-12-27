"""Wretched Pests' mines: no wall, and a dash at the blow (handoff 273)."""
import pytest

from agent.env.actions import DASH
from agent.macro import planner, walkgraph
from agent.policy import HeuristicPolicy


def mine(x, y, lit=False, name="BloodMine", id=1000001):
    return {"id": id, "name": name, "x": x, "y": y, **({"fusing": True} if lit else {})}


def frame(t, *mines, x=0.0, pest=700.0):
    return {"room": {"name": "A_Nowhere", "depth": 3, "combat": True, "biome": "Tartarus"}, "screen": "InGameUI",
            "hud": True, "hero": {"x": x, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 100, "castAmmo": 0, "traits": []},
            "enemies": [{"id": 5, "name": "ThiefMineLayer", "x": pest, "y": 0.0, "los": True, "hpFrac": 1.0,
                         "angle": 180}],
            "doors": [], "traps": [], "breakables": list(mines), "elapsed_frames": 2,
            "view": {"x": x, "y": 0.0, "halfWidth": 960, "halfHeight": 540}, "camera": {"time": t}}


@pytest.mark.parametrize("lit", (False, True))
def test_a_small_mine_closes_no_way(lit):
    obs = frame(0, mine(250, 0, lit))
    assert not list(planner.fuse_zones(obs)) and not list(walkgraph.hazard_zones(obs))
    other = frame(0, mine(250, 0, lit, name="ImpulseMine"))
    assert len(list(planner.fuse_zones(other))) == len(list(walkgraph.hazard_zones(other))) == 1
    barrel = frame(0, mine(250, 0, True, name="BlastCubeFused"))
    assert len(list(planner.fuse_zones(barrel))) == 1


def test_he_walks_up_to_a_field_of_unlit_mines():
    policy = HeuristicPolicy()
    field = [mine(280 + 40 * k, y, id=100 + 10 * k + n) for k in range(3) for n, y in enumerate((-90, 0, 90))]
    moves = [int(policy.act(frame(0.1 * k, *field))[0]) for k in range(4)]
    assert moves[-1] == 1  # east, straight at the Pest


def lit_for(seconds, *mines, policy=None):
    policy = policy or HeuristicPolicy()
    policy.act(frame(0.0, *(({**row, "fusing": None}) for row in mines)))
    out = []
    for k in range(1, round(seconds / 0.1) + 2):
        move, button, _ = map(int, policy.act(frame(0.1 * k, *mines)))
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
        out.append((policy._emergency_move and button == DASH, move))
    return out


def test_the_dash_comes_with_the_blow_and_not_before():
    """Seen lit at 0.1 s, the mine blows 0.92 to 1.0 s later; a dash is safe from 0.05 to 0.29 s."""
    dodges = [step for step, (dodge, _) in enumerate(lit_for(0.9, mine(60, 0, True))) if dodge]
    assert dodges and 0.70 - 1e-6 <= dodges[0] * 0.1 <= 0.85


def test_no_dash_outside_the_blast():
    assert not any(dodge for dodge, _ in lit_for(1.0, mine(0, 200, True)))  # 174 deep towards the south
    assert any(dodge for dodge, _ in lit_for(1.0, mine(0, 160, True)))


def test_each_mine_keeps_its_own_clock():
    policy = HeuristicPolicy()
    lit_for(0.3, mine(60, 0, True), policy=policy)
    first = policy._mines_lit[1000001]
    policy.act(frame(0.5, mine(60, 0, True), mine(-60, 0, True, id=1000002)))
    assert policy._mines_lit[1000001] == first and policy._mines_lit[1000002] > first
    for k in range(6, 40):
        policy.act(frame(0.1 * k))
    assert not policy._mines_lit
