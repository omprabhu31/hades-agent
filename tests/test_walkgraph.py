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
