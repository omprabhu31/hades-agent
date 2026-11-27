"""Combat navigation round walls over the walk graph."""

import numpy as np

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import Navigator
from agent.macro import walkgraph

EAST, NORTH, WEST = 1, 3, 5  # 1-based movements (sector 0 = east, 2 = north)


def u_room() -> dict:
    """Known floor shaped like an upside-down U: the hero stands at the
    bottom of the left leg, the goal is the bottom of the right leg, and the
    straight line between them (y = 275) is a wall the hero never crossed."""
    edges: dict = {}
    path = [(25, y) for y in range(275, 0, -50)] + [(x, 25) for x in range(75, 476, 50)] \
        + [(475, y) for y in range(75, 276, 50)]
    walkgraph.add_path(edges, path)
    return {"Room": edges}


def obs(x, y, room="Room"):
    return {"hero": {"x": x, "y": y}, "room": {"name": room}}


def test_progress_and_non_walks_pass_through_unchanged():
    nav = Navigator(u_room())
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275)).tolist() == [EAST, IDLE, 0]
    assert nav.adjust([EAST, IDLE, 0], obs(75, 275)).tolist() == [EAST, IDLE, 0]  # moved 50: no stall
    assert nav.adjust([0, IDLE, 0], obs(75, 275)).tolist() == [0, IDLE, 0]
    assert nav.adjust([EAST, DASH, 0], obs(75, 275)).tolist() == [EAST, DASH, 0]


def test_a_stalled_walk_is_routed_round_the_wall_and_followed():
    nav = Navigator(u_room())
    nav.adjust([EAST, IDLE, 0], obs(25, 275))
    nav.adjust([EAST, IDLE, 0], obs(25, 275))
    # Two decisions with no progress east: re-plan over known floor, northwards.
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == NORTH
    assert nav.rerouted
    # While the policy still wants east the route is followed, not the wall.
    assert nav.adjust([EAST, IDLE, 0], obs(25, 175))[0] == NORTH
    # Along the top the route turns east.
    assert nav.adjust([EAST, IDLE, 0], obs(25, 25))[0] == EAST
    # A clear change of intent drops the route.
    assert nav.adjust([WEST, IDLE, 0], obs(125, 25)).tolist() == [WEST, IDLE, 0]
    assert not nav.rerouted


def test_attack_or_dash_lock_is_not_a_stall():
    nav = Navigator(u_room())
    nav.adjust([EAST, ATTACK, 0], obs(25, 275))
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == EAST  # standing after a swing
    nav = Navigator(u_room())
    nav.adjust([EAST, DASH, 0], obs(25, 275))
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == EAST


def test_unknown_floor_or_room_leaves_the_policy_in_charge():
    nav = Navigator({})
    nav.adjust([EAST, IDLE, 0], obs(25, 275, room="Elsewhere"))
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275, room="Elsewhere"))[0] == EAST
    assert nav.adjust([EAST, IDLE, 0], {"hero": {}}).tolist() == [EAST, IDLE, 0]


def test_floor_walked_this_session_is_learnt():
    graphs: dict = {}
    nav = Navigator(graphs)
    for x in (25, 75, 125):
        nav.adjust([EAST, IDLE, 0], obs(x, 25))
    edges = graphs["Room"]
    assert walkgraph.cell(75, 25) in edges[walkgraph.cell(25, 25)]
    # A jump (dash, knockback) is not taken as walkable floor.
    nav.adjust([EAST, IDLE, 0], obs(525, 25))
    assert walkgraph.cell(525, 25) not in edges


def test_policy_action_array_is_not_mutated():
    nav = Navigator(u_room())
    action = np.array([EAST, IDLE, 0])
    nav.adjust(action, obs(25, 275))
    nav.adjust(action, obs(25, 275))
    assert action.tolist() == [EAST, IDLE, 0]


def test_a_dodge_is_never_rerouted_and_drops_the_route():
    nav = Navigator(u_room())
    nav.adjust([EAST, IDLE, 0], obs(25, 275))
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == EAST  # one rooted decision is not a wall
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == NORTH  # routed
    assert nav.adjust([EAST, IDLE, 0], obs(25, 225), paused=True)[0] == EAST
    assert nav.adjust([EAST, IDLE, 0], obs(25, 175))[0] == EAST  # no route left to follow


def test_a_blocked_detour_drops_its_link_and_is_not_replanned_at_once():
    graphs = u_room()
    nav = Navigator(graphs)
    nav.adjust([EAST, IDLE, 0], obs(25, 275))
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == EAST  # one rooted decision is not a wall
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == NORTH
    # The northward detour stalls too: its first link crosses a wall the grid
    # could not see, so it is dropped, and the policy keeps control for ten
    # decisions (the stalling one included).
    for _ in range(10):
        assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == EAST
    assert walkgraph.cell(25, 225) not in graphs["Room"][walkgraph.cell(25, 275)]
    # With that link gone there is no known way round from here.
    assert nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == EAST


def test_knockback_is_not_a_stall():
    nav = Navigator(u_room())
    nav.adjust([EAST, IDLE, 0], {**obs(25, 275), "hud": True, "hero": {"x": 25, "y": 275, "hp": 50}})
    hit = {**obs(25, 275), "hud": True, "hero": {"x": 25, "y": 275, "hp": 40}}
    assert nav.adjust([EAST, IDLE, 0], hit)[0] == EAST


def test_routes_keep_the_corners_of_the_graph_path():
    nav = Navigator(u_room())
    route = nav._plan(u_room()["Room"], (25.0, 275.0), 0)
    assert (25.0, 25.0) in route  # the top-left corner is a waypoint, not cut


def test_routes_avoid_armed_plates_in_view():
    nav = Navigator(u_room())
    edges = u_room()["Room"]
    assert nav._plan(edges, (25.0, 275.0), 0)
    plate = {"traps": [{"name": "SpikeTrap", "x": 25, "y": 125, "disabled": False}]}
    assert nav._plan(edges, (25.0, 275.0), 0, walkgraph.hazard_cells(plate)) == []  # the only way is over it
    plate["traps"][0]["disabled"] = True
    assert nav._plan(edges, (25.0, 275.0), 0, walkgraph.hazard_cells(plate))
