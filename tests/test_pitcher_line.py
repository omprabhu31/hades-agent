"""A Pitcher's two balls leave along the facing drawn before the throw (handoff 248)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.policy.heuristic import _HERO_SPEED, HeuristicPolicy

CHARGE = "Enemy_BloodlessPitcherAttack_Charge"


def _obs(pitcher, hero=(0.0, 0.0), room="B_Combat05"):
    return {"room": {"name": room, "depth": 18, "combat": True},
            "hero": {"x": hero[0], "y": hero[1], "angle": 0.0, "hp": 80, "maxHp": 150},
            "enemies": [pitcher], "elapsed_frames": 2}


def _pitcher(x, y, angle, name="BloodlessPitcher"):
    return {"id": 1, "name": name, "x": x, "y": y, "angle": angle % 360, "hpFrac": 1.0, "armorFrac": 1.0}


def _met(track, start, angle, curve):
    """Whether the ball meets him on his path, a list of (seconds after the throw, x, y)."""
    a, t, step = math.radians(angle), 0.0, 1 / 120
    x, y = start[0] + 65 * math.cos(a), start[1] - 65 * math.sin(a)
    while t < 1.35:
        (t0, x0, y0), (t1, x1, y1) = next(((p, q) for p, q in zip(track, track[1:]) if q[0] >= t), (track[-1],) * 2)
        part = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
        hx, hy = x0 + part * (x1 - x0), y0 + part * (y1 - y0)
        if math.hypot(hx - x, hy - y) < 50:
            return True
        if curve:
            turn = math.remainder(math.atan2(y - hy, hx - x) - a, math.tau)
            most = math.radians(5 + 75 * t) * step
            a += max(-most, min(most, turn))
        way = ((900 - 100 * t) if curve else (1650 - 450 * t)) * step
        x, y, t = x + way * math.cos(a), y - way * math.sin(a), t + step
    return False


def _play(policy, pitcher, aim, seconds=0.105):
    x = y = 0.0
    now, track, buttons, start = -0.5, [], [], (pitcher["x"], pitcher["y"])
    while now < 1.35:
        track.append((now, x, y))
        if now < 0:
            pitcher["windup"] = {"name": CHARGE, "ago": round(now + 0.51, 2)}
        else:
            pitcher.pop("windup", None)
            pitcher.update(firedAgo=round(now, 2), angle=(aim + 50) % 360)  # it has turned
        move, button, _ = policy.act(_obs(pitcher, (x, y)))
        buttons.append(button)
        track.append((now + 0.05, x, y))
        stride = policy.config.dash_distance if button == DASH else 0.0 if button == ATTACK else _HERO_SPEED * seconds
        if move:
            dx, dy = combat_direction(move - 1)
            x, y = x + dx * stride, y + dy * stride
        now += seconds
    track.append((now, x, y))
    return _met(track, start, aim, False), _met(track, start, aim, True), buttons


@pytest.mark.parametrize(("place", "off"), [
    ((600, 0), 0), ((600, 0), 6), ((450, 300), -4), ((-650, 200), 0), ((0, 500), 3), ((-300, -500), 0), ((850, 0), 2)])
def test_neither_ball_meets_him(place, off):
    aim = math.degrees(math.atan2(place[1], -place[0])) + off
    policy = HeuristicPolicy(infer_stalls=False)
    fast, curve, buttons = _play(policy, _pitcher(*place, aim), aim)
    assert not fast and not curve
    assert DASH not in buttons  # the wind-up leaves time to walk


def test_standing_still_would_be_hit():
    still = [(-1.0, 0.0, 0.0), (2.0, 0.0, 0.0)]
    assert _met(still, (600, 0), 180.0, False) and _met(still, (600, 0), 180.0, True)


def test_the_line_is_the_drawn_facing_not_the_way_to_him():
    # It has locked on where he was. He stands well beside that line: no dodge.
    pitcher = _pitcher(600.0, 0.0, 180.0 - 35)
    pitcher["windup"] = {"name": CHARGE, "ago": 0.3}
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(_obs(pitcher))
    assert not any(zone.clearance((0, 0), (0, 0)) < 1 for zone in policy._asphodel_zones)
    # He stands on that line although it is not the way to him from its later facing.
    pitcher = _pitcher(600.0, 0.0, 180.0)
    policy = HeuristicPolicy(infer_stalls=False)
    for ago in (0.3, 0.4, 0.5):
        pitcher["windup"] = {"name": CHARGE, "ago": ago}
        policy.act(_obs(pitcher))
    del pitcher["windup"]
    pitcher.update(firedAgo=0.05, angle=120.0)
    policy.act(_obs(pitcher))
    ((_, axis, _, _),) = policy._pitcher_shots
    assert axis == pytest.approx(math.pi)


def test_the_line_ends_behind_the_slower_ball():
    policy = HeuristicPolicy(infer_stalls=False)
    lines = []
    policy._add_pitch(lines, (0, 0), 0.0, -0.45, (450, 0))
    assert lines[0].clearance((450, 0), (450, 0)) < 1  # the curve ball is about there
    lines.clear()
    policy._add_pitch(lines, (0, 0), 0.0, -0.8, (450, 0))
    assert not lines


def test_he_dashes_if_he_sees_it_too_late_to_walk():
    pitcher = _pitcher(220.0, 0.0, 180.0)
    policy = HeuristicPolicy(infer_stalls=False)
    pitcher["windup"] = {"name": CHARGE, "ago": 0.48}
    move, button, _ = policy.act(_obs(pitcher))
    assert move in (2, 3, 4, 6, 7, 8) and button == DASH
