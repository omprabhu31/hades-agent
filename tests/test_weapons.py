from copy import deepcopy
from types import SimpleNamespace

import pytest

from agent.macro import weapons


def courtyard(keys=24, weapon=weapons.SWORD):
    return {
        "screen": "InGameUI", "screens": [], "hero": {"weapon": weapon},
        "house": {"map": weapons.COURTYARD, "keys": keys, "weaponKits": [
            {"id": 1, "weapon": weapons.SWORD, "locked": False, "x": 1, "y": 0},
            *[{"id": i, "weapon": name, "locked": True, "cost": cost, "x": i, "y": 0}
              for i, (name, cost) in enumerate(weapons.WEAPON_COSTS, start=2)],
        ]},
    }


class Courtyard:
    def __init__(self, frame=None):
        self.frame = frame or courtyard()
        self.events = []
        self.refuse = self.dialog = self.wrong_screen = self.refuse_sword = False
        self.c = SimpleNamespace(ensure_safe=lambda: None)

    def policy_obs(self):
        return deepcopy(self.frame)

    def walk_to(self, x, y, **kwargs):
        self.events.append(("walk", x))
        for row in self.frame["house"]["weaponKits"]:
            row["promptTarget"] = row["id"] == x
        assert kwargs["until"](self.policy_obs())

    def interact(self):
        house = self.frame["house"]
        row = next(row for row in house["weaponKits"] if row.get("promptTarget"))
        weapon = row["weapon"]
        self.events.append(("use", weapon))
        if self.wrong_screen:
            self.frame["screens"] = ["Market"]
            return
        if self.refuse or (self.refuse_sword and weapon == weapons.SWORD):
            return
        if row["locked"]:
            house["keys"] -= row["cost"]
            row["locked"] = False
            if self.dialog:
                self.frame["screens"] = ["Dialog"]
        self.frame["hero"]["weapon"] = weapon

    def click_ui(self, x, y):
        assert self.frame["screens"] == ["Dialog"]
        self.events.append(("dialog", x, y))
        self.frame["screens"] = []


@pytest.fixture(autouse=True)
def clock_without_sleep(monkeypatch):
    from agent.macro import house, mirror

    times = iter(i / 5 for i in range(10000))
    clock = SimpleNamespace(monotonic=lambda: next(times), sleep=lambda _: None)
    monkeypatch.setattr(house, "time", clock)
    monkeypatch.setattr(mirror, "time", clock)


def test_unlock_order_costs_and_sword_after_each_unlock():
    game = Courtyard()
    expected = [("BowWeapon", 1), ("ShieldWeapon", 3), ("SpearWeapon", 4),
                ("FistWeapon", 8), ("GunWeapon", 8)]
    for name, cost in expected:
        result = weapons.unlock_weapon(game, game)
        assert (result["status"], result["weapon"], result["cost"]) == ("unlocked", name, cost)
        assert result["keys_after"] == result["keys_before"] - cost
        assert result["restore"]["status"] == "sword_restored"
        assert weapons.sword_ready(game.policy_obs())
    assert game.frame["house"]["keys"] == 0
    assert [event for event in game.events if event[0] == "use"] == [
        ("use", name) for weapon, _ in expected for name in (weapon, weapons.SWORD)
    ]


@pytest.mark.parametrize("condition", ["no_keys", "hidden_keys", "missing_earlier_pedestal", "wrong_price"])
def test_unavailable_weapon_leaves_route_alone(condition):
    game = Courtyard()
    house = game.frame["house"]
    if condition == "no_keys":
        house["keys"] = 0
    elif condition == "hidden_keys":
        house.pop("keys")
    elif condition == "missing_earlier_pedestal":
        house["weaponKits"].pop(1)
    else:
        house["weaponKits"][1]["cost"] = 2
    assert weapons.unlock_weapon(game, game)["status"] == "no_affordable_weapon"
    assert weapons.sword_ready(game.policy_obs())
    assert game.events == []


def test_refused_purchase_is_never_repeated():
    game = Courtyard()
    game.refuse = True
    assert weapons.unlock_weapon(game, game)["status"] == "unlock_unconfirmed"
    assert game.events == [("walk", 2), ("use", "BowWeapon")]


def test_unexpected_screen_does_not_get_another_input():
    game = Courtyard()
    game.wrong_screen = True
    assert weapons.unlock_weapon(game, game)["status"] == "unlock_unconfirmed"
    assert game.events == [("walk", 2), ("use", "BowWeapon")]
    assert not weapons.sword_ready(game.policy_obs())


def test_skelly_dialogue_and_sword_recovery():
    game = Courtyard()
    game.dialog = True
    assert weapons.unlock_weapon(game, game)["status"] == "unlocked"
    assert game.events == [("walk", 2), ("use", "BowWeapon"), ("dialog", 1150, 850),
                           ("walk", 1), ("use", weapons.SWORD)]


def test_escape_gate_requires_confirmed_sword():
    game = Courtyard()
    game.refuse_sword = True
    assert weapons.unlock_weapon(game, game)["restore"]["status"] == "sword_unconfirmed"
    assert not weapons.sword_ready(game.policy_obs())
    game.frame["hero"].clear()
    assert not weapons.sword_ready(game.policy_obs())


@pytest.mark.parametrize("check", ["ensure_safe", "_guard_observations"])
def test_polling_propagates_stop_and_frozen_stream(check):
    from agent.input.controller import InputStopped
    from scripts.run_agent import ObservationStalled

    game = Courtyard()
    error = InputStopped if check == "ensure_safe" else ObservationStalled

    def stop_after_press():
        if ("use", "BowWeapon") in game.events:
            raise (InputStopped("interrupted") if error is InputStopped else ObservationStalled(1, 4.0))

    setattr(game.c if check == "ensure_safe" else game, check, stop_after_press)
    with pytest.raises(error):
        weapons.unlock_weapon(game, game)
    assert game.events == [("walk", 2), ("use", "BowWeapon")]


def test_a_blocked_straight_line_to_the_sword_is_walked_round():
    game = Courtyard(courtyard(weapon="BowWeapon"))
    straight = game.walk_to
    game.walk_to = lambda *args, **kwargs: False

    def round_it(x, y, *, radius, deadline):
        straight(x, y, until=lambda frame: True)
        game.events.append("detour")
    game.walk_with_detours = round_it
    assert weapons.restore_sword(game, game)["status"] == "sword_restored"
    assert "detour" in game.events


def test_an_unreachable_sword_is_reported_and_never_pressed():
    game = Courtyard(courtyard(weapon="BowWeapon"))
    game.walk_to = lambda *args, **kwargs: False
    game.walk_with_detours = lambda *args, **kwargs: False
    assert weapons.restore_sword(game, game)["status"] == "sword_prompt_unavailable"
    assert not [event for event in game.events if event[0] == "use"]
