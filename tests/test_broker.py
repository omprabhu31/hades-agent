from copy import deepcopy
from types import SimpleNamespace

import pytest

from agent.input.controller import InputStopped
from agent.macro import broker, house_trade, mirror
from agent.macro.weapons import remaining_weapon_keys


def offer(id_, buy, currency, cost, *, amount=1, limited=False):
    return {"id": id_, "buy": buy, "amount": amount, "currency": currency,
            "cost": cost, "limited": limited, "x": 300, "y": id_ * 100}


KEYS = offer(1, "SuperLockKeys", "LockKeys", 15, limited=True)
AMBROSIA = offer(2, "SuperLockKeys", "SuperGiftPoints", 1)
DIAMONDS = offer(3, "SuperGiftPoints", "SuperGems", 2)
NECTAR = offer(4, "SuperGems", "GiftPoints", 10)
REVERSE = offer(5, "Gems", "SuperLockKeys", 1, amount=200, limited=True)
COUNTER = {"SuperLockKeys": "titanBlood", "LockKeys": "keys", "SuperGiftPoints": "ambrosia",
           "SuperGems": "diamonds", "GiftPoints": "nectar"}


class MarketScreen:
    def __init__(self, *, keys=39, blood=None, ambrosia=None, diamonds=None, nectar=None):
        self.frame = {"screen": "InGameUI", "screens": [broker.MARKET],
                      "house": {"map": broker.HALL, "keys": keys, "titanBlood": blood,
                                "ambrosia": ambrosia, "diamonds": diamonds, "nectar": nectar},
                      "broker": {"id": 80, "rows": deepcopy([KEYS, AMBROSIA, DIAMONDS, NECTAR, REVERSE])}}
        self.bounds = SimpleNamespace(width=1920, height=1080)
        self.c = SimpleNamespace(ensure_safe=self.ensure_safe, apply=self.aim, tap=self.tap)
        self.aimed = None
        self.bought = []
        self.close_count = 0
        self.refuse = False
        self.remove_repeatable = False
        self.hide_gained = False
        self.after_press = None
        self.interrupt = None

    def policy_obs(self):
        return deepcopy(self.frame)

    def ensure_safe(self):
        if self.bought and self.interrupt is InputStopped:
            raise InputStopped("STOP")

    def _guard_observations(self):
        if self.bought and self.interrupt is FrozenStream:
            raise FrozenStream

    def aim(self, action):
        self.aimed = action.aim

    def tap(self, key, hold_s):
        assert key == "attack"
        row = next(row for row in self.frame["broker"]["rows"]
                   if self.aimed == (row["x"] / 1920, row["y"] / 1080))
        self.bought.append(row["id"])
        if self.refuse:
            return
        if row["limited"] or self.remove_repeatable:
            self.frame["broker"]["rows"].remove(row)
        house = self.frame["house"]
        house[COUNTER[row["currency"]]] -= row["cost"]
        if not self.hide_gained:
            destination = COUNTER[row["buy"]]
            house[destination] = (house[destination] or 0) + row["amount"]
        if self.after_press:
            self.after_press()

    def close_screen(self):
        self.close_count += 1
        self.frame["screens"] = []

    def visit(self, rank=3, reserve=24, on_trade=None):
        return broker.buy_titan_blood(self, self, sword_rank=rank, reserve=reserve, on_trade=on_trade)


class FrozenStream(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def clock_without_sleep(monkeypatch):
    times = iter(i / 20 for i in range(10000))
    clock = SimpleNamespace(monotonic=lambda: next(times), sleep=lambda _: None)
    monkeypatch.setattr(broker, "time", clock)
    monkeypatch.setattr(house_trade, "time", clock)
    monkeypatch.setattr(mirror, "time", clock)


def test_buys_keys_first_then_ambrosia_and_only_amount_needed():
    game = MarketScreen(ambrosia=3, diamonds=12, nectar=180)
    logged = []
    result = game.visit(reserve=remaining_weapon_keys({}), on_trade=logged.append)
    assert result["status"] == "purchased"
    assert result["purchases"] == logged
    first, second = logged
    assert first["before"]["titanBlood"] is None and first["after"]["titanBlood"] == 1
    assert first["after"]["keys"] == 24 and second["after"]["titanBlood"] == 2
    assert second["before"] == first["after"] and second["after"]["ambrosia"] == 2
    assert game.bought == [1, 2] and game.close_count == 1


def test_chain_from_nectar_with_no_initial_rare_counters():
    game = MarketScreen(keys=24, nectar=100)
    result = game.visit()
    assert result["status"] == "purchased"
    assert game.bought == [4, 4, 3, 2, 4, 4, 3, 2] and game.close_count == 1
    assert result["purchases"][-1]["after"] == {
        "keys": 24, "nectar": 60, "diamonds": 0, "ambrosia": 0, "titanBlood": 2,
    }


@pytest.mark.parametrize("diamonds,nectar,clicks", [
    (None, 79, []), (None, 80, [4, 4, 3, 2]), (1, 70, [4, 3, 2]), (2, 60, [3, 2]),
])
def test_preserves_reserve_and_avoids_stranding_nectar(diamonds, nectar, clicks):
    game = MarketScreen(keys=24, diamonds=diamonds, nectar=nectar)
    game.visit(rank=4)
    assert game.bought == clicks and game.close_count == 1
    assert game.frame["house"]["nectar"] >= 60


@pytest.mark.parametrize("missing", [AMBROSIA, DIAMONDS, NECTAR])
def test_no_intermediate_purchase_without_visible_route_to_blood(missing):
    game = MarketScreen(keys=24, nectar=100)
    game.frame["broker"]["rows"].remove(missing)
    assert game.visit()["status"] == "offer_absent"
    assert game.bought == [] and game.close_count == 1


@pytest.mark.parametrize("rank,blood", [(None, None), (0, None), (5, None), (3, 2)])
def test_skips_visit_with_unknown_or_complete_rank_or_enough_blood(rank, blood):
    game = MarketScreen(blood=blood)
    game.frame["screens"] = []
    game.frame["house"]["broker"] = {"id": 8, "promptTarget": True, "x": 0, "y": 0}
    assert not broker.broker_budget(game.frame, rank, 24)
    assert game.visit(rank=rank)["status"] == "budget_unavailable"
    assert game.aimed is None and game.bought == [] and game.close_count == 0


def test_refused_offer_is_never_repeated():
    game = MarketScreen(nectar=100)
    game.refuse = True
    result = game.visit()
    assert result["status"] == "purchase_unconfirmed"
    assert result["unconfirmed"]["after"] == result["unconfirmed"]["before"]
    assert game.bought == [1] and game.close_count == 1


def test_limited_offer_must_disappear_even_if_balances_change():
    game = MarketScreen()
    game.after_press = lambda: game.frame["broker"]["rows"].insert(0, KEYS.copy())
    result = game.visit()
    assert result["status"] == "purchase_unconfirmed"
    assert result["unconfirmed"]["after"]["titanBlood"] == 1
    assert game.bought == [1] and game.close_count == 1


def test_waits_for_delayed_credit_after_debit_and_limited_row_removal():
    game = MarketScreen(ambrosia=1)
    game.hide_gained = True
    snapshots = iter([None, None, 1, 1, 1, 1, 2])

    def policy_obs():
        if game.bought:
            game.frame["house"]["titanBlood"] = next(snapshots, 2)
        return deepcopy(game.frame)

    game.policy_obs = policy_obs
    assert game.visit()["status"] == "purchased"
    assert game.bought == [1, 2] and game.close_count == 1


def test_repeatable_row_vanishing_stops_even_with_counter_changes():
    game = MarketScreen(keys=24, nectar=100)
    game.remove_repeatable = True
    assert game.visit()["status"] == "purchase_unconfirmed"
    assert game.bought == [4] and game.close_count == 1


def test_absent_source_balance_cannot_be_spent():
    game = MarketScreen(keys=None, nectar=None, diamonds=None, ambrosia=None)
    assert game.visit()["status"] == "budget_unavailable"
    assert game.bought == [] and game.close_count == 1


def test_gained_balance_staying_absent_ends_the_visit():
    game = MarketScreen(keys=24, nectar=100)
    game.hide_gained = True
    result = game.visit()
    assert result["status"] == "purchase_unconfirmed"
    assert result["unconfirmed"]["after"]["diamonds"] is None
    assert game.bought == [4] and game.close_count == 1


def test_first_drawn_balance_larger_than_purchase_cannot_confirm():
    game = MarketScreen(keys=24, nectar=100)
    game.after_press = lambda: game.frame["house"].update(diamonds=2)
    assert game.visit()["status"] == "purchase_unconfirmed"
    assert game.bought == [4] and game.close_count == 1


def test_wrong_screen_during_hover_gets_no_input():
    game = MarketScreen()

    def wrong_screen(action):
        game.frame["screens"] = ["Dialog"]

    game.c.apply = wrong_screen
    assert game.visit()["status"] == "purchase_target_changed"
    assert game.bought == [] and game.close_count == 0


def test_wrong_screen_after_click_stops_immediately():
    game = MarketScreen()
    game.after_press = lambda: game.frame.update(screens=["Dialog"])
    assert game.visit()["status"] == "purchase_unconfirmed"
    assert game.bought == [1] and game.close_count == 0


@pytest.mark.parametrize("error", [InputStopped, FrozenStream])
def test_stop_or_frozen_stream_after_a_press_prevents_further_input(error):
    game = MarketScreen()
    game.interrupt = error
    logged = []
    with pytest.raises(error):
        game.visit(on_trade=logged.append)
    assert game.bought == [1] and game.close_count == 0
    assert logged[0]["status"] == "purchase_unconfirmed" and logged[0]["after"] is None


def test_whole_visit_deadline_prevents_a_click_after_hover(monkeypatch):
    game = MarketScreen(nectar=160)
    monkeypatch.setattr(broker, "_VISIT_SECONDS", broker._CLOSE_SECONDS + 0.3)
    game.visit()
    assert game.aimed is not None and game.bought == [] and game.close_count == 1


def test_a_page_changed_behind_a_stale_frame_gets_no_click():
    """The frame seen after the hover can be older than the hover itself."""
    game = MarketScreen(keys=39)
    shown = deepcopy(game.frame)

    class Stream:
        looks = 0

        def policy_obs(self):
            return deepcopy(shown)

        @property
        def latest_obs(self):
            self.looks += 1
            if self.looks < 3:
                return SimpleNamespace(frame=7, data={"obs": deepcopy(shown)})
            changed = deepcopy(shown)
            changed["broker"]["rows"][0] = deepcopy(REVERSE) | {"x": KEYS["x"], "y": KEYS["y"]}
            return SimpleNamespace(frame=8, data={"obs": changed})

    clicked = house_trade.click_purchase(game, Stream(), KEYS, lambda frame: frame == shown)
    assert not clicked and game.bought == []


def test_no_newer_frame_gets_no_click(monkeypatch):
    game = MarketScreen(keys=39)
    game_stream = SimpleNamespace(policy_obs=game.policy_obs, latest_obs=SimpleNamespace(frame=7, data={"obs": game.frame}))
    assert not house_trade.click_purchase(game, game_stream, KEYS, lambda frame: bool(frame))
    assert game.bought == []
