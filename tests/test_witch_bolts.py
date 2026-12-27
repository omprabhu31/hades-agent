"""Bolts of elite Witches as moving points, and the walk that meets the fewest (handoff 294)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.witch_bolts import BARREL, SPEED, WitchBolts

CHARGE = "EnemyWretchCasterAttackCharge"
WAYS = {choice: combat_direction(choice - 1) for choice in range(1, 9)}


def flight(*volleys):
    """Bolts of Witches at (x, y), each facing him at (0, 0), whose charge began `ago` seconds before."""
    bolts = WitchBolts()
    for key, (x, y, ago) in enumerate(volleys):
        bolts.observe(key, 10.0 - ago, (x, y), math.atan2(y, -x), 0.0, None)
    return bolts.flying(10.0)


def step(bolts, move=0, swing=False, goal=(1.0, 0.0), clear=lambda choice, far: True, dash=None, dodging=False):
    return WitchBolts.step(bolts, (0.0, 0.0), WAYS, move, swing, goal, clear, dash, dodging)


def test_a_drawn_charge_is_three_bolts_to_come():
    bolts = flight((400, 0, 0.0))
    assert sorted({round(wait, 2) for *_, wait in bolts}) == [0.25, 0.4, 0.55]
    assert len(bolts) == 15
    for x, y, angle, _ in bolts:
        assert math.dist((x, y), (400, 0)) == pytest.approx(BARREL)
        assert abs(math.degrees(math.remainder(angle - math.pi, math.tau))) <= 10


def test_a_bolt_flies_on_until_its_range_ends():
    first = min(x for x, *_ in flight((400, 0, 0.45)))
    assert first == pytest.approx(400 - BARREL - 0.2 * SPEED)
    assert len(flight((400, 0, 2.3))) == 10  # the first of the three has gone its 1200
    assert not flight((400, 0, 3.0))


def test_a_release_seen_without_its_charge_starts_the_volley_there():
    bolts = WitchBolts()
    bolts.observe(1, 10.0, (400, 0), math.pi, None, 0.1)
    assert sorted({round(wait, 2) for *_, wait in bolts.flying(10.0)}) == [0.0, 0.05, 0.2]
    bolts.observe(1, 10.1, (390, 0), math.pi, None, 0.02)  # its next bolt, not a new volley
    assert len(bolts.flying(10.1)) == 15


def test_a_second_charge_is_a_new_volley():
    bolts = WitchBolts()
    bolts.observe(1, 10.0, (400, 0), math.pi, 0.0, None)
    bolts.observe(1, 10.1, (400, 0), math.pi, 0.1, None)  # the same
    assert bolts._volleys[1][0] == pytest.approx(10.0)
    bolts.observe(1, 12.5, (400, 0), math.pi, 0.05, None)
    assert bolts._volleys[1][0] == pytest.approx(12.45)


def test_he_does_not_stand_in_the_crossfire():
    """live120, A_Combat05: 0.65 s without an order between three Witches, five bolts hit."""
    move, dash = step(flight((330, 340, 0.2), (300, -130, 0.1), (70, -270, 0.3)))
    assert move and not dash


def test_he_goes_across_the_line_of_one():
    move, _ = step(flight((500, 0, 0.1)), move=1)
    assert abs(WAYS[move][1]) > 0.4


def test_with_no_way_open_he_stops_short_of_her_line():
    shut = lambda choice, far: False  # noqa: E731
    assert step(flight((250, -200, 0.1)), move=1, clear=shut) in (None, (0, False))
    assert step(flight((250, -200, 0.1)), move=0, clear=shut) is None


def test_bolts_that_pass_him_by_change_nothing():
    away = WitchBolts()
    away.observe(1, 10.0, (500, 0), 0.0, 0.0, None)  # she faces the other way
    assert step(away.flying(10.0), move=1) is None
    assert step(away.flying(10.0), move=4) is None  # nor his way round a wall, away from his goal


def test_he_strikes_on_unless_the_bolts_cost_more():
    assert step(flight((900, 0, 0.0)), swing=True) is None
    assert step(flight((330, 340, 0.2), (300, -130, 0.1), (70, -270, 0.3)), swing=True) is not None


def test_a_dash_when_no_walk_helps():
    crossfire = flight((160, 0, 0.3), (-160, 0, 0.3), (0, 160, 0.3), (0, -160, 0.3))
    assert step(crossfire, dash=300.0)[1]
    assert not step(crossfire)[1]
    assert not (step(flight((800, 0, 0.0)), dash=300.0) or (0, False))[1]


def test_no_walk_or_dash_into_a_shut_way():
    crossfire = flight((160, 0, 0.3), (-160, 0, 0.3), (0, 160, 0.3), (0, -160, 0.3))
    open_ = {2, 6}
    for dash in (None, 300.0):
        found = step(crossfire, clear=lambda choice, far: choice in open_, dash=dash)
        assert found is None or found[0] in open_


def test_on_his_way_out_of_another_shot_he_does_not_stop():
    ahead = WitchBolts()
    ahead.observe(1, 9.7, (250, -200), -math.pi / 2, 0.0, None)  # her bolts cross his way ahead
    bolts = ahead.flying(10.0)
    found = step(bolts, move=1, dodging=True, clear=lambda choice, far: choice == 1)
    assert found is None or found[0] == 1


# Through act().

def witch(ident, x, y, *, name="LightRangedElite", charge=None, fired=None):
    enemy = {"id": ident, "name": name, "x": x, "y": y, "angle": math.degrees(math.atan2(y, -x)), "hpFrac": 1.0, "los": True}
    if charge is not None:
        enemy["windup"] = {"kind": "pose", "name": CHARGE, "ago": charge}
    if fired is not None:
        enemy["firedAgo"] = fired
    return enemy


def obs(*enemies, room="A_Combat10"):
    return {"room": {"name": room, "depth": 9, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0, "hp": 100, "castAmmo": 0},
            "hud": {}, "enemies": list(enemies), "traps": [], "breakables": [], "doors": [], "shots": [], "elapsed_frames": 2}


@pytest.mark.parametrize("room, flight_", [("A_Combat10", 1), ("B_Combat03", 1), ("A_Boss01", 0)])
def test_the_furies_rooms_keep_the_lanes(room, flight_):
    policy = HeuristicPolicy()
    policy.act(obs(witch(1, 500, 0), room=room))
    policy.act(obs(witch(1, 500, 0, charge=0.05), room=room))
    assert len(policy._witch_flight._volleys) == flight_
    assert len(policy._witch_volleys) == len(policy._witch_charges) == 1 - flight_


def test_ordinary_witches_have_their_own_rows():
    policy = HeuristicPolicy()
    policy.act(obs(witch(1, 500, 0, name="LightRanged", charge=0.05)))
    assert not policy._witch_flight._volleys


def test_a_new_room_forgets_the_bolts():
    policy = HeuristicPolicy()
    policy.act(obs(witch(1, 500, 0, charge=0.05)))
    policy.act(obs(room="A_Combat11"))
    assert not policy._witch_flight._volleys


def test_he_moves_on_when_three_witches_have_thrown():
    policy = HeuristicPolicy()
    policy.act(obs(witch(1, 330, 340), witch(2, 300, -130), witch(3, 70, -270)))
    moves = []
    for now in (0.05, 0.15, 0.25):
        moves.append(int(policy.act(obs(witch(1, 330, 340, charge=now), witch(2, 300, -130, charge=now),
                                        witch(3, 70, -270, charge=now)))[0]))
    assert all(moves)


@pytest.mark.parametrize("button", [CAST, DASH])
def test_casts_and_dashes_are_kept(button):
    policy = HeuristicPolicy()
    view = obs(witch(1, 330, 340, charge=0.2), witch(2, 300, -130, charge=0.2))
    policy.act(view)
    assert policy._witch_bolt_step((1, button, 0), view, (0.0, 0.0), [], []) == (1, button, 0)


def test_he_closes_in_on_four_witches_out_of_step():
    """live082: dodging every charge of four Witches left him no step towards any of them.

    The rhythm of live120: a volley of each every 2.6 s."""
    policy, hero, nearest = HeuristicPolicy(), [0.0, 0.0], 9999.0
    places = [(700, -300), (700, -100), (700, 100), (700, 300)]
    for index in range(60):
        now = index * 0.1
        enemies = []
        for ident, (x, y) in enumerate(places):
            begun = (now + ident * 0.65) % 2.6
            enemy = witch(ident, x - hero[0], y - hero[1], charge=begun if begun < 0.25 else None,
                          fired=round((begun - 0.25) % 0.15, 2) if 0.25 <= begun < 0.65 else None)
            enemies.append(enemy | {"x": x, "y": y})
        view = obs(*enemies)
        view["hero"] |= {"x": hero[0], "y": hero[1]}
        move, button, _ = map(int, policy.act(view))
        if button == ATTACK:
            break
        dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
        far = 300 if button == DASH else 54
        hero = [hero[0] + far * dx, hero[1] + far * dy]
        nearest = min(math.dist(hero, place) for place in places)
    assert button == ATTACK and nearest <= 240, (index, hero)


def test_idle_is_not_an_answer_to_a_shut_way():
    """With every way shut his own action stands."""
    policy = HeuristicPolicy()
    view = obs(witch(1, 330, 340, charge=0.2))
    policy.act(view)
    policy._stall_headings = set(range(1, 9))
    policy._protective_dash = False
    assert policy._witch_bolt_step((0, IDLE, 0), view, (0.0, 0.0), [], []) == (0, IDLE, 0)


def test_pinned_he_tries_other_ways():
    """A heading that does not move him is left for another; he never just stands there."""
    policy, tried, last, row = HeuristicPolicy(), set(), 0, 0
    for index in range(60):
        begun = index * 0.1 % 2.6
        enemy = witch(1, 400, 0, charge=begun if begun < 0.25 else None,
                      fired=round((begun - 0.25) % 0.15, 2) if 0.25 <= begun < 0.65 else None)
        move, button, _ = map(int, policy.act(obs(enemy, room="B_Combat09")))
        row = row + 1 if move == last else 1
        last = move
        tried.add(move)
        assert move and row <= 4
    assert len(tried) >= 6
