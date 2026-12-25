from copy import deepcopy
from types import SimpleNamespace

import pytest

from agent.macro import broker, house_trade, mirror
from agent.macro.weapons import remaining_weapon_keys

OFFER = {"id": 3, "buy": "SuperLockKeys", "amount": 1, "currency": "LockKeys",
         "cost": 15, "limited": True, "x": 300, "y": 300}


class MarketScreen:
    def __init__(self, keys=39, blood=None):
        self.frame = {"screen": "InGameUI", "screens": [broker.MARKET],
                      "house": {"map": broker.HALL, "keys": keys, "titanBlood": blood},
                      "broker": {"id": 80, "rows": [
                          dict(OFFER, id=1, buy="Gems", amount=200, currency="SuperLockKeys", cost=1),
                          dict(OFFER, id=2, currency="Ambrosia", cost=1, limited=False),
                          OFFER.copy(),
                      ]}}
        self.bounds = SimpleNamespace(width=1920, height=1080)
        self.c = SimpleNamespace(ensure_safe=lambda: None, apply=self.aim, tap=self.tap)
        self.aimed = None
        self.bought = []
        self.close_count = 0
        self.refuse = False

    def policy_obs(self):
        return deepcopy(self.frame)

    def aim(self, action):
        self.aimed = action.aim

    def tap(self, key, hold_s):
        assert key == "attack"
        assert self.aimed == (300 / 1920, 300 / 1080)
        self.bought.append(3)
        if not self.refuse:
            self.frame["broker"]["rows"].pop()
            self.frame["house"]["keys"] -= 15
            self.frame["house"]["titanBlood"] = (self.frame["house"]["titanBlood"] or 0) + 1

    def close_screen(self):
        self.close_count += 1
        self.frame["screens"] = []


@pytest.fixture(autouse=True)
def clock_without_sleep(monkeypatch):
    times = iter(i / 20 for i in range(10000))
    clock = SimpleNamespace(monotonic=lambda: next(times), sleep=lambda _: None)
    monkeypatch.setattr(house_trade, "time", clock)
    monkeypatch.setattr(mirror, "time", clock)


@pytest.mark.parametrize("blood", [None, 0, 1])
def test_buys_only_the_limited_trade_once_and_confirms_both_counters(blood):
    game = MarketScreen(blood=blood)
    result = broker.buy_titan_blood(game, game, sword_rank=2, reserve=remaining_weapon_keys({}))
    assert result["status"] == "purchased"
    assert result["keys_after"] == 24 and result["blood_after"] == (blood or 0) + 1
    assert game.bought == [3] and game.close_count == 1


def test_leaves_other_trades_on_page():
    game = MarketScreen()
    game.frame["broker"]["rows"].pop()
    assert broker.buy_titan_blood(game, game, sword_rank=3, reserve=0)["status"] == "offer_absent"
    assert game.bought == [] and game.close_count == 1


@pytest.mark.parametrize("rank,keys,blood", [(None, 100, 0), (5, 100, 0), (3, 38, 0), (3, 100, 2)])
def test_skips_unknown_or_complete_rank_insufficient_keys_and_surplus_blood(rank, keys, blood):
    game = MarketScreen(keys=keys, blood=blood)
    assert broker.buy_titan_blood(game, game, sword_rank=rank, reserve=24)["status"] == "budget_unavailable"
    assert game.bought == [] and game.close_count == 1


def test_refused_offer_is_never_repeated():
    game = MarketScreen()
    game.refuse = True
    assert broker.buy_titan_blood(game, game, sword_rank=0, reserve=0)["status"] == "purchase_unconfirmed"
    assert game.bought == [3] and game.close_count == 1
