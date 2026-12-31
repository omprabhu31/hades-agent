import itertools
import math
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from agent.input.controller import InputStopped
from agent.macro import fishing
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


def edge(blocked=lambda x, y: y < 100, lava=()):
    """A map whose floor begins 85 units below the spot, seen from map coordinates."""
    return SimpleNamespace(walk_clear=lambda start, end, zones: not blocked(*start),
                           lava_intervals=lambda start, end: lava)


def approach(monkeypatch, view, arrives=None):
    """The walks ordered when the prompt shows only from the walk numbered `arrives`."""
    pier = Pier(monkeypatch, 0.07, lambda _: frame(fishing={"phase": "ready"}))
    pier.frame = frame(fishing={"spot": SPOT | {"promptTarget": False}})
    pier._geometry_view = lambda obs: view
    calls = []

    def walk(x, y, radius, deadline, **kwargs):
        calls.append(((x, y), radius, kwargs))
        if len(calls) == arrives:
            pier.frame = frame()

    pier._walk_geometry = walk
    result, events = run(pier)
    return pier, calls, result, events


def test_unmapped_approach_sends_no_walk_or_press(monkeypatch):
    pier, calls, result, _ = approach(monkeypatch, (None, None))
    assert result["status"] == "prompt_unavailable" and pier.presses == [] and calls == []


def test_he_walks_to_floor_beside_the_spot_and_casts_from_there(monkeypatch):
    pier, calls, _, events = approach(monkeypatch, (edge(), None), arrives=1)
    (place, radius, options), = calls
    assert place == (10, 115) and radius <= 30  # the nearest floor, not the spot at (10, 15)
    assert options["lava_walks"] is False and options["rescue_lava"] is False
    assert "reached" in [event for event, _ in events] and pier.presses[0] >= 0


def test_a_place_he_cannot_use_is_followed_by_others_apart_from_it(monkeypatch):
    pier, calls, result, _ = approach(monkeypatch, (edge(), None))
    places = [place for place, _, _ in calls]
    assert len(places) == 3 and pier.presses == [] and result["status"] == "prompt_unavailable"
    assert all(math.dist(a, b) >= 100 for a, b in itertools.combinations(places, 2))
    assert all(math.dist(place, (10, 15)) <= 280 for place in places)


def test_places_are_checked_in_the_coordinates_of_a_mirrored_map(monkeypatch):
    # Mirrored about a sum of 1,000 the floor lies at map x of 1,090 or more: x of -90 or less in the room.
    _, calls, _, _ = approach(monkeypatch, (edge(lambda x, y: x < 1090), 1000), arrives=1)
    assert calls[0][0] == (-90, 15)


def test_no_place_in_lava_or_out_of_reach(monkeypatch):
    assert approach(monkeypatch, (edge(lava=[(0, 1)]), None))[1] == []
    assert approach(monkeypatch, (edge(lambda x, y: y < 300), None))[1] == []


@pytest.mark.parametrize("reachable", [True, False])
def test_chef_walks_to_the_prompt_and_waits_for_the_tally(monkeypatch, reachable):
    def hall(**chef):
        return {"screen": "InGameUI", "house": {"map": "DeathArea", "chef": CHEF | chef}}

    pier = Pier(monkeypatch, 0.1, lambda p: hall(promptTarget=False, turnedIn=p.now >= 1))
    pier.frame = hall(promptTarget=False)
    walks = []

    def walk(_, __, goal, **kwargs):
        walks.append(goal)
        pier.frame = hall(promptTarget=reachable)
        return reachable

    # Both polling helpers share the same virtual clock.
    monkeypatch.setattr(fishing, "walk_hall", walk)
    monkeypatch.setattr("agent.macro.mirror.time", fishing.time)
    assert fishing.turn_in_fish(pier, pier)["status"] == ("turned_in" if reachable else "chef_unreachable")
    assert walks == [fishing.CHEF] and pier.presses == ([0] if reachable else [])
    if reachable:
        assert pier.now >= 1
