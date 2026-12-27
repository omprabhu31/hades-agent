"""The Adamant Rail in hand: shoots from where he stands, lets go to reload, throws bombs (handoff 295)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, IDLE, SPECIAL, SECTOR_ANGLE
from agent.policy import HeuristicPolicy
from agent.policy.rail import RAIL, Rail, bomb_covers


def enemy(ident, x, y, **more):
    return {"id": ident, "name": "HeavyMelee", "x": x, "y": y, "angle": 180.0, "hpFrac": 1.0, "los": True} | more


def obs(*enemies, rounds=12, weapon=RAIL, **hero):
    return {"room": {"name": "A_Combat10", "depth": 5, "combat": True}, "hud": True,
            "hero": {"x": 0, "y": 0, "angle": 0, "hp": 100, "castAmmo": 0, "weapon": weapon, "gunAmmo": rounds} | hero,
            "enemies": list(enemies), "traps": [], "breakables": [], "doors": [], "shots": [], "elapsed_frames": 2}


def presses(policy, *views):
    return [tuple(map(int, policy.act(view))) for view in views]


def settled(view):
    """Past the first decisions of a room, with the bomb just thrown."""
    policy = HeuristicPolicy()
    policy.act(obs(rounds=12))
    policy._rail.bomb_at = policy._game_now
    return policy


def test_he_holds_the_trigger_from_far_off_and_lets_go_when_it_is_empty():
    far = enemy(1, 500, 0)
    policy = settled(far)
    got = presses(policy, *[obs(far, rounds=n) for n in (12, 9, 6, 3, 1, 0, 0)])
    assert [button for _, button, _ in got] == [ATTACK] * 5 + [IDLE] * 2
    assert not any(move for move, *_ in got[:5])
    assert all(aim == 0 for *_, aim in got[:5])
    assert presses(policy, obs(far, rounds=12))[0][1] == ATTACK


def test_the_sword_is_played_as_before():
    policy = settled(None)
    got = presses(policy, *[obs(enemy(1, 500, 0), weapon="SwordWeapon", rounds=None)] * 4)
    assert all(button != ATTACK and button != SPECIAL for _, button, _ in got) and any(move for move, *_ in got)


def test_a_bomb_as_soon_as_it_is_ready_and_one_press_each():
    policy = HeuristicPolicy()
    policy.act(obs())
    near = enemy(1, 300, 0), enemy(2, 380, 60)
    buttons = [button for _, button, _ in presses(policy, *[obs(*near)] * 20)]
    at = [index for index, button in enumerate(buttons) if button == SPECIAL]
    assert len(at) == 2 and at[1] - at[0] >= 15
    assert buttons[at[0] + 1] == ATTACK


def test_the_bomb_goes_where_most_stand():
    policy = HeuristicPolicy()
    policy.act(obs())
    move, button, aim = presses(policy, obs(enemy(1, 500, 0), enemy(2, 0, 300), enemy(3, 60, 340), enemy(4, -60, 320)))[0]
    assert (move, button) == (0, SPECIAL) and aim * SECTOR_ANGLE == pytest.approx(3 * math.pi / 2)


@pytest.mark.parametrize("blind", [{"los": False}, {"invulnerable": True}, {"far": 900}])
def test_no_shot_at_whom_it_cannot_reach(blind):
    blind = dict(blind)
    policy = settled(None)
    move, button, _ = presses(policy, obs(enemy(1, blind.pop("far", 500), 0, **blind)))[0]
    assert button not in (ATTACK, SPECIAL)


def test_a_shield_that_faces_him_is_not_shot_at_while_another_stands_open():
    shield, other = enemy(1, 300, 0, name="ShadeShieldUnit"), enemy(2, 0, -500)
    assert presses(settled(None), obs(shield, other))[0] == (0, ATTACK, 2)
    assert presses(settled(None), obs(shield | {"angle": 0.0}))[0][1:] == (ATTACK, 0)


def test_reloading_he_casts_or_backs_off():
    policy = settled(None)
    assert presses(policy, obs(enemy(1, 400, 0), rounds=0, castAmmo=1))[0][1] == CAST
    move, button, _ = presses(settled(None), obs(enemy(1, 250, 0), rounds=0))[0]
    assert button == IDLE and move in (4, 5, 6)
    assert presses(settled(None), obs(enemy(1, 550, 0), rounds=0))[0][:2] == (0, IDLE)


def test_the_clock_stands_in_when_the_rounds_are_not_drawn():
    rail, now, fired = Rail(), 0.0, []
    for _ in range(60):
        firing = rail.loaded(now, None)
        rail.note(now, firing)
        fired.append(firing)
        now += 0.1
    first = fired.index(False)
    assert 16 <= first <= 18 and 10 <= fired[first:].index(True) <= 12


def test_a_bomb_or_a_pause_does_not_fill_the_magazine_on_the_clock():
    rail, now, buttons = Rail(), 0.0, []
    for step in range(40):
        firing = step % 5 != 4 and rail.loaded(now, None)
        rail.note(now, firing)
        buttons.append(firing)
        now += 0.1
    longest = max(len(run) for run in "".join("x" if on else "." for on in buttons).split("x"))
    assert longest >= 10  # he does stop to reload


def test_what_a_bomb_covers():
    assert bomb_covers(300, 0, 0.0, 300) and bomb_covers(300, -150, 0.0, 300) and not bomb_covers(300, -220, 0.0, 300)
    assert bomb_covers(0, -300, math.pi / 2, 300) and not bomb_covers(0, 300, math.pi / 2, 300)
