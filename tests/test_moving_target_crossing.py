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


def test_a_drift_across_lava_drops_them(islands):
    approach = wider(islands, *[enemy_at(0)] * 3)
    assert list(approach._legs) == [FIRST, SECOND, SHOT]
    step(approach, enemy=enemy_at(850))
    assert not approach._legs


def test_landing_at_the_end_of_a_shortened_route_is_no_failure(islands):
    approach = wider(islands, enemy_at(600), enemy_at(700, 150), enemy_at(850, 350))
    approach._legs = [SECOND]
    step(approach, (385.0, 12.5), enemy_at(850, 350))
    assert not any(approach._failed_escalations.values()) and not approach._island_failures


@pytest.mark.parametrize("start, old, new, legs, kept", [
    (START, (600, 0), (800, 300), [FIRST, SECOND, SHOT], 2),
    (START, (0, 0), (800, 300), [FIRST, SECOND, SHOT], 0),     # he crossed lava: nothing is known
    (START, (600, 0), (0, 300), [FIRST, SECOND, SHOT], 1),
    (START, (600, 0), (-800, 300), [FIRST, SECOND, SHOT], 0),  # he is on the hero's own bank
    ((-200, 12.5), (600, 0), (800, 300), [FIRST, SECOND, SHOT], 0),  # already over the first channel
    (START, (600, 0), (800, 300), [FIRST, SHOT], 0),           # the one crossing does not reach him
    (START, (600, 0), (800, 300), [SHOT], 0),
])
def test_which_crossings_still_lead_to_him(islands, start, old, new, legs, kept):
    assert list(navigation.CombatApproach._crossings_to(islands, start, new, old, legs) or ()) == legs[:kept]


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
