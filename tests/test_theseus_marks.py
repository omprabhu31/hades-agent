"""The passive's calibration rows and the action once a kind is allowed."""

import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.lightning import THESEUS_STRIKES, VISIBLE_AGE, visible_lightning
from agent.env.shot_view import unmeasured_slow
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, bull_sweep
from agent.policy.god_marks import LATE_CHILLED, SURE, GodMarks
from agent.policy.heuristic import _RangedZone, _SpinStrike


KIND = "TheseusAthenaUpgradePassive"
HERO = {"x": 6500, "y": 9000, "angle": 0, "weapon": "SwordWeapon"}
VIEW = {"x": 6500, "y": 9000, "halfWidth": 1200, "halfHeight": 650}


def warning(age, x=6500, y=9000):
    return {"kind": KIND, "x": x, "y": y, "age": age}


def test_calibration_rows_stay_in_info_until_enabled(monkeypatch):
    kind = "TheseusDemeterUpgradePassive"
    clear = dict(warning(0.95), kind=kind)
    row = dict(clear, volley=3, owner=12)
    assert visible_lightning([row], HERO, VIEW) == []
    monkeypatch.setitem(VISIBLE_AGE, kind, 0.30)
    assert visible_lightning([dict(clear, age=0.29), row, dict(clear, age=1.5), dict(clear, x=9000)],
                             HERO, VIEW) == [clear]


def act(monkeypatch, mark=None, action=(0, ATTACK, 0), urgent=False, wrath=False):
    monkeypatch.setitem(VISIBLE_AGE, KIND, 0.30)
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    policy = HeuristicPolicy()

    def choose(*args):
        policy._throw_due = urgent
        return action

    monkeypatch.setattr(policy, "_choose", choose)
    if wrath:
        monkeypatch.setattr(policy._wrath, "live", lambda now: True)
        monkeypatch.setattr(policy._wrath, "strikes", lambda *args: 0)
    obs = {"hero": dict(HERO), "room": {"name": "C_Boss01", "depth": 36, "combat": True},
           "screen": "InGameUI", "view": VIEW, "enemies": []}
    if mark:
        obs["groundWarnings"] = [mark]
    return tuple(policy.act(obs)[:2])


def test_steps_off_an_imminent_mark_when_walking_can_clear_it(monkeypatch):
    assert act(monkeypatch) == (0, ATTACK)
    assert act(monkeypatch, warning(0.6, x=7400)) == (0, ATTACK)
    movement, button = act(monkeypatch, warning(0.60, y=8860))
    assert movement and button == IDLE


def test_uses_dash_when_walking_would_leave_too_late(monkeypatch):
    movement, button = act(monkeypatch, warning(0.63))
    assert movement and button == DASH


def test_walk_turns_before_entering_a_mark_about_to_strike(monkeypatch):
    action = (1, IDLE, 0)
    assert act(monkeypatch, action=action) == (1, IDLE)
    move, button = act(monkeypatch, warning(0.52, x=6790), action=action)
    assert move != 1 and button == IDLE


@pytest.mark.parametrize("priority", [{"urgent": True}, {"wrath": True}, {"action": (1, DASH, 0)}])
def test_existing_emergency_keeps_priority(monkeypatch, priority):
    assert act(monkeypatch, warning(0.63))[1] == DASH
    assert act(monkeypatch, warning(0.63), **priority) == act(monkeypatch, **priority)


# From here on both bosses may be in the picture, and nothing of the policy is replaced (handoff 345).
AT = 6500.0, 9000.0


def theseus(x, y, **more):
    return {"id": 20, "name": "Theseus", "boss": True, "x": x, "y": y, "hpFrac": 1.0, "los": True, "angle": 270} | more


def bull(x, y, **more):
    return {"id": 21, "name": "Minotaur", "boss": True, "x": x, "y": y, "hpFrac": 1.0, "los": True, "angle": 180} | more


def decide(monkeypatch, looks, marks, before=AT):
    """The last of several looks at the pair, with `marks` drawn at that one only. He stood at `before` until then."""
    monkeypatch.setitem(VISIBLE_AGE, KIND, 0.30)
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    policy = HeuristicPolicy(infer_stalls=False)
    for index, enemies in enumerate(looks):
        x, y = AT if index == len(looks) - 1 else before
        obs = {"hero": dict(HERO, x=x, y=y, hp=100), "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {},
               "screen": "InGameUI", "view": VIEW, "enemies": enemies, "elapsed_frames": 2}
        if index == len(looks) - 1:
            obs["groundWarnings"] = marks
        action = tuple(map(int, policy.act(obs)[:2]))
    return policy, action


def landings(policy, move):
    dx, dy = combat_direction(move - 1)
    return [(AT[0] + dx * policy.config.dash_distance * part, AT[1] + dy * policy.config.dash_distance * part)
            for part in (0.75, 1.0, 1.3)]


def way(policy, move):
    end = landings(policy, move)[-1]
    return [tuple(a + (b - a) * part / 20 for a, b in zip(AT, end)) for part in range(21)]


# Marks on three sides, as in the review of 342.
THREE = [warning(0.63, x=6350), warning(0.63, y=8900), warning(0.63, y=9100)]


def test_the_dash_is_taken_when_it_ends_clear_of_both(monkeypatch):
    policy, (move, button) = decide(monkeypatch, [[theseus(6500, 8500), bull(7200, 9000)]], THREE)
    assert button == DASH and combat_direction(move - 1) == (1.0, 0.0)  # on his way to Asterius
    assert min(math.dist(point, (7200, 9000)) for point in way(policy, move)) > 220


def test_no_dash_through_asterius_or_to_his_side(monkeypatch):
    # The reviewer's case: it landed 60 units from him, and none of his attacks was on.
    policy, (move, button) = decide(monkeypatch, [[theseus(6500, 8600), bull(6740, 9000)]], THREE)
    assert not (policy._bull_near or policy._rush_near or policy._spin_due)
    assert button != DASH or min(math.dist(point, (6740, 9000)) for point in way(policy, move)) >= 219


@pytest.mark.parametrize("name", ["Theseus", "Minotaur"])
def test_no_landing_beside_a_body(monkeypatch, name):
    place = 6830, 9000
    rows = [theseus(*place)] if name == "Theseus" else [bull(*place), theseus(6500, 8300)]
    policy, (move, button) = decide(monkeypatch, [rows], THREE)
    nearest = 139 if name == "Theseus" else 219
    assert button != DASH or min(math.dist(point, place) for point in way(policy, move)) >= nearest


def test_no_dash_across_the_line_on_which_the_spear_comes_back(monkeypatch):
    # The reviewer's lane, 250 units to the east. He stood there when it was thrown.
    rest = bull(7300, 9000)
    looks = [[theseus(6750, 8600, windup={"name": "TheseusSpearThrow_Charge", "ago": ago}), rest]
             for ago in (1.2, 1.3)]
    # At the last look the dash he made at the throw has recharged, and the spear may still come back.
    looks += [[theseus(6750, 8600, firedAgo=0.02 + 0.1 * index), rest] for index in range(9)]
    policy, (move, button) = decide(monkeypatch, looks, THREE, before=(6750.0, 9000.0))
    lane = policy._spear_back[1]
    assert policy._game_now <= policy._spear_back[0] and lane.clearance(AT, AT) > 1
    assert policy._protective_dash_ready or button == DASH
    assert button != DASH or lane.clearance(AT, landings(policy, move)[-1]) >= 1


def test_no_dash_along_the_line_while_the_spear_can_be_let_go(monkeypatch):
    # He turns with the hero: only a dash across the line leaves it.
    monkeypatch.setattr(HeuristicPolicy, "_cross_bow_lines", lambda self, obs, at, move, button, check: (move, button))
    rows = [theseus(5700, 9000, angle=0, windup={"name": "TheseusSpearThrow_Charge", "ago": 1.35})]
    policy, (move, button) = decide(monkeypatch, [rows], THREE)
    assert button != DASH or min(abs(y - AT[1]) for _, y in landings(policy, move)) >= 100


def test_no_dash_into_the_reach_of_the_spin_he_winds_up(monkeypatch):
    # He is clear of it where he stands, but not where the dash would land.
    place = 7280, 9000
    policy, (move, button) = decide(
        monkeypatch, [[theseus(*place, windup={"name": "TheseusSpinPreview", "ago": 0.2})]], THREE)
    assert policy._spin is not None and not policy._spin_due
    assert button != DASH or min(math.dist(point, place) for point in way(policy, move)) >= 640


def test_no_dash_into_a_swing_about_to_come(monkeypatch):
    place = 7200, 9000
    policy, (move, button) = decide(monkeypatch, [[
        bull(*place, windup={"name": "MinotaurAttackSwings_PreAttack", "ago": 0.3}), theseus(6500, 8000)]], THREE)
    assert policy._bull_pair is not None and not policy._bull_near
    assert button != DASH or min(math.dist(point, place) for point in way(policy, move)) >= 560


def test_no_dash_towards_a_charge_he_winds_up(monkeypatch):
    place = 7100, 9000
    policy, (move, button) = decide(monkeypatch, [[
        bull(*place, windup={"name": "Minotaur_BullRushCharge", "ago": 0.05}), theseus(6500, 8000)]], THREE)
    assert policy._rush is not None and not policy._rush_near
    assert button != DASH or min(math.dist(point, place) for point in way(policy, move)) >= 560


def test_a_boss_out_of_the_picture_has_no_place(monkeypatch):
    """Whatever his row says there, the dash is the same."""
    def run(*rows):
        return decide(monkeypatch, [[theseus(6500, 8500), *rows]], THREE)[1]
    assert run() == run(bull(9000, 9000)) == run(bull(9400, 9000)) and run()[1] == DASH


def test_marks_out_of_reach_are_left_out_and_change_no_count(monkeypatch):
    monkeypatch.setitem(VISIBLE_AGE, KIND, 0.30)
    rows = [warning(0.40, x=x, y=y) for x in range(5000, 8001, 300) for y in range(8000, 10001, 250)]
    seen = GodMarks()
    seen.observe(0, 0.0, rows)
    every, near = seen.around(0.0, AT, 540.0), seen.around(0.0, AT, 540.0, 300.0)
    assert len(near.marks) < len(every.marks) and near.near == every.near
    for move in range(8):
        dx, dy = combat_direction(move)

        def farthest(at):
            gone = 300 * min(1.0, at / 0.21) + 540 * at
            return AT[0] + dx * gone, AT[1] + dy * gone
        assert near.strikes(0, farthest, 1.5) == every.strikes(0, farthest, 1.5)


def refused(monkeypatch, looks, before=AT, sent=0):
    """The policy after these looks, and the headings along which it would not dash out of a mark.

    Asked directly: with some of these attacks on, another dodge decides before the marks do."""
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    policy = HeuristicPolicy(infer_stalls=False)
    for index, enemies in enumerate(looks):
        x, y = AT if index == len(looks) - 1 else before
        policy._previous_move = sent or policy._previous_move
        obs = {"hero": dict(HERO, x=x, y=y, hp=100), "room": {"name": "C_Boss01", "depth": 36, "combat": True},
               "hud": {}, "screen": "InGameUI", "view": VIEW, "enemies": enemies, "elapsed_frames": 2}
        policy.act(obs)
    clear = policy._dash_off_the_pair(obs, AT)
    return policy, {move for move in range(1, 9) if not clear(move)}


def off_line(origin, point, through=AT):
    """How far a point lies from the line from `origin` through the hero."""
    dx, dy = through[0] - origin[0], through[1] - origin[1]
    return abs((point[0] - origin[0]) * dy - (point[1] - origin[1]) * dx) / math.hypot(dx, dy)


def allowed(refusals):
    return [move for move in range(1, 9) if move not in refusals]


@pytest.mark.parametrize("sent", range(1, 9))
def test_the_line_of_a_charge_counts_as_it_is_aimed_not_as_it_steers_his_walk(monkeypatch, sent):
    # The review of 345: with 5 sent before, a landing 119 units from the line passed.
    place = 6900.0, 9250.0
    policy, no = refused(monkeypatch, [
        [bull(6950, 9250, windup={"name": "Minotaur_BullRushCharge", "ago": 0.68})], [bull(*place, firedAgo=0.05)]],
        sent=sent)
    assert policy._rush is not None and 5 in no
    for move in allowed(no):
        assert min(off_line(place, point) for point in landings(policy, move)) >= 130


def test_no_dash_into_the_line_of_a_spear_just_thrown(monkeypatch):
    looks = [[theseus(6750, 8600, windup={"name": "TheseusSpearThrow_Charge", "ago": ago})] for ago in (1.2, 1.3)]
    policy, no = refused(monkeypatch, [*looks, [theseus(6750, 8600, firedAgo=0.02)]], before=(6750.0, 9000.0))
    policy._spear_back = None
    policy._stadium_zones = []  # by its flight alone
    lane = policy._stadium_spear.flight
    assert policy._game_now <= policy._stadium_spear.flight_until and lane.clearance(AT, AT) > 1
    clear = policy._dash_off_the_pair({"enemies": []}, AT)
    assert 1 in no and not clear(1) and clear(5)


def test_before_the_take_off_no_side_of_a_leap_is_safe(monkeypatch):
    place, leap = (7000.0, 9000.0), "MinotaurAttackSwings_PreAttackLeap"
    policy, no = refused(monkeypatch, [[bull(*place, windup={"name": leap, "ago": 0.05})]])
    for move in allowed(no):
        assert min(math.dist(point, place) for point in landings(policy, move)) >= 780
    assert {3, 7} <= no  # straight out of the lane, as the first version allowed
    # In the air his line is known: out of it to the side is right.
    assert not {3, 7} & refused(monkeypatch, [[bull(*place, leaping=True)]])[1]


@pytest.mark.parametrize("sent", range(1, 9))
def test_no_dash_along_the_throw_of_the_pair(monkeypatch, sent):
    monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", False)
    crouch = lambda ago: bull(6645, 9000, windup={"name": "Minotaur_Crouch", "ago": ago})
    looks = [[crouch(0.1 * index), theseus(6780 + ahead, 9000, angle=180)]
             for index, ahead in enumerate((75, 50, 25, 0, 0))]
    policy, no = refused(monkeypatch, looks, sent=sent)
    assert policy._throw is not None and policy._throw.stands is not None and {1, 5} <= no
    for move in allowed(no):
        assert min(off_line((6780, 9000), point) for point in landings(policy, move)) >= 120


def test_no_dash_into_the_blows_of_a_spin_under_way(monkeypatch):
    policy, no = refused(monkeypatch, [
        [theseus(7450, 9000, angle=180, windup={"name": "TheseusSpinPreview", "ago": 0.55})],
        [theseus(7400, 9000, angle=180, firedAgo=0.05)]])
    blows = [zone for zone in policy._stadium_zones if isinstance(zone, _SpinStrike)]
    assert len(blows) == 2 and all(zone.clearance(AT, AT) > 1 for zone in blows) and 1 in no and 5 not in no
    for move in allowed(no):
        assert all(zone.clearance(AT, landings(policy, move)[-1]) >= 1 for zone in blows)


def test_with_every_heading_refused_he_walks_or_goes_on(monkeypatch):
    # Asterius winds up right beside him: no dash gets out of the swing's reach.
    looks = [[bull(6680, 9000, windup={"name": "MinotaurAttackSwings_PreAttack", "ago": 0.1})]]
    assert refused(monkeypatch, looks)[1] == set(range(1, 9))
    meant = decide(monkeypatch, looks, [])[1]
    # No walk leaves this one in time.
    policy, action = decide(monkeypatch, looks, [warning(0.63)])
    assert not policy._bull_near and action == meant
    # Of these two a walk leaves one.
    move, button = decide(monkeypatch, looks, [warning(0.63), warning(0.60, y=8860)])[1]
    assert move and button == IDLE
    monkeypatch.setattr(HeuristicPolicy, "_dash_off_the_pair", lambda self, obs, position: lambda move: True)
    assert decide(monkeypatch, looks, [warning(0.63)])[1][1] == DASH
    assert decide(monkeypatch, looks, [warning(0.63), warning(0.60, y=8860)])[1][1] == DASH


def test_each_zone_is_kept_once_and_none_for_the_next_room(monkeypatch):
    policy, _ = refused(monkeypatch, [[bull(6950, 9000, windup={"name": "Minotaur_BullRushCharge", "ago": 0.68})],
                                      [bull(6900, 9000, firedAgo=0.05)]])
    assert policy._rush_zones and len(policy._stadium_zones) == 1
    policy.act({"hero": dict(HERO, hp=100), "room": {"name": "C_PostBoss01", "depth": 37, "combat": False}, "hud": {},
                "view": VIEW, "enemies": [], "elapsed_frames": 2})
    assert policy._stadium_zones == policy._rush_zones == []


@pytest.mark.parametrize("name", ["Theseus", "Minotaur"])
def test_a_boss_whose_bar_looks_empty_still_has_a_body(monkeypatch, name):
    """The bar is rounded to a hundredth: below half of one he lives on at 0.0 (second review)."""
    make, reach = (bull, 219) if name == "Minotaur" else (theseus, 139)
    policy, (move, button) = decide(monkeypatch, [[make(6740, 9000, hpFrac=0.0)]], THREE)
    assert button != DASH or min(math.dist((6740, 9000), point) for point in way(policy, move)) >= reach


def test_a_charge_that_is_past_does_not_forbid_the_dash(monkeypatch):
    looks = [[bull(6600, 9000, angle=180, windup={"name": "Minotaur_BullRushCharge", "ago": 0.65})],
             [bull(6560, 9000, angle=180, firedAgo=0.02)], [bull(6450, 9000, angle=180, firedAgo=0.12)],
             [bull(6350, 9000, angle=180, firedAgo=0.22)]]
    policy, _ = decide(monkeypatch, looks, [warning(0.63)])
    clear = policy._dash_off_the_pair({"enemies": looks[-1]}, AT)
    assert clear(1) and not clear(5)  # away from him, not after him
    policy, _ = decide(monkeypatch, looks[:1], [warning(0.63)])
    clear = policy._dash_off_the_pair({"enemies": looks[0]}, AT)
    assert not any(clear(move) for move in range(1, 9))  # he still turns


# Handoff 354: Poseidon's marks reach the policy, and strike later while Theseus is chilled.
SEA = "TheseusPoseidonUpgradePassive"
DEMETER = {"name": "DemeterWeaponTrait", "god": "Demeter"}


def wave(age, x=6500, y=9000):
    return {"kind": SEA, "x": x, "y": y, "age": age}


def test_of_all_his_gods_only_poseidons_and_athenas_marks_are_shown():
    assert {kind for kind in THESEUS_STRIKES if kind in VISIBLE_AGE} == {SEA, KIND}
    assert visible_lightning([wave(0.29), wave(0.30), wave(0.74), wave(0.75), wave(0.4, x=9000)], HERO, VIEW) == [
        wave(0.30), wave(0.74)]
    assert visible_lightning([warning(0.49), warning(0.50), warning(0.74), warning(0.75)], HERO, VIEW) == [
        warning(0.50), warning(0.74)]


@pytest.mark.parametrize("off", [(0, 0), (150, 0), (0, 90), (-120, -60)])
def test_from_the_moment_athenas_mark_is_surely_drawn_he_still_gets_out_of_it(monkeypatch, off):
    """Handoff 398: 0.25 s are left. A dash protects from 0.05 to 0.29 s after its order, a walk must have led him out."""
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    policy = HeuristicPolicy()
    monkeypatch.setattr(policy, "_choose", lambda *args: (0, ATTACK, 0))
    obs = {"hero": dict(HERO), "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "screen": "InGameUI",
           "view": VIEW, "enemies": [],
           "groundWarnings": visible_lightning([warning(0.50, HERO["x"] + off[0], HERO["y"] + off[1])], HERO, VIEW)}
    movement, button = policy.act(obs)[:2]
    x, y = combat_direction(movement - 1)
    way = 540.0 * (0.25 - 0.02 - 0.05)  # the strike may come a little early, the order works a little late
    assert movement and (button == DASH or ((x * way - off[0]) / 250) ** 2 + ((y * way - off[1]) / 150) ** 2 > 1)


def played(monkeypatch, ages, traits=(), at=AT, action=(0, ATTACK, 0), view=VIEW, shown=lambda age: age < 0.75, **more):
    """One mark under him at the start: what he does at each of its `ages`. The bridge's row ends with the fuse."""
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    policy, out, last = HeuristicPolicy(infer_stalls=False), [], None
    monkeypatch.setattr(policy, "_choose", lambda *args: action)
    for age in ages:
        obs = {"hero": dict(HERO, x=at[0], y=at[1], hp=100, traits=list(traits)), "hud": {}, "enemies": [],
               "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "screen": "InGameUI", "view": view,
               "elapsed_frames": 0 if last is None else round((age - last) / 0.05)}
        rows = visible_lightning([wave(age, **more)] if shown(age) else [], obs["hero"], view)
        if rows:
            obs["groundWarnings"] = rows
        out.append(tuple(map(int, policy.act(obs)[:2])))
        last = age
    return policy, out


def test_a_mark_still_counts_after_its_fuse_while_theseus_may_be_chilled(monkeypatch):
    """He stands just outside and would walk in: while it can come he must not."""
    beside, into = (6500.0, 9000.0 + 195 + 15 + 5), (3, IDLE, 0)
    assert combat_direction(3 - 1)[1] < -0.99  # up the picture
    ages = [0.65, 0.70, 0.80]
    chilled = played(monkeypatch, ages, [DEMETER], beside, into)[1]
    assert all(step != (3, IDLE) for step in chilled)
    plain = played(monkeypatch, ages, [], beside, into)[1]
    assert plain[0] != (3, IDLE) == plain[2]
    assert played(monkeypatch, [0.65, 0.95], [DEMETER], beside, into)[1][1] == (3, IDLE)  # it is over


def test_a_mark_cleared_before_its_time_is_forgotten_only_if_he_sees_that(monkeypatch):
    def left(view):
        policy, _ = played(monkeypatch, [0.4, 0.5], view=view, shown=lambda age: age < 0.45)
        return bool(policy._god_marks._drawn)
    assert not left(VIEW)
    policy = GodMarks()
    policy.observe(0, 1.0, [wave(0.4)])
    policy.observe(0, 1.1, [], in_view=lambda place: False)  # the picture has moved on
    assert policy._drawn
    policy.observe(1, 1.2, [])  # another room
    assert not policy._drawn


def test_no_marks_with_a_boon_whose_slowing_was_not_measured(monkeypatch):
    assert played(monkeypatch, [0.6])[1] != [(0, ATTACK)]
    assert played(monkeypatch, [0.6], [{"name": "SlowProjectileTrait"}])[1] == [(0, ATTACK)]
    # The second slowdown of a full Chill was measured. A row without a name says nothing.
    for trait in ({"name": "MaximumChillBonusSlow", "god": "Demeter"}, {"god": "Demeter"}, None):
        assert played(monkeypatch, [0.6], [trait] if trait else [])[1] != [(0, ATTACK)]
    assert not unmeasured_slow([None, "SlowProjectileTrait", {"name": "MaximumChillBonusSlow"}])


def test_a_dash_must_cover_every_moment_at_which_it_may_strike():
    marks = GodMarks()
    marks.observe(0, 0.0, [wave(0.60)], chilled=True)  # it comes in 0.13 to 0.32 s
    chilled = marks.around(0.0, AT, 540.0)
    marks.observe(0, 0.0, [wave(0.60)])
    plain = marks.around(0.0, AT, 540.0)

    def stands(at):
        return AT
    assert plain.strikes(0, stands, 1.0, (0.05, 0.29)) == 0 < SURE <= chilled.strikes(0, stands, 1.0, (0.05, 0.29))
    assert chilled.strikes(0, stands, 1.0, (0.05, 0.33)) == 0
    # The sooner he is out the better, and out for certain is best.
    ways = [chilled.strikes(0, lambda at: (AT[0], AT[1] + 1000 * max(0.0, at - wait)), 1.0) for wait in (0.0, 0.05, 1.0)]
    assert ways[0] < ways[1] < ways[2] == 1
    assert LATE_CHILLED >= 0.148  # live130


def beset(monkeypatch, mark, action=(0, IDLE, 0), **state):
    """His move with this mark drawn when the choice before it left the policy in `state`."""
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    policy = HeuristicPolicy(infer_stalls=False)

    def choose(*args):
        for name, value in state.items():
            setattr(policy, name, value)
        return action
    monkeypatch.setattr(policy, "_choose", choose)
    return tuple(map(int, policy.act({
        "hero": dict(HERO, hp=100), "hud": {}, "enemies": [], "screen": "InGameUI", "view": VIEW,
        "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "groundWarnings": [mark]})[:2]))


@pytest.mark.parametrize("due", ["_bull_due", "_rush_near", "_spin_due"])
def test_a_blow_that_is_due_goes_before_the_mark(monkeypatch, due):
    mark = wave(0.5, y=8860)
    assert beset(monkeypatch, mark) != (0, IDLE)
    assert beset(monkeypatch, mark, **{due: True}) == (0, IDLE)


@pytest.mark.parametrize("state", [
    {"_bull_near": True}, {"_stadium_zones": [_RangedZone((6500.0, 8700.0), 400.0)]}], ids=["beside Asterius", "in an attack"])
def test_the_dash_is_kept_for_what_else_is_on_him(monkeypatch, state):
    under = wave(0.5)  # too late to walk out of it
    assert beset(monkeypatch, under)[1] == DASH
    assert beset(monkeypatch, under, **state)[1] == IDLE
    # But a walk that gets him out in time is taken.
    move, button = beset(monkeypatch, wave(0.5, y=8860), **state)
    assert move and button == IDLE


def test_only_a_walk_the_plan_gave_is_left_as_it_is(monkeypatch):
    """Near Asterius' sweep the plan may have had no say: another attack on him, or his line unknown."""
    mark, near = wave(0.5, y=8860), {"_bull_near": True, "_bull_sweep": object()}
    assert beset(monkeypatch, mark, **near, _bull_answer=(0, IDLE)) == (0, IDLE)
    assert beset(monkeypatch, mark, **near)[0]
    assert beset(monkeypatch, mark, **near, _bull_answer=(5, IDLE))[0]  # something else replaced it


SWING = "MinotaurAttackSwings_PreAttack"


def of_a_pair(monkeypatch, x, y, angle, marks, *fired):
    """Asterius winds up for his pair at (x, y) from the hero, and after 0.7 s, or the `fired` looks, the marks are drawn."""
    looks = [[bull(AT[0] + x, AT[1] + y, angle=angle, windup={"name": SWING, "ago": tick / 10})] for tick in range(8)]
    looks += [[bull(AT[0] + x, AT[1] + y, angle=angle, firedAgo=ago)] for ago in fired]
    return decide(monkeypatch, looks, marks)


@pytest.mark.parametrize("x, angle", [(60, 180), (150, 180)])
def test_his_dash_through_the_swing_does_not_land_in_a_mark(monkeypatch, x, angle):
    plain = of_a_pair(monkeypatch, x, 0, angle, [])[1]
    dx, dy = combat_direction(plain[0] - 1)
    move, button = of_a_pair(monkeypatch, x, 0, angle, [wave(0.4, AT[0] + 300 * dx, AT[1] + 300 * dy)])[1]
    assert plain[1] == button == DASH and move != plain[0]


def test_his_walk_out_of_the_sweep_leads_into_no_mark(monkeypatch):
    policy, plain = of_a_pair(monkeypatch, 0, 150, 0, [], 0.02, 0.12, 0.22)
    assert plain[0] and plain == policy._bull_answer
    dx, dy = combat_direction(plain[0] - 1)
    policy, other = of_a_pair(monkeypatch, 0, 150, 0, [wave(0.4, AT[0] + 150 * dx, AT[1] + 150 * dy)], 0.02, 0.12, 0.22)
    assert other == policy._bull_answer != plain and other[0]


def test_beside_another_dodge_he_still_leaves_the_mark(monkeypatch):
    """He holds still as a dodge, clear of everything: the mark goes first. A dodge that is a dash stays."""
    def turn(action):
        monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
        policy = HeuristicPolicy(infer_stalls=False)

        def choose(*args):
            policy.reflex_movement = policy._ranged_walk = True
            return action
        monkeypatch.setattr(policy, "_choose", choose)
        return tuple(map(int, policy.act({
            "hero": dict(HERO, hp=100), "hud": {}, "enemies": [], "screen": "InGameUI", "view": VIEW,
            "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "groundWarnings": [wave(0.5, y=8860)]})[:2]))
    assert turn((0, IDLE, 0)) != (0, IDLE)
    assert turn((1, DASH, 0)) == (1, DASH)


def test_out_of_a_mark_he_walks_into_nothing_of_the_pair(monkeypatch):
    policy, _ = refused(monkeypatch, [[bull(6500, 9250), theseus(6500, 8000)]])
    clear = policy._walk_off_the_pair({"enemies": [bull(6500, 9250)]}, AT, None)
    down = next(move for move in range(1, 9) if combat_direction(move - 1)[1] > 0.99)
    assert not clear(down) and clear((down + 3) % 8 + 1)
    assert not policy._walk_off_the_pair({"enemies": []}, AT, lambda move: False)(1)
    # In an attack he goes no slower out of it than the dodge he meant.
    policy._stadium_zones = [_RangedZone((6500.0, 8900.0), 300.0)]
    assert policy._walk_off_the_pair({"enemies": []}, AT, None)(1)  # across: no nearer
    assert not policy._walk_off_the_pair({"enemies": []}, AT, None, down)(1)
    assert policy._walk_off_the_pair({"enemies": []}, AT, None, down)(down)


def struck_by(*centres):
    marks = GodMarks()
    marks.observe(0, 0.0, [wave(0.40, x, y) for x, y in centres])
    marks = marks.around(0.0, (60.0, 0.0), 540.0, 300.0)
    return lambda way, until: marks.strikes(0, way, until, (0.07, 0.27))


def test_the_dash_and_the_walk_out_of_asterius_swings_miss_the_mark_too():
    swings = bull_sweep.Swings((0.0, 0.0), 0.0, (0.1, 0.61))
    free, plain = bull_sweep.dash((60.0, 0.0), swings)
    dx, dy = combat_direction(plain - 1)
    struck = struck_by((60 + 297 * dx, 297 * dy))
    heeding = bull_sweep.dash((60.0, 0.0), swings, struck=struck)
    assert heeding[0] > 0 and heeding[1] not in (0, plain)
    # If every way out of the axe leads into one, the mark is the cheaper blow.
    assert bull_sweep.dash((60.0, 0.0), swings, struck=lambda way, until: 1)[1] == plain
    # Behind him he may stay, but for the mark.
    late, place = bull_sweep.Swings((0.0, 0.0), 0.0, (-0.25, 0.26)), (-250.0, 0.0)
    assert bull_sweep.walk(lambda at: place, late) == (bull_sweep.ENOUGH, 0)
    marks = GodMarks()
    marks.observe(0, 0.0, [wave(0.40, -250.0, 100.0)])
    marks = marks.around(0.0, place, 540.0)
    free, move = bull_sweep.walk(lambda at: place, late, struck=lambda way, until: marks.strikes(0, way, until))
    assert move and free > 0
