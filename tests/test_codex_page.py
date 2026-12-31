"""409: the Codex opened beside a story character, its page read and the book closed."""
import json
from types import SimpleNamespace

import pytest

from agent.input.controller import InputOverride
from agent.macro import codex_page
from tests.test_macro_walk_detours import _run_loop_on, _scene


VISIT = ("C_Story01", 33)


def _story(name="C_Story01", **more):
    room = {**_scene(name, 33, []), "screen": "InGameUI",
            "view": {"x": 0.0, "y": 0.0, "halfWidth": 960.0, "halfHeight": 540.0},
            "npcs": [{"id": 1, "x": 60.0, "y": 0.0, "usePrompt": False}]}
    room["hero"] = {"x": 0.0, "y": 0.0, "hp": 100}
    return {**room, **more}


class _Book:
    """The game's side: what C and Escape do."""

    def __init__(self, obs, *, opens=True, closes=1, sent=True, shuts_itself=False):
        self.o, self.opens, self.closes, self.sent, self.shuts = obs, opens, closes, sent, shuts_itself
        self.now, self.pressed, self.shown = 0.0, [], None
        self.c = SimpleNamespace(tap=self.tap)

    def tap(self, key, hold_s=0.08):
        self.pressed.append((round(self.now, 2), key))
        if not self.sent:
            return False
        if self.opens:
            self.o, self.shown = {**self.o, "screens": ["Codex"]}, self.now

    def sleep(self, seconds):
        self.now += seconds
        if self.shuts and self.shown is not None and self.now > self.shown + 0.5:
            self.o = {**self.o, "screens": []}

    def obs(self):
        return self.o

    def _snapshot(self):
        return self.o, 1, 1.0, self.now

    def _frame_after(self, frame):
        return self.o

    def _ensure_safe(self):
        pass

    def _geometry_visit(self, obs):
        return obs["room"]["name"], obs["room"]["depth"]

    def close_blocking_screens(self):
        self.pressed.append((round(self.now, 2), "close"))
        if self.closes:
            self.o = {**self.o, "screens": []}
        return bool(self.closes)

    def read(self):
        return codex_page.read_page(self, VISIT, clock=lambda: self.now, sleep=self.sleep)


def test_opens_the_book_leaves_the_page_up_and_closes_it():
    book = _Book(_story())
    assert book.read() == "shown"
    (opened, key), (closed, way) = book.pressed
    assert (key, way) == ("codex", "close") and closed - opened >= 1.5
    assert not book.o["screens"]


@pytest.mark.parametrize("changes, status, keys", [
    (dict(opens=False), "not_opened", ["codex"]), (dict(sent=False), "not_sent", ["codex"]),
    (dict(closes=0), "not_closed", ["codex", "close"]), (dict(shuts_itself=True), "closed_early", ["codex"])])
def test_never_presses_escape_without_the_book_open(changes, status, keys):
    book = _Book(_story(), **changes)
    assert book.read() == status
    assert [key for _, key in book.pressed] == keys


@pytest.mark.parametrize("more", [
    dict(screens=["Dialog"]), dict(screen="PauseScreen"), dict(boonMenu={"options": []}), dict(npcs=[]),
    dict(npcs=[{"id": 1, "x": 500.0, "y": 0.0}]),  # drawn, but he has walked on
    dict(view={"x": 0.0, "y": 900.0, "halfWidth": 960.0, "halfHeight": 540.0}),  # near, but out of the picture
    dict(room={"name": "C_Story01", "depth": 34}),  # another room by now
    dict(hero={"hp": 100}), dict(hero={"x": 0.0, "y": 0.0, "poisoned": True}),
    dict(room={"name": "C_Story01", "depth": 33, "combat": True})])
def test_stays_shut_when_it_may_not_be_opened(more):
    book = _Book(_story(**more))
    assert book.read() == "not_now" and book.pressed == []


def test_an_override_while_reading_gets_out_at_once_and_a_new_room_ends_it():
    book = _Book(_story())
    looks = []

    def ensure_safe():
        looks.append(book.now)
        if book.shown is not None:
            raise InputOverride("a call")

    book._ensure_safe = ensure_safe
    with pytest.raises(InputOverride):
        book.read()
    assert [key for _, key in book.pressed] == ["codex"]
    book = _Book(_story())
    tap = book.tap
    book.c.tap = lambda key: (tap(key), book.o.update(room={"name": "C_Combat01", "depth": 34}))
    assert book.read() == "not_opened" and len(book.pressed) == 1


def _loop(monkeypatch, tmp_path, name, *, talk=True, status="shown", visits=1, **args):
    calls = []
    monkeypatch.setattr(codex_page, "read_page", lambda macro, visit: calls.append(("codex", visit)) or calls.append("codex") or status)
    frames = []
    for depth in range(33, 33 + 2 * visits, 2):
        shut = _story(name, doors=[{"id": 7, "lit": False, "x": 900.0, "y": 0.0}])
        shut["room"] = {**shut["room"], "depth": depth, "exitsUnlocked": False}
        lit = {**shut, "room": {**shut["room"], "exitsUnlocked": True}, "doors": [{"id": 7, "lit": True, "x": 900.0, "y": 0.0}]}
        frames += [shut] * 12 * talk + [lit] * 4
    _run_loop_on(monkeypatch, tmp_path, list(enumerate(frames, 1)), **args,
                 macro={"talk_to": lambda *a, **k: calls.append("talk") or True, "hero_xy": lambda: (0.0, 0.0),
                        "take_door": lambda **k: calls.append("door")})
    return calls


@pytest.mark.parametrize("name", ["A_Story01", "B_Story01", "C_Story01"])
def test_run_loop_reads_the_page_once_after_the_talk_and_before_the_door(monkeypatch, tmp_path, name):
    calls = _loop(monkeypatch, tmp_path, name)
    assert calls.count("codex") == 1 and "door" in calls
    assert calls.index("talk") < calls.index("codex") < calls.index("door")
    row = json.loads((tmp_path / "codex.jsonl").read_text())
    assert (row["room"], row["status"]) == (name, "shown")


@pytest.mark.parametrize("status, times", [
    ("shown", 3), ("not_now", 6), ("not_opened", 2), ("not_closed", 1)])
def test_run_loop_reads_once_a_visit_and_gives_up_on_a_book_that_fails(monkeypatch, tmp_path, status, times):
    calls = _loop(monkeypatch, tmp_path, "C_Story01", status=status, visits=3)
    assert calls.count("codex") == times and "door" in calls


@pytest.mark.parametrize("name, talk, off", [
    ("C_Story01", False, False), ("D_Boss01", True, False), ("C_Story01", True, True)])
def test_run_loop_leaves_the_book_alone(monkeypatch, tmp_path, name, talk, off):
    calls = _loop(monkeypatch, tmp_path, name, talk=talk, no_codex=off)
    assert "codex" not in calls and ("door" in calls) and ("talk" in calls) is talk


def test_run_loop_closes_a_book_that_an_interruption_left_open(monkeypatch, tmp_path):
    calls = []
    lit = _story(doors=[{"id": 7, "lit": True, "x": 900.0, "y": 0.0}])
    frames = [{**lit, "screens": ["Codex"]}] * 2 + [lit] * 4
    _, printed = _run_loop_on(monkeypatch, tmp_path, list(enumerate(frames, 1)), macro={
        "close_blocking_screens": lambda: calls.append("close") or True, "interact": lambda: calls.append("interact"),
        "take_door": lambda **k: calls.append("door")})
    assert calls[:2] == ["close", "door"] or calls[:3] == ["close", "close", "door"], (calls, printed)
    assert "interact" not in calls


def test_run_loop_keeps_the_look_until_he_stands_beside_them(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(codex_page, "read_page", lambda macro, visit: calls.append("codex") or "shown")
    shut = _story(doors=[{"id": 7, "lit": False, "x": 900.0, "y": 0.0}])
    shut["room"] = {**shut["room"], "exitsUnlocked": False}
    lit = {**shut, "room": {**shut["room"], "exitsUnlocked": True}, "doors": [{"id": 7, "lit": True, "x": 900.0, "y": 0.0}]}
    away = {**lit, "hero": {**lit["hero"], "x": -600.0}}
    _run_loop_on(monkeypatch, tmp_path, list(enumerate([shut] * 12 + [away] * 2 + [lit] * 4, 1)),
                 macro={"talk_to": lambda *a, **k: calls.append("talk") or True, "hero_xy": lambda: (0.0, 0.0),
                        "take_door": lambda **k: calls.append("door")})
    assert calls.count("codex") == 1 and calls.index("door") < calls.index("codex")


def test_a_fought_room_with_a_locked_character_has_no_page_to_read(monkeypatch, tmp_path):
    from tests.test_macro_walk_detours import _fight, _fight_rec, _FightEnv, _thanatos_room

    calls = []
    monkeypatch.setattr(codex_page, "read_page", lambda macro, visit: calls.append("codex") or "shown")
    room = _thanatos_room()
    near = room["npcs"][0]
    room["hero"] = {**room["hero"], "x": near["x"] + 50, "y": near["y"]}
    room.update(screen="InGameUI", enemies=[])
    lit = {**room, "room": {**room["room"], "exitsUnlocked": True}, "doors": [{"id": 7, "lit": True, "x": 9000.0, "y": 9000.0}]}
    assert codex_page.may_open(lit)
    combat = {**room, "room": {**room["room"], "combat": True}}
    _run_loop_on(monkeypatch, tmp_path, list(enumerate([combat] + [room] * 40 + [lit] * 3, 1)),
                 rec=_fight_rec(tmp_path, []), env=_FightEnv(), episode_fn=_fight,
                 macro={"talk_to": lambda *a, **k: calls.append("talk"), "hero_xy": lambda: (room["hero"]["x"], room["hero"]["y"]),
                        "take_door": lambda **k: calls.append("door")})
    assert "talk" in calls and "door" in calls and "codex" not in calls
