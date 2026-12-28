import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.macro import driver
from agent.macro.driver import Macro
from agent.macro.rules import should_reroll_boon
from scripts import run_agent
from test_interruption_pause import SpeedBridge, rig  # noqa: F401


def card(name, y=370, **fields):
    return {"name": name, "x": 955, "y": y, "rarity": "Common", **fields}


def boon_menu(*cards, subject="ZeusUpgrade", cost=1, usable=True):
    return {"subject": subject, "options": list(cards),
            "reroll": {"x": 955, "y": 950, "cost": cost, "usable": usable}}


@pytest.mark.parametrize("subject, name, tray, want", [
    ("ZeusUpgrade", "ZeusRushTrait", [], True),
    ("ZeusUpgrade", "ZeusShoutTrait", [], False),
    ("ZeusUpgrade", "ZeusWeaponTrait", [], False),
    ("ZeusUpgrade", "ZeusWeaponTrait", None, False),
    ("AthenaUpgrade", "AthenaRushTrait", [], False),
    ("HermesUpgrade", "ChamberGoldTrait", [], True),
    ("WeaponUpgrade", "ZeusRushTrait", [], False),
    ("StackUpgrade", "ZeusRushTrait", [], False),
    ("TrialUpgrade", "ZeusRushTrait", [], False),
    ("StoryUpgrade", "ZeusRushTrait", [], False),
    ("SellTrait", "ZeusRushTrait", [], False),
    ("Store", "ZeusRushTrait", [], False),
])
def test_reroll_uses_the_drawn_god_offer_and_protects_core_cards(subject, name, tray, want):
    menu = boon_menu(card(name), subject=subject)
    assert should_reroll_boon(menu, {"traits": tray}, biome="Tartarus") is want


def test_band_40_is_good_enough_to_keep():
    menu = boon_menu(card("LastStandHealTrait"), subject="AthenaUpgrade")
    assert not should_reroll_boon(menu, {"lastStands": 1}, biome="Tartarus")


def test_reroll_respects_locked_cards_and_occupied_attack_slot():
    tray = [{"name": "AphroditeWeaponTrait", "slot": "Melee", "rarity": "Epic"}]
    menu = boon_menu(card("ZeusWeaponTrait", replaces={"name": "AphroditeWeaponTrait", "rarity": "Epic"}),
                     card("ZeusShoutTrait", locked=True))
    assert should_reroll_boon(menu, {"traits": tray}, biome="Tartarus")
    assert not should_reroll_boon(boon_menu(card("ZeusRushTrait", locked=True)), {}, biome="Tartarus")


@pytest.mark.parametrize("button_change", [{"usable": False}, {"cost": 2}, {"x": None}])
def test_reroll_requires_affordable_one_die_button_with_position(button_change):
    menu = boon_menu(card("ZeusRushTrait"))
    menu["reroll"].update(button_change)
    assert not should_reroll_boon(menu, {}, biome="Tartarus")


@pytest.fixture
def sequence(monkeypatch):
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(driver, "time", SimpleNamespace(
        monotonic=lambda: clock.now, sleep=lambda s: setattr(clock, "now", clock.now + s)))
    macro = Macro(Mock(), Mock(), None)
    clicks = []

    def setup(menu, after_click):
        def current():
            return {"boonMenu": deepcopy(menu if not clicks else after_click(clock.now)),
                    "hero": {"traits": []}, "room": {"name": "RoomOpening", "depth": 1, "biome": "Tartarus"}}

        def click(x, y, *, ready=None):
            if ready is not None and not ready(current()):
                return False
            clicks.append((x, y, clock.now))
            return True

        macro.bridge.policy_obs.side_effect = current
        macro.click_ui = click
        return macro, clicks, clock

    return setup


def test_reroll_waits_for_the_fresh_offer_and_records_it(sequence):
    before = boon_menu(card("ZeusRushTrait"))
    after = boon_menu(card("ZeusShoutTrait", 590), cost=2, usable=False)
    macro, clicks, _ = sequence(before, lambda now: after if now >= 1 else before)
    log = {}

    assert macro.pick_boon(reroll_log=log)["name"] == "ZeusShoutTrait"
    assert [click[:2] for click in clicks] == [(955, 950), (955, 590)]
    assert clicks[-1][2] >= 1
    assert log == {"before": before, "after": after, "outcome": "confirmed", "dice_left": None}
    macro.c.ensure_safe.assert_called()


def test_cost_change_does_not_click_the_old_card_before_delayed_cards(sequence):
    before = boon_menu(card("ZeusRushTrait"))
    price_changed = boon_menu(*before["options"], cost=2)
    empty_frame = boon_menu(cost=2)
    after = boon_menu(card("ZeusShoutTrait", 590), cost=2)
    macro, clicks, _ = sequence(
        before, lambda now: after if now >= 1.8 else empty_frame if now >= 0.8 else price_changed)

    assert macro.pick_boon()["name"] == "ZeusShoutTrait"
    assert len(clicks) == 2 and clicks[-1][1] == 590 and clicks[-1][2] >= 1.8


@pytest.mark.parametrize("cost, outcome", [(1, "unconfirmed"), (2, "confirmed")])
def test_reroll_has_a_bounded_wait_and_is_not_retried_on_refused_pick(sequence, cost, outcome):
    before = boon_menu(card("ZeusRushTrait"))
    after = boon_menu(*before["options"], cost=cost)
    macro, clicks, clock = sequence(before, lambda now: after)
    log = {}

    assert macro.pick_boon(reroll_log=log)["name"] == "ZeusRushTrait"
    assert [click[1] for click in clicks] == [950, 370]
    assert driver._BOON_REROLL_TIMEOUT <= clock.now <= driver._BOON_REROLL_TIMEOUT + 0.05
    assert log["outcome"] == outcome and log["after"] == after
    macro.pick_boon()
    assert [click[1] for click in clicks].count(950) == 1


def test_menu_without_a_reroll_button_picks_immediately(sequence):
    before = boon_menu(card("ZeusRushTrait"))
    del before["reroll"]
    macro, clicks, _ = sequence(before, lambda now: before)
    log = {}

    assert macro.pick_boon(reroll_log=log)["name"] == "ZeusRushTrait"
    assert clicks == [(955, 370, 0)] and not log


def test_confirmed_close_allows_reroll_on_next_menu_in_same_room(sequence):
    before = boon_menu(card("ZeusRushTrait"))
    macro, clicks, _ = sequence(before, lambda now: before)
    macro.pick_boon()
    macro.boon_menu_closed()
    macro.pick_boon()
    assert [click[1] for click in clicks] == [950, 370, 950, 370]


def test_reroll_never_clicks_a_card_after_menu_disappears(sequence):
    before = boon_menu(card("ZeusRushTrait"))
    macro, clicks, _ = sequence(before, lambda now: None)
    log = {}

    assert macro.pick_boon(reroll_log=log) is None
    assert [click[1] for click in clicks] == [950]
    assert log == {"before": before, "after": None, "outcome": "menu_unavailable", "dice_left": None}


def test_escape_press_cap_can_only_reset_in_the_house(sequence):
    before = boon_menu(card("ZeusRushTrait"))
    macro, clicks, _ = sequence(before, lambda now: before)
    for _ in range(5):
        macro.pick_boon()
        macro.boon_menu_closed()
    assert [click[1] for click in clicks].count(950) == 4
    macro.reset_boon_rerolls()
    macro.pick_boon()
    assert [click[1] for click in clicks].count(950) == 5


def test_input_interruption_does_not_retry_a_possible_press(sequence):
    before = boon_menu(card("ZeusRushTrait"))
    macro, clicks, _ = sequence(before, lambda now: before)
    macro.c.ensure_safe.side_effect = driver.InputOverride("mouse moved")
    log = {}

    with pytest.raises(driver.InputOverride):
        macro.pick_boon(reroll_log=log)
    assert [click[1] for click in clicks] == [950]
    assert log["outcome"] == "interrupted"
    macro.c.ensure_safe.side_effect = None
    assert macro.pick_boon()["name"] == "ZeusRushTrait"
    assert [click[1] for click in clicks] == [950, 370]


def test_runner_keeps_the_pick_shape_and_records_the_reroll(rig, monkeypatch, tmp_path):
    before = boon_menu(card("ZeusRushTrait"))
    after = boon_menu(card("ZeusShoutTrait", 590), cost=2, usable=False)
    clicks = []

    class Bridge(SpeedBridge):
        def policy_obs(self):
            menu = before if not clicks else after if len(clicks) == 1 else None
            return {"room": {"name": "RoomOpening", "depth": 1, "biome": "Tartarus"},
                    "hero": {"traits": []}, "boonMenu": menu, "screen": "InGameUI"}

        @property
        def latest_obs(self):
            return SimpleNamespace(frame=int(rig.clock.now * 60), t=rig.clock.now,
                                   data={"obs": self.policy_obs()})

    bridge = Bridge()

    def click(macro, x, y, *, ready=None):
        assert ready is None or ready(bridge.policy_obs())
        clicks.append(y)
        return True

    rig.backend.retarget = lambda _: None
    monkeypatch.setattr(run_agent, "Controller", lambda _: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda _: rig.backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **_: (1, rig.backend.bounds))
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [1] if len(clicks) < 2 else [])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *a, **kw: None)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *a, **kw: None)
    monkeypatch.setattr(Macro, "click_ui", click)
    monkeypatch.setattr(driver, "time", rig.clock)
    rec = SimpleNamespace(dir=tmp_path, start_capture=lambda: None, poll=lambda: None,
                          start_visit=lambda _: None, end_visit=lambda: None)
    vars(rig.args).update(max_minutes=1, max_episodes=0, rooms=1, seed=0)

    assert run_agent._loop(rig.args, bridge, rec, None, None, None) == 0
    (line,) = (tmp_path / "boons.jsonl").read_text().splitlines()
    record = json.loads(line)
    assert (record["room"], record["depth"], record["subject"]) == ("RoomOpening", 1, "ZeusUpgrade")
    assert record["choice"]["name"] == "ZeusShoutTrait" and record["choice"]["band"] == 59
    assert record["reroll"] == {"before": before, "after": after, "outcome": "confirmed", "dice_left": None}
    assert clicks == [950, 590]
