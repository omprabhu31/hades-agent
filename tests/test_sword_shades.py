"""The second swing of sword Shades (handoff 232)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _OVERHEAD, _hero_half_width, _SlamZone

# As recorded: from the wind-up to the first swing, and on to the second.
FIRST, NEXT, REACH = 0.52, 0.35, 330.0


def shade(clock, x=200.0, y=0.0, angle=180.0, ident=5, name="ShadeSwordUnit", first=FIRST):
    """A Shade `clock` seconds after its wind-up began."""
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 0.9, "los": True}
    if clock < first:
        return row | {"windup": {"name": "ShadeSword_PreAttack", "ago": round(clock, 2)}}
    return row | {"firedAgo": round(clock - first - (NEXT if clock >= first + NEXT else 0.0), 2)}


def act(policy, *enemies, at=(0.0, 0.0), view=0.0, frames=2, angle=0.0):
    return tuple(map(int, policy.act({
        "room": {"name": "C_Combat09", "depth": 31, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": angle, "hp": 100}, "elapsed_frames": frames,
        "view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}})))


def pair(start, step=0.05, every=10, phase=0, first=FIRST):
    """One pair of swings against the policy: which of them hit. He faces the Shade, and a swing of his roots him."""
    policy, (x, y), dash, action, hits = HeuristicPolicy(infer_stalls=False), start, None, (0, IDLE, 0), []
    facing, rooted = math.degrees(math.atan2(y, -x)), -1.0
    for tick in range(100):
        clock = tick / 100
        if tick % every == phase:
            action = act(policy, shade(clock, 0.0, 0.0, angle=0.0, first=first), at=(x, y), frames=every // 5,
                         angle=facing)
            if action[1] == DASH and (dash is None or clock + step > dash[0] + 0.85):
                dash, rooted = (clock + step, action[0]), -1.0
            elif action[1] in (ATTACK, SPECIAL) and clock >= rooted:
                rooted = clock + step + 0.33
        for nth, at in enumerate((first, first + NEXT)):
            safe = dash is not None and 0 <= clock - dash[0] < 0.24
            if abs(clock - at) < 1e-6 and math.hypot(x, y) < REACH and not safe:
                hits.append(nth + 1)
        dashing = dash is not None and 0 <= clock - dash[0] < 0.21
        move = dash[1] if dashing else action[0] if clock >= rooted else 0
        if move:
            ux, uy = combat_direction(move - 1)
            facing = math.degrees(math.atan2(-uy, ux))
            x, y = x + (14.0 if dashing else 5.4) * ux, y + (14.0 if dashing else 5.4) * uy
    return hits


@pytest.mark.parametrize("start", [(200.0, 0.0), (0.0, 180.0), (150.0, -150.0), (120.0, 60.0)])
def test_the_second_swing_misses(start):
    assert 2 not in pair(start)


def seen(*clocks, **place):
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in clocks:
        act(policy, shade(clock, **place))
    return policy


def zones(policy, *enemies, at=(0.0, 0.0)):
    return policy._blade_zones([(200.0, 1, 0, enemy) for enemy in enemies], at)


def test_he_dashes_if_he_can_no_longer_walk_out():
    policy = seen(0.4, 0.5, 0.56)
    assert zones(policy, shade(0.56))[1] is False  # the first swing is over, there is time
    for clock in (0.67, 0.78):
        act(policy, shade(clock))
    assert zones(policy, shade(0.78))[1] is True


def test_it_is_over_after_the_second_swing_and_the_next_one_counts_anew():
    policy = seen(0.4, 0.5, 0.6)
    assert zones(policy, shade(0.6))[0]
    for clock in (0.7, 0.81, 0.92, 1.03):
        act(policy, shade(clock))
    assert not policy._blades
    for clock in (0.1, 0.2):
        act(policy, shade(clock))
    assert policy._blades


def test_a_wind_up_broken_off_leaves_nothing():
    policy = seen(0.2, 0.3)
    calm = shade(0.3)
    del calm["windup"]
    for _ in range(5):
        act(policy, calm)
    assert not policy._blades


def test_an_older_swing_is_not_taken_for_the_first():
    policy = seen(0.3, 0.4)
    calm = shade(0.4) | {"firedAgo": 0.9}
    del calm["windup"]
    act(policy, calm)
    assert policy._blades[5].first is None


def test_out_of_the_picture_its_row_changes_nothing():
    def run(there):
        policy, out = seen(0.2, 0.3, 0.4), []
        for tick in range(5):
            rows = [shade(0.5 + tick / 10, x=1500.0)] if there else []
            act(policy, *rows, view=-1100.0)
            out.append(zones(policy, *rows))
        return out
    assert run(True) == run(False) and run(True)[1][0]


def test_other_shades_and_attacks_have_no_such_zone():
    policy = seen(0.4, 0.5, name="ShadeBowUnit")
    assert not policy._blades
    policy = seen(0.4, 0.5)
    act(policy, shade(0.6) | {"windup": {"name": "ShadeSword_AttackSwordOverHeadPreAttack", "ago": 0.0}})
    assert not policy._blades


def test_a_dodge_does_not_turn_on_a_nearer_enemy_out_of_the_picture():
    def run(there):
        policy, out = HeuristicPolicy(infer_stalls=False), []
        for tick in range(9):
            # The picture ends at x = 96 + 165 on the right; the swordsman is on the left.
            rows = [{"id": 9, "name": "ShadeBowUnit", "x": 300.0, "y": 60.0, "angle": 180.0, "hpFrac": 1.0, "los": True}]
            policy.act({
                "room": {"name": "C_Combat09", "depth": 31, "combat": True}, "hud": {},
                "enemies": [shade(tick * 0.11, x=-320.0, angle=0.0), *(rows if there else [])],
                "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100}, "elapsed_frames": 2,
                "view": {"x": -970.0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})
            targets = sorted([(320.0, 320.0, 0.0, shade(tick * 0.11, x=-320.0, angle=0.0)),
                              *([(306.0, -300.0, 60.0, rows[0])] if there else [])], key=lambda row: row[0])
            zones, dash = policy._blade_zones(targets, (0.0, 0.0))
            if zones:
                out.append(policy._evade_ranged(zones, {"room": {"name": "C_Combat09", "depth": 31}, "hero": {}},
                                                (0.0, 0.0), 0.0, targets, [], [], dash))
        return out
    assert run(True) == run(False) != []


def test_a_new_room_starts_without_the_old_shades():
    policy = seen(0.3, 0.4)
    assert policy._blades
    policy.act({"room": {"name": "C_Combat10", "depth": 32, "combat": True}, "hud": {}, "enemies": [],
                "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100}, "elapsed_frames": 2,
                "view": {"x": 0.0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})
    assert not policy._blades


def test_the_second_swing_is_not_taken_for_the_first():
    policy = seen(0.3, 0.4)
    for _ in range(4):
        act(policy, view=-1100.0)
    act(policy, shade(0.88))  # back in view just after the second
    assert not policy._blades


def test_a_wind_up_seen_from_the_middle_is_timed_by_its_swing():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0.3), view=-1100.0)
    act(policy, shade(0.41))
    assert policy._blades[5].late
    act(policy, shade(0.53))
    assert policy._blades[5].first is not None
    assert zones(policy, shade(0.53))[0]


@pytest.mark.parametrize("start", [(200.0, 0.0), (0.0, 180.0)])
@pytest.mark.parametrize("phase", [0, 5, 10, 15])
def test_with_slow_decisions_most_second_swings_miss(start, phase):
    assert 2 not in pair(start, every=20, phase=phase)


def test_with_three_of_them_he_stays_in_the_fight():
    policy = seen(0.4, 0.5, 0.6)
    others = [shade(3.0, x=-400.0, ident=ident) for ident in (6, 7)]
    assert zones(policy, shade(0.6))[0]
    assert zones(policy, shade(0.6), *others[:1])[0]
    assert zones(policy, shade(0.6), *others) == ([], False)


def test_with_everyone_out_of_the_picture_a_dodge_does_not_turn_on_megaera():
    def aims(where, room="A_Boss01"):
        policy = HeuristicPolicy(infer_stalls=False)
        meg = {"id": 3, "name": "Harpy", "boss": True, "x": where[0], "y": where[1], "angle": 0.0, "hpFrac": 0.5,
               "los": True}
        base = {"hud": {}, "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100}, "elapsed_frames": 2,
                "view": {"x": -970.0, "y": 0, "halfWidth": 1066, "halfHeight": 600}}
        policy.act({**base, "room": {"name": "A_Boss01", "depth": 14, "combat": True}, "enemies": [meg]})
        if room != "A_Boss01":
            policy.act({**base, "room": {"name": room, "depth": 15, "combat": True}, "enemies": []})
        zone = [policy._windup_escape_zone((300.0, 300.0, 0.0, shade(0.1, x=-250.0, angle=0.0)), 0.0)]
        row = [(400.0, -where[0], where[1], meg)] if room == "A_Boss01" else []
        return policy._evade_ranged(zone, {"room": {"name": room, "depth": 15}, "hero": {}}, (0.0, 0.0), 0.0, row,
                                    [], [], False)
    assert aims((300.0, -400.0)) == aims((300.0, 400.0))
    assert aims((0.0, -300.0), "C_Combat09") == aims((-300.0, 0.0), "C_Combat09")


@pytest.mark.parametrize("start", [(200.0, 0.0), (0.0, 180.0), (150.0, -150.0), (120.0, 60.0), (0.0, 230.0)])
@pytest.mark.parametrize("phase", [0, 5])
@pytest.mark.parametrize("first", [0.42, 0.45, 0.48, FIRST, 0.54])
def test_neither_swing_hits(start, phase, first):
    """On the wind-up he leaves the reach instead of dashing to the side of it (handoff 260)."""
    assert pair(start, phase=phase, first=first) == []


def test_the_first_swing_counts_however_many_there_are():
    policy = HeuristicPolicy(infer_stalls=False)
    crowd = [shade(0.2, x=200.0 + 250 * n, ident=5 + n) for n in range(3)]
    act(policy, *crowd)
    assert len(policy._blade_zones([(200.0, 1, 0, enemy) for enemy in crowd], (0.0, 0.0))[0]) == 2  # those near enough
    later = [shade(0.6, x=200.0 + 250 * n, ident=5 + n) for n in range(3)]
    for clock in (0.3, 0.4, 0.5):
        act(policy, *[shade(clock, x=200.0 + 250 * n, ident=5 + n) for n in range(3)])
    act(policy, *later)
    assert not policy._blade_zones([(200.0, 1, 0, enemy) for enemy in later], (0.0, 0.0))[0]


def test_a_wind_up_seen_from_its_middle_keeps_the_general_reflex():
    policy = HeuristicPolicy(infer_stalls=False)
    row = shade(0.0)
    row["windup"] = {"name": "ShadeSword_PreAttack", "ago": 0.0, "late": True}
    assert act(policy, row)[1] == DASH
    assert not zones(policy, row)[0]


def test_the_rest_after_a_dash_is_no_wall():
    """A thug's wind-up: he dashes, stands at the landing, and keeps the way he took."""
    policy = HeuristicPolicy()
    def thug(age):
        return {"id": 9, "name": "PunchingBagUnit", "x": 150.0, "y": 0.0, "angle": 180.0, "hpFrac": 1.0, "los": True,
                "windup": {"name": "EnemyWretchThugAttackCharge", "ago": round(age, 2)}}
    first = act(policy, thug(0.0))
    assert first[1] == DASH
    ux, uy = combat_direction(first[0] - 1)
    moves = [act(policy, thug(tick / 10), at=(min(tick, 2) * 100 * ux, min(tick, 2) * 100 * uy))[0] for tick in range(1, 7)]
    assert moves == [first[0]] * 6
    # Standing on beyond the rest is a wall.
    later = [act(policy, thug(tick / 10), at=(200 * ux, 200 * uy))[0] for tick in range(7, 10)]
    assert first[0] not in later[:2]


def test_outside_the_reach_a_wind_up_costs_no_dash():
    """The general reflex answers the pose from 420 on; its swing reaches 340."""
    policy = HeuristicPolicy(infer_stalls=False)
    assert all(act(policy, shade(clock, x=400.0))[1] != DASH for clock in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5))


def test_a_dash_the_wall_stopped_shows_the_wall_at_once():
    policy = HeuristicPolicy()
    row = {"id": 9, "name": "PunchingBagUnit", "x": 150.0, "y": 0.0, "angle": 180.0, "hpFrac": 1.0, "los": True}
    moves = [act(policy, row | {"windup": {"name": "EnemyWretchThugAttackCharge", "ago": tick / 10}})[:2] for tick in range(5)]
    assert moves[0][1] == DASH
    assert moves[4][0] != moves[0][0]


def test_a_dash_that_was_never_sent_leaves_no_rest():
    policy = HeuristicPolicy()
    act(policy, shade(0.0, x=100.0))
    policy._previous_button, policy._dash_from = DASH, (0.0, 0.0)
    policy.note_applied_button(IDLE)
    assert policy._dash_from is None


def test_no_swing_of_his_own_during_a_wind_up_within_reach():
    policy = HeuristicPolicy(infer_stalls=False)
    assert all(act(policy, shade(clock, x=120.0))[1] not in (ATTACK, SPECIAL) for clock in (0.0, 0.1, 0.2, 0.3, 0.4))


@pytest.mark.parametrize("others", [0, 2])
def test_a_pose_still_drawn_late_is_still_the_wind_up(others):
    """48 of 64 first swings came later than 0.52 s (Grok's review)."""
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.1, 0.2, 0.3, 0.4, 0.5, 0.54):
        crowd = [shade(clock, x=180.0 + 300 * n, ident=5 + n, first=0.56) for n in range(others + 1)]
        action = act(policy, *crowd)
    assert action[1] not in (ATTACK, SPECIAL)
    assert zones(policy, *crowd)[0]


OVERHEAD = "ShadeSword_AttackSwordOverHeadPreAttack"


def overhead(age, x=500.0, y=0.0, angle=180.0, name="ShadeSwordUnit"):
    """A sword Shade `age` seconds after its overhead pose starts: drawn for 0.50 s, then its wave leaves."""
    row = {"id": 1, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 1.0, "los": True}
    return row | ({"windup": {"kind": "pose", "name": OVERHEAD, "ago": age}} if age < 0.5 else {"firedAgo": age - 0.5})


def look(policy, *enemies, at=(0.0, 0.0), view=None):
    obs = {"room": {"name": "C_Combat09", "depth": 31, "combat": True}, "hud": {}, "enemies": list(enemies),
           "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2}
    return tuple(map(int, policy.act(obs | ({"view": view} if view else {}))))


@pytest.mark.parametrize("name, x, angle", [
    ("ShadeSwordUnit", 400.0, 180.0), ("ShadeSwordUnit", 550.0, 180.0), ("ShadeSwordUnit", 700.0, 180.0),
    ("ShadeSwordUnitElite", 400.0, 180.0), ("ShadeSwordUnitElite", 550.0, 180.0),
    ("ShadeSwordUnitElite", 400.0, 0.0)])  # with its back to him: the elite's second wave
@pytest.mark.parametrize("offset", [0.0, 0.03, 0.06, 0.09])
def test_the_overhead_blows_wave_does_not_meet_him(name, x, angle, offset):
    policy, at = HeuristicPolicy(), (0.0, 0.0)
    for tick in range(17):
        age = offset + tick / 10
        move, button, _ = look(policy, overhead(age, x=x, angle=angle, name=name), at=at)
        dx, dy = combat_direction(move - 1) if move and button not in (ATTACK, CAST) else (0.0, 0.0)
        reach = policy.config.dash_distance if button == DASH else 54.0
        for part in range(6):
            since, k = age + part / 60 - 0.5, part / 6
            point = at[0] + dx * reach * k, at[1] + dy * reach * k
            if button == DASH or not 0 <= since <= 1.33:
                continue
            # The second wave of an elite leaves from the same point, 115 ahead of it.
            middle = (115 if angle else -115) + 250 * since + 325 * since * since
            assert not (abs(x - point[0] - middle) < 30 + _hero_half_width((1, 0))
                        and abs(point[1]) < 40 + _hero_half_width((0, 1))), (age, point)
        at = at[0] + dx * reach, at[1] + dy * reach


def test_the_overhead_line_waits_while_a_swing_still_fits():
    """Its wave takes 1.5 s from the start of the pose to 700 away: no need to leave a fight at once."""
    policy = HeuristicPolicy(infer_stalls=False)
    shown = []
    for tick in range(12):
        look(policy, overhead(tick / 10, x=700.0))
        shown.append(any(isinstance(zone, _SlamZone) for zone in policy._lava_ranged))
    assert not any(shown[:6]) and all(shown[-3:])


def test_behind_the_overhead_wave_its_line_is_free():
    policy, free = HeuristicPolicy(infer_stalls=False), []
    for tick in range(15):
        look(policy, overhead(tick / 10, x=300.0), at=(0.0, 150.0))
        free.append(all(zone.clearance((0.0, 0.0), (0.0, 0.0)) >= 1 for zone in policy._lava_ranged))
    assert not free[7] and all(free[12:])  # its tail passes 300 out about 0.5 s after the blow


@pytest.mark.parametrize("name, waves", [("ShadeSwordUnit", [True, False]), ("ShadeSwordUnitElite", [True, True])])
def test_only_the_elite_sends_a_wave_backwards(name, waves):
    policy = HeuristicPolicy()
    look(policy, overhead(0.1, angle=150.0, name=name), at=(0.0, 400.0))
    zone = policy._lout_lunges[1, name].zone
    dx, dy = 400 * math.cos(math.radians(150)), -400 * math.sin(math.radians(150))
    ends = [(500 + dx, dy), (500 - dx, -dy)]
    assert [zone.clearance(end, end) < 1 for end in ends] == waves


@pytest.mark.parametrize("gone", [[], [overhead(0.6, x=1400.0)]], ids=["no row", "out of the picture"])
def test_an_overhead_blow_that_he_did_not_see_leaves_no_wave(gone):
    """Hard rule 5: the pose alone is no launch."""
    view = {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 450}
    policy = HeuristicPolicy()
    for tick, enemies in enumerate(([overhead(0.3)], [overhead(0.45)], gone, gone)):
        look(policy, *enemies, view=view)
        assert bool(policy._lout_lunges) is (tick < 2)


def test_an_overhead_pose_out_of_the_picture_changes_nothing():
    def run(there):
        policy, view = HeuristicPolicy(), {"x": 0, "y": 0, "halfWidth": 800, "halfHeight": 450}
        return [look(policy, *([overhead(tick / 10, x=1000.0)] if there else []), view=view) for tick in range(12)]
    assert run(True) == run(False)


def test_the_overhead_wave_is_the_recorded_one():
    """Front and tail at 115 + 250 t + 325 t^2, 30 either side; it leaves 0.50 s after the pose and runs 900 (372)."""
    for age in (0.1, 0.3, 0.6, 1.0, 1.33):
        middle = 250.0 * age + 325.0 * age * age
        assert _OVERHEAD.wave.tail(age) == pytest.approx(middle - 30.0)
        assert _OVERHEAD.wave.reaches(middle + 30.0) == pytest.approx(age)
    assert (_OVERHEAD.charge, _OVERHEAD.barrel, _OVERHEAD.half_width) == (0.50, 115.0, 40.0)
    assert _OVERHEAD.release >= 1.33 and _OVERHEAD.barrel + _OVERHEAD.along[1] >= 115.0 + 900.0


def test_the_overhead_line_is_kept_until_its_wave_is_over():
    policy, blocked = HeuristicPolicy(infer_stalls=False), []
    for tick in range(22):
        look(policy, overhead(tick / 10), at=(0.0, 200.0))
        # Far out on the line, just inside its end.
        blocked.append(any(zone.clearance((-500.0, 0.0), (-500.0, 0.0)) < 1 for zone in policy._lava_ranged))
    assert all(blocked[8:18]) and not any(blocked[19:])


def test_he_casts_from_beside_the_line_he_may_not_enter():
    """The enemy he wants is across the line: his way there is closed, his cast is not."""
    policy, at, seen = HeuristicPolicy(infer_stalls=False), (0.0, 80.0), []
    target = {"id": 2, "name": "ShadeBowUnit", "x": 0.0, "y": -350.0, "angle": 0.0, "hpFrac": 0.3, "los": True}
    for tick in range(15):
        move, button, _ = map(int, policy.act({
            "room": {"name": "C_Combat09", "depth": 31, "combat": True}, "hud": {}, "elapsed_frames": 2,
            "enemies": [overhead(tick / 10, x=600.0), target],
            "hero": {"x": at[0], "y": at[1], "angle": 90, "hp": 100, "castAmmo": 1}}))
        seen.append((move, button))
    held = [button for move, button in seen[9:14] if not move]
    assert len(held) == 5 and held.count(CAST) >= 2


def test_a_cast_beside_one_line_does_not_stand_on_another():
    """Two Shades: one wave closes his way on, the other is on its way to him (review of 372)."""
    policy = HeuristicPolicy(infer_stalls=False)
    target = {"id": 3, "name": "ShadeBowUnit", "x": 0.0, "y": -350.0, "angle": 0.0, "hpFrac": 0.3, "los": True}
    for tick in range(9):
        _, button, _ = map(int, policy.act({
            "room": {"name": "C_Combat09", "depth": 31, "combat": True}, "hud": {}, "elapsed_frames": 2,
            "enemies": [overhead(tick / 10, x=600.0), target, overhead(tick / 10 + 0.2, x=600.0, y=-80.0) | {"id": 2}],
            "hero": {"x": 0.0, "y": 0.0, "angle": 90, "hp": 100, "castAmmo": int(tick in (7, 8))}}))
        assert button != CAST


@pytest.mark.parametrize("ready, button", [(True, CAST), (False, IDLE)])
def test_a_cast_on_a_waves_line_needs_a_dash_to_end_it(monkeypatch, ready, button):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", property(lambda self: ready))
    monkeypatch.setattr(HeuristicPolicy, "_choose_combat", lambda *_, **__: (0, CAST, 3))

    def lanes(self, *_):
        self._cast_crossed = True
        return [], False
    monkeypatch.setattr(HeuristicPolicy, "_lout_lanes", lanes)
    assert look(policy, overhead(0.3))[1] == button


def test_the_elites_wave_backwards_leaves_a_moment_later():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):  # 1.05 s after the launch the second wave's middle is 510 out; he stands 530 out
        look(policy, overhead(tick / 10 + 0.05, x=415.0, angle=0.0, name="ShadeSwordUnitElite"))
    zones = [zone for zone in policy._lava_ranged if isinstance(zone, _SlamZone)]
    assert zones and min(zone.clearance((0.0, 0.0), (0.0, 0.0)) for zone in zones) < 1


def test_an_overhead_blow_called_off_leaves_no_wave():
    policy = HeuristicPolicy(infer_stalls=False)
    idle = {key: value for key, value in overhead(0.0, x=350.0).items() if key != "windup"}
    for age in (0.25, 0.35, 0.45):
        look(policy, overhead(age, x=350.0))
    for _ in range(4):
        look(policy, idle)
        assert not any(lane.released for lane in policy._lout_lunges.values())
    assert not policy._lout_lunges
