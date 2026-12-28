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
            "MoneyMetaUpgrade": 10, "RareBoonDropMetaUpgrade": 40, "EpicBoonDropMetaUpgrade": 20,
            "VulnerabilityEffectBonusMetaUpgrade": 2}

    GAME_CAPS = dict(caps)  # MetaUpgradeData.lua cost tables and MaxInvestment

    def buy_out():
        order = []
        while (choice := choose_mirror_upgrade(menu)) is not None:
            order += [choice["name"]] if choice["name"] not in order else []
            choice["rank"] += 1
            if choice["rank"] == GAME_CAPS[choice["name"]]:
                choice.update(nextCost=None, canBuy=False)
        return order

    assert buy_out() == list(caps)[:4]
    assert {r["name"]: r["rank"] for r in rows if r["name"] in caps} == dict(list(caps.items())[:4])
    rows += [row("RareBoonDropMetaUpgrade", cost=50), row("EpicBoonDropMetaUpgrade", cost=100),
             row("VulnerabilityEffectBonusMetaUpgrade", cost=50), row("RerollMetaUpgrade", cost=500)]
    assert buy_out() == list(caps)[4:]
    assert {r["name"]: r["rank"] for r in rows if r["name"] in caps} == caps
    assert rows[-1]["rank"] == 0  # no reroll action, so no rerolls
    rows[1].update(rank=2, nextCost=1000, canBuy=False)
    menu["darkness"] = 999
    rows[-4].update(rank=0, nextCost=50, canBuy=True)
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


def test_spend_unlocks_one_panel_at_a_time_before_ranks(clock):
    """The game draws one unlock button and replaces it after each purchase."""
    dash = row("StaminaMetaUpgrade", cost=50)
    costs = (5, 10, 20, 30)
    stages = []
    for index, cost in enumerate(costs):
        stage = open_mirror(50, dash)
        stage["mirror"]["unlockButtons"] = [{"x": 960, "y": 500 + 90 * index, "cost": cost, "affordable": True}]
        stages.append(stage)
    stages += [open_mirror(50, dash), open_mirror(0, row("StaminaMetaUpgrade", rank=1, cost=None)), BEDROOM]
    for after in stages[4:6]:
        after["mirror"]["unlockButtons"] = []  # the bridge always sends the list
    stage = 0

    def click(x, y):
        nonlocal stage
        stage += 1
    bridge, macro = Mock(), Mock()
    bridge.policy_obs.side_effect = lambda: stages[stage]
    macro.click_ui.side_effect = click
    assert spend_darkness(macro, bridge) == [
        *({"name": "unlock_panel", "cost": cost, "currency": "keys"} for cost in costs),
        {"name": "StaminaMetaUpgrade", "rank": 1, "cost": 50},
    ]
    assert [call.args for call in macro.click_ui.call_args_list] == [
        (960, 500), (960, 590), (960, 680), (960, 770), (1155, 372), (954, 996),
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
    assert len(bought) > 10
    assert 120 <= clock.monotonic() < 130  # budget, the last purchase and two close waits
    assert macro.click_ui.call_args.args == (954, 996)
    macro.c.tap.assert_called_once_with("escape")  # the close click did nothing, so Cancel


def test_cancel_follows_a_close_click_that_did_nothing(clock, capsys):
    bridge, macro = Mock(), Mock()
    open_ = [True]
    bridge.policy_obs.side_effect = lambda: open_mirror(0) if open_[0] else BEDROOM
    macro.c.tap.side_effect = lambda key: open_.__setitem__(0, False)
    assert spend_darkness(macro, bridge) == []
    macro.click_ui.assert_called_once_with(954, 996)
    macro.c.tap.assert_called_once_with("escape")
    assert "still open" not in capsys.readouterr().out


def full_mirror(**changes):
    """The menu of live116: every planned rank bought, 10,214 Darkness left."""
    ranks = dict(mirror._SURVIVAL_RANKS) | dict(mirror._LATER_RANKS)
    rows = [row(name, rank=rank, cost=None, can_buy=False) | {"selected": name, "swap": {"x": 650, "y": 400 + 45 * n}}
            for n, (name, rank) in enumerate(ranks.items())]
    return {"darkness": 10214, "upgrades": rows, "close": CLOSE} | changes


def test_the_mirror_turns_only_privileged_status_and_only_when_the_plan_is_bought():
    menu = full_mirror()
    assert mirror.choose_mirror_swap(menu)["name"] == "VulnerabilityEffectBonusMetaUpgrade"
    assert mirror.choose_mirror_swap(menu | {"darkness": 199}) is None
    assert mirror.choose_mirror_swap(None) is None
    for change in ({"swap": None}, {"locked": True}):
        rows = [r | change if r["name"] == "VulnerabilityEffectBonusMetaUpgrade" else r for r in menu["upgrades"]]
        assert mirror.choose_mirror_swap(menu | {"upgrades": rows}) is None
    # Saving for the third Death Defiance, or a panel still shut.
    saving = [r | {"rank": 2, "nextCost": 1000} if r["name"] == "ExtraChanceMetaUpgrade" else r for r in menu["upgrades"]]
    assert mirror.choose_mirror_swap({"darkness": 900, "upgrades": saving}) is None
    assert mirror.choose_mirror_swap(menu | {"upgrades": menu["upgrades"][:-3] + menu["upgrades"][-1:]}) is None


@pytest.mark.parametrize("answers", [True, False])
def test_the_swap_is_clicked_once_and_its_ranks_are_bought(monkeypatch, answers):
    menu, clicks, survey = full_mirror(), [], {}
    elapsed = [0.0]
    monkeypatch.setattr(mirror, "time", SimpleNamespace(
        monotonic=lambda: elapsed[0], sleep=lambda s: elapsed.__setitem__(0, elapsed[0] + s)))
    screens = ["MetaUpgrade"]

    def click(x, y):
        clicks.append((x, y))
        rows = menu["upgrades"]
        if (x, y) == (CLOSE["x"], CLOSE["y"]):
            screens.clear()
        elif x == 650 and answers:
            rows[-1] = row("GodEnhancementMetaUpgrade", cost=50, y=777) | {"swap": {"x": 650, "y": y}, "selected": "x"}
        elif y == 777:
            rows[-1] = rows[-1] | {"rank": rows[-1]["rank"] + 1, "nextCost": 150 if rows[-1]["rank"] == 0 else None}
            menu["darkness"] -= 50 if rows[-1]["rank"] == 1 else 150

    bridge = Mock()
    bridge.policy_obs.side_effect = lambda: {"screens": list(screens), "mirror": menu,
                                             "house": {"map": "DeathAreaBedroom"}}
    bought = spend_darkness(Mock(click_ui=click), bridge, survey=survey)
    assert survey == {"swaps": True}
    assert sum(x == 650 for x, _ in clicks) == 1
    if answers:
        assert bought == [
            {"name": "GodEnhancementMetaUpgrade", "swapped_from": "VulnerabilityEffectBonusMetaUpgrade"},
            {"name": "GodEnhancementMetaUpgrade", "rank": 1, "cost": 50},
            {"name": "GodEnhancementMetaUpgrade", "rank": 2, "cost": 150}]
        assert menu["darkness"] == 10014
    else:
        assert bought == []


def test_a_mirror_without_second_sides_is_reported(monkeypatch):
    menu, survey = full_mirror(), {}
    for r in menu["upgrades"]:
        del r["selected"], r["swap"]
    monkeypatch.setattr(mirror, "_close_mirror", lambda *a: None)
    bridge = Mock()
    bridge.policy_obs.return_value = {"screens": ["MetaUpgrade"], "mirror": menu, "house": {"map": "DeathAreaBedroom"}}
    macro = Mock()
    assert spend_darkness(macro, bridge, survey=survey) == [] and survey == {"swaps": False}
    macro.click_ui.assert_not_called()


def persuasion_menu(darkness, rank=None):
    menu = full_mirror(darkness=darkness)
    family = row("GodEnhancementMetaUpgrade", rank=2, cost=None, can_buy=False)
    authority = row("RerollMetaUpgrade", y=930) | {"swap": {"x": 650, "y": 930}}
    costs = (1000, 2000, 3000, 4000, None)
    reroll = authority if rank is None else row(
        "RerollPanelMetaUpgrade", rank=rank, cost=costs[rank],
        can_buy=costs[rank] is not None and darkness >= costs[rank], y=930)
    menu["upgrades"][-1:] = [family, reroll]
    return menu


@pytest.mark.parametrize("rank,darkness,max_actions,want", [
    (None, 10000, 100, [1, 2, 3, 4]),
    (None, 999, 100, []),
    (None, 1000, 100, [1]),
    (None, 10000, 1, []),
    (0, 10000, 100, [1, 2, 3, 4]),
    (2, 7000, 100, [3, 4]),
    (2, 2999, 100, []),
    (4, 10000, 100, []),
])
def test_spend_darkness_for_fated_persuasion(clock, rank, darkness, max_actions, want):
    macro, bridge = Mock(), Mock()
    bought_rank = rank
    balance = darkness
    opened = True
    costs = (1000, 2000, 3000, 4000)

    def observe():
        if not opened:
            return BEDROOM
        return {**BEDROOM, "screens": ["MetaUpgrade"], "mirror": persuasion_menu(balance, bought_rank)}

    def click(x, y):
        nonlocal opened, bought_rank, balance
        if (x, y) == (CLOSE["x"], CLOSE["y"]):
            opened = False
        elif (x, y) == (650, 930):
            assert bought_rank is None and balance >= costs[0]
            bought_rank = 0
        else:
            assert (x, y) == (1155, 930) and bought_rank is not None
            assert balance >= costs[bought_rank]
            balance -= costs[bought_rank]
            bought_rank += 1

    bridge.policy_obs.side_effect = observe
    macro.click_ui.side_effect = click
    expected = [{"name": "RerollPanelMetaUpgrade", "rank": n, "cost": costs[n - 1]} for n in want]
    if rank is None and want:
        expected.insert(0, {"name": "RerollPanelMetaUpgrade", "swapped_from": "RerollMetaUpgrade"})
    assert spend_darkness(macro, bridge, max_purchases=max_actions) == expected


@pytest.mark.parametrize("rank", [None, 0])
def test_fated_persuasion_waits_for_family_favourite(rank):
    menu = persuasion_menu(10000, rank)
    family = menu["upgrades"][-2]
    family.update(rank=1, nextCost=150, canBuy=True)
    assert choose_mirror_upgrade(menu) is family
    assert mirror.choose_mirror_swap(menu) is None
    family.update(nextCost=None, canBuy=False)
    assert choose_mirror_upgrade(menu) is None
    assert mirror.choose_mirror_swap(menu) is None


@pytest.mark.parametrize("saved_rank,darkness", [(0, 900), (2, 1500)])
def test_fated_persuasion_restores_authority_only_at_rank_zero(clock, saved_rank, darkness):
    visible_rank = None
    opened = True
    bridge, macro = Mock(), Mock()

    def observe():
        if not opened:
            return BEDROOM
        # Simulate the balance changing between the swap and the redraw at rank zero.
        menu = persuasion_menu(1000 if visible_rank is None and saved_rank == 0 else darkness, visible_rank)
        menu["upgrades"][-1]["swap"] = {"x": 650, "y": 930}
        return {**BEDROOM, "screens": ["MetaUpgrade"], "mirror": menu}

    def click(x, y):
        nonlocal visible_rank, opened
        if (x, y) == (650, 930):
            visible_rank = saved_rank if visible_rank is None else None
        else:
            assert (x, y) == (CLOSE["x"], CLOSE["y"])
            opened = False

    bridge.policy_obs.side_effect = observe
    macro.click_ui.side_effect = click
    expected = [{"name": "RerollPanelMetaUpgrade", "swapped_from": "RerollMetaUpgrade"}]
    if saved_rank == 0:
        expected.append({"name": "RerollMetaUpgrade", "swapped_from": "RerollPanelMetaUpgrade"})
    assert spend_darkness(macro, bridge) == expected
    assert visible_rank == (saved_rank or None)


def test_locked_rows_do_not_complete_the_mirror_plan():
    menu = persuasion_menu(10000)
    menu["upgrades"][0]["locked"] = True
    assert mirror.choose_mirror_swap(menu) is None
