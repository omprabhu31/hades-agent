"""Out of a slot between the walls that the map lets nobody stand in (handoff 214)."""

import math
import os
from pathlib import Path

import pytest

from agent.env.actions import DASH, IDLE
from agent.env import navigation
from agent.env.navigation import LavaView, Navigator, combat_direction
from agent.macro import planner, walkgraph
from agent.policy import HeuristicPolicy, UnstickPolicy

WEDGE = (4652.3, 7926.4)  # live110, A_Combat08B: 105 s on this spot
CAME_FROM = [(4366.0, 8000.0), (4448.0, 7959.0), (4494.0, 7942.0), (4582.0, 7939.0), (4629.0, 7938.0)]


@pytest.fixture
def grid(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("A_Combat08B", runtime / "geometry")
    if grid is None:
        pytest.skip("requires A_Combat08B geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(planner.RoomGrid, "alignment", lambda *args, **kwargs: (True, None))
    return grid


def scene(position):
    return {"room": {"name": "A_Combat08B", "depth": 9, "combat": True}, "hud": True, "doors": [], "breakables": [],
            "hero": {"x": position[0], "y": position[1], "angle": 180, "castAmmo": 0, "hp": 97, "maxHp": 150},
            "enemies": [{"id": 1, "name": "LightRangedElite", "x": 3730.0, "y": 7900.0, "hpFrac": 1.0, "los": False}],
            "traps": [], "elapsed_frames": 2}


def slide(grid, start, move, reach, radius=8.0):
    """Walk as the game does: the walls turn a step along themselves. Its hero is narrower than the map's."""
    def free(point):
        return not any(walkgraph._segment_gap(point, a, b) < radius for polygon in near
                       for a, b in zip(polygon[-1:] + polygon[:-1], polygon))

    near = [polygon for polygon in grid.polygons
            if any(math.dist(start, point) < 1500 for point in polygon) and len(polygon) < 40]
    dx, dy = combat_direction(move - 1)
    here = start
    for _ in range(int(reach / 4)):
        for turn in (0, 15, -15, 30, -30, 45, -45, 60, -60):
            angle, pace = math.radians(turn), 4 * math.cos(math.radians(turn))
            step = (here[0] + pace * (dx * math.cos(angle) - dy * math.sin(angle)),
                    here[1] + pace * (dx * math.sin(angle) + dy * math.cos(angle)))
            if free(step):
                here = step
                break
    return here


def test_the_map_refuses_every_step_from_the_slot(grid):
    assert not any(grid.terrain_step_clear(WEDGE, LavaView.end(WEDGE, move, 105)) for move in range(1, 9))


def test_he_slides_back_out_of_the_slot(grid):
    policy = UnstickPolicy(HeuristicPolicy())
    for pose in CAME_FROM:
        policy.act(scene(pose))
    policy.act(scene(WEDGE))
    base = policy.base
    base._stall_origin, base._previous_move = WEDGE, 0  # he pushed into the corner for a second first
    here = WEDGE
    for _ in range(80):  # 8 s
        move, button, _ = map(int, policy.act(scene(here)))
        here = slide(grid, here, move, 40) if move and button != DASH else here
        if grid.terrain_step_clear(here, here):
            break
    assert grid.terrain_step_clear(here, here), here


def wedge(policy, grid, **changes):
    obs = {**scene(WEDGE), **changes}
    policy._floor_trail.extend((("A_Combat08B", 9), pose) for pose in CAME_FROM[:2])
    zones, _ = planner.combat_zones(obs)
    return lambda check=None: policy._leave_wedge(obs, WEDGE, grid, None, zones, check, range(1, 9))


def test_the_way_back_comes_first_and_checks_still_hold(grid):
    policy = HeuristicPolicy()
    policy.act(scene(CAME_FROM[0]))
    out = wedge(policy, grid)
    first = out()
    assert combat_direction(first - 1)[0] < 0  # the way he came
    assert out(lambda move: move != first) not in (0, first)  # a shot there
    policy._stall_headings = {first: 99}
    assert out() not in (0, first)
    policy._stall_headings = {move: 90 if move == first else 99 for move in range(1, 9)}
    assert out() == first  # the oldest again, rather than a stand


def test_a_failed_heading_stays_last_while_he_is_in_the_slot(grid):
    policy = HeuristicPolicy()
    policy.act(scene(CAME_FROM[0]))
    out = wedge(policy, grid)
    first = out()
    policy._stall_headings = {first: 99}
    second = out()
    policy._stall_headings = {}  # the cooldown is over, he has not moved
    assert out() == second != first
    policy._wedge_failed = ((("A_Combat08B", 9), CAME_FROM[0]), {first: 99})  # another slot's failures
    assert out() == first


def test_no_step_into_a_drawn_shot(grid):
    policy = HeuristicPolicy()
    policy.act(scene(CAME_FROM[0]))
    out = wedge(policy, grid)
    first = out()

    class Shot:
        """Drawn just off him on the way he came."""
        centre = LavaView.end(WEDGE, first, 60)

        def clearance(self, start, end):
            return navigation._segment_distance(self.centre, start, end) / 40

        def exit_clearance(self, start, end):
            return self.clearance(start, end)

    policy._shot_zones = [Shot()]
    assert out() not in (0, first)


def test_no_step_into_a_pit(grid, monkeypatch):
    policy = HeuristicPolicy()
    policy.act(scene(CAME_FROM[0]))
    out = wedge(policy, grid)
    assert out()
    monkeypatch.setattr(policy, "_dash_clears_pits", lambda *args, **kwargs: False)
    assert out() == 0


def test_rooms_with_lava_keep_their_own_way_out(grid, monkeypatch):
    def tried(view):
        policy, calls = HeuristicPolicy(), []
        policy.act(scene(CAME_FROM[0]))
        monkeypatch.setattr(policy, "_leave_wedge", lambda *args: calls.append(1) or 0)
        policy._lava_view = view
        policy._stall_origin, policy._previous_move = WEDGE, 5
        for _ in range(20):
            policy._recover_movement(scene(WEDGE), WEDGE, 5, IDLE, 0, None)
        return bool(calls)

    class Lava:
        grid = None

        def __getattr__(self, name):
            return lambda *args, **kwargs: []

    assert tried(None)
    assert not tried(Lava())


def test_the_navigator_lets_him_off_an_armed_trap(grid):
    obs = scene(WEDGE)
    obs["traps"] = [{"id": 7, "name": "AxeTrap", "x": 4690.0, "y": 7926.4, "armed": True}]
    assert walkgraph.trap_zones(obs)
    assert int(Navigator().adjust([5, IDLE, 0], obs)[0]) == 5  # away from the axe


@pytest.mark.parametrize("traps", [[], [{"id": 7, "name": "SpikeTrap", "x": WEDGE[0] + 50, "y": WEDGE[1], "armed": True}]])
def test_he_tries_every_open_heading_and_does_not_stand(grid, traps):
    """Held in place, with what the navigator really sent fed back to the policy."""
    policy, navigator = UnstickPolicy(HeuristicPolicy()), Navigator()
    for pose in CAME_FROM:
        policy.act(scene(pose))
    base, sent = policy.base, []
    for _ in range(300):
        obs = scene(WEDGE)
        obs["traps"] = traps
        action = policy.act(obs)
        done = navigator.adjust(action, obs, paused=bool(base.reflex_movement))
        policy.note_applied_movement(int(done[0]))
        policy.note_applied_button(int(done[1]))
        sent.append(int(done[0]))
    zones, _ = planner.combat_zones(obs)
    open_ways = {move for move in range(1, 9)
                 if base._dash_clears_pits(obs, WEDGE, move, reach=105)
                 and planner.RoomGrid.zones_clear(WEDGE, LavaView.end(WEDGE, move, 105), zones, escape=True, tight=True)}
    assert len(open_ways) >= 3
    assert open_ways <= set(sent[20:]), (open_ways, sent)
    assert sent[20:].count(0) < 30, sent
