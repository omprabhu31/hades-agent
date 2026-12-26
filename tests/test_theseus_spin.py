"""Theseus' spin: a wind-up, a lunge at the hero and two blows (handoff 229)."""
import math

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _SPIN_LAUNCH, _SPIN_STRIKES


def act(policy, *enemies, at=(0.0, 0.0), room="C_Boss01", view=0):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2,
        "view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}})))


def theseus(clock, start, axis):
    """Theseus `clock` seconds after the wind-up began, on his way along `axis`."""
    went = 390 * min(1.0, max(0.0, (clock - _SPIN_LAUNCH) / 0.32))
    row = {"id": 6, "name": "Theseus", "boss": True, "hpFrac": 1.0, "los": True, "angle": math.degrees(axis) % 360,
           "x": start[0] + went * math.cos(axis), "y": start[1] - went * math.sin(axis)}
    if clock < _SPIN_LAUNCH:
        return row | {"windup": {"name": "TheseusSpinPreview", "ago": clock}}
    return row | {"firedAgo": round(clock - _SPIN_LAUNCH, 2)}


def spun(start, step=0.05, room="C_Boss01", gone=False):
    """A whole spin against the policy: the blows that hit, and when he dashed."""
    policy, (x, y), axis, clock = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), 0.0, 0.0
    hits, dashes, dash, action = [], [], None, (0, IDLE, 0)
    for tick in range(round(1.3 / 0.01)):
        clock = tick / 100
        if clock <= _SPIN_LAUNCH:
            axis = math.atan2(start[1] - y, x - start[0])
        if tick % 10 == 0:  # the test's view is 0.1 s old by the next one
            action = act(policy, theseus(clock, start, axis), at=(x, y), room=room)
            if action[1] == DASH and dash is None:
                dash = clock + step, action[0]
                dashes.append(clock)
        for at, went in _SPIN_STRIKES:
            if abs(clock - _SPIN_LAUNCH - at) < 1e-6:
                dx = x - start[0] - went * math.cos(axis)
                dy = y - start[1] + went * math.sin(axis)
                safe = dash is not None and 0 <= clock - dash[0] < 0.24
                if math.hypot(dx / 460, dy / 300) < 1 and not safe:
                    hits.append(at)
        dashing = dash is not None and 0 <= clock - dash[0] < 0.21
        move = dash[1] if dashing else action[0]
        if move:
            ux, uy = combat_direction(move - 1)
            speed = 14.0 if dashing else 5.4
            x, y = x + speed * ux, y + speed * uy
    return hits, dashes


@pytest.mark.parametrize("start", [(250.0, 0.0), (0.0, 200.0), (-180.0, -120.0), (80.0, 0.0), (0.0, -270.0)])
def test_neither_blow_hits(start):
    hits, dashes = spun(start)
    assert hits == [] and all(at > 0.5 for at in dashes)  # the dash is for the blows, not for the wind-up


def test_he_does_not_walk_back_before_the_second_blow():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, theseus(tick / 10, (0.0, 0.0), 0.0), at=(700.0, 0.0))
    # Out of the first blow's reach, and the wind-up is no longer drawn.
    policy._game_now += 0.11
    zones, _ = policy._spin_zones((900.0, 0.0), [(900.0, 0, 0, theseus(0.65, (0.0, 0.0), 0.0))])
    assert len(zones) == 2 and zones[1].origin == pytest.approx((390.0, 0.0))
    move, _, _ = act(policy, theseus(0.7, (0.0, 0.0), 0.0), at=(900.0, 0.0))
    assert not move or combat_direction(move - 1)[0] >= 0


def test_it_is_over_after_the_second_blow():
    policy = HeuristicPolicy(infer_stalls=False)
    seen = []
    for tick in range(13):
        act(policy, theseus(tick / 10, (600.0, 0.0), math.pi), at=(0.0, 0.0))
        seen.append(policy._spin is not None)
    assert seen[9] and not seen[-1]


def test_out_of_the_picture_his_row_and_place_change_nothing():
    def run(there):
        policy, out = HeuristicPolicy(infer_stalls=False), []
        for tick in range(5):
            out.append(act(policy, theseus(tick / 10, (900.0, 0.0), math.pi), at=(500.0, 0.0)))
        for tick in range(6):
            rows = [theseus(0.6 + tick / 10, (900.0, 0.0), 1.0) | {"x": 1700.0}] if there else []
            out.append(act(policy, *rows, at=(500.0, 0.0), view=-400))
        return out
    assert run(True) == run(False)
