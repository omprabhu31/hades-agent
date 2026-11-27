from agent.macro import walkgraph


def test_plan_follows_logged_floor_round_a_wall():
    # Logged path: down from (0,0) to (0,500), then right to (500,500), then up to (500,0).
    edges: dict = {}
    path = [(0, y) for y in range(0, 501, 40)] + [(x, 500) for x in range(0, 501, 40)] + \
           [(500, y) for y in range(500, -1, -40)]
    walkgraph.add_path(edges, path)
    waypoints = walkgraph.plan(edges, 0, 0, 500, 0, goal_radius=60)
    assert waypoints
    assert max(y for _, y in waypoints) >= 450  # it goes round, not straight across
    assert abs(waypoints[-1][0] - 500) < 60 and abs(waypoints[-1][1]) < 60


def test_plan_gives_up_off_the_known_floor_and_without_a_graph():
    edges: dict = {}
    walkgraph.add_path(edges, [(0, 0), (40, 0), (80, 0)])
    assert walkgraph.plan(edges, 5000, 5000, 80, 0) == []
    assert walkgraph.plan({}, 0, 0, 80, 0) == []


def test_json_round_trip():
    edges: dict = {}
    walkgraph.add_path(edges, [(0, 0), (60, 0), (120, 0)])
    assert walkgraph.from_json(walkgraph.to_json({"R": edges}))["R"] == edges


def test_block_removes_a_link_both_ways_on_the_second_failure_and_only_that_link():
    walkgraph._FAILURES.clear()
    edges: dict = {}
    walkgraph.add_path(edges, [(25, 25), (75, 25), (125, 25)])
    assert not walkgraph.block(edges, (25, 25), (75, 25))  # one failure: kept
    assert walkgraph.cell(75, 25) in edges[walkgraph.cell(25, 25)]
    assert walkgraph.block(edges, (25, 25), (75, 25))
    assert walkgraph.cell(75, 25) not in edges[walkgraph.cell(25, 25)]
    assert walkgraph.cell(25, 25) not in edges[walkgraph.cell(75, 25)]
    assert walkgraph.cell(125, 25) in edges[walkgraph.cell(75, 25)]
    walkgraph.block(edges, (25, 25), (125, 25))
    assert not walkgraph.block(edges, (25, 25), (125, 25))  # never linked


def test_trail_route_follows_a_walked_path_in_order_and_skips_blocked_cells():
    trails: list = []
    # Walked: north from (0, 300) to (0, 0), then east to (400, 0).
    walkgraph.add_trail(trails, [(0, y) for y in range(300, -1, -10)] + [(x, 0) for x in range(10, 401, 10)])
    route = walkgraph.trail_route(trails, (0, 300), (400, 0), goal_radius=50)
    assert route and route[0] == (0, 300) and abs(route[-1][0] - 400) <= 50  # starts at the anchor
    assert all(b[1] <= a[1] or b[0] >= a[0] for a, b in zip(route, route[1:]))  # in walking order
    assert walkgraph.trail_route(trails, (400, 0), (0, 300), goal_radius=50)  # walked back the same way
    assert walkgraph.trail_route(trails, (0, 300), (400, 0), goal_radius=50, blocked={walkgraph.cell(0, 0)}) == []


def test_add_trail_splits_at_jumps():
    trails: list = []
    walkgraph.add_trail(trails, [(0, 0), (50, 0), (100, 0), (600, 0), (650, 0)])
    assert len(trails) == 2



def test_trail_route_checks_progress_during_the_scan_and_avoids_failed_anchors():
    trails: list = []
    # North, then a point 200 east (inside the goal radius but short of the
    # required progress), then on east to 500.
    walkgraph.add_trail(trails, [(0, y) for y in range(0, -161, -40)] + [(x, -160) for x in range(40, 521, 40)])
    route = walkgraph.trail_route(trails, (0, 0), (400, 0), near=30, goal_radius=250, direction=(1.0, 0.0),
                                  min_progress=240)
    assert route and route[-1][0] >= 240
    assert walkgraph.trail_route(trails, (0, 0), (400, 0), near=30, goal_radius=250, direction=(1.0, 0.0),
                                 min_progress=240, avoid_anchors={walkgraph.cell(0, 0)}) == []


def test_stays_break_at_none_markers():
    trails: list = []
    edges: dict = {}
    points = [(0, 0), (40, 0), (80, 0), None, (120, 0), (160, 0), (200, 0)]
    walkgraph.add_trail(trails, points)
    walkgraph.add_path(edges, points)
    assert len(trails) == 2
    assert walkgraph.cell(120, 0) not in edges.get(walkgraph.cell(80, 0), set())


def test_a_fast_walking_step_links_through_the_skipped_cell():
    edges: dict = {}
    walkgraph.add_path(edges, [(48, 25), (103, 25)])  # 55 units: cell 0 to cell 2
    assert walkgraph.cell(75, 25) in edges[walkgraph.cell(48, 25)]
    assert walkgraph.cell(103, 25) in edges[walkgraph.cell(75, 25)]
