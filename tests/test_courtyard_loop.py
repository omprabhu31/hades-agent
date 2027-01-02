"""The runner in the courtyard: weapon unlocks, the way back to the sword, and the escape press."""
from contextlib import nullcontext
import json
from types import SimpleNamespace

import pytest

from agent.macro.weapons import RAIL, SWORD, WEAPON_COSTS
from scripts import run_agent
from test_interruption_pause import SpeedBridge, rig  # noqa: F401


class Courtyard(SpeedBridge):
    @property
    def latest_obs(self):  # always fresh by the runner's clock
        return SimpleNamespace(frame=1, data={}, t=run_agent.time.monotonic())

    def __init__(self, weapon=SWORD, keys=0, kits=True, locked=True):
        super().__init__()
        self.weapon, self.keys, self.kits, self.locked = weapon, keys, kits, locked
        self.log = []
        self.left = False
        self.reroll_presses = 6

    def policy_obs(self):
        if self.left:
            return {"room": {"name": "RoomOpening", "depth": 1}, "hero": {"weapon": self.weapon}}
        house = {"map": "RoomPreRun", "keys": self.keys,
                 "exits": [{"id": 9, "kind": "run", "x": 900, "y": 0}]}
        if self.kits:
            house["weaponKits"] = [{"id": 1, "weapon": SWORD, "locked": False, "x": 0, "y": 0}] + [
                {"id": i, "weapon": name, "locked": self.locked, "cost": cost, "x": i, "y": 0}
                for i, (name, cost) in enumerate(WEAPON_COSTS, start=2)]
        return {"room": {"name": "RoomPreRun", "house": True, "combat": False}, "hud": True,
                "hero": {"weapon": self.weapon}, "house": house, "screens": [], "screen": "InGameUI"}


@pytest.fixture
def play(rig, monkeypatch, tmp_path):
    def run(game, *, restore=None, on_cut=None, weapon=None, choose=None):
        def press():
            if getattr(game, "map", "RoomPreRun") != "RoomPreRun":
                return  # a shut door
            game.log.append(("press", game.weapon))
            game.left = True

        def unlock(macro, bridge):
            game.log.append("unlock")
            game.weapon = "BowWeapon"
            return {"status": "unlocked"}

        def restore_sword(macro, bridge):
            game.log.append("restore")
            restore(game)
            return {}

        def restore_weapon(macro, bridge, name):
            game.log.append(("choose", name))
            choose(game)
            return {}

        backend = rig.backend
        backend.retarget = lambda wid: None
        monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
        monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
        monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
        monkeypatch.setattr(run_agent, "running_game_pids", lambda: [] if game.left else [1])
        monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
        monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: None)
        monkeypatch.setattr(run_agent, "equip_keepsake", lambda *a: {"status": "already_equipped", "owned": []})
        monkeypatch.setattr(run_agent, "gift_nectar", lambda *a, **k: {"status": "no_eligible_target"})
        monkeypatch.setattr(run_agent, "unlock_weapon", unlock)
        monkeypatch.setattr(run_agent, "restore_sword", restore_sword)
        monkeypatch.setattr(run_agent, "restore_weapon", restore_weapon)
        monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
            _input_stop=lambda deadline: nullcontext(deadline), walk_to=lambda *a, **k: False,
            new_visit=lambda: None, reset_boon_rerolls=lambda: setattr(game, "reroll_presses", 0), fishing_until=0.0, pause_shop_budget=lambda _: None, hero_xy=lambda: (0, 0),
            walk_with_detours=lambda *a, **k: game.log.append("exit walk") or True, interact=press,
            click_ui=getattr(game, "click_ui", None)))
        rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None,
                              start_visit=lambda _: None, end_visit=lambda: None,
                              cut_clip=lambda: on_cut(game) if on_cut else None)
        vars(rig.args).update(max_minutes=10, max_episodes=0, rooms=1, runs=1, seed=0)
        if weapon is not None:
            rig.args.weapon = weapon
        assert run_agent._loop(rig.args, game, rec, None, None, None) == 0
        rows = [json.loads(line) for line in (tmp_path / "house.jsonl").read_text().splitlines()]
        return game.log, rows
    return run


@pytest.mark.parametrize("game", [Courtyard(kits=False), Courtyard(keys=0), Courtyard(keys=253, locked=False),
                                  Courtyard(keys=None)], ids=["old mod", "no keys", "all owned", "keys unseen"])
def test_with_nothing_to_buy_he_walks_straight_out(play, game):
    assert play(game)[0] == ["exit walk", ("press", SWORD)]
    assert game.reroll_presses == 0


def test_one_unlock_a_visit_and_never_out_with_the_new_weapon(play):
    def third_time(game):
        if game.log.count("restore") == 3:
            game.weapon = SWORD
    log, rows = play(Courtyard(keys=24), restore=third_time)
    assert log == ["unlock", "restore", "restore", "restore", "exit walk", ("press", SWORD)]
    assert rows[-1]["escape_press"] == {"weapon": SWORD}


def test_he_stops_without_an_escape_when_the_sword_never_comes_back(play, rig):
    log, rows = play(Courtyard(weapon="BowWeapon"), restore=lambda game: None)
    assert set(log) == {"restore"} and len(log) > 30
    assert run_agent.SWORD_RECOVERY_S < rig.clock.now < run_agent.SWORD_RECOVERY_S + 10
    assert rows[-1]["weapons"] == {"status": "escape_blocked", "weapon_seen": "BowWeapon"}


def test_the_weapon_is_checked_again_after_the_clip_is_cut(play):
    def swap(game):
        if "restore" not in game.log:
            game.weapon = "BowWeapon"

    def back(game):
        game.weapon = SWORD
    log, _ = play(Courtyard(), restore=back, on_cut=swap)
    assert log == ["exit walk", "restore", "exit walk", ("press", SWORD)]


def take(name):
    return lambda game: setattr(game, "weapon", name)


def test_the_chosen_weapon_is_taken_before_the_escape(play):
    log, rows = play(Courtyard(locked=False), weapon=RAIL, choose=take(RAIL))
    assert log == [("choose", RAIL), "exit walk", ("press", RAIL)]
    assert rows[-1]["escape_press"] == {"weapon": RAIL}


def test_the_chosen_weapon_still_in_hand_after_a_death_needs_nothing(play):
    assert play(Courtyard(weapon=RAIL, locked=False), weapon=RAIL)[0] == ["exit walk", ("press", RAIL)]


@pytest.mark.parametrize("chosen", [None, SWORD])
def test_without_the_choice_the_rail_in_hand_goes_back_for_the_sword(play, chosen):
    log, _ = play(Courtyard(weapon=RAIL, locked=False), weapon=chosen, restore=take(SWORD))
    assert log == ["restore", "exit walk", ("press", SWORD)]


def test_a_locked_pedestal_falls_back_to_the_sword_at_once(play):
    log, rows = play(Courtyard(weapon="BowWeapon"), weapon=RAIL, restore=take(SWORD))
    assert log == ["restore", "exit walk", ("press", SWORD)]
    fallback = [row["weapons"] for row in rows if row.get("weapons", {}).get("status") == "sword_fallback"]
    assert fallback == [{"status": "sword_fallback", "weapon": RAIL, "reason": "pedestal locked or absent",
                         "weapon_seen": "BowWeapon"}]


def test_a_weapon_that_never_comes_falls_back_to_the_sword_in_time(play, rig):
    log, rows = play(Courtyard(locked=False), weapon=RAIL, choose=lambda game: None)
    assert set(log[:-2]) == {("choose", RAIL)} and len(log) > 10
    assert log[-2:] == ["exit walk", ("press", SWORD)]
    assert run_agent.WEAPON_CHOICE_S < rig.clock.now < run_agent.WEAPON_CHOICE_S + 10
    assert any(row.get("weapons", {}).get("reason") == "not confirmed in hand" for row in rows)


def test_the_chosen_weapon_is_checked_again_after_the_clip_is_cut(play):
    def swap(game):
        if ("choose", RAIL) not in game.log:
            game.weapon = SWORD
    log, _ = play(Courtyard(weapon=RAIL, locked=False), weapon=RAIL, choose=take(RAIL), on_cut=swap)
    assert log == ["exit walk", ("choose", RAIL), "exit walk", ("press", RAIL)]


@pytest.mark.parametrize("chosen, bought", [(SWORD, True), (RAIL, False)])
def test_sword_ranks_are_bought_only_with_the_sword_chosen(play, monkeypatch, chosen, bought):
    calls = []
    monkeypatch.setattr(run_agent, "aspect_pedestal", lambda obs, rank: {"id": 1} if not calls else None)
    monkeypatch.setattr(run_agent, "buy_sword_ranks", lambda *a: calls.append(1) or {"rank": 5})
    play(Courtyard(weapon=chosen, locked=False), weapon=chosen)
    assert bool(calls) is bought


def test_the_flag_takes_only_known_weapons_and_reaches_the_policy(monkeypatch):
    seen = {}

    class Configured(Exception):
        pass

    def config(**fields):
        seen.update(fields)
        raise Configured

    monkeypatch.setattr(run_agent, "LogTailBridge", lambda: SimpleNamespace(policy_obs=lambda: {}, wake=lambda: None))
    monkeypatch.setattr(run_agent, "HeuristicConfig", config)
    with pytest.raises(Configured):
        run_agent.main(["--weapon", RAIL])
    assert seen.pop("weapon") == RAIL
    seen.clear()
    with pytest.raises(Configured):
        run_agent.main([])
    assert "weapon" not in seen  # the field's default is the sword
    with pytest.raises(SystemExit):
        run_agent.main(["--weapon", "Rail"])


@pytest.mark.parametrize("portrait_seen, rounds", [(True, 1), (False, 2)])
def test_a_shut_bedroom_door_sends_him_to_the_portrait_and_back(play, monkeypatch, portrait_seen, rounds):
    game = Courtyard()
    game.map, game.open, seen = "DeathArea", False, []
    yard = game.policy_obs

    def policy_obs():
        obs = yard()
        if not game.left and game.map != "RoomPreRun":
            to = {"DeathArea": "DeathAreaBedroom", "DeathAreaBedroom": "RoomPreRun"}.get(game.map, "DeathArea")
            obs["house"] = {"map": game.map, "exits": [{"id": 1, "kind": "room", "to": to, "x": 0, "y": 0}]}
            obs["room"]["name"] = game.map
        return obs

    def enter(macro, bridge):
        seen.append("enter")
        game.map = "DeathAreaBedroomHades"
        return {"status": "left"}

    def look(macro, bridge):
        seen.append("look")
        game.open = portrait_seen or seen.count("enter") == 2
        return {"status": "looked" if portrait_seen else "no_dialogue"}

    def door(macro, bridge, name):
        """The press at a House door: the Hall's opens only after the portrait."""
        if name == "DeathArea" and not game.open:
            seen.append("shut")
            return False
        game.map = {"DeathArea": "DeathAreaBedroom", "DeathAreaBedroom": "RoomPreRun"}.get(name, "DeathArea")
        return True

    game.policy_obs = policy_obs
    monkeypatch.setattr(run_agent, "enter_hades_bedroom", enter)
    monkeypatch.setattr(run_agent, "look_at_portrait", look)
    monkeypatch.setattr(run_agent, "wait_for_exit", door)
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *a: {"status": "none"})
    monkeypatch.setattr(run_agent, "spend_darkness", lambda *a, **k: [])
    log, rows = play(game)
    # The first door attempt discovers the errand; the return visits skip company.
    assert [row["visit"] for row in rows if "talk" in row] == [1]
    # The door itself is tried before every errand, and the count spans both rooms.
    looks = ["look"] if portrait_seen else ["look", "look"]
    assert seen == ["shut", "enter", *looks] * rounds
    assert log[-1] == ("press", SWORD)


def test_a_door_that_never_opens_gets_two_errands_and_then_the_watchdog(play, monkeypatch, tmp_path):
    game = Courtyard()
    game.map, seen = "DeathArea", []
    yard = game.policy_obs

    def policy_obs():
        obs = yard()
        if not game.left:
            obs["house"] = {"map": "DeathArea",
                            "exits": [{"id": 1, "kind": "room", "to": "DeathAreaBedroom", "x": 0, "y": 0}]}
            obs["room"]["name"] = "DeathArea"
        return obs

    def shut(macro, bridge, name):
        run_agent.time.sleep(15)
        return False

    game.policy_obs = policy_obs
    monkeypatch.setattr(run_agent, "enter_hades_bedroom", lambda *a: seen.append("enter") or {"status": "door_shut"})
    monkeypatch.setattr(run_agent, "wait_for_exit", shut)
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *a: {"status": "none"})
    play(game)
    assert seen == ["enter", "enter"]
    assert '"event": "stall"' in (tmp_path / "stalls.jsonl").read_text()


def test_a_choice_in_the_hall_without_reported_buttons_does_not_end_the_session(play, monkeypatch, rig):
    game = Courtyard()
    game.map, game.dialogue, clicks = "DeathArea", False, []
    yard = game.policy_obs

    def policy_obs():
        obs = yard()
        if not game.left and game.map == "DeathArea":
            obs["house"] = {"map": "DeathArea", "exits": []}
            obs["room"]["name"] = "DeathArea"
            if game.dialogue:
                obs.update(screens=["Dialog"], houseDialogueChoosing=True)
        return obs

    def visit(self, macro, bridge, visits, *, record, **_):
        visits.record("company", True)
        game.dialogue = True
        record(gift={"status": "no_eligible_target"})
        record(talk={"status": "dialogue_open"})

    def click_ui(x, y, *, ready=None):
        if ready is not None and not ready(game.policy_obs()):
            return False
        clicks.append((x, y))
        if (x, y) != (1150, 850):  # only a choice closes it
            game.dialogue, game.map = False, "RoomPreRun"
        return True

    game.policy_obs, game.click_ui = policy_obs, click_ui
    monkeypatch.setattr(run_agent.HallCompany, "visit", visit)
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *a: {"status": "none"})
    log, _ = play(game)
    assert log[-1] == ("press", SWORD) and clicks[-1] != (1150, 850)
    assert rig.clock.now < 60  # long before the watchdog


def test_a_long_round_in_the_hall_is_no_stall(play, monkeypatch, rig, tmp_path):
    """Its own limits come to 165 s, on top of the contractor and the chef (handoff 427)."""
    game = Courtyard()
    game.map = "DeathArea"
    yard = game.policy_obs

    def policy_obs():
        obs = yard()
        if not game.left and game.map == "DeathArea":
            obs["house"] = {"map": "DeathArea", "exits": [
                {"id": 70, "kind": "room", "to": "DeathAreaBedroom", "x": 0, "y": 0, "usePrompt": False}]}
            obs["room"]["name"] = "DeathArea"
        return obs

    def visit(self, macro, bridge, visits, *, record, **_):
        visits.record("company", True)
        run_agent.time.sleep(run_agent.ROOM_STALL_S + 5)
        record(gift={"status": "gifted"})

    def out(macro, bridge, name):
        run_agent.time.sleep(5)
        game.map = "RoomPreRun"
        return True

    game.policy_obs = policy_obs
    monkeypatch.setattr(run_agent.HallCompany, "visit", visit)
    monkeypatch.setattr(run_agent, "wait_for_exit", out)
    monkeypatch.setattr(run_agent, "buy_work_orders", lambda *a: {"status": "none"})
    log, _ = play(game)
    assert log[-1] == ("press", SWORD)
    assert not (tmp_path / "stalls.jsonl").exists()
