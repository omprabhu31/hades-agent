"""The Wave-Makers' waves as rows for the policy and in the dodge (handoff 174)."""
import copy
import json
import math

import pytest

from agent.env import shot_view
from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.lightning import EDGE_LEFT_SHARE, EDGE_WIDTH
from agent.env.shot_view import BOLTS, WAVES, WEAPONS, ShotView
from agent.macro import planner
from agent.policy.heuristic import (_DrawnWaveLane, _hero_half_width, _PETRIFY_DASH_HOLD, _WaveLane,
                                    HeuristicPolicy, LavaView, combat_direction)
from scripts import shot_probe_report as report
from scripts.shot_rows_replay import Replay
from tests.test_asphodel_telegraphs import band, enemy, grid as room_grid, release
from tests.test_shot_view import ROOM, WITCH, Game, Grid, death, launch

WAVE, FIRST, SECOND = WAVES
ALL = {**BOLTS, **WAVES}


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def wave(t=10.0, x=-700.0, y=0.0, weapon=WAVE, **fields):
    """Its facing in the row is wrong on purpose: he turns before he fires."""
    return launch(t, x, y, 77.0, weapon, **{"projectile": WAVE, **fields})


def waves(*launches, weapons=ALL, start=9.0, **hero):
    """A game that has watched the hero for a second, with the waves on."""
    game = Game(*launches, start=start, **hero)
    game.view = ShotView(weapons=weapons)
    return game


def shown(rows):
    return [t for t, seen in rows.items() if seen]


# The switch

def test_the_allow_list_turns_them_off(grid, monkeypatch):
    monkeypatch.setattr(shot_view, "WEAPONS", BOLTS)
    game = Game(wave(), start=9.0)
    game.view = ShotView()
    assert not any(game.until(12).values()) and not game.view.shots


def test_the_waves_are_on_in_play(grid):
    assert set(WEAPONS) >= set(ALL)
    game = Game(wave(), start=9.0)
    rows = game.until(12)
    assert shown(rows) and {row["kind"] for seen in rows.values() for row in seen} == {"wave"}


@pytest.mark.parametrize("before", [9.0, 9.9])  # with a leap between the two, and without
@pytest.mark.parametrize("weapon", WAVES)
def test_the_model_is_the_one_the_probe_report_scored(weapon, before):
    spec, model = report.WEAPONS[weapon], WAVES[weapon]
    path = [(9 + 0.05 * k, 40 * math.sin(k / 9), 300 * math.cos(k / 7)) for k in range(41)]
    launches = [wave(before, -650, 80, FIRST), wave(10.6, -600, 60, weapon, seq=2)]
    report.link_chained(launches)
    view = ShotView(weapons=ALL)
    for t, x, y in path:
        view._follow_hero({"x": x, "y": y}, t)
    view._take_launches(launches, ROOM, 11.0)
    shot = next(shot for shot in view.shots if shot.launched == 10.6)
    for t in (10.65, 10.9, 11.3, 11.9):
        x, y, alive, angle = report.fly(spec, launches[1], 0, t, path)
        assert alive and shot.at(t) == pytest.approx((x, y), abs=0.05)  # closed form against steps
        assert math.cos(math.radians(shot.angle - angle)) == pytest.approx(1)
    assert model.lifetime == pytest.approx(report.range_time(spec))


# Its aim, from where the hero was

def moving(game, until, y):
    """Steps with the hero at y(t)."""
    while game.t < until - 1e-9:
        game.hero["y"] = y(round(game.t + 0.05, 3))
        game.step()


def direction_to(y, x=-700.0):
    return math.degrees(math.atan2(-y, -x))


def test_a_wave_goes_to_where_he_was_half_a_second_before(grid):
    game = waves(wave())
    moving(game, 10.05, lambda t: 400 * (t - 9.0))
    assert game.view.shots[0].angle == pytest.approx(direction_to(200))


def test_the_second_wave_goes_to_where_he_was_after_the_first(grid):
    game = waves(wave(weapon=FIRST), wave(10.7, weapon=SECOND, seq=2, volley=8))
    moving(game, 10.75, lambda t: 200 * (t - 9.0))
    assert game.view.shots[-1].weapon == SECOND
    assert game.view.shots[-1].angle == pytest.approx(direction_to(200 * 1.3))


@pytest.mark.parametrize("launches", [[wave(weapon=SECOND)],
                                      [wave(weapon=FIRST, owner=5), wave(10.7, weapon=SECOND, seq=2)]])
def test_no_row_for_a_second_wave_without_its_first(grid, launches):
    game = waves(*launches)
    game.until(10.8)
    assert not any(shot.weapon == SECOND for shot in game.view.shots)


def test_no_row_when_he_was_not_seen_at_the_time_of_the_aim(grid):
    assert not any(waves(wave(), start=9.8).until(12).values())
    game = waves(wave())
    while game.t < 10.05:
        game.hero["x"] = None if 9.4 < game.t < 9.6 else 0
        game.step()
    assert not game.view.shots


def test_one_first_wave_serves_one_second_wave(grid):
    game = waves(wave(weapon=FIRST), wave(10.6, weapon=SECOND, seq=2, volley=8),
                 wave(11.2, weapon=SECOND, seq=3, volley=9))
    game.until(11.3)
    assert [shot.volley for shot in game.view.shots if shot.weapon == SECOND] == [8]


# The six gates

def test_gate_1_only_inside_the_box_of_the_attack_cues(grid):
    # Wider than the bolts' box since handoff 245, and never outside it.
    def nearest_edge(axis, starts):
        rows = [row for start in starts for seen in waves(wave(**{"x": 0, axis: start})).until(12).values() for row in seen]
        return min(row[axis] for row in rows)
    assert -910 - 12.5 <= nearest_edge("x", range(-1300, -960, 20)) < -850
    assert -450 - 12.5 <= nearest_edge("y", range(-900, -480, 20)) < -390


def test_the_bolts_keep_the_smaller_box():
    # And so does the second wave of a pair, whose direction is known less well.
    assert shot_view.BOX == (810.0, 350.0)
    assert {name for name, weapon in WEAPONS.items() if weapon.box != shot_view.BOX} == {WAVE, FIRST}
    assert WAVES[WAVE].box == WAVES[FIRST].box == shot_view.WAVE_BOX


def test_each_weapon_has_its_own_box_in_one_snapshot(grid):
    game = waves(*(wave(10 + k / 10, x=-1100 + 20 * k, seq=k + 1, volley=k + 1) for k in range(10)),
                 *(launch(10 + k / 10, -1000 + 20 * k, 0, 0.0, WITCH, seq=k + 50, volley=k + 50) for k in range(10)))
    both, edge = False, {}
    for seen in game.until(12).values():
        both |= len({row["kind"] for row in seen}) == 2
        for row in seen:
            edge[row["kind"]] = min(row["x"], edge.get(row["kind"], 0))
    assert both and -825 <= edge["bolt"] and edge["wave"] < -850


def test_a_picture_narrower_than_the_box_still_limits_the_waves(grid):
    game = waves(*(wave(10 + k / 10, x=-1000 + 20 * k, seq=k + 1, volley=k + 1) for k in range(12)))
    game.obs = {"view": {"x": 0, "y": 0, "halfWidth": 700, "halfHeight": 400}}
    rows = [row for seen in game.until(13).values() for row in seen]
    left = -700 * (1 - 2 * EDGE_LEFT_SHARE)  # the boons are drawn there
    assert rows and min(row["x"] for row in rows) >= left - 12.5
    assert max(row["x"] for row in rows) <= 700 - EDGE_WIDTH + 12.5


def test_gate_2_nothing_before_a_tenth_of_a_second(grid):
    rows = waves(wave()).until(10.5)
    assert shown(rows)[0] == 10.1 and rows[10.1][0]["age"] == 0


def test_gate_3_a_row_is_rounded_and_holds_nothing_else(grid):
    fired = wave(x=-703.21, y=-56.78, owner=876543, volley=987654, seq=765432)
    rows = waves(fired).until(11)
    for row in (row for seen in rows.values() for row in seen):
        assert set(row) == {"kind", "x", "y", "direction", "age"}
        assert row["kind"] == "wave" and row["x"] % 25 == row["y"] % 25 == row["direction"] % 10 == 0
    text = json.dumps(list(rows.values()))
    assert not any(hidden in text for hidden in ("703", "56.78", "876543", "987654", "765432", "Blood"))
    same = waves({**fired, "owner": 3, "volley": 4, "seq": 5, "ownerName": "Other", "elite": True}).until(11)
    assert list(same.values()) == list(rows.values())


def test_gate_4_the_first_wall_ends_it(grid):
    grid.wall = -300
    rows = waves(wave()).until(12)
    assert shown(rows) and max(row["x"] for seen in rows.values() for row in seen) <= -300


def test_gate_4_its_death_ends_it_under_its_projectile_name(grid):
    game = waves(wave(weapon=FIRST), wave(weapon=FIRST, seq=2, volley=8, owner=101, y=100))
    game.deaths = [{**death(10.42, WAVE), "weapon": FIRST}]
    rows = game.until(10.7)
    assert len(rows[10.4]) == 2 and len(rows[10.45]) == 1
    assert [shot.owner for shot in game.view.shots] == [101]


def test_gate_4_a_deflection_ends_it(grid):
    game = waves(wave())
    game.reflects = [{"seq": 1, "t": 10.32, "name": WAVE, "volley": 7}]
    rows = game.until(12)
    assert rows[10.3] and max(shown(rows)) <= 10.32


def test_gate_4_the_end_of_its_range_ends_it(grid):
    rows = waves(wave()).until(12)
    end = 10 + WAVES[WAVE].lifetime
    assert end - 0.3 < max(shown(rows)) < end


@pytest.mark.parametrize("change", [{"name": "A_Combat02"}, {"depth": 4}])
def test_gate_4_a_room_change_ends_it(grid, change):
    game = waves(wave())
    assert game.until(10.3)[10.3]
    game.room = {**game.room, **change}
    assert not any(game.until(12).values())


@pytest.mark.parametrize("fields", [{"frenzy": True}, {"frenzy": None}, {"eliteAttrs": ["Blink"]}, {"eliteSpeed": 0.3},
                                    {"projectile": WITCH}, {"projectile": None}, {"weapon": "BloodlessWaveFistOther"},
                                    {"room": "A_Combat02"}])
def test_gate_5_only_waves_in_the_checked_state(grid, fields):
    assert not any(waves({**wave(), **fields}).until(12).values())


def test_gate_5_no_rows_while_a_boon_may_slow_it(grid):
    assert not any(waves(wave(), traits=[{"name": "FreezeTimeDashTrait"}]).until(12).values())


# A deflection by the hero names no shot (live097)

def deflection(**fields):
    return {"seq": 1, "t": 10.32, "name": "_PlayerUnit", "volley": None, "attackerId": 100,
            "triggeredById": 40000, **fields}


@pytest.mark.parametrize("fields,left", [
    ({"volley": 7}, []), ({"volley": 70}, []), ({}, [102]), ({"attackerId": 999}, [102, 100]), ({"attackerId": None}, []), ({"triggeredById": 507739}, []),
    ({"triggeredById": None}, []),
])
def test_a_deflection_takes_the_shots_near_him_and_the_shooters(grid, fields, left):
    # 100 is the shooter, far off. 101 is near him at 10.32 and 102 is not.
    game = Game(launch(x=-1000), launch(x=-450, y=100, seq=2, volley=8, owner=101),
                launch(x=1000, angle=180.0, seq=3, volley=9, owner=102))
    game.reflects = [deflection(**fields)]
    game.until(10.3)
    assert len(game.view.shots) == 3
    game.until(10.5)
    assert sorted(shot.owner for shot in game.view.shots) == sorted(left)


def test_a_deflection_takes_every_shot_if_he_was_not_seen(grid):
    game = Game(launch(x=-1000), launch(x=1000, angle=180.0, seq=2, volley=9, owner=102))
    game.reflects = [deflection()]
    game.until(10.1)
    game.hero["x"] = None
    game.until(10.5)
    assert not game.view.shots


def test_a_deflection_without_a_time_takes_every_shot(grid):
    game = Game(launch(x=-1000), launch(x=1000, angle=180.0, seq=2, volley=9, owner=102))
    game.until(10.3)
    game.extra = {"reflects": [deflection(t=None)]}
    game.step()
    assert not game.view.shots


def test_a_deflection_is_measured_at_its_own_time(grid):
    """The row comes 0.1 s late. The shot was 390 from him then, and he has dashed away."""
    game = Game(launch(x=-600, owner=101))  # at 10.3 it is 374 from (0, 0)
    game.until(10.3)
    game.hero["x"] = 300
    game.step()
    game.step()
    game.extra = {"reflects": [deflection(t=10.3, attackerId=999)]}
    game.step()
    assert not game.view.shots


def test_a_shot_that_was_near_him_at_its_time_goes_although_it_has_flown_on(grid):
    game = Game(launch(x=160, owner=101))  # 386 from him at 10.3, 471 at 10.45
    game.until(10.4)
    game.extra = {"reflects": [deflection(t=10.3, attackerId=999)]}
    game.step()
    assert not game.view.shots


def test_a_deflection_spares_a_shot_for_as_long_as_it_flies(grid):
    """His path is kept for 3 s only, and the row is remembered for longer."""
    game = Game(launch(weapon="SpreadShotWeapon", x=1500, angle=180.0, owner=102))
    game.reflects = [deflection()]
    game.until(13.45)
    assert game.view.shots


# The dodge

def scene(*rows, enemies=(), hero=(0, 0), **fields):
    foe = {"id": 9, "name": "HeavyMelee", "x": hero[0] + 1500, "y": hero[1], "angle": 180, "hpFrac": 1, "los": True}
    obs = {"room": {"name": "B_Combat06", "combat": True},
           "hero": {"x": hero[0], "y": hero[1], "angle": 180, "hp": 50},
           "enemies": [foe, *enemies], "doors": [{"id": 10, "x": 0, "y": 0}], "elapsed_frames": 2, **fields}
    return {**obs, "shots": list(rows)} if rows else obs


def row(x, y, direction, age=0.0):
    return {"kind": "wave", "x": x, "y": y, "direction": direction, "age": age}


@pytest.fixture
def floor(monkeypatch):
    def use(**bands):
        built = room_grid(**bands)
        monkeypatch.setattr(planner, "load", lambda _: built)
    use()
    return use


def play(*scenes, policy=None):
    policy = policy or HeuristicPolicy(infer_stalls=False)
    for obs in scenes:
        action = [int(value) for value in policy.act(obs)]
    return action, policy


def sideways(move, direction):
    dx, dy = combat_direction(move - 1)
    angle = math.radians(direction)
    return abs(dx * math.sin(angle) + dy * math.cos(angle))


@pytest.mark.parametrize("x,y,direction", [(-700, 0, 0), (700, 0, 180), (0, -700, 270), (-500, 500, 50)])
def test_he_walks_out_of_the_way_of_a_far_wave(floor, x, y, direction):
    ahead = round(75 * math.cos(math.radians(direction))), -round(75 * math.sin(math.radians(direction)))
    (move, button, _), policy = play(scene(), scene(row(x - ahead[0], y - ahead[1], direction)),
                                     scene(row(x, y, direction, 0.1)))
    assert move and button == IDLE and sideways(move, direction) > 0.7
    assert policy._wave_commitment[2] == move


def test_he_dashes_out_of_the_way_of_a_near_wave(floor):
    move, button, _ = play(scene(), scene(row(-250, 0, 0)))[0]
    assert button == DASH and sideways(move, 0) > 0.7


@pytest.mark.parametrize("rows", [[], [row(-700, 900, 0)], [row(700, 0, 0)], [row(-700, 0, 180)],
                                  [{**row(-700, 0, 0), "kind": "other"}], [{**row(-700, 0, 0), "x": None}],
                                  [{**row(-700, 0, 0), "direction": float("nan")}], [None, 3]])
def test_no_change_without_a_wave_on_its_way_to_him(floor, rows):
    plain, _ = play(scene(), scene(), scene())
    action, policy = play(scene(), scene(*rows), scene(*rows))
    assert action == plain and not policy._wave_lanes


def test_one_wave_seen_twice_is_one_lane(floor):
    """Its release was seen, and then the wave itself."""
    unit = enemy(x=-700)
    release(unit, age=0.3)
    seen = scene(row(-550, 0, 0), enemies=[unit])
    _, policy = play(seen)
    assert len(policy._wave_shots) == 1
    lane, = policy._wave_lanes
    assert isinstance(lane, _DrawnWaveLane) and lane.owner == 1
    assert policy._wave_commitment[:2] == (lane.owner, lane.launch)
    heading = policy._wave_commitment[2]
    unit["firedAgo"] = 0.4
    play(scene(row(-475, 0, 0, 0.1), enemies=[unit]), policy=policy)
    assert len(policy._wave_lanes) == 1 and policy._wave_commitment[2] == heading


def test_one_wave_stays_one_lane_far_from_its_release(floor):
    """The facing at the release was 9 degrees off, which is 140 after 900."""
    unit = enemy(x=-900, angle=0)
    release(unit, age=0.3)
    policy, flown = HeuristicPolicy(infer_stalls=False), []
    for k in range(10):
        t = 0.3 + 0.1 * k
        way = 85 + WAVES[WAVE].travelled(t)
        at = [25 * round(v / 25) for v in (-900 + way * math.cos(math.radians(9)), -way * math.sin(math.radians(9)))]
        unit["firedAgo"] = t
        play(scene(row(*at, 10, round(0.1 * k, 2)), enemies=[unit]), policy=policy)
        assert policy._wave_shots and not any(type(lane) is not _DrawnWaveLane for lane in policy._wave_lanes)
        flown.append(way)
    assert flown[-1] > 900


@pytest.mark.parametrize("y,angle", [(200, 0), (0, 40)])
def test_a_wave_of_another_shooter_or_way_is_not_taken_for_it(floor, y, angle):
    """At the same time and as far on: only the shooter or the direction differs."""
    unit = enemy(x=-700, angle=0)
    release(unit, age=0.3)
    _, policy = play(scene(row(-550, y, angle), enemies=[unit]))
    assert any(type(lane) is not _DrawnWaveLane and lane.owner == 1 for lane in policy._wave_lanes)


def test_the_second_wave_of_a_pair_does_not_take_the_release_of_the_first(floor):
    """live096, B_Combat21: both waves had the key and the speed of the first."""
    unit = enemy(x=-900)
    release(unit, age=0.3)
    _, policy = play(scene(row(-750, 0, 0), enemies=[unit]))
    first, = policy._wave_lanes
    assert first.owner == 1
    unit["firedAgo"] = 0.4  # only one release was seen
    for rows in ([row(-675, 0, 0, 0.1), row(-775, 0, 0)], [row(-775, 0, 0), row(-675, 0, 0, 0.1)]):
        again = copy.deepcopy(policy)
        play(scene(*rows, enemies=[unit]), policy=again)
        one, two = sorted(again._wave_lanes, key=lambda lane: -lane.origin[0])
        assert all(isinstance(lane, _DrawnWaveLane) for lane in (one, two))
        assert (one.owner, one.launch) == (first.owner, first.launch) and one.measured
        assert two.owner < 0 and two.speed == 985 and not two.measured


def test_a_wave_far_from_where_the_release_puts_it_is_another(floor):
    unit = enemy(x=-900)
    release(unit, age=0.3)
    _, policy = play(scene(row(-300, 0, 0), enemies=[unit]))
    assert {type(lane) for lane in policy._wave_lanes} == {_WaveLane, _DrawnWaveLane}


@pytest.mark.parametrize("step,same", [(0.16, True), (0.12, False), (0.35, False)])
def test_the_row_must_age_as_the_clock_does(floor, step, same):
    """0.2 s on the policy's clock."""
    _, policy = play(scene(), scene(row(-700, 0, 0)))
    first, = policy._wave_lanes
    play(scene(row(-550, 0, 0, step), elapsed_frames=4), policy=policy)
    assert (policy._wave_lanes[0].owner == first.owner) == same


def test_the_speed_from_a_seen_release_is_kept(floor):
    unit = enemy(x=-700)
    release(unit, age=0.3)
    _, policy = play(scene(row(-550, 0, 0), enemies=[unit]))
    lane, = policy._wave_lanes
    assert lane.measured and lane.error == 30 and lane.speed == pytest.approx(150 + 1050 * 0.22)
    unit["firedAgo"] = 0.4
    play(scene(row(-525, 0, 0, 0.1), enemies=[unit]), policy=policy)
    assert policy._wave_lanes[0].speed == pytest.approx(150 + 1050 * 0.32)


def test_a_row_of_another_age_is_another_wave(floor):
    _, policy = play(scene(), scene(row(-700, 0, 0, 0.0)))
    first, = policy._wave_lanes
    play(scene(row(-600, 0, 0, 0.3)), policy=policy)
    assert policy._wave_lanes[0].owner != first.owner


def test_two_waves_are_two_lanes(floor):
    unit = enemy(x=-700)
    release(unit, age=0.3)
    for other in (row(-550, 0, 180), row(0, -400, 270), row(550, 0, 180)):
        _, policy = play(scene(other, enemies=[unit]))
        assert any(not isinstance(lane, _DrawnWaveLane) and lane.owner == 1 for lane in policy._wave_lanes)


def test_a_wave_is_followed_from_row_to_row(floor):
    _, policy = play(scene(), scene(row(-700, 0, 0)))
    first, = policy._wave_lanes
    assert first.speed == 985 and not first.measured
    play(scene(row(-625, 0, 0, 0.1)), policy=policy)
    lane, = policy._wave_lanes
    assert (lane.owner, lane.launch) == (first.owner, first.launch)
    assert lane.speed == pytest.approx(75 / 0.1 + 1050 * 0.05) and not lane.measured
    assert lane.forward_reach + lane.margin == pytest.approx(1300 - 75 + 77.5)  # what is left of its range
    play(scene(row(-525, 0, 0, 0.2)), policy=policy)
    lane, = policy._wave_lanes  # over all three rows, not the last two
    assert lane.speed == pytest.approx(175 / 0.2 + 1050 * 0.1)
    assert lane.measured and lane.error == pytest.approx(25 / 0.2)
    play(scene(row(-700, 0, 0)), policy=policy)  # another one, from further back
    lane, = policy._wave_lanes
    assert lane.owner != first.owner


def test_a_wave_that_is_leaving_him_does_not_stop_the_next_dodge(floor):
    before = scene(row(-90, 0, 0), row(-800, 0, 0))
    after = scene(row(50, 0, 0, 0.1), row(-725, 0, 0, 0.1))
    (move, button, _), policy = play(scene(), before, after)
    exposed = [lane for lane in policy._wave_lanes if lane.clearance((0, 0), (0, 0)) < 1]
    assert len(exposed) == 1 and move and sideways(move, 0) > 0.7


def test_the_sides_of_the_lane_cover_every_logged_hit(floor):
    """No wave hit him from further than 107 to its side; the rest is rounding."""
    _, policy = play(scene(), scene(row(-300, 0, 0)))
    lane, = policy._wave_lanes
    assert lane.margin >= 107 + 12.5 + 300 * math.tan(math.radians(5)) - 1


def test_a_lane_too_wide_to_leave_is_tried_at_its_plain_width(floor):
    """The way out is 170 wide: enough for the wave, not for its rounded direction."""
    floor(pits=[band(-1000, -100, 20), band(210, 1000, 21)])
    (move, _, _), policy = play(scene(), scene(row(-775, 0, 0)), scene(row(-700, 0, 0, 0.1)))
    assert combat_direction(move - 1)[1] > 0.7 and policy._wave_commitment
    assert policy._wave_lanes[0].margin > 170


SIDES = [band(-1000, -100, 20), band(100, 1000, 21)]


def corridor(x, step=75):
    """A wave comes to x in three rows, 0.1 s apart: enough to know its speed."""
    return [scene(), *(scene(row(x - step * (2 - k), 0, 0, 0.1 * k)) for k in range(3))]


def test_he_dashes_through_when_both_sides_are_shut(floor):
    floor(pits=SIDES)
    (move, button, _), policy = play(*corridor(-250))
    assert button == DASH and combat_direction(move - 1)[0] < -0.9
    assert policy._petrify_hold[0] == pytest.approx(policy._game_now + _PETRIFY_DASH_HOLD)


def test_no_dash_through_at_a_speed_that_is_a_guess(floor):
    floor(pits=SIDES)
    assert play(scene(), scene(row(-250, 0, 0)))[0][1] != DASH


def test_no_dash_through_from_too_far(floor):
    floor(pits=SIDES)
    assert play(*corridor(-600))[0][1] != DASH


@pytest.mark.parametrize("kind", ["lava", "pits"])
def test_no_dash_through_onto_lava_or_a_pit(floor, kind):
    ahead = {"id": 22, "vertices": [(-1500, -1000), (-150, -1000), (-150, 1000), (-1500, 1000)]}
    floor(**{kind: [*SIDES, ahead]})
    assert play(*corridor(-250))[0][1] != DASH


def test_no_dash_through_beside_lava_he_would_land_at(floor):
    """The way is dry, but not as wide as he is where he lands."""
    beside = {"id": 22, "vertices": [(-450, 10), (-200, 10), (-200, 90), (-450, 90)]}
    floor(pits=SIDES, lava=[beside])
    *before, last = corridor(-250)
    _, policy = play(*before)
    chosen, sidestep = [], policy._wave_sidestep
    policy._wave_sidestep = lambda *args: chosen.append(sidestep(*args)) or chosen[-1]
    assert play(last, policy=policy)[0][1] != DASH
    assert chosen and not any(chosen)  # refused here already, not by a later guard


def drawn(x, speed, error=0.0, direction=0):
    angle = math.radians(direction)
    return _DrawnWaveLane((x, 0), 120.0, ((math.sin(angle), math.cos(angle)),), speed=speed, measured=True, error=error)


def test_only_a_dash_towards_the_wave_goes_through_it():
    lane = drawn(-60, 1600)
    assert lane.dash_passes((0, 0), (-1, 0), 300)
    assert not any(lane.dash_passes((0, 0), way, 300) for way in ((1, 0), (0, 1), (0, -1)))


def test_a_dash_through_ends_within_the_cover_whatever_the_error():
    """v * 0.23 + 300 * 0.2 / 0.21 less 65 + 48 + 50 is how far the wave may be."""
    reach = 800 * 0.23 + 300 * 0.2 / 0.21 - 163
    assert drawn(-reach + 1, 800).dash_passes((0, 0), (-1, 0), 300)
    assert not drawn(-reach - 1, 800).dash_passes((0, 0), (-1, 0), 300)
    assert not drawn(-reach + 1, 800, error=10).dash_passes((0, 0), (-1, 0), 300)


def test_the_front_is_timed_to_his_body():
    lane = drawn(-700, 800)
    distance = 700 - 65 - 12.5 - 48
    t = lane.time_to_front((0, 0))
    assert 800 * t + 525 * t * t == pytest.approx(distance)
    late = lane.latest_front((0, 0))
    assert 800 * late + 525 * late * late == pytest.approx(700 - 65)


@pytest.mark.parametrize("x", [-64, 0, 35])
def test_no_time_is_left_once_the_front_is_on_him(x):
    assert drawn(x, 220).latest_front((0, 0)) == 0


def test_a_walk_that_is_a_little_late_is_better_than_none(floor):
    """The dash is spent, and the wave comes just before he is clear of the lane."""
    def run(x):
        policy = play(scene())[1]
        policy._wave_lanes = [drawn(x, 1000)]
        type(policy)._protective_dash_ready = property(lambda self: False)
        return policy._wave_sidestep(scene(), (0, 0), (0, IDLE, 0), [], [])

    ready = HeuristicPolicy._protective_dash_ready
    try:
        # Out after 0.074 + 125 / 540 = 0.305 s.
        in_time, late, too_late = (next(x for x in range(-900, 0) if drawn(x, 1000).time_to_front((0, 0)) < t)
                                   for t in (0.31, 0.29, 0.22))
        assert run(in_time)[1] == IDLE and sideways(run(in_time)[0], 0) > 0.7
        assert run(late)[1] == IDLE and sideways(run(late)[0], 0) > 0.7
        assert run(too_late) is None
    finally:
        HeuristicPolicy._protective_dash_ready = ready


def forced(*lanes, dash=False, monkeypatch=None):
    """What he does about just these lanes."""
    policy = play(scene())[1]
    monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", property(lambda self: dash))
    policy._wave_lanes = list(lanes)
    return policy._wave_sidestep(scene(), (0, 0), (0, IDLE, 0), [], [])


def front_in(t):
    return next(x for x in range(-900, 0) if drawn(x, 1000).time_to_front((0, 0)) < t)


def test_the_late_walk_keeps_the_terrain_guards(floor, monkeypatch):
    late = drawn(front_in(0.29), 1000)
    assert forced(late, monkeypatch=monkeypatch)
    floor(pits=[band(-1000, -100, 20), band(100, 1000, 21)])
    assert forced(late, monkeypatch=monkeypatch) is None
    floor()
    monkeypatch.setattr(LavaView, "walk_clear", lambda *_: False)  # the lava guard would replace it
    assert forced(late, monkeypatch=monkeypatch) is None


def test_the_late_walk_is_timed_to_the_first_of_two_waves(floor, monkeypatch):
    late, near = drawn(front_in(0.29), 1000), drawn(front_in(0.1), 1000)
    assert forced(late, near, monkeypatch=monkeypatch) is None


def test_a_wave_known_only_from_its_release_keeps_the_whole_delay(floor, monkeypatch):
    """Its time is a sample, so one such lane is enough for the longer delay."""
    late = drawn(front_in(0.32), 1000)
    pose = _WaveLane((-900.0, 0.0), 120.0, ((0.0, 1.0),), forward_reach=1300.0, age=0.0, launch=1.0, owner=1)
    assert pose.time_to_front((0, 0)) > 0.4
    assert forced(late, dash=True, monkeypatch=monkeypatch)[1] == IDLE
    assert forced(late, pose, dash=True, monkeypatch=monkeypatch)[1] == DASH


def test_he_dashes_when_a_walk_would_start_too_late(floor, monkeypatch):
    """0.285 s to walk out from the key press, but 0.305 from the picture."""
    wave = drawn(front_in(0.295), 1000)
    assert forced(wave, dash=True, monkeypatch=monkeypatch)[1] == DASH


def test_a_walk_is_not_charged_a_whole_decision(floor):
    """0.305 s to walk out, 0.33 with a whole decision: no dash for a front in 0.32."""
    policy = play(scene())[1]
    x = next(x for x in range(-900, 0) if drawn(x, 1000).time_to_front((0, 0)) < 0.32)
    policy._wave_lanes = [drawn(x, 1000)]
    assert policy._wave_sidestep(scene(), (0, 0), (0, IDLE, 0), [], [])[1] == IDLE


def test_no_dash_through_a_wave_only_known_from_its_release(floor):
    floor(pits=SIDES)
    unit = enemy(x=-450)
    release(unit, age=0.3)
    plain = {key: value for key, value in unit.items() if key != "firedAgo"}
    assert play(scene(enemies=[unit]))[0][1] == play(scene(enemies=[plain]))[0][1] != DASH


def test_he_does_not_swing_while_the_dash_protects_him(floor):
    floor(pits=SIDES)
    _, policy = play(*corridor(-250))
    close = {"id": 5, "name": "HeavyMelee", "x": -300, "y": 0, "angle": 0, "hpFrac": 1, "los": True}
    for _ in range(2):
        assert play(scene(enemies=[close], hero=(-200, 0)), policy=policy)[0][1] not in (ATTACK,)


def test_he_is_not_hit_closed_loop(floor):
    """A wave at him from every side on open ground, moved by the model and shown
    as ShotView would. A plain model of play, not evidence about it."""
    model = WAVES[WAVE]
    for degrees in range(0, 360, 15):
        for miss in (-60, 0, 60):
            angle = math.radians(degrees + 3)
            dx, dy = math.cos(angle), -math.sin(angle)
            start = -750 * dx - miss * dy, -750 * dy + miss * dx
            hero, policy, safe, velocity = [0.0, 0.0], HeuristicPolicy(infer_stalls=False), 0, (0, 0)
            for tick in range(int(model.lifetime * 60)):
                centre = [start[k] + (85 + model.travelled(tick / 60)) * (dx, dy)[k] for k in (0, 1)]
                if tick % 6 == 0:
                    rows = [row(25 * round(centre[0] / 25), 25 * round(centre[1] / 25),
                                10 * round((degrees + 3) / 10) % 360, round(tick / 60 - 0.2, 2))] if tick >= 12 else []
                    move, button = play(scene(*rows, hero=tuple(hero)), policy=policy)[0][:2]
                    if safe <= 0:
                        step = combat_direction(move - 1) if move else (0, 0)
                        speed = 300 / 0.21 if button == DASH and move else 540
                        safe = 13 if button == DASH and move else 0
                        velocity = step[0] * speed / 60, step[1] * speed / 60
                hero = [hero[0] + velocity[0], hero[1] + velocity[1]]
                safe -= 1
                gap = hero[0] - centre[0], hero[1] - centre[1]
                along, across = abs(gap[0] * dx + gap[1] * dy), abs(gap[0] * dy - gap[1] * dx)
                body = _hero_half_width((dx, dy)), _hero_half_width((-dy, dx))
                assert along > 60 + body[0] or across > 80 + body[1] or safe > 0, (degrees, miss, tick, hero)


def test_the_replay_scores_a_wave_that_goes_through_him(grid, tmp_path):
    fired = wave(t=10.0, x=-600)
    hit = 10.85  # it has flown 454 by then and its centre is 61 short of him
    rows = []
    for frame in range(80):
        t = round(9 + 0.05 * frame, 3)
        rows.append({"t": t, "k": "obs", "f": frame, "d": {
            "obs": {"room": {"name": ROOM, "depth": 3}, "hero": {"x": 0, "y": 0, "traits": []}},
            "info": {"heroDamage": [{"id": 5, "t": hit, "weapon": WAVE}] if t >= hit else [],
                     "probe163": {"worldT": t, "launches": [fired] if 0 <= t - 10 < 0.14 else [], "deaths": []}}}})
    log = tmp_path / "log.jsonl"
    log.write_text("\n".join(map(json.dumps, rows)))
    on, off = Replay(str(log), waves=True).run(), Replay(str(log)).run()
    assert on.count["hits"] == on.count["hits with a row 0.3 s before"] == 1 and on.count["rows"]
    assert not off.count["hits"] and not off.count["rows"]
