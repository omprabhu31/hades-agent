"""The waves of the Hydra's side heads drawn on screen: their rows and his dodge (handoff 327)."""
import math
from dataclasses import replace

import pytest

from agent.env import shot_view
from agent.env.actions import DASH
from agent.env.shot_view import BOX, ROARS, WEAPONS, ShotView
from agent.macro import planner
from agent.policy import HeuristicPolicy, roar_waves
from agent.policy.heuristic import _HYDRA_ROAR_DELAY, _HYDRA_ROAR_HALF, _HydraRoar
from scripts import shot_probe_report as report
from scripts.shot_rows_replay import Replay
from tests.test_dart_rows import act, warm
from tests.test_hydra import FAR, ROAR, fight, step, wave
from tests.test_shot_view import WITCH, Game, Grid, launch

NAME = "HydraRoar"


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def roar(**fields):
    return launch(**{"x": -900.0, "weapon": NAME, "t": 10.6, **fields})


def shots(game, t):
    game.until(t)
    return {shot.index: shot for shot in game.view.shots}


@pytest.mark.parametrize("hero", [(0, 0), (-900, -700), (-400, 800), (-1700, 300)])
def test_the_model_is_the_one_the_probe_report_scores(grid, hero):
    spec, weapon = report.WEAPONS[NAME], ROARS[NAME]
    assert WEAPONS[NAME] is weapon
    assert (weapon.barrel, weapon.speed, weapon.range, weapon.fuse, weapon.delay, weapon.acceleration, weapon.aim,
            weapon.floor) == tuple(spec[key] for key in (
                "barrel", "speed", "range", "fuse", "delay", "accel", "aim", "floor"))
    game, path = Game(roar(), x=hero[0], y=hero[1]), [(0.0, *hero), (20.0, *hero)]
    found = shots(game, 12.0)
    assert set(found) == {0, 1, 2}
    for index, shot in found.items():  # two separate calculations of the place
        x, y, alive, angle = report.fly(spec, roar(), index, game.t, path)
        assert alive and math.dist(shot.at(game.t), (x, y)) < 3
        assert (shot.angle - angle + 180) % 360 - 180 == pytest.approx(0, abs=1e-6)


def test_the_waves_go_to_where_he_was_half_a_second_before_and_not_along_the_facing(grid):
    game = Game(roar(angle=77.0))
    while game.t < 10.1 - 1e-9:
        game.step()
    game.hero["y"] = 600  # after the head has stopped turning
    found = shots(game, 10.7)
    assert [round(found[index].angle, 1) for index in (0, 1, 2)] == [0.0, -6.5, 6.5]


def test_the_fan_is_flattened_and_starts_slower_up_the_picture(grid):
    game = Game(roar(x=0, y=900))
    found = shots(game, 10.7)
    assert found[0].angle == pytest.approx(90)
    # 10 degrees on the floor are 15.2 as drawn.
    assert found[1].angle == pytest.approx(90 - 15.2, abs=0.1) and found[2].angle == pytest.approx(90 + 15.2, abs=0.1)
    assert found[0].start == pytest.approx(0.65)
    t = 1.5 - 0.08
    assert 900 - found[0].at(12.1)[1] == pytest.approx(300 * 0.65 * t + 225 * t * (t + 1 / 60), abs=0.1)
    assert found[0].model.flight(found[0].start) == pytest.approx(2.36, abs=0.02)  # 2.32 was logged
    assert found[0].model.lifetime == pytest.approx(2.16, abs=0.02)                # 2.15 sideways


def test_a_slow_start_flies_longer(grid):
    game = Game(roar(x=0, y=1400), y=0)
    game.until(12.85)  # 2.25 s: over for a wave along the picture, not for one up it
    assert 0 in {shot.index for shot in game.view.shots}
    assert not [shot for shot in shots(Game(roar(x=-1400)), 12.85).values()]


def test_the_replay_counts_a_late_hit_of_a_slow_start(grid):
    game = Game(roar(x=0, y=1400), y=0)
    replay = Replay("no file", roars=True)
    replay.shots = list(shots(game, 12.85).values())
    middle = next(shot for shot in replay.shots if shot.index == 0)
    x, y = middle.at(game.t)
    hit = {"t": game.t, "weapon": NAME, "x": x, "y": y}
    assert game.t - middle.launched > middle.model.lifetime
    assert replay._by_death(hit) is middle


def test_a_row_tells_only_what_is_drawn(grid):
    rows = Game(roar()).until(12.5)
    shown = [row for seen in rows.values() for row in seen]
    assert shown and all(set(row) == {"kind", "x", "y", "direction", "age"} and row["kind"] == "roar" for row in shown)
    assert all(row["x"] % 25 == 0 and row["y"] % 25 == 0 and row["direction"] % 10 == 0 for row in shown)
    # The age starts at its first row, not at the launch.
    first = min(t for t, seen in rows.items() if seen)
    assert rows[first][0]["age"] == 0 and first > 10.7


def test_a_row_does_not_change_with_the_shooter_the_launch_time_or_the_volley(grid):
    base = Game(roar()).until(12.5)
    assert Game(roar(owner=7, volley=99, seq=5, angle=200.0, ownerName="x")).until(12.5) == base


def test_only_in_the_plain_box_and_only_after_a_tenth_of_a_second_there(grid):
    assert ROARS[NAME].box == BOX == (810.0, 350.0)
    game = Game(roar(x=-1300))
    seen_at, entered = [], None
    while game.t < 12.9:
        rows = game.step()
        inside = [shot for shot in game.view.shots if abs(shot.at(game.t)[0]) <= 810 and abs(shot.at(game.t)[1]) <= 350]
        entered = game.t if inside and entered is None else entered
        seen_at += [game.t] if rows else []
        assert len(rows) <= len(inside)
    assert seen_at and seen_at[0] >= entered + 0.1 - 1e-6


@pytest.mark.parametrize("trait, given", [("SlowProjectileTrait", False), ("DemeterWeaponTrait", True)])
def test_rows_with_a_boon_that_slows_only_where_that_was_checked(grid, trait, given):
    # Her other boons do not slow the waves (handoff 357); this trait does.
    assert any(Game(roar(), traits=[{"name": trait}]).until(12.5).values()) is given


def test_no_row_for_the_main_heads_roars_though_their_waves_have_the_same_name(grid):
    for weapon in ("HydraRoar2", "HydraRoar3", "HydraRoar2Frenzy", "HydraRoarVolleyLeft"):
        assert weapon not in WEAPONS
        assert not any(Game(roar(weapon=weapon, projectile=NAME)).until(12.5).values())


def test_nothing_changes_for_the_other_weapons(grid):
    for name, weapon in WEAPONS.items():
        if name in ROARS:
            continue
        assert not weapon.floor and weapon.heading(33.0, 25) == 58.0
        assert weapon.flight(1.0) == weapon.lifetime and weapon.travelled(0.7) == weapon.travelled(0.7, 1.0)
    game, other = Game(launch(angle=40.0)), Game(launch(angle=40.0))
    other.view = ShotView(weapons={name: weapon for name, weapon in WEAPONS.items() if name not in ROARS})
    rows = game.until(11.5)
    assert any(rows.values()) and rows == other.until(11.5) and WITCH in shot_view.WEAPONS


def row(x, y, direction, age=0.2):
    return {"kind": "roar", "x": x, "y": y, "direction": direction, "age": age}


def test_he_dashes_across_a_drawn_wave_whose_head_he_never_saw():
    move, button, _ = act(warm(), row(-300, 0, 0))
    assert button == DASH and move in (2, 3, 4, 6, 7, 8)


def test_a_wave_that_is_past_or_flies_beside_him_brings_no_dash():
    base = act(warm())
    assert act(warm(), row(-300, 0, 180)) == base
    assert act(warm(), row(-300, 200, 0))[1] != DASH
    assert act(warm(), row(-800, 0, 0))[1] != DASH  # still 0.6 s away


def test_the_speed_and_direction_are_measured_from_the_rows():
    waves, x = [], -800.0
    for index in range(5):  # 500 units a second, nearly along the picture
        rows = [row(25 * round(x / 25), 0, 0, round(0.05 * index, 2))]
        waves = roar_waves.follow(waves, rows, 10 + 0.05 * index)
        x += 25
    found, = waves
    assert found.speed == pytest.approx(500 + 225 * 0.2, abs=1) and found.heading == 0
    assert not roar_waves.follow(waves, [], 10.3)


def test_two_waves_of_a_fan_keep_their_own_tracks():
    """One age, one rounded direction, 50 units apart: only the place to the side tells them apart."""
    def at(age, order):
        x = -500 + 25 * round(24 * age)
        return [row(x, y, 0, age) for y in ((0, 50) if order else (50, 0))]
    waves = roar_waves.follow([], at(0.2, True), 10.0)
    for index in range(1, 6):  # whatever the order of the rows
        waves = roar_waves.follow(waves, at(round(0.2 + 0.05 * index, 2), index % 2), 10 + 0.05 * index)
        assert [wave.first[0][1] for wave in waves] == [wave.point[1] for wave in waves]
    assert [wave.heading for wave in waves] == [0, 0]


def test_a_row_is_only_the_same_wave_if_its_age_fits_the_clock():
    waves = roar_waves.follow([], [row(-500, 0, 0, 0.2)], 10.0)
    later, = roar_waves.follow(waves, [row(-475, 0, 0, 0.25)], 10.6)  # 0.6 s on, but only 0.05 s older
    assert later is not waves[0] and later.first == ((-475, 0), 0.25)


def test_the_measured_heading_stays_within_the_rounding_of_the_rows_own():
    waves = roar_waves.follow([], [row(0, 0, 0, 0.2)], 10.0)
    found, = roar_waves.follow(waves, [row(150, -25, 0, 0.4)], 10.2)  # 9.5 degrees by the two places
    assert math.degrees(found.heading) == pytest.approx(5)


@pytest.mark.parametrize("away, known", [(0.4, True), (1.2, False)])
def test_a_wave_that_comes_back_is_known_for_a_while(away, known):
    waves, gone = [], []
    for index in range(5):  # 500 units a second
        waves = roar_waves.follow(waves, [row(-800 + 25 * index, 0, 0, round(0.05 * index, 2))],
                                  10 + 0.05 * index, gone)
    slow, = waves
    assert roar_waves.follow(waves, [], 10.25, gone) == [] and gone == [slow]
    roar_waves.follow([], [], 10.15 + away, gone)  # as at every decision
    place = -700 + 25 * round(slow.travel(away) / 25)
    back, = roar_waves.follow([], [row(place, 0, 0, round(0.2 + away, 2))], 10.2 + away, gone)
    assert (back is slow) == known and gone == []
    assert back.speed == (pytest.approx(500 + 450 * away, abs=100) if known else roar_waves.UNSEEN_SPEED)


@pytest.mark.parametrize("bad", [None, "x", [None], [{"kind": "roar"}], [row(math.nan, 0, 0)], [row(1e300, 0, 0)],
                                 [row("1", 0, 0)], [row(True, 0, 0)]])
def test_broken_rows_are_no_waves(bad):
    assert roar_waves.follow([], bad, 1.0) == []


def followed(rows=(), facing=180.0, after=180.0):
    """A side head 700 units east fires in view; `after` is its facing once it turns again."""
    policy = HeuristicPolicy()
    policy._hydra_waves = []
    step(policy, (0, 0), FAR, wave(None) | {"angle": facing, "windup": {"name": ROAR, "ago": 1.05}})
    step(policy, (0, 0), FAR, wave(0.03) | {"angle": after})
    policy._hydra_waves = roar_waves.follow([], list(rows), policy._game_now)
    return policy


def test_the_waves_follow_the_facing_from_before_the_fire_cue():
    found, = followed(facing=180.0, after=155.0)._hydra_roars
    assert math.degrees(found.axis) == pytest.approx(180)


def test_a_drawn_wave_takes_the_place_of_its_own_one_and_of_no_other():
    assert [found.half > 0 for found in followed()._hydra_undrawn_roars()] == [True]
    policy = followed([row(700, 0, 180)])
    left = policy._hydra_undrawn_roars()
    assert sorted(round(math.degrees(one.drawn) % 360) for one in left) == [173, 187] and all(not one.half for one in left)
    assert policy._hydra_waves[0].followed and policy._hydra_waves[0].speed < 400  # seen to leave, so its speed is known
    policy = followed([row(700, 0, 180), row(700, 0, 190), row(700, 0, 170)])
    assert policy._hydra_undrawn_roars() == []
    assert len(followed([row(0, -500, 180)])._hydra_undrawn_roars()) == 1  # somebody else's wave
    # Level with the head and as far along, but 300 units beside its line.
    assert len(followed([row(700, 300, 180)])._hydra_undrawn_roars()) == 1


@pytest.mark.parametrize("facing, start", [(180.0, 300.0), (90.0, 195.0)])
def test_a_side_heads_followed_wave_starts_slower_up_the_picture(facing, start):
    policy = followed(facing=facing, after=facing)
    found, = policy._hydra_roars
    assert found.side and found.start == pytest.approx(start)
    now = found.launch + 1.08  # one second of flight
    assert found.centre(now) == pytest.approx(start + 225)
    assert replace(found, side=False).centre(now) == pytest.approx(525)  # the main head's, as before


def test_a_wave_drawn_far_up_the_picture_is_still_its_heads_own_and_gets_its_speed():
    policy = followed(facing=90.0, after=90.0)
    found, = policy._hydra_roars
    policy._game_now = found.launch + 1.48  # 1.4 s of flight: 714 units, where 300 at the start would give 861
    x, y = found.origin
    # 80 units short of the reckoned place, as a late launch would have it
    policy._hydra_waves = roar_waves.follow([], [row(x, y - 634, 90)], policy._game_now)
    assert len(policy._hydra_undrawn_roars()) == 2
    assert policy._hydra_waves[0].speed == pytest.approx(195 + 450 * 1.4)


def test_a_wave_that_the_zone_leaves_out_would_reach_him_before_a_dash_protects():
    """Review of dbb74082: a wave over him or just before him brings no dash.

    By the speed it is reckoned with, that is. The part left out ends at travel(0.2) - 130. A wave strikes from 85 units
    ahead of its middle, and a dash protects from 0.05 s after the decision."""
    for speed in range(200, 1241, 20):
        wave_ = roar_waves.RoarWave((0, 0), 0.0, 0.0, 0.0, ((0, 0), 0.0), 0.0, float(speed))
        assert wave_.travel(0.2) - 130 < wave_.travel(0.05) + 85


def test_the_next_room_forgets_the_waves():
    policy = followed([row(700, 0, 180)])
    policy._hydra_waves_gone.append(policy._hydra_waves[0])
    policy.act(fight() | {"room": {"name": "B_Combat01", "depth": 25, "combat": True}})
    assert policy._hydra_waves == [] and policy._hydra_waves_gone == []


def test_a_wave_is_forgotten_after_its_second_also_when_nothing_was_asked_meanwhile():
    gone = []
    known, = roar_waves.follow([], [row(0, 0, 0, 0)], 10)
    assert roar_waves.follow([known], [], 10.05, gone) == [] and gone == [known]
    back, = roar_waves.follow([], [row(800, 0, 0, 1.1)], 11.1, gone)
    assert back is not known


def test_one_drawn_wave_stands_for_one_lane_of_two_fans():
    for order in (1, -1):
        policy = HeuristicPolicy()
        policy._game_now = 10
        fans = [_HydraRoar((0, 0), 0, 9.2, _HYDRA_ROAR_HALF, 1, side=True),
                _HydraRoar((75, 50), 0, 9.5, _HYDRA_ROAR_HALF, 2, side=True)]
        policy._hydra_roars = fans[::order]
        flown = fans[0].centre(10)
        policy._hydra_waves = roar_waves.follow([], [row(25 * round(flown / 25), 0, 0, 0)], 10)
        left = policy._hydra_undrawn_roars()
        # The other head's fan is still followed whole, and the speed is that of its own.
        assert sorted((one.owner, one.half > 0) for one in left) == [(1, False), (1, False), (2, True)]
        assert policy._hydra_waves[0].speed == pytest.approx(fans[0].start + 450 * (0.8 - _HYDRA_ROAR_DELAY))
