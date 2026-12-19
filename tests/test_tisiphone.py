"""Offline decisions from trimmed, visible Tisiphone (A_Boss03) bridge frames.

Positions, facings and pose ages are taken from live070b. Only fields the
bridge exports in `obs` are used; the orb positions in the ring test are
recomputed from the game's weapon data, not read from the shot ledger.
"""

import math

import pytest

from agent.env.actions import ATTACK, DASH, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy


def frame(hero, boss, cue=None, elapsed=None):
    x, y, angle = hero
    bx, by, facing = boss
    enemy = {"id": 510595, "name": "Harpy3", "x": bx, "y": by,
             "angle": facing, "boss": True, "los": True, "hpFrac": 0.7}
    if cue:
        enemy["windup"] = {"kind": "pose", "name": cue[0], "ago": cue[1]}
    obs = {
        "hero": {"x": x, "y": y, "angle": angle, "weapon": "SwordWeapon"},
        "room": {"name": "A_Boss03", "depth": 21, "combat": True},
        "enemies": [enemy],
    }
    if elapsed is not None:
        obs["elapsed_frames"] = elapsed
    return obs


def direction(action):
    return combat_direction(action[0] - 1) if action[0] else (0.0, 0.0)


@pytest.fixture(autouse=True)
def fixed_geometry(monkeypatch):
    # Evaluate the reaction itself independently of optional local room maps.
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)


def test_whip_charge_leaves_instead_of_attacking():
    # live070b 39925-39936: the hero stood 26 units from her and attacked
    # through the whole Fury3BeamCharge; combo1, 2 and 3 followed.
    boss = (6330, 3969, 290.6)
    hero = (6340, 3994, 290.6)  # facing her, so a swing is ready
    policy = HeuristicPolicy(infer_stalls=False)
    for index, age in enumerate((0.03, 0.09, 0.15, 0.2, 0.26)):
        action = policy.act(frame(hero, boss, ("Fury3BeamCharge", age), elapsed=None if not index else 1))
        assert action[1] not in (ATTACK, SPECIAL)
        dx, dy = direction(action)
        away = hero[0] - boss[0], hero[1] - boss[1]
        if action[1] == DASH:
            # The early dash (handoff 093 round 2) crosses off her line:
            # every landing must still be farther from her.
            start = math.dist(hero[:2], boss[:2])
            assert all(math.dist((hero[0] + dx * 300 * f, hero[1] + dy * 300 * f), boss[:2]) > start
                       for f in (0.75, 1.0, 1.3))
        else:
            assert dx * away[0] + dy * away[1] > 0


def test_whip_hold_after_long_charge_keeps_off_her():
    # A charge still drawn after 0.55 s is the whip chain: combo2 and the
    # 450-radius combo3 burst follow within about 1.4 s.
    boss = (6330, 3969, 290.6)
    hero = (6340, 3994, 290.6)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, boss, ("Fury3BeamCharge", 0.57)))
    policy.act(frame(hero, boss, ("Fury3BeamCharge", 0.62), elapsed=1))
    action = policy.act(frame(hero, boss, elapsed=2))
    assert action[1] not in (ATTACK, SPECIAL)
    dx, dy = direction(action)
    assert dx * (hero[0] - boss[0]) + dy * (hero[1] - boss[1]) > 0


def test_ring_charge_does_not_dash_back_to_her_centre():
    # live070b 39829-39838 ring charge, with the hero moved in to sword range
    # and facing her (as at 61.7 s, where he attacked through the ring).
    # Neither the charge nor the orbs that follow may draw him back in.
    boss = (6330, 3969, 210.6)
    hero = (6180, 4010, 0)
    policy = HeuristicPolicy(infer_stalls=False)
    toward = boss[0] - hero[0], boss[1] - hero[1]
    for index, age in enumerate((0.37, 0.42, 0.47)):
        action = policy.act(frame(hero, boss, ("Fury3BeamCharge", age), elapsed=None if not index else 1))
        dx, dy = direction(action)
        assert action[1] not in (ATTACK, SPECIAL)
        assert dx * toward[0] + dy * toward[1] < 0
    for elapsed in (2, 2, 2):
        action = policy.act(frame(hero, boss, elapsed=elapsed))
        dx, dy = direction(action)
        assert action[1] not in (ATTACK, SPECIAL)
        assert not (action[1] == DASH and dx * toward[0] + dy * toward[1] > 0)


def _orbs(boss, now_after_end, step=0.15):
    """The clockwise reconstruction of the live070b orbs over the next step.
    The recorded hit is near her facing, where the policy covers both timings.
    """
    bx, by, facing = boss
    paths = []
    for tick in range(3):
        for spoke in range(36):
            fired = 0.9 * tick + 0.025 * spoke
            if fired > now_after_end + step:
                continue
            angle = math.radians(facing - 10 * spoke)
            ux, uy = math.cos(angle), -math.sin(angle)
            near = 475 * max(0.0, now_after_end - fired)
            far = 475 * max(0.0, now_after_end + step - fired)
            paths.append(((bx + ux * near, by + uy * near), (bx + ux * far, by + uy * far)))
    return paths


def _gap(point, paths):
    best = math.inf
    for (ax, ay), (bx, by) in paths:
        vx, vy = bx - ax, by - ay
        length = vx * vx + vy * vy
        t = 0.0 if not length else max(0.0, min(1.0, ((point[0] - ax) * vx + (point[1] - ay) * vy) / length))
        best = min(best, math.hypot(point[0] - ax - vx * t, point[1] - ay - vy * t))
    return best


def test_ring_band_is_avoided_until_the_ticks_pass():
    # live070b 39838 (last ring pose sample, age 0.47), then 39859: the
    # hero stood at 527 units on the third orb's line and was hit at 39860.
    boss = (6330, 3969, 210.6)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame((5679, 4170, 30), boss, ("Fury3BeamCharge", 0.42)))
    policy.act(frame((5655, 4158, 30), boss, ("Fury3BeamCharge", 0.47), elapsed=1))
    hero = (5814, 4076, 12)  # facing her, so the baseline would swing or close in
    action = policy.act(frame(hero, boss, elapsed=21))
    assert action[1] not in (ATTACK, SPECIAL)
    assert action[0]
    # The ring started about 0.03 s after the last sample: 1.05 - 0.03 s ago.
    paths = _orbs(boss, 1.02)
    dx, dy = direction(action)
    stride = 300 if action[1] == DASH else 54
    end = hero[0] + dx * stride, hero[1] + dy * stride
    assert _gap(end, paths) >= 40  # clear of every orb's path by its width plus the hero's

    # Seven seconds after the pose every orb is past 2000 units: the ring no
    # longer changes the decision.
    later = frame(hero, boss, elapsed=140)
    after = policy.act(later)
    fresh = HeuristicPolicy(infer_stalls=False)
    assert tuple(after) == tuple(fresh.act(frame(hero, boss)))


@pytest.mark.parametrize("boss,charge_samples,sighting,elapsed", [
    # live073 episode 102: the idle hero at frame 114565 was hit at 114567.
    ((6600.2, 3897.5, 192.6), ((6240.4, 4127.3, 270), (6240.4, 4154.2, 270)),
     (6188.5, 4164.2, 153.4), 20),
    # Frame 114253, just after the hit at 114252: the hero still overlaps
    # the clockwise path, while the anticlockwise path has cleared him.
    ((5684.3, 4393.6, 191.8), ((4698.5, 4325.4, 0), (4725.4, 4325.4, 0)),
     (4995.1, 4174.9, 0), 51),
])
@pytest.mark.usefixtures("open_view")
def test_live073_ring_contact_near_facing_prompts_movement(boss, charge_samples, sighting, elapsed):
    policy = HeuristicPolicy(infer_stalls=False)
    for index, (hero, age) in enumerate(zip(charge_samples, (0.42, 0.47))):
        policy.act(frame(hero, boss, ("Fury3BeamCharge", age), elapsed=1 if index else None))

    action = policy.act(frame(sighting, boss, elapsed=elapsed))
    position = sighting[:2]
    lanes = policy._tisiphone_ring_lanes(position, policy._game_now)
    assert any(lane.clearance(position, position) < 1 for lane in lanes)
    assert action[0]
    assert action[1] not in (ATTACK, SPECIAL)


def test_tisiphone_ring_uses_only_anticlockwise_timing_away_from_facing():
    policy = HeuristicPolicy()
    policy._tisiphone_ring = (0, 0), 0.0, 0.0
    position = (0, -650)  # 90 degrees anticlockwise of her facing

    travel = 650 / 475
    early = policy._tisiphone_ring_lanes(position, travel + 9 * 0.025)
    late = policy._tisiphone_ring_lanes(position, travel + 27 * 0.025)

    assert any(lane.clearance(position, position) < 1 for lane in early)
    assert all(lane.clearance(position, position) >= 1 for lane in late)


@pytest.mark.parametrize("origin,facing,position,age", [
    # live072 frame 34885: the stationary hero is about 45 units off the
    # nearest spoke's line, while its radial sweep already reaches him.
    ((6894.2, 4467.1), 145.2, (6498.2, 3984.0), 2.2039),
    # live071b frame 59125: the closest aligned spoke has nominally passed
    # the hero. He is well inside its width once the later arrival is allowed.
    ((5272.9, 4884.0), 21.3, (5444.6, 4414.5), 1.3484),
    # live073 frame 116588: the late arrival meets the hero between spokes.
    ((6435.0, 4409.5), 14.8, (6616.1, 3898.1), 1.4693),
], ids=["spoke-gap", "late-arrival", "gap-and-late"])
def test_tisiphone_ring_covers_recorded_misses(origin, facing, position, age):
    policy = HeuristicPolicy()
    policy._tisiphone_ring = origin, math.radians(facing), 0.0

    lanes = policy._tisiphone_ring_lanes(position, age)

    assert any(lane.clearance(position, position) < 1 for lane in lanes)


def test_lasso_charge_sidesteps_instead_of_attacking():
    # live070b 40000-40019: the lasso charge tracked the hero for 1.0 s while
    # he stood and attacked. The lasso reaches about 1100.
    boss = (6155, 4172, 222.8)
    hero = (5700, 4600, 43)
    policy = HeuristicPolicy(infer_stalls=False)
    axis = math.radians(boss[2])
    forward = math.cos(axis), -math.sin(axis)
    dashed = False
    for index, age in enumerate((0.02, 0.12, 0.22, 0.32, 0.42, 0.52, 0.62, 0.72, 0.82, 0.92)):
        action = policy.act(frame(hero, boss, ("TisiphoneWhipLassoCharge", age),
                                  elapsed=None if not index else 2))
        assert action[1] not in (ATTACK, SPECIAL)
        assert action[0]
        dx, dy = direction(action)
        # Across her line, not along it.
        assert abs(dx * forward[0] + dy * forward[1]) < 0.75
        dashed |= action[1] == DASH
        if age < 0.7:
            assert action[1] != DASH  # she tracks him: save the dash for the release
    assert dashed


def test_other_furies_unchanged_by_tisiphone_state():
    # Megaera's and Alecto's rooms never see Tisiphone's state.
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame((5655, 4158, 30), (6330, 3969, 210.6), ("Fury3BeamCharge", 0.47)))
    for name, room in (("Harpy", "A_Boss01"), ("Harpy2", "A_Boss02")):
        obs = frame((5814, 4076, 12), (6330, 3969, 210.6), elapsed=2)
        obs["enemies"][0]["name"] = name
        obs["room"]["name"] = room
        fresh = dict(obs)
        fresh.pop("elapsed_frames")
        assert tuple(policy.act(obs)) == tuple(HeuristicPolicy(infer_stalls=False).act(fresh))
        assert policy._tisiphone_ring is None


def test_combo2_charge_holds_off_her_for_combo3():
    # live070d 3.49 s and 14.68 s: after combo1, combo2's own charge shows
    # for only 0.02 to 0.07 s, and the 450-radius combo3 burst follows within
    # about 0.5 s with no pose of its own. Until the 0.8 s hold ends the hero
    # keeps off her and does not swing.
    boss = (6330, 3969, 290.6)
    hero = (6340, 3994, 290.6)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, boss, ("Fury3BeamCharge", 0.03)))
    policy.act(frame(hero, boss, ("Fury3BeamCharge", 0.08), elapsed=1))
    away = hero[0] - boss[0], hero[1] - boss[1]
    for elapsed in (1, 2, 2, 2):  # 0.05 to 0.35 s after the charge ended
        action = policy.act(frame(hero, boss, elapsed=elapsed))
        assert action[1] not in (ATTACK, SPECIAL)
        dx, dy = direction(action)
        assert dx * away[0] + dy * away[1] > 0


def test_ring_state_clears_once_the_last_orb_is_past_range():
    # The ring from live070b 39838: the last orb of the third tick leaves
    # about 1.9 s after the first, and every orb is past 2000 units 4.2 s
    # later. Until then the ring is kept; after it, it is dropped and the
    # decision is a fresh policy's.
    boss = (6330, 3969, 210.6)
    hero = (5814, 4076, 12)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame((5679, 4170, 30), boss, ("Fury3BeamCharge", 0.42)))
    policy.act(frame((5655, 4158, 30), boss, ("Fury3BeamCharge", 0.47), elapsed=1))
    policy.act(frame(hero, boss, elapsed=100))  # 5 s after the charge ended
    assert policy._tisiphone_ring is not None
    after = policy.act(frame(hero, boss, elapsed=60))  # 8 s after
    assert policy._tisiphone_ring is None
    assert tuple(after) == tuple(HeuristicPolicy(infer_stalls=False).act(frame(hero, boss)))


def test_another_pose_ends_the_whip_hold():
    # After a long charge the 1.6 s whip hold is up. A different drawn
    # attack (here the lasso) means the chain is over, so the hold is dropped
    # and, once that pose has gone, the hero may swing at her again.
    boss = (6330, 3969, 290.6)
    hero = (6340, 3994, 290.6)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, boss, ("Fury3BeamCharge", 0.57)))
    policy.act(frame(hero, boss, ("Fury3BeamCharge", 0.62), elapsed=1))
    policy.act(frame(hero, boss, elapsed=2))
    assert policy._tisiphone_whip_until > 0
    policy.act(frame(hero, boss, ("TisiphoneWhipLassoCharge", 0.02), elapsed=2))
    assert policy._tisiphone_whip_until == 0
    policy.act(frame(hero, boss, elapsed=2))
    assert not policy._tisiphone_exposed


def test_ring_is_kept_through_a_frame_without_her():
    # One observation in the same room without Tisiphone (she is off the
    # export for a frame) must not drop orbs that are still in flight.
    boss = (6330, 3969, 210.6)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame((5679, 4170, 30), boss, ("Fury3BeamCharge", 0.42)))
    policy.act(frame((5655, 4158, 30), boss, ("Fury3BeamCharge", 0.47), elapsed=1))
    ring = policy._tisiphone_ring
    hero = (5814, 4076, 12)
    gone = frame(hero, boss, elapsed=19)
    gone["enemies"] = []
    policy.act(gone)
    assert policy._tisiphone_ring == ring
    action = policy.act(frame(hero, boss, elapsed=2))
    assert action[1] not in (ATTACK, SPECIAL)
    dx, dy = direction(action)
    stride = 300 if action[1] == DASH else 54
    end = hero[0] + dx * stride, hero[1] + dy * stride
    assert _gap(end, _orbs(boss, 1.02)) >= 40
