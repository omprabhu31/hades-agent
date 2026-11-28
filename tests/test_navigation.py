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
    # While the policy still wants east the route is followed, not the wall,
    # up to the corner, which must be reached before turning (no corner cut).
    for y in (225, 175, 125, 75):
        assert nav.adjust([EAST, IDLE, 0], obs(25, y))[0] == NORTH
    assert nav.adjust([EAST, IDLE, 0], obs(60, 60))[0] != EAST  # level with the turn but not at it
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


def test_a_blocked_detour_is_suppressed_and_its_link_dropped_on_a_second_failure():
    walkgraph._FAILURES.clear()
    graphs = u_room()
    nav = Navigator(graphs)
    link = (walkgraph.cell(25, 275), walkgraph.cell(25, 225))

    def stall_until_detour():
        for _ in range(30):
            if nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] == NORTH:
                return True
        return False

    assert stall_until_detour()
    # The detour stalls too (two decisions): count the failure and hand
    # control back to the policy for ten decisions.
    assert [nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] for _ in range(2)] == [NORTH, EAST]
    assert link[1] in graphs["Room"][link[0]]  # one failure does not erase the route
    assert [nav.adjust([EAST, IDLE, 0], obs(25, 275))[0] for _ in range(9)] == [EAST] * 9
    assert stall_until_detour()  # tried again after the pause
    nav.adjust([EAST, IDLE, 0], obs(25, 275))
    nav.adjust([EAST, IDLE, 0], obs(25, 275))
    assert link[1] not in graphs["Room"][link[0]]  # second failure: dropped
    assert not stall_until_detour()  # no known way round any more


def test_knockback_locks_stall_detection_for_the_hitstun():
    nav = Navigator(u_room())

    def at(hp, frame):
        return nav.adjust([EAST, IDLE, 0], {**obs(25, 275), "hud": True, "hero": {"x": 25, "y": 275, "hp": hp}},
                          frame=frame)[0]

    at(50, 0)
    # Hit at frame 2: rooted until frame 8 (6 frames), so no detour even
    # though the hero does not move for three decisions.
    assert [at(40, 2), at(40, 4), at(40, 6)] == [EAST, EAST, EAST]
    # After the lock, two clean stalled decisions are a wall.
    assert [at(40, 8), at(40, 10)] == [EAST, NORTH]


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


def test_sliding_along_a_wall_counts_as_a_stall():
    nav = Navigator(u_room())
    # Asking for east, the hero only slides north along the wall.
    nav.adjust([EAST, IDLE, 0], obs(25, 275))
    nav.adjust([EAST, IDLE, 0], obs(25, 265))
    assert nav.adjust([EAST, IDLE, 0], obs(25, 255))[0] == NORTH  # no eastward progress: detour


def test_dashes_over_a_gap_to_known_floor_when_no_walking_route_exists():
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 25) for x in range(25, 126, 50)])   # this side
    walkgraph.add_path(edges, [(x, 25) for x in range(325, 526, 50)])  # across a gap
    nav = Navigator({"Room": edges}, {})
    assert nav.adjust([EAST, IDLE, 0], obs(125, 25), frame=0).tolist() == [EAST, IDLE, 0]
    nav.adjust([EAST, IDLE, 0], obs(125, 25), frame=2)
    assert nav.adjust([EAST, IDLE, 0], obs(125, 25), frame=4).tolist() == [EAST, DASH, 0]
    # Not again before the dash recharges.
    for frame in (6, 8, 10):
        assert nav.adjust([EAST, IDLE, 0], obs(125, 25), frame=frame)[1] == IDLE


def test_a_dash_the_policy_sent_also_waits_out_the_gap_dash():
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 25) for x in range(25, 126, 50)])
    walkgraph.add_path(edges, [(x, 25) for x in range(325, 526, 50)])
    nav = Navigator({"Room": edges}, {})
    nav.adjust([EAST, DASH, 0], obs(125, 25), frame=0)  # the policy's own dodge spends the charge
    # Stalled with no walking route: no gap dash while the charge recharges.
    assert [nav.adjust([EAST, IDLE, 0], obs(125, 25), frame=f)[1] for f in (8, 10, 12, 14)] == [IDLE] * 4
    # After the recharge (16 frames) and the search back-off, the gap dash comes.
    buttons = [nav.adjust([EAST, IDLE, 0], obs(125, 25), frame=f)[1] for f in range(16, 80, 2)]
    assert DASH in buttons


def test_hazard_cells_cover_lit_fuses_and_mines():
    lit = {"breakables": [{"name": "BlastCubeFused", "x": 1000, "y": 1000, "fusing": True}]}
    assert walkgraph.cell(1300, 1000) in walkgraph.hazard_cells(lit)
    unlit = {"breakables": [{"name": "BlastCubeFused", "x": 1000, "y": 1000}]}
    assert walkgraph.hazard_cells(unlit) == set()


def test_the_final_command_never_walks_into_a_trap_zone():
    nav = Navigator({}, {})
    plate = {"hero": {"x": 0, "y": 0}, "room": {"name": "Room"},
             "traps": [{"name": "SpikeTrap", "x": 125, "y": 0, "disabled": False}]}
    move = nav.adjust([EAST, IDLE, 0], plate)[0]
    assert move not in (EAST, 2, 8)  # east and both diagonals end inside the trigger
    assert nav.adjust([EAST, DASH, 0], plate)[0] == EAST  # a dash is the dodge's business


def test_cells_on_segment_includes_corner_crossings_and_stops_at_the_end():
    cells = walkgraph.cells_on_segment((0, 1), (300, 301))
    assert walkgraph.cell(0, 1) in cells and walkgraph.cell(300, 301) in cells
    for a, b in zip(cells, cells[1:]):
        assert max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 1
    # Through exact grid corners (y = x): both neighbours of each corner.
    cells = walkgraph.cells_on_segment((25, 25), (175, 175))
    assert (1, 0) in cells and (0, 1) in cells and cells[-1] == (3, 3)
    # Ending exactly on a corner: no run past the end.
    cells = walkgraph.cells_on_segment((25, 75), (50, 50))
    assert len(cells) <= 4 and cells[-1] == walkgraph.cell(50, 50)


def test_the_final_guard_allows_a_lane_between_plates_outside_their_trigger():
    nav = Navigator({}, {})
    lane = {"hero": {"x": 0, "y": 0}, "room": {"name": "Room"},
            "traps": [{"name": "SpikeTrap", "x": 107, "y": 103, "disabled": False},
                      {"name": "SpikeTrap", "x": 107, "y": -103, "disabled": False}]}
    assert nav.adjust([EAST, IDLE, 0], lane)[0] == EAST


def test_the_final_guard_checks_the_whole_step():
    nav = Navigator({}, {})
    edge = {"hero": {"x": 0, "y": 0}, "room": {"name": "Room"},
            "traps": [{"name": "SpikeTrap", "x": 52, "y": 99, "disabled": False}]}
    assert nav.adjust([EAST, IDLE, 0], edge)[0] != EAST  # the step clips the trigger near x = 38


def test_inside_a_trigger_the_final_guard_only_lets_him_out():
    nav = Navigator({}, {})
    knocked_on = {"hero": {"x": 0, "y": 0}, "room": {"name": "Room"},
                  "traps": [{"name": "SpikeTrap", "x": 50, "y": 0, "disabled": False}]}
    move = nav.adjust([EAST, IDLE, 0], knocked_on)[0]
    import math
    angle = math.radians((move - 1) * 45.0)
    end = (70 * math.cos(angle), -70 * math.sin(angle))
    assert math.dist(end, (50, 0)) > 100  # the step gets him out, not deeper in
    # A north command that would still end inside (86 from the plate) is turned too.
    assert nav.adjust([NORTH, IDLE, 0], knocked_on)[0] != NORTH


def test_the_guard_steps_off_one_plate_without_entering_the_next():
    nav = Navigator({}, {})
    pair = {"hero": {"x": 60, "y": 0}, "room": {"name": "Room"},
            "traps": [{"name": "SpikeTrap", "x": 0, "y": 0, "disabled": False},
                      {"name": "SpikeTrap", "x": 200, "y": 0, "disabled": False}]}
    move = nav.adjust([EAST, IDLE, 0], pair)[0]
    import math
    angle = math.radians((move - 1) * 45.0)
    # Whatever the stride (one frame, two, a speed boon), walking that way
    # leaves the first plate within two decisions and never meets the second
    # (review 028: a way safe for one stride length only met the next plate).
    for strides in ((35, 35, 35), (35, 55), (55, 55), (70, 70), (35, 70)):
        x = y = travelled = 0.0
        for stride in strides:
            travelled += stride
            x, y = 60 + travelled * math.cos(angle), -travelled * math.sin(angle)
            assert math.dist((x, y), (200, 0)) > 100, (move, strides)
            if math.dist((x, y), (0, 0)) > 100:
                break
        assert math.dist((x, y), (0, 0)) > 100, (move, strides)


def test_the_guard_checks_the_whole_step_past_a_second_plate():
    nav = Navigator({}, {})
    obs = {"hero": {"x": 60, "y": 0}, "room": {"name": "Room"},
           "traps": [{"name": "SpikeTrap", "x": 0, "y": 0, "disabled": False},
                     {"name": "SpikeTrap", "x": 95, "y": 95, "disabled": False}]}
    assert nav.adjust([EAST, IDLE, 0], obs)[0] != EAST  # its 70-unit end clears, its 50-unit walk would not


def test_the_guard_breaks_clearance_ties_towards_the_requested_step():
    nav = Navigator({}, {})
    obs = {"hero": {"x": 70, "y": 0}, "room": {"name": "Room"},
           "traps": [{"name": "SpikeTrap", "x": 0, "y": 0, "disabled": False},
                     {"name": "SpikeTrap", "x": 140, "y": 0, "disabled": False}]}
    assert nav.adjust([7, IDLE, 0], obs)[0] == 7  # south asked, north equally clear: south kept


def test_the_guard_does_not_step_from_one_plate_into_the_next():
    import math
    nav = Navigator({}, {})
    obs = {"hero": {"x": 0, "y": 0}, "room": {"name": "Room"},
           "traps": [{"name": "SpikeTrap", "x": 0, "y": 0, "disabled": False},
                     {"name": "SpikeTrap", "x": 140, "y": 0, "disabled": False}]}
    move = nav.adjust([EAST, IDLE, 0], obs)[0]
    angle = math.radians((move - 1) * 45.0)
    for walk in (35, 50, 70):
        end = (walk * math.cos(angle), -walk * math.sin(angle))
        assert math.dist(end, (140, 0)) > 100, (move, walk)


def test_a_kept_way_out_is_dropped_after_knockback_across_the_plate():
    from agent.macro import walkgraph
    zones = [(0.0, 0.0, 100.0)]
    order = list(range(8))
    state = {"sector": 0, "robust": True, "held": [(0.0, 0.0)]}  # east, chosen near the east edge
    # Knocked to the far west side: east would cross the whole plate (180).
    # Re-planned: a westward sector that leaves within a short walk, not east.
    assert walkgraph.step_off((-80.0, 0.0), zones, order, 70.0, state, 40.0) in (3, 4, 5)
    assert state.get("sector") != 0


def test_a_kept_way_out_is_dropped_when_he_is_on_a_different_plate():
    from agent.macro import walkgraph
    zones = [(0.0, 0.0, 100.0), (300.0, 0.0, 100.0)]
    state = {"sector": 0, "robust": True, "held": [(0.0, 0.0)]}
    # Now on the second plate's west edge: east would cross it.
    assert walkgraph.step_off((210.0, 0.0), zones, list(range(8)), 70.0, state, 55.0) in (3, 4, 5)


def test_an_exact_graze_of_another_plate_counts_as_meeting_it():
    from agent.macro import walkgraph
    import math
    north = (math.cos(math.pi / 2), -1.0)  # 6e-17, not 0: an exact tangent read as a miss (review 028)
    assert abs(walkgraph.ray_free_distance((100.0, 50.0), north, [(0.0, 0.0, 100.0)], 300.0) - 50.0) < 1e-6  # met at 50, not a 300 miss


def test_a_slow_robust_way_out_beats_a_walk_a_long_stride_carries_onto_the_next_plate():
    import math
    from agent.macro import walkgraph
    # Review 028 (Antigravity): a triangle of plates, side 190, turned 10
    # degrees, hero at (50, 95). North-east leaves at 23 but meets the next
    # plate at 56, so a 60-70 stride lands on it; south-west leaves at 120
    # and never meets another plate.
    side, c, s = 190.0, math.cos(math.radians(10)), math.sin(math.radians(10))
    base = [(0.0, 0.0), (side, 0.0), (side / 2, side * math.sqrt(3) / 2)]
    zones = [(x * c - y * s, x * s + y * c, 100.0) for x, y in base]
    started = {i for i, z in enumerate(zones) if math.dist((50.0, 95.0), z[:2]) <= 100}
    for long_step in (60.0, 70.0):
        sector = walkgraph.step_off((50.0, 95.0), zones, list(range(8)), long_step, {}, None)
        d = (math.cos(sector * math.pi / 4), -math.sin(sector * math.pi / 4))
        for stride in (35.0, 55.0, 60.0, 70.0):
            x, y = 50.0, 95.0
            for _ in range(6):
                x, y = x + stride * d[0], y + stride * d[1]
                assert all(math.dist((x, y), z[:2]) > 100 for i, z in enumerate(zones) if i not in started), \
                    (long_step, sector, stride)
                if all(math.dist((x, y), z[:2]) > 100 for z in zones):
                    break
            assert all(math.dist((x, y), z[:2]) > 100 for z in zones), (long_step, sector, stride)


def test_short_strides_leave_a_plate_instead_of_swinging_across_it():
    import math
    from agent.macro import walkgraph
    # Review 028 (Antigravity): at (80, 95) no robust way leaves within 110
    # and no walk is clear; the fallback swung east-west on the plate.
    side = 190.0
    zones = [(0.0, 0.0, 100.0), (side, 0.0, 100.0), (side / 2, side * math.sqrt(3) / 2, 100.0)]
    position, state = (80.0, 95.0), {}
    started = {i for i, z in enumerate(zones) if math.dist(position, z[:2]) <= 100}
    for _ in range(12):
        sector = walkgraph.step_off(position, zones, list(range(8)), 70.0, state, 35.0)
        position = (position[0] + 35 * math.cos(sector * math.pi / 4), position[1] - 35 * math.sin(sector * math.pi / 4))
        assert all(math.dist(position, z[:2]) > 100 for i, z in enumerate(zones) if i not in started)
        if all(math.dist(position, z[:2]) > 100 for z in zones):
            break
    assert all(math.dist(position, z[:2]) > 100 for z in zones), position


def test_a_long_way_across_an_axe_sweep_still_counts_as_robust():
    from agent.macro import walkgraph
    # Review 028 (Antigravity): 250 to leave a 150 sweep plus a 70 stride
    # passed the 300 cap on the ray, so a clear way read as unsafe.
    zones = [(0.0, 0.0, 150.0)]
    order = [0]  # only east allowed: 250 to leave, nothing beyond
    state = {}
    assert walkgraph.step_off((-100.0, 0.0), zones, order, 70.0, state, None) == 0
    assert state.get("robust") is True


def test_a_walk_chosen_for_the_long_stride_is_dropped_once_the_long_stride_no_longer_clears():
    # Review 028 (Grok): east leaves in 40 and clears the long stride, so it
    # is kept; after a 35 step its run to the plate at (212, 0) is only 56,
    # and a 60-70 stride from there lands on that plate.
    import math
    from agent.env.navigation import Navigator
    from agent.policy import HeuristicPolicy
    plates = [(0.0, 0.0), (212.0, 0.0), (110.0, 189.2), (-30.0, 140.0)]
    traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
    for stride in (60.0, 70.0):
        policy, nav = HeuristicPolicy(), Navigator({}, {})
        hero = {"x": 40.0, "y": 60.0, "angle": 0.0, "hp": 50}
        for k, walk in enumerate((35.0, stride, stride, stride, stride)):
            obs = {"hero": dict(hero), "enemies": [{"x": 900.0, "y": 60.0}], "traps": traps, "room": {"name": "R"}}
            move = int(nav.adjust(policy.act(obs), obs, frame=2 * k)[0])
            if k == 1:
                assert move == 3, move  # north, the robust way, not east again
            a = math.radians((move - 1) * 45.0)
            hero["x"] += walk * math.cos(a); hero["y"] -= walk * math.sin(a)
            assert all(math.dist((hero["x"], hero["y"]), p) > 100 for p in plates[1:]), (stride, k, hero)
            if math.dist((hero["x"], hero["y"]), plates[0]) > 100:
                break
        assert all(math.dist((hero["x"], hero["y"]), p) > 100 for p in plates), (stride, hero)
