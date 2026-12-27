"""The armoured Pest's thrown bombs (handoff 275)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.pest_bombs import AIMED, HALF_X, HALF_Y, PestBombs, flight

VISIT = ("D_Nowhere", 46)


def thrown(ago=0.1, distance=625.0, **kwargs):
    bombs = PestBombs()
    bombs.observe(VISIT, 1.0, lambda at: (0.0, 0.0), [(5, (distance, 0.0), ago)], **kwargs)
    return bombs


def test_it_comes_down_where_he_stood():
    bombs = thrown()
    lands = -0.1 + flight(625)  # 1.4 s from now
    assert bombs.strikes(1.0, lambda at: (0.0, 0.0), lands + 0.01) == 1
    assert bombs.strikes(1.0, lambda at: (0.0, 0.0), lands - 0.01) == 0
    assert bombs.strikes(1.0, lambda at: (HALF_X + 1, 0.0), 2) == bombs.strikes(1.0, lambda at: (0.0, HALF_Y + 1), 2) == 0
    assert bombs.strikes(1.0, lambda at: (0.0, 0.0), 2, (lands - 0.1, lands + 0.1)) == 0
    assert bombs.live(1.0 + lands - 0.01) and not bombs.live(1.0 + lands + 0.01)


def test_the_flight_of_the_recorded_hits():
    """Live117 to live119: distance, and seconds from the throw to the hit."""
    for distance, seconds in ((1066, 1.95), (493, 1.358), (679, 1.573), (333, 1.162), (428, 1.31), (390, 1.259),
                              (785, 1.689), (501, 1.376)):
        assert flight(distance) == pytest.approx(seconds, abs=0.031)


def test_it_is_aimed_at_where_he_was_a_little_before_the_throw():
    bombs = PestBombs()
    bombs.observe(VISIT, 1.0, lambda at: (540.0 * at, 0.0), [(5, (900.0, 600.0), 0.1)])
    there = 540.0 * (0.9 - AIMED)
    assert bombs.strikes(1.0, lambda at: (there + HALF_X - 1, 0.0), 2) == 1
    assert bombs.strikes(1.0, lambda at: (there + HALF_X + 1, 0.0), 2) == 0


def test_one_throw_is_one_bomb_and_a_pair_is_two():
    bombs = thrown()
    bombs.observe(VISIT, 1.1, lambda at: (0.0, 0.0), [(5, (600.0, 0.0), 0.2)])
    assert bombs.strikes(1.1, lambda at: (0.0, 0.0), 2) == 1
    bombs.observe(VISIT, 1.2, lambda at: (0.0, 0.0), [(5, (600.0, 0.0), 0.05)])
    assert bombs.strikes(1.2, lambda at: (0.0, 0.0), 2) == 2


def test_an_old_shot_a_missing_one_and_another_room_give_none():
    assert not thrown(ago=0.6).live(1.0) and not thrown(ago=None).live(1.0)
    bombs = thrown()
    bombs.observe(("D_Elsewhere", 47), 1.1, lambda at: (0.0, 0.0), [])
    assert not bombs.live(1.1)


def frame(t, x, y, name, **pest):
    return {"room": {"name": "D_Nowhere", "depth": 46, "combat": True, "biome": "Styx"}, "screen": "InGameUI",
            "hud": True, "hero": {"x": x, "y": y, "angle": 0, "hp": 100, "maxHp": 100, "castAmmo": 0, "traits": []},
            "enemies": [{"id": 5, "name": name, "x": 500.0, "y": 0.0, "los": True, "hpFrac": 1.0, "angle": 180, **pest},
                        {"id": 6, "name": "Crawler", "x": 150.0, "y": 0.0, "los": True, "hpFrac": 1.0, "angle": 180}],
            "doors": [], "traps": [], "breakables": [], "elapsed_frames": 2,
            "view": {"x": x, "y": y, "halfWidth": 1066, "halfHeight": 600}, "camera": {"time": t}}


def fight(name):
    """Whether the bomb thrown at 0.2 s finds him, and what he did."""
    policy, x, y, buttons, place = HeuristicPolicy(), 0.0, 0.0, [], None
    for k in range(18):
        t = 0.1 * k
        if k == 0:
            place = x, y
        shot = {"firedAgo": round(t - 0.2, 2)} if k >= 2 else {}
        if t >= 0.2 + flight(500):
            break
        move, button, _ = map(int, policy.act(frame(t, x, y, name, **shot)))
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
        buttons.append(button)
        if move and button in (IDLE, DASH):
            dx, dy = combat_direction(move - 1)
            step = 300 if button == DASH else 54
            x, y = x + step * dx, y + step * dy
    return ((x - place[0]) / 349) ** 2 + ((y - place[1]) / 164) ** 2 <= 1, buttons


def test_he_is_gone_when_it_comes_down_and_swings_until_then():
    hit, buttons = fight("ThiefImpulseMineLayer")
    assert not hit and ATTACK in buttons
    assert fight("SomeoneElse")[0]
