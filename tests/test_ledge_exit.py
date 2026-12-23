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


@pytest.mark.parametrize("change", [
    lambda obs: obs["enemies"][1].update(windup={"kind": "pose", "name": "X", "ago": 0.1}),
    lambda obs: obs["room"].update(combat=False),
    lambda obs: [enemy.update(invulnerable=True) for enemy in obs["enemies"]],
])
def test_a_threat_or_a_finished_fight_starts_no_try(ledge, change):
    change(ledge[0])
    _, dashes, base = play(ledge, seconds=10)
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
