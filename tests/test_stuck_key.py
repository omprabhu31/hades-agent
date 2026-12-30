"""A key the game still holds is found by his facing and freed (handoff 383)."""
from types import SimpleNamespace

import pytest

from agent.input import Action, Bounds, Controller, FakeBackend
from agent.input.controller import DEFAULT_BINDINGS, DIRECTIONS
from agent.input.watchdog import FACING, STUCK_KEY_FRAMES, CombatInputWatchdog, FacingCheck

UP, DOWN = DEFAULT_BINDINGS["up"], DEFAULT_BINDINGS["down"]


@pytest.fixture
def rig(monkeypatch, tmp_path):
    clock = SimpleNamespace(now=0.0)
    fake = SimpleNamespace(monotonic=lambda: clock.now, sleep=lambda s: setattr(clock, "now", clock.now + s))
    monkeypatch.setattr("agent.input.controller.time", fake)
    monkeypatch.setattr("agent.input.controller.wait", lambda s, **_: fake.sleep(s))
    backend = FakeBackend(Bounds(0, 0, 200, 200))
    in_game, missed = set(), []

    def key(code, pressed):
        if pressed:
            in_game.add(code)
        elif code in missed:
            missed.remove(code)  # the game does not see this release
        else:
            in_game.discard(code)

    backend.key = key
    events = []
    with Controller(backend, stop_file=tmp_path / "STOP") as controller:
        watchdog = CombatInputWatchdog(controller, lambda: pytest.fail("refocus"),
                                       lambda event, **row: events.append((event, row)))
        yield SimpleNamespace(watchdog=watchdog, in_game=in_game, missed=missed, events=events)


def message(frame, angle, *, y=0.0, hp=100, **hero):
    return SimpleNamespace(frame=frame, data={"info": {}, "obs": {
        "room": {"name": "B_Boss01", "depth": 24, "combat": True}, "enemies": [],
        "hero": {"x": 0.0, "y": y, "angle": angle, "hp": hp, "weapon": "SwordWeapon", **hero}}})


def test_every_heading_has_a_facing():
    assert set(FACING) == {name for name in DIRECTIONS if name is not None}


def test_a_key_stuck_in_the_game_is_freed_while_he_burns(rig):
    """live140: "up" stayed down, so "down" did nothing for 22 s in lava."""
    rig.watchdog.send(Action("up"), message(0, 90))
    rig.missed.append(UP)
    angle, freed = 90, None
    for frame in range(2, 60, 2):
        rig.watchdog.send(Action("down"), message(frame - 1, angle, hp=100 - frame))
        angle = 270 if DOWN in rig.in_game and UP not in rig.in_game else 90
        assert rig.watchdog.check(message(frame, angle, hp=100 - frame)) is None
        if freed is None and UP not in rig.in_game:
            freed = frame
    assert freed is not None and freed <= STUCK_KEY_FRAMES + 4
    assert [event for event, _ in rig.events].count("stuck_key") == 1
    assert rig.in_game == {DOWN}  # his own order is pressed again


def test_dashes_do_not_hide_it(rig):
    """A dash fires and moves him, but the way he already faces."""
    rig.watchdog.send(Action("up"), message(0, 90))
    rig.missed.append(UP)
    for frame in range(2, 40, 2):
        buttons = frozenset({"dash"}) if frame % 14 == 0 else frozenset()
        rig.watchdog.send(Action("down", buttons=buttons), message(frame - 1, 90, y=-20.0 * frame))
        rig.watchdog.check(message(frame, 90, y=-20.0 * frame))
    assert UP not in rig.in_game


def test_input_that_stays_lost_still_ends_the_run(rig, monkeypatch):
    """Review (Codex): freeing the keys again and again must not hold the
    refocus and the stop back."""
    rig.watchdog.focus = lambda: "window"
    reason, freed = None, 0
    for frame in range(2, 200, 2):
        buttons = frozenset({"dash"}) if frame % 8 == 0 else frozenset()
        rig.watchdog.send(Action("down" if frame % 16 < 8 else "right", buttons=buttons), message(frame - 1, 135, hp=200 - frame))
        assert not rig.watchdog.freed_keys
        reason = rig.watchdog.check(message(frame, 135, hp=200 - frame))
        freed += rig.watchdog.freed_keys
        if reason:
            break
    assert freed and "no response" in reason and frame <= 150
    assert [e for e, _ in rig.events if e in ("resync", "refocus", "input_lost")] == ["resync", "refocus", "input_lost"]


def run(rows):
    check = FacingCheck()
    return [frame for frame, movement, angle in rows if check.update(frame, movement, angle)]


def test_a_wall_an_attack_and_a_gap_are_no_stuck_key():
    assert run((f, "down", 270) for f in range(0, 200, 2)) == []  # walks into a wall
    assert run((f, "down", 90 if f % 24 < 20 else 270) for f in range(0, 200, 2)) == []  # turned by his swings
    assert run((f, None if f % 20 == 0 else "down", 90) for f in range(0, 200, 2)) == []  # stands in between
    assert run((f, "down", 90) for f in range(0, 200, 12)) == []  # too long between looks
    assert run((f, "right", 330) for f in range(0, 200, 2)) == []  # angles close round the circle


def test_it_fires_again_only_after_the_whole_time():
    assert run((f, "down", 90) for f in range(0, 60, 2)) == [24, 50]
