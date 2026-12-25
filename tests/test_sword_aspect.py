from copy import deepcopy
from types import SimpleNamespace

import pytest

from agent.macro import house_trade, mirror, sword_aspect
from agent.macro.weapons import ASPECT_SCREEN, COURTYARD, SWORD


class AspectScreen:
    def __init__(self, rank=0, blood=2, equipped=1):
        self.frame = {
            "screen": "InGameUI", "screens": [ASPECT_SCREEN], "hero": {"weapon": SWORD},
            "house": {"map": COURTYARD},
            "swordAspect": {"weapon": SWORD, "name": "SwordBaseUpgradeTrait",
                            "id": 70, "rank": rank, "blood": blood, "equipped": equipped,
                            "upgrade": {"id": 71, "cost": 1, "x": 1480, "y": 235}},
        }
        self.menu = self.frame["swordAspect"]
        self.bounds = SimpleNamespace(width=1920, height=1080)
        self.c = SimpleNamespace(ensure_safe=lambda: None, apply=self.aim, tap=self.tap)
        self.actions = []
        self.refuse = self.swap_screen = False

    def policy_obs(self):
        return deepcopy(self.frame)

    def aim(self, action):
        self.actions.append("aim")
        if self.swap_screen:
            self.frame["screens"] = ["Market"]

    def tap(self, key, hold_s):
        assert key == "attack" and self.frame["screens"] == [ASPECT_SCREEN]
        self.actions.append("buy")
        if not self.refuse:
            self.menu["rank"] += 1
            self.menu["blood"] -= 1

    def close_screen(self):
        self.actions.append("close")
        self.frame["screens"] = []


@pytest.fixture(autouse=True)
def clock_without_sleep(monkeypatch):
    times = iter(i / 20 for i in range(10000))
    clock = SimpleNamespace(monotonic=lambda: next(times), sleep=lambda _: None)
    monkeypatch.setattr(house_trade, "time", clock)
    monkeypatch.setattr(mirror, "time", clock)


@pytest.mark.parametrize("equipped", [1, 2])
def test_buys_one_rank_at_a_time_without_equipping_any_aspect(equipped):
    game = AspectScreen(rank=3, blood=3, equipped=equipped)
    result = sword_aspect.buy_sword_ranks(game, game)
    assert result["status"] == "purchased"
    assert result["rank"] == 5 and result["blood"] == 1
    assert [item["rank"] for item in result["purchases"]] == [4, 5]
    assert result["equipped"] == equipped
    assert game.actions == ["aim", "buy", "aim", "buy", "close"]


def test_refusal_never_buys_again_or_reports_an_unconfirmed_rank():
    game = AspectScreen()
    game.refuse = True
    result = sword_aspect.buy_sword_ranks(game, game)
    assert result["status"] == "purchase_unconfirmed"
    assert result["purchases"] == [] and "rank" not in result
    assert game.actions == ["aim", "buy", "close"]


@pytest.mark.parametrize("field,value", [("name", "SwordCriticalParryTrait"), ("equipped", None), ("blood", 0)])
def test_ignores_wrong_aspect_unknown_selection_and_insufficient_blood(field, value):
    game = AspectScreen()
    game.menu[field] = value
    assert sword_aspect.buy_sword_ranks(game, game)["purchases"] == []
    assert game.actions == ["close"]


def test_screen_change_on_hover_prevents_click():
    game = AspectScreen()
    game.swap_screen = True
    assert sword_aspect.buy_sword_ranks(game, game)["status"] == "purchase_target_changed"
    assert game.actions == ["aim"]


def test_the_first_rank_is_not_bought_while_another_aspect_is_equipped():
    game = AspectScreen(rank=0, blood=3, equipped=2)
    result = sword_aspect.buy_sword_ranks(game, game)
    assert result["status"] == "surveyed" and result["purchases"] == []
    assert "buy" not in game.actions
