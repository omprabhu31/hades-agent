"""A slot he cannot walk through is left out of the next searches (handoff 422)."""

import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.navigation import SLOT_RADIUS, CombatApproach
from agent.macro import planner

SLOT = (3487.5, 7262.5)  # between an outline and the lava
HERO = (3468.6, 7349.8)  # live160, B_Combat02: 247 s round here
ENEMY = {"id": 1, "name": "BloodlessWaveFist", "x": 3795.0, "y": 6614.0, "hpFrac": 1}
# With a pot anywhere in the room the search takes exact edges, and the slot is the shortest way.
POTS = [{"id": 2, "name": "BreakableAsphodel", "x": 3032.1, "y": 6919.0}]


@pytest.fixture
def room(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat02", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Combat02 geometry")
    monkeypatch.setattr(CombatApproach, "terrain_view", lambda self, obs: (
        (obs["room"]["name"], obs["room"]["depth"]), grid, (True, None)))
    return grid


def look(depth=18, **enemy):
    return {"room": {"name": "B_Combat02", "depth": depth, "combat": True}, "hero": {"x": HERO[0], "y": HERO[1]},
            "doors": [], "breakables": [dict(pot) for pot in POTS], "enemies": [{**ENEMY, **enemy}], "elapsed_frames": 2}


def step(approach, position=HERO, obs=None, **options):
    obs = obs or look()
    return approach.move(obs, position, obs["enemies"][0], 240.0, False, infer_stalls=False, island=True,
                         bank_guard=48.0, **options)


def through_slot(legs):
    return any(math.dist(leg.point, SLOT) <= SLOT_RADIUS for leg in legs)


def break_off(approach, slot=SLOT):
    """A walk that ends before the slot, as when every step there is refused."""
    approach._legs = (planner.Leg(slot), planner.Leg((3437.5, 7212.5)), planner.Leg((3762.5, 6787.5)))
    approach._fallback()


def test_a_walk_that_breaks_off_is_planned_round_the_slot(room):
    approach = CombatApproach()
    step(approach)
    assert through_slot(approach._legs)  # the shortest way, which he cannot walk
    break_off(approach)
    assert approach._shut_slots and not approach._island_failures and not approach._failed_escalations
    assert step(approach)
    assert approach._legs and not through_slot(approach._legs)
    points = [HERO, *(leg.point for leg in approach._legs)]
    assert all(leg.takeoff is None for leg in approach._legs)
    assert not any(any(room.lava_intervals(a, b)) for a, b in zip(points, points[1:]))


def test_a_route_that_keeps_coming_back_shuts_its_first_waypoint(room):
    approach = CombatApproach()
    for routes in range(1, navigation.MAX_SLOT_ROUTES + 1):
        assert not approach._shut_slots
        step(approach)
        assert approach._legs
        approach.interrupt()  # a dodge
    assert len(approach._shut_slots) == 1
    step(approach)
    assert approach._legs and not through_slot(approach._legs)


def test_a_waypoint_he_reaches_is_no_slot(room):
    approach = CombatApproach()
    for _ in range(2 * navigation.MAX_SLOT_ROUTES):
        step(approach)
        first = approach._legs[0].point
        step(approach, first)
        approach.interrupt()
        assert not approach._shut_slots


def test_without_a_way_round_the_slot_opens_for_good(room, monkeypatch):
    approach = CombatApproach()
    step(approach)
    break_off(approach)

    def nothing(*args, **options):
        yield None

    with monkeypatch.context() as patched:
        patched.setattr(planner.RoomGrid, "combat_search", nothing)
        step(approach)
    assert not approach._shut_slots and not approach._island_failures
    step(approach)
    assert through_slot(approach._legs)
    break_off(approach)
    assert not approach._shut_slots and approach._island_failures  # as before this rule


def test_another_visit_forgets_the_slots(room):
    approach = CombatApproach()
    step(approach)
    break_off(approach)
    step(approach, obs=look(depth=19))
    assert not approach._shut_slots and through_slot(approach._legs)


@pytest.mark.parametrize("renew", [CombatApproach.fresh_attempt, CombatApproach.refunded_attempt])
def test_a_new_attempt_in_the_same_visit_keeps_them(room, renew):
    approach = CombatApproach()
    step(approach)
    break_off(approach)
    approach = renew(approach)
    step(approach)
    assert approach._legs and not through_slot(approach._legs)


def test_a_boss_shuts_nothing(room):
    approach, obs = CombatApproach(), look(boss=True)
    step(approach, obs=obs)
    break_off(approach)
    assert not approach._shut_slots and approach._island_failures


def test_takeoffs_and_the_last_point_are_left_alone(room):
    for legs in ((planner.Leg(SLOT),), (planner.Leg((3600.0, 7000.0), SLOT), planner.Leg((3762.5, 6787.5)))):
        approach = CombatApproach()
        step(approach)
        approach._legs = legs
        approach._fallback()
        assert not approach._shut_slots


def test_the_enemys_own_place_is_never_counted(room):
    approach = CombatApproach()
    step(approach)
    for _ in range(2 * navigation.MAX_SLOT_ROUTES):
        approach._note_slot([planner.Leg(SLOT)], (1, "BloodlessWaveFist"))
    assert not approach._shut_slots


def test_shutting_a_slot_forgets_the_failures_on_the_way_through_it(room):
    approach, key = CombatApproach(), (ENEMY["id"], ENEMY["name"])
    step(approach)
    approach._failed_escalations = {key: [(HERO, frozenset())], (9, "Other"): [(HERO, frozenset())]}
    approach._island_failures = {key: (HERO, (ENEMY["x"], ENEMY["y"]), 240.0, ())}
    assert approach._shut_slot(SLOT, key)
    assert approach._island_failures == {} and list(approach._failed_escalations) == [(9, "Other")]
    assert not approach._shut_slot((SLOT[0] + SLOT_RADIUS / 2, SLOT[1]), key)  # the same slot
