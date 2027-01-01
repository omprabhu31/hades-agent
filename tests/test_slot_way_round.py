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


KEY = ENEMY["id"], ENEMY["name"]


def look(depth=18, pots=POTS, **enemy):
    return {"room": {"name": "B_Combat02", "depth": depth, "combat": True}, "hero": {"x": HERO[0], "y": HERO[1]},
            "doors": [], "breakables": [dict(pot) for pot in pots], "enemies": [{**ENEMY, **enemy}],
            "elapsed_frames": 2}


def step(approach, position=HERO, obs=None, **options):
    obs = obs or look()
    return approach.move(obs, position, obs["enemies"][0], 240.0, False, infer_stalls=False, island=True,
                         bank_guard=48.0, **options)


def through_slot(legs):
    return any(math.dist(leg.point, SLOT) <= SLOT_RADIUS for leg in legs)


def break_off(approach):
    """A walk that ends before the slot, as when every step there is refused."""
    approach._legs = (planner.Leg(SLOT), planner.Leg((3437.5, 7212.5)), planner.Leg((3762.5, 6787.5)))
    approach._fallback(slot=True)


def broken_off(position=HERO, **options):
    approach = CombatApproach()
    step(approach, position, **options)
    break_off(approach)
    return approach


def no_way(*args, **options):
    yield None


def test_a_walk_that_breaks_off_is_planned_round_the_slot(room):
    approach = CombatApproach()
    step(approach)
    assert through_slot(approach._legs)  # the shortest way, which he cannot walk
    break_off(approach)
    assert approach._shut_slots[KEY] and not approach._island_failures and not approach._failed_escalations
    assert step(approach)
    assert approach._legs and not through_slot(approach._legs)
    points = [HERO, *(leg.point for leg in approach._legs)]
    assert all(leg.takeoff is None for leg in approach._legs)
    assert not any(any(room.lava_intervals(a, b)) for a, b in zip(points, points[1:]))


@pytest.mark.parametrize("position", [(3487.0, 7300.0), (3475.0, 7285.0)])
def test_he_gets_away_from_beside_the_slot(room, position):
    """The circle must leave him outside, or no search can begin and the slot is opened for good."""
    approach = broken_off(position)
    step(approach, position)
    assert approach._legs and not approach._open_for_good


def test_standing_on_a_slot_draws_no_circle_round_him():
    circles = CombatApproach._slot_circles((SLOT, (6000.0, 6500.0)), (SLOT[0] + 2.0, SLOT[1]))
    assert circles == ((6000.0, 6500.0, SLOT_RADIUS),)


def test_a_route_that_keeps_coming_back_shuts_its_first_waypoint(room):
    approach = CombatApproach()
    for _ in range(navigation.MAX_SLOT_ROUTES):
        assert not approach._shut_slots
        step(approach)
        assert approach._legs
        approach.pause()  # a dodge
    assert len(approach._shut_slots[KEY]) == 1
    step(approach)
    assert approach._legs and not through_slot(approach._legs)


def test_a_waypoint_he_reaches_is_no_slot(room):
    approach = CombatApproach()
    for _ in range(2 * navigation.MAX_SLOT_ROUTES):
        step(approach)
        first = approach._legs[0].point
        step(approach, first)
        approach.pause()
        assert not approach._shut_slots


def test_a_waypoint_he_comes_nearer_to_is_no_slot(room):
    approach = CombatApproach()
    step(approach)
    approach._slots.clear()
    legs = [planner.Leg(SLOT), planner.Leg((3437.5, 7212.5))]
    for gap in range(900, 0, -60):
        approach._note_slot(legs, KEY, (SLOT[0] + gap, SLOT[1]))
        assert not approach._shut_slots


def test_without_a_way_round_the_slot_opens_for_good(room, monkeypatch):
    approach = broken_off()
    approach._island_hold_counts[KEY] = navigation.MAX_ISLAND_SEARCH_SLICES
    approach._island_search_slices = navigation.MAX_VISIT_ISLAND_SEARCH_SLICES
    with monkeypatch.context() as patched:
        patched.setattr(planner.RoomGrid, "combat_search", no_way)
        step(approach, replan=True)
    assert not approach._shut_slots and not approach._island_failures
    step(approach)  # with slices left for it
    assert through_slot(approach._legs)
    break_off(approach)
    assert not approach._shut_slots and approach._island_failures  # as before this rule


def test_a_spent_allowance_opens_nothing(room, monkeypatch):
    approach = broken_off()

    def endless(*args, **options):
        while True:
            yield planner.SEARCH_PENDING

    monkeypatch.setattr(planner.RoomGrid, "combat_search", endless)
    for _ in range(navigation.MAX_ISLAND_SEARCH_SLICES + 2):
        step(approach)
    assert approach._island_hold_counts[KEY] == navigation.MAX_ISLAND_SEARCH_SLICES
    assert approach._shut_slots and not approach._open_for_good


def test_another_enemys_searches_know_nothing_of_it(room, monkeypatch):
    approach = broken_off()
    other = look(id=7)
    step(approach, obs=other)
    assert through_slot(approach._legs)
    approach.interrupt()
    with monkeypatch.context() as patched:
        patched.setattr(planner.RoomGrid, "combat_search", no_way)
        step(approach, obs=other)
    assert approach._shut_slots[KEY] and not approach._open_for_good


def test_a_search_under_way_begins_anew_when_a_slot_is_shut(room, monkeypatch):
    begun, real = [], planner.RoomGrid.combat_search

    def search(self, start, goal, radius, zones, *args, **options):
        begun.append(len(zones))
        yield planner.SEARCH_PENDING
        yield planner.SEARCH_PENDING
        yield from real(self, start, goal, radius, zones, *args, **options)

    monkeypatch.setattr(planner.RoomGrid, "combat_search", search)
    approach = CombatApproach()
    step(approach)
    step(approach)
    assert len(begun) == 1
    approach._shut_slot(SLOT, KEY)
    step(approach)
    step(approach, (HERO[0] - 3, HERO[1]))  # the circles stay as they were: no third one
    assert begun == [begun[0], begun[0] + 1]


def test_a_shut_slot_far_off_changes_no_way_in_a_room_without_pots(room):
    """The circles alone must not ask the search for exact edges."""
    bare = look(pots=())
    for start in ((3400.0, 7400.0), (3587.0, 7420.0), (3324.0, 7510.0), (3225.0, 7600.0)):
        plain, shut = CombatApproach(), CombatApproach()
        step(shut, start, obs=bare)
        shut.interrupt()
        shut._shut_slot((6000.0, 6500.0), KEY)
        step(plain, start, obs=bare)
        step(shut, start, obs=bare)
        assert shut._legs and shut._legs == plain._legs


def test_a_mirrored_room_gets_the_mirrored_plan(room, monkeypatch):
    mirror = 7000.0

    def plan():
        approach = CombatApproach()
        view = approach.terrain_view(look())
        at = lambda point: planner.transform(point, view[2][1])
        obs = look(pots=[{**POTS[0], "x": at((POTS[0]["x"], 0))[0]}], x=at((ENEMY["x"], 0))[0])
        step(approach, at(HERO), obs=obs)
        break_off(approach)
        step(approach, at(HERO), obs=obs)
        return approach._shut_slots, approach._legs

    straight = plan()
    monkeypatch.setattr(CombatApproach, "terrain_view", lambda self, obs: (
        (obs["room"]["name"], obs["room"]["depth"]), room, (True, mirror)))
    assert plan() == straight and not through_slot(straight[1])


def test_another_visit_forgets_the_slots(room):
    approach = broken_off()
    step(approach, obs=look(depth=19))
    assert not approach._shut_slots and through_slot(approach._legs)


@pytest.mark.parametrize("renew", [CombatApproach.fresh_attempt, CombatApproach.refunded_attempt])
def test_a_new_attempt_in_the_same_visit_keeps_them(room, renew):
    approach = renew(broken_off())
    step(approach)
    assert approach._legs and not through_slot(approach._legs)


def test_a_boss_shuts_nothing(room):
    approach = broken_off(obs=look(boss=True))
    assert not approach._shut_slots and approach._island_failures


def test_takeoffs_and_the_last_point_are_left_alone(room):
    for legs in ((planner.Leg(SLOT),), (planner.Leg((3600.0, 7000.0), SLOT), planner.Leg((3762.5, 6787.5)))):
        approach = CombatApproach()
        step(approach)
        approach._legs = legs
        approach._fallback(slot=True)
        assert not approach._shut_slots


def test_a_failure_that_is_not_the_waypoints_shuts_nothing(room):
    """Spent tries at a later takeoff, a failed escalation, a hazard: written down as before."""
    approach = CombatApproach()
    step(approach)
    approach._legs = (planner.Leg(SLOT), planner.Leg((3437.5, 7212.5)))
    approach._fallback()
    assert not approach._shut_slots and approach._island_failures


def test_spent_tries_at_a_crossing_do_not_shut_the_walk_to_it(room):
    approach = CombatApproach()
    step(approach)
    near = (HERO[0] + 60.0, HERO[1] - 60.0)
    approach._legs = (planner.Leg((3437.5, 7362.5)), planner.Leg((3800.0, 7000.0), near))
    approach._bank_attempts[KEY] = navigation.MAX_BANK_APPROACH_DECISIONS
    step(approach)
    assert not approach._shut_slots and approach._island_failures


def test_the_enemys_own_place_is_never_counted(room):
    approach = CombatApproach()
    step(approach)
    for _ in range(2 * navigation.MAX_SLOT_ROUTES):
        approach._note_slot([planner.Leg(SLOT)], KEY, HERO)
    assert not approach._shut_slots


def test_shutting_a_slot_forgets_the_failures_on_the_way_through_it(room):
    approach = CombatApproach()
    step(approach)
    approach._failed_escalations = {KEY: [(HERO, frozenset())], (9, "Other"): [(HERO, frozenset())]}
    approach._island_failures = {KEY: (HERO, (ENEMY["x"], ENEMY["y"]), 240.0, ())}
    assert approach._shut_slot(SLOT, KEY)
    assert approach._island_failures == {} and list(approach._failed_escalations) == [(9, "Other")]
    assert not approach._shut_slot((SLOT[0] + SLOT_RADIUS / 2, SLOT[1]), KEY)  # the same slot
