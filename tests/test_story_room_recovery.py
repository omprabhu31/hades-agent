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
