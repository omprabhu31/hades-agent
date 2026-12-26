"""Round Theseus' shield to his back (handoff 231)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

SHIELD = 70.0  # degrees to each side of his facing, as in the game's data


def theseus(x=150.0, y=0.0, angle=180.0, **more):
    return {"id": 6, "name": "Theseus", "boss": True, "x": x, "y": y, "angle": angle, "hpFrac": 0.9, "los": True} | more


def bull(x, y):
    return {"id": 7, "name": "Minotaur", "boss": True, "x": x, "y": y, "angle": 0.0, "hpFrac": 0.9, "los": True}


def act(policy, *enemies, at=(0.0, 0.0), room="C_Boss01", view=0.0):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2,
        "view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}})))


def off(at, enemy):
    bearing = math.degrees(math.atan2(enemy["y"] - at[1], at[0] - enemy["x"]))
    return abs(math.remainder(bearing - enemy["angle"], 360))


def fight(ticks, *enemies, at=(0.0, 0.0), **where):
    """Walk as told; the buttons with how far off the middle of the shield he stood."""
    policy, (x, y), out = HeuristicPolicy(infer_stalls=False), at, []
    for _ in range(ticks):
        move, button, _ = act(policy, *enemies, at=(x, y), **where)
        out.append((button, off((x, y), enemies[0])))
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            x, y = x + 55 * ux, y + 55 * uy
    return out, (x, y)


@pytest.mark.parametrize("angle", [180.0, 150.0, 210.0, 120.0])
def test_he_goes_round_and_swings_only_past_the_shield(angle):
    out, end = fight(14, theseus(angle=angle))
    swings = [at for button, at in out if button in (ATTACK, SPECIAL, CAST)]
    assert swings and min(swings) > SHIELD
    assert math.dist(end, (150.0, 0.0)) < 260


def test_he_takes_the_nearer_side():
    for angle, down in ((140.0, True), (220.0, False)):  # facing up and to the left, then down
        _, end = fight(4, theseus(angle=angle))
        assert (end[1] > 0) == down


def test_beside_asterius_he_does_not_swing_at_the_shield():
    out, _ = fight(6, theseus(), bull(900.0, 0.0))
    assert all(at > SHIELD for button, at in out if button in (ATTACK, SPECIAL))
    out, _ = fight(6, theseus(angle=0.0), bull(900.0, 0.0))
    assert any(button in (ATTACK, SPECIAL) for button, _ in out)


def test_he_backs_off_from_an_aimed_spear():
    policy, x = HeuristicPolicy(infer_stalls=False), 0.0
    for tick in range(9):
        boss = theseus(windup={"name": "TheseusSpearThrow_Charge", "ago": tick * 0.11})
        move, button, _ = act(policy, boss, at=(x, 0.0))
        assert button == IDLE
        if move:
            x += 55 * combat_direction(move - 1)[0]
    assert 150 - x > 400


def test_only_in_his_room_and_only_in_view():
    policy = HeuristicPolicy(infer_stalls=False)
    row = [(150.0, 1, 0, theseus())]
    act(policy, theseus())
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, [], []) is not None
    act(policy, theseus(), view=-2000.0)
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, [], []) is None
    act(policy, theseus(), room="C_Combat01")
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, [], []) is None
