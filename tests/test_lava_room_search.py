"""Reach a target across lava by a way outside the padded search box (handoff 180)."""

import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import CAST, DASH, IDLE
from agent.env.combat import bank_pulse_reach
from agent.env.navigation import CombatApproach, LavaView
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy, heuristic

DOORS = [{"id": 520276, "x": 3342.7, "y": 6230.6},
         {"id": 520280, "x": 2813.3, "y": 6478}]
NORTH = {"id": 1, "name": "RangedBurrowerElite", "x": 3472.2, "y": 6748, "armorFrac": 1}
WEST = {"id": 2, "name": "RangedBurrowerElite", "x": 2700.6, "y": 7390.4, "armorFrac": 1}
PACING = (3600.4, 8013.5)  # live100 B_Combat03, frame 36,570
REACH = 412.0
MELEE = 240.0


@pytest.fixture
def bank(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat03", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Combat03 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "B_Combat03", "depth": 18, "combat": True},
        "hero": {"x": PACING[0], "y": PACING[1], "angle": 180, "castAmmo": 3, "castAmmoMax": 3,
                 "hp": 69, "maxHp": 200},
        "hud": True, "doors": DOORS, "breakables": [], "enemies": [dict(NORTH), dict(WEST)],
        "elapsed_frames": 2,
    }
    aligned, mirror = grid.alignment(obs["doors"], breakables=())
    assert aligned and mirror is None
    return obs, grid


def search(grid, enemy, **options):
    """Run a combat search to its end; return its legs and the number of slices."""
    slices = 1
    running = grid.combat_search(PACING, (enemy["x"], enemy["y"]), REACH, (),
                                 navigation.ISLAND_ESCALATION_EXPANSIONS, split_crossing=True, **options)
    legs = next(running)
    while legs is planner.SEARCH_PENDING:
        slices += 1
        legs = running.send(None)
    return legs, slices


@pytest.mark.parametrize("enemy", [NORTH, WEST])
def test_the_only_certified_way_leaves_the_padded_box(bank, enemy):
    _, grid = bank
    assert search(grid, enemy, widen=False)[0] is None
    widened = []
    legs, slices = search(grid, enemy, on_widen=lambda: widened.append(True))
    assert legs and widened == [True]
    assert slices < navigation.MAX_ISLAND_ESCALATION_SLICES
    box = grid._search_box(planner.cell_at(*PACING), planner.cell_at(enemy["x"], enemy["y"]))
    assert max(planner.cell_at(*leg.point)[0] for leg in legs) > box[1]
    # Lava is crossed by certified dashes only, never on foot.
    here = PACING
    for leg in legs:
        assert not leg.lava_walk
        walk = leg.takeoff or leg.point
        assert not any(grid.lava_intervals(here, walk))
        here = leg.point
    assert any(leg.takeoff for leg in legs)


def widen_options(monkeypatch, grid, obs, enemy, *, replan, island=True):
    seen = []
    original = grid.combat_search

    def recorded(*args, **options):
        seen.append(options.get("widen"))
        return original(*args, **options)

    monkeypatch.setattr(grid, "combat_search", recorded)
    CombatApproach().move(obs, PACING, enemy, MELEE, False, infer_stalls=False, island=island, replan=replan)
    assert len(seen) == 1
    return seen[0]


def test_only_a_stalled_hero_searches_the_whole_lava_room(bank, monkeypatch):
    obs, grid = bank
    assert not widen_options(monkeypatch, grid, obs, WEST, replan=False)


def test_a_stall_searches_the_whole_lava_room(bank, monkeypatch):
    obs, grid = bank
    assert widen_options(monkeypatch, grid, obs, WEST, replan=True)


def test_a_boss_is_never_followed_round_the_room(bank, monkeypatch):
    obs, grid = bank
    assert not widen_options(monkeypatch, grid, obs, {**WEST, "boss": True}, replan=True)


@pytest.mark.parametrize("limit", [navigation.MAX_ISLAND_ESCALATION_SLICES, 3])
def test_an_escalation_without_a_way_ends_within_its_allowance(bank, monkeypatch, limit):
    """The wider search spends the escalation's own slices and then stops for good."""
    obs, grid = bank
    monkeypatch.setattr(grid, "_bank_dash_links", lambda cell: ())
    monkeypatch.setattr(grid, "_fine_dash_links", lambda cell: ())
    monkeypatch.setattr(navigation, "MAX_ISLAND_ESCALATION_SLICES", limit)
    approach = CombatApproach()
    pending = 0
    for _ in range(300):
        approach.move(obs, PACING, WEST, MELEE, False, infer_stalls=False, island=True, replan=True)
        pending += approach.escalation_holding
        # Without a certified dash there is no way: never a walk through lava.
        assert not approach.route_adopted
    assert approach.no_route and not approach.escalation_holding
    assert 0 < pending <= limit


def test_a_hazard_anywhere_restarts_the_wider_search(bank):
    """Zones outside the padded box matter once the search has left it."""
    obs, _ = bank
    approach = CombatApproach()

    def step():
        approach.move(obs, PACING, WEST, MELEE, False, infer_stalls=False, island=True, replan=True)
        return next(iter(approach._pending_plans.values()))

    while not (pending := step()).widened:
        assert approach.escalation_holding
    assert step() is pending
    # Far to the right of both ends, beside the way round.
    obs["enemies"].append({"id": 7, "name": "ImpulseMine", "x": 4900, "y": 7100})
    assert planner.combat_zones(obs)[0]
    assert step() is not pending


@pytest.mark.parametrize("start", [PACING, (3482.0, 8072.0), (3787.0, 8174.0), (3555.0, 8060.0)])
def test_the_hero_leaves_the_bank_and_reaches_an_enemy(bank, monkeypatch, start):
    monkeypatch.setattr(heuristic, "_LAVA_APART", math.inf)  # the search alone, no wet landing (277)
    obs, grid = bank
    view = LavaView(obs, grid, None)
    full = bank_pulse_reach(1.0)
    policy, navigator = UnstickPolicy(HeuristicPolicy()), navigation.Navigator({}, {})
    policy.configure_bank_pulses(full)
    hero, seconds, frame = obs["hero"], 0.0, 0
    hero.update(x=start[0], y=start[1])
    while seconds < 45:
        here = hero["x"], hero["y"]
        action = policy.act(obs)
        in_sight = [math.dist(here, (e["x"], e["y"])) for e in obs["enemies"]
                    if grid.attack_clear(here, (e["x"], e["y"]))]
        if in_sight and (min(in_sight) <= MELEE or action[1] == CAST):
            return
        guard = min(full, policy.bank_pulse_guard) if policy.short_bank_pulse and action[1] == IDLE else None
        move, button, _ = map(int, navigator.adjust(
            action, obs, frame=frame, paused=policy.reflex_movement,
            approach_pulse=policy.approach_pulse, bank_guard=guard))
        policy.note_applied_movement(move)
        taken = 0.4 if guard is not None and move else 0.3 if button == DASH else 0.1
        end = here
        if move:
            reach = 300 if button == DASH else 18 if guard is not None else 50
            end = view.end(here, move, reach)
            if not grid.terrain_step_clear(here, end, include_lava=False):
                end = here
            # Only a dash may pass over lava, and it must land dry.
            assert not any(grid.lava_intervals(end if button == DASH else here, end))
        hero.update(x=end[0], y=end[1])
        obs["elapsed_frames"] = max(1, round(taken / 0.05))
        frame += obs["elapsed_frames"]
        seconds += taken
    pytest.fail(f"still at {here} after 45 s")
