"""The story errand to Hades' bedroom (handoff 388), and the ways through the Great Hall."""
import pytest

from agent.macro import hades_bedroom as hb
from agent.macro.house_route import hall_way, walk_hall

ACHILLES, DESK, STALL, HADES, BEDROOM, ENTRY = (
    (2970, 3363), (4971, 4142), (5114, 5691), (4229, 2733), (6204, 4741), (1900, 5300))


@pytest.mark.parametrize("start, goal, way", [
    (ENTRY, BEDROOM, [(2830, 5040), (3670, 4720), (4570, 4540), (5400, 4720)]),
    (ACHILLES, DESK, [(3241, 4262), (3670, 4720), (4570, 4540)]),
    ((4932, 4218), STALL, [(4570, 4540), (4830, 5100), (4740, 5390), (4960, 5530)]),
    ((5040, 5566), BEDROOM, [(4740, 5390), (4830, 5100), (5400, 4720)]),
    ((6050, 4800), ACHILLES, [(5400, 4720), (4570, 4540), (3670, 4720), (3241, 4262)]),
    ((3000, 3400), HADES, []),
    ((None, None), BEDROOM, []),
])
def test_ways_through_the_hall(start, goal, way):
    assert hall_way(start, goal) == way


class Game:
    """A House where walking to a thing draws its prompt."""

    def __init__(self, locked=False, frames_open=3):
        self.map, self.near, self.log, self.screens = hb.HALL, None, [], []
        self.locked, self.lines, self.at, self.walks = locked, frames_open, (3000, 3400), []

    def policy_obs(self):
        house = {"map": self.map, "exits": [], "characters": [{"name": hb.ACHILLES, "x": 2899, "y": 3211}]}
        if self.map == hb.HALL:
            house["exits"] = [{"id": 1, "x": 4229, "y": 2733, "to": hb.HADES_BEDROOM,
                               "usePrompt": self.near == 4229 and not self.locked}]
        else:
            if self.near is not None and self.near > 5500:
                house["portrait"] = {"id": 2, "x": 6077, "y": 4541, "usePrompt": self.near == 6077}
        return {"house": house, "screens": list(self.screens), "screen": "InGameUI",
                "hero": {"x": self.at[0], "y": self.at[1]}}

    def walk_with_detours(self, x, y, **kwargs):
        self.near = x
        return True

    def walk_to(self, x, y, **kwargs):
        self.near = x
        self.walks.append((x, y))
        return True

    def interact(self):
        self.log.append(("press", self.near))
        if self.map == hb.HALL:
            self.map = hb.HADES_BEDROOM
        else:
            self.screens = ["Dialog"]

    def click_ui(self, x, y):
        self.lines -= 1
        if self.lines == 0:
            self.screens = []


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr("agent.macro.house.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("agent.macro.house.time.sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(hb, "talk_to", lambda *a: {"status": "talked"})


def test_he_goes_in_and_looks_at_the_portrait():
    game = Game()
    assert hb.enter(game, game) == {"achilles": "talked", "status": "left"}
    assert hb.look_at_portrait(game, game) == {"status": "looked"}
    assert game.log == [("press", 4229), ("press", 6077)] and game.screens == []


def test_a_locked_door_gets_no_press():
    game = Game(locked=True)
    assert hb.enter(game, game)["status"] == "door_shut"
    assert game.log == []


def test_only_from_the_hall():
    game = Game()
    game.map = "RoomPreRun"
    assert hb.enter(game, game) == {"status": "house_unavailable"}


def test_he_stops_at_the_prompt_and_does_not_walk_on_when_a_screen_opens():
    game = Game()
    game.near = 4229
    walked = []
    game.walk_to = lambda x, y, **kwargs: walked.append(x) or True
    assert walk_hall(game, game, (6204, 4741), until=lambda obs: obs["house"]["exits"][0]["usePrompt"])
    assert walked == []

    def opens(x, y, **kwargs):
        walked.append(x)
        game.screens = ["Dialog"]
        return False

    game.near, game.walk_to = None, opens
    assert not walk_hall(game, game, (6204, 4741))
    assert walked == [3241.0]


def test_the_way_keeps_its_deadline(monkeypatch):
    clock, limits = [0.0], []
    monkeypatch.setattr("agent.macro.house_route.time.monotonic", lambda: clock[0])
    game = Game()

    def slow(x, y, timeout, **kwargs):
        limits.append(timeout)
        clock[0] += timeout
        return True

    game.walk_to = slow
    assert not walk_hall(game, game, (6204, 4741), deadline=12.0)
    assert limits == [8.0, 4.0]


def test_a_covered_room_is_not_a_shut_door():
    game = Game()
    assert not hb.wait_for_exit(game, game, hb.HALL)
    game.screens = ["Dialog"]
    assert hb.wait_for_exit(game, game, hb.HALL)


def test_from_the_bedroom_door_he_goes_round_the_desk_to_achilles():
    game = Game()
    game.at = (6050, 4800)
    hb.enter(game, game)
    assert game.walks[:4] == [(5400, 4720), (4570, 4540), (3670, 4720), (3241, 4262)]


def test_he_walks_into_the_room_to_find_the_portrait():
    game = Game()
    game.map = hb.HADES_BEDROOM
    assert hb.look_at_portrait(game, game) == {"status": "looked"}
    assert game.walks[0] == (5560, 4760)
