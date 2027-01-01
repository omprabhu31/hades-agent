"""419: casts that never take anything off an enemy give way to the sword for a while."""
import pytest

from agent.env.actions import ATTACK, CAST
from agent.macro import planner
from agent.policy import heuristic
from agent.policy.heuristic import HeuristicPolicy

VAIN = heuristic._CASTS_IN_VAIN


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda room: None)


def fight(seconds, *, room="D_Mini09", boss=False, hurt_every=None, next_room_at=None, walks=False):
    """(time, button, distance) of each look at one foe 410 units to the left, each cast landing in front of it."""
    policy, ammo, armour, throws, rows = HeuristicPolicy(), 3, 1.0, 0, []
    now, x = 0.0, 6956.0
    while now < seconds:
        depth = 47 if next_room_at is not None and now >= next_room_at else 46
        obs = {"room": {"name": room, "depth": depth, "combat": True}, "screens": [], "elapsed_frames": 2,
               "hero": {"x": x, "y": 8182.0, "angle": 180, "hp": 125, "maxHp": 200, "castAmmo": ammo,
                        "castAmmoMax": 3, "weapon": "SwordWeapon", "traits": []},
               "view": {"x": 6956.0, "y": 8182.0, "halfWidth": 960, "halfHeight": 540},
               "enemies": [{"id": 1, "name": "HeavyRangedForkedElite", "x": 6546.0, "y": 8182.0, "angle": 0,
                            "los": True, "armorFrac": armour, "boss": boss}],
               "doors": [], "traps": [], "spawns": [], "pickups": []}
        movement, button, _ = policy.act(obs)
        rows.append((policy._game_now, int(button), x - 6546.0))
        if walks and throws >= VAIN and button != CAST:  # until then the beams keep him off
            x += {5: -540, 1: 540}.get(int(movement), 0) * (policy._game_now - now)
        now = policy._game_now
        ammo = 3
        if button == CAST:
            ammo, throws = 2, throws + 1
            if hurt_every and throws % hurt_every == 0:
                armour = round(armour - 0.01, 2)
    return rows


def thrown(rows):
    return [now for now, button, _ in rows if button == CAST]


def test_he_closes_in_after_eight_casts_in_vain():
    rows = fight(12, walks=True)
    last = thrown(rows)[-1]
    assert len(thrown(rows)) == VAIN and last < 6
    reached = next(now for now, button, distance in rows if button == ATTACK and distance < 200)
    assert last < reached < last + 2


def test_he_tries_casts_again_later():
    casts = thrown(fight(40))
    pauses = [b - a for a, b in zip(casts, casts[1:])]
    assert max(pauses[:VAIN - 1]) < 2
    assert heuristic._CASTS_OFF_SECONDS <= pauses[VAIN - 1] <= heuristic._CASTS_OFF_SECONDS + 1


@pytest.mark.parametrize("how", [{"hurt_every": VAIN - 1}, {"boss": True}, {"room": "B_Combat02"}])
def test_he_goes_on_casting(how):
    casts = thrown(fight(25, **how))
    assert len(casts) > 2 * VAIN and max(b - a for a, b in zip(casts, casts[1:])) < 3


def test_the_next_room_starts_afresh():
    casts = thrown(fight(16, next_room_at=12))
    assert len([now for now in casts if now < 12]) == VAIN
    assert min(now for now in casts if now >= 12) < 13.5
