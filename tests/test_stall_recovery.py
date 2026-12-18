"""Batch recovery uses only verified menu input and a fresh House frame."""
from types import SimpleNamespace

import pytest

from agent.input import InputStopped
from agent.macro import driver
from scripts import quit_game, run_agent, stall_recovery
from test_macro_stall_guards import ScriptedBridge, batch, rig  # Shared pytest fixtures.

HOUSE = {"screen": "InGameUI", "house": {"map": "RoomPreRun", "exits": [
    {"kind": "run", "x": 20, "y": 20},
]}, "room": {"name": "RoomPreRun", "house": True}, "hud": True, "hero": {"x": 1, "y": 1}}
ESCAPE = {"screen": "InGameUI", "inRun": True, "hero": {"x": 1, "y": 1},
          "room": {"name": "C_Combat05", "depth": 29}}


@pytest.mark.parametrize(("case", "expected_recoveries", "expected_stalls"), [
    ("continue", 1, 1), ("cap", 3, 4), ("failure", 1, 1), ("house", 0, 1), ("stop", 0, 0),
])
def test_batch_stall(batch, monkeypatch, case, expected_recoveries, expected_stalls):
    state = {**HOUSE, "house": {"map": "RoomPreRun"}} if case == "house" else ESCAPE
    recovered, started = [], []
    batch.args.runs = 10
    batch.args.max_minutes = 2
    monkeypatch.setattr(run_agent, "ROOM_STALL_S", 0.5)
    monkeypatch.setattr(run_agent.HouseVisits, "pending", lambda *a: False)
    monkeypatch.setattr(driver.Macro, "walk_with_detours", lambda *a, **k: None)

    def interact(_):
        nonlocal state
        started.append(True)
        state = ESCAPE

    def recover(_, bridge, wid, room, slot):
        nonlocal state
        recovered.append(room)
        assert slot == 2
        if case == "failure":
            return "timed out waiting for the House"
        state = HOUSE
        return None

    def game_running():
        if case == "stop" and batch.clock.now >= 0.7:
            batch.stop.touch()
        return [] if case == "continue" and started else [1]

    monkeypatch.setattr(driver.Macro, "interact", interact)
    monkeypatch.setattr(run_agent, "return_to_house", recover)
    monkeypatch.setattr(run_agent, "running_game_pids", game_running)
    bridge = ScriptedBridge(batch.clock, lambda: state)
    if case == "stop":
        with pytest.raises(InputStopped, match="Stop file"):
            batch.run(bridge)
    else:
        assert batch.run(bridge) == 0
    assert recovered == [("C_Combat05", 29)] * expected_recoveries
    assert len(started) == (expected_recoveries if case in ("continue", "cap") else 0)
    stalls = [fields for name, fields in batch.logs if name == "stalls"]
    assert len(stalls) == expected_stalls
    if stalls:
        expected_room = HOUSE["room"] if case == "house" else ESCAPE["room"]
        assert stalls[0]["event"] == "stall"
        assert stalls[0]["place"][:2] == (expected_room["name"], expected_room.get("depth"))
        assert stalls[0]["seconds"] > 0.5


MENUS = [
    [("PAUSED", .5, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595)],
    [("GIVE UP & RETURN TO MAIN MENU", .5, .31), ("OK", .38, .52)],
    [("HADES", .26, .25), ("PLAY", .09, .48), ("OPTIONS", .11, .55), ("QUIT", .09, .64)],
    [("CHOOSE A SAVE SLOT TO BEGIN", .5, .24), ("LOCATION:", .25, .36), ("THE HOUSE OF HADES", .25, .38),
     ("LOCATION:", .41, .36), ("THE HOUSE OF HADES", .44, .38),
     ("EMPTY SAVE SLOT", .59, .37), ("EMPTY SAVE SLOT", .75, .37)],
]


@pytest.mark.parametrize("case", ["success", "no_pause", "no_confirm", "no_house", "stop"])
def test_menu_recovery(rig, monkeypatch, case):
    target_counts = {"success": 4, "no_pause": 0, "no_confirm": 1, "no_house": 4, "stop": 4}
    aims = []
    clicks = []

    def apply(action):
        aims.append(action.aim)

    def tap(button, **kwargs):
        if button == "attack":
            clicks.append(aims[-1])

    controller = SimpleNamespace(apply=apply, tap=tap, check_stop=rig.controller.check_stop,
                                 ensure_safe=rig.controller.check_stop)
    room = ("C_Combat05", 29)

    def observation():
        if len(clicks) == 4 and case == "stop":
            rig.stop.touch()
        return HOUSE if len(clicks) == 4 and case == "success" else ESCAPE

    def scan(*args):
        if case == "no_pause" or (case == "no_confirm" and len(clicks) == 1):
            return []
        return MENUS[len(clicks)]

    monkeypatch.setattr(stall_recovery, "_window_text", scan)
    monkeypatch.setattr(stall_recovery.importlib.util, "find_spec", lambda _: True)
    monkeypatch.setattr(stall_recovery, "RETURN_TIMEOUT_S", 3.0)
    monkeypatch.setattr(stall_recovery, "time", rig.clock)
    monkeypatch.setattr(quit_game, "time", rig.clock)
    monkeypatch.setattr(quit_game.next_frame, "__defaults__", (rig.clock.time, rig.clock.sleep, .3))
    bridge = ScriptedBridge(rig.clock, observation)
    if case == "stop":
        with pytest.raises(InputStopped, match="Stop file"):
            stall_recovery.return_to_house(controller, bridge, 1, room, 2)
    else:
        error = stall_recovery.return_to_house(controller, bridge, 1, room, 2)
        assert error == {
            "success": None, "no_pause": "Give Up was not visible in the pause menu",
            "no_confirm": "Give Up confirmation was not visible", "no_house": "timed out waiting for the House",
        }[case]
    assert clicks == [(.5, .595), (.38, .52), (.09, .48), (.44, .38)][:target_counts[case]]


def test_slot_picker_excludes_profile_one_and_empty_training_slot():
    assert stall_recovery.menu_target(MENUS[-1], "slot", 1) is None
    assert stall_recovery.menu_target(MENUS[-1], "slot", 3) is None
