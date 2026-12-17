from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.macro import choose_mirror_upgrade, mirror, spend_darkness


def row(name, *, rank=0, cost=10, can_buy=True, locked=False, y=372):
    return {"name": name, "rank": rank, "nextCost": cost, "canBuy": can_buy,
            "locked": locked, "x": 1155, "y": y}


def test_mirror_priority_is_applied_to_visible_rows():
    targets = [
        ("StaminaMetaUpgrade", 1), ("HealthMetaUpgrade", 5), ("AmmoMetaUpgrade", 2),
        ("StoredAmmoVulnerabilityMetaUpgrade", 1), ("ExtraChanceMetaUpgrade", 2),
    ]
    menu = {"darkness": 1000, "upgrades": [
        row("MoneyMetaUpgrade"), row("ExtraChanceMetaUpgrade", rank=1, cost=500),
        *[row(name) for name, _ in reversed(targets[:-1])],
    ]}
    for name, target in targets:
        choice = choose_mirror_upgrade(menu)
        assert choice["name"] == name
        choice["rank"] = target
    assert choose_mirror_upgrade(menu)["name"] == "ExtraChanceMetaUpgrade"


def test_mirror_keeps_buying_after_the_second_defiance():
    """The live079 menu: 7,413 Darkness and every early target met."""
    rows = [row("BackstabMetaUpgrade", rank=5, cost=None, can_buy=False),
            row("ExtraChanceMetaUpgrade", rank=2, cost=1000), row("StaminaMetaUpgrade", rank=1, cost=None, can_buy=False),
            row("StoredAmmoVulnerabilityMetaUpgrade", rank=1, cost=30),
            row("AmmoMetaUpgrade", rank=2, cost=None, can_buy=False),
            row("MoneyMetaUpgrade", cost=30), row("HealthMetaUpgrade", rank=5, cost=65)]
    menu = {"darkness": 7413, "upgrades": rows}
    caps = {"ExtraChanceMetaUpgrade": 3, "HealthMetaUpgrade": 10, "StoredAmmoVulnerabilityMetaUpgrade": 5,
            "MoneyMetaUpgrade": 10, "RareBoonDropMetaUpgrade": 40, "EpicBoonDropMetaUpgrade": 20}

    def buy_out():
        order = []
        while (choice := choose_mirror_upgrade(menu)) is not None:
            order += [choice["name"]] if choice["name"] not in order else []
            choice["rank"] += 1
            if choice["rank"] == caps[choice["name"]]:
                choice.update(nextCost=None, canBuy=False)
        return order

    assert buy_out() == list(caps)[:4]
    rows += [row("RareBoonDropMetaUpgrade", cost=50), row("EpicBoonDropMetaUpgrade", cost=100),
             row("RerollMetaUpgrade", cost=500)]
    assert buy_out() == list(caps)[4:]
    rows[1].update(rank=2, nextCost=1000, canBuy=False)
    menu["darkness"] = 999
    rows[-3].update(rank=0, nextCost=50, canBuy=True)
    assert choose_mirror_upgrade(menu) is None  # saves for the third Death Defiance


@pytest.mark.parametrize("cost", [5, 10, 20, 30])
def test_every_key_panel_is_opened(cost):
    button = {"x": 960, "y": 760, "affordable": True, "cost": cost}
    assert mirror._choose_unlock_button({"unlockButtons": [button]}) is button


def test_mirror_skips_unavailable_and_unplanned_upgrades():
    alternatives = [row("FirstStrikeMetaUpgrade"), row("MoneyMetaUpgrade")]
    menu = {"darkness": 20, "upgrades": [
        row("ExtraChanceMetaUpgrade", cost=30),
        row("HealthMetaUpgrade", locked=True),
        row("DoorHealMetaUpgrade", can_buy=False),
        row("StaminaMetaUpgrade", cost=None),
        dict(row("AmmoMetaUpgrade"), x=None),
        *alternatives,
    ]}
    assert choose_mirror_upgrade(menu) is None
    assert choose_mirror_upgrade(None) is None
    assert choose_mirror_upgrade({"upgrades": alternatives}) is None


def test_mirror_saves_for_greater_reflex_and_second_defiance():
    defiance = row("ExtraChanceMetaUpgrade", rank=1, cost=500)
    dash = row("StaminaMetaUpgrade", cost=50)
    thick_skin = row("HealthMetaUpgrade", rank=5)
    ammo = row("AmmoMetaUpgrade", rank=2)
    blood = row("StoredAmmoVulnerabilityMetaUpgrade", rank=1)
    menu = {"darkness": 49, "upgrades": [defiance, dash, thick_skin, ammo, blood]}
    assert choose_mirror_upgrade(menu) is None
    menu["darkness"] = 50
    assert choose_mirror_upgrade(menu) is dash
    dash["rank"] = 1
    menu["darkness"] = 499
    assert choose_mirror_upgrade(menu) is None
    menu["darkness"] = 500
    assert choose_mirror_upgrade(menu) is defiance
    menu["upgrades"].remove(thick_skin)
    assert choose_mirror_upgrade(menu) is None


BEDROOM = {"house": {"map": "DeathAreaBedroom", "mirror": {"x": 480, "y": 190}}}
CLOSE = {"x": 954, "y": 996}


def open_mirror(darkness, *upgrades):
    return {**BEDROOM, "screens": ["MetaUpgrade"],
            "mirror": {"darkness": darkness, "upgrades": upgrades, "close": CLOSE}}


@pytest.fixture
def clock(monkeypatch):
    elapsed = 0.0

    def sleep(seconds):
        nonlocal elapsed
        elapsed += seconds

    clock = SimpleNamespace(monotonic=lambda: elapsed, sleep=sleep)
    monkeypatch.setattr(mirror, "time", clock)
    return clock


def test_spend_waits_for_each_rank_and_uses_refreshed_menu(clock):
    heal = row("HealthMetaUpgrade", cost=40, y=417)
    before = open_mirror(90, row("StaminaMetaUpgrade", cost=50), heal)
    after_dash = open_mirror(40, row("StaminaMetaUpgrade", rank=1, cost=None, can_buy=False), heal)
    after_heal = open_mirror(0, row("HealthMetaUpgrade", rank=1, cost=45, can_buy=False, y=417))
    bridge = Mock()
    bridge.policy_obs.side_effect = [
        BEDROOM, BEDROOM, {**BEDROOM, "screens": ["MetaUpgrade"]}, before,
        before, after_dash, after_dash, after_heal, after_heal, BEDROOM,
    ]
    macro = Mock()

    assert spend_darkness(macro, bridge) == [
        {"name": "StaminaMetaUpgrade", "rank": 1, "cost": 50},
        {"name": "HealthMetaUpgrade", "rank": 1, "cost": 40},
    ]
    macro.walk_to.assert_called_once_with(480, 190, radius=mirror._REACH, timeout=10)
    macro.interact.assert_called_once_with()
    assert [call.args for call in macro.click_ui.call_args_list] == [(1155, 372), (1155, 417), (954, 996)]


def test_spend_stops_at_purchase_limit_and_can_continue_an_open_mirror(clock):
    before = open_mirror(100, row("HealthMetaUpgrade", cost=40))
    after = open_mirror(60, row("HealthMetaUpgrade", rank=1, cost=45))
    bridge = Mock()
    bridge.policy_obs.side_effect = [before, before, after, after, BEDROOM]
    macro = Mock()

    assert spend_darkness(macro, bridge, max_purchases=1) == [
        {"name": "HealthMetaUpgrade", "rank": 1, "cost": 40},
    ]
    macro.walk_to.assert_not_called()
    macro.interact.assert_not_called()
    assert [call.args for call in macro.click_ui.call_args_list] == [(1155, 372), (954, 996)]


def test_spend_times_out_without_clicking_when_mirror_does_not_open(clock):
    macro = Mock()
    bridge = Mock()
    bridge.policy_obs.return_value = BEDROOM

    assert spend_darkness(macro, bridge) == []
    macro.interact.assert_called_once_with()
    macro.click_ui.assert_not_called()
    assert clock.monotonic() >= mirror._OPEN_TIMEOUT


def test_spend_closes_without_retrying_an_unconfirmed_purchase(clock):
    before = open_mirror(100, row("HealthMetaUpgrade"))
    bridge = Mock()
    bridge.policy_obs.return_value = before
    macro = Mock()

    def click(x, y):
        if (x, y) == (954, 996):
            bridge.policy_obs.return_value = BEDROOM

    macro.click_ui.side_effect = click
    assert spend_darkness(macro, bridge) == []
    assert [call.args for call in macro.click_ui.call_args_list] == [(1155, 372), (954, 996)]
    assert clock.monotonic() >= mirror._PURCHASE_TIMEOUT


def test_spend_unlocks_drawn_panels_in_order_before_ranks_without_key_subtitle(clock):
    before = open_mirror(50, row("StaminaMetaUpgrade", cost=50))
    five = {"x": 500, "y": 555, "cost": 5, "affordable": True}
    ten = {"x": 500, "y": 645, "cost": 10, "affordable": True}
    twenty = {"x": 500, "y": 735, "cost": 20, "affordable": True}
    before["mirror"]["unlockButtons"] = [twenty, ten, five]
    after_five = {**before, "mirror": {**before["mirror"], "unlockButtons": [ten, twenty]}}
    after_ten = {**before, "mirror": {**before["mirror"], "unlockButtons": [twenty]}}
    after_twenty = {**before, "mirror": {**before["mirror"], "unlockButtons": []}}
    after_dash = open_mirror(0, row("StaminaMetaUpgrade", rank=1, cost=None))
    bridge = Mock()
    bridge.policy_obs.side_effect = [
        before, before, before, after_five, after_five, after_ten, after_ten, after_twenty,
        after_dash, after_dash, BEDROOM,
    ]
    macro = Mock()
    assert spend_darkness(macro, bridge) == [
        {"name": "unlock_panel", "cost": 5, "currency": "keys"},
        {"name": "unlock_panel", "cost": 10, "currency": "keys"},
        {"name": "unlock_panel", "cost": 20, "currency": "keys"},
        {"name": "StaminaMetaUpgrade", "rank": 1, "cost": 50},
    ]
    assert [call.args for call in macro.click_ui.call_args_list] == [
        (500, 555), (500, 645), (500, 735), (1155, 372), (954, 996),
    ]


def test_unaffordable_panel_is_skipped_even_if_key_subtitle_has_enough(clock):
    obs = open_mirror(0)
    obs["mirror"].update(keys=50, unlockButtons=[{"x": 500, "y": 555, "cost": 5, "affordable": False}])
    bridge, macro = Mock(), Mock()
    bridge.policy_obs.side_effect = [obs, obs, obs, BEDROOM]
    assert spend_darkness(macro, bridge) == []
    macro.click_ui.assert_called_once_with(954, 996)


def test_spend_skips_non_bedroom():
    bridge = Mock()
    bridge.policy_obs.return_value = {"house": {"map": "DeathArea"}}
    macro = Mock()
    assert spend_darkness(macro, bridge) == []
    assert not macro.mock_calls


def test_spend_skips_interaction_when_walk_times_out():
    bridge = Mock()
    bridge.policy_obs.return_value = BEDROOM
    macro = Mock()
    macro.walk_to.return_value = False

    assert spend_darkness(macro, bridge) == []
    macro.interact.assert_not_called()
    macro.click_ui.assert_not_called()


def test_spend_uses_cancel_when_close_coordinates_are_unavailable(clock):
    obs = open_mirror(0)
    del obs["mirror"]["close"]
    bridge = Mock()
    bridge.policy_obs.side_effect = [obs, obs, obs, BEDROOM]
    macro = Mock()

    assert spend_darkness(macro, bridge) == []
    macro.c.tap.assert_called_once_with("escape")
    macro.click_ui.assert_not_called()


def test_a_long_visit_stops_before_the_room_watchdog(clock, monkeypatch):
    menu = open_mirror(5000, row("StaminaMetaUpgrade", cost=50))
    bridge = Mock()
    bridge.policy_obs.return_value = menu
    macro = Mock()
    ranks = iter(range(1, 200))

    def confirm(obs, choice):
        clock.sleep(1.0)
        return {"name": choice["name"], "rank": next(ranks)}
    monkeypatch.setattr(mirror, "_confirm_purchase", confirm)
    bought = spend_darkness(macro, bridge, max_purchases=1000)
    assert 0 < len(bought) <= 120
    assert macro.click_ui.call_args.args == (954, 996)  # the Mirror is closed
