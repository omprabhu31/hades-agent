"""Tisiphone's whip combo (handoffs 092 and 093): step off her facing.

Only fields the bridge exports in `obs` are used: her position, facing and
the Fury3BeamCharge pose age. Positions are synthetic; the geometry (460 box
plus a 410-610 lunge along her facing, the 450 combo3 burst) is from 092.
"""

import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE, MOVEMENTS, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone, _UnionZone

BOSS = (6330.0, 3969.0)
CORE = 2 * 40 / math.sin(math.radians(10))  # the ring's dense core, as in the heuristic


def frame(hero, facing, cue=None, elapsed=None, boss=BOSS, name="Harpy3", room="A_Boss03"):
    enemy = {"id": 510595, "name": name, "x": boss[0], "y": boss[1],
             "angle": facing, "boss": True, "los": True, "hpFrac": 0.7}
    if cue:
        enemy["windup"] = {"kind": "pose", "name": "Fury3BeamCharge", "ago": cue}
    angle = math.degrees(math.atan2(-(boss[1] - hero[1]), boss[0] - hero[0]))  # facing her
    obs = {
        "hero": {"x": hero[0], "y": hero[1], "angle": angle, "weapon": "SwordWeapon"},
        "room": {"name": room, "depth": 21, "combat": True},
        "enemies": [enemy],
    }
    if elapsed is not None:
        obs["elapsed_frames"] = elapsed
    return obs


def forward(facing):
    return math.cos(math.radians(facing)), -math.sin(math.radians(facing))


def local(point, facing, origin=BOSS):
    """(along her facing, off it) from her position."""
    fx, fy = forward(facing)
    dx, dy = point[0] - origin[0], point[1] - origin[1]
    return dx * fx + dy * fy, -dx * fy + dy * fx


def at(facing, along, side=0.0):
    fx, fy = forward(facing)
    return BOSS[0] + fx * along - fy * side, BOSS[1] + fy * along + fx * side


def step(hero, action, elapsed=2):
    """Where the hero ends: a dash is 300, a walk 540 a second (0.05 s frames)."""
    if not action[0]:
        return hero
    dx, dy = combat_direction(action[0] - 1)
    stride = 300 if action[1] == DASH else 540 * 0.05 * elapsed
    return hero[0] + dx * stride, hero[1] + dy * stride


@pytest.fixture(autouse=True)
def fixed_geometry(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)


def test_union_of_one_disc_scores_as_the_disc():
    disc = _RangedZone(BOSS, 520)
    union = _UnionZone(520, [(BOSS, 520)])
    for point in ((BOSS[0] + 100, BOSS[1]), (BOSS[0] + 300, BOSS[1] - 200), (BOSS[0] + 700, BOSS[1] + 50)):
        assert union.clearance(point, point) == pytest.approx(disc.clearance(point, point), abs=0.01)


def test_corridor_exit_is_off_her_line_and_outside_the_disc():
    # On her line at 300 the nearest way out of disc and corridor is where
    # the disc meets the corridor's edge: (466, 230), 284 away.
    union = _UnionZone(520, [(BOSS, 520)], [(BOSS, (1.0, 0.0), -40, 1100, 230)])
    on_line = BOSS[0] + 300, BOSS[1]
    assert union._depth(on_line) == pytest.approx(math.hypot(math.sqrt(520 ** 2 - 230 ** 2) - 300, 230), abs=0.5)
    beyond = BOSS[0] + 800, BOSS[1]  # outside the disc, in the corridor: straight across
    assert union._depth(beyond) == pytest.approx(230, abs=0.5)
    assert union.clearance(beyond, beyond) < 1
    outside = BOSS[0] + 800, BOSS[1] + 300
    assert union.clearance(outside, outside) > 1
    # A walk from outside that crosses the corridor is caught along the way.
    assert union.clearance(outside, (BOSS[0] + 800, BOSS[1] - 300)) < 1


@pytest.mark.parametrize("facing", (0.0, 37.0, 45.0, 174.1, 290.6))
def test_long_charge_first_walk_gains_side_and_distance(facing):
    # A charge first seen at 0.3 s is past the early-dash cutoff: from the
    # first sample he walks off her line and still gains distance from her.
    hero = at(facing, 200)
    action = HeuristicPolicy(infer_stalls=False).act(frame(hero, facing, 0.3))
    assert action[1] not in (ATTACK, SPECIAL, DASH)
    end = step(hero, action)
    assert abs(local(end, facing)[1]) > 15
    assert math.dist(end, BOSS) > math.dist(hero, BOSS) + 15


def landings(hero, action):
    """The dash landings the policy checks: 0.75, 1.0 and 1.3 of 300."""
    dx, dy = combat_direction(action[0] - 1)
    return [(hero[0] + dx * 300 * f, hero[1] + dy * 300 * f) for f in (0.75, 1.0, 1.3)]


def outside_corridor(point, facing):
    along, side = local(point, facing)
    return abs(side) >= 230 or not -40 <= along <= 1100


@pytest.mark.parametrize("facing", (0.0, 37.0, 45.0, 174.1, 290.6))
@pytest.mark.parametrize("side", (0.0, 60.0, -100.0))
def test_long_charge_early_dash_keeps_the_ring_guard_and_leaves_the_corridor(facing, side):
    # First seen at 0.03 s the dash recovers before combo2's charge (1.0 s
    # after the long one's, at the earliest), so it is spent. Every landing
    # gains distance from her (he starts inside the core) and, where any
    # heading's landings all leave the slash corridor, the chosen one's do.
    hero = at(facing, 200, side)
    action = HeuristicPolicy(infer_stalls=False).act(frame(hero, facing, 0.03))
    assert action[1] == DASH
    ends = landings(hero, action)
    assert all(math.dist(end, BOSS) > math.dist(hero, BOSS) for end in ends)
    reachable = any(all(outside_corridor(end, facing) for end in landings(hero, (move, DASH)))
                    for move in range(1, 9))
    if reachable:
        assert all(outside_corridor(end, facing) for end in ends)


@pytest.mark.parametrize("age", (0.21, 0.25))
def test_long_charge_dash_cutoff(age):
    # Past 1.0 - 8 x 0.1 s the dash would not recover in time: he walks.
    facing = 0.0
    hero = at(facing, 200, 60)
    action = HeuristicPolicy(infer_stalls=False).act(frame(hero, facing, age))
    assert action[1] != DASH
    assert HeuristicPolicy(infer_stalls=False).act(frame(hero, facing, 0.19))[1] == DASH


def test_long_charge_late_walks_to_keep_the_dash():
    # First seen at 0.55 s (it is the whip), on her line at 300: the dash
    # would still be recharging when combo2's charge shows, so he walks off.
    facing = 290.6
    hero = at(facing, 300)
    action = HeuristicPolicy(infer_stalls=False).act(frame(hero, facing, 0.55))
    assert action[1] not in (ATTACK, SPECIAL, DASH)
    assert action[0]
    assert abs(local(step(hero, action), facing)[1]) > 15


@pytest.fixture
def south_edge(monkeypatch):
    def setup(gaps=(), room="A_Boss03"):
        # The live072 south-edge stall during the ring-length charge. A wall
        # covering the hero makes every mapped heading fail, as at that position.
        hero = (5474.0, 5381.0)
        boss = (5534.4, 5254.3)
        wall = {"id": 2, "vertices": [(5400, 5300), (5550, 5300), (5550, 5460), (5400, 5460)]}
        door = {"id": 10, "x": 6200.0, "y": 4000.0}
        grid = planner.RoomGrid({"room": room, "blocking_polygons": [wall], "gap_polygons": gaps,
                                 "anchors": {door["id"]: (door["x"], door["y"])}})
        monkeypatch.setattr(planner, "load", lambda *args, **kwargs: grid)
        obs = frame(hero, 241.1, 0.39, boss=boss, room=room)
        obs["doors"] = [door]
        return obs, hero, boss

    return setup


@pytest.mark.parametrize("all_failed", (False, True))
def test_unknown_terrain_keeps_moving_with_stall_memory(south_edge, all_failed):
    obs, hero, boss = south_edge()
    policy = HeuristicPolicy()
    down = MOVEMENTS.index("down")
    headings = set(range(1, len(MOVEMENTS)))
    policy._walk_cue = ("ranged", "A_Boss03", 21)
    policy._failed_moves = headings.copy() if all_failed else {down}

    action = policy.act(obs)

    assert policy._ranged_terrain_unknown
    move, button, _ = action
    assert move in headings
    if not all_failed:
        assert move not in policy._failed_moves
    assert button == IDLE
    assert math.dist(step(hero, action), boss) > math.dist(hero, boss)


def test_unknown_terrain_retries_failed_headings_when_untried_heading_has_a_pit(south_edge):
    pit = {"id": 3, "vertices": [(5520, 5427), (5540, 5427), (5540, 5447), (5520, 5447)]}
    obs, hero, boss = south_edge([pit])
    policy = HeuristicPolicy()
    pit_move = MOVEMENTS.index("down_right")
    policy._walk_cue = ("ranged", "A_Boss03", 21)
    policy._failed_moves = set(range(1, len(MOVEMENTS))) - {pit_move}

    for _ in range(2):
        action = policy.act(obs)
        assert policy._ranged_terrain_unknown
        assert not policy._gap_veto(pit_move)
        assert action[0] in policy._failed_moves
        assert action[1] == IDLE
        assert math.dist(step(hero, action), boss) > math.dist(hero, boss)


def test_ranged_stall_memory_reopens_heading_on_open_floor(south_edge):
    obs, hero, boss = south_edge()
    policy = HeuristicPolicy()
    down = MOVEMENTS.index("down")

    assert policy.act(obs)[0] == down
    assert policy.act(obs)[0] != down
    assert down in policy._failed_moves

    # The same charge continues, but the hero has moved past the mapped wall.
    shifted = frame((hero[0] + 350, hero[1]), 241.1, 0.49, boss=(boss[0] + 350, boss[1]))
    shifted["doors"] = obs["doors"]
    action = policy.act(shifted)
    assert not policy._ranged_terrain_unknown
    assert action[0] == down
    assert down not in policy._failed_moves


@pytest.mark.parametrize("shift", (80, 90, 104, 350))
@pytest.mark.parametrize("room", ("A_Boss03", "A_Boss01", "A_Boss02", "A_Combat01"))
def test_unknown_terrain_failures_expire_on_open_floor_in_any_room(south_edge, room, shift):
    # Lead fix after the round 2 review (Grok): a spell stuck against the
    # wall with terrain unknown fills the failed set heading by heading.
    # Outside A_Boss03 those failures must expire once the hero is clear,
    # or the hero idles on open floor, including the first clear cells
    # closer than the 105-unit expiry (Grok, 094 round 3: 80 to 104 units).
    obs, hero, boss = south_edge(room=room)
    policy = HeuristicPolicy()
    for _ in range(9):
        policy.act(obs)
        assert policy._ranged_terrain_unknown
    assert len(policy._failed_moves) >= 7

    shifted = frame((hero[0] + shift, hero[1]), 241.1, 0.49, boss=(boss[0] + shift, boss[1]), room=room)
    shifted["doors"] = obs["doors"]
    action = policy.act(shifted)
    assert not policy._ranged_terrain_unknown
    assert action[0] != 0
    assert not policy._failed_moves


@pytest.mark.parametrize("room", ("A_Boss03", "A_Boss01", "A_Combat01"))
def test_wall_edge_jitter_keeps_unknown_terrain_failures(south_edge, room):
    # Grok, 094 round 4: the hero stuck on the wall's west edge reads 1 unit
    # inside (terrain unknown) and outside (mapped) on alternate decisions.
    # A mapped sample must not wipe the failures from the inside one, or the
    # hero re-presses one failed heading and never tries the rest.
    obs, hero, boss = south_edge(room=room)
    policy = HeuristicPolicy()
    inside = []
    for index in range(24):
        position = (5400.0, 5381.0) if index % 2 == 0 else (5399.0, 5381.0)
        sample = frame(position, 241.1, 0.39, boss=boss, room=room)
        sample["doors"] = obs["doors"]
        move = policy.act(sample)[0]
        if index % 2 == 0:
            assert policy._ranged_terrain_unknown
            inside.append(move)
    # Every heading gets a turn inside before any is pressed a third time.
    first_repeat = next(i for i, move in enumerate(inside) if inside[:i].count(move) >= 2) \
        if any(inside.count(move) >= 3 for move in inside) else len(inside)
    assert len(set(inside[:first_repeat])) >= 6, inside


@pytest.mark.parametrize("gap", (1, 11, 19))
@pytest.mark.parametrize("room", ("A_Boss03", "A_Boss01", "A_Combat01"))
def test_full_unknown_stall_moves_on_the_next_mapped_cell(south_edge, room, gap):
    # Grok and Antigravity, 094 round 5: after every heading failed inside
    # the wall, the neighbouring mapped cell (under the 20-unit clear) must
    # still take a mapped-clear heading, not idle for good.
    obs, hero, boss = south_edge(room=room)
    policy = HeuristicPolicy()
    stuck = frame((5399.0 + gap, 5381.0), 241.1, 0.39, boss=boss, room=room)
    stuck["doors"] = obs["doors"]
    for _ in range(9):
        policy.act(stuck)
        assert policy._ranged_terrain_unknown
    assert len(policy._failed_moves) == len(MOVEMENTS) - 1

    outside = frame((5399.0, 5381.0), 241.1, 0.39, boss=boss, room=room)
    outside["doors"] = obs["doors"]
    move = policy.act(outside)[0]
    assert not policy._ranged_terrain_unknown
    assert move in {MOVEMENTS.index(name) for name in ("up_left", "left", "down_left")}


def _starts(facing):
    """On and beside her line, and on a circle just outside the core."""
    for along in (80, 200, 320, 440, 470, 520, 700):
        for side in (0.0, 60.0, -150.0):
            yield at(facing, along, side)
    for radius in (461, 465, 480):
        for off in (-60, -30, -10, 0, 10, 30, 60):
            turn = math.radians(off)
            yield at(facing, radius * math.cos(turn), radius * math.sin(turn))


@pytest.mark.parametrize("facing", (0.0, 37.0, 45.0, 174.1, 290.6))
@pytest.mark.usefixtures("open_view")
def test_no_walk_during_the_charge_ends_in_the_ring_core(facing):
    # Until the age rules the ring out (0.52 s), every step (every landing,
    # for the early dash) gains distance from her while inside the 460 core,
    # and none from outside ends in it (lead review: 461 units, 10 degrees
    # off a 45-degree facing).
    for hero, ages in ((hero, ages) for hero in _starts(facing) for ages in ((0.03, 0.3, 0.4, 0.5), (0.3, 0.4, 0.5))):
        start_point = hero
        policy = HeuristicPolicy(infer_stalls=False)
        for index, age in enumerate(ages):
            action = policy.act(frame(hero, facing, age, elapsed=None if not index else 2))
            if action[1] == DASH:
                assert age < 0.2, (start_point, age, action)
            end = step(hero, action)
            start = math.dist(hero, BOSS)
            for point in landings(hero, action) if action[1] == DASH else (end,):
                if start < CORE:
                    assert math.dist(point, BOSS) > start, (start_point, age, action)
                else:
                    assert math.dist(point, BOSS) >= CORE, (start_point, age, action)
            hero = end


@pytest.mark.parametrize("facing", (0.0, 37.0, 45.0, 174.1, 290.6))
@pytest.mark.usefixtures("open_view")
def test_whip_corridor_beyond_the_disc_is_left_without_closing_in(facing):
    # Once the age rules the ring out, on her line 600 away (past the disc,
    # inside the lunge corridor) he steps off the line and not back towards
    # her: of two equally good headings the one farther from her wins.
    hero = at(facing, 600)
    action = HeuristicPolicy(infer_stalls=False).act(frame(hero, facing, 0.6))
    end = step(hero, action)
    assert abs(local(end, facing)[1]) > 15
    assert math.dist(end, BOSS) >= math.dist(hero, BOSS)


def test_corridor_is_kept_through_her_lunge():
    # In the 0.4 s after the long charge she lunges up to 610 along her
    # facing: 700 out on her line he still steps off it and does not swing.
    facing = 0.0
    hero = at(facing, 700)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, facing, 0.57))
    policy.act(frame(hero, facing, 0.62, elapsed=1))
    action = policy.act(frame(hero, facing, elapsed=2))
    assert action[1] not in (ATTACK, SPECIAL)
    assert abs(local(step(hero, action), facing)[1]) > 15


def _combo2(policy, hero, facing, combo2_facing):
    """A long charge, its lunge hold, then combo2's short charge 0.6 s later,
    re-aimed. Returns the hero's position and the short charge's action."""
    policy.act(frame(hero, facing, 0.57))
    policy.act(frame(hero, facing, 0.62, elapsed=1))
    for _ in range(6):  # 0.6 s
        policy.act(frame(hero, facing, elapsed=2))
    return policy.act(frame(hero, combo2_facing, 0.04, elapsed=2))


def test_short_charge_dashes_off_the_new_facing():
    # She has turned to face him (combo2 re-aims): 300 along the new line.
    facing, combo2 = 0.0, 90.0
    hero = at(combo2, 300)
    action = _combo2(HeuristicPolicy(infer_stalls=False), hero, facing, combo2)
    assert action[1] == DASH
    assert abs(local(step(hero, action), combo2)[1]) >= 200


def test_short_charge_dashes_with_slow_decisions():
    # At 0.15 s a decision the long charge's early dash would not recover in
    # time, but combo2's own dash is still taken.
    facing, combo2 = 0.0, 90.0
    hero = at(combo2, 300)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, facing, 0.57))
    policy.act(frame(hero, facing, 0.72, elapsed=3))
    for _ in range(4):  # 0.6 s
        policy.act(frame(hero, facing, elapsed=3))
    action = policy.act(frame(hero, combo2, 0.04, elapsed=3))
    assert action[1] == DASH
    assert abs(local(step(hero, action), combo2)[1]) >= 200


def test_short_charge_walks_when_the_dash_is_recharging():
    facing, combo2 = 0.0, 90.0
    hero = at(combo2, 300)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, facing, 0.57))
    policy.act(frame(hero, facing, 0.62, elapsed=1))
    for _ in range(6):
        policy.act(frame(hero, facing, elapsed=2))
    policy._dash_wait = 4
    action = policy.act(frame(hero, combo2, 0.04, elapsed=2))
    assert action[1] not in (ATTACK, SPECIAL, DASH)
    assert abs(local(step(hero, action), combo2)[1]) > 15


def _lunge_gap(point, facing):
    """Distance from the combo2 lunge segment (0 to 610 along her facing)."""
    along, side = local(point, facing)
    return math.hypot(max(0.0, -along, along - 610), side)


def test_combo3_window_keeps_walking_off_the_line():
    # After the dash he keeps leaving the line through combo3 (0.55 s after
    # the short charge, a 450 burst wherever her lunge ended).
    facing, combo2 = 0.0, 90.0
    hero = at(combo2, 300)
    policy = HeuristicPolicy(infer_stalls=False)
    action = _combo2(policy, hero, facing, combo2)
    hero = step(hero, action)
    gap = _lunge_gap(hero, combo2)
    for _ in range(6):  # through 0.6 s after the charge, she is lunging
        action = policy.act(frame(hero, combo2, elapsed=2))
        assert action[1] not in (ATTACK, SPECIAL)
        hero = step(hero, action)
        assert _lunge_gap(hero, combo2) >= gap - 1e-6
        gap = _lunge_gap(hero, combo2)
    assert gap > 450 + 20


def test_a_charge_long_after_combo1_is_not_combo2():
    # 1.6 s after a long charge any new charge is a fresh opener (or the
    # ring), so it gets no burst zone and no late dash.
    facing = 0.0
    hero = at(facing, 300)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, facing, 0.57))
    policy.act(frame(hero, facing, 0.62, elapsed=1))
    for _ in range(8):  # 1.6 s
        policy.act(frame(hero, facing, elapsed=4))
    policy.act(frame(hero, facing, 0.3, elapsed=2))
    assert policy._tisiphone_whip is not None and not policy._tisiphone_whip[0]


def test_other_furies_unchanged_by_whip_state():
    # Megaera's and Alecto's rooms never see Tisiphone's whip state.
    facing = 0.0
    hero = at(facing, 300)
    policy = HeuristicPolicy(infer_stalls=False)
    _combo2(policy, hero, facing, 90.0)
    for name, room in (("Harpy", "A_Boss01"), ("Harpy2", "A_Boss02")):
        obs = frame(hero, facing, elapsed=2, name=name, room=room)
        fresh = dict(obs)
        fresh.pop("elapsed_frames")
        assert tuple(policy.act(obs)) == tuple(HeuristicPolicy(infer_stalls=False).act(fresh))
        assert policy._tisiphone_whip is None


def test_early_dash_does_not_trade_lightning_for_the_corridor():
    # Antigravity review of 82fb163: two drawn circles (age 0.55). Up-right
    # lands clear of both; straight up leaves the corridor but lands in a
    # circle. The corridor preference must not override the lightning.
    hero = (6530.0, 3949.0)
    obs = frame(hero, 0.0, 0.03)
    centres = ((6330, 3999), (6530, 3409))
    obs["groundWarnings"] = [{"kind": "HarpyLightningTisiphone", "x": x, "y": y, "age": 0.55} for x, y in centres]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    for end in landings(hero, action):
        assert all(_RangedZone(centre, 330, y_scale=0.5).clearance(end, end) >= 1 for centre in centres)


def test_corridor_preference_gives_way_when_no_dash_clears_the_lightning():
    # Antigravity review of 4bd4d6d: three circles in a column through the
    # hero. No dash clears all of them; up leaves the corridor but lands 9
    # units from a centre (0.055), while the diagonals keep 0.862.
    hero = (6530.0, 3949.0)
    obs = frame(hero, 0.0, 0.03)
    centres = ((6530, 3949), (6530, 3550), (6530, 4349))
    obs["groundWarnings"] = [{"kind": "HarpyLightningTisiphone", "x": x, "y": y, "age": 0.55} for x, y in centres]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    worst = min(_RangedZone(centre, 330, y_scale=0.5).clearance(end, end)
                for end in landings(hero, action) for centre in centres)
    assert worst > 0.5


def test_floor_needs_a_real_gain_from_inside_the_core():
    # Antigravity review of 82fb163: a step to the same distance (rounding
    # put it 1.6e-7 short) must not count as gaining distance.
    start = (BOSS[0] + 200.0, BOSS[1])
    radius = math.dist(start, BOSS)
    zone = _UnionZone(520, [(BOSS, 520)], floor=(BOSS, radius, start))
    same = BOSS[0], BOSS[1] + 200.0  # isosceles: the same distance, a quarter turn round
    short = BOSS[0], BOSS[1] + 200.0 - 1.6e-7
    farther = BOSS[0] + 201.0, BOSS[1]
    assert zone.clearance(same, same) == -1.0
    assert zone.clearance(short, short) == -1.0
    assert zone.clearance(farther, farther) > -1.0
    assert zone.clearance(start, start) > -1.0
    outside = _UnionZone(520, [(BOSS, 520)], floor=(BOSS, CORE, None))
    rim = BOSS[0] + CORE, BOSS[1]
    assert outside.clearance(rim, rim) > -1.0  # ending on the core's edge is not in it


def test_a_charge_past_the_combo2_ages_is_not_combo2():
    # Combo2's charge was last sampled at 0.09 s at most (31 chains). A
    # charge first seen at 0.2 s, even 0.6 s after a long one, is not it.
    facing = 0.0
    hero = at(facing, 300)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, facing, 0.57))
    policy.act(frame(hero, facing, 0.62, elapsed=1))
    for _ in range(6):
        policy.act(frame(hero, facing, elapsed=2))
    policy.act(frame(hero, 90.0, 0.2, elapsed=2))
    assert policy._tisiphone_whip is not None and not policy._tisiphone_whip[0]
