"""The way through the Temple of Styx and out of a won run (handoff 236).

Every observation here is made up: he has not been in the Temple yet.
"""
import json
import math
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.bridge import BridgeMessage
from agent.bridge.tail import LogTailBridge
from agent.macro import driver, planner, rules, styx
from scripts import run_agent
from scripts.stall_recovery import RESUMED
from test_bridge_mod import lua as mod_lua
from test_interruption_pause import rig as pause_rig
from test_macro_stall_guards import ScriptedBridge, batch as real_loop
from test_walk_planner import rectangle, room as grid_of

rig, batch, lua = pause_rig, real_loop, mod_lua
HEADINGS = {"right": (1, 0), "left": (-1, 0), "up": (0, -1), "down": (0, 1), "up_right": (1, -1),
            "up_left": (-1, -1), "down_right": (1, 1), "down_left": (-1, 1)}


class World:
    """A hero on a grid, moved by the controller's keys as the clock runs."""

    def __init__(self, room, grid, hero, *, speed=540.0, **obs):
        self.now, self.room, self.grid, self.hero, self.speed = 0.0, room, grid, hero, speed
        self.extra, self.heading, self.presses, self.dashes = obs, None, [], 0
        self.on_press = lambda: None

    def sleep(self, seconds):
        steps = max(1, round(seconds * 120))
        for _ in range(steps):
            self.now += seconds / steps
            self._move(self.speed * seconds / steps)

    def monotonic(self):
        return self.now

    time = monotonic

    def _move(self, distance):
        if self.heading:
            dx, dy = HEADINGS[self.heading]
            length = math.hypot(dx, dy)
            end = self.hero[0] + dx * distance / length, self.hero[1] + dy * distance / length
            if self.grid is None or planner.cell_at(*end) not in self.grid.cells:
                self.hero = end

    def apply(self, action):
        self.heading = action.movement

    def tap(self, button, hold_s=0.08):
        self.sleep(hold_s)
        if button == "dash" and self.heading:
            self.dashes += 1
            dx, dy = HEADINGS[self.heading]
            end = tuple(p + 330 * d / math.hypot(dx, dy) for p, d in zip(self.hero, (dx, dy)))
            if planner.cell_at(*end) not in self.grid.cells:
                self.hero = end
        elif button == "interact":
            self.presses.append(self.hero)
            self.on_press()
        return True

    def ensure_safe(self):
        pass

    def policy_obs(self):
        return {"room": self.room, "hero": {"x": self.hero[0], "y": self.hero[1]}, "screen": "InGameUI",
                "inRun": True, **self.extra}

    @property
    def latest_obs(self):
        return BridgeMessage("obs", int(self.now / 0.025), {"obs": self.policy_obs(), "speed": 1.0}, self.now)

    def macro(self, monkeypatch):
        monkeypatch.setattr(driver, "time", self)
        monkeypatch.setattr(driver.planner, "load", lambda _: self.grid)
        return driver.Macro(self, self, SimpleNamespace(width=1920, height=1080))


def temple(name, depth=40, **room):
    return {"name": name, "depth": depth, "biome": "Styx", "combat": False, "exitsUnlocked": True, **room}


def wing(i, reward="Boon", **row):
    return {"id": i, "x": 1000.0 * i, "y": 0.0, "lit": True, "reward": reward, **row}


# As the mod exports it: the door draws no icon, so it has no reward (checked below).
LAST = {"id": styx.LAST_DOOR, "x": 11581.0, "y": 6453.0, "lit": True, "reroll": False}

HUB_DOORS = """
  locs[547460] = { X = 11581, Y = 6453 }; locs[551169] = { X = 7000, Y = 6000 }
  OfferedExitDoors = {
    [547460] = { Name = "TravelDoor01", HideRewardPreview = true, ReadyToUse = true,
      Room = { Name = "D_Boss01", LinkedRoom = "E_Intro", ChosenRewardType = "RoomRewardMetaPointDrop",
               RewardPreviewIcon = "RoomElitePreview4", NoReroll = true } },
    [551169] = { Name = "TravelDoor03", ReadyToUse = true, Room = { ChosenRewardType = "WeaponUpgrade" } } }
"""


def plain(value):
    """A Lua table of the snapshot as the Python side reads it from JSON."""
    if not hasattr(value, "items"):
        return value
    rows = dict(value.items())
    if rows and set(rows) == set(range(1, len(rows) + 1)):
        return [plain(rows[i]) for i in sorted(rows)]
    return {key: plain(item) for key, item in rows.items()}


def test_the_last_door_as_the_mod_exports_it_is_known_by_its_place(lua):
    lua.execute(HUB_DOORS)
    doors = {row["id"]: row for row in plain(lua.eval("AgentBridge.Snapshot()")[0].doors)}
    last, other = doors[styx.LAST_DOOR], doors[551169]
    assert last == LAST and other["reward"] == "WeaponUpgrade"  # nothing about what lies behind it
    obs = {"room": temple("D_Hub"), "hero": {"x": 7000, "y": 6100}, "doors": [other, last]}
    assert rules.choose_door(obs) is last
    macro = object.__new__(driver.Macro)
    assert macro._door_by_misses(obs, {macro._door_key(last): 2}) is last
    run = styx.StyxRun()
    run.observe(obs)
    assert run.wants_cerberus(obs)
    run.cerberus_tried(True)
    assert not run.wants_cerberus({**obs, "doors": [last]})


@pytest.mark.parametrize(("door", "room", "reward"), [
    ("TravelDoor01", "ChosenRewardType = 'Boon', ForceLootName = 'ZeusUpgrade'", None),
    ("StyxWarpDoor", "ChosenRewardType = 'Shop'", None),
    ("ExitDoor", "HideRewardPreview = true", None),  # the stairs into B_Intro, C_Intro and D_Intro
    ("SecretDoor", "ChosenRewardType = 'TrialUpgrade'", "TrialUpgrade"),  # a Chaos gate is told by its looks
    ("ExitDoor", "ChosenRewardType = 'Boon'", "Boon"),
    ("ExitDoor", "NextRoomSet = { 'Styx' }", "BiomeExit"),
    ("ExitDoor", "Name = 'A_Story01'", "Story"),
])
def test_only_drawn_rewards_are_exported(lua, door, room, reward):
    hidden = "true" if door != "ExitDoor" else "nil"
    lua.execute(f"""
      locs[20] = {{ X = 2, Y = 5 }}
      OfferedExitDoors = {{ [20] = {{ Name = "{door}", HideRewardPreview = {hidden}, ReadyToUse = true,
                                    Room = {{ {room} }} }} }}""")
    row, = plain(lua.eval("AgentBridge.Snapshot()")[0].doors)
    assert row.get("reward") == reward and row["lit"]
    assert reward or "god" not in row


# -- rules ---------------------------------------------------------------------
def test_last_door_comes_before_every_wing_in_the_hub_only():
    obs = {"room": temple("D_Hub"), "hero": {"x": 0, "y": 0, "hp": 20, "maxHp": 100},
           "doors": [wing(1, "WeaponUpgrade"), LAST]}
    assert rules.choose_door(obs) is LAST
    obs["room"] = {"name": "C_PostBoss01", "biome": "Elysium"}
    assert rules.choose_door(obs)["id"] == 1


def test_marked_wing_is_worth_less_in_the_temple():
    obs = {"room": temple("D_Hub"), "hero": {"x": 0, "y": 0, "hp": 100, "maxHp": 100},
           "doors": [wing(1, "Boon", mark=rules.MINIBOSS_MARK), wing(2, "Boon")]}
    assert rules.choose_door(obs)["id"] == 2
    obs["room"] = {"name": "A_Combat01", "biome": "Tartarus"}
    assert rules.choose_door(obs)["id"] == 1


def test_missed_last_door_is_tried_again_before_a_wing():
    macro = object.__new__(driver.Macro)
    obs = {"room": temple("D_Hub"), "hero": {"x": 0, "y": 0}, "doors": [wing(1), LAST]}
    key = macro._door_key(LAST)
    assert macro._door_by_misses(obs, {key: 2}) is LAST
    assert macro._door_by_misses(obs, {key: 3})["id"] == 1


# -- what he remembers of a run ------------------------------------------------
def see(run, name, depth, doors=(), **obs):
    seen = {"room": temple(name, depth), "doors": list(doors), **obs}
    run.observe(seen)
    return seen


def test_wing_without_the_sack_then_the_sack_then_cerberus():
    run = styx.StyxRun()
    wings = [wing(1), wing(2)]
    assert not run.wants_cerberus(see(run, "D_Hub", 40, wings))
    see(run, "D_Combat01", 44, [wing(9)])
    assert not run.wants_cerberus(see(run, "D_Hub", 45, wings[1:]))  # the second visit, nothing found
    see(run, "D_Reprieve01", 49, [wing(9, lit=False)])
    assert not run.sack  # the exit is still shut: it lies on the floor
    see(run, "D_Reprieve01", 49, [wing(9)])
    assert run.sack
    hub = see(run, "D_Hub", 50, wings)
    assert run.wants_cerberus(hub)
    run.cerberus_tried(True)
    assert run.wants_cerberus(hub)  # wings still open: it was another talk
    assert not run.wants_cerberus(see(run, "D_Hub", 50, [LAST]))


def test_cerberus_is_bounded_and_forgotten_in_the_house():
    run = styx.StyxRun()
    hub = see(run, "D_Hub", 50, [wing(1), LAST])
    assert run.wants_cerberus(hub)  # a session that began here: the lit last door tells
    for _ in range(styx.MAX_CERBERUS_TRIES):
        run.cerberus_tried(False)
    assert not run.wants_cerberus(hub)
    assert run.wants_cerberus(see(run, "D_Hub", 55, [wing(1), LAST]))
    run.observe({"room": {"house": True}, "house": {"map": "DeathArea"}})
    assert not run.sack and not run.talked and run.tries == 0


def message(speed=1.0, name="D_Boss01", **run):
    return BridgeMessage("obs", 1, {"obs": {"room": {"name": name}}, "speed": speed, "info": {"run": run}}, 0)


AT_HOME = BridgeMessage("obs", 1, {"obs": {"room": {"house": True, "name": "DeathArea"}}, "speed": 1.0}, 0)


def in_order(*messages, start=1):
    return [replace(seen, frame=start + i) for i, seen in enumerate(messages)]


FAIR = dict(godMode=False, heat=0)


@pytest.mark.parametrize(("earlier", "end", "defeated", "counts"), [
    ([message(**FAIR)], message(**FAIR), True, True),
    ([], message(**FAIR), False, False),  # let through by Hades
    ([], message(2.0, **FAIR), True, False),
    ([], message(None, **FAIR), True, False),
    ([], message(godMode=True, heat=0), True, False),
    ([], message(godMode=False, heat=1), True, False),
    ([], message(heat=0), True, False),
    ([], message(godMode=False), True, False),
    ([], None, True, False),
    ([message(3.0, "A_Combat01", **FAIR)], message(**FAIR), True, False),  # spoiled long before
    ([message(name="A_Combat01", godMode=True, heat=0)], message(**FAIR), True, False),
    ([message(name="A_Combat01", godMode=False, heat=2)], message(**FAIR), True, False),
])
def test_a_win_counts_only_when_everything_is_known_and_fair(earlier, end, defeated, counts):
    played = [*earlier, *([end] if end else [])]
    fair = styx.Fairness()
    for seen in in_order(AT_HOME, *played):
        fair.note(seen)
    assert fair.record(end, defeated)["counts_as_milestone"] is counts
    fair = styx.Fairness()  # a session that began in the middle of the escape
    for seen in in_order(*played):
        fair.note(seen)
    assert fair.record(end, defeated)["counts_as_milestone"] is False


@pytest.mark.parametrize(("frames", "reason"), [
    (in_order(AT_HOME, message(**FAIR)) + in_order(message(**FAIR), start=4), "missing_frames"),
    (in_order(AT_HOME, message(heat=0), message(**FAIR)), "unknown"),
    (in_order(AT_HOME, message(godModeLevel=0, **FAIR), message(**FAIR)), "god_mode"),
])
def test_what_spoils_an_escape_stays_until_the_house(frames, reason):
    fair = styx.Fairness()
    for seen in frames:
        fair.note(seen)
    assert fair.spoiled == {reason}
    assert not fair.record(frames[-1], True)["counts_as_milestone"]
    for seen in in_order(AT_HOME, message(**FAIR), start=frames[-1].frame + 1):
        fair.note(seen)
    assert fair.record(message(**FAIR), True)["counts_as_milestone"]


@pytest.mark.parametrize(("hidden", "counts"), [(message(**FAIR), True), (message(2.0, **FAIR), False),
                                                (message(heat=0), False), (None, False)])
def test_the_bridge_shows_every_frame_even_when_only_the_last_is_read(tmp_path, hidden, counts):
    """Several frames arrive between two looks of the runner; None is a broken line."""
    log = tmp_path / "bridge.jsonl"
    log.write_text("")
    bridge, fair = LogTailBridge(log), styx.Fairness()
    bridge.on_observation = fair.note
    with log.open("a") as out:
        for i, seen in enumerate((AT_HOME, hidden, message(**FAIR)), 1):
            out.write("{broken\n" if seen is None else json.dumps({"k": "obs", "f": i, "d": seen.data, "t": 0}) + "\n")
    assert bridge.latest_obs.frame == 3
    assert fair.record(bridge.latest_obs, True)["counts_as_milestone"] is counts


def nameless(speed=1.0, run=FAIR, **obs):
    return BridgeMessage("obs", 1, {"obs": {"inRun": True, **obs}, "speed": speed, "info": {"run": run}}, 0)


@pytest.mark.parametrize(("between", "spoiled"), [
    (nameless(2.0), {"speed"}), (nameless(run={}), {"unknown"}), (nameless(), set()),
    (nameless(2.0, room={"depth": 3}), {"speed"}),
    (nameless(2.0, {}, inRun=False, loading=True, screen="LoadScreen"), set()),
    (nameless(1.0, {}, inRun=False), set()), (nameless(2.0, {}, inRun=False), {"speed"})])
def test_only_a_loading_frame_is_let_off_the_rules(between, spoiled):
    fair = styx.Fairness()
    for seen in in_order(AT_HOME, between, message(**FAIR)):
        fair.note(seen)
    assert fair.spoiled == spoiled
    assert fair.record(message(**FAIR), True)["counts_as_milestone"] is (not spoiled)


def test_the_first_offence_is_kept_with_its_frame_room_and_field():
    fair = styx.Fairness()
    for seen in in_order(AT_HOME, message(name="A_Combat01", godMode=False), message(2.0, **FAIR), message(**FAIR)):
        fair.note(seen)
    assert fair.record(message(**FAIR), True)["first_offence"] == {
        "reason": "unknown", "field": "heat", "frame": 2, "room": "A_Combat01"}
    fair.note(replace(message(**FAIR), frame=9))
    assert fair.first["frame"] == 2 and fair.spoiled == {"unknown", "speed", "missing_frames"}
    fair.note(replace(AT_HOME, frame=10))
    assert fair.first is None


@pytest.mark.parametrize(("waiting", "age", "counts"), [
    ([AT_HOME], 0, True), ([AT_HOME, message(**FAIR)], 0, True), ([AT_HOME, message(2.0, **FAIR)], 0, False),
    ([message(**FAIR)], 0, False), ([AT_HOME], 60, False)])
def test_frames_read_before_the_check_is_attached_count_from_the_house(tmp_path, waiting, age, counts):
    log = tmp_path / "bridge.jsonl"

    def write(messages, start):
        with log.open("a") as out:
            for seen in in_order(*messages, start=start):
                out.write(json.dumps({"k": "obs", "f": seen.frame, "d": seen.data, "t": 1000.0 - age}) + "\n")

    write([message(**FAIR), *waiting], 1)
    bridge, fair = LogTailBridge(log), styx.Fairness()
    fair.attach(bridge, 1000.0)
    write([message(**FAIR)], len(waiting) + 2)
    assert fair.record(bridge.latest_obs, True)["counts_as_milestone"] is counts


def test_the_runner_counts_the_house_frame_it_started_on(play, monkeypatch):
    fairs = []
    original = styx.Fairness.attach

    def attach(self, bridge, *rest):
        original(self, bridge, *rest)
        fairs.append((self, self.from_house))

    monkeypatch.setattr(styx.Fairness, "attach", attach)
    play.run(HOUSE)
    assert fairs[0][1]


@pytest.mark.parametrize("speed", [run_agent.PAUSE_SPEED, 0.1], ids=["now", "older mod"])
def test_an_interruption_pause_does_not_spoil_a_run_but_slow_play_does(speed):
    fair = styx.Fairness()
    slow, normal = message(speed, **FAIR), message(**FAIR)
    for seen, paused in zip(in_order(AT_HOME, normal, normal, slow, slow, normal), (0, 0, 1, 1, 1, 0)):
        fair.note(seen, bool(paused))
    assert not fair.spoiled and fair.pauses == 1
    fair.note(replace(slow, frame=7))
    assert fair.spoiled == {"speed"}


VIEW = {"x": 10700, "y": 6900, "halfWidth": 1280, "halfHeight": 720}


def test_characters_count_only_in_the_picture_with_and_without_the_new_field():
    charon, dog = {"id": 1, "x": 10958, "y": 7100}, {"id": 2, "x": 10771, "y": 6885}
    near = {"view": VIEW, "hero": {"x": 10600, "y": 6900}}
    assert styx.cerberus({**near, "npcs": [charon, dog]}) is dog  # the nearest to his place
    assert styx.cerberus({**near, "npcs": [dict(charon, kind="charon")]}) is None
    assert styx.cerberus({**near, "npcs": [dict(charon, kind="charon"), dict(dog, kind="cerberus")]})["id"] == 2
    # Without the picture the place beside the hero may still be off the screen.
    for far in ({"view": {**VIEW, "x": 7000}, "hero": {"x": 10600, "y": 6900}}, {"hero": {"x": 10600, "y": 6900}},
                {"view": {**VIEW, "halfWidth": 0}, "hero": {"x": 10600, "y": 6900}}):
        assert styx.cerberus({**far, "npcs": [dict(dog, kind="cerberus")]}) is None
        assert styx.cerberus({**far, "npcs": [dog]}) is None
        assert styx.cerberus({**far, "npcs": [dict(dog, usePrompt=True)]})  # a prompt is on the screen


def test_an_empty_place_means_he_was_fed_only_after_he_was_seen_there():
    run, there = styx.StyxRun(), [{"id": 2, "x": 10771, "y": 6885}]
    near = dict(view=VIEW, hero={"x": 10600, "y": 6900})
    hub = see(run, "D_Hub", 50, [LAST], **near)
    assert run.wants_cerberus(hub)  # the mod may have left him out
    assert run.wants_cerberus(see(run, "D_Hub", 50, [LAST], npcs=there, **near))
    assert not run.wants_cerberus(hub)
    assert run.wants_cerberus({**hub, "view": {**VIEW, "x": 7000}})  # out of the picture: not known
    assert run.wants_cerberus({**hub, "view": None})
    assert run.wants_cerberus(see(run, "D_Hub", 55, [LAST], **near))  # another visit


def test_the_picture_is_the_mods():
    source = Path(styx.__file__).parents[2].joinpath("mod/AgentBridge.lua").read_text()
    found = re.search(r"PictureHalfWidth, PictureHalfHeight = (\d+), (\d+)", source)
    assert tuple(map(float, found.groups())) == styx.PICTURE_HALF
    wide = {"view": {"x": 0, "y": 0, "halfWidth": 1280, "halfHeight": 720}, "hero": {"x": 0, "y": 0}}
    assert styx.in_picture(wide, 799, 399)
    assert not styx.in_picture(wide, 810, 0) and not styx.in_picture(wide, 0, 432)


def test_the_sack_is_known_from_the_lit_door_or_from_the_pickup():
    lying = [{"id": 5, "x": styx.SACK[0], "y": styx.SACK[1], "blocking": True}]
    room, dark = "D_Reprieve01", [wing(9, lit=False)]
    for frames, got in (([dict(doors=dark, pickups=lying)], False), ([{}], False),
                        ([dict(doors=dark, pickups=[])], False),
                        ([dict(doors=dark, pickups=lying), dict(doors=dark)], False),
                        ([dict(doors=dark, pickups=lying), dict(doors=dark, pickups=[])], True),
                        ([dict(doors=dark, pickups=lying), dict(doors=dark, pickups=[], pickupsComplete=False)], False),
                        ([dict(doors=dark, pickups=lying, pickupsComplete=False), dict(doors=dark, pickups=[])], True),
                        ([dict(doors=[wing(9)], pickupsComplete=False)], True)):
        run = styx.StyxRun()
        for frame in frames:
            see(run, room, 49, **frame)
        see(run, "D_Hub", 50, [wing(1)])
        assert run.sack is got


@pytest.mark.parametrize(("hp", "change", "expected"), [
    (40, {}, 2), (60, {}, None), (40, {"mark": rules.MINIBOSS_MARK}, None), (40, {"lit": False}, None),
    (40, {"reward": "Boon"}, None),
])
def test_a_heart_wing_before_cerberus_only_when_badly_hurt(hp, change, expected):
    run = styx.StyxRun()
    heart = {**wing(2, styx.HEART), **change}
    hub = see(run, "D_Hub", 50, [wing(1, "WeaponUpgrade"), heart, LAST], hero={"hp": hp, "maxHp": 100})
    assert run.heart_wing(hub) is None  # not without the sack
    run.sack = True
    assert run.heart_wing(hub) == expected
    run.heart_tried = True
    assert run.heart_wing(hub) is None


def test_the_shop_sells_him_a_heart_first():
    hero = {"hp": 30, "maxHp": 100, "money": 200}
    wares = [{"kind": "ZeusUpgrade", "cost": 150}, {"kind": styx.HEART, "cost": 125}]
    assert min(wares, key=lambda ware: rules.ware_order(ware, hero))["kind"] == styx.HEART
    assert rules.ware_wanted(wares[1], hero, "D_Hub")


def test_the_wanted_door_comes_first():
    macro = object.__new__(driver.Macro)
    obs = {"room": temple("D_Hub"), "hero": {"x": 0, "y": 0}, "doors": [wing(2, styx.HEART), LAST]}
    macro.wanted_door = 2
    assert macro._door_by_misses(obs, {})["id"] == 2
    macro.wanted_door = None
    assert macro._door_by_misses(obs, {}) is LAST


# -- walking and pressing ------------------------------------------------------
def test_far_exit_is_pressed_from_its_own_range(monkeypatch):
    # The way into the Temple: the door's anchor lies 365 units from the floor.
    door = {"id": 5, "x": 0.0, "y": -640.0, "lit": True, "reward": None}
    grid = boxed(rectangle(-1000, -1000, 1000, -300), door=door)
    world = World(temple("D_Intro"), grid, (0.0, 300.0), doors=[door])
    macro = world.macro(monkeypatch)
    pressed_before = []
    assert macro.take_door(60, before_press=lambda: pressed_before.append(len(world.presses))) is door
    assert pressed_before == [0] and len(world.presses) == 1
    assert math.dist(world.presses[0], (0.0, -465.0)) <= 400


def test_an_ordinary_room_does_not_use_the_temple_way(monkeypatch):
    door = {"id": 5, "x": 0.0, "y": -300.0, "lit": True, "reward": "Boon"}
    world = World({"name": "C_Combat01", "depth": 9, "biome": "Elysium"}, boxed(), (0.0, 300.0), doors=[door])
    macro = world.macro(monkeypatch)
    monkeypatch.setattr(driver.Macro, "_styx_door", lambda *_: pytest.fail("Temple code outside the Temple"))
    assert macro.take_door(60) is door


def test_a_door_that_cannot_be_reached_ends_in_a_miss_within_the_budget(monkeypatch):
    door = wing(1, x=0.0, y=-3000.0)
    world = World(temple("D_Hub"), boxed(rectangle(-1000, -300, 1000, -200)), (0.0, 300.0), doors=[door])
    macro = world.macro(monkeypatch)
    assert macro.take_door(20) is None
    assert not world.presses and world.now < 25
    assert macro._door_walk_failures["D_Hub", 40] == {macro._door_key(door): 1}


def boxed(*walls, door=None, **kinds):
    """A closed room of 2000 by 2000 units round the origin."""
    grid = grid_of(rectangle(-1100, -1100, 1100, -1000), rectangle(-1100, 1000, 1100, 1100),
                   rectangle(-1100, -1100, -1000, 1100), rectangle(1000, -1100, 1100, 1100), *walls, **kinds)
    if door:
        grid.anchors = {door["id"]: (door["x"], door["y"])}
    return grid


def test_the_pit_is_crossed_with_one_dash_and_the_door_used(monkeypatch):
    # Both banks are closed off from each other, as in the real room.
    pit = rectangle(-1000, -60, 1000, 60)
    monkeypatch.setitem(styx.PITS, "D_Mini08", (((-300.0, 120.0), (-250.0, 120.0)), (1.0, -1.0)))
    door = {"id": 5, "x": 400.0, "y": -500.0, "lit": True, "reward": None}
    world = World(temple("D_Mini08"), boxed(gaps=(pit,), door=door), (-500.0, 500.0), doors=[door])
    macro = world.macro(monkeypatch)
    assert macro.take_door(60) is door
    assert world.dashes == 1 and len(world.presses) == 1
    assert math.dist(world.presses[0], (400, -500)) <= 170


def test_stand_points_are_free_connected_and_in_range():
    grid = boxed(rectangle(-1000, -400, 1000, -300))
    use = (0.0, -350.0)
    points = styx.stand_points(grid.cells, (0.0, 300.0), use, 200.0)
    assert points
    for point in points:
        assert planner.cell_at(*point) not in grid.cells
        assert math.dist(point, use) <= 150 and point[1] > -300  # never behind the wall
    assert not styx.stand_points(grid.cells, (0.0, 300.0), (0.0, -800.0), 200.0)


def test_hub_map_opens_only_for_the_last_door():
    blocker = dict(rectangle(0, 0, 100, 100), id=styx.CERBERUS_BLOCKER)
    other = dict(rectangle(300, 0, 400, 100), id=7)
    grid = grid_of(blocker, other)
    opened = styx.open_hub(grid)
    assert [row["id"] for row in opened.geometry["blocking_polygons"]] == [7]
    assert len(grid.geometry["blocking_polygons"]) == 2 and styx.open_hub(grid) is opened


@pytest.mark.parametrize("kind", ["cerberus", None], ids=["new-mod", "old-mod"])
def test_the_sack_is_handed_over_from_his_own_use_range(monkeypatch, kind):
    dog = {"id": 547487, "x": 10771.0, "y": 6885.0, "usePrompt": False}
    if kind:
        dog["kind"] = kind
    grid = SimpleNamespace(cells=set())
    world = World(temple("D_Hub"), grid, (10600.0, 6900.0), npcs=[dog])
    macro = world.macro(monkeypatch)
    monkeypatch.setattr(driver.Macro, "_geometry_view", lambda *_: (None, None))
    world.grid = None

    def press():
        world.extra["screens"] = ["Dialog"]

    world.on_press = press
    dog["usePrompt"] = True
    assert macro.feed_cerberus()
    assert len(world.presses) == 1


def test_no_cerberus_in_sight_presses_nothing(monkeypatch):
    world = World(temple("D_Hub"), None, (10600.0, 6900.0), npcs=[{"id": 1, "x": 10958.0, "y": 8280.0}])
    macro = world.macro(monkeypatch)
    assert not macro.feed_cerberus()
    assert not world.presses


def test_he_steers_by_the_place_and_not_by_a_character_out_of_the_picture(monkeypatch):
    aims = []
    dog = {"id": 547487, "x": 9000.0, "y": 9000.0, "kind": "cerberus"}  # a place he cannot know
    world = World(temple("D_Hub"), None, (7000.0, 7000.0), npcs=[dog])
    macro = world.macro(monkeypatch)
    monkeypatch.setattr(driver.Macro, "_walk_to_stand", lambda self, place, *_: aims.append(place))
    monkeypatch.setattr(driver.Macro, "talk_to", lambda *a, **k: pytest.fail("talked to someone unseen"))
    assert not macro.feed_cerberus()
    assert aims == [styx.CERBERUS]


def test_a_click_is_held_back_when_the_menu_has_gone(monkeypatch):
    world = World(temple("D_Hub"), None, (0.0, 0.0))
    macro, taps = world.macro(monkeypatch), []
    monkeypatch.setattr(world, "tap", lambda button, hold_s: taps.append(button))
    assert not macro.click_ui(1260, 996, ready=lambda obs: False) and not taps
    assert macro.click_ui(1260, 996, ready=lambda obs: True) and taps == ["attack"]


def test_a_click_needs_a_newer_frame_that_still_shows_the_menu(monkeypatch):
    world = World(temple("D_Hub"), None, (0.0, 0.0), screens=[styx.PACT])
    macro, taps, asked = world.macro(monkeypatch), [], []
    monkeypatch.setattr(world, "tap", lambda button, hold_s: taps.append(button))
    old = world.latest_obs
    monkeypatch.setattr(World, "latest_obs", property(lambda self: old))  # the stream stands still
    assert not macro.click_ui(1260, 996, ready=lambda obs: asked.append(obs) or True)
    assert not taps and not asked


@pytest.mark.parametrize(("name", "closes", "left"), [
    ("Store", "escape", False), ("Store", "click", False), (styx.RUN_CLEAR, "click", False),
    (styx.PACT, "click", False), ("Store", None, True), ("TraitTrayScreen", None, True)])
def test_each_blocking_screen_is_closed_its_own_way(monkeypatch, name, closes, left):
    world = World(temple("D_Hub"), None, (0.0, 0.0), screens=[name])
    macro, clicks = world.macro(monkeypatch), []

    def escape(_self):
        if closes == "escape":
            world.extra["screens"] = []

    def click(_self, x, y, *, ready):
        assert ready(world.policy_obs())
        clicks.append((x, y))
        if closes == "click":
            world.extra["screens"] = []
        return True

    monkeypatch.setattr(driver.Macro, "close_screen", escape)
    monkeypatch.setattr(driver.Macro, "click_ui", click)
    assert macro.close_blocking_screens() is not left
    buttons = set(styx.RUN_CLEAR_CLICKS) if name == styx.RUN_CLEAR else {styx.BLOCKING_SCREENS[name]}
    assert set(clicks) <= buttons and bool(clicks) == (closes != "escape" and name != "TraitTrayScreen")
    assert world.now < 15


class Frames:
    """A stream that shows the given (frame, observation) pairs, one a look."""

    def __init__(self, *frames):
        self.frames, self.now = list(frames), 0.0

    @property
    def latest_obs(self):
        frame, obs = self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]
        return BridgeMessage("obs", frame, {"obs": obs, "speed": 1.0}, self.now)

    def policy_obs(self):
        return self.frames[0][1]

    def macro(self, monkeypatch, sent):
        def sleep(seconds):
            self.now += seconds

        monkeypatch.setattr(driver, "time", SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now,
                                                            sleep=sleep))
        controller = SimpleNamespace(apply=lambda action: None, tap=lambda button, **_: sent.append(button),
                                     ensure_safe=lambda: None)
        return driver.Macro(self, controller, SimpleNamespace(width=1920, height=1080))


@pytest.mark.parametrize("after", [
    {"room": temple("D_Hub")}, AT_HOME.data["obs"], {"room": {**temple("D_Combat01", 41), "combat": True}},
    {"room": temple("D_Combat01", 41), "screens": ["Store"]}], ids=["room", "house", "fight", "other-visit"])
def test_no_escape_goes_out_once_the_screen_has_closed(monkeypatch, after):
    sent, shop = [], {"room": temple("D_Hub"), "screens": ["Store"]}
    macro = Frames((20, shop), (21, after)).macro(monkeypatch, sent)
    assert macro.close_blocking_screens() is not bool(after.get("screens"))
    assert sent == []


def test_no_escape_goes_out_on_a_stream_that_stands_still(monkeypatch):
    sent = []
    macro = Frames((20, {"room": temple("D_Hub"), "screens": ["Store"]})).macro(monkeypatch, sent)
    assert not macro.close_blocking_screens() and sent == []


def test_an_older_frame_does_not_let_a_click_out(monkeypatch):
    sent, shop = [], {"room": temple("D_Hub"), "screens": ["Store"]}
    macro = Frames((20, shop), (19, shop)).macro(monkeypatch, sent)
    assert not macro.click_ui(960, 980, ready=lambda obs: True) and sent == []


def test_the_road_to_the_surface_is_walked_at_the_slow_pace(monkeypatch):
    world = World({"name": "E_Intro", "depth": 60}, None, (5948.0, 15275.0), speed=styx.SLOW_WALK)
    macro = world.macro(monkeypatch)
    assert macro.walk_road(styx.ROADS["E_Intro"])
    assert math.dist(world.hero, (11441, 12902)) < 175  # the way out opens by itself there
    assert world.now < run_agent.ROOM_STALL_S


def test_the_road_ends_when_a_leg_is_blocked(monkeypatch):
    world = World({"name": "E_Intro", "depth": 60}, None, (5948.0, 15275.0), speed=0.0)
    assert not world.macro(monkeypatch).walk_road(styx.ROADS["E_Intro"])
    assert world.now < 70


# -- the runner's loop -----------------------------------------------------------
HOUSE = {"room": {"house": True, "name": "DeathArea"}, "house": {"map": "DeathArea"}, "inRun": True,
         "screen": "InGameUI", "hero": {"x": 0, "y": 0}}


@pytest.fixture
def play(batch, monkeypatch):
    """Run the real loop; `scenes` moves on as he acts. The House ends the session."""
    state = SimpleNamespace(scene=None, did=[], info={}, recovered=[], errors=[], anywhere=[])
    vars(batch.args).update(max_minutes=60, rooms=99, runs=0, save_slot=2)

    def note(name, result=None):
        def call(_self, *args, **_kwargs):
            state.macro_door = lambda: _self.wanted_door
            state.did.append((name, *args))
            step = state.on.get(name)
            batch.clock.sleep(0.2)
            if step and name == "click_ui":
                return step(*args) is not False
            return step(*args) if step else result
        return call

    for name, result in (("take_door", None), ("feed_cerberus", False), ("close_screen", None), ("click_ui", True),
                         ("walk_road", False), ("talk_to", False), ("interact", True),
                         ("use_interactable", False), ("collect_pickups", 0)):
        monkeypatch.setattr(driver.Macro, name, note(name, result))
    monkeypatch.setattr(driver.Macro, "hero_xy", lambda self: (0, 0))

    def recover(_c, _bridge, _wid, room, _slot, *, anywhere=False):
        state.recovered.append(room)
        state.anywhere.append(anywhere)
        batch.clock.sleep(1)
        if state.errors:
            return state.errors.pop(0)
        state.scene = HOUSE
        return None

    monkeypatch.setattr(run_agent, "return_to_house", recover)

    class Bridge(ScriptedBridge):
        on_observation = shown = None

        @property
        def latest_obs(self):
            message = super().latest_obs
            message.data["info"] = state.info
            if self.on_observation is not None and message is not self.shown:
                self.shown = message
                self.on_observation(message)
            return message

    def run(scene, **on):
        state.scene, state.on = scene, on
        assert batch.run(Bridge(batch.clock, lambda: state.scene)) == 0
        return state

    state.run = run
    state.events = lambda name: [row for log, row in batch.logs if log == name]
    state.names = lambda: [row[0] for row in state.did]
    return state


def scene(name, depth, doors=(), **obs):
    return {"room": temple(name, depth), "hero": {"x": 0, "y": 0}, "doors": list(doors), "screen": "InGameUI",
            "inRun": True, **obs}


def test_he_plays_on_from_the_hub_to_the_last_door(play):
    hub = lambda depth, doors: scene("D_Hub", depth, doors)
    path = iter([scene("D_Combat01", 44, [wing(9)]), hub(45, [wing(2)]), scene("D_Reprieve01", 49, [wing(9)]),
                 hub(50, [wing(2)]), scene("D_Boss01", 51), None])

    def door():
        play.scene = next(path)
        return {"reward": "Boon"}

    def hand_over():
        play.scene = hub(50, [LAST])
        return True

    def end():
        play.scene = HOUSE if play.scene["room"]["name"] == "D_Boss01" else play.scene
        return False

    play.run(hub(40, [wing(1), wing(2)]), take_door=door, feed_cerberus=hand_over,
             use_interactable=lambda *_: end())
    assert [name for name in play.names() if name in ("take_door", "feed_cerberus")] == [
        "take_door"] * 4 + ["feed_cerberus", "take_door"]
    assert [row["event"] for row in play.events("milestones")] == ["styx_hub_reached"]  # once for three visits
    assert not play.recovered


def test_a_death_in_the_temple_ends_in_the_house(play, batch, monkeypatch):
    dead = scene("D_MiniBoss01", 44)
    dead["hero"]["dead"] = True
    seen = []

    def pids():
        seen.append(1)
        if len(seen) > 20:
            play.scene = HOUSE
        return [1]

    monkeypatch.setattr(run_agent, "running_game_pids", pids)
    play.run(dead)
    assert not play.names() and not play.recovered and play.scene is HOUSE


def test_a_door_that_does_not_open_costs_the_escape_not_the_session(play, capsys):
    play.run(scene("D_Hub", 40, [wing(1)]))
    assert play.names().count("take_door") == run_agent.MAX_DOOR_FAILURES
    assert play.recovered == [("D_Hub", 40)]
    assert "in the House and run budget used" in capsys.readouterr().out


def test_a_door_that_does_not_open_elsewhere_still_stops(play):
    other = scene("C_Combat01", 30, [wing(1)])
    other["room"]["biome"] = "Elysium"
    play.run(other)
    assert play.names().count("take_door") == run_agent.MAX_DOOR_FAILURES
    assert not play.recovered


def test_cerberus_without_an_answer_gives_way_to_the_doors(play):
    play.run(scene("D_Hub", 50, [wing(1), LAST]))
    assert play.names().count("feed_cerberus") == styx.MAX_CERBERUS_TRIES
    assert play.names().count("take_door") == run_agent.MAX_DOOR_FAILURES
    assert play.recovered


def test_the_sack_rooms_fountain_is_pressed_again_a_few_times(play, monkeypatch):
    again = []
    monkeypatch.setattr(driver.Macro, "allow_fountain_again", lambda self: again.append(1))
    play.run(scene("D_Reprieve01", 49, [wing(9, lit=False)],
                   interactables=[{"id": 3, "kind": "fountain", "ready": True, "x": 0, "y": 0}]))
    assert len(again) == run_agent.MAX_FOUNTAIN_RETRIES
    assert play.recovered == [("D_Reprieve01", 49)]  # by the room watchdog


def test_he_walks_up_to_persephone_when_she_stands_beyond_the_roads_end(play, monkeypatch):
    """The ending's scene in live143: she stood 690 units on, and he waited."""
    end = styx.ROADS["E_Story01"][-1]
    asked = []

    def start(at):
        play.scene = {**scene("E_Story01", 61, npcs=[{"id": 4, "x": 9532, "y": 15733, "kind": "persephone"}]),
                      "hero": {"x": at[0], "y": at[1], "dead": False},
                      "view": {"x": at[0], "y": at[1], "halfWidth": 1066.5, "halfHeight": 600}}

    def road(points, **_):
        start((end[0] + 9, end[1] + 8))
        return False

    def talk(npc_id, x, y, **_):
        asked.append((npc_id, x, y))
        play.scene = HOUSE
        return True

    monkeypatch.setattr(driver.Macro, "hero_xy", lambda self: (play.scene["hero"]["x"], play.scene["hero"]["y"]))
    start((8000.0, 16188.0))
    play.run(play.scene, walk_road=road, talk_to=talk)
    assert play.names().count("walk_road") == 1  # the road first: straight on there are walls
    assert asked == [(4, 9532, 15733)]


@pytest.mark.parametrize("info", [{"run": {"godMode": False, "heat": 0}}, {}], ids=["new-mod", "old-mod"])
def test_a_win_is_noted_once_and_ends_in_the_house(play, info):
    play.info = info
    story = scene("E_Story01", 61, npcs=[{"id": 4, "x": styx.PERSEPHONE[0], "y": styx.PERSEPHONE[1]}])

    def click(*_):
        play.scene = scene("D_Boss01", 51, [LAST])  # the first Esc did nothing, the click closed it

    def door():
        play.scene = scene("E_Intro", 60)
        return LAST

    def road(points, **_):
        if points is styx.ROADS["E_Intro"]:
            play.scene = story
        else:
            play.scene["npcs"][0]["usePrompt"] = True
        return False

    def talk(*_):
        play.scene = HOUSE
        return True

    play.run(scene("D_Boss01", 51, screens=["RunClear", "TraitTrayScreen"]), click_ui=click, take_door=door,
             walk_road=road, talk_to=talk)
    assert [name for name in play.names() if name not in ("use_interactable", "collect_pickups")] == [
        "close_screen", "click_ui", "take_door", "walk_road", "walk_road", "talk_to"]
    cleared, = [row for row in play.events("milestones") if row["event"] == "run_cleared"]
    assert cleared["seed"] == 0 and cleared["speed"] == 1.0
    assert cleared["hades_defeated"] and not cleared["counts_as_milestone"]  # not seen from the House
    assert (cleared["god_mode"], cleared["heat"]) == ((False, 0) if info else (None, None))
    assert not play.recovered


def test_the_road_is_walked_to_its_end_after_the_budget(play, batch):
    batch.args.max_minutes = 0

    def road(*_a, **_k):
        play.scene = HOUSE
        return False

    play.run(scene("E_Intro", 60), walk_road=road)
    assert play.names().count("walk_road") == 1 and play.scene is HOUSE


def test_a_road_that_leads_nowhere_meets_the_room_watchdog(play):
    play.run(scene("E_Intro", 60))
    assert play.recovered == [("E_Intro", 60)]


@pytest.fixture
def courtyard(play, monkeypatch):
    yard = {**HOUSE, "room": {"house": True, "name": "RoomPreRun"},
            "house": {"map": "RoomPreRun", "exits": [{"kind": "run", "x": 0, "y": 0}]},
            "hero": {"x": 0, "y": 0, "weapon": "SwordWeapon"}, "hud": True}
    for name, value in (("sword_ready", lambda o: True), ("ready_for_action", lambda *a: True),
                        ("aspect_pedestal", lambda *a: False), ("next_unlock", lambda *a: False)):
        monkeypatch.setattr(run_agent, name, value)
    monkeypatch.setattr(run_agent.HouseVisits, "pending", lambda *a: False)
    monkeypatch.setattr(driver.Macro, "walk_with_detours", lambda *a, **k: True)
    return yard


def test_the_pact_menu_at_the_run_door_is_started_as_it_stands(play, courtyard, batch, monkeypatch):
    batch.args.runs = 1

    def pact(*_):
        play.scene = {**courtyard, "screens": ["ShrineUpgrade"]}
        return True

    def start(x, y):
        play.scene = scene("RoomOpening", 1)
        monkeypatch.setattr(run_agent, "running_game_pids", lambda: [])

    play.run(courtyard, interact=pact, click_ui=start)
    assert [row for row in play.did if row[0] == "click_ui"] == [("click_ui", *styx.PACT_START)]
    assert play.names().count("interact") == 1


def test_the_announcement_over_the_first_pact_menu_is_closed_before_any_click(play, courtyard, batch, monkeypatch):
    batch.args.runs = 1
    menu = {**courtyard, "screens": ["ShrineUpgrade"]}

    def pact(*_):
        play.scene = {**menu, "screen": "AnnouncementScreen"}
        return True

    def close(*_):
        play.scene = {**menu, "screen": "InGameUI"}

    def start(x, y):
        play.scene = scene("RoomOpening", 1)
        monkeypatch.setattr(run_agent, "running_game_pids", lambda: [])

    play.run(courtyard, interact=pact, close_screen=close, click_ui=start)
    assert [name for name in play.names() if name in ("close_screen", "click_ui")] == ["close_screen", "click_ui"]


def test_a_pact_menu_that_stays_is_closed(play, courtyard, batch, monkeypatch):
    batch.args.runs = 1

    def pact(*_):
        play.scene = {**courtyard, "screens": ["ShrineUpgrade"]}
        return True

    def close(*_):
        monkeypatch.setattr(run_agent, "running_game_pids", lambda: [])

    play.run(courtyard, interact=pact, close_screen=close)
    assert play.names().count("click_ui") == run_agent.PACT_START_CLICKS
    assert play.names().count("close_screen") == 1 and play.names().count("interact") == 1


def test_pact_clicks_that_were_not_sent_are_not_counted_but_openings_are(play, courtyard, batch):
    """The menu closes under the cursor each time."""
    batch.args.runs = 1

    def pact(*_):
        play.scene = {**courtyard, "screens": ["ShrineUpgrade"]}
        return True

    def start(*_):
        play.scene = courtyard
        return False

    play.run(courtyard, interact=pact, click_ui=start)
    assert play.names().count("interact") == run_agent.PACT_START_CLICKS


def test_the_last_permitted_pact_opening_still_gets_its_clicks(play, courtyard, batch, monkeypatch):
    """The menu closes under the cursor each time, until the last opening."""
    batch.args.runs = 1

    def pact(*_):
        play.scene = {**courtyard, "screens": ["ShrineUpgrade"]}
        return True

    def start(*_):
        if play.names().count("interact") < run_agent.PACT_START_CLICKS:
            play.scene = courtyard
            return False
        if play.names().count("click_ui") < run_agent.PACT_START_CLICKS + 2:
            return True  # sent, but the game did not take it
        play.scene = scene("RoomOpening", 1)
        monkeypatch.setattr(run_agent, "running_game_pids", lambda: [])

    play.run(courtyard, interact=pact, click_ui=start)
    assert play.scene["room"]["name"] == "RoomOpening"
    assert play.names().count("interact") == run_agent.PACT_START_CLICKS


def test_only_pact_clicks_that_were_sent_use_up_the_budget(play, courtyard, batch, monkeypatch):
    """One opening; the frame comes late for more clicks than the budget has."""
    batch.args.runs = 1

    def pact(*_):
        play.scene = {**courtyard, "screens": ["ShrineUpgrade"]}
        return True

    def start(*_):
        if play.names().count("click_ui") <= run_agent.PACT_START_CLICKS:
            return False
        play.scene = scene("RoomOpening", 1)
        monkeypatch.setattr(run_agent, "running_game_pids", lambda: [])

    play.run(courtyard, interact=pact, click_ui=start)
    assert play.names().count("click_ui") == run_agent.PACT_START_CLICKS + 1
    assert "close_screen" not in play.names()


def test_the_run_clear_click_goes_out_only_while_the_screen_is_there(play, monkeypatch):
    held = []

    def click(_self, x, y, *, ready):
        held.append((ready({"screens": ["RunClear"]}), ready({"screens": []}), ready({})))
        play.scene = HOUSE
        return True

    monkeypatch.setattr(driver.Macro, "click_ui", click)
    play.run(scene("D_Boss01", 51, screens=["RunClear"]))
    assert held == [(True, False, False)]


def test_the_run_clear_clicks_do_not_all_go_to_one_place(play, monkeypatch):
    """live125: another app's window lay over half of the button."""
    places = []

    def click(_self, x, y, *, ready):
        places.append((x, y))
        if len(places) == 5:
            play.scene = HOUSE
        return True

    monkeypatch.setattr(driver.Macro, "click_ui", click)
    play.run(scene("D_Boss01", 51, screens=["RunClear", "TraitTrayScreen"]))
    assert places == [*styx.RUN_CLEAR_CLICKS, styx.RUN_CLEAR_CLICKS[0]]
    assert len(set(places)) == 4 and places[3] == styx.RUN_CLEAR_CLOSE


def test_a_pact_menu_that_reopens_gets_no_new_clicks(play, courtyard, batch):
    """It closes by itself after two clicks, again and again."""
    batch.args.runs = 1

    def pact(*_):
        play.scene = {**courtyard, "screens": ["ShrineUpgrade"]}
        return True

    def start(*_):
        if play.names().count("click_ui") % 2 == 0:
            play.scene = courtyard

    play.run(courtyard, interact=pact, click_ui=start)
    assert play.names().count("click_ui") == run_agent.PACT_START_CLICKS


# -- nothing holds or stops the session ------------------------------------------
def test_a_talk_that_opens_for_ever_meets_the_visit_limit(play, batch):
    """Each opening is a change on the screen, which restarts the stall watchdog."""
    talk = {**scene("E_Story01", 61), "npcs": [{"id": 4, "x": 100, "y": 0, "usePrompt": True, "kind": "persephone"}]}

    def open_(*_):
        play.scene = {**talk, "screens": ["Dialog"]}
        return True

    def close(*_):
        play.scene = talk

    play.run(talk, talk_to=open_, click_ui=close)
    assert play.recovered == [("E_Story01", 61)] and play.anywhere == [True]
    assert batch.clock.now < run_agent.STYX_VISIT_S + 60
    assert [row["reason"] for row in play.events("stalls") if row["event"] == "styx_give_up"] == ["visit_limit"]


def test_a_boon_menu_without_a_card_costs_the_escape(play):
    menu = {"subject": "ZeusUpgrade", "options": []}
    play.run(scene("D_Combat01", 44, boonMenu=menu))
    assert play.recovered == [("D_Combat01", 44)] and play.anywhere == [True]


def test_a_shop_that_never_closes_ends_the_session_without_more_tries(play):
    """Nothing gets past an open shop, so Give Up is not even tried, and once is enough."""
    play.run(scene("D_Hub", 40, screens=["Store"]))
    assert not play.recovered
    row, = play.events("stalls")[-1:]
    assert row["outcome"] == "failed" and "stays open" in row["error"]


def test_a_shop_is_closed_before_the_escape_is_given_up(play, batch, monkeypatch):
    def closed(self):
        play.scene = scene("D_Hub", 40)
        return True

    monkeypatch.setattr(driver.Macro, "close_blocking_screens", closed)
    play.run(scene("D_Hub", 40, screens=["Store"]))
    assert play.recovered == [("D_Hub", 40)]


@pytest.mark.parametrize(("room", "fights", "recovered"), [("D_Boss01", run_agent.MAX_STYX_TRUNCATIONS, 1),
                                                           ("C_Boss01", 2, 0)])
def test_truncated_fights_cost_the_escape_in_the_temple_only(play, batch, monkeypatch, room, fights, recovered):
    fight = scene(room, 51)
    fight["room"]["combat"] = True
    seen = []

    class Env:
        metrics_message = message(name=room)

        def __init__(self, *_a, **_k):
            pass

        def metrics_enemy_progress(self):
            return None

        def reset(self, seed):
            return None, {"raw_obs": fight}

    def episode(env, obs, info, after_step):
        seen.append(1)
        batch.clock.sleep(1)
        return {"raw_obs": fight, "outcome": "step_limit"}, 0.0, 1

    monkeypatch.setattr(run_agent, "HadesCombatEnv", Env)
    original = run_agent._loop

    def loop(a, bridge, recorder, _cfg, _fn, *rest, **kwargs):
        recorder.start_episode = lambda n: None
        recorder.end_episode = lambda row: None
        return original(a, bridge, recorder, _cfg, episode, *rest, **kwargs)

    monkeypatch.setattr(run_agent, "_loop", loop)
    play.run(fight)
    assert len(seen) == fights and len(play.recovered) == recovered


def test_a_give_up_that_did_not_work_is_tried_again_three_times_at_most(play):
    error = f"Give Up was not visible in the pause menu; {RESUMED} (quit_game can finish)"
    play.errors = [error] * 9
    play.run(scene("D_Hub", 40, [wing(1)]))
    assert len(play.recovered) == run_agent.MAX_STALL_GIVE_UPS


def test_a_give_up_that_leaves_an_unknown_screen_stops(play):
    play.errors = ["Play was not visible; could not reach a quit-ready screen after the title step"] * 9
    play.run(scene("D_Hub", 40, [wing(1)]))
    assert len(play.recovered) == 1


def test_the_run_clear_screen_is_closed_after_the_budget_too(play, batch):
    batch.args.max_minutes = 0
    boss = scene("D_Boss01", 51, [wing(9)])

    def close(*_):
        play.scene = boss

    def door():
        play.scene = HOUSE
        return wing(9)

    play.run({**boss, "screens": ["RunClear"]}, close_screen=close, take_door=door)
    assert play.names().count("close_screen") == 1 and play.names().count("take_door") == 1
    assert play.scene is HOUSE


def test_a_peaceful_way_out_is_no_win_and_hades_is_talked_to(play):
    hades = {"id": 8, "x": 100, "y": 0, "usePrompt": True}
    boss = scene("D_Boss01", 51, [wing(9, lit=False)], npcs=[hades])
    boss["room"]["exitsUnlocked"] = False

    def talk(*_):
        play.scene = scene("D_Boss01", 51, [wing(9)])
        return True

    def door():
        play.scene = scene("E_Intro", 60)
        return wing(9)

    def road(*_a, **_k):
        play.scene = HOUSE
        return False

    play.run(boss, talk_to=talk, take_door=door, walk_road=road)
    row, = [row for row in play.events("milestones")]
    assert row["event"] == "run_ended_peacefully" and not row["counts_as_milestone"]


def test_a_peaceful_hades_out_of_the_picture_is_looked_for(play, batch, monkeypatch):
    boss = scene("D_Boss01", 51, [wing(9, lit=False)])
    boss["room"]["exitsUnlocked"] = False
    sought = []

    def seek(self, x, y, timeout=20.0):
        sought.append((batch.clock.now, x, y))
        play.scene = HOUSE

    monkeypatch.setattr(driver.Macro, "seek_conversation", seek)
    play.run(boss)
    (at, x, y), = sought
    assert run_agent.PEACE_WAIT_S < at < run_agent.PEACE_WAIT_S + 5 and (x, y) == (9000.0, 0.0)


@pytest.mark.parametrize("talk_seen", [True, False])
def test_the_boat_home_is_waited_out(play, batch, monkeypatch, talk_seen):
    """Return01 to Return06: rowing with the credits, longer than a room may stall.

    Her talk goes on in Return01. If its backdrop never shows, he still clicks there."""
    rooms = iter([scene(f"Return{i:02d}", 61 + i, hud=False) for i in range(2, 7)] + [None])
    since = [None]

    def pids():
        since[0] = batch.clock.now if since[0] is None else since[0]
        if batch.clock.now - since[0] > run_agent.ROOM_STALL_S + 5:
            play.scene, since[0] = next(rooms), None
        return [1] if play.scene else []

    monkeypatch.setattr(run_agent, "running_game_pids", pids)
    clicked = []
    talk, rowing = scene("Return01", 62, hud=False, screens=["Dialog"]), scene("Return01", 62, hud=False)

    def click(x, y):
        clicked.append(play.scene["room"]["name"])
        if play.scene is talk:
            play.scene = rowing

    play.run(talk if talk_seen else rowing, click_ui=click)
    assert not play.recovered
    assert batch.visits == [f"Return{i:02d}" for i in range(1, 7)]
    assert set(play.names()) == {"click_ui"} and set(clicked) == {"Return01"}
    assert len(clicked) == 1 if talk_seen else 100 < len(clicked) < 130


def test_without_a_reunion_he_goes_on_to_the_bedroom(play, batch, monkeypatch):
    """Handoff 389: a Hall in which no dialogue opens must not end the session."""
    batch.args.runs, batch.args.rooms = 5, 5
    hall = {**HOUSE, "room": {"name": "DeathArea", "house": True, "combat": False}, "hud": True,
            "house": {"map": "DeathArea", "exits": [
                {"id": 70, "kind": "room", "to": "DeathAreaBedroom", "x": 0, "y": 0, "usePrompt": False}]}}
    since, pressed = [], []

    def pids():
        if play.scene["room"]["name"] == "Return06" and batch.clock.now > 5:
            play.scene = hall
            since.append(batch.clock.now)
        return [] if pressed else [1]

    monkeypatch.setattr(run_agent, "running_game_pids", pids)
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *a: {"status": "none"})

    def unexpected_company(*args, **kwargs):
        pytest.fail("company must not start during the ending")

    monkeypatch.setattr(run_agent.HallCompany, "visit", unexpected_company)
    monkeypatch.setattr(run_agent, "gift_nectar", lambda *a, **k: {"status": "no_eligible_target"})
    monkeypatch.setattr(run_agent, "wait_for_exit", lambda *a: False)
    monkeypatch.setattr(driver.Macro, "walk_with_detours", lambda *a, **k: True)
    play.run(scene("Return06", 67, hud=False), interact=lambda: pressed.append(batch.clock.now))
    assert run_agent.REUNION_WAIT_S < pressed[0] - since[0] < run_agent.REUNION_WAIT_S + 15
    assert not play.recovered


@pytest.mark.parametrize(("name", "limit"), [("Return03", run_agent.BOAT_ROOM_S),
                                             ("E_Story01", run_agent.ROOM_STALL_S)])
def test_a_stalled_presentation_meets_its_own_room_limit(play, batch, name, limit):
    play.run(scene(name, 63, hud=False))
    assert play.recovered == [(name, 63)]
    assert limit < batch.clock.now < limit + 5
    assert not styx.on_boat("Return07")


@pytest.mark.parametrize("runs", [0, 1])
def test_boat_dialogue_reunion_and_portrait_lead_back_to_the_hall(play, courtyard, batch, monkeypatch, runs):
    batch.args.runs = runs
    batch.args.rooms = 5
    bedroom = "DeathAreaBedroomHades"
    def house(name, to=None, **obs):
        return {**HOUSE, "room": {"name": name, "house": True, "combat": False}, "hud": True,
                "house": {"map": name, "exits": [] if to is None else [
                    {"id": 70, "kind": "room", "to": to, "x": 0, "y": 0, "usePrompt": False}]}, **obs}

    hall = house("DeathArea", "DeathAreaBedroom")
    portrait = house(bedroom, "DeathArea", hud=False, screens=["Dialog"])
    portrait["house"]["portraitDisplay"] = True
    last_line = house(bedroom, "DeathArea", hud=False, screens=["Dialog"])
    return_rooms = [scene("Return01", 62, hud=False, screens=["Dialog"]),
                    scene("Return02", 63, hud=False), scene("Return06", 67, hud=False, screens=["Dialog"])]
    boss = scene("D_Boss01", 51, [wing(9, lit=False)], hud=False, screens=["Dialog"])
    open_exit = scene("D_Boss01", 51, [wing(9)])
    garden = scene("E_Story01", 61, hud=False, screens=["Dialog"])
    started = []
    at = 0.0
    clicks = 0

    def show(obs):
        nonlocal at
        play.scene, at = obs, batch.clock.now

    def pids():
        elapsed = batch.clock.now - at
        if play.scene is return_rooms[1] and elapsed >= 40:
            show(return_rooms[2])
        elif play.scene is hall and elapsed >= 2:
            show({**hall, "screens": ["Dialog"], "hud": False})
        elif play.scene is portrait and elapsed >= 39:
            show(last_line)
        return [] if play.scene["room"]["name"] == "RoomOpening" else [1]

    def click(x, y):
        nonlocal clicks
        assert (x, y) == (1150, 850)
        if play.scene is boss:
            show(open_exit)
        elif play.scene is garden:
            show(return_rooms[0])
        elif play.scene is return_rooms[0]:
            show(return_rooms[1])
        elif play.scene is return_rooms[2]:
            show(hall)
        elif play.scene is last_line:
            show(house(bedroom, "DeathArea", hud=False))
        else:
            assert play.scene["house"]["map"] == "DeathArea"
            clicks += 1
            if clicks == 28:
                show(portrait)

    def exit_room():
        name = play.scene["house"]["map"]
        started.append(name)
        if name == bedroom:
            assert batch.clock.now - at >= 7.5  # the hidden HUD during the banner
            show({**hall})
        elif name == "DeathArea":
            show(house("DeathAreaBedroom", "RoomPreRun"))
        elif name == "DeathAreaBedroom":
            show(courtyard)
        else:
            show(scene("RoomOpening", 1))

    def door():
        show(scene("E_Intro", 60))
        return wing(9)

    def road(*_a, **_k):
        show(garden)
        return False

    monkeypatch.setattr(run_agent, "running_game_pids", pids)
    monkeypatch.setattr(run_agent, "look_at_portrait", lambda *_: pytest.fail("the bedroom exit is already open"))
    monkeypatch.setattr(run_agent, "ready_for_action",
                        lambda obs, without_hud: obs.get("hud") or without_hud)
    monkeypatch.setattr(driver.Macro, "wake_hud", lambda *_: None)
    play.run(boss, click_ui=click, take_door=door, walk_road=road, interact=exit_room)
    if runs:
        assert started == [bedroom, "DeathArea", "DeathAreaBedroom", "RoomPreRun"]
        assert play.scene["room"]["name"] == "RoomOpening"
    else:
        assert started == [bedroom]
        assert play.scene["room"]["name"] == "DeathArea"
    assert clicks == 28 and not play.recovered
    (clear,) = play.events("milestones")
    assert clear["event"] == "run_ended_peacefully"
    assert not clear["hades_defeated"] and not clear["counts_as_milestone"]


def test_the_later_win_waits_for_the_narrated_death_after_its_door(play, batch, monkeypatch):
    batch.args.rooms = 1
    boss = scene("D_Boss01", 51, [wing(9)], hud=True)
    pressed = []

    def close():
        play.scene = boss

    def door():
        pressed.append(batch.clock.now)
        play.scene = {**boss, "hud": False}
        return wing(9)

    read = ScriptedBridge.policy_obs

    def obs(bridge):
        if pressed and batch.clock.now - pressed[0] >= 33:
            play.scene = HOUSE
        return read(bridge)

    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [1])
    monkeypatch.setattr(ScriptedBridge, "policy_obs", obs)
    play.run({**boss, "screens": ["RunClear", "TraitTrayScreen"]}, close_screen=close, take_door=door)
    assert len(pressed) == 1 and play.scene is HOUSE and not play.recovered
    (clear,) = play.events("milestones")
    assert clear["event"] == "run_cleared" and clear["hades_defeated"]


def test_a_real_clear_after_the_boat_is_still_a_milestone():
    temple = styx.StyxRun()
    temple.observe(scene("D_Boss01", 51, screens=["Dialog"]))
    temple.observe(scene("Return01", 62, hud=False))
    assert not temple.defeated
    temple.cleared = True
    temple.observe(HOUSE)
    temple.fair.note(AT_HOME)
    post_ending_intro = scene("D_Boss01", 51, screens=["Dialog"])
    temple.observe(post_ending_intro)
    assert not temple.defeated and not temple.cleared
    temple.observe(scene("D_Boss01", 51, screens=["RunClear", "TraitTrayScreen"]))
    end = replace(message(**FAIR), frame=2)
    temple.fair.note(end)
    assert temple.fair.record(end, temple.defeated)["counts_as_milestone"]


def test_badly_hurt_he_does_one_heart_wing_before_cerberus(play):
    hurt = {"x": 0, "y": 0, "hp": 30, "maxHp": 100}
    hub = lambda depth, doors: {**scene("D_Hub", depth, doors), "hero": hurt}
    wings = [wing(1, "Boon"), wing(2, styx.HEART), wing(3, styx.HEART)]
    path = iter([hub(50, wings), {**scene("D_Combat01", 54, [wing(9)])}, hub(55, [wings[0], wings[2]]), HOUSE])
    wanted = []

    def door():
        wanted.append(play.macro_door())
        play.scene = next(path)
        return wing(1)

    def hand_over():
        play.scene = hub(55, [LAST])
        return True

    play.run(scene("D_Reprieve01", 49, [wing(9)]), take_door=door, feed_cerberus=hand_over)
    assert wanted == [None, 2, None, None]  # out of the sack room, the Heart, back, the last door
    assert play.names().count("feed_cerberus") == 1


def test_a_failed_walk_to_the_heart_is_made_again_three_times_at_most(play):
    hurt = {"x": 0, "y": 0, "hp": 30, "maxHp": 100}
    hub = {**scene("D_Hub", 50, [wing(1, "Boon"), wing(2, styx.HEART)]), "hero": hurt}
    wanted = []

    def door():
        wanted.append(play.macro_door())
        if wanted[-1] is None and len(wanted) > 1:
            play.scene = HOUSE
            return wing(1)
        if len(wanted) == 1:
            play.scene = hub
            return wing(9)
        return None

    play.run(scene("D_Reprieve01", 49, [wing(9)]), take_door=door)
    assert wanted == [None, 2, 2, 2, None]
    assert not play.recovered  # these walks do not use up the room's door budget


def test_a_hades_out_of_the_picture_from_an_old_mod_is_not_steered_to(play, batch, monkeypatch):
    boss = scene("D_Boss01", 51, [wing(9, lit=False)], view={"x": 0, "y": 0, "halfWidth": 1280, "halfHeight": 720},
                 npcs=[{"id": 4, "x": 3000, "y": 0}])
    boss["room"]["exitsUnlocked"] = False

    def seek(self, x, y, timeout=20.0):
        play.scene = HOUSE

    monkeypatch.setattr(driver.Macro, "seek_conversation", seek)
    play.run(boss)
    assert "talk_to" not in play.names()


# -- the mod -------------------------------------------------------------------
def test_mod_tells_three_characters_by_their_looks_and_logs_the_rules_of_the_run(lua):
    lua.execute("""
    CurrentRun.CurrentRoom.Name = "D_Hub"
    locs[CurrentRun.Hero.ObjectId] = { X = 5000, Y = 4900 }
    for id, name in pairs({ [71] = "NPC_Cerberus_Field_01", [72] = "NPC_Sisyphus_01", [73] = "NPC_Charon_01",
                            [74] = "NPC_Persephone_01" }) do
      locs[id] = { X = 5000 + id, Y = 4950 }
      ActiveEnemies[id] = { Name = name, Groups = { "NPCs" } }
    end
    function Contains(t, wanted) for _, v in ipairs(t) do if v == wanted then return true end end return false end
    function GetGenusName(unit) return unit.Name end
    function IsAlive(a) return true end
    function GetTotalSpentShrinePoints() return 3 end
    ConfigOptionCache = { EasyMode = true }; CurrentRun.EasyModeLevel = 4
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert [(row.id, row.kind) for row in obs.npcs.values()] == [
        (71, "cerberus"), (72, None), (73, "charon"), (74, "persephone")]
    assert dict(info.run) == {"heat": 3, "godMode": True, "godModeRaw": "true", "godModeLevel": 4}
    assert obs.run is None  # hidden from the policy
    lua.execute("ConfigOptionCache = { EasyMode = false }; CurrentRun.EasyModeLevel = nil; GetTotalSpentShrinePoints = function() return 0 end")
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert dict(info.run) == {"heat": 0, "godMode": False, "godModeRaw": "false"}
    lua.execute("ConfigOptionCache = {}; GetTotalSpentShrinePoints = nil")
    assert dict(lua.eval("AgentBridge.Snapshot()")[1].run) == {"godModeRaw": "nil"}  # absent is not off
    lua.execute("ConfigOptionCache = nil")
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert dict(info.run) == {"godModeRaw": "nil"}  # unknown, which never counts as a milestone


@pytest.mark.parametrize("room", ["D_Hub", "E_Story01", "A_Story01", "B_Story01", "C_Combat05",
                                 "CharonFight01", "RoomChallenge01", "RoomSecret01"])
def test_mod_leaves_out_characters_beyond_the_picture(lua, room):
    lua.execute(f"""
    CurrentRun.CurrentRoom.Name = "{room}"
    locs[71] = {{ X = 9000, Y = 9000 }}
    ActiveEnemies[71] = {{ Name = "NPC_Cerberus_Field_01", Groups = {{ "NPCs" }} }}
    function Contains(t, wanted) for _, v in ipairs(t) do if v == wanted then return true end end return false end
    function GetGenusName(unit) return unit.Name end
    function IsAlive(a) return true end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.npcs is None
