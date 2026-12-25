"""The runner in the courtyard: weapon unlocks, the way back to the sword, and the escape press."""
import json
from types import SimpleNamespace

import pytest

from agent.macro.weapons import SWORD, WEAPON_COSTS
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
    def run(game, *, restore=None, on_cut=None):
        def press():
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
        monkeypatch.setattr(run_agent, "Macro", lambda *args: SimpleNamespace(
            new_visit=lambda: None, pause_shop_budget=lambda _: None, hero_xy=lambda: (0, 0),
            walk_with_detours=lambda *a, **k: game.log.append("exit walk") or True, interact=press))
        rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None,
                              start_visit=lambda _: None, end_visit=lambda: None,
                              cut_clip=lambda: on_cut(game) if on_cut else None)
        vars(rig.args).update(max_minutes=10, max_episodes=0, rooms=1, runs=1, seed=0)
        assert run_agent._loop(rig.args, game, rec, None, None, None) == 0
        rows = [json.loads(line) for line in (tmp_path / "house.jsonl").read_text().splitlines()]
        return game.log, rows
    return run


@pytest.mark.parametrize("game", [Courtyard(kits=False), Courtyard(keys=0), Courtyard(keys=253, locked=False),
                                  Courtyard(keys=None)], ids=["old mod", "no keys", "all owned", "keys unseen"])
def test_with_nothing_to_buy_he_walks_straight_out(play, game):
    assert play(game)[0] == ["exit walk", ("press", SWORD)]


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
