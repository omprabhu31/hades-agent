"""Offline replay of the blocking Chthonic Key from live069."""
import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.macro import driver, planner
from test_macro_walk_detours import FAKE_WALL, _plate_world


@pytest.fixture
def key_stall():
    # live069 frame 222699: the Bloodstones have returned, leaving the key.
    return {
        "room": {"name": "A_Combat09", "depth": 2, "biome": "Tartarus", "combat": False, "exitsUnlocked": False},
        "hero": {"x": 5413.3, "y": 5148.6},
        "pickups": [{"id": 2000210, "kind": "consumable", "blocking": True, "x": 5410.8, "y": 5189.4}],
        "doors": [
            {"id": 2000086, "x": 5388.7, "y": 5126.7, "lit": False},
            {"id": 480738, "x": 7004.4, "y": 4780.6, "lit": False},
        ],
        "screens": [],
    }


@pytest.fixture
def pressable(key_stall):
    # The manual pose that collected the key (frame 227922): key 100, door 103.
    return {**key_stall, "hero": {"x": 5310.3, "y": 5193.3}}


def test_live069_key_retries_from_a_different_side(monkeypatch, key_stall):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("A_Combat09", runtime / "geometry")
    if grid is None:
        pytest.skip("requires A_Combat09 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)
    start = driver.Macro._obs_xy(key_stall)
    key, = key_stall["pickups"]
    target = key["x"], key["y"]
    # The old approach succeeds at the refused pose without taking a step.
    assert grid.alignment(key_stall["doors"]) == (True, None)
    assert grid.arrived(start, target, 60)
    assert grid.plan(start, target, 60, approach=True) == []

    macro, movement = _plate_world(
        monkeypatch, speed=1, rate=540, captures_every=0.058, transport=0.034,
        plate=(0, 0), start=start, traps=False, direction=navigation.combat_direction,
        updates=120, sampled=True,
    )
    snapshot = macro._snapshot
    accepted = False
    presses = []

    def observed():
        current, frame, speed, captured = snapshot()
        return {**key_stall, **current, "pickups": [] if accepted else [key]}, frame, speed, captured

    def interact():
        nonlocal accepted
        pose = tuple(movement["pos"])
        presses.append(pose)
        # Model acceptance near the manually successful pose (frame 227922).
        # The recording only establishes a refusal and one accepted pose.
        # Interact uses the nearest usable object, so the key must also be
        # nearer than every door (Grok review of 1fc3f94).
        doors = [(d["x"], d["y"]) for d in key_stall["doors"]]
        accepted = (math.dist(pose, (5310.3, 5193.3)) <= 35 and grid.arrived(pose, target, 140)
                    and all(math.dist(pose, target) < math.dist(pose, door) for door in doors))

    macro._snapshot = observed
    macro.obs = lambda: observed()[0]
    macro.interact = interact
    assert macro.collect_pickups() == 0
    # The door is nearer than the key at the refused pose, so no press there.
    assert presses == [] and macro.obs()["pickups"] == [key]
    for _ in range(driver.MAX_BLOCKING_PICKUP_TRIES - 1):
        if macro.collect_pickups():
            break
    else:
        pytest.fail("no alternate approach collected the key")
    assert len(presses) > 1 and macro.obs()["pickups"] == []
    assert all(math.dist(pose, target) <= 140 for pose in presses)


@pytest.mark.parametrize("change", [
    "moved", "stale", "older", "no frame ids", "no press frame id", "no later frame id",
    "missing", "incomplete", "loading", "different room", "gone", "complete",
])
def test_pickup_confirmation_requires_disappearance_on_a_new_room_frame(monkeypatch, pressable, change):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    ticks = iter(range(10000))
    monkeypatch.setattr(driver.time, "monotonic", lambda: next(ticks) * 10.0)  # one check after the press
    item, = pressable["pickups"]
    after = {**pressable, "pickups": []}
    before_frame, frame = 100, 101
    if change == "moved":
        after["pickups"] = [dict(item, x=item["x"] + 5)]
    elif change == "stale":
        frame = 100
    elif change == "older":
        frame = 99
    elif change in {"no frame ids", "no press frame id"}:
        before_frame = None
        if change == "no frame ids":
            frame = None
    elif change == "no later frame id":
        frame = None
    elif change == "missing":
        del after["pickups"]
    elif change in {"incomplete", "complete"}:
        after["pickupsComplete"] = change == "complete"
    elif change == "loading":
        after["screen"] = "LoadScreen"
    elif change == "different room":
        after["room"] = {"name": "A_Combat10", "depth": 3}

    snapshots = iter([(pressable, before_frame, 1, 0), (after, frame, 1, 1)])
    macro._snapshot = lambda: next(snapshots)
    presses = []
    macro.interact = lambda: presses.append("E")
    assert macro._press_pickup(item, ("A_Combat09", 2)) == (after, change in {"gone", "complete"})
    assert presses == ["E"]


def test_boon_presentation_confirms_when_the_menu_opens(monkeypatch, pressable):
    # live069 frames 89631-89667: an ArtemisUpgrade stayed in the loot list
    # for 1.8 s after the press, until the boon menu opened.
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    boon = {"id": 2000845, "kind": "loot", "blocking": True, "x": 5410.8, "y": 5189.4}
    before = {**pressable, "pickups": [boon]}
    frames = [(before, 100, 1, 0)] + [(before, 100 + k, 1, k) for k in range(1, 6)]
    frames.append(({**before, "boonMenu": {"subject": "ArtemisUpgrade"}}, 106, 1, 6))
    snapshots = iter(frames)
    macro._snapshot = lambda: next(snapshots)
    macro.interact = lambda: None
    current, confirmed = macro._press_pickup(boon, ("A_Combat09", 2))
    assert confirmed and current["boonMenu"]


def test_press_gives_up_when_the_pickup_never_goes(monkeypatch, pressable):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    clock = iter(range(0, 1000))
    monkeypatch.setattr(driver.time, "monotonic", lambda: next(clock) * 0.25)
    item, = pressable["pickups"]
    frame = iter(range(100, 1000))
    macro._snapshot = lambda: (pressable, next(frame), 1, 0)
    presses = []
    macro.interact = lambda: presses.append("E")
    assert macro._press_pickup(item, ("A_Combat09", 2)) == (pressable, False)
    assert presses == ["E"]


@pytest.mark.parametrize("other", ["npcs", "interactables"])
@pytest.mark.parametrize("prompt", [True, False])
def test_no_press_while_another_prompt_is_drawn(monkeypatch, pressable, other, prompt):
    # The press would talk to the character, and its dialogue pass for the boon's.
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    clock = iter(range(0, 1000))
    monkeypatch.setattr(driver.time, "monotonic", lambda: float(next(clock)))
    boon = {"id": 2000845, "kind": "loot", "blocking": True, "x": 5410.8, "y": 5189.4}
    obs = {**pressable, "pickups": [boon], other: [{"id": 5, "x": 5320.0, "y": 5190.0, "usePrompt": prompt}]}
    frame, presses = iter(range(100, 1000)), []
    macro._snapshot = lambda: ({**obs, "screens": ["Dialog"] if presses else []}, next(frame), 1, 0)
    macro.interact = lambda: presses.append("E")
    _, confirmed = macro._press_pickup(boon, ("A_Combat09", 2))
    assert (confirmed, presses) == ((False, []) if prompt else (True, ["E"]))


def test_alternate_sides_avoid_the_door_first(monkeypatch, key_stall):
    macro = driver.Macro.__new__(driver.Macro)
    goals = []
    macro.walk_with_detours = lambda x, y, **_: goals.append((x, y)) or False
    key, = key_stall["pickups"]
    here = driver.Macro._obs_xy(key_stall)
    for attempt in range(2, 2 + driver.BLOCKING_PICKUP_RING_POINTS):
        macro._walk_to_blocking_pickup(key, ("A_Combat09", key["id"]), attempt, here, key_stall["doors"])
    door = key_stall["doors"][0]["x"], key_stall["doors"][0]["y"]
    near_door = [math.dist(goal, door) < driver.BLOCKING_PICKUP_RING_RADIUS - 5 for goal in goals]
    assert near_door == sorted(near_door) and any(near_door)
    # The side next to the manual pose that worked live comes before them.
    west = min(goals, key=lambda goal: math.dist(goal, (5310.3, 5193.3)))
    assert goals.index(west) < near_door.index(True)


def _pickup_ring_world(monkeypatch, name, *, speed=1, start=(-190, 60), transport=0.008):
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)
    macro, movement = _plate_world(
        monkeypatch, speed=speed, rate=540 * speed, captures_every=1 / 60,
        transport=transport, plate=(0, 0), start=start, traps=False,
        direction=navigation.combat_direction, updates=120, sampled=True,
    )
    snapshot = macro._snapshot
    pickup = {"id": 1, "kind": "consumable", "blocking": True, "x": 0, "y": 0}

    def observed():
        obs, frame, speed, captured = snapshot()
        room = {"name": name, "depth": 2, "biome": "Tartarus"}
        doors = [{"id": 2, "x": 300, "y": 300, "lit": False}]
        return {**obs, "room": room, "pickups": [pickup], "doors": doors}, frame, speed, captured

    macro._snapshot = observed
    macro.obs = lambda: observed()[0]
    return macro, movement, pickup


def test_pickup_ring_retry_skips_a_mapped_pit(monkeypatch):
    room = "A_Test"
    grid = planner.RoomGrid({
        "room": room, "anchors": {"2": (300, 300)}, "blocking_polygons": [],
        "gap_polygons": [{"vertices": [(-300, -12), (-75, -12), (-75, 12), (-300, 12)]}],
    })
    monkeypatch.setattr(planner, "load", lambda name: grid if name == room else None)
    macro, movement, pickup = _pickup_ring_world(monkeypatch, room)
    key = room, pickup["id"]
    start = tuple(movement["pos"])
    pit_goal, next_goal, *_ = driver.ring_points(0, 0, *start, radius=driver.BLOCKING_PICKUP_RING_RADIUS)
    assert macro._geometry_view(macro.obs()) == (grid, None)
    assert grid.plan(start, pit_goal, 20, approach=True) is None

    arrived = macro._walk_to_blocking_pickup(pickup, key, 2, start)
    assert all(not (-300 <= x <= -75 and abs(y) <= 12) for _, x, y in movement["trail"]), movement["pos"]
    assert not arrived
    assert macro._walk_to_blocking_pickup(pickup, key, 3, macro.hero_xy())
    assert math.dist(movement["pos"], next_goal) <= 20
    assert all(not (-300 <= x <= -75 and abs(y) <= 12) for _, x, y in movement["trail"])


def _nook_grid(*, gaps=(), walls=()):
    return planner.RoomGrid({
        "room": "A_Test", "anchors": {"2": (300, 300)}, "gap_polygons": list(gaps),
        "blocking_polygons": [
            {"vertices": [(-320, -50), (-165, -50), (-165, 50), (-320, 50)]},
            {"vertices": [(-320, 70), (-165, 70), (-165, 170), (-320, 170)]},
            *walls,
        ],
    })


def test_pickup_ring_retry_stays_out_of_a_pit_at_the_corridor_mouth(monkeypatch):
    pit = {"vertices": [(-160, 20), (-130, 20), (-130, 100), (-160, 100)]}
    grid = _nook_grid(gaps=[pit])
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro, movement, pickup = _pickup_ring_world(monkeypatch, "A_Test")
    start = tuple(movement["pos"])
    pickup["y"] = start[1]
    goal = -driver.BLOCKING_PICKUP_RING_RADIUS, start[1]
    assert grid.plan(start, goal, 20, approach=True, report_unsnapped=True) is planner.UNSNAPPED_START

    arrived = macro._walk_to_blocking_pickup(pickup, ("A_Test", pickup["id"]), 2, start)
    in_pit = [(x, y) for _, x, y in movement["trail"] if -160 <= x <= -130 and 20 <= y <= 100]
    assert not in_pit, f"{len(in_pit)} samples in the pit"
    assert not arrived


def test_pickup_ring_checks_the_controller_heading_out_of_clearance(monkeypatch):
    # The line to the free cell passes below this pit. The first key press
    # aims straight east, so its projected pulse crosses the pit.
    pit = {"vertices": [(-170, 59), (-166, 59), (-166, 60.3), (-170, 60.3)]}
    grid = _nook_grid(gaps=[pit])
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro, movement, pickup = _pickup_ring_world(monkeypatch, "A_Test")
    start = tuple(movement["pos"])
    pickup["y"] = start[1]
    assert not any(grid._intersecting_polygons(start, (-112.5, 62.5), kind="gap"))
    assert grid.plan(start, (-100, 60), 20, approach=True, report_unsnapped=True) is planner.UNSNAPPED_START

    assert not macro._walk_to_blocking_pickup(pickup, ("A_Test", pickup["id"]), 2, start)
    assert not any(-170 <= x <= -166 and 59 <= y <= 60.3 for _, x, y in movement["trail"])


def _rectangle(bounds):
    left, top, right, bottom = bounds
    return {"vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


_NORTH_WALL = (-320, -50, -165, 30)
_SOUTH_WALL = (-320, 70, -165, 170)
_NARROW_NOOK = [(-320, -50, -165, 50), _SOUTH_WALL]


@pytest.mark.parametrize("speed", [1, 3])
@pytest.mark.parametrize("start, goal, walls, gap", [
    pytest.param((-170, 55), (-70, 10), [_NORTH_WALL, (-320, 70, -50, 170)],
                 (-135, 33, -105, 44), id="diagonal"),
    pytest.param((-190, 60), (-100, 60), _NARROW_NOOK, (-74, 20, -44, 100), id="capped"),
    pytest.param((-190, 60), (100, 60), [_NORTH_WALL, _SOUTH_WALL],
                 (-170, 59, -166, 61), id="tiny-pit"),
    pytest.param((-150, 60), None, [(-320, -50, -165, 170)],
                 (-70, 40, -40, 80), id="single-wall"),
    pytest.param((-190, 60), (100, 60), [(-320, -50, -165, 40), _SOUTH_WALL],
                 (-160, 61, -130, 120), id="corner"),
    pytest.param((-190, 60), (100, 60), _NARROW_NOOK, (-100, 20, -80, 100), id="bend-east"),
    pytest.param((-190, 60), (100, 60), _NARROW_NOOK, (-150, 66, -110, 120), id="bend-south"),
    pytest.param((-190, 60), (100, 60), _NARROW_NOOK, (-135, 10, -100, 120), id="two-bends"),
    pytest.param((-195, 60), (100, 60), [(-320, -50, -165, 57), (-320, 63, -165, 170)],
                 (-135, 35, -100, 100), id="bend-centre"),
])
def test_pickup_ring_recovers_without_crossing_mapped_polygons(monkeypatch, speed, start, goal, walls, gap):
    room = "A_Test"
    grid = planner.RoomGrid({
        "room": room, "anchors": {"2": (300, 300)},
        "blocking_polygons": [_rectangle(wall) for wall in walls], "gap_polygons": [_rectangle(gap)],
    })
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro, movement, pickup = _pickup_ring_world(monkeypatch, room, speed=speed, start=start)
    if goal is None:
        # With only one wall the full route can snap its start. Exercise the
        # reported recovery failure directly in that clearance band.
        arrived = macro._leave_pickup_clearance(grid, None, start, [], 3.0, lambda _: True)
        assert planner.cell_at(*movement["pos"]) not in grid.cells
    else:
        assert grid.plan(start, goal, 20, approach=True, report_unsnapped=True) is planner.UNSNAPPED_START
        # Pin the selected side so each replay exercises the reported goal.
        key = room, pickup["id"]
        pickup["x"], pickup["y"] = goal[0] + driver.BLOCKING_PICKUP_RING_RADIUS, goal[1]
        macro._pickup_rings = {key: [(-driver.BLOCKING_PICKUP_RING_RADIUS, 0)]}
        arrived = macro._walk_to_blocking_pickup(pickup, key, 2, start)

    # Check the swept line between samples too, including pits narrower
    # than one game update of travel.
    positions = [(x, y) for _, x, y in movement["trail"]]
    assert not any(any(grid._intersecting_polygons(a, b)) for a, b in zip(positions, positions[1:]))
    assert arrived


def test_clearance_path_skips_lines_through_visible_hazards(monkeypatch):
    start = -190, 60
    nearest = -112.5, 62.5
    grid = _nook_grid()
    macro, _, _ = _pickup_ring_world(monkeypatch, "A_Test", start=start)
    first_legs = []

    def record_walk(x, y, **kwargs):
        first_legs.append((x, y))
        return False

    monkeypatch.setattr(macro, "walk_to", record_walk)
    for zones in ([], [(-110, 62.5, 10)]):
        macro._leave_pickup_clearance(grid, None, start, zones, 3.0, lambda _: True)
        first = first_legs.pop(0)
        assert (first == nearest) == (not zones)
        first_legs.clear()


def test_pickup_clearance_pulse_checks_a_new_visible_hazard(monkeypatch):
    start = -190, 60
    grid = _nook_grid()
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test", start=start)
    snapshot = macro._snapshot

    def observed():
        obs, frame, speed, captured = snapshot()
        return {**obs, "breakables": [{"name": "BreakablePot", "x": -108, "y": 60}]}, frame, speed, captured

    macro._snapshot = observed
    macro.obs = lambda: observed()[0]
    assert planner.live_zones(macro.obs()) == [(-108, 60, planner.POT_RADIUS)]
    walk = macro.walk_to
    attempts = []

    def record_walk(x, y, **kwargs):
        result = walk(x, y, **kwargs)
        attempts.append(((x, y), tuple(movement["pos"])))
        return result

    macro.walk_to = record_walk
    # The pot becomes visible after the initial candidate search.
    macro._leave_pickup_clearance(grid, None, start, [], 3.0, lambda _: True)
    assert attempts[0] == ((-112.5, 62.5), start)


def test_guarded_walk_releases_every_pulse(monkeypatch):
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test", start=(0, 0))
    apply = macro.c.apply
    actions = []

    def record_action(action):
        actions.append((movement["clock"], action.movement))
        apply(action)

    macro.c.apply = record_action
    assert macro.walk_to(150, 0, radius=12, step_ok=lambda *_: True)
    pulses = [(pressed, released, following) for (pressed, heading), (released, following)
              in zip(actions, actions[1:]) if heading is not None]
    assert len(pulses) > 1
    assert all(following is None and released - pressed <= driver.pulse_seconds(1) + 1e-9
               for pressed, released, following in pulses)


def test_guarded_walk_reserves_overshoot_beyond_the_nominal_hold(monkeypatch):
    start = 0, 0
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test", start=start)
    # At 1x, a 50 ms hold can cross up to 38 units at full movement
    # speed before release delay and drift. Reject a pit 42 units away.
    assert not macro.walk_to(150, 0, step_ok=lambda obs, here, end: end[0] < 42)
    assert tuple(movement["pos"]) == start


def test_guarded_walk_checks_the_shorter_hold_near_a_waypoint(monkeypatch):
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test", start=(-136, 60))
    # A full guarded pulse would touch the pit at x=-85. A capped hold
    # can reach the free cell that starts at x=-125 with room to spare.
    assert macro.walk_to(-112.5, 62.5, radius=0, precise=True,
                         until=lambda obs: obs["hero"]["x"] >= -125,
                         step_ok=lambda obs, here, end: end[0] < -85)
    assert -125 <= movement["pos"][0] < -85


@pytest.mark.parametrize("previous_heading", [None, "right"])
def test_guarded_walk_checks_first_pulse_from_rest_after_prior_release(monkeypatch, previous_heading):
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test", start=(0, 0), transport=0.045)
    macro.c.apply(driver.Action(movement="right"))
    driver._wait(0.05)
    macro.c.apply(driver.Action())
    macro._walk_released_at = movement["clock"]
    macro._walk_released_held = previous_heading
    rested = tuple(movement["pos"])
    assert math.dist(rested, macro.hero_xy()) > 10
    checked = []

    def refuse(obs, here, end):
        checked.append(here)
        return False

    assert not macro.walk_to(150, 0, step_ok=refuse)
    assert checked == [rested]


def test_pickup_clearance_replan_keeps_its_corner_correction(monkeypatch):
    grid = _nook_grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro, movement, _ = _pickup_ring_world(monkeypatch, "A_Test")
    obs = macro.obs()
    macro.obs = lambda: {**obs, "hero": dict(zip(("x", "y"), movement["pos"]))}
    plans = iter([planner.UNSNAPPED_START, [planner.Leg((20, 60))], [planner.Leg((100, 60))]])
    monkeypatch.setattr(grid, "plan", lambda *args, **kwargs: next(plans))

    def escape(*args):
        movement["pos"] = [-112.5, 62.5]
        return True

    def walk(x, y, **kwargs):
        movement["pos"] = [x, y]
        return True

    monkeypatch.setattr(macro, "_leave_pickup_clearance", escape)
    monkeypatch.setattr(macro, "walk_to", walk)
    assert macro._walk_geometry(100, 60, 20, 3, recover_unsnapped_start=True)
    assert list(plans) == []


def test_pickup_ring_plan_can_recover_when_only_the_narrow_goal_is_usable():
    wall = {"vertices": [(-140, 95), (-60, 95), (-60, 200), (-140, 200)]}
    grid = _nook_grid(walls=[wall])
    grid.lava_ids = {999}
    start, goal = (-190, 60), (-100, 60)
    zones = [(300, 300, 20)]
    options = dict(approach=True, tight=True, report_unsnapped=True)

    assert grid.plan(start, goal, 20, zones, **options) is planner.UNSNAPPED_START


def test_pickup_ring_plan_does_not_retry_a_search_that_had_an_entry(monkeypatch):
    grid = _nook_grid()
    monkeypatch.setattr(grid, "_room_box_wider", lambda *_: False)
    searched = []

    def search(*args, narrow=False, **kwargs):
        searched.append(narrow)
        # The wide variant found a start entry but failed to find a route.
        yield planner.UNSNAPPED_START if narrow else None

    monkeypatch.setattr(grid, "_plan", search)
    result = grid.plan((-190, 60), (-100, 60), 20, [(300, 300, 20)],
                       approach=True, tight=True, report_unsnapped=True)
    assert searched == [False, True]
    assert result is None


@pytest.mark.parametrize("correction", [None, planner.UNSNAPPED_START])
def test_pickup_ring_retry_stops_when_a_correction_cannot_plan(monkeypatch, correction):
    grid = _nook_grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro, movement, pickup = _pickup_ring_world(monkeypatch, "A_Test")
    start = (-75, 60)
    base_obs = macro.obs()
    macro.obs = lambda: {**base_obs, "hero": {"x": movement["pos"][0], "y": movement["pos"][1]}}
    movement["pos"] = list(start)
    pickup["x"], pickup["y"] = 200, 60
    calls = []
    plans = iter([[planner.Leg((-25, 60))], correction])
    monkeypatch.setattr(grid, "plan", lambda *a, **k: next(plans))

    def walk(x, y, **kwargs):
        calls.append((x, y))
        movement["pos"] = [x, y]
        return True

    macro.walk_to = walk
    assert not macro._walk_to_blocking_pickup(pickup, ("A_Test", pickup["id"]), 2, start)
    assert calls == [(-25, 60)]
    assert list(plans) == []


@pytest.mark.parametrize("pit_at_goal", [False, True])
def test_pickup_ring_retry_from_an_unsnappable_start(monkeypatch, pit_at_goal):
    room = "A_Test"
    pit = {"vertices": [(-125, 35), (-75, 35), (-75, 85), (-125, 85)]}
    grid = _nook_grid(gaps=[pit] if pit_at_goal else [])
    monkeypatch.setattr(planner, "load", lambda name: grid if name == room else None)
    macro, movement, pickup = _pickup_ring_world(monkeypatch, room)
    start = tuple(movement["pos"])
    pickup["y"] = start[1]
    if not pit_at_goal:
        pickup["x"] = 60  # The escape ends short of the ring, so it must replan.
    goal = pickup["x"] - driver.BLOCKING_PICKUP_RING_RADIUS, start[1]
    assert macro._geometry_view(macro.obs()) == (grid, None)
    assert planner.cell_at(*start) in grid.cells
    assert grid.plan(start, goal, 20, approach=True) is None

    starts = []
    plan = grid.plan

    def record_plan(here, *args, **kwargs):
        starts.append(here)
        return plan(here, *args, **kwargs)

    monkeypatch.setattr(grid, "plan", record_plan)
    arrived = macro._walk_to_blocking_pickup(pickup, (room, pickup["id"]), 2, start)
    if pit_at_goal:
        assert not arrived and tuple(movement["pos"]) == start
    else:
        assert len(starts) == 2 and starts[0] == start
        assert planner.cell_at(*starts[1]) not in grid.cells
        assert arrived and math.dist(movement["pos"], goal) <= 20
        assert all(50 < y < 70 for _, x, y in movement["trail"] if x <= -165)


def test_pickup_ring_retry_walks_in_an_unmapped_room(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    macro, movement, pickup = _pickup_ring_world(monkeypatch, "A_Unmapped")
    start = tuple(movement["pos"])
    goal, *_ = driver.ring_points(0, 0, *start, radius=driver.BLOCKING_PICKUP_RING_RADIUS)
    assert macro._walk_to_blocking_pickup(pickup, ("A_Unmapped", pickup["id"]), 2, start)
    assert math.dist(movement["pos"], goal) <= 20


def test_blocking_pickup_is_pressed_after_a_failed_side_walk(monkeypatch, key_stall):
    macro = driver.Macro.__new__(driver.Macro)
    macro.obs = lambda: key_stall
    macro.pause_shop_budget = lambda _: None
    macro._walk_to_blocking_pickup = lambda *_: False
    pressed = []

    def press(pickup, visit):
        pressed.append(pickup["id"])
        return key_stall, False

    macro._press_pickup = press
    assert macro.collect_pickups() == 0
    assert pressed == [key_stall["pickups"][0]["id"]]


def _boon_press(monkeypatch, pressable, opened, speed=1, kind="loot", at=126):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    clock = iter(range(0, 10000))
    monkeypatch.setattr(driver.time, "monotonic", lambda: next(clock) * 0.1)
    boon = {"id": 2000845, "kind": kind, "blocking": True, "x": 5410.8, "y": 5189.4}
    before = {**pressable, "pickups": [boon]}
    frames = iter(range(101, 10000))
    first = [True]

    def snapshot():
        if first.pop() if first else False:
            return before, 100, speed, 0
        frame = next(frames)
        # By default the menu or screen opens 25 polls (2.5 s) after the press.
        return ({**before, **opened} if frame >= at else before), frame, speed, 0

    macro._snapshot = snapshot
    macro.interact = lambda: None
    return macro._press_pickup(boon, ("A_Combat09", 2))


def test_dialogue_boon_confirms_when_its_dialogue_opens(monkeypatch, pressable):
    current, confirmed = _boon_press(monkeypatch, pressable, {"screens": ["Dialog"]})
    assert confirmed and current["screens"] == ["Dialog"]


def test_an_unrelated_screen_does_not_confirm_a_pickup(monkeypatch, pressable):
    # Pressing near a Well of Charon can open the store instead.
    assert _boon_press(monkeypatch, pressable, {"screens": ["Store"]}, at=105)[1] is False
    assert _boon_press(monkeypatch, pressable, {"boonMenu": {"subject": "x"}}, kind="consumable", at=105)[1] is False


def test_confirmation_wait_scales_with_game_speed(monkeypatch, pressable):
    # At 0.5x the presentation takes twice as long in wall time; at 3x the
    # wait is shorter, so a menu 2.5 s later is past the give-up time.
    # 2.9 s after the press: past an unscaled 2.6 s wait (Antigravity re-check of 40d913c).
    assert _boon_press(monkeypatch, pressable, {"boonMenu": {"subject": "x"}}, speed=0.5, at=130)[1] is True
    assert _boon_press(monkeypatch, pressable, {"boonMenu": {"subject": "x"}}, speed=3)[1] is False


def test_no_press_when_a_door_is_nearer_than_the_pickup(monkeypatch, key_stall):
    # live069 frame 222699: key 41 units away, the unlit door 33, so a press
    # would use the door (Grok review of 1fc3f94).
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    macro._snapshot = lambda: (key_stall, 100, 1, 0)
    presses = []
    macro.interact = lambda: presses.append("E")
    item, = key_stall["pickups"]
    assert macro._press_pickup(item, ("A_Combat09", 2)) == (key_stall, False)
    assert presses == [] and not macro.last_pass_pressed()


def test_an_unconfirmed_press_marks_the_pass_and_the_next_pass_resets(monkeypatch, pressable):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    ticks = iter(range(10000))
    monkeypatch.setattr(driver.time, "monotonic", lambda: next(ticks) * 10.0)
    heart = {"id": 9, "kind": "consumable", "x": 5410.8, "y": 5189.4}
    room = {**pressable, "pickups": [heart]}
    frames = iter(range(100, 10000))
    macro.obs = lambda: room
    macro._snapshot = lambda: (room, next(frames), 1, 0)
    macro.walk_with_detours = lambda *a, **k: True
    macro.pause_shop_budget = lambda _: None
    macro.interact = lambda: None
    assert macro.collect_pickups() == 0 and macro.last_pass_pressed()
    for _ in range(driver.MAX_PICKUP_TRIES - 1):
        macro.collect_pickups()
    assert macro.collect_pickups() == 0 and not macro.last_pass_pressed()  # tries spent


def test_no_press_on_an_ordinary_pickup_beside_a_lit_door(monkeypatch, pressable):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    hero = pressable["hero"]
    heart = {"id": 9, "kind": "consumable", "x": hero["x"] + 40, "y": hero["y"]}
    room = {**pressable, "pickups": [heart], "doors": [{"id": 1, "x": hero["x"] - 15, "y": hero["y"], "lit": True}]}
    macro._snapshot = lambda: (room, 100, 1, 0)
    presses = []
    macro.interact = lambda: presses.append("E")
    assert macro._press_pickup(heart, ("A_Combat09", 2)) == (room, False) and presses == []


def test_a_reward_whose_body_stops_him_short_is_pressed_at_once(monkeypatch, pressable):
    """live111, A_MiniBoss04 and C_Combat11: the boon's body holds him 75 units
    from its centre, so a walk to within 60 circled for 25 s before a press."""
    boon = {"id": 2000526, "kind": "loot", "blocking": True, "x": 1000.0, "y": 0.0}
    macro, movement = _plate_world(monkeypatch, speed=1, rate=540, captures_every=0.058, transport=0.034,
                                   plate=(0, 0), start=(700.0, 0.0), traps=False,
                                   direction=navigation.combat_direction, updates=120, sampled=True)
    monkeypatch.setattr(planner, "load", lambda room: None)
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)
    snapshot, began, pressed = macro._snapshot, driver.time.monotonic(), []

    def observed():
        x, y = movement["pos"]
        distance = math.dist((x, y), (boon["x"], boon["y"]))
        if distance < 75:  # the body
            scale = 75 / distance
            movement["pos"] = [boon["x"] + (x - boon["x"]) * scale, boon["y"] + (y - boon["y"]) * scale]
        current, frame, speed, captured = snapshot()
        return {**pressable, **current, "doors": [], "pickups": [] if pressed else [boon]}, frame, speed, captured

    macro._snapshot, macro.obs = observed, lambda: observed()[0]
    macro.interact = lambda: pressed.append(driver.time.monotonic() - began)
    assert macro.collect_pickups() == 1
    assert len(pressed) == 1 and pressed[0] < 3
    assert 75 <= math.dist(movement["pos"], (boon["x"], boon["y"])) <= driver.BLOCKING_PICKUP_USE_DISTANCE
