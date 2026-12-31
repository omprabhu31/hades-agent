"""409: the Codex opened beside a story character, its page read and the book closed."""
import json
from types import SimpleNamespace

import pytest

from agent.macro import codex_page
from tests.test_macro_walk_detours import _run_loop_on, _scene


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
        return codex_page.read_page(self, clock=lambda: self.now, sleep=self.sleep)


def test_opens_the_book_leaves_the_page_up_and_closes_it():
    book = _Book(_story())
    assert book.read() == "read"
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
    dict(npcs=[{"id": 1, "x": 1400.0, "y": 0.0}]),  # out of the picture
    dict(hero={"hp": 100}), dict(hero={"x": 0.0, "y": 0.0, "poisoned": True}),
    dict(room={"name": "C_Story01", "depth": 33, "combat": True})])
def test_stays_shut_when_it_may_not_be_opened(more):
    book = _Book(_story(**more))
    assert book.read() == "not_now" and book.pressed == []


def _loop(monkeypatch, tmp_path, name, *, talk=True, status="read", visits=1, **args):
    calls = []
    monkeypatch.setattr(codex_page, "read_page", lambda macro: calls.append("codex") or status)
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
    assert (row["room"], row["status"]) == (name, "read")


@pytest.mark.parametrize("status, times", [("read", 2), ("not_now", 2), ("not_opened", 1), ("not_closed", 1)])
def test_run_loop_reads_once_a_visit_and_gives_up_on_a_book_that_fails(monkeypatch, tmp_path, status, times):
    calls = _loop(monkeypatch, tmp_path, "C_Story01", status=status, visits=2)
    assert calls.count("codex") == times and "door" in calls


@pytest.mark.parametrize("name, talk, off", [
    ("C_Story01", False, False), ("C_Combat01", True, False), ("C_Story01", True, True)])
def test_run_loop_leaves_the_book_alone(monkeypatch, tmp_path, name, talk, off):
    calls = _loop(monkeypatch, tmp_path, name, talk=talk, no_codex=off)
    assert "codex" not in calls and "door" in calls
