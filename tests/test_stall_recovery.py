"""Batch recovery uses only verified menu input and a fresh House frame."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.input import InputStopped
from agent.macro import driver
from agent.learn import live
from scripts import quit_game, run_agent, run_baseline, stall_recovery
from test_macro_stall_guards import ScriptedBridge, batch, rig  # Shared pytest fixtures.

HOUSE = {"screen": "InGameUI", "house": {"map": "RoomPreRun", "exits": [
    {"kind": "run", "x": 20, "y": 20},
]}, "room": {"name": "RoomPreRun", "house": True}, "hud": True, "hero": {"x": 1, "y": 1, "weapon": "SwordWeapon"}}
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
    stalls = [fields for name, fields in batch.logs if name == "stalls" and fields["event"] == "stall"]
    assert len(stalls) == expected_stalls
    outcomes = [fields["outcome"] for name, fields in batch.logs
                if name == "stalls" and fields["event"] == "stall_recovery"]
    assert outcomes == {"continue": ["returned_to_house"], "cap": ["returned_to_house"] * 3,
                        "failure": ["failed"], "house": [], "stop": []}[case]
    if stalls:
        expected_room = HOUSE["room"] if case == "house" else ESCAPE["room"]
        assert stalls[0]["event"] == "stall"
        assert stalls[0]["place"][:2] == (expected_room["name"], expected_room.get("depth"))
        assert stalls[0]["seconds"] > 0.5


@pytest.mark.parametrize("closes", [True, False])
def test_giving_up_with_the_codex_open_closes_it_first(batch, monkeypatch, closes):
    """409: the pause menu does not open over the book."""
    order = []
    batch.args.runs, batch.args.max_minutes = 1, 2
    monkeypatch.setattr(run_agent, "ROOM_STALL_S", 0.5)
    monkeypatch.setattr(driver.Macro, "close_blocking_screens", lambda _: order.append("close") or closes)
    monkeypatch.setattr(driver.Macro, "interact", lambda _: order.append("interact"))
    monkeypatch.setattr(run_agent, "return_to_house", lambda *a, **k: order.append("house") or "enough")
    batch.run(ScriptedBridge(batch.clock, lambda: {**ESCAPE, "screens": ["Codex"]}))
    assert "interact" not in order and order[0] == "close"
    assert order.count("house") == closes and (not closes or order[-2:] == ["close", "house"])


# Slot screen as Vision read runtime/live089_slots.png (Profile 1 in Tartarus).
# The pause menu of live111 as Vision read it: the title has no P.
CUT_TITLE = [("AUSED", .510, .317), ("CONTINUE", .501, .379), ("SETTINGS", .5, .428), ("CONTROLS", .501, .475),
             ("DISPLAY", .501, .524), ("GIVE UP", .5, .595), ("QUIT", .502, .645)]
SLOTS = [("CHOOSE A SAVE SLOT TO BEGIN", .501, .239), ("LOCATION:", .253, .367), ("TARTARUS", .254, .389),
         ("LOCATION:", .408, .367), ("THe HOUSE of HADES", .44, .389),
         ("(EMPTY SAVE SLOT)", .594, .368), ("(EMPTY SAVE SLOT)", .75, .368)]
MENUS = [
    [("PAUSED", .5, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595)],
    [("GIVE UP & RETURN TO MAIN MENU", .5, .31), ("OK", .38, .52)],
    [("HADES", .26, .25), ("PLAY", .09, .48), ("OPTIONS", .11, .55), ("QUIT", .09, .64)],
    SLOTS,
]


@pytest.fixture
def saves(tmp_path, monkeypatch):
    """A fake save folder: Profile 2 active and an untouched Profile 1."""
    (tmp_path / "activeProfile").write_bytes(b"SGB1\x08\x00\x00\x00Profile2")
    (tmp_path / "Profile1.sav").write_bytes(b"profile one")
    (tmp_path / "Profile1.sjson").write_bytes(b"{}")
    monkeypatch.setattr(run_baseline, "SAVE_DIR", tmp_path)
    return tmp_path


class MenuGame:
    """The screens recovery passes through, driven by Escape and clicks."""
    BUTTONS = {"pause": ((.5, .595), "confirm"), "confirm": ((.38, .52), "title"),
               "title": ((.09, .48), "slot"), "slot": ((.44, .389), "house")}
    BACK = {"pause": "run", "confirm": "pause", "slot": "title"}

    def __init__(self, unreadable=None, rows=None):
        self.screen, self.unreadable = "run", unreadable
        self.rows = {screen: MENUS[i] for i, screen in enumerate(self.BUTTONS)} | (rows or {})
        self.aim, self.clicks, self.escapes = None, [], []

    def apply(self, action):
        self.aim = action.aim

    def tap(self, button, **kwargs):
        if button == "escape":
            self.escapes.append(self.screen)
            self.screen = "pause" if self.screen == "run" else self.BACK.get(self.screen, self.screen)
        elif button == "attack":
            self.clicks.append(self.aim)
            target, after = self.BUTTONS.get(self.screen, (None, None))
            if self.aim == target:
                self.screen = after

    def scan(self, *args):
        if self.screen == self.unreadable or self.screen not in self.BUTTONS:
            return []
        return self.rows[self.screen]

    def observation(self):
        # The bridge is silent while a menu is open.
        return {"run": ESCAPE, "house": HOUSE}.get(self.screen)


@pytest.mark.parametrize("case", ["success", "no_pause", "no_confirm", "no_ok", "no_title", "no_house", "stop",
                                  "profile1_written", "profile1_active", "bad_scan", "stuck_confirm", "slot_click_lost",
                                  "split_title", "cut_title"])
def test_menu_recovery(rig, monkeypatch, saves, case):
    rows = {"stuck_confirm": {"confirm": MENUS[1][:1]},
            "no_ok": {"confirm": MENUS[1][:1]},
            # Vision's reading of live106's pause menu: the title in two pieces.
            "split_title": {"pause": [("P", .427, .314), ("AUSED", .514, .317), *MENUS[0][1:]]},
            "cut_title": {"pause": CUT_TITLE},
            "no_house": {"slot": [row for row in SLOTS if "HOUSE" not in row[0]]}}.get(case)
    game = MenuGame(unreadable={"no_pause": "pause", "no_confirm": "confirm", "no_title": "title"}.get(case),
                    rows=rows)
    if case == "stuck_confirm":
        game.BACK = {**game.BACK, "confirm": "confirm"}
    elif case == "slot_click_lost":
        game.BUTTONS = {**game.BUTTONS, "slot": ((.44, .389), "slot")}
    controller = SimpleNamespace(apply=game.apply, tap=game.tap, check_stop=rig.controller.check_stop,
                                 ensure_safe=rig.controller.check_stop)

    def observation():
        if game.screen == "house":
            if case == "stop":  # STOP while the save is still loading.
                rig.stop.touch()
                return None
            if case == "profile1_written":
                os.utime(saves / "Profile1.sav", ns=(1, 1))
            elif case == "profile1_active":
                (saves / "activeProfile").write_bytes(b"SGB1\x08\x00\x00\x00Profile1")
        return game.observation()

    def scan(*args):
        if case == "bad_scan" and not getattr(scan, "failed", False):
            scan.failed = True
            raise ValueError("Expecting value: line 1 column 1 (char 0)")
        return game.scan()

    monkeypatch.setattr(stall_recovery, "_window_text", scan)
    monkeypatch.setattr(stall_recovery.importlib.util, "find_spec", lambda _: True)
    monkeypatch.setattr(stall_recovery, "time", rig.clock)
    monkeypatch.setattr(quit_game, "time", rig.clock)
    monkeypatch.setattr(quit_game.next_frame, "__defaults__", (rig.clock.time, rig.clock.sleep, .3))
    bridge = ScriptedBridge(rig.clock, observation)
    room = ("C_Combat05", 29)
    if case == "stop":
        with pytest.raises(InputStopped, match="Stop file"):
            stall_recovery.return_to_house(controller, bridge, 1, room, 2)
        return
    error = stall_recovery.return_to_house(controller, bridge, 1, room, 2)
    expected, clicks, escapes, screen = {
        "success": (None, 4, ["run"], "house"),
        "bad_scan": (None, 4, ["run"], "house"),
        "split_title": (None, 4, ["run"], "house"),
        "cut_title": (None, 4, ["run"], "house"),
        "no_pause": ("Give Up was not visible in the pause menu; could not reach a quit-ready screen",
                     0, ["run"], "pause"),
        # An unreadable screen gets no Escape: it could be a loading save.
        "no_confirm": ("Give Up confirmation was not visible; could not reach a quit-ready screen",
                       1, ["run"], "confirm"),
        "no_ok": ("Give Up confirmation was not visible; closed the menus and resumed the run",
                  1, ["run", "confirm", "pause"], "run"),
        "stuck_confirm": ("Give Up confirmation was not visible; could not reach a quit-ready screen",
                          1, ["run", "confirm"], "confirm"),
        "slot_click_lost": ("timed out waiting for the House; left at the title screen",
                            4, ["run", "slot"], "title"),
        "no_title": ("Play was not visible on the title screen; could not reach a quit-ready screen",
                     2, ["run"], "title"),
        "no_house": ("training slot 2 did not visibly show the House; left at the title screen (finish with "
                     "quit_game --from-menu)", 3, ["run", "slot"], "title"),
        "profile1_written": ("PROFILE 1 FILES CHANGED", 4, ["run"], "house"),
        "profile1_active": ("could not verify that training slot 2 is the loaded save", 4, ["run"], "house"),
    }[case]
    assert (error is None) if expected is None else error.startswith(expected), error
    assert game.clicks == [(.5, .595), (.38, .52), (.09, .48), (.44, .389)][:clicks]
    # Escape opens the pause menu, then backs out only from a recognised menu.
    assert game.escapes == escapes
    assert game.screen == screen


def test_recovery_refuses_before_escape_without_the_training_profile(rig, saves):
    (saves / "activeProfile").write_bytes(b"SGB1\x08\x00\x00\x00Profile1")
    taps = []
    controller = SimpleNamespace(tap=taps.append, check_stop=rig.controller.check_stop)
    error = stall_recovery.return_to_house(controller, None, 1, ("C_Combat05", 29), 2)
    assert error.startswith("could not verify the active training profile before Give Up")
    assert taps == []


def _without(rows, *dropped):
    return [row for row in rows if row not in dropped]


@pytest.mark.parametrize(("rows", "slot"), [
    (SLOTS, 1), (SLOTS, 3), (SLOTS, 4),
    # Review of b36bde7: a label read left of Profile 1 plus a missed card
    # gave four boxes, so counting from the left picked Profile 1 in the House.
    ([*_without(SLOTS, ("TARTARUS", .254, .389), ("(EMPTY SAVE SLOT)", .75, .368)),
      ("THE HOUSE OF HADES", .285, .389), ("LOCATION:", .10, .367)], 2),
    (_without([*SLOTS, ("LOCATION:", .10, .367)], ("(EMPTY SAVE SLOT)", .75, .368)), 2),
    ([*SLOTS, ("LOCATION:", .10, .367)], 2),  # Inserted label, all cards present.
    ([*SLOTS, ("LOCATION:", .41, .368)], 2),  # Duplicated label.
    (_without([*SLOTS, ("LOCATION:", .41, .368)], ("(EMPTY SAVE SLOT)", .75, .368)), 2),
    (_without(SLOTS, ("(EMPTY SAVE SLOT)", .594, .368)), 2),  # Missing card.
    (_without(SLOTS, ("LOCATION:", .253, .367)), 2),  # Missing Profile 1 card.
    ([*_without(SLOTS, ("THe HOUSE of HADES", .44, .389)), ("TARTARUS", .41, .389)], 2),  # Tartarus card.
    ([*SLOTS, ("TARTARUS", .43, .389)], 2),  # Two readings under the card.
    ([(text, x + .03, y) for text, x, y in SLOTS], 2),  # Cards shifted, e.g. another window size.
    ([*SLOTS, ("LOCATION:", .33, .367)], 2),  # Label between two cards.
])
def test_slot_picker_refuses_unclear_cards(rows, slot):
    assert stall_recovery.menu_target(rows, "slot", slot) is None


def test_slot_picker_selects_the_training_card_by_position():
    assert stall_recovery.menu_target(SLOTS, "slot", 2) == (.44, .389)
    house_in_three = [*_without(SLOTS, ("(EMPTY SAVE SLOT)", .594, .368)),
                      ("LOCATION:", .564, .367), ("THE HOUSE OF HADES", .596, .389)]
    assert stall_recovery.menu_target(house_in_three, "slot", 3) == (.596, .389)
    assert stall_recovery.menu_target(house_in_three, "slot", 2) == (.44, .389)


def test_slot_picker_reads_the_archived_slot_screen():
    """Vision on a real capture (main checkout runtime), when it is available."""
    image = Path(os.environ.get("HADES_TEST_RUNTIME", Path(__file__).resolve().parents[1] / "runtime")) / "live089_slots.png"
    pytest.importorskip("Vision")
    if not image.exists():
        pytest.skip("archived slot screen not available")
    rows = stall_recovery._read_text(image)
    target = stall_recovery.menu_target(rows, "slot", 2)
    assert target is not None and abs(target[0] - .44) < .01
    assert all(stall_recovery.menu_target(rows, "slot", slot) is None for slot in (1, 3, 4))


def test_live_training_passes_its_slot_to_stall_recovery(monkeypatch, tmp_path):
    argv = []
    monkeypatch.setattr(live, "running_game_pids", lambda: [1])
    monkeypatch.setattr(live, "require_training_slot", lambda slot: None)
    monkeypatch.setattr(live, "ROOT", tmp_path)
    monkeypatch.setattr(live, "SAVE_DIR", tmp_path / "saves")
    (tmp_path / "saves").mkdir()
    monkeypatch.setattr(live.run_agent, "main", lambda args, **kwargs: argv.extend(args) or 0)
    args = SimpleNamespace(slot=3, episodes=1, runs=1, speed=1.0, max_minutes=1.0, seed=1, resume_idle_s=1.0,
                           max_pause_minutes=1.0, name="t", whiff_penalty=0.0, trap_penalty=0.0, dash_penalty=0.0,
                           revive_penalty=0.0, last_revive_penalty=0.0)
    assert live.run_live(args, extra_meta={}) == 0
    assert argv[argv.index("--save-slot") + 1] == "3"


@pytest.mark.parametrize(("rows", "screen"), [
    ([("P", .43, .31), ("AUSED", .5, .31), ("GIVE UP", .5, .595)], "pause"),  # no Continue
    ([("P", .13, .31), ("AUSED", .2, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595)], "pause"),  # not where the title is
    ([("CAUSED", .5, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595)], "pause"),
    ([("P", .43, .31), ("AUSED", .5, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595), *MENUS[1]], "pause"),  # the dialog is open
    ([("AUSED", .5, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595)], "pause"),  # no P
    ([row for row in CUT_TITLE if row[0] != "DISPLAY"], "pause"),  # nor the whole menu
    ([*CUT_TITLE, ("OK", .38, .52)], "pause"),  # a dialog's button
    ([*CUT_TITLE, ("CANCEL", .62, .52)], "pause"),
    ([("GIVE UP", .43, .48), *CUT_TITLE], "pause"),  # two to choose from
    ([(text, x, 1 - y) for text, x, y in CUT_TITLE], "pause"),  # another order
    ([("P", .43, .5), ("AUSED", .5, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595)], "pause"),  # another line
])
def test_a_split_title_alone_is_no_pause_menu(rows, screen):
    assert stall_recovery.menu_target(rows, screen, 2) is None


@pytest.mark.parametrize(("change", "swallowed", "outcome"), [
    ({"room": {**ESCAPE["room"], "combat": True}}, 0, None),
    ({"boonMenu": {"options": []}}, 0, None),
    ({"screens": ["Store"]}, 1, None),       # the first Escape closes the menu, the second pauses
    ({"screens": ["Store"]}, 99, "could not reach"),  # the menu stays: nothing was resumed
    ({"hero": {"dead": True}}, 0, "changed before Escape"),
])
def test_giving_up_anywhere_reads_the_pause_menu_first(rig, monkeypatch, saves, change, swallowed, outcome):
    """Handoff 236: in the Temple a fight or an open menu must not hold the session."""
    game = MenuGame()
    taps, running = game.tap, {**ESCAPE, **change}

    def tap(button, **kwargs):
        nonlocal swallowed
        if button == "escape" and swallowed > 0:
            swallowed -= 1
            game.escapes.append("swallowed")
            return
        taps(button, **kwargs)

    controller = SimpleNamespace(apply=game.apply, tap=tap, check_stop=rig.controller.check_stop,
                                 ensure_safe=rig.controller.check_stop)
    monkeypatch.setattr(stall_recovery, "_window_text", game.scan)
    monkeypatch.setattr(stall_recovery.importlib.util, "find_spec", lambda _: True)
    monkeypatch.setattr(stall_recovery, "time", rig.clock)
    monkeypatch.setattr(quit_game, "time", rig.clock)
    monkeypatch.setattr(quit_game.next_frame, "__defaults__", (rig.clock.time, rig.clock.sleep, .3))
    bridge = ScriptedBridge(rig.clock, lambda: running if game.screen == "run" else game.observation())
    room = (ESCAPE["room"]["name"], ESCAPE["room"]["depth"])
    refused = stall_recovery.return_to_house(controller, bridge, 1, room, 2)
    assert "changed before Escape" in refused and not game.escapes and not game.clicks  # unasked: as before
    error = stall_recovery.return_to_house(controller, bridge, 1, room, 2, anywhere=True)
    if outcome is None:
        assert error is None and len(game.clicks) == 4 and game.screen == "house"
    else:
        assert outcome in error and stall_recovery.still_in_run(error) is (outcome != "could not reach")
        assert not game.clicks and game.screen == "run"


def test_only_a_running_escape_is_tried_again():
    assert not stall_recovery.still_in_run(None)
    assert not stall_recovery.still_in_run("PROFILE 1 FILES CHANGED during recovery")
    assert not stall_recovery.still_in_run("x; could not reach a quit-ready screen after the pause step")


@pytest.mark.parametrize("opens", [False, True])
def test_a_story_room_that_stays_locked_costs_the_escape_and_not_the_batch(batch, monkeypatch, opens):
    # live129: twelve failed approaches to Patroclus ended the session after 28 minutes.
    story = {**ESCAPE, "room": {"name": "C_Story01", "depth": 31, "combat": False, "exitsUnlocked": False},
             "doors": [{"id": 1, "x": 900.0, "y": 0.0, "lit": False}], "pickups": [], "interactables": [],
             "view": {"x": 0, "y": 0, "halfWidth": 1129, "halfHeight": 635},
             "npcs": [{"id": 2, "x": 300.0, "y": 0.0, "usePrompt": False}]}
    state, recovered, started, talks = story, [], [], []
    batch.args.runs = 10
    batch.args.max_minutes = 2
    monkeypatch.setattr(run_agent.HouseVisits, "pending", lambda *a: False)
    monkeypatch.setattr(driver.Macro, "walk_with_detours", lambda *a, **k: None)

    def talk(*args, **kwargs):
        talks.append(batch.clock.now)
        return False

    def seen():
        # The last talk opens the door a second later: no reason to give up.
        if opens and len(talks) == run_agent.MAX_STORY_APPROACHES and batch.clock.now > talks[-1] + 1.0:
            return {**story, "room": {**story["room"], "exitsUnlocked": True}, "doors": [{**story["doors"][0], "lit": True}]}
        return state

    monkeypatch.setattr(driver.Macro, "talk_to", talk)
    monkeypatch.setattr(driver.Macro, "take_door", lambda *a, **k: started.append(True))

    def interact(_):
        started.append(True)

    def recover(_, bridge, wid, room, slot):
        nonlocal state
        recovered.append(room)
        state = HOUSE
        batch.clock.now += 5.0  # the menus take a while, and the next frame shows the House
        return None

    monkeypatch.setattr(driver.Macro, "interact", interact)
    monkeypatch.setattr(run_agent, "return_to_house", recover)
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if started else [1])
    assert batch.run(ScriptedBridge(batch.clock, seen)) == 0
    if opens:
        assert started and not recovered
        return
    assert recovered == [("C_Story01", 31)] and started  # back in the House he sets out again
    assert len(talks) == run_agent.MAX_STORY_APPROACHES
    assert [f["event"] for name, f in batch.logs if name == "stalls"] == ["talk_give_up", "stall_recovery"]


@pytest.mark.parametrize("text", ["GIVE UP", "CIVE UP", "CIVEUP"])
def test_give_up_is_found_in_vision_s_own_misreadings(text):
    """As read from live137's menus; its Give Up was "not visible" to the recovery."""
    menu = [("PAUSED", .5, .317), ("ContInuE", .501, .379), ("SETTINGS", .501, .427), ("CONTROLS", .501, .474),
            ("DISPLAY", .501, .523), (text, .501, .595), ("OUIT", .502, .645)]
    assert stall_recovery.menu_target(menu, "pause", 2) == (.501, .595)
    assert stall_recovery.menu_target([("AUSED", .5, .317), *menu[1:]], "pause", 2) == (.501, .595)
    assert stall_recovery.menu_target(menu, "unwind", 2) == "pause menu"


@pytest.mark.parametrize("title", ["GIVE UP e RETURN TO MAIN MENU", "CIVE UP & RETURN TO MAIN MENU"])
@pytest.mark.parametrize("button", ["OK", "\u041eK", "0K"])
def test_the_dialog_is_found_in_vision_s_own_misreadings(title, button):
    dialog = [(title, .5, .317), (button, .38, .526), ("CANCEL", .626, .524), ("CIVEUP", .5, .598)]
    assert stall_recovery.menu_target(dialog, "confirm", 2) == (.38, .526)
    assert stall_recovery.menu_target([*dialog, ("PAUSED", .5, .3), ("CONTINUE", .5, .38)], "pause", 2) is None


@pytest.mark.parametrize("menu, screen, other", [
    (0, "pause", ("CIVE UP", .5, .645)), (0, "pause", ("GIVE UP", .5, .38)), (1, "confirm", ("0K", .38, .45))])
def test_a_button_read_twice_or_elsewhere_is_not_clicked(menu, screen, other):
    """Loose reading must not choose between two rows, nor take another button's place (review of 374)."""
    rows = [("PAUSED", .5, .31), ("CONTINUE", .5, .38), ("GIVE UP", .5, .595)] if menu == 0 else MENUS[1]
    assert stall_recovery.menu_target(rows, screen, 2)
    assert stall_recovery.menu_target([other, *rows], screen, 2) is None
    button = "GIVE UP" if menu == 0 else "OK"
    assert stall_recovery.menu_target([other, *(row for row in rows if row[0] != button)], screen, 2) is None
