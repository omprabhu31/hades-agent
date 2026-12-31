import pytest
from agent.macro.driver import Macro

# The fake bridges stamp messages with receive times on this wall clock, and
# walk_to reads it through time.time: pinned, so frame ages do not depend on
# how long the test machine took (review: a test passed 4 runs in 20 on the
# old code with real wall time).
FAKE_WALL = 1024.0


@pytest.fixture(autouse=True)
def _pinned_wall_clock(monkeypatch):
    import agent.macro.driver as driver
    monkeypatch.setattr(driver.time, "time", lambda: FAKE_WALL)



def make_macro(results):
    macro = Macro.__new__(Macro)  # no controller or bridge needed for this logic
    calls = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        calls.append((round(x), round(y), radius))
        return results.pop(0)

    macro.walk_to = walk_to
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.obs = lambda: {}  # no room name, so no planned path (walkgraph)
    return macro, calls


def test_direct_walk_needs_no_detour():
    macro, calls = make_macro([True])
    assert macro.walk_with_detours(1000, 0)
    assert calls == [(1000, 0, 110.0)]


def test_stalled_walk_tries_a_flanking_waypoint_then_the_target():
    # direct fails, first waypoint walk, target fails, second waypoint, target succeeds
    macro, calls = make_macro([False, False, False, False, True])
    assert macro.walk_with_detours(1000, 0)
    assert calls[0] == (1000, 0, 110.0)
    assert calls[1][2] == 100 and calls[1][0] == 500 and calls[1][1] != 0  # beside the midpoint
    assert calls[-1] == (1000, 0, 110.0)


def test_gives_up_after_all_waypoints():
    macro, calls = make_macro([False] * 9)
    assert not macro.walk_with_detours(1000, 0)
    assert len(calls) == 9


def test_great_hall_waypoints_start_near_the_hero_and_lead_to_the_bedroom():
    from scripts.run_agent import house_waypoints
    exit_xy = (6204.0, 4741.0)
    # From the Achilles side of the hall, round Cerberus and the desk.
    assert house_waypoints("DeathArea", "DeathAreaBedroom", 2899, 3210, *exit_xy) == [
        (3241.0, 4262.0), (3670.0, 4720.0), (4570.0, 4540.0), (5400.0, 4720.0)]
    # Already past the middle: only the points still ahead.
    assert house_waypoints("DeathArea", "DeathAreaBedroom", 4500, 4500, *exit_xy) == [(5400.0, 4720.0)]
    # Other rooms have no waypoints.
    assert house_waypoints("DeathAreaBedroom", "RoomPreRun", 0, 0, 100, 100) == []


def test_shop_wares_are_not_collected_but_room_rewards_are():
    from agent.macro.driver import collectable_pickups
    wares = [{"kind": "loot", "name": "StackUpgrade", "blocking": False, "x": 1, "y": 1}]
    reward = [{"kind": "consumable", "blocking": True, "x": 2, "y": 2}]
    assert collectable_pickups({"room": {"name": "A_Shop01"}, "pickups": wares}) == []
    assert collectable_pickups({"room": {"name": "A_Shop01"}, "pickups": wares + reward}) == reward
    assert collectable_pickups({"room": {"name": "A_Combat03"}, "pickups": wares}) == wares
    stone = [{"id": 9, "kind": "consumable", "name": "AmmoPack", "x": 1, "y": 1, "blocking": False}]
    assert collectable_pickups({"room": {"name": "A_Combat03"}, "pickups": wares + stone}) == wares  # returns by itself


def test_optional_pickup_is_dropped_after_three_failed_walks():
    macro = Macro.__new__(Macro)
    walks = []
    obs = {"room": {"name": "A_Combat03"}, "pickups": [{"id": 7, "kind": "consumable", "x": 5, "y": 5}]}
    macro.obs = lambda: obs
    macro.walk_with_detours = lambda *a, **k: walks.append(a) or False
    for _ in range(5):
        assert macro.collect_pickups() == 0
    assert len(walks) == 3


def test_ring_points_circle_the_door_nearest_first():
    import math
    from agent.macro.driver import ring_points
    points = ring_points(0, 0, 1000, 0)
    assert len(points) == 8
    assert all(abs(math.hypot(x, y) - 320) < 1e-6 for x, y in points)
    assert points[0] == (320.0, 0.0)  # the side the hero is on comes first
    assert points[-1][0] < 0  # the far side is tried last


def test_door_route_is_the_whole_logged_route():
    from agent.macro.rules import door_route
    # The live position that could not reach the A_Combat08A door.
    route = door_route("A_Combat08A", 2709.9, 7750.8, 3329, 7849)
    assert route[0] == (3480.0, 8260.0) and route[-1] == (2700.0, 7860.0)
    assert door_route("A_Combat01", 2709.9, 7750.8, 0, 0) == []


def test_an_unreachable_blocking_pickup_tries_every_side_then_starts_again():
    # live111: the tries ran out without a press, and he stood there for the 240 s limit.
    from agent.macro.driver import MAX_BLOCKING_PICKUP_TRIES, MAX_PICKUP_RESTARTS
    macro = Macro.__new__(Macro)
    item = {"id": 9, "kind": "consumable", "blocking": True, "x": 500, "y": 0}
    hero = {"x": 0, "y": 0}
    macro.obs = lambda: {"room": {"name": "A_Combat08A"}, "pickups": [item], "hero": dict(hero)}
    walks = []
    macro.walk_with_detours = lambda *a, **k: walks.append(a) or False
    for _ in range(MAX_BLOCKING_PICKUP_TRIES):
        assert macro.collect_pickups() == 0
    assert len(walks) == MAX_BLOCKING_PICKUP_TRIES
    assert walks[0] == (500, 0) and len(set(walks)) == len(walks)
    assert walks[1] == pytest.approx((400, 0))  # the near side first
    fountain, side = (("A_Combat08A", None), 900.0, 0.0), (("A_Combat08A", None), 600.0, 0.0)
    macro._geometry_failures = {fountain, side}
    hero["x"] = 1000
    assert macro.collect_pickups() == 0 and len(walks) == MAX_BLOCKING_PICKUP_TRIES  # one pass for doors and fountains
    assert macro._geometry_failures == {fountain}  # only what was given up round the reward
    for _ in range(MAX_BLOCKING_PICKUP_TRIES):
        assert macro.collect_pickups() == 0
    again = walks[MAX_BLOCKING_PICKUP_TRIES:]
    assert again[0] == (500, 0) and again[1] == pytest.approx((600, 0)) and len(set(again)) == MAX_BLOCKING_PICKUP_TRIES  # from where he is now
    for _ in range(100):
        assert macro.collect_pickups() == 0
    assert len(walks) == MAX_BLOCKING_PICKUP_TRIES * (1 + MAX_PICKUP_RESTARTS)


def test_planned_walk_has_an_overall_time_limit(monkeypatch):
    import agent.macro.driver as driver
    macro = Macro.__new__(Macro)
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.obs = lambda: {"room": {"name": "Room"}}
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": {"x": 1}})
    monkeypatch.setattr(driver.walkgraph, "plan", lambda *a, **k: [(i * 50.0, 0.0) for i in range(100)])
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    walked = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        walked.append(timeout)
        clock[0] += timeout  # every leg arrives, but only at its time limit
        return True

    macro.walk_to = walk_to
    assert not macro.walk_planned(5000, 0, total_timeout=25.0)
    assert 9 <= len(walked) < 100  # it walked legs until the budget ran out
    assert sum(walked) <= 25.0 + 1e-9


def test_planned_walk_drops_a_failed_link_and_replans(monkeypatch):
    import agent.macro.driver as driver
    from agent.macro import walkgraph
    walkgraph._FAILURES.clear()
    # Two ways from (25, 275) to (525, 275): straight east (through a thin
    # wall at x = 275 that the grid linked across), or round by the top.
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 275) for x in range(25, 526, 50)])
    walkgraph.add_path(edges, [(25, y) for y in range(275, 0, -50)] + [(x, 25) for x in range(75, 526, 50)]
                       + [(525, y) for y in range(75, 276, 50)])
    macro = Macro.__new__(Macro)
    position = [25.0, 275.0]
    macro.hero_xy = lambda: tuple(position)
    macro.obs = lambda: {"room": {"name": "Room"}}
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": edges})

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        if (round(x), round(y)) == (275, 275):  # a thin wall the grid linked across
            return False
        position[:] = [x, y]
        return True

    macro.walk_to = walk_to
    monkeypatch.setattr(driver.time, "monotonic", lambda: 0.0)  # a full budget for every leg
    assert macro.walk_planned(525, 275, radius=30)
    assert walkgraph.cell(275, 275) not in edges[walkgraph.cell(225, 275)]  # failed twice: dropped
    assert position == [525, 275]


def test_take_door_dashes_across_before_the_long_fallbacks(monkeypatch):
    import agent.macro.driver as driver
    door = {"x": 1000.0, "y": 0.0, "lit": True, "reward": "Boon"}
    monkeypatch.setattr(driver, "choose_door", lambda obs: door)
    macro = Macro.__new__(Macro)
    position = [0.0, 0.0]
    macro.hero_xy = lambda: tuple(position)
    macro.obs = lambda: {"room": {"name": "Room", "biome": "Tartarus"}}
    macro.walk_to = lambda *a, **k: False  # a gap: walking never gets there
    dashes = []

    def dash_towards(x, y):
        dashes.append((x, y))
        position[0] += 400  # each dash crosses part of the gap

    macro.dash_towards = dash_towards
    used = []
    macro.interact = lambda: used.append(True)
    macro.walk_planned = lambda *a, **k: (_ for _ in ()).throw(AssertionError("long fallback used"))
    assert macro.take_door() is door
    assert len(dashes) == 2 and used == [True]  # 800 units: within 260 of the door



def test_no_door_dash_outside_tartarus(monkeypatch):
    import agent.macro.driver as driver
    door = {"x": 1000.0, "y": 0.0, "lit": True, "reward": "Boon"}
    monkeypatch.setattr(driver, "choose_door", lambda obs: door)
    macro = Macro.__new__(Macro)
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.obs = lambda: {"room": {"name": "X_Combat01", "biome": "Asphodel"}}
    macro.walk_to = lambda *a, **k: False
    macro.walk_planned = lambda *a, **k: False
    macro.dash_towards = lambda *a: (_ for _ in ()).throw(AssertionError("dashed outside Tartarus"))
    assert macro.take_door() is None


def test_door_dash_needs_a_known_landing(monkeypatch):
    import agent.macro.driver as driver
    macro = Macro.__new__(Macro)
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.obs = lambda: {"room": {"name": "Room", "biome": "Tartarus"}}
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": {}})
    sent = []

    class C:
        def apply(self, action):
            sent.append(action)

        def tap(self, *a, **k):
            sent.append("dash")

    macro.c = C()
    macro.dash_towards(1000.0, 0.0)
    assert "dash" not in sent  # unknown floor beyond: no blind dash


def test_door_dash_landing_is_checked_along_the_quantised_direction(monkeypatch):
    import agent.macro.driver as driver
    from agent.macro import walkgraph
    # Known floor only due east; the door lies 20 degrees north of east, so
    # the 8-way dash goes east and lands on that floor.
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 25.0) for x in range(225, 451, 25)])
    macro = Macro.__new__(Macro)
    macro.obs = lambda: {"room": {"name": "Room"}}
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": edges})
    import math
    door = (25 + 1000 * math.cos(math.radians(20)), 25 - 1000 * math.sin(math.radians(20)))
    assert macro._known_landing(25.0, 25.0, *door)


def test_a_shop_screen_is_closed_not_interacted_with():
    # Live 2026-11-28: the Well of Charon ("Store") stayed open for 240 s
    # while the loop pressed interact, and the watchdog ended the run.
    from scripts.run_agent import overlay_response
    assert overlay_response(["Store"]) == "close"
    assert overlay_response(["SellTraitMenu"]) == "close"
    assert overlay_response(["Market"]) == "close"
    assert overlay_response(["AwardMenu"]) == "close"
    assert overlay_response(["Dialog", "SellTraitMenu"]) == "dialog"
    assert overlay_response(["Dialog"]) == "dialog"
    assert overlay_response(["Dialog", "Store"]) == "dialog"
    assert overlay_response(["SomethingElse"]) == "interact"
    macro = Macro.__new__(Macro)
    taps = []

    class C:
        def tap(self, button, **k):
            taps.append(button)

    macro.c = C()
    macro.close_screen()
    assert taps == ["escape"]


def _run_loop_on(monkeypatch, tmp_path, frames, rec=None, env=None, macro=None, episode_fn=None,
                 door_attempt_s=None, runs=0, no_fishing=False, no_run_gifts=False, no_codex=False):
    """Drive scripts.run_agent._loop over a list of (frame, obs) with fakes;
    return the macro calls and the printed lines. The per-attempt door cap is
    lifted unless `door_attempt_s` is given, so the room-window accounting
    tests see the whole remaining window (handoff 073)."""
    import math
    import types
    import scripts.run_agent as ra
    monkeypatch.setattr(ra, "DOOR_ATTEMPT_S", math.inf if door_attempt_s is None else door_attempt_s)
    state = {"i": 0}

    class Bridge:
        # Each pass reads the frame, then the observation of that same message.
        @property
        def latest_obs(self):
            frame, obs, *age = frames[min(state["i"], len(frames) - 1)]
            return types.SimpleNamespace(frame=frame, data={"obs": obs}, t=ra.time.time() - (age[0] if age else 0))

        def policy_obs(self):
            obs = self.latest_obs.data["obs"]
            state["i"] += 1
            return obs

    calls = []

    class FakeMacro:
        fishing_tried = False
        fishing_until = 0.0

        def __init__(self, *a):
            pass

        def close_screen(self):
            calls.append("esc")

        def interact(self):
            calls.append("interact")

        def new_visit(self):
            printed.append("new_visit")  # kept out of the input calls

        def __getattr__(self, name):
            if macro and name in macro:
                return macro[name]
            return lambda *a, **k: None

    class FakeController:
        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def ensure_safe(self):
            pass

        check_stop = ensure_safe

        def apply(self, *a):
            pass

        def release_all(self):
            pass

    printed = []
    monkeypatch.setattr(ra, "focus_game", lambda: (1, types.SimpleNamespace(width=1920, height=1080)))
    monkeypatch.setattr(ra.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(ra, "running_game_pids", lambda: [1] if state["i"] < len(frames) + 2 else [])
    monkeypatch.setattr(ra, "Controller", FakeController)
    monkeypatch.setattr(ra, "QuartzBackend", lambda *a: None)
    monkeypatch.setattr(ra, "HadesCombatEnv", lambda *a, **k: env)
    monkeypatch.setattr(ra, "Macro", FakeMacro)
    monkeypatch.setattr(ra.time, "sleep", lambda s: None)
    monkeypatch.setattr("builtins.print", lambda *a, **k: printed.append(" ".join(map(str, a))))
    args = types.SimpleNamespace(max_minutes=1, rooms=99, runs=runs, speed=1.0, max_episodes=0, seed=0,
                                 use_special=False, no_fishing=no_fishing, no_run_gifts=no_run_gifts, no_codex=no_codex)
    rec = rec or types.SimpleNamespace(dir=tmp_path, start_visit=lambda room: None, end_visit=lambda: None,
                                       cut_clip=lambda: None, start_capture=lambda: None, poll=lambda: None)
    bridge = Bridge()
    if isinstance(env, _FightEnv):
        env.bridge = bridge
    ra._loop(args, bridge, rec, None, episode_fn, None)
    return calls, printed


def _scene(name, depth, screens):
    return {"room": {"name": name, "depth": depth, "combat": False}, "hero": {"x": 0, "y": 0, "angle": 0},
            "screens": screens, "doors": []}


@pytest.mark.parametrize("disabled", [False, True])
def test_runner_fishes_once_before_cutting_the_door_clip(monkeypatch, tmp_path, disabled):
    import json
    import scripts.run_agent as ra

    room = _scene("A_Combat09", 2, [])
    room["room"]["biome"] = "Tartarus"
    room["doors"] = [{"id": 7, "x": 100, "y": 20, "lit": True, "reward": "Boon"}]
    room["fishing"] = {"spot": {"id": 21, "x": 45, "y": 50, "promptTarget": True}}
    arrived = _scene("A_Combat10", 3, [])
    calls, clock, allowances = [], [50.0], []
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    def fish(macro, spot, log):
        macro.fishing_tried = True
        calls.append("fish")
        clock[0] += 27.0
        log("end", status="timeout", shown_result=None)

    def exit_room(*, budget, before_press):
        allowances.append(budget)
        calls.append("door")
        before_press()
        return room["doors"][0]

    monkeypatch.setattr(ra, "fish", fish)
    _run_loop_on(monkeypatch, tmp_path, [(1, room), (2, room), (3, arrived)],
                 macro={"take_door": exit_room}, no_fishing=disabled)
    assert calls == (["door"] if disabled else ["fish", "door"])
    assert allowances == [ra.ROOM_STALL_S]
    log = tmp_path / "fishing.jsonl"
    if disabled:
        assert not log.exists()
    else:
        assert json.loads(log.read_text())["status"] == "timeout"


def test_runner_waits_for_a_cast_that_an_interruption_left_open(monkeypatch, tmp_path):
    import scripts.run_agent as ra

    room = _scene("A_Combat09", 2, [])
    room["room"]["biome"] = "Tartarus"
    room["doors"] = [{"id": 7, "x": 100, "y": 20, "lit": True, "reward": "Boon"}]
    room["fishing"] = {"spot": {"id": 21, "x": 45, "y": 50, "promptTarget": True}}
    cast = {**room, "fishing": {"phase": "casting"}}
    calls, clock = [], [50.0]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    def fish(macro, spot, log):
        macro.fishing_tried = True
        macro.fishing_until = clock[0] + 20.0
        calls.append("fish")
        raise ra.InputOverride("a call")

    def wait(self, reason, **context):
        clock[0] += 40.0  # longer than the cast's own limit
        calls.append("pause")
        return 40.0

    monkeypatch.setattr(ra, "fish", fish)
    monkeypatch.setattr(ra.InterruptionPause, "wait", wait)
    _run_loop_on(monkeypatch, tmp_path, [(1, room), (2, cast), (3, cast), (4, cast)],
                 macro={"take_door": lambda **k: calls.append("door")})
    assert calls == ["fish", "pause"]


def test_a_planned_walk_ends_when_its_abort_says_so():
    import time
    from agent.macro import planner
    wall = {"id": 1, "vertices": [(-300, -300), (300, -300), (300, -200), (-300, -200)]}
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [wall], "gap_polygons": []})
    hero = {"x": 0.0, "y": 0.0, "hp": 100}
    macro = Macro.__new__(Macro)
    macro.obs = lambda: {"room": {"name": "Room", "depth": 1}, "hero": dict(hero)}
    macro._geometry_view = lambda obs: (grid, False)
    given = []

    def walk_to(x, y, *, abort=None, **options):
        given.append(options)
        hero.update(x=x / 2, y=y / 2, hp=hit_hp)
        if abort(macro.obs()):
            return False
        hero.update(x=x, y=y)
        return True

    macro.walk_to = walk_to
    abort = lambda obs: obs["hero"]["hp"] < 100
    hit_hp = 100
    end = time.monotonic() + 6
    assert macro._planned_walk(200, 0, 20, end, walk_ok=lambda p: True, retry=True, abort=abort)
    assert given[-1]["sidestep"] is False
    hero.update(x=0.0, y=0.0)
    hit_hp = 95
    given.clear()
    assert macro._planned_walk(200, 0, 20, end, walk_ok=lambda p: True, retry=True, abort=abort) is False
    assert len(given) == 1 and hero["x"] < 200


def test_runner_logs_confirmed_pickups_only(monkeypatch, tmp_path):
    room = _scene("A_Combat09", 2, [])
    room["pickups"] = [{"id": 7, "x": 10, "y": 0, "kind": "consumable", "blocking": True}]
    cleared = dict(room, pickups=[])
    counts = iter([0, 1])
    _, printed = _run_loop_on(monkeypatch, tmp_path, [(1, room), (2, room), (3, cleared)],
                              macro={"collect_pickups": lambda: next(counts)})
    assert [line for line in printed if line.startswith("collected")] == ["collected 1"]


def test_runner_preserves_door_allowance_after_an_unsuccessful_shop_pass(monkeypatch, tmp_path):
    import scripts.run_agent as ra

    shop = _scene("A_PreBoss01", 13, [])
    shop["wareLabels"] = True
    shop["pickups"] = [{"id": 10, "x": 100, "y": 100, "kind": "consumable", "ware": True}]
    shop["doors"] = [{"id": 11, "x": 400, "y": 0, "lit": True, "reward": "Boon"}]
    arrived = _scene("A_Boss01", 14, [])
    clock = [0.0]
    allowances = []

    def collect_pickups():
        clock[0] += 3
        return 0

    def take_door(*, budget, before_press):
        allowances.append(budget)
        return shop["doors"][0]

    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])
    _run_loop_on(monkeypatch, tmp_path, [(1, shop), (2, arrived), (3, arrived)],
                 macro={"collect_pickups": collect_pickups, "take_door": take_door})
    assert allowances == [ra.ROOM_STALL_S]


def test_runner_caps_each_door_attempt_within_the_room_window(monkeypatch, tmp_path):
    # Handoff 073: live070b spent the whole 240 s window on three door walks
    # in A_Combat11. Each attempt now gets a share, and a failure is retried.
    import scripts.run_agent as ra

    room = _scene("A_Combat11", 12, [])
    room["room"]["exitsUnlocked"] = True
    room["doors"] = [{"id": 11, "x": 400, "y": 0, "lit": True, "reward": "Boon"}]
    arrived = _scene("A_Combat12", 13, [])
    clock = [0.0]
    allowances = []

    def take_door(*, budget, before_press):
        allowances.append(budget)
        clock[0] += budget
        return None if len(allowances) < 3 else room["doors"][0]

    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])
    _, printed = _run_loop_on(monkeypatch, tmp_path, [(1, room), (2, room), (3, room), (4, arrived), (5, arrived)],
                              macro={"take_door": take_door}, door_attempt_s=ra.ROOM_STALL_S / 4)
    assert allowances == [ra.ROOM_STALL_S / 4] * 3
    assert not any("stuck in" in line or "cannot reach" in line for line in printed)


def _shop_run(monkeypatch, tmp_path, collect_pickups, nonware=0.0, pressed_ware=True):
    import scripts.run_agent as ra

    shop = _scene("A_PreBoss01", 13, [])
    shop["wareLabels"] = True
    shop["pickups"] = [{"id": 10, "x": 100, "y": 100, "kind": "consumable", "ware": True}]
    shop["doors"] = [{"id": 11, "x": 400, "y": 0, "lit": True, "reward": "Boon"}]
    arrived = _scene("A_Boss01", 14, [])
    allowances, pauses = [], []

    def take_door(*, budget, before_press):
        allowances.append(budget)
        return shop["doors"][0]

    _run_loop_on(monkeypatch, tmp_path, [(1, shop), (2, shop), (3, arrived), (4, arrived)],
                 macro={"collect_pickups": collect_pickups, "take_door": take_door,
                        "nonware_pickup_seconds": lambda: nonware,
                        "last_pass_pressed_ware": pressed_ware if callable(pressed_ware) else lambda: pressed_ware,
                        "pause_shop_budget": pauses.append})
    return ra, allowances, pauses


def test_runner_pauses_the_shop_budget_for_its_post_purchase_wait(monkeypatch, tmp_path):
    # Codex review of 57d93a0: a boon menu already open during the runner's
    # 0.5 s wait after a purchase had that wait charged to shopping.
    import scripts.run_agent as ra
    clock, calls = [0.0], []
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    def collect_pickups():
        calls.append(clock[0])
        # The wait advances game-side time only once the runner sleeps.
        ra.time.sleep = lambda s: clock.__setitem__(0, clock[0] + s)
        clock[0] += 1
        return 1 if len(calls) == 1 else 0

    _ra, allowances, pauses = _shop_run(monkeypatch, tmp_path, collect_pickups, pressed_ware=lambda: len(calls) == 1)
    assert pauses[:1] == [0.5]
    assert allowances == [ra.ROOM_STALL_S]


def test_runner_counts_ordinary_pickup_walks_against_the_room(monkeypatch, tmp_path):
    # Claude review of 57d93a0: only the ware part of a pickup pass has its
    # own allowance; ordinary pickups still count for the room watchdog.
    import scripts.run_agent as ra
    clock, calls = [0.0], []
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    def collect_pickups():
        calls.append(clock[0])
        clock[0] += 3  # 1 s on wares, 2 s on an ordinary pickup
        return 0

    _ra, allowances, _pauses = _shop_run(monkeypatch, tmp_path, collect_pickups, nonware=2.0, pressed_ware=False)
    assert calls and allowances == [ra.ROOM_STALL_S - 2.0 * len(calls)]


def test_runner_does_not_pause_the_shop_budget_after_an_ordinary_pickup(monkeypatch, tmp_path):
    # Codex review of 5affe9f: an ordinary pickup in a room with wares must
    # not extend the shop deadline or the door allowance.
    import scripts.run_agent as ra
    clock, calls = [0.0], []
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    def collect_pickups():
        calls.append(clock[0])
        ra.time.sleep = lambda s: clock.__setitem__(0, clock[0] + s)
        return 1 if len(calls) == 1 else 0

    _ra, allowances, pauses = _shop_run(monkeypatch, tmp_path, collect_pickups, pressed_ware=False)
    assert pauses == [] and allowances == [ra.ROOM_STALL_S - 0.5]


def test_runner_pauses_the_shop_budget_for_a_boon_menu(monkeypatch, tmp_path):
    # Codex review of 5affe9f: drive the runner's boon-menu branch itself.
    import scripts.run_agent as ra
    shop = _scene("A_PreBoss01", 13, [])
    shop["wareLabels"] = True
    shop["pickups"] = [{"id": 10, "x": 100, "y": 100, "kind": "consumable", "ware": True}]
    menu = dict(shop, boonMenu={"subject": "ZeusUpgrade"})
    clock, pauses = [0.0], []
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    def collect_pickups():
        ra.time.sleep = lambda s: clock.__setitem__(0, clock[0] + s)
        return 1

    _run_loop_on(monkeypatch, tmp_path, [(1, shop), (2, menu), (3, shop), (4, shop)],
                 macro={"collect_pickups": collect_pickups, "nonware_pickup_seconds": lambda: 0.0,
                        "last_pass_pressed_ware": lambda: True, "pause_shop_budget": pauses.append})
    assert 0.5 in pauses  # the post-purchase wait
    assert any(p >= 0.8 for p in pauses)  # the boon menu, at least its opening wait


@pytest.mark.parametrize("screen", ["Store", "SellTraitMenu", "Market"])
def test_the_run_loop_closes_a_shop_once_never_on_a_stale_frame(monkeypatch, tmp_path, screen):
    # Review (Codex, Grok): the dispatch itself; 104 predates the Esc.
    shop, clear = _scene("A_Combat24", 8, [screen]), _scene("A_Combat24", 8, [])
    calls, _ = _run_loop_on(monkeypatch, tmp_path, [(100, shop), (104, shop), (200, clear), (201, clear)])
    assert calls == ["esc"]  # one Esc, none on the stale frame, never interact


def test_a_shop_opened_once_per_visit_never_ends_the_run(monkeypatch, tmp_path):
    # Review (Codex): the budget keyed by room name outlived the visit.
    # First visit: opened six times (five reopenings, the most allowed); then
    # the House; second visit: six again. Carried over, the count would pass
    # the limit and end the run.
    frames, f = [], 0

    def visit(times):
        nonlocal f
        for _ in range(times):
            for scene in (_scene("A_PostBoss01", 14, ["SellTraitMenu"]), _scene("A_PostBoss01", 14, [])):
                f += 100
                frames.append((f, scene))

    visit(6)
    f += 100
    frames.append((f, _scene("DeathArea", None, [])))
    visit(6)
    calls, printed = _run_loop_on(monkeypatch, tmp_path, frames)
    assert calls.count("esc") == 12
    assert not any("keeps opening" in line for line in printed)


def test_a_shop_reopened_again_and_again_in_one_visit_ends_the_room(monkeypatch, tmp_path):
    frames, f = [], 0
    for _ in range(10):
        for scene in (_scene("A_Combat24", 8, ["Store"]), _scene("A_Combat24", 8, [])):
            f += 100
            frames.append((f, scene))
    calls, printed = _run_loop_on(monkeypatch, tmp_path, frames)
    # The first opening and five reopenings are closed; the sixth reopening is
    # closed too, then the run stops.
    assert calls.count("esc") == 7
    assert any("keeps opening" in line for line in printed)


def test_a_missed_esc_is_retried_without_spending_the_door_budget(monkeypatch, tmp_path):
    # Review (Codex): a fresh frame still showing the same shop is a missed
    # Esc, not a reopening.
    door = [{"x": 900, "y": 0, "lit": True, "reward": "Boon"}]
    shop = {**_scene("A_Combat24", 8, ["Store"]), "doors": door}
    clear = _scene("A_Combat24", 8, [])
    frames = [(100 * k, shop) for k in range(1, 8)] + [(900, clear), (1000, clear)]
    calls, printed = _run_loop_on(monkeypatch, tmp_path, frames)
    assert calls.count("esc") == 7
    # Neither the shop bounds nor the door budget (review); the fake game
    # exiting at the end is the only stop.
    assert not any("cannot reach a door" in line or ("stopping" in line and "shop" in line) for line in printed)


def test_a_shop_that_never_closes_stops_the_run(monkeypatch, tmp_path):
    shop = _scene("A_Combat24", 8, ["Store"])
    calls, printed = _run_loop_on(monkeypatch, tmp_path, [(100 * k, shop) for k in range(1, 20)])
    assert calls.count("esc") == 11  # the first Esc and ten retries
    assert any("does not close" in line for line in printed)


def test_a_last_retry_that_closes_the_shop_does_not_stop_the_run(monkeypatch, tmp_path):
    # Review (Codex): the bound was checked after the tenth retry was sent.
    shop, clear = _scene("A_Combat24", 8, ["Store"]), _scene("A_Combat24", 8, [])
    frames = [(100 * k, shop) for k in range(1, 12)] + [(1200, clear), (1300, clear)]
    calls, printed = _run_loop_on(monkeypatch, tmp_path, frames)
    assert calls.count("esc") == 11  # the first Esc and ten retries, the last one works
    assert not any("does not close" in line for line in printed)


def test_the_door_budget_starts_afresh_on_each_visit(monkeypatch, tmp_path):
    # Review (Codex, Grok): keyed by room name, failed door attempts outlived
    # the visit, so earlier escapes could end a later visit early.
    lit = {**_scene("A_Combat15", 5, []), "doors": [{"x": 900, "y": 0, "lit": True, "reward": "Boon"}]}
    frames, f = [], 0
    # The fake loop reads the last frame twice more before it ends: the second
    # visit makes five misses in all, the first five; carried over, ten.
    for scene in [lit] * 5 + [_scene("DeathArea", None, [])] + [lit] * 3:
        f += 100
        frames.append((f, scene))
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames)
    assert not any("cannot reach a door" in line for line in printed)
    # Exactly at the limit (review): the fake reads the last frame twice more,
    # so four lit frames are six misses and three are five.
    _, printed = _run_loop_on(monkeypatch, tmp_path, [(100 * k, lit) for k in range(1, 5)])
    assert any("cannot reach a door" in line for line in printed)  # six misses in one visit stop
    _, printed = _run_loop_on(monkeypatch, tmp_path, [(100 * k, lit) for k in range(1, 4)])
    assert not any("cannot reach a door" in line for line in printed)  # five do not


def test_a_shop_reopening_does_not_use_the_door_budget(monkeypatch, tmp_path):
    # Review (Codex): one reopening plus five door misses must not end a room
    # whose sixth door attempt would succeed.
    shop, clear = _scene("A_Combat15", 5, ["Store"]), _scene("A_Combat15", 5, [])
    lit = {**clear, "doors": [{"x": 900, "y": 0, "lit": True, "reward": "Boon"}]}
    # The fake loop reads the last frame twice more: three lit frames at the
    # end make five door misses in all.
    frames = [(100, shop), (200, clear), (300, shop), (400, clear), (500, lit), (600, lit), (700, lit)]
    calls, printed = _run_loop_on(monkeypatch, tmp_path, frames)
    assert calls.count("esc") == 2
    assert not any("stopping" in line and ("door" in line or "shop" in line) for line in printed)


def test_planned_walk_follows_a_walked_trail_round_a_wall_the_graph_crosses(monkeypatch):
    # Live 2026-11-28 (A_Combat08A): the graph linked across a low wall before
    # the door; the hero's walked trail went round it.
    import agent.macro.driver as driver
    from agent.macro import walkgraph
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 275) for x in range(25, 626, 50)])  # straight east, through the wall
    trail = [(25.0, 275.0)] + [(25.0, float(y)) for y in range(250, 24, -25)] \
        + [(float(x), 25.0) for x in range(50, 626, 25)] + [(625.0, float(y)) for y in range(50, 276, 25)]
    macro = Macro.__new__(Macro)
    position = [25.0, 275.0]
    macro.hero_xy = lambda: tuple(position)
    macro.obs = lambda: {"room": {"name": "Room"}}
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": edges})
    monkeypatch.setattr(driver.walkgraph, "load_trails", lambda: {"Room": [trail]})
    monkeypatch.setattr(driver.time, "monotonic", lambda: 0.0)
    tried = []

    def crosses_wall(a, b):
        # The wall: x from 250 to 300, below y = 100. Any walked segment that
        # enters it fails, not just a waypoint inside it (review).
        for k in range(21):
            px, py = a[0] + (b[0] - a[0]) * k / 20, a[1] + (b[1] - a[1]) * k / 20
            if 250 <= px <= 300 and py > 100:
                return True
        return False

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        tried.append(((position[0], position[1]), (x, y)))
        if crosses_wall(position, (x, y)):
            return False
        position[:] = [x, y]
        return True

    macro.walk_to = walk_to
    assert macro.walk_planned(625, 275, radius=30)
    assert position == [625, 275]
    assert not any(crosses_wall(a, b) for a, b in tried)  # never walked into the wall


def _trail_macro(monkeypatch, trails, edges, obs, walk_to):
    import agent.macro.driver as driver
    macro = Macro.__new__(Macro)
    macro.obs = lambda: obs
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": edges})
    monkeypatch.setattr(driver.walkgraph, "load_trails", lambda: {"Room": trails})
    monkeypatch.setattr(driver.time, "monotonic", lambda: 0.0)
    macro.walk_to = walk_to
    return macro


def test_a_trail_far_longer_than_the_way_is_not_followed(monkeypatch):
    # Review (Codex): a 34,688-unit trail used the whole budget.
    from agent.macro import walkgraph
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 25) for x in range(25, 526, 50)])
    detour = [(25.0, 25.0)] + [(25.0, float(y)) for y in range(50, 3001, 25)] + [(525.0, 3000.0)] \
        + [(525.0, float(y)) for y in range(2975, 24, -25)]
    position = [25.0, 25.0]
    went = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        went.append((round(x), round(y)))
        position[:] = [x, y]
        return True

    macro = _trail_macro(monkeypatch, [detour], edges, {"room": {"name": "Room", "biome": "Tartarus"}}, walk_to)
    macro.hero_xy = lambda: tuple(position)
    assert macro.walk_planned(525, 25, radius=30)
    assert max(y for _, y in went) < 100  # the straight graph way, not the 6000-unit trail


def test_a_trail_leg_that_cuts_past_an_armed_plate_is_not_walked(monkeypatch):
    # Review (Codex): two samples 104 from a plate, the walk between them closer.
    from agent.macro import walkgraph
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 400) for x in range(0, 401, 50)])  # a graph way well clear
    trail = [(0.0, 104.0), (200.0, 104.0), (400.0, 104.0)]  # hugging a plate at (200, 0)
    position = [0.0, 104.0]
    went = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        went.append((round(x), round(y)))
        position[:] = [x, y]
        return True

    obs = {"room": {"name": "Room", "biome": "Tartarus"},
           "traps": [{"name": "SpikeTrap", "x": 200.0, "y": 0.0, "disabled": False}]}
    macro = _trail_macro(monkeypatch, [trail], edges, obs, walk_to)
    macro.hero_xy = lambda: tuple(position)
    macro._walk_trail("Room", 400.0, 104.0, 30.0, 25.0)  # refused
    assert went == []


def test_trails_are_walked_backwards_only_where_floor_has_no_one_way_drops(monkeypatch):
    trail = [(float(x), 0.0) for x in range(400, -1, -25)]  # recorded west-going
    for biome, backwards in (("Tartarus", True), ("Asphodel", False)):
        position = [0.0, 0.0]
        went = []

        def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
            went.append((round(x), round(y)))
            position[:] = [x, y]
            return True

        macro = _trail_macro(monkeypatch, [trail], {}, {"room": {"name": "Room", "biome": biome}}, walk_to)
        macro.hero_xy = lambda: tuple(position)
        assert macro._walk_trail("Room", 400.0, 0.0, 30.0, 25.0) is backwards, biome


def test_a_stalled_trail_leaves_the_graph_time_and_the_only_trail_is_retried(monkeypatch):
    # Review (Antigravity): budget sharing, fallback on a stall, failed-anchor memory.
    import agent.macro.driver as driver
    from agent.macro import walkgraph
    walkgraph._FAILURES.clear()
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 400) for x in range(25, 626, 50)])
    trail = [(25.0, 400.0)] + [(float(x), 300.0) for x in range(65, 626, 40)]
    macro = Macro.__new__(Macro)
    position = [25.0, 400.0]
    macro.hero_xy = lambda: tuple(position)
    macro.obs = lambda: {"room": {"name": "Room", "biome": "Tartarus", "depth": 3}}
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": edges})
    monkeypatch.setattr(driver.walkgraph, "load_trails", lambda: {"Room": [trail]})
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    trail_tries = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        clock[0] += timeout if y == 300.0 else 0.1  # the trail's row stalls at its time limit
        if y == 300.0:
            trail_tries.append((x, y))
            return False
        position[:] = [x, y]
        return True

    macro.walk_to = walk_to
    assert macro.walk_planned(625, 400, radius=30, total_timeout=25.0)  # the graph still had time
    assert position == [625.0, 400.0] and clock[0] < 25.0
    first = len(trail_tries)
    # Within the cooldown, with no other trail, the stalled way is tried again
    # rather than given up for the visit (review: a passing enemy had blocked
    # the only corridor).
    position[:] = [25.0, 400.0]
    clock[0] += 1.0
    assert macro.walk_planned(625, 400, radius=30, total_timeout=25.0)
    assert len(trail_tries) > first
    # A new depth is a new visit: the stall memory is cleared (review).
    macro._failed_trail_cells[(999, 999)] = clock[0]
    macro.obs = lambda: {"room": {"name": "Room", "biome": "Tartarus", "depth": 4}}
    macro.walk_planned(625, 400, radius=30, total_timeout=25.0)
    assert (999, 999) not in macro._failed_trail_cells


def test_every_saved_trail_point_is_a_leg_so_corners_are_not_cut(monkeypatch):
    # The corner point (45, 0) is under 50 from the start; the next point is
    # over 80 away, so it is no anchor of its own.
    trail = [(0.0, 0.0), (45.0, 0.0), (45.0, -70.0), (45.0, -110.0), (45.0, -150.0), (45.0, -190.0),
             (45.0, -230.0), (45.0, -270.0)]
    position = [0.0, 0.0]
    went = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        went.append((round(x), round(y)))
        position[:] = [x, y]
        return True

    # Forward only (not Tartarus), so the stretch starts at the hero's own point.
    macro = _trail_macro(monkeypatch, [trail], {}, {"room": {"name": "Room", "biome": "Asphodel"}}, walk_to)
    macro.hero_xy = lambda: tuple(position)
    assert macro._walk_trail("Room", 45.0, -350.0, 30.0, 25.0)
    # The route ends at the first point within 120 of the goal; the corner
    # (45, 0) is walked (thinning to 50 skipped it), and the goal once.
    assert went == [(45, 0), (45, -70), (45, -110), (45, -150), (45, -190), (45, -230), (45, -350)]


def test_a_hazard_armed_on_the_next_leg_stops_the_trail(monkeypatch):
    import agent.macro.driver as driver
    trail = [(float(x), 0.0) for x in range(0, 401, 40)]
    position = [0.0, 0.0]
    went = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        went.append((round(x), round(y)))
        position[:] = [x, y]
        return True

    macro = _trail_macro(monkeypatch, [trail], {}, {"room": {"name": "Room", "biome": "Tartarus"}}, walk_to)
    macro.hero_xy = lambda: tuple(position)
    # Clear when the route is chosen; a hazard on the cell at x = 200 once he is at x = 120.
    monkeypatch.setattr(driver.walkgraph, "hazard_cells",
                        lambda obs: {driver.walkgraph.cell(200.0, 0.0)} if position[0] >= 120 else set())
    assert not macro._walk_trail("Room", 400.0, 0.0, 30.0, 25.0)
    assert max(x for x, _ in went) < 200


def test_walk_to_never_sends_a_step_or_sidestep_into_an_armed_plate(monkeypatch):
    # Review (Codex): a stall sidestep crossed a plate; an 8-way step off the
    # checked line entered the trigger.
    import agent.macro.driver as driver
    from agent.input import Action
    from agent.macro.rules import _SECTORS
    plate = (0.0, 120.0)  # south of the hero; the target is east, past a wall
    obs = {"hero": {"x": 0.0, "y": 0.0}, "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1],
                                                   "disabled": False}]}
    macro = Macro.__new__(Macro)
    macro.obs = lambda: obs
    sent = []

    class C:
        def apply(self, action):
            sent.append(action.movement)

        def tap(self, *a, **k):
            pass

    macro.c = C()
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.05)))
    assert not macro.walk_to(500.0, 0.0, radius=30, timeout=3.0)  # a wall: he never moves, so he sidesteps
    assert Action is not None and "down" not in sent  # the sidestep towards the plate was never sent
    for movement in filter(None, sent):
        k = _SECTORS.index(movement)
        import math
        end = (70 * math.cos(k * math.pi / 4), -70 * math.sin(k * math.pi / 4))
        assert math.dist(end, plate) > 100, movement


def test_a_trail_gets_the_whole_budget_when_the_graph_has_no_route(monkeypatch):
    # Review (Codex): half the budget cut a 1.1 s trail at 1.0 s with no graph
    # route to fall back on.
    import agent.macro.driver as driver
    trail = [(0.0, 0.0)] + [(float(x), 0.0) for x in range(40, 401, 40)]
    position = [0.0, 0.0]
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        clock[0] += 0.2
        if clock[0] > 100.0 + 2.0:
            return False
        position[:] = [x, y]
        return True

    macro = Macro.__new__(Macro)
    macro.obs = lambda: {"room": {"name": "Room", "biome": "Tartarus"}}
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"Room": {}})  # no graph route
    monkeypatch.setattr(driver.walkgraph, "load_trails", lambda: {"Room": [trail]})
    macro.hero_xy = lambda: tuple(position)
    macro.walk_to = walk_to
    clock[0] = 100.0
    # The route ends within 120 of the goal: seven legs and the approach at
    # 0.2 s each, 1.6 s, more than half the 2 s budget but within all of it.
    assert macro.walk_planned(400.0, 0.0, radius=30, total_timeout=2.0)


def test_a_stall_sidestep_with_a_moving_hero_never_enters_a_plate(monkeypatch):
    # Review (Codex): a plate 180 south passed the 70-unit check, but a 0.3 s
    # hold covers about 160 units.
    import math
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    plate = (0.0, 180.0)
    hero = {"x": 0.0, "y": 0.0}
    obs = {"hero": hero, "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}]}
    macro = Macro.__new__(Macro)
    macro.obs = lambda: obs
    macro.hero_xy = lambda: (hero["x"], hero["y"])
    held = [None]

    class C:
        def apply(self, action):
            held[0] = action.movement

        def tap(self, *a, **k):
            pass

    macro.c = C()
    clock = [0.0]
    closest = [math.inf]

    def sleep(s):
        s = max(s, 0.05)
        clock[0] += s
        if held[0] is not None:
            k = _SECTORS.index(held[0])
            dx, dy = math.cos(k * math.pi / 4), -math.sin(k * math.pi / 4)
            step = 540.0 * s  # about 27 units per 0.05 s frame
            hero["x"] = min(0.0, hero["x"] + dx * step)  # a wall east of x = 0
            hero["y"] += dy * step
        closest[0] = min(closest[0], math.dist((hero["x"], hero["y"]), plate))

    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    macro.walk_to(500.0, 0.0, radius=30, timeout=4.0)
    assert closest[0] > 100, closest[0]


def test_a_stalled_leg_does_not_block_another_route_from_the_same_start(monkeypatch):
    # Review (Codex): the whole anchor was blacklisted, so a stall towards a
    # pickup hid a valid trail to the exit.
    import agent.macro.driver as driver
    # Points 85 apart: the shared start is the only anchor within 80 of him.
    to_pickup = [(0.0, 0.0)] + [(0.0, float(y)) for y in range(85, 426, 85)]
    to_exit = [(0.0, 0.0)] + [(float(x), 0.0) for x in range(85, 426, 85)]
    position = [0.0, 0.0]
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    went = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        went.append((round(x), round(y)))
        if y >= 80:  # the pickup's way stalls at its second leg
            clock[0] += timeout
            return False
        position[:] = [x, y]
        return True

    macro = _trail_macro(monkeypatch, [to_pickup, to_exit], {}, {"room": {"name": "Room", "biome": "Tartarus"}},
                         walk_to)
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro.hero_xy = lambda: tuple(position)
    assert not macro._walk_trail("Room", 0.0, 425.0, 30.0, 100.0)
    position[:] = [0.0, 0.0]
    assert macro._walk_trail("Room", 425.0, 0.0, 30.0, 200.0)  # the exit trail is still offered
    assert went[-1] == (425, 0) and (85, 0) in went


def test_the_run_loop_resets_walking_memory_on_every_room_change(monkeypatch, tmp_path):
    # Review (Codex): a later visit at the same depth kept the old stalls.
    frames = [(100, _scene("A_Combat24", 8, [])), (200, _scene("DeathArea", None, [])),
              (300, _scene("A_Combat24", 8, []))]
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames)
    assert printed.count("new_visit") == 3


def test_a_combat_reset_timeout_in_the_run_loop_keeps_the_room_clip(monkeypatch, tmp_path):
    # Review (Codex, Grok): the timeout branch called rec.close(), which ended
    # the room's clip for the rest of the visit.
    import types
    calls = []

    class Env:
        def reset(self, seed=None):
            raise TimeoutError

    rec = types.SimpleNamespace(dir=tmp_path, start_visit=lambda room: calls.append("start_visit"),
                                end_visit=lambda: calls.append("end_visit"), cut_clip=lambda: calls.append("cut"),
                                start_episode=lambda i: calls.append("start_episode"),
                                abort_episode=lambda: calls.append("abort_episode"),
                                close=lambda: calls.append("close"), start_capture=lambda: None, poll=lambda: None)
    fight = _scene("A_Combat24", 8, [])
    fight["room"]["combat"] = True
    frames = [(100, fight), (200, _scene("A_Combat24", 8, []))]
    _run_loop_on(monkeypatch, tmp_path, frames, rec=rec, env=Env())
    assert "abort_episode" in calls and "close" not in calls and "end_visit" not in calls, calls


def test_the_run_loop_records_one_clip_per_room_visit_and_none_in_the_house(monkeypatch, tmp_path):
    # User (2026-11-28): clips run from entering a room to leaving it.
    import types
    calls = []
    rec = types.SimpleNamespace(dir=tmp_path, start_visit=lambda room: calls.append(("start", room)),
                                end_visit=lambda: calls.append(("end",)), cut_clip=lambda: calls.append(("cut",)),
                                start_capture=lambda: None, poll=lambda: None)
    house = _scene("DeathArea", None, [])
    house["room"]["house"] = True
    frames = [(100, _scene("A_Combat24", 8, [])), (150, _scene("A_Combat24", 8, [])),
              (200, _scene("A_Combat05", 9, [])), (250, _scene("A_Combat05", 9, [])), (300, house)]
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=rec)
    assert calls == [("start", "A_Combat24"), ("start", "A_Combat05"), ("end",)], (calls, printed)


def test_with_a_graph_route_the_trail_gets_only_half_the_budget(monkeypatch):
    # Review (Codex): pin the half-budget branch.
    import agent.macro.driver as driver
    from agent.macro import walkgraph
    edges: dict = {}
    walkgraph.add_path(edges, [(x, 400) for x in range(25, 626, 50)])
    trail = [(25.0, 400.0)] + [(float(x), 300.0) for x in range(65, 626, 40)]
    position = [25.0, 400.0]
    clock = [0.0]
    trail_ends = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        if y == 300.0:
            trail_ends.append(clock[0] + timeout)
            clock[0] += min(timeout, 2.0)  # each trail leg arrives after 2 s
            position[:] = [x, y]
            return timeout >= 2.0
        clock[0] += 0.1
        position[:] = [x, y]
        return True

    macro = _trail_macro(monkeypatch, [trail], edges, {"room": {"name": "Room", "biome": "Tartarus"}}, walk_to)
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro.hero_xy = lambda: tuple(position)
    macro.walk_planned(625, 400, radius=30, total_timeout=25.0)
    assert trail_ends and max(trail_ends) <= 12.5 + 1e-9  # never past half of the 25 s


def test_a_stalled_leg_is_avoided_for_a_while_when_another_route_exists(monkeypatch):
    import agent.macro.driver as driver
    to_a = [(0.0, 0.0)] + [(0.0, float(y)) for y in range(85, 426, 85)]  # stalls at its first leg
    to_b = [(0.0, 0.0)] + [(float(x), float(x)) for x in range(60, 301, 60)] + [(300.0, 425.0), (0.0, 425.0)]
    position = [0.0, 0.0]
    clock = [0.0]
    tried_a = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        if x == 0.0 and 0 < y < 425:
            tried_a.append(y)
            clock[0] += timeout
            return False
        position[:] = [x, y]
        return True

    macro = _trail_macro(monkeypatch, [to_a, to_b], {}, {"room": {"name": "Room", "biome": "Asphodel"}}, walk_to)
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro.hero_xy = lambda: tuple(position)
    assert not macro._walk_trail("Room", 0.0, 425.0, 30.0, clock[0] + 100.0)
    assert len(tried_a) == 1
    position[:] = [0.0, 0.0]
    clock[0] += 1.0  # within the cooldown: the other way
    macro._walk_trail("Room", 0.0, 425.0, 30.0, clock[0] + 100.0)
    assert len(tried_a) == 1
    position[:] = [0.0, 0.0]
    clock[0] += driver.TRAIL_FAIL_COOLDOWN  # after it: the short way again
    macro._walk_trail("Room", 0.0, 425.0, 30.0, clock[0] + 100.0)
    assert len(tried_a) == 2


def test_at_training_speed_each_walk_input_is_one_game_step(monkeypatch):
    # Review (Codex): at speed 3 a 0.05 s hold covered 81 units, past the
    # trap guard's 70-unit step.
    import math
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    for speed in (1.0, 3.0):
        plate = (0.0, 180.0)
        hero = {"x": 0.0, "y": 0.0}
        obs = {"hero": hero, "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}]}
        macro = Macro.__new__(Macro)
        macro.obs = lambda: obs
        macro.hero_xy = lambda: (hero["x"], hero["y"])
        macro._snapshot = lambda: (obs, None, speed, driver.time.monotonic())
        held = [None]

        class C:
            def apply(self, action):
                held[0] = action.movement

            def tap(self, *a, **k):
                pass

        macro.c = C()
        clock = [0.0]
        closest = [math.inf]

        def sleep(s):
            clock[0] += s
            if held[0] is not None:
                k = _SECTORS.index(held[0])
                step = 540.0 * speed * s  # game units per wall second at this speed
                hero["x"] = min(0.0, hero["x"] + math.cos(k * math.pi / 4) * step)  # a wall east of x = 0
                hero["y"] -= math.sin(k * math.pi / 4) * step
            closest[0] = min(closest[0], math.dist((hero["x"], hero["y"]), plate))

        monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(driver.time, "sleep", sleep)
        macro.walk_to(500.0, 0.0, radius=30, timeout=4.0)
        assert closest[0] > 100, (speed, closest[0])


def _plate_walk(monkeypatch, *, speeds, frame_every):
    """Walk east into a wall with a plate 180 south; the bridge reports a new
    frame (position and speed) only every `frame_every` sleeps, and the speed
    follows `speeds` (one per frame). Returns the closest the hero came."""
    import math
    import types
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    plate = (0.0, 180.0)
    true = {"x": 0.0, "y": 0.0}
    state = {"frame": 0, "sleeps": 0, "seen": dict(true)}

    def speed():
        return speeds[min(state["frame"], len(speeds) - 1)]

    def view():
        return {"hero": dict(state["seen"]),  # the bridge's view, possibly old
                "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}]}

    class Bridge:
        @property
        def latest_obs(self):
            return types.SimpleNamespace(frame=state["frame"], data={"speed": speed(), "obs": view()})

    macro = Macro.__new__(Macro)
    macro.bridge = Bridge()
    macro.obs = view
    macro.hero_xy = lambda: (state["seen"]["x"], state["seen"]["y"])
    held = [None]

    class C:
        def apply(self, action):
            held[0] = action.movement

        def tap(self, *a, **k):
            pass

    macro.c = C()
    clock = [0.0]
    closest = [math.inf]

    def sleep(s):
        clock[0] += s
        if held[0] is not None:
            k = _SECTORS.index(held[0])
            step = 540.0 * speed() * s
            true["x"] = min(0.0, true["x"] + math.cos(k * math.pi / 4) * step)  # a wall east of x = 0
            true["y"] -= math.sin(k * math.pi / 4) * step
        closest[0] = min(closest[0], math.dist((true["x"], true["y"]), plate))
        state["sleeps"] += 1
        if state["sleeps"] % frame_every == 0:
            state["frame"] += 1
            state["seen"] = dict(true)

    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    macro.walk_to(500.0, 0.0, radius=30, timeout=4.0)
    return closest[0]


def test_walk_inputs_wait_for_a_fresh_frame(monkeypatch):
    # Review (Codex): two delayed updates let three sidestep inputs use one
    # position, 91 from a plate with a 100 trigger.
    for speed in (1.0, 3.0):
        for every in (2, 3, 4, 6):  # the old walk came to 45-99 from the plate with these delays
            assert _plate_walk(monkeypatch, speeds=[speed], frame_every=every) > 100, (speed, every)


def test_walk_input_length_follows_the_speed_of_each_frame(monkeypatch):
    # Review (Codex): a 1x to 3x change in mid-walk kept 1x inputs.
    assert _plate_walk(monkeypatch, speeds=[1.0] * 5 + [3.0], frame_every=1) > 100


def test_an_empty_trap_view_ends_a_kept_way_off():
    from agent.macro.driver import _off_traps
    state = {"sector": 3, "robust": True, "held": [(0.0, 0.0)]}
    assert _off_traps("up", {"traps": []}, 0.0, 0.0, state) == "up"
    assert state == {}


def test_a_sidestep_is_held_through_fresh_frames_not_released_each_input(monkeypatch):
    # Review (Antigravity): releasing after every input made him stop and
    # re-accelerate (ZagreusStop) and cut the sidestep short.
    import types
    import agent.macro.driver as driver
    state = {"frame": 0}

    class Bridge:
        @property
        def latest_obs(self):
            state["frame"] += 1  # always a new frame
            return types.SimpleNamespace(frame=state["frame"],
                                         data={"speed": 1.0, "obs": {"hero": {"x": 0.0, "y": 0.0}}})

    macro = Macro.__new__(Macro)
    macro.bridge = Bridge()
    macro.obs = lambda: {"hero": {"x": 0.0, "y": 0.0}}  # pinned against a wall
    sent = []

    class C:
        def apply(self, action):
            sent.append(action.movement)

        def tap(self, *a, **k):
            pass

    macro.c = C()
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.01)))
    macro.walk_to(500.0, 0.0, radius=30, timeout=2.0)
    assert None not in sent[:-1]  # only the final release in finally
    # It did sidestep: lateral inputs on consecutive fresh frames, no neutral
    # input between them (review).
    lateral = [k for k, m in enumerate(sent) if m in ("up", "down")]
    assert len(lateral) >= 2 and any(b == a + 1 for a, b in zip(lateral, lateral[1:]))


def test_a_frame_arriving_between_reads_is_not_used_twice(monkeypatch):
    # Review (Codex): frame and position were read apart; a frame published
    # between the reads was used for two inputs.
    import types
    import agent.macro.driver as driver
    state = {"frame": 10, "published": False}

    def message():
        return types.SimpleNamespace(frame=state["frame"],
                                     data={"speed": 3.0, "obs": {"hero": {"x": 0.0, "y": 0.0}, "f": state["frame"]}})

    class Bridge:
        @property
        def latest_obs(self):
            return message()

        def policy_obs(self):
            if not state["published"]:  # frame 11 arrives between the two reads, once
                state["published"] = True
                state["frame"] = 11
            return message().data["obs"]

    macro = Macro.__new__(Macro)
    macro.bridge = Bridge()
    macro.c = types.SimpleNamespace(apply=lambda action: None, tap=lambda *a, **k: None)
    used = []
    real = driver._off_traps
    monkeypatch.setattr(driver, "_off_traps", lambda m, o, *a: used.append(o.get("f")) or real(m, o, *a))
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.01)))
    macro.walk_to(500.0, 0.0, radius=30, timeout=0.3)
    assert used and len(used) == len(set(used)), used  # no frame decided two inputs


@pytest.mark.parametrize("speed, period", [(1.0, 0.06), (1.0, 0.0667), (3.0, 0.0215)])
def test_walking_is_not_released_when_frames_come_on_their_normal_cadence(monkeypatch, speed, period):
    # Review (Antigravity): at speed 1 frames come every 50-67 ms and at speed
    # 3 every 21.5 ms against 16.7 ms inputs; releasing on the first late
    # check made him stop and re-accelerate on most steps.
    import types
    import agent.macro.driver as driver
    clock = [0.0]

    class Bridge:
        @property
        def latest_obs(self):
            frame = int(clock[0] / period)
            return types.SimpleNamespace(frame=frame, data={"speed": speed, "obs": {
                "hero": {"x": 540.0 * speed * clock[0], "y": 0.0}}})  # walking east, unobstructed

    macro = Macro.__new__(Macro)
    macro.bridge = Bridge()
    sent = []

    class C:
        def apply(self, action):
            sent.append(action.movement)

        def tap(self, *a, **k):
            pass

    macro.c = C()
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.001)))
    macro.walk_to(100000.0, 0.0, radius=30, timeout=1.0)
    assert sent and None not in sent[:-1], (speed, period, sent.count(None))  # only the final release


def test_a_sidestep_stops_when_the_target_prompt_appears(monkeypatch):
    # Review (Codex): the sidestep ignored until() and the arrival radius, and
    # could carry him past a use prompt seen for one frame.
    import types
    import agent.macro.driver as driver
    state = {"frame": 0, "y": 0.0}

    class Bridge:
        @property
        def latest_obs(self):
            state["frame"] += 1
            return types.SimpleNamespace(frame=state["frame"],
                                         data={"speed": 1.0, "obs": {"hero": {"x": 0.0, "y": state["y"]}}})

    macro = Macro.__new__(Macro)
    macro.bridge = Bridge()
    sent = []

    class C:
        def apply(self, action):
            sent.append(action.movement)
            if action.movement in ("up", "down"):
                state["y"] += 20.0 if action.movement == "down" else -20.0

        def tap(self, *a, **k):
            pass

    macro.c = C()
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.01)))
    prompt = lambda obs: abs(obs["hero"]["y"]) >= 20.0  # noqa: E731 - on the frame after one sidestep input
    assert macro.walk_to(500.0, 0.0, radius=30, timeout=3.0, until=prompt)
    assert sum(m in ("up", "down") for m in sent) == 1  # stopped at once


def test_a_held_key_never_carries_him_past_the_checked_step_since_its_frame(monkeypatch):
    # Review (Codex): the grace was timed from the key press, not from the
    # frame's capture; with a 20 ms old frame and a hitch at 3x he could walk
    # 73 units past the observed position, beyond the guard's 70.
    import types
    import agent.macro.driver as driver
    speed, age, period, rate = 3.0, 0.035, 0.05, 1620.0  # 3x walk; frames every 50 ms (hitches), read 35 ms late
    clock = [0.0]
    used = [0.0]  # x of the frame the held key was decided on
    worst = [0.0]
    moving = []  # (start, end) times the key was held

    def latest_frame():
        return max(0, int((clock[0] - age) / period))

    class Bridge:
        @property
        def latest_obs(self):
            f = latest_frame()
            return types.SimpleNamespace(frame=f, t=FAKE_WALL - (clock[0] - f * period),
                                         data={"speed": speed, "obs": {"hero": {"x": history_x(f * period),
                                                                                "y": 0.0}}})

    def history_x(t):
        # True x at time t: walking east at `rate` while the key was held.
        x = 0.0
        for a, b in moving:
            if a >= t:
                break
            x += rate * (min(t, b if b is not None else t) - a)
        return x

    macro = Macro.__new__(Macro)
    macro.bridge = Bridge()

    class C:
        def apply(self, action):
            now = clock[0]
            if moving and moving[-1][1] is None and action.movement != "right":
                moving[-1] = (moving[-1][0], now)
            if action.movement == "right" and not (moving and moving[-1][1] is None):
                moving.append((now, None))
            if action.movement is not None:
                used[0] = macro.bridge.latest_obs.data["obs"]["hero"]["x"]

        def tap(self, *a, **k):
            pass

    macro.c = C()

    def sleep(s):
        clock[0] += max(s, 0.001)
        if moving and moving[-1][1] is None:
            worst[0] = max(worst[0], history_x(clock[0]) - used[0])

    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    macro.walk_to(100000.0, 0.0, radius=30, timeout=1.0)
    assert 0 < worst[0] <= 70.0, worst[0]


def test_pickup_tries_start_afresh_on_each_room_visit():
    # Live 2026-11-28 (ppo-v11-c2): the opening room's boon has the same id
    # every escape; tries keyed by (room, id) ran out after a few escapes and
    # the boon was never collected again.
    macro = Macro.__new__(Macro)
    boon = {"kind": "loot", "name": "AphroditeUpgrade", "id": 2000110, "blocking": True, "x": 100.0, "y": 0.0}
    macro.obs = lambda: {"room": {"name": "RoomOpening", "depth": 1}, "pickups": [boon], "screens": []}
    walks = []
    macro.walk_with_detours = lambda *a, **k: walks.append(1) or True
    macro.interact = lambda: None
    import agent.macro.driver as driver
    driver.time.sleep, real_sleep = (lambda s: None), driver.time.sleep
    try:
        for _ in range(10):  # ten escapes, one successful pickup each
            macro.new_visit()
            macro.collect_pickups()
    finally:
        driver.time.sleep = real_sleep
    assert len(walks) == 10


@pytest.mark.parametrize("period, rate", [(0.058, 1620.0), (0.035, 1620.0), (0.035, 2280.0)])
def test_a_held_key_stays_inside_the_guard_step_with_transport_delay(monkeypatch, period, rate):
    # Review (Codex): the hold was timed from Python's receipt, after the game
    # captured and sent the frame; 8 ms of transport and a 50 ms hitch at 3x
    # carried him 77.8 units from the checked position.
    import types
    import agent.macro.driver as driver
    speed, transport = 3.0, 0.008  # held continuously across frames at 35 ms (review); 2280 is a boon walk
    clock = [0.0]
    used = [0.0]
    worst = [0.0]
    moving = []

    def history_x(t):
        x = 0.0
        for a, b in moving:
            if a >= t:
                break
            x += rate * (min(t, b if b is not None else t) - a)
        return x

    def latest():
        f = max(0, int((clock[0] - transport) / period))
        received = f * period + transport
        return types.SimpleNamespace(frame=f, t=FAKE_WALL - (clock[0] - received),
                                     data={"speed": speed, "obs": {"hero": {"x": history_x(f * period), "y": 0.0}}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()

    class C:
        def apply(self, action):
            now = clock[0]
            if moving and moving[-1][1] is None and action.movement != "right":
                moving[-1] = (moving[-1][0], now)
            if action.movement == "right" and not (moving and moving[-1][1] is None):
                moving.append((now, None))
            if action.movement is not None:
                used[0] = latest().data["obs"]["hero"]["x"]

        def tap(self, *a, **k):
            pass

    macro.c = C()

    def sleep(s):
        clock[0] += max(s, 0.001)
        if moving and moving[-1][1] is None:
            worst[0] = max(worst[0], history_x(clock[0]) - used[0])

    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    macro.walk_to(100000.0, 0.0, radius=30, timeout=1.0)
    # Open floor, no trap in view: a held key may outrun the last frame by the
    # unchecked distance plus transport, but never past the reach that
    # _reach_hits assumes when it decides whether a trap is in range.
    assert 0 < worst[0] <= driver.WALK_REACH, worst[0]


def test_a_trail_walk_does_not_reset_pickup_tries_within_a_visit(monkeypatch):
    # Review (Codex): the first trail lookup of a visit reset pickup tries,
    # allowing a seventh walk to a pickup capped at six.
    import agent.macro.driver as driver
    macro = Macro.__new__(Macro)
    macro.new_visit()
    macro._pickup_tries[("Room", 7)] = 6
    macro.obs = lambda: {"room": {"name": "Room", "depth": 2, "biome": "Tartarus"}}
    macro.hero_xy = lambda: (0.0, 0.0)
    monkeypatch.setattr(driver.walkgraph, "load_trails", lambda: {"Room": [[(0.0, 0.0), (40.0, 0.0), (80.0, 0.0)]]})
    macro.walk_to = lambda *a, **k: True
    macro._walk_trail("Room", 80.0, 0.0, 30.0, driver.time.monotonic() + 10.0)
    assert macro._pickup_tries == {("Room", 7): 6}


def test_until_follows_the_frame_the_walk_acts_on():
    # Review (Codex): until() must read the acted frame, not a second snapshot.
    import types
    state = {"reads": 0}

    def latest():
        state["reads"] += 1
        return types.SimpleNamespace(frame=state["reads"], data={"speed": 1.0, "obs": {
            "hero": {"x": 0.0, "y": 0.0}, "prompt": state["reads"] == 1}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()
    sent = []
    macro.c = types.SimpleNamespace(apply=lambda action: sent.append(action.movement), tap=lambda *a, **k: None)
    assert macro.walk_to(500.0, 0.0, radius=30, timeout=1.0, until=lambda obs: obs.get("prompt"))
    assert all(m is None for m in sent)  # stopped on the first frame, no step taken


def _tick_bridge(clock, gaps, reader_delay, hero_x):
    """A bridge whose frames follow the game's 60 Hz ticks at speed 3
    (gaps cycling through `gaps`), read `reader_delay` s after capture."""
    import itertools
    import types
    times, t = [0.0], 0.0
    for gap in itertools.islice(itertools.cycle(gaps), 2000):
        t += gap
        times.append(t)

    def latest():
        f = max(k for k, c in enumerate(times) if c + reader_delay <= clock[0] or k == 0)
        return types.SimpleNamespace(frame=f, t=FAKE_WALL - (clock[0] - (times[f] + reader_delay)),
                                     data={"speed": 3.0, "obs": {"hero": {"x": hero_x(times[f]), "y": 0.0}}})

    return type("Bridge", (), {"latest_obs": property(lambda self: latest())})()


def test_at_speed_3_tick_jitter_neither_stutters_a_walk_nor_hides_a_wall(monkeypatch):
    # Review (Antigravity): at speed 3 frames come 16.7 or 33.3 ms apart;
    # releases on that jitter reset the stall clock, so walking into a wall
    # never triggered a sidestep.
    import agent.macro.driver as driver
    gaps = [1 / 60, 1 / 60, 1 / 60, 2 / 60]
    for wall in (False, True):
        clock = [0.0]
        macro = Macro.__new__(Macro)
        macro.bridge = _tick_bridge(clock, gaps, 0.003, lambda t: 0.0 if wall else 1620.0 * t)
        sent = []
        macro.c = type("C", (), {"apply": lambda self, a: sent.append(a.movement), "tap": lambda self, *a, **k: None})()
        monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.001)))
        macro.walk_to(100000.0, 0.0, radius=30, timeout=2.0)
        if wall:
            assert any(m in ("up", "down") for m in sent)  # the wall was noticed: a sidestep
        else:
            assert None not in sent[:-1]  # no release while walking freely


@pytest.mark.parametrize("wall, long_gap", [(True, 0.045), (False, 0.15)])
def test_brief_releases_keep_the_wall_clock_and_long_ones_reset_it(monkeypatch, wall, long_gap):
    # Review (Antigravity): exercise the 0.1 s (game time) release guard.
    # Against a wall, 45 ms gaps (a brief release) must still lead to a
    # sidestep; walking freely, a 150 ms hitch must not be read as a wall.
    import agent.macro.driver as driver
    gaps = [1 / 60, 1 / 60, long_gap]
    clock = [0.0]
    macro = Macro.__new__(Macro)
    macro.bridge = _tick_bridge(clock, gaps, 0.003, lambda t: 0.0 if wall else 1620.0 * t)
    sent = []
    macro.c = type("C", (), {"apply": lambda self, a: sent.append(a.movement), "tap": lambda self, *a, **k: None})()
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.001)))
    macro.walk_to(100000.0, 0.0, radius=30, timeout=2.0)
    sidestepped = any(m in ("up", "down") for m in sent)
    assert sidestepped is wall


@pytest.mark.parametrize("speed, rate", [(1.0, 756.0), (3.0, 2268.0)])
def test_a_turn_near_a_plate_with_late_frames_stays_out_of_its_trigger(monkeypatch, speed, rate):
    # Review (Codex): at 3x with 8 ms transport and captures 0, 39 and 94 ms,
    # a turn decided on an old frame while the previous key still moved him
    # passed 94 from a plate with a 100 trigger. Here he walks north-east past
    # a plate with late, irregular frames; he must never enter its trigger.
    import math
    import types
    import agent.macro.driver as driver
    plate = (260.0, 60.0)
    clock = [0.0]
    pos = [0.0, 0.0]
    held = [None]
    trail = [(0.0, 0.0, 0.0)]  # (time, x, y)
    captures = [0.0]
    gaps = [0.039, 0.055, 0.021, 0.047]
    k = 0
    while captures[-1] < 10.0:
        captures.append(captures[-1] + gaps[k % len(gaps)])
        k += 1
    transport = 0.008
    closest = [math.inf]

    def pos_at(t):
        best = trail[0]
        for row in trail:
            if row[0] <= t:
                best = row
        return best[1], best[2]

    def latest():
        f = max(i for i, c in enumerate(captures) if c + transport <= clock[0] or i == 0)
        x, y = pos_at(captures[f])
        return types.SimpleNamespace(frame=f, t=FAKE_WALL - (clock[0] - (captures[f] + transport)),
                                     data={"speed": speed, "obs": {"hero": {"x": x, "y": y}, "traps": [
                                         {"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}]}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()
    macro.c = type("C", (), {"apply": lambda self, a: held.__setitem__(0, a.movement),
                             "tap": lambda self, *a, **kw: None})()
    from agent.macro.rules import _SECTORS

    def sleep(dt):
        dt = max(dt, 0.001)
        steps = max(1, int(dt / 0.001))
        for _ in range(steps):
            clock[0] += dt / steps
            if held[0] is not None:
                j = _SECTORS.index(held[0])
                pos[0] += math.cos(j * math.pi / 4) * rate * dt / steps
                pos[1] -= math.sin(j * math.pi / 4) * rate * dt / steps
            trail.append((clock[0], pos[0], pos[1]))
            closest[0] = min(closest[0], math.dist(pos, plate))

    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    macro.walk_to(700.0, -60.0, radius=40, timeout=6.0)
    assert closest[0] > 100, closest[0]


def _plate_world(monkeypatch, *, speed, rate, captures_every, transport, plate, start=(0.0, 0.0), traps=True,
                 clock0=0.0, read_lag=0.0, updates=None, release_lag=0.0, sampled=False, direction=None):
    """A fake game: the hero moves while a key is held; frames are captured
    every `captures_every` s and received `transport` s later, and the reader
    sees each one `read_lag` s after its receipt. With `updates` (per second)
    he moves only on game updates, a whole update's distance whenever a key
    was held at any time since the last one (the worst case for a short
    pulse, review); with `sampled`, only if a key is down at the update
    itself (a short press between updates registers nothing, as measured
    live). A key release takes effect `release_lag` s after it is sent. Returns (macro, state) with state["closest"] to the plate and
    state["pos"]."""
    import math
    import types
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    if direction is None:
        def direction(sector):
            return math.cos(sector * math.pi / 4), -math.sin(sector * math.pi / 4)

    state = {"clock": clock0, "pos": list(start), "held": None, "closest": math.inf, "trail": [(0.0,) + tuple(start)],
             "speed": speed, "rate": rate}

    def pos_at(t):
        best = state["trail"][0]
        for row in state["trail"]:
            if row[0] <= t:
                best = row
            else:
                break
        return best[1], best[2]

    def latest():
        f = max(0, int((state["clock"] - transport - read_lag) / captures_every))
        x, y = pos_at(f * captures_every)
        rows = [{"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}] if traps else []
        return types.SimpleNamespace(
            frame=f, t=FAKE_WALL - (state["clock"] - (f * captures_every + transport)),
            data={"speed": state["speed"], "obs": {"hero": {"x": x, "y": y}, "traps": rows}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()

    def apply(_self, a):
        if a.movement is None and release_lag and state["held"] is not None:
            state.setdefault("release_at", state["clock"] + release_lag)
        else:
            state.pop("release_at", None)
            state["held"] = a.movement

    macro.c = type("C", (), {"apply": apply, "tap": lambda self, *a, **kw: None})()

    def sleep(dt):
        dt = max(dt, 0.001)
        n = max(1, int(dt / 0.001))
        for _ in range(n):
            state["clock"] += dt / n
            if state.get("release_at") is not None and state["clock"] >= state["release_at"]:
                state["held"] = None
                state.pop("release_at")
            if updates is None:
                if state["held"] is not None:
                    k = _SECTORS.index(state["held"])
                    state["pos"][0] += direction(k)[0] * state["rate"] * dt / n
                    state["pos"][1] += direction(k)[1] * state["rate"] * dt / n
            else:
                if state["held"] is not None:
                    state["since"] = state["held"]
                tick = int(state["clock"] * updates)
                if tick > state.setdefault("tick", int(clock0 * updates)):
                    state["tick"] = tick
                    moving = state["held"] if sampled else state.get("since")
                    if moving is not None:
                        k = _SECTORS.index(moving)
                        state["pos"][0] += direction(k)[0] * state["rate"] / updates
                        state["pos"][1] += direction(k)[1] * state["rate"] / updates
                    state["since"] = state["held"]
            state["trail"].append((state["clock"], state["pos"][0], state["pos"][1]))
            state["closest"] = min(state["closest"], math.dist(state["pos"], plate))

    monkeypatch.setattr(driver.time, "monotonic", lambda: state["clock"])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    return macro, state


def test_confirmed_steps_decide_only_from_a_rest_frame_whatever_the_transport(monkeypatch):
    # Review (Codex): at 3x with 34 ms transport and 16.7 ms captures, two
    # frames after the release were still captured before it (86 from a plate).
    for transport in (0.008, 0.034, 0.06):
        macro, state = _plate_world(monkeypatch, speed=3.0, rate=1620.0, captures_every=1 / 60,
                                    transport=transport, plate=(300.0, 110.0))
        macro.walk_to(600.0, 0.0, radius=40, timeout=8.0)
        assert state["closest"] > 100, (transport, state["closest"])
        assert state["pos"][0] > 500, (transport, state["pos"])  # and he gets past it


def test_a_long_walk_beside_traps_out_of_reach_is_not_slowed(monkeypatch):
    # Review (Codex): confirming every step near any trap timed out a
    # 2,400-unit trap-lined pickup approach.
    macro, state = _plate_world(monkeypatch, speed=1.0, rate=540.0, captures_every=1 / 15, transport=0.005,
                                plate=(1200.0, 300.0))  # 300 to the side of a straight walk east (190 from its edge)
    assert macro.walk_to(2400.0, 0.0, radius=40, timeout=10.0)
    assert state["clock"] < 4.8, state["clock"]  # 2400 / 540 = 4.44 s; confirmed steps took 5.8


def test_an_old_frame_does_not_start_a_confirmed_step(monkeypatch):
    # Review (Codex): a 1.05 s old first frame still issued a pulse.
    import types
    import agent.macro.driver as driver
    sent = []
    msg = types.SimpleNamespace(frame=1, t=FAKE_WALL - 1.05, data={"speed": 1.0, "obs": {
        "hero": {"x": 0.0, "y": 0.0}, "traps": [{"name": "SpikeTrap", "x": 150.0, "y": 0.0, "disabled": False}]}})
    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: msg)})()
    macro.c = types.SimpleNamespace(apply=lambda a: sent.append(a.movement), tap=lambda *a, **k: None)
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.01)))
    macro.walk_to(300.0, 0.0, radius=40, timeout=0.5)  # straight at the trap: a confirmed step (review)
    assert all(m is None for m in sent)


@pytest.mark.parametrize("speed, rate", [(1.0, 540.0), (3.0, 1620.0)])
def test_a_wall_near_a_trap_is_sidestepped_far_enough_to_pass(monkeypatch, speed, rate):
    # Review (Antigravity): near traps a 0.3 s sidestep allowed one or two
    # confirmed steps (about 54 units), and he ping-ponged on a 120-unit wall.
    import math
    import types
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    plate = (100.0, 260.0)  # south of the wall's open end: a sidestep south comes within reach of it
    state = {"clock": 0.0, "pos": [0.0, 0.0], "held": None, "frame": 0, "closest": math.inf}

    def blocked(x, y):
        return 80.0 <= x <= 100.0 and -400.0 <= y <= 60.0  # a wall across the way; only the south end is open

    def latest():
        state["frame"] = int(state["clock"] / (0.05 / speed))
        return types.SimpleNamespace(frame=state["frame"], t=FAKE_WALL, data={"speed": speed, "obs": {
            "hero": {"x": state["pos"][0], "y": state["pos"][1]},
            "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}]}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()
    macro.c = type("C", (), {"apply": lambda self, a: state.__setitem__("held", a.movement),
                             "tap": lambda self, *a, **kw: None})()

    def sleep(dt):
        dt = max(dt, 0.001)
        n = max(1, int(dt / 0.001))
        for _ in range(n):
            state["clock"] += dt / n
            if state["held"] is not None:
                k = _SECTORS.index(state["held"])
                nx = state["pos"][0] + math.cos(k * math.pi / 4) * rate * dt / n
                ny = state["pos"][1] - math.sin(k * math.pi / 4) * rate * dt / n
                if not blocked(nx, ny):
                    state["pos"] = [nx, ny]
            state["closest"] = min(state["closest"], math.dist(state["pos"], plate))

    monkeypatch.setattr(driver.time, "monotonic", lambda: state["clock"])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    assert macro.walk_to(300.0, 0.0, radius=40, timeout=10.0), state["pos"]
    assert state["closest"] > 100


def test_rest_frames_from_before_the_press_do_not_authorise_the_next_step(monkeypatch):
    # Review (Codex): at 3x with 34 ms transport, two still frames captured
    # before the key went down authorised a second pulse after he had moved
    # 37.8 units; with a plate at (152, -62) he came 97.9 from its centre.
    # In this fake, deciding on pre-press frames carries him to 102.2 from a
    # plate at (210, -100); deciding only on post-step frames keeps the
    # guard's own margin (over 105).
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=1620.0, captures_every=1 / 60,
                                transport=0.034, plate=(210.0, -100.0))
    macro.walk_to(600.0, 0.0, radius=40, timeout=8.0)
    assert state["closest"] > 105, state["closest"]


# 110 ms constant delivery is beyond SETTLE_LATENCY (out of spec: a walk then
# steers on stale positions and circles its target, Codex).
@pytest.mark.parametrize("transport", [0.034, 0.06])
def test_long_delivery_delays_never_authorise_a_step_on_pre_key_up_frames(monkeypatch, transport):
    # Review (Codex): with 110 ms delivery at 3x all six "blocked" frames
    # preceded the press and a second pulse brought him 97.9 from a plate at
    # (152, -62). Settling now counts only frames received SETTLE_LATENCY
    # after the key-up.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=1620.0, captures_every=1 / 60,
                                transport=transport, plate=(152.0, -62.0))
    assert macro.walk_to(600.0, 0.0, radius=40, timeout=10.0), (transport, state["pos"])
    import math
    assert math.dist(state["pos"], (600.0, 0.0)) <= 40 + 1620.0 * 0.05, state["pos"]  # really there (review)
    assert state["closest"] > 100, (transport, state["closest"])


@pytest.mark.parametrize("speed, rate", [(1.0, 540.0), (3.0, 1620.0)])
def test_a_sidestep_that_comes_within_reach_of_a_trap_settles_and_goes_on(monkeypatch, speed, rate):
    # Review (Antigravity): at 3x a sidestep that came within a trap's reach
    # settled for 0.12 s but its 0.1 s budget had already run out, so it never
    # took a step and ping-ponged on the wall until the timeout.
    import math
    import types
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    plate = (100.0, 300.0)
    state = {"clock": 0.0, "pos": [0.0, 0.0], "held": None, "closest": math.inf}

    def blocked(x, y):
        return 80.0 <= x <= 100.0 and y <= 120.0  # a wall whose only open end is towards the plate

    def latest():
        f = int(state["clock"] / (0.05 / speed))
        return types.SimpleNamespace(frame=f, t=FAKE_WALL, data={"speed": speed, "obs": {
            "hero": {"x": state["pos"][0], "y": state["pos"][1]},
            "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}]}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()
    macro.c = type("C", (), {"apply": lambda self, a: state.__setitem__("held", a.movement),
                             "tap": lambda self, *a, **kw: None})()

    def sleep(dt):
        dt = max(dt, 0.001)
        n = max(1, int(dt / 0.001))
        for _ in range(n):
            state["clock"] += dt / n
            if state["held"] is not None:
                k = _SECTORS.index(state["held"])
                nx = state["pos"][0] + math.cos(k * math.pi / 4) * rate * dt / n
                ny = state["pos"][1] - math.sin(k * math.pi / 4) * rate * dt / n
                if not blocked(nx, ny):
                    state["pos"] = [nx, ny]
            state["closest"] = min(state["closest"], math.dist(state["pos"], plate))

    monkeypatch.setattr(driver.time, "monotonic", lambda: state["clock"])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    assert macro.walk_to(300.0, 0.0, radius=40, timeout=10.0), state["pos"]
    assert state["closest"] > 100


@pytest.mark.parametrize("speed, rate, every, transport, bound", [
    (1.0, 540.0, 0.05, 0.01, 0.07), (3.0, 1620.0, 1 / 60, 0.06, 0.1)])
def test_press_to_motion_latency_is_the_first_moving_frame(monkeypatch, speed, rate, every, transport, bound):
    # Review (Antigravity): timed at the settle's end it read 0.25 s for a
    # 0.06 s delivery. The first moving frame arrives within one capture
    # interval plus the delivery delay of the press.
    macro, state = _plate_world(monkeypatch, speed=speed, rate=rate, captures_every=every, transport=transport,
                                plate=(300.0, 110.0))
    macro.walk_to(600.0, 0.0, radius=40, timeout=10.0)
    assert macro.press_latency and all(0 < x <= bound for x in macro.press_latency), macro.press_latency[:5]


def test_travel_while_a_frame_is_in_flight_counts_towards_a_trap(monkeypatch):
    # Review (Codex): at 3x and 2268 units/s, frames every 35 ms delivered
    # 60 ms late, a held key carried him to 75.5 from a plate at (291, 0): the
    # reach check left out travel while the frame was in flight.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.035, transport=0.06,
                                plate=(291.0, 0.0))
    macro.walk_to(600.0, 0.0, radius=40, timeout=10.0)
    assert state["closest"] > 100, state["closest"]


def test_a_reader_pause_does_not_let_old_frames_settle_a_step(monkeypatch):
    # Review (Codex): the reader paused from 6 to 141 ms after the first press,
    # then drained queued frames every 3 ms; two pre-press frames authorised a
    # second pulse, 96.4 from a plate at (172, 0).
    import math
    import types
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    speed, rate, every = 3.0, 2268.0, 1 / 60
    plate = (172.0, 0.0)
    # Standing for 0.5 s first, so the frames in flight at the first press
    # are steady-state captures from before it (review).
    st = {"clock": 0.5, "pos": [0.0, 0.0], "held": None, "closest": math.inf, "trail": [(0.0, 0.0, 0.0)],
          "first_press": None, "delivered": 0, "drain_at": None}

    def pos_at(t):
        best = st["trail"][0]
        for row in st["trail"]:
            if row[0] <= t:
                best = row
            else:
                break
        return best[1], best[2]

    transport = 0.06  # frames are delivered 60 ms after capture, so pre-press frames are in flight (review)

    def latest():
        now = st["clock"]
        captured = max(0, int((now - transport) / every))
        fp = st["first_press"]
        if fp is not None and fp + 0.006 <= now < fp + 0.141:
            pass  # the reader is paused: nothing new delivered
        elif fp is not None and now >= fp + 0.141 and st["delivered"] < captured:
            # draining the backlog one frame per 3 ms
            if st["drain_at"] is None or now >= st["drain_at"] + 0.003:
                st["delivered"] += 1
                st["drain_at"] = now
        else:
            st["delivered"] = captured
        f = st["delivered"]
        x, y = pos_at(f * every)
        return types.SimpleNamespace(frame=f, t=FAKE_WALL, data={"speed": speed, "obs": {
            "hero": {"x": x, "y": y}, "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1],
                                                 "disabled": False}]}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()

    def apply(a):
        if a.movement is not None and st["first_press"] is None:
            st["first_press"] = st["clock"]
        st["held"] = a.movement

    macro.c = type("C", (), {"apply": lambda self, a: apply(a), "tap": lambda self, *a, **kw: None})()

    def sleep(dt):
        dt = max(dt, 0.001)
        n = max(1, int(dt / 0.001))
        for _ in range(n):
            st["clock"] += dt / n
            if st["held"] is not None:
                k = _SECTORS.index(st["held"])
                st["pos"][0] += math.cos(k * math.pi / 4) * rate * dt / n
                st["pos"][1] -= math.sin(k * math.pi / 4) * rate * dt / n
            st["trail"].append((st["clock"], st["pos"][0], st["pos"][1]))
            st["closest"] = min(st["closest"], math.dist(st["pos"], plate))

    monkeypatch.setattr(driver.time, "monotonic", lambda: st["clock"])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    macro.walk_to(600.0, 0.0, radius=40, timeout=6.0)
    assert st["closest"] > 100, st["closest"]


def test_turning_after_an_overshoot_does_not_step_onto_a_plate(monkeypatch):
    # Review (Codex): at 3x with 60 Hz frames delivered 60 ms late, a route
    # turned south at (625, 25) while he was already at (764, 25); the first
    # step south came 94.2 from a plate at (764, 157).
    import math
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=1 / 60, transport=0.06,
                                plate=(764.0, 157.0), start=(0.0, 25.0))
    assert macro.walk_to(625.0, 25.0, radius=20, timeout=5.0)   # the leg that overshoots the bend
    assert macro.walk_to(625.0, 75.0, radius=20, timeout=5.0)   # the next leg turns south (review: both arrive)
    assert state["closest"] > 100, state["closest"]
    assert math.dist(state["pos"], (625.0, 75.0)) < 200, state["pos"]


def test_open_floor_route_legs_do_not_settle_between_walks(monkeypatch):
    # Review (Antigravity): settling before every leg of a planned route made
    # open-floor routes 3-10x slower.
    macro, state = _plate_world(monkeypatch, speed=1.0, rate=540.0, captures_every=1 / 60, transport=0.005,
                                plate=(0.0, 5000.0), traps=False)
    for x in range(40, 1601, 40):  # forty 40-unit legs east
        macro.walk_to(float(x), 0.0, radius=20, timeout=2.5)
    assert state["pos"][0] > 1500, state["pos"]
    assert state["clock"] < 1600 / 540 * 1.6, state["clock"]  # walking pace, not a settle per leg


def test_the_overshoot_check_covers_the_whole_way_ahead():
    # Review (Antigravity, Codex): checking only the frame's position and the
    # far end of the held direction missed a plate in between at 3x.
    from agent.macro.driver import _overshoot_hits, _reach_hits
    obs = {"traps": [{"name": "SpikeTrap", "x": 180.0, "y": 157.0, "disabled": False}]}
    assert not _reach_hits(obs, 0.0, 0.0, "down", 3.0) and not _reach_hits(obs, 363.6, 0.0, "down", 3.0)
    assert _overshoot_hits(obs, 0.0, 0.0, "right", "down", 3.0)


@pytest.mark.parametrize("speed, rate, every, transport, radius", [
    (1.0, 540.0, 1 / 60, 0.005, 20.0), (1.0, 540.0, 0.05, 0.02, 30.0), (3.0, 1620.0, 1 / 46.5, 0.06, 30.0)])
def test_straight_route_legs_with_a_trap_far_off_the_way_keep_walking_pace(monkeypatch, speed, rate, every,
                                                                           transport, radius):
    # Review (Antigravity): with any trap in view, settling every leg made a
    # 40-leg route 2.8x slower at 1x and timed out longer ones; capping every
    # leg's hold to the distance left made 40-unit legs hold for less than a
    # frame (8.5x slower at 3x, 16 of 40 legs timed out at 60 ms delivery).
    macro, state = _plate_world(monkeypatch, speed=speed, rate=rate, captures_every=every, transport=transport,
                                plate=(1000.0, 600.0))
    oks = [macro.walk_to(float(x), 0.0, radius=radius, timeout=2.5) for x in range(40, 1601, 40)]
    assert all(oks), oks.count(False)
    assert state["clock"] < 1600 / rate * 1.6 + 0.2, state["clock"]


def test_a_route_bend_settles_before_the_next_leg(monkeypatch):
    # Review (Codex): at 1x with 20 Hz captures and 60 ms delivery, skipping
    # the settle at a trap-free bend let a stale frame show the waypoint
    # reached while he was a row past it.
    import math
    macro, state = _plate_world(monkeypatch, speed=1.0, rate=540.0, captures_every=0.05, transport=0.06,
                                plate=(0.0, 5000.0), traps=False)
    assert macro.walk_to(400.0, 0.0, radius=20, timeout=5.0)
    assert macro.walk_to(400.0, 300.0, radius=20, timeout=5.0)
    assert math.dist(state["pos"], (400.0, 300.0)) < 60, state["pos"]


def test_a_turn_settle_at_speed_3_does_not_use_up_the_sidestep(monkeypatch):
    # Review (Antigravity): a turn-before-trap settle inside a sidestep at 3x
    # outlasted its 0.1 s and no sidestep step was taken.
    import math
    import types
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    speed, rate = 3.0, 1620.0
    plate = (360.0, 260.0)
    st = {"clock": 0.0, "pos": [0.0, 0.0], "held": None, "closest": math.inf}

    def blocked(x, y):
        return 80.0 <= x <= 100.0 and y <= 60.0  # only the south end is open

    def latest():
        f = int(st["clock"] / (0.05 / speed))
        return types.SimpleNamespace(frame=f, t=FAKE_WALL, data={"speed": speed, "obs": {
            "hero": {"x": st["pos"][0], "y": st["pos"][1]},
            "traps": [{"name": "SpikeTrap", "x": plate[0], "y": plate[1], "disabled": False}]}})

    macro = Macro.__new__(Macro)
    macro.bridge = type("Bridge", (), {"latest_obs": property(lambda self: latest())})()
    macro.c = type("C", (), {"apply": lambda self, a: st.__setitem__("held", a.movement),
                             "tap": lambda self, *a, **kw: None})()

    def sleep(dt):
        dt = max(dt, 0.001)
        n = max(1, int(dt / 0.001))
        for _ in range(n):
            st["clock"] += dt / n
            if st["held"] is not None:
                k = _SECTORS.index(st["held"])
                nx = st["pos"][0] + math.cos(k * math.pi / 4) * rate * dt / n
                ny = st["pos"][1] - math.sin(k * math.pi / 4) * rate * dt / n
                if not blocked(nx, ny):
                    st["pos"] = [nx, ny]
            st["closest"] = min(st["closest"], math.dist(st["pos"], plate))

    monkeypatch.setattr(driver.time, "monotonic", lambda: st["clock"])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    assert macro.walk_to(300.0, 0.0, radius=40, timeout=10.0), st["pos"]
    assert st["closest"] > 100


def test_codex_turn_replay_keeps_out_of_the_plate(monkeypatch):
    # Review (Codex): at 3x with 60 Hz frames 60 ms late, a walk from (0, 0)
    # towards (199, 128) turned south from (152, 133.6) while the frame showed
    # (80.2, 133.6): 75.7 from a plate at (222, 276).
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=1 / 60, transport=0.06,
                                plate=(222.0, 276.0))
    macro.walk_to(199.0, 128.0, radius=20, timeout=5.0)
    assert state["closest"] > 100, state["closest"]


def test_a_hold_that_expires_near_a_trap_settles_before_the_next_input(monkeypatch):
    # Review (Antigravity): a hold released on its budget near a trap was
    # followed by an unchecked hold decided on a pre-release frame (92.8 from
    # a plate at (20, 200)).
    # Starting at 0.06 s, so the first frame read was captured before the
    # first hold's release (review: the earlier fixture never had one).
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.05, transport=0.06,
                                plate=(-120.0, 140.0), start=(-500.0, 0.0), clock0=0.06)
    assert macro.walk_to(0.0, 75.0, radius=20, timeout=5.0), state["pos"]
    assert state["closest"] > 100, state["closest"]


def test_a_near_target_after_a_settle_is_reached_not_overshot(monkeypatch):
    # Review (Codex): at 3x with 20 Hz frames and 60 ms delivery, full-length
    # holds after each settle overshot a 20-unit radius again and again and
    # the walk timed out (3.4 s on 893b598, a 5 s timeout on 2fb3532).
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.05, transport=0.06,
                                plate=(40.0, 200.0), start=(-500.0, 0.0))
    assert macro.walk_to(0.0, 75.0, radius=20, timeout=5.0), state["pos"]
    assert state["closest"] > 100, state["closest"]


def test_a_leg_that_ends_at_once_keeps_the_previous_release_for_the_next_bend(monkeypatch):
    # Review (Antigravity): a leg that returned at once on a stale frame
    # cleared the release record, and the next bend skipped its settle (97.2
    # from a plate at (137, 135)). Here the second leg is met by the frame
    # the first one ended on, so it sends nothing and takes no time.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=1 / 60, transport=0.06,
                                plate=(137.0, 135.0), start=(-1200.0, 0.0))
    assert macro.walk_to(-60.0, 0.0, radius=40, timeout=5.0)   # ends while still moving
    record, held, t0 = macro._walk_released_at, macro._walk_released_held, state["clock"]
    assert record is not None and held is not None
    assert macro.walk_to(-60.0, 0.0, radius=40, timeout=5.0)   # met at once on the same stale frame
    assert state["clock"] == t0, "the leg must end at once"
    assert (macro._walk_released_at, macro._walk_released_held) == (record, held), "the release record must stand"
    assert macro.walk_to(20.0, 150.0, radius=30, timeout=5.0), state["pos"]  # the bend
    assert state["closest"] > 100, state["closest"]


def test_the_original_bend_replay_reaches_the_bend_clear_of_the_plate(monkeypatch):
    # Review (Codex): from (-1200, 0) at 3x with 60 ms delivery, the bend to
    # (20, 150) timed out: after its settle the trap guard turned the first
    # move aside and a full hold carried him past the turn.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=1 / 60, transport=0.06,
                                plate=(137.0, 135.0), start=(-1200.0, 0.0))
    assert macro.walk_to(-60.0, 0.0, radius=40, timeout=5.0)
    assert macro.walk_to(20.0, 0.0, radius=30, timeout=5.0)
    t0 = state["clock"]
    assert macro.walk_to(20.0, 150.0, radius=30, timeout=5.0), state["pos"]
    assert state["clock"] - t0 < 2.5, state["clock"] - t0
    assert state["closest"] > 100, state["closest"]


@pytest.mark.parametrize("radius", [5.0, 10.0])
def test_a_short_capped_hold_still_walks_on_a_frame_read_late(monkeypatch, radius):
    # Review (Codex): at 3x a 15-unit cap timed from the frame's receipt
    # expired 6.6 ms later, so a frame read 8 ms after receipt was refused and
    # a 21-unit walk timed out 87 units away. The 8 ms read lag is modelled
    # (review: without it the test passed on 80e2020).
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=1620.0, captures_every=1 / 60, transport=0.06,
                                plate=(260.0, 120.0), start=(-21.0, 4.0), read_lag=0.008)
    assert macro.walk_to(0.0, 0.0, radius=radius, timeout=2.5), state["pos"]
    assert state["closest"] > 100


def _obstructed(monkeypatch, state, *, wall=None, knock=None):
    """Wrap a _plate_world's game clock: a wall rectangle (x0, x1, y0, y1),
    padded by 10, stops him; `knock` = (t, dx) shifts him once at time t."""
    import agent.macro.driver as driver
    inner = driver.time.sleep
    done = []

    def sleep(dt):
        before = list(state["pos"])
        inner(dt)
        if wall and wall[0] - 10 <= state["pos"][0] <= wall[1] + 10 and wall[2] - 10 <= state["pos"][1] <= wall[3] + 10:
            state["pos"] = before
            state["trail"].append((state["clock"], before[0], before[1]))
        if knock and not done and state["clock"] >= knock[0]:
            done.append(True)
            state["pos"][0] += knock[1]
            state["trail"].append((state["clock"], state["pos"][0], state["pos"][1]))

    monkeypatch.setattr(driver.time, "sleep", sleep)


@pytest.mark.parametrize("speed,rate,transport,timeout", [(3.0, 1620.0, 0.015, 2.5), (3.0, 1620.0, 0.06, 2.5),
                                                          (1.0, 540.0, 0.06, 4.0)])
def test_a_sidestep_round_a_wall_far_from_the_target_does_not_slow_the_rest_of_the_walk(monkeypatch, speed, rate,
                                                                                        transport, timeout):
    # Review (Antigravity): frames from the sidestep showed him further from
    # the target on a held key, the overshoot rule latched, and the remaining
    # 700 units went in confirmed steps until the timeout.
    macro, state = _plate_world(monkeypatch, speed=speed, rate=rate, captures_every=1 / 60, transport=transport,
                                plate=(5000.0, 5000.0), traps=False)
    _obstructed(monkeypatch, state, wall=(80.0, 100.0, -120.0, 120.0))
    assert macro.walk_to(800.0, 0.0, radius=30, timeout=timeout), state["pos"]


@pytest.mark.parametrize("speed,rate,transport,timeout", [(1.0, 540.0, 0.02, 4.0), (3.0, 1620.0, 0.06, 2.5)])
def test_a_knockback_far_from_the_target_does_not_slow_the_rest_of_the_walk(monkeypatch, speed, rate, transport,
                                                                            timeout):
    # Review (Antigravity): a 150-unit knockback early in a 1000-unit walk
    # latched the overshoot rule and the walk timed out halfway.
    macro, state = _plate_world(monkeypatch, speed=speed, rate=rate, captures_every=1 / 60, transport=transport,
                                plate=(5000.0, 5000.0), traps=False)
    _obstructed(monkeypatch, state, knock=(0.15, -150.0))
    assert macro.walk_to(1000.0, 0.0, radius=30, timeout=timeout), state["pos"]


def test_an_overshoot_hidden_by_a_settle_still_converges(monkeypatch):
    # Review (Antigravity): with 35 ms frames and 60 ms delivery at 3x, a
    # capped hold expired near a plate, the settle reset the last distance,
    # the overshoot was never seen, and he swung between x=119 and x=380 for
    # the whole 4 s.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.035, transport=0.06,
                                plate=(400.0, 200.0))
    assert macro.walk_to(250.0, 0.0, radius=20, timeout=4.0), state["pos"]
    assert state["closest"] > 100, state["closest"]


def test_a_bend_after_an_overshoot_hidden_by_a_settle_still_converges(monkeypatch):
    # Review (Antigravity): the same with a bend; leg 2 swung between y=-123
    # and y=-381 for its 5 s.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.035, transport=0.06,
                                plate=(200.0, 150.0))
    assert macro.walk_to(350.0, 0.0, radius=30, timeout=5.0), state["pos"]
    assert macro.walk_to(350.0, -250.0, radius=30, timeout=5.0), state["pos"]
    assert state["closest"] > 100, state["closest"]


def test_a_forced_confirmed_step_near_a_bend_keeps_the_near_target_cap(monkeypatch):
    # Review (Codex): at 3x with 25 ms frames and 34 ms delivery the final
    # leg timed out (2.5 s) where it had taken 0.55 s: the confirmed step
    # forced after a settle pulsed a full tick past the near target.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.025, transport=0.034,
                                plate=(-84.0, 110.0))
    assert macro.walk_to(-60.0, 0.0, radius=40, timeout=5.0)
    assert macro.walk_to(20.0, 0.0, radius=30, timeout=5.0)
    t0 = state["clock"]
    assert macro.walk_to(26.0, 124.0, radius=30, timeout=2.5), state["pos"]
    assert state["clock"] - t0 < 1.5, state["clock"] - t0
    assert state["closest"] > 100, state["closest"]


@pytest.mark.parametrize("transport,wall_x", [(0.005, 150.0), (0.034, 200.0)])
def test_a_sidestep_does_not_count_as_an_overshoot(monkeypatch, transport, wall_x):
    # Review (Codex): the distance gained on a sidestep round a wall near the
    # target was read as an overshoot and the rest of the walk went in
    # confirmed steps until the timeout. (Without the reset: 3.0 s timeouts.)
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=1620.0, captures_every=1 / 60, transport=transport,
                                plate=(300.0, -400.0))
    _obstructed(monkeypatch, state, wall=(wall_x, wall_x + 20.0, -120.0, 120.0))
    assert macro.walk_to(330.0, 0.0, radius=30, timeout=3.0), state["pos"]
    assert state["closest"] > 100, state["closest"]


def test_a_sidestep_replay_far_from_a_plate_arrives(monkeypatch):
    # Review (Codex): the replay of the same finding, at 35 ms frames.
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.035, transport=0.005,
                                plate=(-30.0, -256.0), start=(-1200.0, 0.0))
    assert macro.walk_to(151.0, -33.0, radius=30, timeout=2.5), state["pos"]
    assert state["closest"] > 100, state["closest"]


@pytest.mark.parametrize("start", [-500.0, -1200.0])
def test_a_settle_at_a_bend_is_not_read_as_a_wall(monkeypatch, start):
    # Review (Antigravity): a settle (at least 0.12 s) outlasted the 3x
    # open-floor stall wait (0.13 s with frames), the settled frame was read
    # as a stall, and 90-degree sidesteps carried him to y=708 until the
    # timeout.
    import agent.macro.driver as driver
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=1620.0, captures_every=1 / 60, transport=0.034,
                                plate=(137.0, 110.0), start=(start, 0.0), read_lag=0.008)
    stalls = []
    real = driver.blocking_pot
    monkeypatch.setattr(driver, "blocking_pot", lambda *a: stalls.append(1) or real(*a))  # once per stall
    assert macro.walk_to(-60.0, 0.0, radius=40, timeout=5.0)
    assert macro.walk_to(20.0, 0.0, radius=30, timeout=5.0)
    before = len(stalls)
    assert macro.walk_to(20.0, 150.0, radius=30, timeout=5.0), state["pos"]
    assert len(stalls) == before, "the bend settles without a wall sidestep (8-9 without the reset)"
    assert state["closest"] > 100, state["closest"]


def test_a_target_reachable_only_towards_a_plate_is_reached(monkeypatch):
    # A target 30 off, reachable only towards a plate 134 away (found while
    # trying a cap measured along the walked direction, which bobbed beside
    # the circle here until the timeout).
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=0.025, transport=0.06,
                                plate=(-84.0, 150.0), start=(-500.0, 0.0))
    assert macro.walk_to(-60.0, 0.0, radius=40, timeout=5.0)
    assert macro.walk_to(20.0, 0.0, radius=30, timeout=5.0)
    assert macro.walk_to(20.0, 150.0, radius=30, timeout=5.0), state["pos"]
    assert state["closest"] > 100, state["closest"]


@pytest.mark.parametrize("legs,plate,transport", [
    ([(-60.0, 0.0, 40), (20.0, 0.0, 30), (20.0, 150.0, 30)], (-84.0, 150.0), 0.005),
    ([(60.0, 0.0, 30)], (120.0, -90.0), 0.034),
])
def test_movement_in_whole_game_updates_never_enters_a_trigger(monkeypatch, legs, plate, transport):
    # Run at the measured 120 Hz (live031). Review (Codex, Antigravity): with movement in 60 Hz game updates, a
    # short pulse that straddles an update boundary moves two whole updates
    # (76 units at 3x and the fastest walk), past the guard's 70-unit step:
    # these walks came 83-98 from a plate on 65f77c6.
    # Both final legs time out here (the target sits beside the plate and
    # the safe approach is slow); arrival is not asserted, but he must get
    # close enough for the guarded approach to have been exercised (review).
    import math
    start = (-500.0, 0.0) if len(legs) > 1 else (-300.0, 0.0)
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=1 / 60, transport=transport,
                                plate=plate, start=start, updates=120.0)
    for x, y, r in legs:
        macro.walk_to(x, y, radius=r, timeout=5.0)
    assert state["closest"] > 100, state["closest"]
    assert math.dist(state["pos"], legs[-1][:2]) < 70, state["pos"]


@pytest.mark.parametrize("release_lag,every,transport,plate,target", [
    (0.003, 0.025, 0.005, (-84.0, 150.0), (26.0, 124.0)),
    (0.005, 1 / 60, 0.06, (137.0, 150.0), (20.0, 150.0)),
])
def test_a_late_key_release_neither_enters_a_trigger_nor_stops_the_walk(monkeypatch, release_lag, every, transport,
                                                                       plate, target):
    # Review (Codex): a 16.7 ms confirmed pulse at 3x released a few ms late
    # touched three 60 Hz updates (113 units) against an 86-unit guard; these
    # came 95.0 and 89.1 from a plate on bb69ab3. The guard now covers every
    # 120 Hz update a pulse can touch with the release allowance (live031).
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=2268.0, captures_every=every, transport=transport,
                                plate=plate, start=(-500.0, 0.0), updates=120.0, release_lag=release_lag)
    assert macro.walk_to(-60.0, 0.0, radius=40, timeout=5.0)
    assert macro.walk_to(20.0, 0.0, radius=30, timeout=5.0)
    assert macro.walk_to(*target, radius=30, timeout=5.0), state["pos"]
    assert state["closest"] > 100, state["closest"]


def test_the_guard_step_covers_every_update_a_pulse_can_touch():
    # Live 2026-11-28 (live031): about 120 game updates a second; the largest
    # confirmed-step moves were 31.7 units at 1x (50 ms) and 39 at 3x (16.7 ms).
    from agent.env.navigation import SAFE_STEP
    from agent.macro.driver import guard_step, pulse_seconds
    assert pulse_seconds(1.0) == pytest.approx(0.05) and pulse_seconds(3.0) == pytest.approx(0.05 / 3)
    assert guard_step(1.0) == SAFE_STEP and guard_step(1.0) > 31.7
    # (16.7 + 5 ms) x 120 touches up to 4 updates of 19 units, plus 10.
    assert guard_step(3.0) == pytest.approx(4 * 760.0 * 3 / 120 + 10) and guard_step(3.0) > 39.0

@pytest.mark.parametrize("rate,plate", [(2268.0, (137.0, 130.0)), (1620.0, (137.0, 150.0))])
def test_short_capped_presses_sampled_on_updates_still_arrive_without_a_wall_sidestep(monkeypatch, rate, plate):
    # Review (Codex): at 3x the near-target cap left a 6.6 ms press, which can
    # fall between two 120 Hz updates and move nothing; misses read as a wall
    # and sent him sidestepping on open floor (these two: 4 s timeouts with
    # 1-2 sidesteps without the floor). Presses now last at least MIN_PRESS_S
    # (1.5 updates).
    import agent.macro.driver as driver
    macro, state = _plate_world(monkeypatch, speed=3.0, rate=rate, captures_every=1 / 60, transport=0.034,
                                plate=plate, start=(-300.0, 0.0), updates=120.0, sampled=True)
    stalls = []
    real = driver.blocking_pot
    monkeypatch.setattr(driver, "blocking_pot", lambda *a: stalls.append(1) or real(*a))
    assert macro.walk_to(20.0, 150.0, radius=10, timeout=4.0), state["pos"]
    assert stalls == [], "no wall sidestep on open floor"
    assert state["closest"] > 100, state["closest"]


def test_a_confirmed_press_is_never_shorter_than_one_and_a_half_updates():
    # Review (Codex): at 10x the pulse would be 5 ms and could miss a 120 Hz
    # update; the guard covers the longer floor.
    from agent.macro.driver import GAME_UPDATES, MIN_PRESS_S, guard_step, pulse_seconds
    assert pulse_seconds(10.0) == pytest.approx(MIN_PRESS_S) == pytest.approx(1.5 / GAME_UPDATES)
    assert pulse_seconds(3.0) > MIN_PRESS_S
    assert guard_step(10.0) >= 10 * 760.0 * (MIN_PRESS_S + 0.005)  # the whole press at the fastest walk


@pytest.mark.parametrize("speed", [3.0, 5.0])
def test_every_press_in_a_capped_walk_lasts_at_least_the_floor(monkeypatch, speed):
    # Review (Codex): check the presses walk_to actually sends, not only the
    # helpers: a near target near a plate gives capped confirmed steps. At
    # 5x the plain pulse would be 10 ms (fails on 512ed11). Above about 6x the
    # unchecked hold itself is shorter than a game update: not supported.
    from agent.macro.driver import MIN_PRESS_S
    macro, state = _plate_world(monkeypatch, speed=speed, rate=756.0 * speed, captures_every=1 / 60, transport=0.034,
                                plate=(137.0, 130.0), start=(-300.0, 0.0), updates=120.0, sampled=True)
    presses, real = [], macro.c.apply

    def apply(a):
        if a.movement is not None and state["held"] is None:
            presses.append([state["clock"], None])
        elif a.movement is None and state["held"] is not None and presses and presses[-1][1] is None:
            presses[-1][1] = state["clock"]
        real(a)

    macro.c = type("C", (), {"apply": lambda self, a: apply(a), "tap": lambda self, *a, **kw: None})()
    macro.walk_to(20.0, 150.0, radius=10, timeout=4.0)
    lengths = [end - start for start, end in presses if end is not None]
    assert lengths and min(lengths) >= MIN_PRESS_S - 1e-9, min(lengths)




def _door_scene(name, depth, combat=False, lit=True):
    scene = _scene(name, depth, [])
    scene["doors"] = [{"lit": lit, "x": 0.0, "y": 0.0, "reward": "Boon"}]
    scene["room"]["combat"] = combat
    return scene


@pytest.mark.parametrize("expires", ["before the door", "during the door walk"])
def test_a_time_budget_used_up_stops_before_the_next_fight(monkeypatch, tmp_path, expires):
    # Review (Codex): a fight that ended after --max-minutes left the room
    # unfinished; and expiring during the door walk, the budget latched onto
    # the room entered and could start another fight there. The room entered
    # next is a fight: the fake env is None, so starting it would fail.
    import scripts.run_agent as ra
    clock = [0.0]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    class Frames(list):
        def __getitem__(self, i):
            if expires == "before the door" and i == 1:
                clock[0] = 1e6  # the deadline passes while he is still in A
            return super().__getitem__(i)

    def take_door(budget=None, before_press=None):
        if expires == "during the door walk":
            clock[0] = 1e6
        if before_press is not None:
            before_press()
        return {"reward": "Boon"}

    frames = Frames([(100, _door_scene("A_Combat24", 8, lit=False)), (200, _door_scene("A_Combat24", 8)),
                     (300, _door_scene("A_Combat24", 8)), (400, _door_scene("A_Combat05", 9, combat=True)),
                     (500, _door_scene("A_Combat05", 9, combat=True))])
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, macro={"take_door": take_door})
    assert any(line.startswith("door") for line in printed), printed  # room A was finished through its door
    assert printed.count("new_visit") == 2, printed  # and the run stopped in B, before its fight
    if expires == "before the door":
        assert "time budget used; finishing the room" in printed


def _fight_rec(tmp_path, calls):
    import types
    return types.SimpleNamespace(dir=tmp_path, start_visit=lambda room: None, end_visit=lambda: None,
                                 cut_clip=lambda: None, start_capture=lambda: None, poll=lambda: None,
                                 start_episode=lambda i: calls.append("fight"), abort_episode=lambda: None,
                                 end_episode=lambda record: None)


class _FightEnv:
    @property
    def metrics_message(self):
        return self.bridge.latest_obs

    def metrics_enemy_progress(self):
        return None

    def reset(self, seed=None):
        return None, {"raw_obs": {}}


def _fight(env, obs, info, after_step):
    return {"outcome": "cleared", "raw_obs": {}}, 0.0, 1


def test_a_deadline_before_the_fight_shows_still_lets_the_room_be_fought(monkeypatch, tmp_path):
    # Review (Grok): combat shows only after the room's entrance plays; a
    # deadline in that gap latched the room and the run stopped before its
    # fight, leaving it unfought and its door locked.
    import scripts.run_agent as ra
    clock = [0.0]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    class Frames(list):
        def __getitem__(self, i):
            if i == 1:
                clock[0] = 61.0  # just past the 1-minute deadline, between the entry and the fight
            return super().__getitem__(i)

    calls = []
    frames = Frames([(100, _door_scene("A_Combat24", 8, lit=False)), (200, _door_scene("A_Combat24", 8, lit=False)),
                     (300, _door_scene("A_Combat24", 8, combat=True, lit=False)),
                     (400, _door_scene("A_Combat24", 8, lit=False))])
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, calls), env=_FightEnv(),
                              episode_fn=_fight)
    assert "time budget used; finishing the room" in printed
    assert calls == ["fight"], printed  # the room's fight is fought


def test_after_the_room_has_fought_a_further_wave_stops_the_time_budget_run(monkeypatch, tmp_path):
    import scripts.run_agent as ra
    clock = [0.0]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    class Frames(list):
        def __getitem__(self, i):
            if i == 2:
                clock[0] = 61.0  # just past the 1-minute deadline, after the first fight
            return super().__getitem__(i)

    calls = []
    frames = Frames([(100, _door_scene("A_Combat24", 8, combat=True, lit=False)),
                     (200, _door_scene("A_Combat24", 8, lit=False)),
                     (300, _door_scene("A_Combat24", 8, combat=True, lit=False)),
                     (400, _door_scene("A_Combat24", 8, combat=True, lit=False))])
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, calls), env=_FightEnv(),
                              episode_fn=_fight)
    assert calls == ["fight"], printed  # the second wave is not fought
    assert "episode budget used; stopping" in printed


def _clock_frames(clock, at, frames):
    class Frames(list):
        def __getitem__(self, i):
            if i == at:
                clock[0] = 61.0  # just past the 1-minute deadline
            return super().__getitem__(i)
    return Frames(frames)


def test_a_stalled_combat_start_after_the_deadline_does_not_retry_for_ever(monkeypatch, tmp_path):
    # Review (Codex): with the bridge stuck on a combat frame, each reset
    # timed out and was retried while the combat flag kept the watchdog fresh.
    import scripts.run_agent as ra
    clock = [0.0]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])

    class StuckEnv:
        resets = 0

        def reset(self, seed=None):
            StuckEnv.resets += 1
            raise TimeoutError

    calls = []
    fight = _door_scene("A_Combat24", 8, combat=True, lit=False)
    frames = _clock_frames(clock, 1, [(100, _door_scene("A_Combat24", 8, lit=False))] + [(200 + i, fight) for i in range(40)])
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, calls), env=StuckEnv(),
                              episode_fn=_fight)
    assert "combat reset timed out after the budget; stopping" in printed
    assert StuckEnv.resets == 1


def test_one_visit_with_a_deadline_before_its_fight_then_a_second_wave(monkeypatch, tmp_path):
    # Review (Codex): both events in one visit: the deadline passes before
    # the fight shows (the fight is fought), then a second wave (not fought).
    import scripts.run_agent as ra
    clock = [0.0]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])
    calls = []
    frames = _clock_frames(clock, 1, [(100, _door_scene("A_Combat24", 8, lit=False)),
                                      (200, _door_scene("A_Combat24", 8, lit=False)),
                                      (300, _door_scene("A_Combat24", 8, combat=True, lit=False)),
                                      (400, _door_scene("A_Combat24", 8, lit=False)),
                                      (500, _door_scene("A_Combat24", 8, combat=True, lit=False)),
                                      (600, _door_scene("A_Combat24", 8, combat=True, lit=False))])
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, calls), env=_FightEnv(),
                              episode_fn=_fight)
    assert calls == ["fight"], printed
    assert "episode budget used; stopping" in printed


def test_refused_door_presses_try_new_approaches_before_stopping(monkeypatch, tmp_path):
    import scripts.run_agent as ra

    clock = [0.0]

    def tick():
        clock[0] += 0.1
        return clock[0]

    monkeypatch.setattr(ra.time, "monotonic", tick)
    room = _door_scene("A_Combat09", 4)
    room["hero"] = {"x": 118.0, "y": 0.0}
    room["doors"] = [
        {"id": 1, "lit": True, "x": 0.0, "y": 0.0, "reward": "Boon"},
        {"id": 2, "lit": True, "x": 500.0, "y": 0.0, "reward": "RoomRewardMoneyDrop"},
    ]
    macro = Macro(None, None, None)
    macro.obs = lambda: room
    macro._lava_room = lambda: False
    macro._room_start_points = lambda _: [(250.0, 400.0)]
    presses, approaches = [], []

    def walk(x, y, radius, *args, door=False, **kwargs):
        if not door:
            approaches.append((x, y))
        if abs(room["hero"]["x"] - x) > radius or room["hero"]["y"] != y:
            room["hero"] = {"x": x + radius, "y": y}
        return True

    macro._walk_geometry = walk
    macro.interact = lambda: presses.append((clock[0], macro._door_attempt[1][0], room["hero"]["x"]))
    hooks = {"take_door": macro.take_door}
    if hasattr(macro, "record_door_refusal"):
        hooks["record_door_refusal"] = macro.record_door_refusal

    class Frames(list):
        def __getitem__(self, index):
            frame, obs = super().__getitem__(index)
            return frame, dict(obs)

    frames = Frames((i, room) for i in range(2000))
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, macro=hooks, door_attempt_s=60)
    assert printed.count("door press refused in A_Combat09") >= 6, printed
    assert [door for _, door, _ in presses[:3]] == [1, 2, 1]
    assert presses[2][2] < presses[0][2] == 118.0
    assert 2.0 <= presses[1][0] - presses[0][0] < 3.5
    assert (250.0, 400.0) in approaches
    assert clock[0] - presses[0][0] >= 90.0
    assert "cannot use a door in A_Combat09 ; stopping" in printed, printed


def test_after_a_refused_press_the_door_walk_closes_in_before_pressing_again(monkeypatch):
    # The second call in the same visit means the first press did nothing: the
    # route fallbacks run (here walk_planned) instead of a second press from the
    # permissive 260 (Antigravity review of 64b1545); a third visit resets.
    from agent.macro import driver
    macro = Macro(None, None, None)
    door = {"id": 7, "x": 0.0, "y": 0.0, "lit": True}
    position = [(200.0, 0.0)]
    macro.obs = lambda: {"room": {"name": "A_Combat09", "depth": 4}, "doors": [door],
                         "hero": dict(zip(("x", "y"), position[-1]))}
    monkeypatch.setattr(driver, "choose_door", lambda _: door)
    monkeypatch.setattr(driver.planner, "load", lambda _: None)  # no geometry: legacy sequence
    monkeypatch.setattr(driver, "DOOR_DASHES", 0)
    events = []
    macro.walk_to = lambda *a, **k: False  # he cannot get closer by a straight walk

    def planned(*a, **k):
        events.append("planned")
        position.append((100.0, 0.0))
        return True

    macro.walk_planned = planned
    macro.interact = lambda: events.append(("press", position[-1][0]))
    assert macro.take_door() == door
    assert events == [("press", 200.0)]  # first try: the legacy permissive press
    position.append((200.0, 0.0))
    assert macro.take_door() == door
    assert events[1:] == ["planned", ("press", 100.0)]
    macro.new_visit()
    position.append((200.0, 0.0))
    events.clear()
    assert macro.take_door() == door
    assert events == [("press", 200.0)]


@pytest.mark.parametrize("after", ["slow load", "shop screen", "walking exit", "hidden HUD",
                                   "repeated frame", "stale revive frames", "pre-press frame"])
def test_a_slow_load_or_a_screen_after_the_press_is_not_a_refused_door(monkeypatch, tmp_path, after):
    # Antigravity review of 0662ad2: a load longer than 15 s, or a press that
    # opened a shop or dialogue, must not spend the door-failure budget.
    import scripts.run_agent as ra
    clock = [0.0]

    def tick():
        clock[0] += 0.1
        return clock[0]

    monkeypatch.setattr(ra.time, "monotonic", tick)
    monkeypatch.setattr(ra, "MAX_DOOR_FAILURES", 1)
    if after == "slow load":
        # 200 LoadScreen frames, ~20 s of the patched clock (past 15 s), then the next room.
        middle = [(i, {"screen": "LoadScreen", "screens": [], "doors": []}) for i in range(200)]
    elif after == "shop screen":
        # The Store stays open well past 15 s (Grok: five frames let the old
        # wait see the next room and never reach the refused branch).
        middle = [(i, dict(_scene("A_Combat09", 4, ["Store"]), doors=[])) for i in range(200)]
    else:
        room = _door_scene("A_Combat09", 4)
        if after == "stale revive frames":
            # Death Defiance frames may be 2 s old without an interruption
            # (handoff 075's grace); they must not start the idle timer
            # either. A stall past the grace pauses instead (handoff 079,
            # tests/test_interruption_pause.py).
            revive = dict(room, hero={"x": 0, "y": 0, "hp": 0, "dead": False})
            middle = [(i, revive, 2.0) for i in range(40)]
        elif after == "pre-press frame":
            # The captured frame can still be latest when the tap returns.
            # It must not start the idle timer before a new frame arrives.
            middle = [(-1, room)] * 30 + [(0, room)]
        elif after == "repeated frame":
            middle = [(0, room)] * 40
        else:
            # Delay the first new frame after the stationary one by >2 s.
            # The new frame itself shows the movement or HUD disappearing.
            transition = (dict(room, hero={"x": 25, "y": 0}) if after == "walking exit"
                          else dict(room, hud=False))
            middle = [(0, room)] * 30 + [(i, transition) for i in range(1, 40)]
        middle += [(40 + i, {"screen": "LoadScreen"}) for i in range(200)]
    tail = [(1000 + i, _door_scene("A_Combat05", 5, lit=False)) for i in range(50)]
    frames = [(-2, _door_scene("A_Combat09", 4)), (-1, _door_scene("A_Combat09", 4))] + middle + tail

    def take_door(budget=None, before_press=None):
        before_press()
        return {"reward": "Boon"}

    # The first poll still sees frame -1 (the frame captured before tapping).
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, macro={"take_door": take_door})
    assert not any("refused" in line or "cannot use a door" in line for line in printed), printed
    assert printed.count("door Boon") == 1
    if after == "shop screen":
        assert "screen open ['Store']" in printed
    else:
        assert "done; rooms left 1 episodes 0" in printed


def _talk_fixture(monkeypatch, prompt_at, clock=None):
    """A character at the origin whose prompt shows only from `prompt_at`
    points; walking straight at him stops 118 units out (his boulder)."""
    import math
    from agent.macro import driver
    macro = Macro(None, None, None)
    pos = [(118.0, 0.0)]
    screens = []
    walks = []

    def obs():
        shown = prompt_at(pos[-1])
        return {"room": {"name": "A_Story01", "depth": 11}, "screens": list(screens),
                "hero": dict(zip(("x", "y"), pos[-1])),
                "npcs": [{"id": 370001, "x": 0.0, "y": 0.0, "usePrompt": shown},
                         {"id": 506340, "x": 300.0, "y": 0.0, "usePrompt": False}]}

    def walk(x, y, radius=None, timeout=None, until=None):
        walks.append((round(x), round(y)))
        if clock is not None:
            clock[0] += timeout or 0
        if math.dist((x, y), (0, 0)) < 1:
            return False  # blocked at 118 by the boulder
        pos.append((x, y))
        return True

    def interact():
        if prompt_at(pos[-1]):
            screens.append("Dialog")

    macro.obs = obs
    macro.walk_to = walk
    macro.interact = interact
    macro._walk_geometry = lambda *a, **k: None  # no map: the straight walk
    monkeypatch.setattr(driver, "_wait", lambda s: None)
    if clock is not None:
        monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    return macro, pos, screens, walks


def test_talk_to_circles_until_his_prompt_shows(monkeypatch):
    # Live032 (A_Story01): no prompt at 118 beside Sisyphus's boulder; the old
    # approach gave up within 150 and the run stood 240 s.
    import math
    far_side = lambda p: p[0] < -20 and math.dist(p, (0, 0)) <= 70
    macro, pos, screens, _ = _talk_fixture(monkeypatch, far_side)
    assert macro.talk_to(370001, 0.0, 0.0, timeout=12)
    assert screens == ["Dialog"] and far_side(pos[-1])


def test_talk_to_gifts_then_resumes_the_original_talk(monkeypatch):
    from types import SimpleNamespace
    from agent.macro.run_gifts import RunGifts

    clock = [0.0]
    macro, _, screens, _ = _talk_fixture(monkeypatch, lambda p: True, clock)
    plain, actions, rows = macro.obs, [], []

    def obs():
        seen = plain()
        seen["npcs"][0]["giftPrompt"] = {"resource": "GiftPoints", "amount": 1}
        return {**seen, "screen": "InGameUI"}

    macro.obs = obs
    macro.c = SimpleNamespace(tap=lambda key: actions.append(key))
    macro.interact = lambda: (actions.append("talk"), screens.append("Dialog"))
    macro.run_gifts = RunGifts(lambda **row: rows.append(row))
    assert macro.talk_to(370001, 0.0, 0.0, timeout=12, gift=True)
    assert actions == ["gift"]
    clock[0] += 4.0
    assert not macro.run_gifts.poll(macro, obs(), exclude_time=lambda _: None)
    assert macro.talk_to(370001, 0.0, 0.0, timeout=12, gift=True)
    assert actions == ["gift", "talk"]
    assert rows[0]["after"] == "talk_opened"


def test_run_loop_gives_patroclus_one_nectar_a_session_without_his_keepsake(monkeypatch, tmp_path):
    import scripts.run_agent as ra
    calls, made = [], []

    class Gifts(ra.RunGifts):
        def __init__(self, log):
            super().__init__(log)
            made.append(self)

    def talk_to(npc_id, x, y, timeout=None, gift=False):
        calls.append(gift)
        made[0].spearpoint_attempted |= gift
        return True

    monkeypatch.setattr(ra, "RunGifts", Gifts)
    monkeypatch.setattr(ra, "_house_log", lambda *a, **k: None)
    monkeypatch.setattr(ra, "equip_keepsake", lambda *a: {"status": "already_equipped", "owned": []})
    monkeypatch.setattr(ra, "gift_nectar", lambda *a, **k: {"status": "no_eligible_target", "target": None})
    monkeypatch.setattr(ra, "HOUSE_ROUTE", {})
    courtyard = {"room": {"name": "RoomPreRun", "house": True, "combat": False}, "hero": {"dead": True},
                 "house": {"map": "RoomPreRun", "exits": []}, "screens": [], "screen": "InGameUI", "hud": True}

    def scene(depth):
        room = _scene("C_Story01", depth, [])
        room["room"]["exitsUnlocked"] = False
        room["doors"] = [{"lit": False, "x": 900.0, "y": 0.0}]
        room["npcs"] = [{"id": 1, "x": 50.0, "y": 0.0, "usePrompt": True}]
        return [{**room, "npcs": [{**room["npcs"][0], "usePrompt": False}]}] * 16 + [room] * 12

    frames = list(enumerate([courtyard] * 30 + scene(29) + scene(31), 1))
    _run_loop_on(monkeypatch, tmp_path, frames, macro={"talk_to": talk_to, "hero_xy": lambda: (0.0, 0.0)}, runs=1)
    assert len(calls) > 2 and calls[0] is True and not any(calls[1:])


@pytest.mark.parametrize("interrupted", [False, True])
def test_run_loop_gives_the_nectar_then_takes_the_boon_and_leaves(monkeypatch, tmp_path, interrupted):
    import json
    from contextlib import nullcontext
    from types import SimpleNamespace
    import scripts.run_agent as ra
    clock, calls, made, stop = [50.0], [], [], [interrupted]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ra, "ROOM_STALL_S", 3.0)  # less than the gift takes: its time does not count
    room = {**_scene("A_Combat09", 2, []), "screen": "InGameUI",
            "pickups": [{"id": 5, "kind": "loot", "name": "ZeusUpgrade", "x": 10, "y": 0, "blocking": True,
                         "giftTarget": True, "giftPrompt": {"resource": "GiftPoints", "amount": 1}}]}
    room["hero"]["hp"] = 50

    class Gifts(ra.RunGifts):
        def __init__(self, log):
            super().__init__(log)
            made.append(self)

    def tap(key):
        calls.append(key)
        room["screens"] = ["Dialog"]

    def ensure_safe():
        if made[0].active:
            clock[0] += 0.5
            if stop[0]:
                stop[0] = False
                raise ra.InputOverride("a call")

    def click(x, y, ready):
        assert ready(room)
        calls.append("answer")
        room["screens"] = []

    def collect():
        if made[0].at_prompt(SimpleNamespace(**macro), room, "boon", 5) is not False:
            return 0
        calls.append("boon")
        room["pickups"] = []
        room["doors"] = [{"id": 7, "x": 100, "y": 20, "lit": True, "reward": "Boon"}]
        return 1

    def door(**_):
        calls.append("door")
        room["room"] = {**room["room"], "name": "A_Combat10", "depth": 3}
        room["doors"] = []
        return {"id": 7, "x": 100, "y": 20, "reward": "Boon"}

    def wait(self, reason, **context):
        clock[0] += 40.0
        return 40.0

    macro = {"c": SimpleNamespace(tap=tap), "_ensure_safe": ensure_safe, "click_ui": click,
             "_snapshot": lambda: (room, 1, 1.0, clock[0]), "_obs_xy": lambda obs: (0.0, 0.0),
             "_geometry_visit": lambda obs: (obs["room"]["name"], obs["room"]["depth"]),
             "_input_stop": lambda end: nullcontext(end), "collect_pickups": collect, "take_door": door,
             "last_pass_pressed": lambda: False}
    monkeypatch.setattr(ra, "RunGifts", Gifts)
    monkeypatch.setattr(ra.InterruptionPause, "wait", wait)
    _run_loop_on(monkeypatch, tmp_path, [(i, room) for i in range(1, 60)], macro=macro)
    assert calls[:4] == ["gift", "answer", "boon", "door"] and calls.count("gift") == 1
    row = json.loads((tmp_path / "gifts.jsonl").read_text().splitlines()[0])
    assert row["status"] == "settled" and row["seconds"] < 10


@pytest.mark.parametrize("name, owned, disabled, expected", [
    ("A_Story01", None, False, True), ("B_Story01", None, False, True),
    ("C_Story01", [], False, True), ("C_Story01", ["ShieldAfterHitTrait"], False, True),
    ("C_Story01", None, False, False), ("A_Story01", None, True, False),
])
def test_run_loop_gift_eligibility_follows_story_rooms_and_rack(monkeypatch, tmp_path, name, owned, disabled, expected):
    import scripts.run_agent as ra
    calls = []

    def talk_to(npc_id, x, y, timeout=None, gift=False):
        calls.append(gift)
        return True

    macro = {"talk_to": talk_to, "hero_xy": lambda: (0.0, 0.0)}
    monkeypatch.setattr(ra, "_house_log", lambda *a, **k: None)
    monkeypatch.setattr(ra, "equip_keepsake", lambda *a: {"status": "already_equipped", "owned": owned}
                        if owned is not None else {"status": "rack_unavailable"})
    monkeypatch.setattr(ra, "gift_nectar", lambda *a, **k: {"status": "no_eligible_target"})
    monkeypatch.setattr(ra, "HOUSE_ROUTE", {})
    courtyard = {"room": {"name": "RoomPreRun", "house": True, "combat": False}, "hero": {"dead": True},
                 "house": {"map": "RoomPreRun", "exits": []}, "screens": [], "screen": "InGameUI", "hud": True}
    scene = _scene(name, 29, [])
    scene["room"]["exitsUnlocked"] = False
    scene["doors"] = [{"lit": False, "x": 900.0, "y": 0.0}]
    scene["npcs"] = [{"id": 1, "x": 50.0, "y": 0.0, "usePrompt": True}]
    hidden = {**scene, "npcs": [{**scene["npcs"][0], "usePrompt": False}]}
    frames = list(enumerate([courtyard] * 30 + [hidden] * 16 + [scene] * 12, 1))
    _run_loop_on(monkeypatch, tmp_path, frames, macro=macro, runs=1, no_run_gifts=disabled)
    assert calls and all(call is expected for call in calls)


@pytest.mark.parametrize("room, left, second", [
    ("C_Story01", 3, True), ("C_Story01", 2, True), ("C_Story01", 1, False), ("C_Story01", 0, False),
    ("C_Story01", None, False), ("A_Story01", 3, False), ("B_Story01", 3, False)])
def test_patroclus_heals_him_at_the_doors_unless_defiances_are_spent(room, left, second):
    import scripts.run_agent as ra
    assert ra.dialog_choice(room, left) == (ra.DIALOG_SECOND_CHOICE if second else ra.DIALOG_TOP_CHOICE)


@pytest.mark.parametrize("pips, drawn", [(3, True), (3, False), (1, True), (1, False)])
def test_the_choice_follows_the_pips_drawn_before_the_dialogue_hid_them(monkeypatch, tmp_path, pips, drawn):
    import copy
    import scripts.run_agent as ra
    clicks = []
    room = _scene("C_Story01", 29, [])
    room["room"]["exitsUnlocked"] = False
    room["doors"] = [{"lit": False, "x": 900.0, "y": 0.0}]
    room["npcs"] = [{"id": 1, "x": 50.0, "y": 0.0, "usePrompt": True}]
    room["hero"]["lastStands"] = pips
    talk = copy.deepcopy(room)
    talk["screens"] = ["Dialog"]
    if not drawn:
        del talk["hero"]["lastStands"]
    # A short dialogue first (the gift's), then the talk with its choice.
    frames = [room] * 3 + [talk] * 6 + [room] * 3 + [talk] * 24
    _run_loop_on(monkeypatch, tmp_path, list(enumerate(frames)), macro={
        "click_ui": lambda x, y, **k: clicks.append((x, y)), "talk_to": lambda *a, **k: True,
        "hero_xy": lambda: (0.0, 0.0)})
    choices = [at for at in clicks if at != (1150, 850)]
    assert choices and set(choices) == {ra.DIALOG_SECOND_CHOICE if pips == 3 else ra.DIALOG_TOP_CHOICE}


def test_talk_to_resumes_at_the_next_ring_point(monkeypatch):
    # Review of beb7cce: a budget that ran out before the last point made
    # every retry repeat the same points.
    import math
    clock = [0.0]
    last = []

    def only_last_point(p):
        return bool(last) and math.dist(p, last[0]) < 1

    macro, pos, screens, walks = _talk_fixture(monkeypatch, only_last_point, clock)
    hx, hy = pos[0]
    from agent.macro.driver import ring_points, TALK_RING, TALK_POINTS
    last.append(ring_points(0.0, 0.0, hx, hy, radius=TALK_RING, count=TALK_POINTS)[-1])
    for _ in range(4):
        if macro.talk_to(370001, 0.0, 0.0, timeout=4.5):
            break
    assert screens == ["Dialog"]
    ring = [w for w in walks if math.dist(w, (0, 0)) > 1]
    assert len(ring) == len(set(ring)) == TALK_POINTS  # each point once, none repeated


def test_talk_to_presses_only_on_his_prompt_and_needs_a_dialogue(monkeypatch):
    # Review of beb7cce: a press beside another character or a well could
    # open the wrong screen and count as success.
    macro, pos, screens, _ = _talk_fixture(monkeypatch, lambda p: False)
    presses = []
    macro.interact = lambda: (presses.append(pos[-1]), screens.append("WellShop"))
    assert not macro.talk_to(370001, 0.0, 0.0, timeout=3)
    assert presses == []


def test_talk_to_returns_on_another_overlay_without_spending_the_point(monkeypatch):
    # Review of eb1a2a5: a well screen opened mid-search fell through to
    # walk_to calls and advanced the ring cursor.
    import math
    macro, pos, screens, walks = _talk_fixture(monkeypatch, lambda p: p[0] < -20 and math.dist(p, (0, 0)) <= 70)
    real_walk = macro.walk_to
    opened = []

    def walk(x, y, **k):
        result = real_walk(x, y, **k)
        if math.dist((x, y), (0, 0)) > 1 and not opened:
            opened.append(True)
            screens.append("WellShop")
        return result

    macro.walk_to = walk
    assert not macro.talk_to(370001, 0.0, 0.0, timeout=12)
    ring = [w for w in walks if math.dist(w, (0, 0)) > 1]
    assert len(ring) == 1  # stopped at once
    screens.clear()
    assert macro.talk_to(370001, 0.0, 0.0, timeout=12)
    ring = [w for w in walks if math.dist(w, (0, 0)) > 1]
    assert ring[1] == ring[0]  # the interrupted point is tried again first


def test_talk_to_lets_a_refused_ring_point_replan(monkeypatch):
    # Review of eb1a2a5: a ring point the planner refused once was
    # blacklisted for the visit although a later position routes to it.
    macro, pos, screens, walks = _talk_fixture(monkeypatch, lambda p: False)
    seen = []

    def geometry(x, y, radius, deadline, until=None, door=False, recover_off_floor=False):
        failures = macro.__dict__.setdefault("_geometry_failures", set())
        key = (macro._geometry_visit(macro.obs()), x, y)
        seen.append(key in failures)
        failures.add(key)
        return False

    macro._walk_geometry = geometry
    macro.talk_to(370001, 0.0, 0.0, timeout=12)
    macro.talk_to(370001, 0.0, 0.0, timeout=12)
    assert seen and not any(seen)


def test_failed_story_characters_take_turns(monkeypatch, tmp_path):
    # Review of eb1a2a5: once both had failed, the nearer Bouldy won every
    # retry and Sisyphus's unfinished ring search never resumed.
    calls = []

    def talk_to(npc_id, x, y, timeout=None, *, gift=False):
        calls.append(npc_id)
        return False

    scene = _scene("A_Story01", 11, [])
    scene["view"] = {"x": 0, "y": 0, "halfWidth": 1129, "halfHeight": 635}
    scene["room"]["exitsUnlocked"] = False
    scene["doors"] = [{"lit": False, "x": 900.0, "y": 0.0}]
    scene["npcs"] = [{"id": 1, "x": 300.0, "y": 0.0, "usePrompt": False},
                     {"id": 2, "x": 50.0, "y": 0.0, "usePrompt": False}]
    frames = [(i, scene) for i in range(8)]
    _run_loop_on(monkeypatch, tmp_path, frames, macro={"talk_to": talk_to, "hero_xy": lambda: (0.0, 0.0)})
    assert calls[:4] == [2, 1, 2, 1]


def test_a_chatty_character_does_not_keep_the_turn(monkeypatch, tmp_path):
    # Claude review of eb1a2a5: Bouldy's dialogue opens on every press
    # without unlocking the exit; counting only failures kept choosing him.
    calls = []

    def talk_to(npc_id, x, y, timeout=None, *, gift=False):
        calls.append(npc_id)
        return npc_id == 2  # Bouldy always "succeeds"

    scene = _scene("A_Story01", 11, [])
    scene["view"] = {"x": 0, "y": 0, "halfWidth": 1129, "halfHeight": 635}
    scene["room"]["exitsUnlocked"] = False
    scene["doors"] = [{"lit": False, "x": 900.0, "y": 0.0}]
    scene["npcs"] = [{"id": 1, "x": 300.0, "y": 0.0, "usePrompt": False},
                     {"id": 2, "x": 50.0, "y": 0.0, "usePrompt": True}]
    frames = [(i, scene) for i in range(8)]
    _run_loop_on(monkeypatch, tmp_path, frames, macro={"talk_to": talk_to, "hero_xy": lambda: (0.0, 0.0)})
    assert calls[:4] == [2, 1, 2, 1]


def test_talk_to_stops_a_walk_when_a_screen_opens_mid_leg(monkeypatch):
    # Review of c807fcb: a screen opening during a ring leg did not stop the
    # walk; the leg's stop condition now ends on any screen.
    macro, pos, screens, walks = _talk_fixture(monkeypatch, lambda p: False)
    stops = []

    def walk(x, y, radius=None, timeout=None, until=None):
        walks.append((x, y))
        screens.append("WellShop")
        frame = macro.obs()
        stops.append(until is not None and until(frame))
        return False

    macro.walk_to = walk
    macro.talk_to(370001, 0.0, 0.0, timeout=12)
    assert stops and stops[0]


def test_a_story_room_that_never_unlocks_stops_the_run(monkeypatch, tmp_path):
    # Claude review of 481d6b9: each dialogue resets the watchdog, so
    # alternating characters could loop for ever; the run now stops.
    import scripts.run_agent as ra
    calls = []
    scene = _scene("A_Story01", 11, [])
    scene["view"] = {"x": 0, "y": 0, "halfWidth": 1129, "halfHeight": 635}
    scene["room"]["exitsUnlocked"] = False
    scene["doors"] = [{"lit": False, "x": 900.0, "y": 0.0}]
    scene["npcs"] = [{"id": 1, "x": 300.0, "y": 0.0, "usePrompt": False},
                     {"id": 2, "x": 50.0, "y": 0.0, "usePrompt": True}]
    frames = [(i, scene) for i in range(ra.MAX_STORY_APPROACHES + 10)]
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames,
                              macro={"talk_to": lambda *a, **k: calls.append(a[0]) or a[0] == 2,
                                     "hero_xy": lambda: (0.0, 0.0)})
    assert len(calls) == ra.MAX_STORY_APPROACHES
    assert any("exit still locked" in line for line in printed), printed


def test_walk_holds_back_from_a_mapped_river_with_frames_in_flight(monkeypatch):
    from agent.macro import planner

    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60,
                                transport=0.034, plate=(0, 0), traps=False)
    grid = planner.RoomGrid({
        "room": "B_Test", "blocking_polygons": [], "gap_polygons": [],
        "lava_polygons": [{"id": 1, "vertices": [(170, -500), (500, -500), (500, 500), (170, 500)]}],
    })
    snapshot = macro._snapshot

    def in_asphodel():
        obs, frame, speed, captured = snapshot()
        return {**obs, "room": {"name": "B_Test"}}, frame, speed, captured

    macro._snapshot = in_asphodel
    macro._geometry_view = lambda obs: (grid, None)
    assert not macro.walk_to(700, 0, radius=30, timeout=1)
    assert 25 < max(x for _, x, _ in state["trail"]) < 170


@pytest.mark.parametrize(("hp", "other_reward", "expected"), [
    (64, "Boon", "RoomRewardMaxHealthDrop"),
    (70, "Boon", "Boon"),
    (64, "Story", "Story"),
])
def test_tartarus_door_approach_commits_to_survival_choice(monkeypatch, hp, other_reward, expected):
    macro = Macro(None, None, None)
    obs = {
        "room": {"name": "A_Combat24", "depth": 4, "biome": "Tartarus"},
        "hero": {"x": 0, "y": 0, "hp": hp, "maxHp": 125, "lastStands": 1,
                 "money": 150, "traits": []},
        "doors": [
            {"id": 1, "x": 700, "y": 0, "lit": True, "reward": "RoomRewardMaxHealthDrop"},
            {"id": 2, "x": 300, "y": 0, "lit": True, "reward": other_reward, "god": "AthenaUpgrade"},
            {"id": 3, "x": 200, "y": 0, "lit": True, "reward": "Shop"},
        ],
    }
    macro.obs = lambda: obs
    monkeypatch.setattr(macro, "_walk_geometry", lambda *args, **kwargs: False)

    def walk(x, y, **kwargs):
        obs["hero"].update(x=x, y=y)
        return True

    def interact():
        reached = next(door for door in obs["doors"] if door["x"] == obs["hero"]["x"])
        obs["room"] = {"name": "A_Combat13", "depth": 5, "reward": reached["reward"]}
        obs["doors"] = []

    monkeypatch.setattr(macro, "walk_to", walk)
    monkeypatch.setattr(macro, "interact", interact)
    assert macro.take_door()["reward"] == expected
    assert obs["room"]["reward"] == expected


def test_planned_walk_counts_its_setup_against_the_deadline(monkeypatch):
    # Codex review of d6cc4a4: the planned stage started its own timer after
    # the hero read and the graph load, so 0.4 s of setup ran past the shop
    # deadline (the attempt ended at 8.4 s of an 8 s budget).
    import agent.macro.driver as driver
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])

    def slow_load():
        clock[0] += 0.4
        return {"A_PreBoss01": {}}
    monkeypatch.setattr(driver.walkgraph, "load", slow_load)
    macro = Macro.__new__(Macro)
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.obs = lambda: {"room": {"name": "A_PreBoss01"}}
    walks = []

    def walk_to(*a, timeout=10.0, **k):
        walks.append(timeout)
        clock[0] += min(timeout, 7.0)  # the direct walk stalls for 7 s
        return False
    macro.walk_to = walk_to
    macro._walk_geometry = lambda *a, **k: False
    trail = []

    def walk_trail(room, x, y, radius, deadline, share=1.0):
        trail.append(deadline - clock[0])
        clock[0] = max(clock[0], deadline)  # the trail uses all it is given
        return False
    macro._walk_trail = walk_trail
    assert not macro.walk_with_detours(5000, 0, timeout=20.0, deadline=8.0)
    assert trail == [pytest.approx(0.6)]  # 8 s - 7 s walk - 0.4 s setup
    assert clock[0] <= 8.0 + 1e-9



def _slow_graph(monkeypatch, clock, seconds):
    import agent.macro.driver as driver

    def slow_load():
        clock[0] += seconds
        return {"A_PreBoss01": {}}
    monkeypatch.setattr(driver.walkgraph, "load", slow_load)
    macro = Macro.__new__(Macro)
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.obs = lambda: {"room": {"name": "A_PreBoss01"}}
    return macro


def test_planned_walk_without_a_deadline_keeps_its_old_timing(monkeypatch):
    # Codex review of 74a0c49: house routes and take_door pass no deadline;
    # their allowance still starts after setup, as before.
    import agent.macro.driver as driver
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro = _slow_graph(monkeypatch, clock, 1.5)
    given = []
    macro._walk_trail = lambda room, x, y, radius, deadline, share=1.0: given.append(deadline - clock[0])
    macro.walk_planned(5000, 0, total_timeout=1.0)
    assert given == [pytest.approx(1.0)]


def test_planned_walk_stops_when_planning_uses_up_the_deadline(monkeypatch):
    # Codex review of 74a0c49: graph planning ran to 8.1 s and the trail was
    # still started against an 8 s deadline.
    import agent.macro.driver as driver
    clock = [7.5]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro = _slow_graph(monkeypatch, clock, 0.0)

    def slow_plan(*a, **k):
        clock[0] += 0.6
        return []
    monkeypatch.setattr(driver.walkgraph, "plan", slow_plan)
    macro._walk_trail = lambda *a, **k: pytest.fail("the deadline had passed")
    assert not macro.walk_planned(5000, 0, total_timeout=25.0, deadline=8.0)


def test_detour_stages_never_get_a_non_positive_timeout(monkeypatch):
    # Codex reviews of d6cc4a4 and 74a0c49: the guard and the argument read
    # the clock separately, so a clock crossing the deadline between them
    # passed a negative timeout to walk_to, or a geometry deadline past the
    # shop's. Every clock read here advances 0.02 s.
    import agent.macro.driver as driver
    clock = [7.91]

    def tick():
        clock[0] += 0.02
        return clock[0]
    monkeypatch.setattr(driver.time, "monotonic", tick)
    macro = Macro.__new__(Macro)
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.obs = lambda: {}
    timeouts, geometry = [], []

    def walk_to(*a, timeout=10.0, **k):
        timeouts.append(timeout)
        return False
    macro.walk_to = walk_to
    macro._walk_geometry = lambda x, y, radius, until, **k: geometry.append(until) or False
    macro.walk_planned = lambda *a, total_timeout=25.0, **k: walk_to(timeout=total_timeout)
    macro.walk_with_detours(5000, 0, timeout=20.0, deadline=8.0)
    assert timeouts and all(t > 0 for t in timeouts)
    assert geometry and all(g <= 8.0 + 1e-9 for g in geometry)


def _crossing_macro(monkeypatch, start):
    """A macro whose every hero read takes 0.2 s of a fake clock, and whose
    walk_to records the clock when it starts."""
    import agent.macro.driver as driver
    clock = [start]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.walkgraph, "load", lambda: {"R": {}})
    monkeypatch.setattr(driver.walkgraph, "hazard_cells", lambda obs: set())
    macro = Macro.__new__(Macro)

    def hero_xy():
        clock[0] += 0.2
        return (0.0, 0.0)
    macro.hero_xy = hero_xy
    macro.obs = lambda: {"room": {"name": "R"}}
    starts = []

    def walk_to(*a, timeout=10.0, **k):
        starts.append(clock[0])
        return False
    macro.walk_to = walk_to
    return macro, clock, starts


def test_no_graph_replan_after_the_trail_used_the_deadline(monkeypatch):
    # Codex review of b4f7fe0: the trail returned at 8.0 s and a replan ran on.
    import agent.macro.driver as driver
    macro, clock, starts = _crossing_macro(monkeypatch, 7.0)
    plans = []
    monkeypatch.setattr(driver.walkgraph, "plan", lambda *a, **k: plans.append(1) or [(50.0, 0.0)])

    def trail(*a, **k):
        clock[0] = 8.0
        return False
    macro._walk_trail = trail
    assert not macro.walk_planned(5000, 0, total_timeout=25.0, deadline=8.0)
    assert len(plans) == 1 and starts == []


def _open_floor_walk(monkeypatch, *, start, read_cost):
    """Walk east on open floor. Every bridge read costs `read_cost` seconds
    of a fake clock. Returns the macro, the clock and the times at which a
    movement key was pressed."""
    import math
    import types
    import agent.macro.driver as driver
    from agent.macro.rules import _SECTORS
    clock = [start]
    hero = {"x": 0.0, "y": 0.0}
    frame = [0]

    def view():
        return {"hero": dict(hero)}

    class Bridge:
        @property
        def latest_obs(self):
            clock[0] += read_cost
            frame[0] += 1
            return types.SimpleNamespace(frame=frame[0], data={"speed": 1.0, "obs": view()})

    macro = Macro.__new__(Macro)
    macro.bridge = Bridge()
    macro.obs = view
    macro.hero_xy = lambda: (hero["x"], hero["y"])
    held, pressed = [None], []

    class C:
        def apply(self, action):
            held[0] = action.movement
            if action.movement is not None:
                pressed.append(clock[0])

        def tap(self, *a, **k):
            pressed.append(clock[0])

    macro.c = C()

    def sleep(s):
        clock[0] += s
        if held[0] is not None:
            k = _SECTORS.index(held[0])
            hero["x"] += math.cos(k * math.pi / 4) * 540.0 * s
            hero["y"] -= math.sin(k * math.pi / 4) * 540.0 * s

    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver.time, "sleep", sleep)
    return macro, clock, pressed


def test_walk_sends_no_movement_after_its_deadline(monkeypatch):
    # Codex review of 05e859e: the loop checked the deadline, then the first
    # frame read returned after it and a movement key was still sent.
    macro, clock, pressed = _open_floor_walk(monkeypatch, start=0.0, read_cost=0.0)
    frames = [0]

    def late_snapshot():
        # The first frame arrives fresh at 0.15 s, after the 0.1 s deadline.
        clock[0] += 0.15
        frames[0] += 1
        return macro.obs(), frames[0], 1.0, clock[0]
    macro._snapshot = late_snapshot
    macro._walk_stop_at = 0.1  # a shop deadline
    macro.walk_to(5000.0, 0.0, radius=30, timeout=4.0)
    assert all(t < 0.1 for t in pressed)


def test_walk_without_a_shop_deadline_keeps_its_old_timing(monkeypatch):
    # Codex review of 089016c: the no-movement guard applies only under a
    # shop deadline; a plain walk whose first frame comes late still walks.
    macro, clock, pressed = _open_floor_walk(monkeypatch, start=0.0, read_cost=0.0)
    frames = [0]

    def late_snapshot():
        clock[0] += 0.15
        frames[0] += 1
        return macro.obs(), frames[0], 1.0, clock[0]
    macro._snapshot = late_snapshot
    macro.walk_to(5000.0, 0.0, radius=30, timeout=0.1)
    assert pressed


def test_no_dash_tap_once_the_direction_key_passes_the_stop(monkeypatch):
    # Codex review of 089016c: the stop was checked before the direction key,
    # and the dash tap that followed came after the deadline.
    import agent.macro.driver as driver
    macro, clock, pressed = _open_floor_walk(monkeypatch, start=7.99, read_cost=0.0)
    taps = []

    class C:
        def apply(self, action):
            clock[0] += 0.02  # the controller's own checks take time

        def tap(self, key, **k):
            taps.append((key, clock[0]))
    macro.c = C()
    macro._known_landing = lambda *a: True
    macro._ensure_safe = lambda: None
    monkeypatch.setattr(driver, "_wait", lambda s: None)
    macro._walk_stop_at = 8.0
    macro.dash_towards(500.0, 0.0)
    assert taps == []


def test_an_enclosing_stop_caps_a_stale_walk_timeout(monkeypatch):
    # Codex review of 05e859e: a geometry leg computed 0.1 s at 7.9 s, a
    # check ran to 8.1 s, and the walk still had its full 0.1 s.
    macro, clock, pressed = _open_floor_walk(monkeypatch, start=0.0, read_cost=0.01)
    macro._walk_stop_at = 0.5
    macro.walk_to(5000.0, 0.0, radius=30, timeout=4.0)
    assert pressed and all(t < 0.5 for t in pressed)


def test_walk_with_detours_sets_and_clears_the_stop(monkeypatch):
    import agent.macro.driver as driver
    monkeypatch.setattr(driver.time, "monotonic", lambda: 0.0)
    macro, calls = make_macro([False] * 20)
    seen = []
    macro._walk_geometry = lambda *a, **k: seen.append(macro.__dict__.get("_walk_stop_at")) or False
    macro.walk_with_detours(1000, 0, deadline=8.0)
    assert seen == [8.0] and macro.__dict__.get("_walk_stop_at") is None
    macro.walk_with_detours(1000, 0)
    assert seen == [8.0, None]


def test_no_dash_after_an_enclosing_stop(monkeypatch):
    import agent.macro.driver as driver
    macro, clock, pressed = _open_floor_walk(monkeypatch, start=9.0, read_cost=0.0)
    macro._known_landing = lambda *a: True
    macro._ensure_safe = lambda: None
    macro._walk_stop_at = 8.0
    assert macro.dash_towards(500.0, 0.0) is None
    assert pressed == []
    del macro._walk_stop_at
    driver_wait = driver._wait
    monkeypatch.setattr(driver, "_wait", lambda s: None)
    macro.dash_towards(500.0, 0.0)
    assert pressed  # without a stop the dash goes ahead
    monkeypatch.setattr(driver, "_wait", driver_wait)


def test_stop_gate_turns_late_presses_into_releases(monkeypatch):
    # Codex review of 344f625: checks placed before slow steps (aiming, trap
    # clearance) let a press through a few milliseconds after the deadline.
    # The gate checks right at the controller call.
    import agent.macro.driver as driver
    from agent.input import Action
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    sent = []

    class Inner:
        def apply(self, action):
            sent.append(("apply", action))

        def tap(self, button, hold_s=0.08):
            sent.append(("tap", button))

        release_all = "passed through"
    gate = driver._StopGate(Inner(), 0.5)
    gate.apply(Action(movement="right"))
    gate.tap("attack")
    clock[0] = 0.51
    gate.apply(Action(movement="right"))
    gate.apply(Action(aim=(0.5, 0.5)))
    gate.tap("attack")
    gate.apply(Action())
    assert sent == [("apply", Action(movement="right")), ("tap", "attack"),
                    ("apply", Action()), ("apply", Action()), ("apply", Action())]
    assert gate.release_all == "passed through"


def test_walk_with_detours_gates_the_controller_only_under_a_deadline(monkeypatch):
    import agent.macro.driver as driver
    monkeypatch.setattr(driver.time, "monotonic", lambda: 0.0)
    macro, calls = make_macro([False] * 20)
    original = object()
    macro.c = original
    seen = []
    macro._walk_geometry = lambda *a, **k: seen.append(macro.c) or False
    macro.walk_with_detours(1000, 0, deadline=8.0)
    assert isinstance(seen[0], driver._StopGate) and macro.c is original
    macro.walk_with_detours(1000, 0)
    assert seen[1] is original


def test_pot_swing_after_a_slow_aim_is_dropped(monkeypatch):
    # Codex review of 344f625: aiming began at 0.49 s, returned at 0.51 s,
    # and the attack tap followed after a 0.5 s deadline.
    import agent.macro.driver as driver
    from agent.input import Action
    clock = [0.49]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    taps = []

    class Slow:
        def apply(self, action):
            if action.aim is not None:
                clock[0] += 0.02

        def tap(self, button, hold_s=0.08):
            taps.append(button)
    gate = driver._StopGate(Slow(), 0.5)
    gate.apply(Action(aim=(0.4, 0.4)))
    gate.tap("attack")
    assert taps == []


@pytest.mark.parametrize(("room_name", "next_room"), [("A_Combat09", "A_Combat10"), ("B_Boss01", "B_PostBoss01")])
def test_runner_stays_on_pickups_after_an_unconfirmed_press(monkeypatch, tmp_path, room_name, next_room):
    # Grok review of 1fc3f94: a missed press on a heart must not leave by a lit door.
    room = _scene(room_name, 2, [])
    room["pickups"] = [{"id": 7, "x": 10, "y": 0, "kind": "consumable"}]
    room["doors"] = [{"id": 11, "x": 400, "y": 0, "lit": True, "reward": "Boon"}]
    room["room"]["exitsUnlocked"] = True
    arrived = _scene(next_room, 3, [])
    events, pressed = [], iter([True, False])
    last = [False]

    def collect_pickups():
        events.append("collect")
        last[0] = next(pressed, False)
        return 0

    def take_door(*, budget, before_press):
        events.append("door")
        return room["doors"][0]

    _run_loop_on(monkeypatch, tmp_path, [(1, room), (2, room), (3, room), (4, arrived), (5, arrived)],
                 macro={"collect_pickups": collect_pickups, "take_door": take_door,
                        "last_pass_pressed": lambda: last[0]})
    assert events[:2] == ["collect", "collect"]


def _thanatos_room(combat=False):
    # Live087, C_Combat05 (depth 29): after Thanatos's kill contest the exits
    # stay locked and the doors unlit until the hero talks to him; the mod
    # lists him only as an npcs row (position and drawn prompt).
    scene = _door_scene("C_Combat05", 29, combat=combat, lit=False)
    scene["view"] = {"x": 7700, "y": 8780, "halfWidth": 1129, "halfHeight": 635}
    scene["room"]["exitsUnlocked"] = False
    scene["doors"] = [{"lit": False, "x": 7570.5, "y": 8601.1}, {"lit": False, "x": 6945.7, "y": 8915.2}]
    scene["npcs"] = [{"id": 1000001, "x": 8227.9, "y": 8780.5, "usePrompt": False}]
    return scene


def test_a_character_left_after_the_fight_is_talked_to(monkeypatch, tmp_path):
    talks, fights = [], []
    frames = [(1, _thanatos_room(combat=True))] + [(2 + i, _thanatos_room()) for i in range(4)]
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, fights), env=_FightEnv(),
                              episode_fn=_fight,
                              macro={"talk_to": lambda *a, **k: talks.append(a[:3]) or False,
                                     "hero_xy": lambda: (7994.5, 9231.3)})
    assert fights == ["fight"], printed
    assert talks and talks[0] == (1000001, 8227.9, 8780.5), printed
    assert "locked room: approaching character 1000001" in printed


@pytest.mark.parametrize("fought", [False, True])
def test_runner_searches_before_approaching_an_unseen_character(monkeypatch, tmp_path, fought):
    import scripts.run_agent as ra

    monkeypatch.setattr(ra, "CHARACTER_LOCK_SETTLE_S", 0)
    room = _thanatos_room()
    if not fought:
        room["room"]["name"] = "C_Story01"
    hidden = {**room, "view": {**room["view"], "x": 6000}}
    moved = {**hidden, "npcs": [{"id": 1000001, "x": 10000, "y": 8780.5}]}
    combat = {**room, "room": {**room["room"], "combat": True}}
    frames = [(1, combat)] if fought else []
    frames.extend([(2, hidden), (3, moved), (4, room)])
    calls = []

    def search(visited, refused, deadline, *, npc_id, remembered):
        calls.append(("search", npc_id))
        goal = (1, len(calls))
        visited.add(goal)
        return goal

    _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, []), env=_FightEnv(),
                 episode_fn=_fight, macro={"search_character": search,
                                           "talk_to": lambda *a, **k: calls.append(a[:3]),
                                           "hero_xy": lambda: (0.0, 0.0)})
    assert calls[:3] == [("search", None), ("search", None), (1000001, 8227.9, 8780.5)]


def test_remembered_walks_leave_the_approach_budget_for_the_prompt(monkeypatch, tmp_path):
    room = _thanatos_room()
    room["room"]["name"] = "C_Story01"
    hidden = {**room, "view": {**room["view"], "x": 6000}}
    prompt = {**room, "npcs": [{**room["npcs"][0], "usePrompt": True}]}
    events = []

    def search(visited, refused, deadline, *, npc_id, remembered):
        assert remembered == [(8227.9, 8780.5)]
        events.append("search")

    scenes = [room, *[hidden] * 16, prompt]
    _run_loop_on(monkeypatch, tmp_path, list(enumerate(scenes, 1)),
                 macro={"search_character": search, "talk_to": lambda *a, **k: events.append("talk"),
                        "hero_xy": lambda: (0.0, 0.0)})
    assert events[:18] == ["talk", *(["search"] * 16), "talk"]


@pytest.mark.parametrize(("limit", "expected"), [("time", 9), ("reached", 12), ("refused", 12)])
def test_character_search_budget_ends_movement(monkeypatch, tmp_path, limit, expected):
    import scripts.run_agent as ra

    clock, calls = [100.0], []
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])
    room = _thanatos_room()
    room["room"]["name"] = "C_Story01"
    room["npcs"] = []

    def search(visited, refused, deadline, **kwargs):
        assert deadline == (190.0 if limit == "time" else clock[0] + 90.0)
        calls.append(deadline)
        if limit == "time":
            clock[0] += 10
        elif limit == "reached":
            visited.add(len(calls))
        else:
            refused[len(calls)] = 2
        return (len(calls), 0)

    _run_loop_on(monkeypatch, tmp_path, [(i, room) for i in range(1, 25)],
                 macro={"search_character": search, "hero_xy": lambda: (0.0, 0.0)})
    assert len(calls) == expected


def test_character_search_leaves_time_for_talk_before_watchdog(monkeypatch, tmp_path):
    import scripts.run_agent as ra

    monkeypatch.setattr(ra, "ROOM_STALL_S", 48)
    monkeypatch.setattr(ra.time, "monotonic", lambda: 100.0)
    room = _thanatos_room()
    room["room"]["name"] = "C_Story01"
    room["npcs"] = []
    ends = []
    _run_loop_on(monkeypatch, tmp_path, [(1, room)],
                 macro={"search_character": lambda visited, refused, end, **kw: ends.append(end),
                        "hero_xy": lambda: (0.0, 0.0)})
    assert ends and set(ends) == {112.0}


@pytest.mark.parametrize("seen", [False, True])
def test_fought_search_requires_a_sighting_and_a_settled_lock(monkeypatch, tmp_path, seen):
    import scripts.run_agent as ra

    clock, calls = [100.0], []
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])
    fight = _thanatos_room(combat=True)
    if not seen:
        fight["room"]["name"] = "C_MiniBoss01"
        fight["npcs"] = []
    locked = {**fight, "room": {**fight["room"], "combat": False}, "npcs": []}

    class Frames(list):
        def __getitem__(self, index):
            clock[0] = 100.0 + index
            return super().__getitem__(index)

    scenes = Frames([(1, fight), *((i, locked) for i in range(2, 8))])
    _run_loop_on(monkeypatch, tmp_path, scenes, rec=_fight_rec(tmp_path, []), env=_FightEnv(),
                 episode_fn=_fight, macro={"search_character": lambda *a, **k: calls.append(clock[0]),
                                           "hero_xy": lambda: (0.0, 0.0)})
    assert (min(calls) == 103.0) if seen else not calls


def test_a_fought_room_stops_approaching_at_the_cap(monkeypatch, tmp_path):
    import scripts.run_agent as ra
    talks = []
    frames = [(1, _thanatos_room(combat=True))] + [(2 + i, _thanatos_room())
                                                   for i in range(ra.MAX_STORY_APPROACHES + 10)]
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, []), env=_FightEnv(),
                              episode_fn=_fight,
                              macro={"talk_to": lambda *a, **k: talks.append(a[0]) or True,
                                     "hero_xy": lambda: (0.0, 0.0)})
    assert len(talks) == ra.MAX_STORY_APPROACHES
    assert any("locked room: exit still locked" in line and "room watchdog" in line for line in printed), printed


def test_hidden_thanatos_is_searched_for_before_the_second_round(monkeypatch, tmp_path):
    import scripts.run_agent as ra

    tick, events = [100.0], []

    def monotonic():
        tick[0] += 0.02
        return tick[0]

    monkeypatch.setattr(ra.time, "monotonic", monotonic)
    original = _thanatos_room()
    relocated = _thanatos_room()
    relocated["npcs"][0]["x"] -= 824
    hidden = {**relocated, "view": {**relocated["view"], "x": 9000}}
    scenes = [_thanatos_room(combat=True), *([original] * 12), *([hidden] * 3), *([relocated] * 40)]
    _run_loop_on(monkeypatch, tmp_path, list(enumerate(scenes, 1)), rec=_fight_rec(tmp_path, []), env=_FightEnv(),
                 episode_fn=_fight, macro={"search_character": lambda *a, **k: events.append("search"),
                                           "talk_to": lambda npc_id, x, y, **kw: events.append(round(x)),
                                           "hero_xy": lambda: (0.0, 0.0)})
    assert events == [8228] * 12 + ["search"] * 3 + [7404] * 12


def test_no_viewpoint_left_ends_the_search_until_he_is_seen_elsewhere(monkeypatch, tmp_path):
    import scripts.run_agent as ra

    monkeypatch.setattr(ra, "CHARACTER_LOCK_SETTLE_S", 0)
    original, relocated = _thanatos_room(), _thanatos_room()
    relocated["npcs"][0]["x"] -= 824
    hidden = {**original, "view": {**original["view"], "x": 6000}}
    lost = {**relocated, "view": {**relocated["view"], "x": 5000}}
    scenes = [_thanatos_room(combat=True), *([hidden] * 4), relocated, *([lost] * 4)]
    events = []
    _run_loop_on(monkeypatch, tmp_path, list(enumerate(scenes, 1)), rec=_fight_rec(tmp_path, []), env=_FightEnv(),
                 episode_fn=_fight, macro={"search_character": lambda *a, **k: events.append("search") or False,
                                           "talk_to": lambda npc_id, x, y, **kw: events.append(round(x)),
                                           "hero_xy": lambda: (0.0, 0.0)})
    assert events == ["search", 7404, "search"]


def _thanatos_after_the_cap(monkeypatch, tmp_path, stands, view=None, others=()):
    """The places where he was approached, and what was logged; `stands`: how far he has moved, and for how many looks."""
    import json

    import scripts.run_agent as ra
    talks, frames, now = [], [(1, _thanatos_room(combat=True))], [1000.0]

    def monotonic():
        now[0] += 0.02
        return now[0]

    monkeypatch.setattr(ra.time, "monotonic", monotonic)
    for moved, looks in stands:
        for _ in range(looks):
            scene = _thanatos_room()
            scene["npcs"][0]["x"] -= moved
            scene["npcs"] += others
            scene["view"] = view or {"x": 7700.0, "y": 8780.0, "halfWidth": 1129, "halfHeight": 635}
            frames.append((len(frames) + 1, scene))
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, []), env=_FightEnv(),
                              episode_fn=_fight,
                              macro={"talk_to": lambda *a, **k: talks.append(round(8227.9 - a[1]) if a[0] == 1000001 else a[0]) or False,
                                     "hero_xy": lambda: (0.0, 0.0)})
    log = tmp_path / "stalls.jsonl"
    return talks, [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else [], printed


@pytest.mark.parametrize("stands, second", [
    ([(0, 60)], None), ([(0, 20), (60, 60)], None), ([(0, 20), (824, 60)], 824),
    ([(0, 20), (824, 60), (1700, 60)], 824),  # once only
    ([(0, 20), *((step, 1) for step in range(40, 800, 40)), (800, 60)], 800)])  # not while he walks
def test_a_character_who_moves_after_the_cap_is_approached_once_more(monkeypatch, tmp_path, stands, second):
    # live137, A_Combat14: twelve approaches were spent before Thanatos teleported to where a way led.
    import scripts.run_agent as ra
    talks, logged, printed = _thanatos_after_the_cap(monkeypatch, tmp_path, stands)
    cap = ra.MAX_STORY_APPROACHES
    assert talks == [0] * cap + ([second] * cap if second else []), printed
    assert [row["event"] for row in logged] == (["talk_renewed"] if second else [])
    assert sum("exit still locked" in line for line in printed) == (2 if second else 1)


def test_only_one_seen_where_he_now_stands_is_approached_again(monkeypatch, tmp_path):
    # Nobody knows that he has moved while he is out of the picture (Codex' review).
    import scripts.run_agent as ra
    far = {"x": 9000.0, "y": 8780.0, "halfWidth": 1129, "halfHeight": 635}
    talks, logged, printed = _thanatos_after_the_cap(monkeypatch, tmp_path, [(0, 20), (824, 60)], view=far)
    assert talks == [0] * ra.MAX_STORY_APPROACHES and not logged, printed


def test_the_second_round_is_for_the_one_who_moved(monkeypatch, tmp_path):
    import scripts.run_agent as ra
    other = {"id": 5, "x": 7400.0, "y": 8780.0, "usePrompt": False}
    talks, _, printed = _thanatos_after_the_cap(monkeypatch, tmp_path, [(0, 20), (824, 60)], others=[other])
    cap = ra.MAX_STORY_APPROACHES
    assert sorted(set(talks[:cap])) == [0, 5] and talks[cap:] == [824] * cap, printed


def test_a_teleport_between_two_approaches_counts_too(monkeypatch, tmp_path):
    import scripts.run_agent as ra
    talks, _, printed = _thanatos_after_the_cap(monkeypatch, tmp_path, [(0, 6), (824, 100)])
    assert talks[0] == 0 and len(talks) == 2 * ra.MAX_STORY_APPROACHES and talks[-1] == 824, printed


@pytest.mark.parametrize("name", ["C_Combat05", "A_Shop01"])
def test_a_character_in_an_unfought_room_is_not_approached(monkeypatch, tmp_path, name):
    # Before Thanatos's contest starts (his intro, exits locked, no fight
    # yet) and in Charon's shop, walking to the character is not the way on.
    talks = []
    scene = _thanatos_room()
    scene["room"]["name"] = name
    _, printed = _run_loop_on(monkeypatch, tmp_path, [(i, scene) for i in range(6)],
                              macro={"talk_to": lambda *a, **k: talks.append(a[0]) or False,
                                     "hero_xy": lambda: (0.0, 0.0)})
    assert talks == [], printed


def test_talk_to_rebuilds_its_ring_when_the_character_moves(monkeypatch):
    # Codex review of a8c75b5: after a 900-unit teleport the retries walked
    # the old ring, every point >= 835 units from him.
    import math
    from agent.macro.driver import TALK_RING
    macro, pos, screens, walks = _talk_fixture(monkeypatch, lambda p: False)
    assert not macro.talk_to(370001, 0.0, 0.0, timeout=12)
    walks.clear()
    assert not macro.talk_to(370001, 900.0, 0.0, timeout=12)
    assert walks and all(math.dist(w, (900, 0)) <= TALK_RING + 1 for w in walks), walks


def test_talk_to_keeps_its_ring_for_a_small_shift(monkeypatch):
    # A character fidgeting in place keeps his ring cursor (review of beb7cce).
    import math
    macro, pos, screens, walks = _talk_fixture(monkeypatch, lambda p: False)
    clock = [0.0]
    from agent.macro import driver
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    real_walk = macro.walk_to

    def walk(x, y, **k):
        clock[0] += 2.0
        return real_walk(x, y, **k)

    macro.walk_to = walk
    macro.talk_to(370001, 0.0, 0.0, timeout=5)
    first = [w for w in walks if math.dist(w, (0, 0)) > 1]
    walks.clear()
    macro.talk_to(370001, 30.0, 0.0, timeout=5)
    ring = [w for w in walks if math.dist(w, (0, 0)) > 1]
    assert ring and ring[0] not in first  # resumed at the next point of the same ring
    assert (0, 0) not in walks  # no fresh straight approach


@pytest.mark.parametrize("event", ["pickup", "unlocked"])
def test_talk_to_hands_back_when_a_reward_appears_or_the_exits_unlock(monkeypatch, event):
    # Codex review of a8c75b5: Thanatos's reward can spawn, or the exits
    # unlock, while the hero walks to him; the run loop must take over.
    macro, pos, screens, walks = _talk_fixture(monkeypatch, lambda p: False)
    base = macro.obs
    stops = []

    def obs():
        frame = base()
        if walks:
            if event == "pickup":
                frame["pickups"] = [{"id": 5, "x": 10.0, "y": 0.0, "kind": "consumable"}]
            else:
                frame["room"]["exitsUnlocked"] = True
        else:
            frame["room"]["exitsUnlocked"] = False
        return frame

    real_walk = macro.walk_to

    def walk(x, y, radius=None, timeout=None, until=None):
        result = real_walk(x, y, radius=radius, timeout=timeout, until=until)
        stops.append(until is not None and until(macro.obs()))
        return result

    macro.obs = obs
    macro.walk_to = walk
    assert not macro.talk_to(370001, 0.0, 0.0, timeout=12)
    assert len(walks) == 1 and stops == [True], walks


def test_a_fought_room_at_the_approach_cap_waits_for_the_room_watchdog(monkeypatch, tmp_path):
    # Lead review of a8c75b5 (task 142): the cap no longer ends the batch in a
    # fought room; the watchdog decides (give up the run and continue).
    import scripts.run_agent as ra
    clock = [0.0]
    monkeypatch.setattr(ra.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ra, "ROOM_STALL_S", 20.0)  # inside the helper's 1-minute run budget
    talks = []

    class Frames(list):
        def __getitem__(self, i):
            clock[0] += 0.5
            return super().__getitem__(i)

    frames = Frames([(1, _thanatos_room(combat=True))] + [(2, _thanatos_room()) for _ in range(60)])
    _, printed = _run_loop_on(monkeypatch, tmp_path, frames, rec=_fight_rec(tmp_path, []), env=_FightEnv(),
                              episode_fn=_fight,
                              macro={"talk_to": lambda *a, **k: talks.append(a[0]) or False,
                                     "hero_xy": lambda: (0.0, 0.0)})
    assert len(talks) == ra.MAX_STORY_APPROACHES
    waiting = [line for line in printed if "waiting for the room watchdog" in line]
    assert len(waiting) == 1, printed
    assert not any("giving up the escape" in line for line in printed), printed
    assert any(line.startswith("stuck in") for line in printed), printed
