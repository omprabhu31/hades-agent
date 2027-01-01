"""Leave a closed ledge that a dodge carried the hero on to (handoff 179)."""

import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.combat import bank_pulse_reach
from agent.env.navigation import LavaView
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy
from agent.policy import heuristic

DOORS = [{"id": 520280, "x": 2661.1, "y": 6575},
         {"id": 520284, "x": 1707.7, "y": 6994.5}]
STALL = (6317.3, 7778.0)  # live099 B_Combat01, frames 53,659 to 60,949
PACING = (6325.0, 7794.0)  # one full step fits here, but only inside the ledge
TOWARDS_BRAZIER = 6  # back the way he came


@pytest.fixture
def ledge(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat01", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Combat01 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "B_Combat01", "depth": 17, "combat": True},
        "hero": {"x": STALL[0], "y": STALL[1], "angle": 180, "castAmmo": 0, "hp": 161, "maxHp": 175}, "hud": True,
        "doors": DOORS, "breakables": [],
        "enemies": [{"id": 9, "name": "BloodlessNaked", "x": 4011, "y": 7190, "hpFrac": 1.0},
                    {"id": 4, "name": "BloodlessNaked", "x": 5788, "y": 7812, "hpFrac": 1.0}],
        "elapsed_frames": 2,
    }
    aligned, mirror = grid.alignment(obs["doors"], breakables=())
    assert aligned and mirror is None
    view = LavaView(obs, grid, None)
    # The real stall: no certified dash, and no full step from where he stood.
    assert not any(view.open_walk(STALL, move) or view.dash_clear(STALL, move, 300) for move in range(1, 9))
    return obs, grid, view


def inside_wall(grid, point):
    return any(grid._intersecting_polygons(point, point, kind="wall"))


def play(ledge, start=STALL, *, seconds=20.0, blocked=0, frames=2, each=lambda obs, step: None):
    """Walk the policy through the navigator; `blocked` dashes stop at the wall."""
    obs, grid, view = ledge
    full = bank_pulse_reach(1.0)
    policy, navigator = UnstickPolicy(HeuristicPolicy()), navigation.Navigator({}, {})
    policy.configure_bank_pulses(full)
    hero = obs["hero"]
    hero.update(x=start[0], y=start[1])
    dashes, left, frame = [], None, 0
    for step in range(round(seconds / (frames * 0.05))):
        each(obs, step)
        frame += frames
        here = hero["x"], hero["y"]
        action = policy.act(obs)
        guard = min(full, policy.bank_pulse_guard) if policy.short_bank_pulse and action[1] == IDLE else None
        move, button, _ = map(int, navigator.adjust(
            action, obs, frame=frame, paused=policy.reflex_movement,
            approach_pulse=policy.approach_pulse, bank_guard=guard))
        policy.note_applied_movement(move)
        end = here
        if move and button == DASH:
            dashes.append((step * frames * 0.05, here, move))
            end = view.end(here, move, 300)
            if len(dashes) <= blocked:
                end = next(view.end(here, move, d) for d in range(0, 300, 3)
                           if inside_wall(grid, view.end(here, move, d + 20)))
            assert not view.intervals(here, end)
        elif move and button == IDLE:
            for distance in range(3, 19 if guard else 52, 3):
                point = view.end(here, move, distance)
                if not view.terrain_clear(end, point):
                    break
                end = point
            assert not view.intervals(here, end)
        hero.update(x=end[0], y=end[1])
        if math.dist(end, start) > 200:
            left = step * frames * 0.05
            break
    return left, dashes, policy.base


def test_he_dashes_back_over_the_brazier_after_a_short_stand(ledge):
    left, dashes, base = play(ledge)
    (when, _, move), = dashes
    assert heuristic._LEDGE_WAIT_SECONDS <= when < heuristic._LEDGE_WAIT_SECONDS + 1 and left == when
    assert move == TOWARDS_BRAZIER
    assert base.bank_pulse_guard == bank_pulse_reach(1.0)


def test_pacing_inside_the_ledge_counts_as_stuck(ledge):
    left, dashes, _ = play(ledge, PACING)
    assert heuristic._LEDGE_PACE_SECONDS <= left < heuristic._LEDGE_PACE_SECONDS + 4  # taps first
    assert len(dashes) == 1


def test_taps_use_the_narrow_guard_only_for_the_try(ledge):
    obs, _, view = ledge
    base = HeuristicPolicy()
    base.configure_bank_pulses(48.0)
    base._lava_view = view
    here = (6406.0, 7756.0)
    assert view.ledge_exit(here, 300)[0]
    now = 0.0
    for _ in range(200):
        base._game_now = now = now + 0.1
        move, button = base._leave_ledge(obs, here, 0, IDLE)
        if button == DASH:
            break
        if move:
            assert base.short_bank_pulse and base.bank_pulse_guard == navigation.NARROW_BANK_GUARD
            here = view.end(here, move, navigation.BANK_TAP)
            assert not view.intervals(here, here)
    assert button == DASH and base.bank_pulse_guard == 48.0 and not base.short_bank_pulse
    assert base._ledge_tries == 1


def test_an_enemy_hurt_during_a_try_ends_it(ledge):
    obs, _, view = ledge
    base = HeuristicPolicy()
    base.configure_bank_pulses(48.0)
    base._lava_view = view
    here = (6406.0, 7756.0)
    now, move = 0.0, 0
    while not move:
        base._game_now = now = now + 0.1
        move, _ = base._leave_ledge(obs, here, 0, IDLE)
    base._game_now = now = now + 0.1
    base.bank_pulse_guard = 48.0  # other rules reset it on every decision
    assert base._leave_ledge(obs, here, 0, IDLE)[0] == move and base._ledge_tries == 1
    obs["enemies"][0]["hpFrac"] = 0.8
    base._game_now = now + 0.1
    assert base._leave_ledge(obs, here, 0, IDLE) == (0, IDLE)
    assert base._ledge_try is None and base.bank_pulse_guard == 48.0


def start_tapping(ledge):
    obs, _, view = ledge
    base = HeuristicPolicy()
    base.configure_bank_pulses(48.0)
    base._lava_view = view
    here, move = (6406.0, 7756.0), 0
    while not move:
        base._game_now += 0.1
        move, _ = base._leave_ledge(obs, here, 0, IDLE)
    assert base.bank_pulse_guard == navigation.NARROW_BANK_GUARD
    return base, here


@pytest.mark.parametrize("pause", [
    lambda obs, base: obs["enemies"][1].update(windup={"kind": "pose", "name": "X", "ago": 0.1}),
    lambda obs, base: setattr(base, "_dash_wait", 2),
    lambda obs, base: setattr(base, "_previous_button", DASH),
])
def test_a_pause_in_a_try_gives_back_the_full_tap_guard(ledge, pause):
    base, here = start_tapping(ledge)
    pause(ledge[0], base)
    base._game_now += 0.1
    assert base._leave_ledge(ledge[0], here, 0, IDLE) == (0, IDLE)
    assert base.bank_pulse_guard == 48.0 and base._ledge_try is not None


def test_turning_to_stone_ends_a_try(ledge):
    base, here = start_tapping(ledge)
    base._break_petrify(ledge[0], ledge[0]["hero"], here)
    assert base._ledge_try is base._ledge_still is base._ledge_near is None
    assert base.bank_pulse_guard == 48.0


def test_a_long_stall_keeps_its_own_narrow_guard(ledge):
    base, here = start_tapping(ledge)
    base._island_stuck_decisions = navigation.NARROW_BANK_IDLE_DECISIONS
    base._narrow_stuck_bank(ledge[0], here)
    base._end_ledge_try()
    assert base.bank_pulse_guard == navigation.NARROW_BANK_GUARD


def test_a_blocked_dash_is_not_repeated_and_the_tries_run_out(ledge):
    left, dashes, base = play(ledge, seconds=60, blocked=99)
    assert left is None
    assert len(dashes) <= heuristic._LEDGE_TRIES == base._ledge_tries
    for index, (_, point, move) in enumerate(dashes):
        assert not any(move == other and math.dist(point, before) < navigation.NARROW_BANK_GUARD
                       for _, before, other in dashes[:index])
    assert len(dashes) >= 2
    assert base._ledge_try is None and base.bank_pulse_guard >= navigation.NARROW_BANK_GUARD


def test_after_one_blocked_dash_another_way_works(ledge):
    left, dashes, _ = play(ledge, blocked=1)
    assert left is not None and len(dashes) == 2


@pytest.mark.parametrize("change, seconds", [
    (lambda obs: obs["enemies"][1].update(windup={"kind": "pose", "name": "X", "ago": 0.1}),
     heuristic._LEDGE_FIRE_SECONDS - 0.5),  # a stand under fire is bounded
    (lambda obs: obs["room"].update(combat=False), 10),
    (lambda obs: [enemy.update(invulnerable=True) for enemy in obs["enemies"]], 10),
])
def test_a_threat_or_a_finished_fight_starts_no_try(ledge, change, seconds):
    change(ledge[0])
    _, dashes, base = play(ledge, seconds=seconds)
    assert not dashes and base._ledge_tries == 0


def test_a_press_restarts_the_wait(ledge):
    obs, _, view = ledge
    base = HeuristicPolicy()
    base.configure_bank_pulses(48.0)
    base._lava_view = view
    for step in range(100):
        base._game_now = step * 0.1
        assert base._leave_ledge(obs, STALL, 0, ATTACK if step % 20 == 0 else IDLE)[1] != DASH
    assert base._ledge_tries == 0


def test_open_ground_is_left_to_the_other_rules(ledge):
    obs, _, view = ledge
    base = HeuristicPolicy()
    base.configure_bank_pulses(48.0)
    base._lava_view = view
    here = (5400.0, 7900.0)
    assert view.ledge_exit(here, 300) is None and view.open_walk(here, 1)
    for step in range(200):
        base._game_now = step * 0.1
        assert base._leave_ledge(obs, here, 0, IDLE) == (0, IDLE)
    assert base._ledge_tries == 0


def test_a_new_room_gets_its_own_tries(ledge):
    obs, _, view = ledge
    base = HeuristicPolicy()
    base.configure_bank_pulses(48.0)
    base._lava_view = view
    base._leave_ledge(obs, STALL, 0, IDLE)
    base._ledge_tries = heuristic._LEDGE_TRIES
    base._leave_ledge({**obs, "room": {**obs["room"], "depth": 18}}, STALL, 0, IDLE)
    assert base._ledge_tries == 0


def test_a_hop_needs_a_dry_path_a_free_landing_and_a_small_obstacle(ledge, monkeypatch):
    obs, grid, view = ledge
    assert 0 < view.hop_obstacle(STALL, TOWARDS_BRAZIER, 300) <= navigation.MAX_HOP_OBSTACLE
    assert view.hop_obstacle(STALL, 7, 300) is None  # lava
    assert view.hop_obstacle(STALL, 3, 300) is None  # lands in a wall
    on_path, on_landing = view.end(STALL, 6, 60), view.end(STALL, 6, 300)
    for pool in (on_path, on_landing):
        assert LavaView(obs, grid, None, magma=[pool]).hop_obstacle(STALL, 6, 300) is None
    assert view.hop_obstacle(STALL, 6, 300, zones=[(*on_landing, 60)]) is None
    monkeypatch.setattr(navigation, "MAX_HOP_OBSTACLE", 1000.0)
    assert view.hop_obstacle(STALL, 3, 300) is None  # the landing alone rules it out
    monkeypatch.setattr(navigation, "MAX_HOP_OBSTACLE", 30.0)
    assert view.hop_obstacle(STALL, 6, 300) is None


def test_no_way_off_a_ledge_is_none(ledge):
    _, _, view = ledge
    failed = [(STALL, move) for move in range(1, 9)]
    way = view.ledge_exit(STALL, 300, avoid=failed)
    assert way is None or way[0]  # only from a pose away from the failed one
    assert view.ledge_exit(STALL, 300, hop_zones=[(*STALL, 900)]) is None


def test_a_hop_never_crosses_a_gap(ledge, monkeypatch):
    _, grid, view = ledge
    real = grid._intersecting_polygons
    assert view.hop_obstacle(STALL, TOWARDS_BRAZIER, 300) is not None
    monkeypatch.setattr(grid, "_intersecting_polygons",
                        lambda a, b, kind=None, **rest: ["gap"] if kind == "gap" else real(a, b, kind=kind, **rest))
    assert view.hop_obstacle(STALL, TOWARDS_BRAZIER, 300) is None


def test_the_landing_must_have_an_open_step(ledge, monkeypatch):
    _, _, view = ledge
    assert view.ledge_exit(STALL, 300) is not None
    monkeypatch.setattr(view, "open_walk", lambda *args, **kwargs: False)
    assert view.ledge_exit(STALL, 300) is None


def policy_on(ledge):
    base = HeuristicPolicy()
    base.configure_bank_pulses(48.0)
    base._lava_view = ledge[2]
    return base


def stand(base, obs, here, seconds, button=lambda step: IDLE):
    """The first ledge dash within `seconds`, else None. He never moves."""
    for step in range(round(seconds * 10)):
        base._game_now += 0.1
        pressed = button(step)
        move, out = base._leave_ledge(obs, here, 0, pressed)
        if out == DASH and pressed != DASH:
            return move
    return None


def test_an_exit_that_worked_costs_no_try_up_to_a_cap(ledge):
    base, far = policy_on(ledge), (STALL[0] - 600, STALL[1])
    done = 0
    while stand(base, ledge[0], STALL, 20) is not None and done < 50:
        done += 1
        base._game_now += 0.4
        base._leave_ledge(ledge[0], far, 0, IDLE)
        if done <= heuristic._LEDGE_EXITS:
            assert base._ledge_tries == 0 and not base._ledge_failed
    assert heuristic._LEDGE_EXITS < done <= heuristic._LEDGE_EXITS + heuristic._LEDGE_TRIES


def test_a_dash_that_left_him_there_still_counts_when_he_walks_off_later(ledge):
    base = policy_on(ledge)
    assert stand(base, ledge[0], STALL, 20) is not None
    base._game_now += heuristic._LEDGE_DASH_SECONDS + 0.5
    base._leave_ledge(ledge[0], (STALL[0] - 600, STALL[1]), 0, IDLE)
    assert base._ledge_tries == 1 and len(base._ledge_failed) == 1


def test_dodges_into_the_wall_do_not_postpone_the_exit(ledge):
    base = policy_on(ledge)
    assert stand(base, ledge[0], STALL, 8, lambda step: DASH if step % 20 == 19 else IDLE) is not None


def test_a_dodge_that_carries_him_off_restarts_the_wait(ledge):
    base = policy_on(ledge)
    assert stand(base, ledge[0], (STALL[0] - 600, STALL[1]), 2.5) is None
    base._leave_ledge(ledge[0], (STALL[0] - 600, STALL[1]), TOWARDS_BRAZIER, DASH)
    assert stand(base, ledge[0], STALL, 2.5) is None


def test_the_exit_waits_for_the_dash_and_keeps_its_heading(ledge):
    base = policy_on(ledge)
    base._dash_wait = 2
    assert stand(base, ledge[0], STALL, 6) is None
    base._dash_wait, base.reflex_movement = 0, False
    assert stand(base, ledge[0], STALL, 1) is not None and base.reflex_movement


def test_only_asphodel_has_ledges(ledge):
    obs = ledge[0]
    obs["room"]["name"] = "C_Combat01"
    assert stand(policy_on(ledge), obs, STALL, 10) is None


def test_the_search_is_given_the_drawn_zones(ledge, monkeypatch):
    base, seen = policy_on(ledge), {}
    monkeypatch.setattr(heuristic.planner, "combat_zones", lambda obs: ([(0.0, 0.0, 1.0)], None))
    monkeypatch.setattr(heuristic, "lava_escape_zones", lambda obs: ["hop"])
    monkeypatch.setattr(ledge[2], "ledge_exit", lambda *args, **kwargs: seen.update(kwargs))
    stand(base, ledge[0], STALL, 4)
    assert seen["zones"] == [(0.0, 0.0, 1.0)] and seen["hop_zones"] == ["hop"]


def under_fire(ledge, seconds, each=lambda base, now: None, *, start=STALL, windup=heuristic._SPREAD_CHARGE):
    """Stand on the ledge with a shooter's windup and a shot drawn on every
    decision, as with Spreaders across the lava (live109, B_Combat05)."""
    obs, _, view = ledge
    base = policy_on(ledge)
    base.bank_pulse_guard = 48.0
    here, guards = start, []
    obs["enemies"][1]["windup"] = {"kind": "pose", "name": windup, "ago": 0.1}
    for step in range(round(seconds / 0.1)):
        base._game_now = now = step * 0.1
        base._shot_zones = base._lava_ranged = [FAR]
        each(base, now)
        move, button = base._leave_ledge(obs, here, 0, IDLE)
        guards.append(base.bank_pulse_guard)
        if button == DASH:
            return now, move, base, guards
        if move:
            here = view.end(here, move, navigation.BANK_TAP)
    return None, 0, base, guards


FAR = heuristic._RangedZone((0.0, 0.0), 50.0)
TAPPING = (6406.0, 7756.0)  # one or more taps, then the dash


def landing(view, move, radius=60.0):
    """A shot where that dash from STALL comes down, clear of STALL itself."""
    return heuristic._RangedZone(view.end(STALL, move, 300), radius)


def test_steady_fire_does_not_keep_him_on_the_ledge(ledge):
    when, move, base, _ = under_fire(ledge, 20)
    assert when == pytest.approx(heuristic._LEDGE_FIRE_SECONDS, abs=0.2) and move == TOWARDS_BRAZIER
    assert not base._ledge_fire and base._ledge_tries == 1


def test_a_covered_landing_gives_way_to_another_exit(ledge):
    zone = landing(ledge[2], TOWARDS_BRAZIER)
    assert zone.clearance(STALL, STALL) >= 1
    when, move, _, _ = under_fire(ledge, 20, lambda base, now: setattr(base, "_lava_ranged", [zone]))
    assert when == pytest.approx(heuristic._LEDGE_FIRE_SECONDS, abs=0.2) and move not in (0, TOWARDS_BRAZIER)


def every_landing(view):
    return [landing(view, move) for move in range(1, 9)]


def test_the_dash_waits_for_a_landing_clear_of_shots(ledge):
    zones = every_landing(ledge[2])
    when, _, base, _ = under_fire(
        ledge, 20, lambda base, now: now < 9 and setattr(base, "_lava_ranged", zones))
    assert when == pytest.approx(9.0, abs=0.2) and base._ledge_tries == 1


def test_that_wait_is_bounded(ledge):
    zones = every_landing(ledge[2])
    when, _, _, _ = under_fire(ledge, 20, lambda base, now: setattr(base, "_lava_ranged", zones))
    assert when == pytest.approx(heuristic._LEDGE_FIRE_LIMIT, abs=0.2)


def test_he_never_dashes_into_a_lunge(ledge):
    zone = landing(ledge[2], TOWARDS_BRAZIER)
    _, move, _, _ = under_fire(ledge, 20, lambda base, now: setattr(base, "_stall_windup", zone))
    assert move not in (0, TOWARDS_BRAZIER)


def test_a_crusher_shadow_on_the_landing_costs_no_exit(ledge):
    spot = ledge[2].end(STALL, TOWARDS_BRAZIER, 300)
    _, move, base, _ = under_fire(ledge, 20, lambda base, now: base._touchdowns.update({1: (spot, 100.0, 0.0, 0.0)}))
    assert move not in (0, TOWARDS_BRAZIER)
    assert [dash for _, dash in base._ledge_failed] == [move]


@pytest.mark.parametrize("each, windup", [
    (lambda base, now: setattr(base, "_lightning_zones", [FAR]), heuristic._SPREAD_CHARGE),
    (lambda base, now: None, "Enemy_BloodlessNakedBerserkAttacks_Start"),
])
def test_other_drawn_threats_still_hold_him(ledge, each, windup):
    assert under_fire(ledge, 20, each, windup=windup)[0] is None


def test_a_try_goes_on_under_fire(ledge):
    when, _, base, _ = under_fire(ledge, 20, start=TAPPING)
    assert when < heuristic._LEDGE_FIRE_SECONDS + 2 and base._ledge_tries == 1 and not base._ledge_fire


def test_a_wait_in_a_try_costs_no_try_and_no_tap_guard(ledge):
    zones = [heuristic._RangedZone((TAPPING[0] + x, TAPPING[1] + y), 90.0)
             for x in range(-350, 351, 100) for y in range(-350, 351, 100) if math.hypot(x, y) > 150]
    begun = []

    def each(base, now):
        if base._ledge_try is not None:
            begun.append(now)
        if begun and now < begun[0] + 7:  # longer than a try lasts
            base._lava_ranged = zones
            waits.append(base)

    waits = []
    when, _, base, guards = under_fire(ledge, 30, each, start=TAPPING)
    assert waits and when >= begun[0] + 7 and base._ledge_tries == 1
    assert guards[round(begun[0] / 0.1) + 5] == 48.0


def test_no_tap_goes_into_a_shot(ledge):
    first = ledge[2].ledge_exit(TAPPING, 300)[0][0]
    after = ledge[2].end(TAPPING, first, navigation.BANK_TAP)
    shot = heuristic._RangedZone(ledge[2].end(TAPPING, first, 60.0), 50.0)
    assert shot.clearance(TAPPING, TAPPING) >= 1 > shot.clearance(TAPPING, after)
    _, _, base, _ = under_fire(ledge, 11, lambda base, now: setattr(base, "_lava_ranged", [shot]), start=TAPPING)
    assert base._ledge_tries == 0


WEDGED = (7432.1, 5370.9)  # live156 B_Boss01, for three minutes until he died


@pytest.fixture
def wedged(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Boss01", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Boss01 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "B_Boss01", "depth": 24, "combat": True},
        "hero": {"x": WEDGED[0], "y": WEDGED[1], "angle": 90, "castAmmo": 0, "hp": 70, "maxHp": 175}, "hud": True,
        "doors": [{"id": 520280, "x": 3861.5, "y": 3724.7}],
        "breakables": [{"id": 510534, "name": "BreakableAsphodel", "x": 6278.9, "y": 5613.7},
                       {"id": 506553, "name": "BreakableAsphodel", "x": 8094, "y": 4629.5}],
        "enemies": [{"id": 1, "name": "HydraHeadSlammer", "x": 7629.3, "y": 4852.1, "hpFrac": 0.16, "los": True},
                    {"id": 2, "name": "HydraHeadImmortal", "x": 6444.2, "y": 4546.8, "hpFrac": 0.33, "los": True,
                     "boss": True}],
        "elapsed_frames": 2,
    }
    assert grid.alignment(obs["doors"], breakables=obs["breakables"]) == (True, None)
    return obs, grid, LavaView(obs, grid, None)


def test_a_ledge_a_little_nearer_to_the_lava_than_the_margin_has_its_way_off(wedged):
    obs, grid, view = wedged
    assert 0 < view._walk_clearance(WEDGED, WEDGED) < navigation.LAVA_WALK_CLEARANCE
    ends = [view.end(WEDGED, move, navigation.NARROW_BANK_GUARD) for move in range(1, 9)]
    assert not any(view.walk_clear(WEDGED, end, end) and view.terrain_clear(WEDGED, end) for end in ends)
    assert view.ledge_exit(WEDGED, 300) == ((), 3)
    in_lava = view.end(WEDGED, 7, 60)
    assert view.intervals(in_lava, in_lava) and view.hop_obstacle(in_lava, 3, 300) is None
    for over_lava in (1, 2, 7):
        assert view.hop_obstacle(WEDGED, over_lava, 300) is None
    left, dashes, _ = play(wedged, WEDGED)
    assert len(dashes) == 1 and left < heuristic._LEDGE_WAIT_SECONDS + 1


def test_a_hop_may_not_come_nearer_to_the_lava_than_he_stands(wedged, monkeypatch):
    view, clearance = wedged[2], LavaView._walk_clearance
    monkeypatch.setattr(LavaView, "_walk_clearance",
                        lambda self, start, end: clearance(self, start, end) - (start != end) * 0.1)
    assert view.hop_obstacle(WEDGED, 3, 300) is None
    # Not through lava by way of the tolerance either.
    monkeypatch.setattr(LavaView, "_walk_clearance", lambda self, start, end: 5e-7 if start == end else -2e-7)
    assert view.hop_obstacle(WEDGED, 3, 300) is None
