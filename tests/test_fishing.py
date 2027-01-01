import itertools
import math
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from agent.input.controller import InputStopped
from agent.macro import fishing, planner
from agent.macro.driver import MacroError


SPOT = {"id": 20, "x": 10, "y": 15, "promptTarget": True}
CHEF = {"id": 21, "x": 20, "y": 30, "promptTarget": True}


def frame(**fields):
    return {"room": {"name": "B_Combat01", "depth": 20, "biome": "Asphodel"},
            "hero": {"x": 1, "y": 5, "hp": 100}, "doors": [{"lit": True}],
            "screen": "InGameUI", "fishing": {"spot": SPOT}} | fields


class Pier:
    def __init__(self, monkeypatch, step, rows, stop=None):
        self.now = 0
        self.presses = []
        self.frame = frame()
        self.rows = rows
        self.step = step
        self.stop = stop
        self.c = SimpleNamespace(ensure_safe=self.ensure_safe)
        monkeypatch.setattr(fishing, "time", SimpleNamespace(monotonic=lambda: self.now, sleep=self.sleep))
        monkeypatch.setattr(fishing, "_stand_safe", lambda macro, obs: True)

    def sleep(self, _):
        self.now = round(self.now + self.step, 5)

    def ensure_safe(self):
        if self.stop is not None and self.now >= self.stop:
            raise InputStopped("STOP")

    def obs(self):
        return self.rows(self) if self.presses else self.frame

    policy_obs = obs

    def _snapshot(self):
        return self.obs(), round(self.now / self.step), 1.0, self.now

    @staticmethod
    def _obs_xy(obs):
        return obs["hero"].get("x"), obs["hero"].get("y")

    @staticmethod
    def _geometry_visit(obs):
        return obs["room"]["name"], obs["room"]["depth"]

    def interact(self):
        self.presses.append(self.now)
        return True

    def _input_stop(self, end):
        return nullcontext(end)


def run(pier):
    events = []
    fishing.fish(pier, SPOT, lambda event, **fields: events.append((event, fields)))
    assert pier.fishing_tried
    return dict(events)["end"], events


@pytest.mark.parametrize("step", [0.05, 0.07, 0.09, 0.11])
def test_reels_only_after_the_real_dip_and_waits_for_the_result(monkeypatch, step):
    def rows(pier):
        now = pier.now
        if len(pier.presses) == 2:
            return frame(fishing={"phase": "reeling", "result": "good"} if now < 5 else {"phase": "ready"})
        start, pose = (0, "idle") if now < 1 else (1, "false_dip") if now < 3 else (3, "dip")
        return frame(fishing={"phase": "casting", "bobber": {"pose": pose, "age": round(now - start, 2)}})

    pier = Pier(monkeypatch, step, rows)
    result, events = run(pier)
    assert len(pier.presses) == 2 and 0.24 <= pier.presses[1] - 3 < 0.52
    assert [fields["pose"] for event, fields in events if event == "bobber"] == ["false_dip", "dip"]
    assert result["shown_result"] == "good" and result["status"] == "finished" and result["seconds"] >= 5


@pytest.mark.parametrize(("change", "status", "presses"), [
    ({"hero": {"hp": 95}}, "hit", 2),  # one more press lets go of the rod
    ({"screens": ["Dialog"]}, "room_or_screen_changed", 1),
    ({"enemies": [{"id": 99}]}, "room_or_screen_changed", 2),
    ({"room": {"name": "B_Combat02", "depth": 21}}, "room_or_screen_changed", 1),
    ({}, "timeout", 1),
    (None, "bridge_lost", 1),
])
def test_failures_during_fishing_press_again_only_to_let_go(monkeypatch, change, status, presses):
    def rows(pier):
        if pier.now >= 1 and change is None:
            raise MacroError("no observation")
        return frame(fishing={"phase": "casting"}, **(change if pier.now >= 1 else {}))

    pier = Pier(monkeypatch, 0.11, rows)
    result, _ = run(pier)
    assert result["status"] == status and pier.presses[0] == 0 and len(pier.presses) == presses


def test_stop_interrupts_the_poll_without_any_reel(monkeypatch):
    pier = Pier(monkeypatch, 0.11, lambda _: frame(fishing={"phase": "casting"}), stop=0.5)
    with pytest.raises(InputStopped, match="STOP"):
        run(pier)
    assert pier.presses == [0]


def test_stale_dip_and_resurface_do_not_trigger_a_press(monkeypatch):
    def rows(pier):
        if pier.now >= 3:
            return frame(fishing={"phase": "ready", "result": "failed"})
        return frame(fishing={"phase": "casting", "bobber": {
            "pose": "dip" if pier.now < 1 else "resurface", "age": 0.62}})

    pier = Pier(monkeypatch, 0.09, rows)
    result, _ = run(pier)
    assert pier.presses == [0] and result["shown_result"] == "failed"


def test_skips_a_cast_at_a_speed_where_neither_reel_window_fits(monkeypatch):
    pier = Pier(monkeypatch, 0.09, lambda _: frame())
    pier._snapshot = lambda: (pier.obs(), 1, 4.0, pier.now)
    result, _ = run(pier)
    assert pier.presses == [] and result["status"] == "reaction_window_unavailable"


@pytest.mark.parametrize("room", [
    {"name": "A_Boss01", "biome": "Tartarus"},
    {"name": "D_Mini01", "biome": "Styx"},
    {"name": "B_Combat01", "biome": "Asphodel", "combat": True},
])
def test_fishing_skips_hazardous_rooms(room):
    assert fishing.fishing_spot(frame(room=room)) is None


def test_fishing_does_not_preempt_a_room_reward():
    assert fishing.fishing_spot(frame(pickups=[{"id": 42, "blocking": True}])) is None


def box(left, top, right, bottom):
    return {"vertices": [(left, top), (right, top), (right, bottom), (left, bottom)], "kind": "Wall"}


def shore(*walls, mirror=None, **fields):
    """A map with a rail between the spot at (10, 15) and the floor below it, and him on that floor."""
    grid = planner.RoomGrid({"blocking_polygons": [box(-900, -900, 900, 60), *walls], "gap_polygons": [], **fields})
    return grid, mirror


def approach(monkeypatch, view, arrives=None, **fields):
    """The walks ordered when the prompt shows only from the walk numbered `arrives`."""
    pier = Pier(monkeypatch, 0.07, lambda _: frame(fishing={"phase": "ready"}))
    fields = {"hero": {"x": 10, "y": 500, "hp": 100}} | fields
    pier.frame = frame(fishing={"spot": SPOT | {"promptTarget": False}}, **fields)
    pier._geometry_view = lambda obs: view
    calls = []

    def walk(x, y, radius, deadline, **kwargs):
        calls.append(((x, y), radius, kwargs))
        if len(calls) == arrives:
            pier.frame = frame(**fields)

    pier._walk_geometry = walk
    result, events = run(pier)
    return pier, calls, result, events


def test_unmapped_approach_sends_no_walk_or_press(monkeypatch):
    pier, calls, result, _ = approach(monkeypatch, (None, None))
    assert result["status"] == "prompt_unavailable" and pier.presses == [] and calls == []


def test_he_walks_to_floor_beside_the_spot_and_casts_from_there(monkeypatch):
    view = shore()
    # The cause of live152: no way to the spot itself, whatever the radius.
    assert view[0].plan((10, 500), (10, 15), 280, narrow=True, walk_ok=lambda _: True) is None
    pier, calls, _, events = approach(monkeypatch, view, arrives=1)
    (place, radius, options), = calls
    assert 60 < place[1] < 200 and abs(place[0] - 10) <= 40 and radius <= 30
    assert options["lava_walks"] is False and options["rescue_lava"] is False
    assert "reached" in [event for event, _ in events] and pier.presses[0] >= 0


def test_a_place_he_cannot_use_is_followed_by_others_apart_from_it(monkeypatch):
    pier, calls, result, _ = approach(monkeypatch, shore())
    places = [place for place, _, _ in calls]
    assert len(places) == 3 and pier.presses == [] and result["status"] == "prompt_unavailable"
    assert all(math.dist(a, b) >= 100 for a, b in itertools.combinations(places, 2))
    assert all(math.dist(place, (10, 15)) <= 280 for place in places)


def test_the_second_place_is_enough_when_the_first_fails(monkeypatch):
    pier, calls, _, events = approach(monkeypatch, shore(), arrives=2)
    assert len(calls) == 2 and "reached" in [event for event, _ in events] and pier.presses[0] >= 0


def test_floor_he_cannot_get_to_takes_none_of_the_places(monkeypatch):
    # A walled strip right beside the spot, and open floor beyond it.
    strip = [box(-300, 200, 300, 210), box(-300, 60, -290, 210), box(290, 60, 300, 210)]
    _, calls, _, _ = approach(monkeypatch, shore(*strip), arrives=1)
    assert calls and calls[0][0][1] > 210


def test_no_place_is_on_a_live_trap(monkeypatch):
    monkeypatch.setattr(planner, "live_zones", lambda obs: [(10, 120, 60)])
    _, calls, _, _ = approach(monkeypatch, shore())
    assert calls and all(math.dist(place, (10, 120)) >= 60 for place, _, _ in calls)


def test_places_are_checked_in_the_coordinates_of_a_mirrored_map(monkeypatch):
    # Mirrored about a sum of 1,000: a wall over map x of 990 or more covers room x of 10 or less.
    wall = box(990, 60, 1900, 900)
    _, calls, _, _ = approach(monkeypatch, shore(box(100, -900, 1900, 60), wall, mirror=1000), arrives=1,
                              hero={"x": 200, "y": 500, "hp": 100})
    assert calls and calls[0][0][0] > 10


def test_no_place_in_lava_or_out_of_reach_or_without_his_own(monkeypatch):
    lava = [{"id": 1, "vertices": box(-900, 60, 900, 900)["vertices"], "kind": "lava"}]
    assert approach(monkeypatch, shore(lava_polygons=lava))[1] == []
    assert approach(monkeypatch, shore(box(-900, 0, 900, 300)))[1] == []
    assert approach(monkeypatch, shore(), hero={"hp": 100})[1] == []


def lounge(monkeypatch, prompt_at=fishing.CHEF, blocked=(), here=(4830, 5100)):
    """The Hall with the chef: his prompt is drawn while the hero stands at `prompt_at`.

    A walk stops halfway to a point in `blocked`, and where `until` or `abort` holds."""
    def hall(**chef):
        return {"screen": "InGameUI", "house": {"map": "DeathArea", "chef": CHEF | chef},
                "hero": {"x": pier.at[0], "y": pier.at[1]}}

    def tally(p):
        return hall(promptTarget=False, serving=p.now < 1, turnedIn=p.now >= 1)

    pier = Pier(monkeypatch, 0.1, tally)
    pier.at, pier.walks = here, []
    pier.hall = hall
    pier.frame = hall(promptTarget=here == prompt_at)

    def walk_to(x, y, *, radius, timeout, abort, until=None):
        assert radius <= 30 or (x, y) == fishing.CHEF  # tables and a door stand close by
        assert timeout > 0
        pier.walks.append((x, y))
        start = pier.at
        for share in (0.5, 1.0):
            pier.at = start[0] + share * (x - start[0]), start[1] + share * (y - start[1])
            pier.now += share * math.dist(start, (x, y)) / 540 / 1.5
            pier.frame = hall(promptTarget=pier.at == prompt_at)
            if abort(pier.obs()) or (x, y) in blocked:
                return False
            if until is not None and until(pier.obs()):
                return True
        return True

    monkeypatch.setattr(pier, "walk_to", walk_to, raising=False)
    monkeypatch.setattr(fishing, "walk_hall", lambda macro, bridge, goal, **_: pier.walks.append(("hall", goal)) or True)
    # Both polling helpers share the same virtual clock.
    monkeypatch.setattr("agent.macro.mirror.time", fishing.time)
    return pier


def legs(pier):
    """His walks, without the ones to where he stands already."""
    return [point for point, before in zip(pier.walks, [None, *pier.walks]) if point != before]


def test_chef_is_reached_through_the_lounge_and_he_comes_out_again(monkeypatch):
    pier = lounge(monkeypatch)
    assert fishing.turn_in_fish(pier, pier) == {"status": "turned_in"}
    way = [*fishing.LOUNGE[:2], *fishing._BOOTH_SIDES[0], *fishing.LOUNGE[3:]]  # the fourth twice: it ends the side too
    assert legs(pier) == [("hall", way[0]), *way, fishing.CHEF] and len(pier.presses) == 1
    pier.walks.clear()
    assert fishing.leave_lounge(pier, pier) == {"status": "left"}
    assert legs(pier) == way[::-1] and pier.at == way[0]


def test_chef_prompt_halfway_ends_the_walk_and_he_turns_back_from_there(monkeypatch):
    _, tables, booth, *_ = fishing.LOUNGE
    beside = fishing._BOOTH_SIDES[0][0]
    halfway = (tables[0] + beside[0]) / 2, (tables[1] + beside[1]) / 2
    pier = lounge(monkeypatch, prompt_at=halfway)
    assert fishing.turn_in_fish(pier, pier) == {"status": "turned_in"}
    assert pier.at == halfway
    pier.walks.clear()
    assert fishing.leave_lounge(pier, pier) == {"status": "left"}
    assert pier.walks == [tables, fishing.LOUNGE[0]]


def test_a_prompt_already_drawn_needs_no_walk_there_but_one_back(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.CHEF)
    assert fishing.turn_in_fish(pier, pier) == {"status": "turned_in"}
    assert pier.walks == []
    assert fishing.leave_lounge(pier, pier) == {"status": "left"}
    assert legs(pier) == [*fishing.LOUNGE[:2:-1], *fishing._BOOTH_SIDES[0][::-1], *fishing.LOUNGE[1::-1]]


def test_a_blocked_way_to_the_chef_still_leads_out_of_the_lounge(monkeypatch):
    entrance, tables, *_ = fishing.LOUNGE
    bar, stools = fishing._BOOTH_SIDES
    pier = lounge(monkeypatch, blocked=(bar[1], stools[1]))
    assert fishing.turn_in_fish(pier, pier) == {"status": "chef_unreachable"}
    assert pier.presses == []
    # Each side is tried once, and he steps back from her after each.
    assert pier.walks[3:] == [*bar[:2], bar[0], *stools[:2], stools[0]]

    pier.walks.clear()
    assert fishing.leave_lounge(pier, pier) == {"status": "left"}
    assert pier.walks == [tables, entrance]


def test_a_side_shut_at_its_very_end_leaves_the_other(monkeypatch):
    bar, stools = fishing._BOOTH_SIDES
    pier = lounge(monkeypatch)
    walk, shut = pier.walk_to, []

    def walk_to(x, y, **keys):
        if (x, y) == fishing.LOUNGE[3] and not shut:
            shut.append(pier.walks.append((x, y)))
            return False
        return walk(x, y, **keys)

    monkeypatch.setattr(pier, "walk_to", walk_to)
    assert fishing.turn_in_fish(pier, pier) == {"status": "turned_in"}
    at = pier.walks.index(fishing.LOUNGE[3])
    assert pier.walks[at + 1:at + 5] == [*bar[::-1], stools[0]]


def test_a_blocked_way_out_is_told_and_taken_up_again(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.CHEF, blocked=[side[0] for side in fishing._BOOTH_SIDES])
    assert fishing.leave_lounge(pier, pier) == {"status": "still_inside"}
    assert fishing.lounge_way_out(pier.obs())


@pytest.mark.parametrize("shut", [0, 1])
def test_one_shut_side_of_the_booth_leaves_the_other_both_ways(monkeypatch, shut):
    sides, open_side = fishing._BOOTH_SIDES, fishing._BOOTH_SIDES[1 - shut]
    pier = lounge(monkeypatch, blocked=(sides[shut][1],))
    assert fishing.turn_in_fish(pier, pier) == {"status": "turned_in"}
    assert [point for point in pier.walks if point in open_side] == list(open_side)
    pier.walks.clear()
    assert fishing.leave_lounge(pier, pier) == {"status": "left"}
    assert [point for point in pier.walks if point in open_side] == list(open_side[::-1])
    assert fishing.LOUNGE[2] not in pier.walks and pier.now < fishing._CHEF_SECONDS + fishing._LOUNGE_BACK_SECONDS


def test_no_leg_of_either_side_runs_into_dusa():
    for side in fishing._BOOTH_SIDES:
        way = [fishing.LOUNGE[1], *side, fishing.LOUNGE[3]]
        for (ax, ay), (bx, by) in zip(way, way[1:]):
            for step in range(21):
                x, y = ax + (bx - ax) * step / 20, ay + (by - ay) * step / 20
                assert abs(x - 3714.3) + 2 * abs(y - 5308.5) > 125  # 106 and some room


def test_a_dialogue_beside_dusa_ends_the_walk_at_once(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.LOUNGE[1])
    hall, walk = pier.hall, pier.walk_to

    def walk_to(x, y, **keys):
        passed = walk(x, y, **keys)
        if (x, y) == fishing._BOOTH_SIDES[0][0]:
            pier.frame = hall() | {"screens": ["Dialog"]}
            return False
        return passed

    monkeypatch.setattr(pier, "walk_to", walk_to)
    assert fishing.turn_in_fish(pier, pier) == {"status": "chef_unreachable"}
    assert pier.walks[-1] == fishing._BOOTH_SIDES[0][0]


def test_from_the_tables_side_of_the_booth_he_goes_straight_out(monkeypatch):
    pier = lounge(monkeypatch)
    for pier.at in ((3781, 5289), (4030, 5164)):  # where Dusa held him in live158, and short of her
        assert fishing.lounge_way_out(pier.hall()) == [*fishing.LOUNGE[1::-1]]


def test_beside_the_booth_he_goes_back_by_the_side_he_stands_on(monkeypatch):
    pier = lounge(monkeypatch)
    for side in fishing._BOOTH_SIDES:
        for n, pier.at in enumerate(side):
            assert fishing.lounge_way_out(pier.hall())[-2 - n:] == [*side[:n][::-1], *fishing.LOUNGE[1::-1]]
            assert set(fishing.lounge_way_out(pier.hall())) <= {*side, *fishing.LOUNGE[:2]}
    for pier.at in ((3800, 5580), fishing.LOUNGE[3], (3605, 5425)):  # behind the counter, or as good as
        assert fishing.lounge_way_out(pier.hall())[0] in fishing.LOUNGE[3:]
        assert fishing.LOUNGE[2] in fishing.lounge_way_out(pier.hall())  # by whichever side is open
    pier.at = 4025, 5440  # before it, south of the table
    assert fishing.LOUNGE[3] not in fishing.lounge_way_out(pier.hall()) != []
    pier.at = 3665, 5280  # past her on the bar's side, live158
    assert fishing.lounge_way_out(pier.hall())[0] in fishing._BOOTH_SIDES[0]


def test_the_step_back_from_dusa_ends_with_a_dialogue_too(monkeypatch):
    bar, stools = fishing._BOOTH_SIDES
    pier = lounge(monkeypatch, blocked=(bar[1],))
    hall, walk = pier.hall, pier.walk_to

    def walk_to(x, y, **keys):
        passed = walk(x, y, **keys)
        if pier.walks.count(bar[0]) == 2:
            pier.frame = hall() | {"screens": ["Dialog"]}
        return passed

    monkeypatch.setattr(pier, "walk_to", walk_to)
    assert fishing.turn_in_fish(pier, pier) == {"status": "chef_unreachable"}
    assert pier.walks[-1] == bar[0] and stools[0] not in pier.walks


def test_the_booths_legs_and_the_tally_have_their_own_times(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.CHEF)
    times, walk = {}, pier.walk_to
    monkeypatch.setattr(pier, "walk_to", lambda x, y, **keys: times.update({(x, y): keys["timeout"]}) or walk(x, y, **keys))
    pier.presses = [0]
    pier.rows = lambda p: p.hall(serving=True)  # it never ends
    fishing.leave_lounge(pier, pier)
    assert times[fishing._BOOTH_SIDES[0][0]] == fishing._BOOTH_SECONDS == 3.0
    assert times[fishing.LOUNGE[4]] == 6.0 and 5.0 <= pier.now < 15.0
    way = [fishing.CHEF, *fishing.LOUNGE[:2:-1], *fishing._BOOTH_SIDES[1][::-1], *fishing.LOUNGE[1::-1]]
    # Room for the tally, a side that is shut, and the other one.
    assert 5 + 6 + sum(map(math.dist, way, way[1:])) / 540 < fishing._LOUNGE_BACK_SECONDS


def test_he_does_not_leave_while_the_tally_runs(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.CHEF)
    pier.presses = [0]
    starts, walk = [], pier.walk_to
    monkeypatch.setattr(pier, "walk_to", lambda *a, **k: starts.append(pier.now) or walk(*a, **k))
    fishing.leave_lounge(pier, pier)
    assert starts[0] >= 1


def test_a_refused_press_is_told(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.CHEF)
    monkeypatch.setattr(pier, "interact", lambda: False)
    assert fishing.turn_in_fish(pier, pier) == {"status": "turn_in_refused"}


def test_a_tally_that_never_ends_is_not_taken_for_a_success(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.CHEF)
    pier.rows = lambda p: p.hall(promptTarget=False, serving=True)
    assert fishing.turn_in_fish(pier, pier) == {"status": "turn_in_unconfirmed"}
    assert pier.now >= fishing._CHEF_SECONDS and len(pier.presses) == 1
    assert fishing.leave_lounge(pier, pier) == {"status": "left"}


def test_the_visits_deadline_ends_the_way_to_the_chef(monkeypatch):
    pier = lounge(monkeypatch)
    assert fishing.turn_in_fish(pier, pier, deadline=1.0) == {"status": "chef_unreachable"}
    assert fishing.CHEF not in pier.walks and pier.presses == []


def test_a_dialogue_on_the_way_ends_the_walk(monkeypatch):
    pier = lounge(monkeypatch, here=fishing.CHEF)
    hall = pier.hall

    def walk_to(x, y, *, radius, timeout, abort, until):
        pier.walks.append((x, y))
        assert until(hall() | {"screens": ["Dialog"]})  # with a key held, `abort` is not asked
        return True

    monkeypatch.setattr(pier, "walk_to", walk_to)
    assert fishing.leave_lounge(pier, pier) == {"status": "still_inside"}
    assert len(pier.walks) == 1


def test_only_the_lounge_has_a_way_out(monkeypatch):
    from agent.macro.house_route import _HALL_POINTS

    pier = lounge(monkeypatch)
    for pier.at in (*_HALL_POINTS.values(), (4960, 5530), (2911, 5089), (4650, 5350)):
        assert fishing.lounge_way_out(pier.hall()) == []
    pier.at = fishing.LOUNGE[1]
    assert fishing.lounge_way_out(pier.hall())
    assert fishing.lounge_way_out(pier.hall() | {"house": {"map": "RoomPreRun"}}) == []
    assert fishing.lounge_way_out({"house": {"map": "DeathArea"}}) == []


def test_an_interruption_at_the_chef_goes_straight_up(monkeypatch):
    pier = lounge(monkeypatch)

    def stopped():
        raise InputStopped("stop")

    monkeypatch.setattr(pier, "interact", stopped)
    with pytest.raises(InputStopped):
        fishing.turn_in_fish(pier, pier)
    assert pier.walks[-1] == fishing.CHEF


def test_the_way_through_the_lounge_fits_the_time():
    places = [(2830, 5040), (3670, 4720), (4570, 4540), (4830, 5100), *fishing.LOUNGE, fishing.CHEF]
    assert sum(map(math.dist, places, places[1:])) / 540 < fishing._CHEF_SECONDS / 2
    assert sum(map(math.dist, places[4:], places[5:])) / 540 < fishing._LOUNGE_BACK_SECONDS / 2
