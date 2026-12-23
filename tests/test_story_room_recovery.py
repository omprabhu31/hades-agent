import json
import math

import pytest

from agent.macro import driver, planner


@pytest.fixture
def story_replay():
    grid = planner.load("A_Story01")
    trace = planner.GEOMETRY_DIR.parent / "analysis" / "story055-obs.jsonl"
    if grid is None or not trace.is_file():
        pytest.skip("requires the local A_Story01 geometry and session 055 observations")
    frames = []
    for line in trace.read_text().splitlines():
        obs = json.loads(line[line.index("{"):])["d"]["obs"]
        if obs["room"]["depth"] == 8:
            frames.append(obs)
    return grid, frames


@pytest.mark.parametrize("start_wedged", [True, False], ids=["wedged", "walks-into-wedge"])
def test_story_approach_recovers_from_visit_two_fence(monkeypatch, story_replay, start_wedged):
    grid, frames = story_replay
    wedge = (5422.6, 5852.3)
    entry = (5562.2, 5998.2)
    base = next(obs for obs in frames if driver.Macro._obs_xy(obs) == wedge)
    assert any(driver.Macro._obs_xy(obs) == entry for obs in frames)
    npc = next(npc for npc in base["npcs"] if npc["id"] == 370001)
    goal = npc["x"], npc["y"]
    clock = 0.0
    here = wedge if start_wedged else entry
    screens = []
    walks = []

    def obs():
        # Simulate the prompt once in range. The successful visit showed
        # Sisyphus's prompt about 126 units from his exported position.
        return {**base, "hero": {"x": here[0], "y": here[1]}, "screens": screens,
                "npcs": [{**npc, "usePrompt": math.dist(here, goal) <= 130}]}

    def walk(x, y, radius, timeout, until, *, sidestep=True):
        nonlocal here, clock
        end = (x, y)
        heading = driver.world_dir_to_movement(x - here[0], y - here[1])
        walks.append((here, heading, end, sidestep))
        if here == entry:
            here = wedge  # replay the observed first leg
        elif here == wedge and heading == "up_left":
            pass  # the mapped leg produced no movement at the recorded contact
        else:
            assert grid.terrain_step_clear(here, end)
            assert grid.zones_clear(here, end, planner.live_zones(obs()), escape=True)
            here = end
            clock += min(timeout, 0.5)
            return until(obs()) or math.dist(here, end) <= radius
        clock += timeout
        return False

    def interact():
        assert obs()["npcs"][0]["usePrompt"]
        screens.append("Dialog")

    macro = driver.Macro(None, None, None)
    macro.obs, macro.walk_to, macro.interact = obs, walk, interact
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock)
    monkeypatch.setattr(driver, "_wait", lambda _: None)

    assert planner.cell_at(*wedge) not in grid.cells
    route = grid.plan(wedge, goal, driver.TALK_RADIUS, planner.live_zones(base), approach=True)
    assert route
    assert macro.talk_to(npc["id"], *goal)
    stalled = 0 if start_wedged else 1
    assert walks[stalled][:2] == (wedge, "up_left")
    assert walks[stalled + 1][:2] == (wedge, "up")
    assert not walks[stalled + 1][3]
    assert walks[stalled + 2][0] == walks[stalled + 1][2]
    assert screens == ["Dialog"]
    assert clock <= 12


@pytest.fixture
def ledge_macro(monkeypatch):
    """B_Story01 with the recorded hop: a dash from the takeoff lands across
    the wall, and no walk crosses it."""
    grid = planner.load("B_Story01")
    if grid is None:
        pytest.skip("requires the local B_Story01 geometry")
    macro = driver.Macro.__new__(driver.Macro)
    state = {"xy": (9619.0, 11223.0), "dashes": [], "screens": [], "miss": 0, "room": "B_Story01"}
    clock = [0.0]

    class Control:
        movement = None

        def apply(self, action):
            self.movement = action.movement

        def tap(self, button, hold_s=0.08):
            assert button == "dash"
            state["dashes"].append((state["xy"], self.movement))
            if state["miss"]:
                state["miss"] -= 1
                return
            outside, kitchen, _ = driver.STORY_LEDGES["B_Story01"]
            for start, end, heading in ((outside, kitchen, "up_left"), (kitchen, outside, "down_right")):
                if math.dist(state["xy"], start) <= 25 and self.movement == heading:
                    state["xy"] = end
                    break

    def walk(x, y, *args, **kwargs):
        if driver.in_kitchen(x, y) == driver.in_kitchen(*state["xy"]):
            state["xy"] = (x, y)
            return True
        return False

    def sleep(seconds):
        clock[0] += seconds

    macro.c = Control()
    macro.obs = lambda: {"room": {"name": state["room"], "depth": 18}, "screens": state["screens"],
                         "hero": {"x": state["xy"][0], "y": state["xy"][1]},
                         "doors": [{"id": 522112, "x": 7151.5, "y": 9699.9, "lit": True}]}
    macro._ensure_safe = lambda: None
    state["walk"] = walk
    macro.walk_to = lambda *args, **kwargs: state["walk"](*args, **kwargs)
    macro._walk_geometry = lambda *args, **kwargs: state["walk"](*args, **kwargs)
    monkeypatch.setattr(driver, "_wait", sleep)
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    return macro, state


EURYDICE = (8488.4, 9395.1)
KITCHEN_EXIT = (7151.5, 9699.9)


def test_the_hero_dashes_into_the_kitchen_and_back_out(ledge_macro):
    macro, state = ledge_macro
    assert macro.cross_story_ledge(*EURYDICE)
    assert driver.in_kitchen(*state["xy"])
    assert macro.cross_story_ledge(*EURYDICE)  # already there: no second dash
    assert len(state["dashes"]) == 1
    assert macro.cross_story_ledge(*KITCHEN_EXIT)
    assert not driver.in_kitchen(*state["xy"])
    assert [heading for _, heading in state["dashes"]] == ["up_left", "down_right"]


def test_a_missed_hop_is_retried_a_few_times_only(ledge_macro):
    macro, state = ledge_macro
    state["miss"] = 2
    assert macro.cross_story_ledge(*EURYDICE)
    state.update(miss=99, dashes=[])
    assert not macro.cross_story_ledge(*KITCHEN_EXIT)
    assert len(state["dashes"]) == driver.STORY_LEDGE_TRIES


def test_no_hop_with_a_screen_open_or_in_another_room(ledge_macro):
    macro, state = ledge_macro
    state["screens"] = ["Dialog"]
    assert not macro.cross_story_ledge(*EURYDICE)
    state.update(screens=[], room="A_Story01")
    assert macro.cross_story_ledge(*EURYDICE)
    assert state["dashes"] == []


@pytest.mark.parametrize("stop", [(9300.0, 10200.0), (8912.5, 9687.5)], ids=["on-the-way", "below-the-takeoff"])
def test_no_dash_when_the_walk_falls_short_of_the_takeoff(ledge_macro, stop):
    """There is lava beside the stairs, so a dash from anywhere else is unsafe."""
    macro, state = ledge_macro

    def short(*args, **kwargs):
        state["xy"] = stop
        return False

    state["walk"] = short
    assert not macro.cross_story_ledge(*EURYDICE)
    assert state["dashes"] == []


def test_no_hop_without_time_for_it(ledge_macro):
    macro, state = ledge_macro
    assert not macro.cross_story_ledge(*EURYDICE, timeout=0.5)
    assert state["dashes"] == [] and state["xy"] == (9619.0, 11223.0)


def test_a_corner_on_the_straight_line_is_walked_round(ledge_macro):
    """live085: the straight walk stops at the corner below the takeoff."""
    macro, state = ledge_macro
    walk = state["walk"]
    sidesteps = []

    def cornered(x, y, *args, sidestep=None, **kwargs):
        if (x, y) == driver.STORY_LEDGES["B_Story01"][0]:
            sidesteps.append(sidestep)
        if (x, y) == driver.STORY_LEDGES["B_Story01"][0] and not sidestep:
            state["xy"] = (8921.2, 9685.5)
            return False
        return walk(x, y)

    state["walk"] = cornered
    assert macro.cross_story_ledge(*EURYDICE)
    assert driver.in_kitchen(*state["xy"]) and len(state["dashes"]) == 1
    assert sidesteps == [False, True]  # the straight walk first, then round the corner


def test_the_corner_below_the_takeoff_is_passed_by_its_two_points(ledge_macro):
    """live100: every straight walk to the takeoff stuck at (8921, 9686)."""
    macro, state = ledge_macro
    walk = state["walk"]
    first, second = driver.STORY_LEDGE_CORNERS["B_Story01"]
    takeoff, _, below = driver.STORY_LEDGES["B_Story01"]
    before = {first: below, second: first, takeoff: second}  # each point is open only from the last
    calls = []

    def cornered(x, y, *args, sidestep=None, **kwargs):
        calls.append(((x, y), sidestep))
        if (x, y) in before and state["xy"] != before[x, y]:
            state["xy"] = (8921.0, 9686.0)
            return False
        return walk(x, y)

    state["walk"] = cornered
    assert macro.cross_story_ledge(*EURYDICE)
    assert len(state["dashes"]) == 1 and driver.in_kitchen(*state["xy"])
    assert calls == [(below, None), (first, False), (second, False), (takeoff, False)]
    calls.clear()
    state["walk"] = lambda x, y, *args, **kwargs: calls.append((x, y)) or walk(x, y)
    assert macro.cross_story_ledge(*KITCHEN_EXIT)
    assert first not in calls and second not in calls  # the way out has no corner



def test_the_corner_points_are_open_floor_and_get_a_real_walk(ledge_macro):
    macro, state = ledge_macro
    grid, walk, legs = planner.load("B_Story01"), state["walk"], {}
    corners = driver.STORY_LEDGE_CORNERS["B_Story01"]
    assert all(grid.terrain_step_clear(point, point) for point in corners)
    assert grid.terrain_step_clear(driver.STORY_LEDGES["B_Story01"][2], corners[0])

    def noted(x, y, *args, **kwargs):
        legs[x, y] = kwargs
        return walk(x, y)

    state["walk"] = noted
    assert macro.cross_story_ledge(*EURYDICE)
    for point in corners:
        assert 5 <= legs[point]["radius"] <= 10 and 0.9 <= legs[point]["timeout"] <= 1.5
    assert list(legs)[1:3] == [(8916.0, 9663.0), (8959.0, 9639.0)]  # up first, then right
