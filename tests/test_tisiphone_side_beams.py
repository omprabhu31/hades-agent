"""Tisiphone's lunge side beams (handoff 086), from visible bridge frames.

The policy sees only her position, facing and Fury3LungeCharge age. The
beams in these tests are rebuilt independently from the game data
(HarpyLungeSurgeBeam: 8 ticks, each two HarpyBeamTisiphone beams at right
angles to her facing, speed 800, range 2000) and the shot origins measured in
session 070 (about 101 units and 0.025 s apart along her lunge). The shot
ledger is never an input.
"""

import math

import pytest

from agent.env.actions import ATTACK, DASH, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy

FRAME = 0.05  # game seconds per bridge frame in session 070 (handoff 084)
CHARGE = 0.7  # HarpyLassoLunge PreAttackDuration
TICKS, TICK, SPACING, SPEED, RANGE = 8, 0.025, 101.0, 800.0, 2000.0
CONTACT = 34.0  # beam half-width 14 plus the hero's 20
WALK, DASH_STRIDE, STEP = 54.0, 300.0, 0.1


def frame(hero, boss, cue=None, elapsed=None):
    x, y = hero
    bx, by, facing = boss
    enemy = {"id": 510595, "name": "Harpy3", "x": bx, "y": by,
             "angle": facing, "boss": True, "los": True, "hpFrac": 0.7}
    if cue is not None:
        enemy["windup"] = {"kind": "pose", "name": "Fury3LungeCharge", "ago": cue}
    obs = {
        "hero": {"x": x, "y": y, "angle": 0, "weapon": "SwordWeapon"},
        "room": {"name": "A_Boss03", "depth": 21, "combat": True},
        "enemies": [enemy],
    }
    if elapsed is not None:
        obs["elapsed_frames"] = elapsed
    return obs


def axes(facing):
    axis = math.radians(facing)
    return (math.cos(axis), -math.sin(axis)), (math.sin(axis), math.cos(axis))


def place(boss, along, lateral):
    forward, side = axes(boss[2])
    return (boss[0] + forward[0] * along + side[0] * lateral,
            boss[1] + forward[1] * along + side[1] * lateral)


def local(boss, point):
    forward, side = axes(boss[2])
    dx, dy = point[0] - boss[0], point[1] - boss[1]
    return dx * forward[0] + dy * forward[1], dx * side[0] + dy * side[1]


def beam_contacts(boss, release, start, end, t0, dashed):
    """Times in [t0, t0 + STEP] when a side beam touches the hero, who walks
    from start to end (a dash lands at once, and its invulnerability is
    ignored here)."""
    forward, side = axes(boss[2])
    hits = []
    for k in range(11):
        t = t0 + STEP * k / 10
        hero = end if dashed else (start[0] + (end[0] - start[0]) * k / 10,
                                   start[1] + (end[1] - start[1]) * k / 10)
        for tick in range(TICKS):
            age = t - (release + tick * TICK)
            if age < 0 or SPEED * age > RANGE:
                continue
            ox = boss[0] + forward[0] * SPACING * tick
            oy = boss[1] + forward[1] * SPACING * tick
            for sign in (1, -1):
                beam = ox + sign * side[0] * SPEED * age, oy + sign * side[1] * SPEED * age
                if math.dist(hero, beam) < CONTACT:
                    hits.append(round(t, 3))
    return hits


def play(boss, hero, first_age, *, until=1.2, travel=986.0):
    """Closed loop at 0.1 s decisions: the pose is drawn from first_age to
    0.7 s, then she lunges along her facing (about 4000 a second, 986 units
    as in live070b 40042) with no pose, and the hero moves by each step."""
    forward, _ = axes(boss[2])
    release = CHARGE - first_age  # game time 0 is the first sample
    policy = HeuristicPolicy(infer_stalls=False)
    t, position, steps, contacts = 0.0, hero, [], []
    while t <= release + until:
        if t < release - 1e-9:
            obs = frame(position, boss, round(first_age + t, 3), elapsed=None if not steps else 2)
        else:
            moved = min(travel, 4000 * (t - release))
            obs = frame(position, (boss[0] + forward[0] * moved, boss[1] + forward[1] * moved, boss[2]),
                        elapsed=2)
        action = tuple(int(value) for value in policy.act(obs))
        start = position
        if action[0]:
            dx, dy = combat_direction(action[0] - 1)
            stride = DASH_STRIDE if action[1] == DASH else WALK
            position = position[0] + dx * stride, position[1] + dy * stride
        contacts += beam_contacts(boss, release, start, position, t, action[1] == DASH)
        steps.append((round(t, 3), action, start, position))
        t += STEP
    return policy, steps, contacts, release


@pytest.fixture(autouse=True)
def fixed_geometry(monkeypatch):
    # Evaluate the reaction itself independently of optional local room maps.
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)


# Every side-beam hit in session 070: (log, last Fury3LungeCharge sample as
# (x, y, facing, age, frame), hit frame, hero one frame before, hero at the hit).
HITS = (
    ("live070b", (6155, 4172, 222.8, 0.69, 40042), 40048, (6255, 4401), (6228, 4401)),
    ("live070b", (5885, 4617, 42.5, 0.68, 40206), 40216, (5954, 4129), (5949, 4122)),
    ("live070b", (6896, 3686, 161.5, 0.67, 40386), 40392, (6702, 3827), (6702, 3803)),
    ("live070b", (6954, 3796, 165.9, 0.69, 40466), 40473, (6761, 3496), (6761, 3496)),
    ("live070b", (6117, 4043, 263.3, 0.66, 40647), 40656, (6444, 4177), (6450, 4173)),
    ("live070b", (6215, 3778, 286.4, 0.7, 40943), 40953, (5826, 3917), (5830, 3919)),
    ("live070d", (6073, 4401, 146.5, 0.67, 15717), 15722, (5801, 4450), (5801, 4423)),
)


@pytest.mark.parametrize("log, pose, hit, before, at_hit", HITS)
def test_rebuilt_walls_cover_the_recorded_hits(log, pose, hit, before, at_hit):
    # live070b 40392 had two hits in one frame (the second spent the Death
    # Defiance), so these seven rows are the eight hits.
    x, y, facing, age, seen = pose
    boss = (x, y, facing)
    release = seen * FRAME + CHARGE - age
    best = math.inf
    for lag, hero in ((0, at_hit), (1, before)):  # the hit ledger can lag a frame
        now = (hit - lag) * FRAME
        along, lateral = local(boss, hero)
        tick = min(TICKS - 1, max(0, round(along / SPACING)))
        assert -CONTACT <= along <= SPACING * (TICKS - 1) + CONTACT
        best = min(best, abs(abs(lateral) - SPEED * (now - release - tick * TICK)))
    assert best <= 40  # the beam front, within a frame of clock

    # The policy's own strip holds the hero at the hit, from the pose alone.
    policy = HeuristicPolicy(infer_stalls=False)
    policy._tisiphone_source = (("A_Boss03",), 510595)
    policy._tisiphone_lunge = (x, y), math.radians(facing), release
    threats, urgent = policy._tisiphone_lunge_threats(None, None, {}, at_hit, hit * FRAME)
    assert any(zone.clearance(at_hit, at_hit) < 1 for zone in urgent)


def test_lunge_on_her_line_leaves_the_walls_instead_of_crossing():
    # live070b 40029-40042: the hero stood on her line 143 units ahead,
    # sidestepped across it through the charge and was in the right-hand wall
    # when it passed (hit at 40048). Leaving behind her start is the way out.
    boss = (6155, 4172, 222.8)
    policy, steps, contacts, release = play(boss, (6050, 4269), 0.02)
    assert contacts == []
    for t, action, _, _ in steps:
        if t < release + 0.35:
            assert action[1] not in (ATTACK, SPECIAL)
    end = next(position for t, _, _, position in steps if t >= release - 1e-9)
    assert local(boss, end)[0] < -55  # behind her start, past the first beam's width

    # Once the slowest wall is past him the walls no longer steer him:
    # the decision is a fresh policy's.
    late = next(step for step in steps if step[0] >= release + 0.6)
    moved = min(986.0, 4000 * (late[0] - release))
    forward, _ = axes(boss[2])
    now = frame(late[2], (boss[0] + forward[0] * moved, boss[1] + forward[1] * moved, boss[2]))
    assert late[1] == tuple(int(value) for value in HeuristicPolicy(infer_stalls=False).act(now))


def test_release_beside_her_line_dashes_out_of_the_wall():
    # live070b 40042: 0.01 s before the release the hero was 62 units along
    # her line and 213 to the side, where the wall reaches in about 0.27 s.
    # A walk cannot leave the strip in time; a dash can.
    boss = (6155, 4172, 222.8)
    _, steps, contacts, _ = play(boss, place(boss, 62, -213), 0.69)
    assert steps[0][1][1] == DASH
    assert contacts == []


@pytest.mark.usefixtures("open_view")
def test_walls_are_kept_after_the_release():
    # The pose has gone but the walls are still on their way: 600 units to
    # the side, mid-span, they arrive about 0.8 s after the release.
    boss = (6155, 4172, 222.8)
    _, steps, contacts, release = play(boss, place(boss, 300, -600), 0.69)
    assert contacts == []
    # Out of the strip while the walls are within the policy's margin (55)
    # of him: from the first tick's beam to the last's. Inside it before or
    # after that is fine (round 2: the walls are timed per tick, not as one
    # strip).
    after = [position for t, _, _, position in steps
             if abs(abs(local(boss, position)[1]) - SPEED * (t - release - TICK * (TICKS - 1) / 2))
             <= 55 + SPEED * TICK * (TICKS - 1) / 2]
    along = [local(boss, position)[0] for position in after]
    assert after and all(value < -55 or value > SPACING * (TICKS - 1) + 55 for value in along)


@pytest.mark.usefixtures("open_view")
def test_far_on_her_line_leaves_the_lunge_box_without_entering_the_walls():
    # 1000 units ahead on her line: past the walls, but on the lunge (she
    # travelled up to 1381 units in session 070).
    boss = (6155, 4172, 222.8)
    _, steps, contacts, release = play(boss, place(boss, 1000, 0), 0.02)
    assert contacts == []
    end = next(position for t, _, _, position in steps if t >= release - 1e-9)
    along, lateral = local(boss, end)
    assert not -75 - 20 < lateral < 200 + 20  # off the HarpyLunge box
    assert along > SPACING * (TICKS - 1) + 55  # and still past the walls


@pytest.mark.usefixtures("open_view")
def test_lunge_state_clears_once_the_walls_are_past_range():
    # The slowest wall is past 2000 units about 2.7 s after the release.
    boss = (6155, 4172, 222.8)
    hero = place(boss, 300, -900)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, boss, 0.69))
    policy.act(frame(hero, boss, elapsed=40))  # 2 s
    assert policy._tisiphone_lunge is not None
    after = policy.act(frame(hero, boss, elapsed=20))  # 3 s
    assert policy._tisiphone_lunge is None
    assert tuple(after) == tuple(HeuristicPolicy(infer_stalls=False).act(frame(hero, boss)))


@pytest.mark.usefixtures("open_view")
def test_late_on_her_line_dashes_off_the_lunge():
    # First seen 0.08 s before the release, 1000 units ahead on her line:
    # a walk step stays in the lunge box, a dash leaves it.
    boss = (6155, 4172, 222.8)
    hero = place(boss, 1000, 0)
    action = HeuristicPolicy(infer_stalls=False).act(frame(hero, boss, 0.62))
    assert action[1] == DASH
    dx, dy = combat_direction(action[0] - 1)
    walk = local(boss, (hero[0] + dx * WALK, hero[1] + dy * WALK))
    dash = local(boss, (hero[0] + dx * DASH_STRIDE, hero[1] + dy * DASH_STRIDE))
    assert -75 - 20 < walk[1] < 200 + 20
    assert not -75 - 20 < dash[1] < 200 + 20
    assert dash[0] > SPACING * (TICKS - 1) + 55  # not into the walls either


def test_early_in_the_charge_dashes_off_her_line_at_once():
    # live070b 40374-40378: 260 units ahead on her line early in the charge,
    # where no walk step improves both the lunge box and the walls. Her
    # facing is fixed for the charge, so an early dash is not re-aimed: take
    # it now rather than wait for the release.
    boss = (6896, 3686, 161.5)
    hero = place(boss, 260, 0)
    action = HeuristicPolicy(infer_stalls=False).act(frame(hero, boss, 0.14))
    assert action[1] == DASH
    dx, dy = combat_direction(action[0] - 1)
    along, lateral = local(boss, (hero[0] + dx * DASH_STRIDE, hero[1] + dy * DASH_STRIDE))
    # Further from the middle of the lunge box (its sides are at -75 and
    # 200) and nearer a way out of the walls.
    assert abs(lateral - 62.5) > 62.5
    span = SPACING * (TICKS - 1)
    assert min(along + 55, span + 55 - along) < min(260 + 55, span + 55 - 260)


# Round 2 (review of 82ed9ac).

@pytest.mark.parametrize("hero, first_age", (((350, 0), 0.55), ((350, 60), 0.6)))
def test_late_escape_takes_the_way_out_it_reaches_before_the_beams(hero, first_age):
    # Mid-span on her line late in the charge. Back past her start is about
    # as far as on past the last beam, but the first beams fire 0.175 s
    # before the last, so the far end is the one reached in time. On
    # 82ed9ac the dash went back and the walk on met the first beams 0.28 to
    # 0.30 s after the dash, past its 0.24 s of invulnerability.
    boss = (0, 0, 0)
    _, steps, contacts, release = play(boss, hero, first_age)
    assert steps[0][1][1] == DASH
    assert local(boss, steps[0][3])[0] > hero[0]  # towards the far end
    assert contacts == []


def lunge_then(final_hero, cue, *, after=1.0, stop=986.0, prepare=None):
    """Tisiphone at (0, 0) facing +X draws the lunge (last sample at age
    0.69, or no pose with cue None), then lunges stop units, seen at each
    0.1 s decision. The hero stands at final_hero; returns the policy and its
    decision `after` seconds past the release. prepare(policy) runs just
    before that last decision."""
    policy = HeuristicPolicy(infer_stalls=False)
    release, t, action = 0.01, 0.0, None
    while t <= release + after + 1e-9:
        if t < release:
            obs = frame(final_hero, (0, 0, 0), cue)
        else:
            obs = frame(final_hero, (min(stop, 4000 * (t - release)), 0, 0), elapsed=2)
        if prepare is not None and t + STEP > release + after + 1e-9:
            prepare(policy)
        action = tuple(int(value) for value in policy.act(obs))
        t += STEP
    return policy, action


@pytest.mark.parametrize("hero", ((91, 583), (91, -583), (150, 600)))
def test_walls_no_longer_steer_once_the_near_beams_have_passed(hero):
    # live070b 40962: 1.0 s after the release, 91 units along her line and
    # 583 to the side. The beams fired near her start have passed him; the
    # last ones, fired 700 units along, run parallel and cannot reach him.
    # On 82ed9ac the whole strip still held him (he idled 8 decisions in
    # the mapped room, walled in on the side of the way out).
    _, action = lunge_then(hero, 0.69)
    assert action == lunge_then(hero, None)[1]


def test_a_lunge_stopped_short_keeps_the_late_beams_near_her_start():
    # Seen stopped 200 units along 0.1 s after the release (a wall or the
    # hero), so the last ticks fired from there, not 600 or 700 along. At
    # 0.6 s, 150 along and 250 to the side, the near beams have passed but
    # those late ones have not.
    hero = (150, 250)
    blocked, _ = lunge_then(hero, 0.69, after=0.6, stop=200.0)
    assert blocked._tisiphone_exposed
    clear, _ = lunge_then(hero, 0.69, after=0.6)
    assert not clear._tisiphone_exposed


def _aligned_far_map(monkeypatch):
    """An aligned room map whose only wall is far away, so that the guard
    checks terrain (the fallback needs an aligned map) without refusing."""
    rect = {"id": 2, "vertices": [(3000, 3000), (3100, 3000), (3100, 3100), (3000, 3100)]}
    grid = planner.RoomGrid({"room": "A_Boss03", "blocking_polygons": [rect], "gap_polygons": [],
                             "lava_polygons": [], "anchors": {10: (2000.0, 2000.0)}})
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: grid)
    plain = frame

    def with_door(*args, **kwargs):
        obs = plain(*args, **kwargs)
        obs["doors"] = [{"id": 10, "x": 2000.0, "y": 2000.0}]
        return obs
    monkeypatch.setitem(globals(), "frame", with_door)


@pytest.mark.parametrize("hero", ((485, -300), (485, 300)))
def test_a_failed_route_heading_takes_a_verified_one_outside_the_walls(hero, monkeypatch):
    # live070b 40224 (review of 67db0b0): 0.9 s after the release, 485 along
    # and 300 to the side, outside every band still to pass, but the last
    # ticks' beams are within a dash of him, so the walls are scored. The
    # route's heading had failed to move him earlier (a wall), and the ranged
    # guard then held him, although every walk was clear of the beams.
    _aligned_far_map(monkeypatch)
    _, route = lunge_then(hero, None, after=0.9)
    assert route[0]

    def stalled(policy):
        policy._walk_cue = ("ranged", "A_Boss03", 21)
        policy._failed_moves = {route[0]}

    policy, action = lunge_then(hero, 0.69, after=0.9, prepare=stalled)
    walls = [zone for zone in policy._lava_ranged if type(zone).__name__ == "_SideBeamWalls"]
    assert walls and walls[0].clearance(hero, hero) >= 1  # the shape: scored, but outside
    assert action[0] and action[0] != route[0]
    dx, dy = combat_direction(action[0] - 1)
    end = hero[0] + dx * WALK, hero[1] + dy * WALK
    assert walls[0].clearance(hero, end) >= 1
    # Still towards her, as the route was (she ended the lunge at 986, 0).
    assert math.dist(end, (986, 0)) < math.dist(hero, (986, 0))


def test_walls_out_of_reach_are_not_scored():
    # 1.5 s after the release, 300 along and 200 to the side: every beam is
    # more than a dash (420) past him and moving away faster than he walks,
    # though the state lives until the slowest is out of range. The walls
    # must not engage the ranged guard at all (review of 67db0b0).
    hero = (300, 200)
    policy, action = lunge_then(hero, 0.69, after=1.5)
    assert policy._tisiphone_lunge is not None
    assert not any(type(zone).__name__ == "_SideBeamWalls" for zone in policy._lava_ranged)
    assert action == lunge_then(hero, None, after=1.5)[1]


def test_reach_past_the_beam_range_keeps_a_live_beam():
    # 2.25 s after the release, 1,700 to the side of the band near 707 along:
    # the beams are still short of him, and a walk west stays in range. The
    # farthest probe in reach (1,700 + 420) is past the 2,000 range, which
    # must not drop the band (Codex review of 751d5cb).
    from agent.policy.heuristic import _SideBeamWalls
    low = tuple(101.0 * tick for tick in range(8))
    walls = _SideBeamWalls((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), 0.0, 2.25, low)
    assert walls.clearance((763, 1700), (709, 1700)) < 1
    assert walls.reaches((763, 1700), 420)


def test_replay_keeps_each_launch_from_a_stopped_lunge():
    # Three ticks from one origin and facing, 0.025 s apart, each seen on
    # two frames: three launches, not one (Codex review of 751d5cb).
    from offline_tisiphone_replay import FRAME_SECONDS, recorded_ticks
    rows = []
    for f in (100, 101):
        shots = [{"name": "HarpyBeamTisiphone", "owner": 7, "x": 500.0, "y": 0.0, "angle": 0.0,
                  "age": (f - 100) * FRAME_SECONDS + 0.05 - 0.025 * tick} for tick in range(3)]
        rows.append({"f": f, "d": {"obs": {}, "info": {"shots": shots}}})
    fired = sorted(round(tick[2], 4) for tick in recorded_ticks(rows))
    assert fired == [4.95, 4.975, 5.0]


def test_replay_counts_a_drifting_shot_once():
    # One shot seen on 11 frames whose inferred launch drifts by 0.02 s (the
    # game clock against the 0.05 s frame estimate, as live070b frames
    # 40043-40053): one launch (Codex review of 7f6ca5d).
    from offline_tisiphone_replay import FRAME_SECONDS, recorded_ticks
    rows = [{"f": f, "d": {"obs": {}, "info": {"shots": [
        {"name": "HarpyBeamTisiphone", "owner": 7, "x": 500.0, "y": 0.0, "angle": 0.0,
         "age": (f - 100) * FRAME_SECONDS + 0.002 * (f - 100)}]}}} for f in range(100, 111)]
    assert len(recorded_ticks(rows)) == 1


def _ledger(frames_shots):
    return [{"f": f, "d": {"obs": {}, "info": {"shots": [
        {"name": "HarpyBeamTisiphone", "owner": 7, "x": 500.0, "y": 0.0, "angle": 0.0, "age": age}
        for age in ages]}}} for f, ages in frames_shots]


def test_replay_counts_a_shot_once_across_missed_frames():
    # The inferred launch wobbles by 0.02 s across two missed frames (as
    # live070b around frame 40066): still one launch (Codex review of ac49211).
    from offline_tisiphone_replay import FRAME_SECONDS, recorded_ticks
    rows = _ledger([(f, [(f - 100) * FRAME_SECONDS + (0.02 if f > 103 else 0.0)])
                    for f in (100, 101, 102, 103, 106, 107)])
    assert len(recorded_ticks(rows)) == 1


def test_replay_does_not_swap_overlapping_launches():
    # Two launches 0.03 s apart whose estimates both shift by 0.02 s after a
    # gap: two launches, not three (Codex review of ac49211).
    from offline_tisiphone_replay import FRAME_SECONDS, recorded_ticks
    rows = _ledger([(100, [0.1, 0.07]), (103, [0.1 + 3 * FRAME_SECONDS - 0.02, 0.07 + 3 * FRAME_SECONDS - 0.02])])
    assert len(recorded_ticks(rows)) == 2


_PLANNER_LOAD = planner.load  # before fixed_geometry replaces it


def test_a_map_refused_route_heading_takes_a_verified_one(monkeypatch):
    # live070b 40052 (Grok review of 751d5cb): the walls are scored with the
    # hero outside every band, and the route's heading 6 is refused by the
    # guard's map check, not by the walls. Heading 5 is clear of the map and
    # the beams; the guard used to hold instead. Replays the recorded fight
    # on the room map, so it needs the local run logs.
    import os
    from pathlib import Path
    import offline_tisiphone_replay as replay

    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    log = runtime / "logs" / "live070b.jsonl"
    inputs = [runtime.parent / "runs" / run / "inputs.jsonl" for run in replay.LOGS[0][1]]
    if not log.exists() or not all(path.exists() for path in inputs):
        pytest.skip("needs the session 070 logs")
    monkeypatch.setattr(planner, "load", lambda room: _PLANNER_LOAD(room, runtime / "geometry"))
    frames = replay.trim(next(replay.fights(log, "A_Boss03")))
    actions = [pair for pair in replay.live_actions(inputs, frames) if pair[0]["f"] <= 40052]
    decisions = replay.replay(HeuristicPolicy, actions)
    assert decisions[40052][:2] == (5, 0)  # heading 5, no button (IDLE)


def test_a_long_step_cannot_cross_a_band_between_samples():
    # Only the last tick's band (652 to 762 along) is still to pass at this
    # distance from her line; a 1,000-unit step along her line crosses it.
    # Five samples (250 apart) stepped over it (Codex review of 0c051d6).
    from agent.policy.heuristic import _SideBeamWalls, _TISIPHONE_RING_CLOCK_PAD
    now = 1.0
    last_front = SPEED * (now - (TICKS - 1) * TICK - _TISIPHONE_RING_CLOCK_PAD)
    lateral = last_front - 45  # tick 6 passed (front 65 beyond), tick 7 not
    walls = _SideBeamWalls((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), 0.0, now,
                           tuple(SPACING * tick for tick in range(TICKS)))
    assert walls.clearance((707, lateral), (707, lateral)) < 1
    assert walls.clearance((551, lateral), (551, lateral)) >= 1
    assert walls.clearance((900, lateral), (-100, lateral)) < 1


def test_the_fallback_needs_an_aligned_map():
    # Without an aligned map the candidate cannot be checked against mapped
    # walls and pits, so the guard holds as before (Codex review of 0c051d6).
    hero = (485, 300)
    _, route = lunge_then(hero, None, after=0.9)

    def stalled(policy):
        policy._walk_cue = ("ranged", "A_Boss03", 21)
        policy._failed_moves = {route[0]}

    _, action = lunge_then(hero, 0.69, after=0.9, prepare=stalled)
    assert action[0] == 0
