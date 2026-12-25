"""Handoff 207: an enemy that walks about on its island, and splashes far away, do not cost him the way there."""
import pytest

from agent.env import navigation
from agent.env.actions import DASH
from agent.macro import planner
from test_bc05_combat_approach import island_observation, spread_shot
from test_fine_takeoffs import rect

KEY = (1, "SpreadShotUnit")
START = (-700, 12.5)
FIRST = planner.Leg((-215.0, 12.5), (-515.0, 12.5))
SECOND = planner.Leg((385.0, 12.5), (85.0, 12.5))
SHOT = planner.Leg((500.0, 12.5))


@pytest.fixture
def islands(monkeypatch):
    """Three banks in a row with lava at -500 to -350 and 100 to 250. A search takes `slices` slices."""
    grid = planner.RoomGrid({
        "room": "B_Test", "gap_polygons": [], "anchors": {10: (425, 12.5)},
        "blocking_polygons": [rect(-1400, -900, 1400, -500, 2), rect(-1400, 500, 1400, 900, 3),
                             rect(-1400, -900, -1000, 900, 4), rect(1200, -900, 1400, 900, 5)],
        "lava_polygons": [rect(-500, -500, -350, 500, 1), rect(100, -500, 250, 500, 6)]})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(grid, "alignment", lambda *args, **kwargs: (True, None))
    grid.searches, grid.route, grid.slices, grid.seen = [], [FIRST, SECOND, SHOT], 3, []

    def search(start, target, reach, zones, *args, **kwargs):
        grid.searches.append(start)
        grid.seen.append(zones)
        for _ in range(grid.slices - 1):
            yield planner.SEARCH_PENDING
        yield list(grid.route)

    monkeypatch.setattr(grid, "combat_search", search)
    return grid


def enemy_at(x, y=12.5):
    return {**spread_shot(1, x), "y": y}


def step(approach, position=START, enemy=None, *, replan=False, splashes=(), island=True):
    enemy = enemy or enemy_at(600)
    obs = island_observation(position[0], [enemy], cast_ammo=0)
    obs["hero"]["y"] = position[1]
    obs["breakables"] = [{"name": "LavaSplash", "id": 90 + i, "x": x, "y": y} for i, (x, y) in enumerate(splashes)]
    return approach.move(obs, position, enemy, 240, False, infer_stalls=False, island=island, replan=replan)


def wider(islands, *places):
    """A wider search during which the enemy stands at each of `places` in turn."""
    approach = navigation.CombatApproach()
    approach._island_hold_counts[KEY] = navigation.MAX_ISLAND_SEARCH_SLICES
    for i, place in enumerate(places):
        step(approach, enemy=place, replan=i == 0)
    return approach


def test_an_enemy_that_walks_on_during_the_search_does_not_cost_the_route(islands):
    approach = wider(islands, enemy_at(600), enemy_at(700, 150), enemy_at(850, 350))
    assert approach._legs == [FIRST, SECOND]
    assert approach._escalation is None and not approach.no_route


def test_a_route_that_still_reaches_him_keeps_its_last_place(islands):
    approach = wider(islands, enemy_at(600), enemy_at(610), enemy_at(620))
    assert approach._legs == [FIRST, SECOND, SHOT]


def test_an_enemy_that_has_left_the_island_does(islands):
    approach = wider(islands, enemy_at(600), enemy_at(600), enemy_at(0, 400))
    # The first crossing alone leads to the island he is on now.
    assert approach._legs == [FIRST]
    islands.route = [SECOND, SHOT]
    approach = wider(islands, enemy_at(600), enemy_at(600), enemy_at(-800, 400))
    assert not approach._legs


def test_a_drift_after_the_search_keeps_both_crossings(islands):
    approach = wider(islands, enemy_at(600), enemy_at(600), enemy_at(600))
    for place in (enemy_at(700, 150), enemy_at(850, 350), enemy_at(950, 450)):
        step(approach, enemy=place)
        assert list(approach._legs) == [FIRST, SECOND]
    assert len(islands.searches) == 1


def test_an_enemy_on_ground_the_route_does_not_reach_drops_it(islands):
    islands.route = [FIRST, planner.Leg((-100.0, 12.5))]  # a place to cast from, one island short
    approach = wider(islands, *[enemy_at(320)] * 3)
    assert len(approach._legs) == 2
    step(approach, enemy=enemy_at(850))
    assert not approach._legs


@pytest.mark.parametrize("moved", [0, 10, 200])
def test_the_next_crossing_holds_when_he_lands_on_the_first(islands, moved):
    islands.route = [FIRST, planner.Leg((0.0, 12.5)), SECOND, SHOT]
    approach = wider(islands, enemy_at(600), enemy_at(700, 150), enemy_at(850, 350))
    approach._bank_attempts[KEY] = 20
    step(approach, (-215.0, 12.5), enemy_at(850 + moved, 350))
    assert SECOND in approach._legs and FIRST not in approach._legs
    assert len(islands.searches) == 1 and approach._bank_attempts.get(KEY, 0) <= 1


def test_a_splash_that_blocks_nothing_does_not_drop_a_route_as_he_moves(islands):
    approach = wider(islands, *[enemy_at(600)] * 3)
    step(approach, enemy=enemy_at(850, 350), splashes=[(START[0] - 200, 200.0)])
    assert list(approach._legs) == [FIRST, SECOND]


def test_he_waits_at_the_takeoff_for_a_splash_to_end(islands):
    takeoff, splashes = (-515.0, 12.5), [(-150.0, y) for y in (12.5, 200.0, -180.0)]
    approach = wider(islands, *[enemy_at(600)] * 3)
    attempts = approach._bank_attempts.get(KEY)
    for _ in range(60):
        assert step(approach, takeoff, splashes=splashes) == 0
        assert approach.escalation_holding and not approach.no_route
    assert approach._bank_attempts.get(KEY) == attempts
    move = step(approach, takeoff)
    assert isinstance(move, tuple) and move[1] == DASH and not approach.escalation_holding


def test_he_does_not_wait_for_ever(islands):
    takeoff, splashes = (-515.0, 12.5), [(-150.0, y) for y in (12.5, 200.0, -180.0)]
    approach = wider(islands, *[enemy_at(600)] * 3)
    for _ in range(navigation.MAX_SPLASH_WAITS):
        assert approach.escalation_holding or not approach._splash_waits
        step(approach, takeoff, splashes=splashes)
    step(approach, takeoff, splashes=splashes)
    assert not approach.escalation_holding


def test_landing_at_the_end_of_a_shortened_route_is_no_failure(islands):
    approach = wider(islands, enemy_at(600), enemy_at(700, 150), enemy_at(850, 350))
    approach._legs = [SECOND]
    step(approach, (385.0, 12.5), enemy_at(850, 350))
    assert not any(approach._failed_escalations.values()) and not approach._island_failures


OVER = planner.Leg(FIRST.point)


@pytest.mark.parametrize("start, goal, legs, kept", [
    (START, (800, 300), [FIRST, SECOND, SHOT], [FIRST, SECOND]),
    (START, (0, 300), [FIRST, SECOND, SHOT], [FIRST]),
    (START, (-800, 300), [FIRST, SECOND, SHOT], None),              # on the hero's own bank
    ((-200, 12.5), (800, 300), [FIRST, SECOND, SHOT], [OVER, SECOND]),  # over the first already
    ((-200, 12.5), (0, 300), [FIRST, SHOT], None),
    (START, (800, 300), [FIRST, SHOT], None),                       # one island short
    (START, (800, 300), [SHOT], None),
    (START, (175, 300), [FIRST, SECOND, SHOT], None),               # hovering over the lava
])
def test_which_crossings_still_lead_to_him(islands, start, goal, legs, kept):
    assert navigation.CombatApproach._crossings_to(islands, start, goal, legs) == kept


def test_ground_round_a_corner_is_the_same_ground():
    """The straight line crosses lava, the way round does not."""
    grid = planner.RoomGrid({
        "room": "B_Test", "gap_polygons": [], "anchors": {},
        "blocking_polygons": [rect(-600, -600, 600, -500, 2), rect(-600, 500, 600, 600, 3),
                              rect(-700, -600, -600, 600, 4), rect(600, -600, 700, 600, 5)],
        "lava_polygons": [rect(-50, -500, 50, 200, 1)]})
    left, right = (-300.0, -300.0), (300.0, -300.0)
    assert any(grid.lava_intervals(left, right))
    assert grid.dry_ground(left) == grid.dry_ground(right) != frozenset()
    assert not grid.dry_ground((0.0, -300.0))


def test_a_far_splash_is_left_out_of_the_way_and_a_near_one_is_not(islands):
    approach = navigation.CombatApproach()
    step(approach, splashes=[(-500, 200), (400, 12.5)])
    (zones,), near = islands.seen, navigation.SPLASH_RANGE
    assert [zone[:2] for zone in zones] == [(-500, 200)]
    assert near < 1100


def test_a_far_splash_does_not_drop_the_route(islands):
    approach = wider(islands, *[enemy_at(600)] * 3)
    step(approach, splashes=[(200, 12.5), (50, 12.5)])
    assert list(approach._legs) == [FIRST, SECOND, SHOT] and len(islands.searches) == 1


@pytest.mark.parametrize("x", [-150.0, -40.0])  # over the landing; only over the far end of a long dash
def test_he_does_not_dash_into_a_splash_beyond_that_range(islands, x):
    takeoff, splash = (-515.0, 12.5), (x, 12.5)
    assert splash[0] - takeoff[0] > navigation.SPLASH_RANGE
    approach = wider(islands, *[enemy_at(600)] * 3)
    move = step(approach, takeoff)
    assert isinstance(move, tuple) and move[1] == DASH
    approach = wider(islands, *[enemy_at(600)] * 3)
    assert not isinstance(step(approach, takeoff, splashes=[splash, (x, 200.0), (x, -180.0)]), tuple)


def test_away_from_the_islands_every_splash_counts():
    obs = {"breakables": [{"name": "LavaSplash", "x": 900, "y": 0}, {"name": "LavaSplash", "x": 100, "y": 0},
                          {"name": "BreakableAsphodel", "x": 900, "y": 50}]}
    left = navigation._without_far_splashes(obs, (0, 0))["breakables"]
    assert [(row["name"], row["x"]) for row in left] == [("LavaSplash", 100), ("BreakableAsphodel", 900)]
    assert len(obs["breakables"]) == 3
