from types import SimpleNamespace

import pytest

from agent.input.controller import InputStopped
from agent.macro import contractor
from scripts.run_agent import ObservationStalled


def order(name, cost, *, row_id=1, **status):
    return {"name": name, "cost": cost, "currency": "Gems", "affordable": True,
            "id": row_id, "x": row_id, "y": 345} | status


def hall(*screens, **fields):
    return {"house": {"map": "DeathArea"}, "screens": list(screens), **fields}


def menu(rows, close_id=90, **controls):
    return hall("GhostAdmin", contractor={
        "rows": rows, "close": {"id": close_id, "x": 960, "y": 980},
        "workOrders": True, **controls,
    })


class House:
    def __init__(self, first, responses=()):
        self.frame = first
        self.responses = iter(responses)
        self.clicks = []
        self.interactions = 0
        self.c = SimpleNamespace(ensure_safe=lambda: None)
        self._guard_observations = lambda: None

    def policy_obs(self):
        return self.frame

    def click_ui(self, x, y):
        self.clicks.append((x, y))
        self.frame = next(self.responses)

    def interact(self):
        self.interactions += 1
        self.frame = next(self.responses)


def test_selects_run_relevant_affordable_gem_work_in_priority_order():
    free = order("TartarusReprieve", 0)
    rack = order("PostBossGiftRack", 10)
    assert contractor.choose_work_order({"rows": [rack, order("HadesEMFight", 100), free]}) == free
    assert contractor.choose_work_order({"rows": [
        order("HadesEMFight", 100),
        order("TartarusReprieve", 0, purchased=True),
        order("PostBossGiftRack", 10, affordable=False),
        order("QuestLog", 20, currency="SuperGems"),
        # Locked work (e.g. Elysium before C_Intro) has no row.
    ]}) is None


@pytest.mark.parametrize("rank", [None, 0, 1, 4, 5])
def test_rod_spends_only_a_spare_diamond_after_the_aspect_is_maxed(rank):
    rod = order("FishingUnlockItem", 1, currency="SuperGems")
    assert contractor.fishing_rod({"workOrders": True, "rows": [rod]}, rank) == (rod if rank == 5 else None)
    for invalid in ({"affordable": False}, {"currency": "Gems"}, {"cost": 2}, {"purchased": True}):
        assert contractor.fishing_rod({"workOrders": True, "rows": [rod | invalid]}, 5) is None


def test_rod_waits_for_normal_orders_on_later_pages_and_is_bought_once():
    rod = order("FishingUnlockItem", 1, currency="SuperGems")
    urns = order("BreakableValue1", 30, row_id=2)
    bought_urns = order("BreakableValue1", None, row_id=3, purchased=True)
    bought_rod = order("FishingUnlockItem", None, row_id=4, purchased=True)
    up, down = {"x": 500, "y": 275}, {"x": 500, "y": 850}
    first = menu([rod], down=down)
    first_after = menu([rod], close_id=91, down=down)
    second_after = menu([bought_urns], close_id=91, up=up)
    house = House(first, [
        menu([urns], up=up), first_after, second_after, first_after,
        second_after, first_after, menu([bought_urns, bought_rod], close_id=92), hall(),
    ])
    result = contractor.buy_work_orders(house, house, buy_rod=True, sword_rank=5)
    assert [purchase["name"] for purchase in result["purchases"]] == ["BreakableValue1", "FishingUnlockItem"]
    assert result["rod"] is True
    assert house.clicks.count((1, 345)) == 1 and house.clicks.index((2, 345)) < house.clicks.index((1, 345))


def test_a_rod_bought_in_an_earlier_session_is_recognised():
    done = order("FishingUnlockItem", None, purchased=True)
    house = House(menu([done]), [hall()])
    result = contractor.buy_work_orders(house, house, buy_rod=True, sword_rank=5)
    assert result == {"status": "no_affordable_order", "purchases": [], "rod": True}


def test_spare_gems_buy_the_obol_urns_only_once_nothing_better_is_offered():
    """The live108 page: both affordable orders were left out of the list."""
    urns, troves = order("BreakableValue1", 30), order("ChallengeSwitches1", 10)
    done = order("HealthFountainHeal1", None, purchased=True)
    assert contractor.choose_work_order({"rows": [troves, urns, done]}) == urns
    dear = order("HealthFountainHeal2", 100, affordable=False)
    assert contractor.choose_work_order({"rows": [troves, urns, dear]}) is None  # saves for it
    assert contractor.choose_work_order({"rows": [troves, done]}) is None


def test_confirms_from_purchased_row_on_refreshed_page_before_buying_again():
    free = order("TartarusReprieve", 0)
    rack = order("PostBossGiftRack", 10, row_id=2)
    purchased = order("TartarusReprieve", None, row_id=3, purchased=True)
    rack_purchased = order("PostBossGiftRack", None, row_id=4, purchased=True)
    down, up = {"x": 500, "y": 850}, {"x": 500, "y": 275}
    house = House(menu([free]), [
        menu([rack], close_id=91, down=down),
        menu([purchased], close_id=91, up=up),
        menu([rack], close_id=91, down=down),
        menu([purchased, rack_purchased], close_id=92),
        hall(),
    ])
    result = contractor.buy_work_orders(house, house)
    assert result == {"status": "no_affordable_order", "purchases": [
        {"name": "TartarusReprieve", "cost": 0, "currency": "Gems"},
        {"name": "PostBossGiftRack", "cost": 10, "currency": "Gems"},
    ]}
    assert house.clicks == [(1, 345), (500, 850), (500, 275), (2, 345), (960, 980)]


def test_purchase_refusal_does_not_repeat_click_or_count_spend(monkeypatch):
    monkeypatch.setattr(contractor, "_REFRESH_TIMEOUT", 0)
    original = menu([order("QuestLog", 20)])
    house = House(original, [original, hall()])
    assert contractor.buy_work_orders(house, house) == {"status": "purchase_unconfirmed", "purchases": []}
    assert house.clicks == [(1, 345), (960, 980)]


@pytest.mark.parametrize("error", [InputStopped("STOP"), ObservationStalled(10, 2.0)])
def test_safety_failure_in_purchase_wait_emits_no_more_input(error):
    original = menu([order("QuestLog", 20)])
    house = House(original, [original])

    def interrupt():
        if house.clicks:
            raise error

    if isinstance(error, ObservationStalled):
        house._guard_observations = interrupt
    else:
        house.c.ensure_safe = interrupt
    with pytest.raises(type(error)):
        contractor.buy_work_orders(house, house)
    assert house.clicks == [(1, 345)]


def test_unexpected_overlay_during_purchase_leaves_it_to_runner():
    house = House(menu([order("QuestLog", 20)]), [hall("GhostAdmin", "Dialog")])
    assert contractor.buy_work_orders(house, house) == {"status": "purchase_unconfirmed", "purchases": []}
    assert house.clicks == [(1, 345)]


def test_unreachable_desk_never_presses_interact():
    initial = hall()
    initial["house"]["contractor"] = {"id": 88, "x": 500, "y": 200, "promptTarget": False}
    house = House(initial)
    house.walk_to = lambda *args, **kwargs: False
    assert contractor.buy_work_orders(house, house) == {"status": "prompt_unavailable", "purchases": []}
    assert house.interactions == 0


def test_sole_desk_prompt_opens_menu():
    initial = hall()
    initial["house"]["contractor"] = {"id": 88, "x": 500, "y": 200, "promptTarget": True}
    house = House(initial, [menu([order("QuestLog", 20, affordable=False)]), hall()])
    assert contractor.buy_work_orders(house, house) == {"status": "no_affordable_order", "purchases": []}
    assert house.interactions == 1
    assert house.clicks == [(960, 980)]
