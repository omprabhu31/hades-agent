"""Buy only the limited Titan Blood offer at the Wretched Broker."""
from __future__ import annotations

from .house_trade import click_purchase, close_menu, in_menu, wait_menu
from .mirror import _safety
from .sword_aspect import MAX_RANK
from .weapons import approach_prompt, in_world

HALL = "DeathArea"
MARKET = "Market"
_PRICE = 15  # StoreData.lua:241-246


def broker_budget(obs: dict, sword_rank: int | None, reserve: int) -> bool:
    house = obs.get("house") or {}
    keys = house.get("keys")
    blood = house.get("titanBlood")
    return (sword_rank in range(MAX_RANK) and keys is not None and keys - _PRICE >= reserve
            and (blood is None or sword_rank + blood < MAX_RANK))


def _menu(obs: dict) -> dict:
    if in_menu(obs, HALL, MARKET):
        return obs.get("broker") or {}
    return {}


def _offer(menu: dict) -> dict:
    return next((row for row in menu.get("rows") or ()
                 if row.get("buy") == "SuperLockKeys" and row.get("amount") == 1
                 and row.get("currency") == "LockKeys" and row.get("cost") == _PRICE
                 and row.get("limited") is True and all(row.get(key) is not None for key in ("id", "x", "y"))), {})


def buy_titan_blood(macro, bridge, *, sword_rank: int | None, reserve: int) -> dict:
    safe = _safety(macro)
    safe()
    obs = bridge.policy_obs() or {}
    result = {"sword_rank": sword_rank, "keys_reserved": reserve}

    def finish(status):
        if not close_menu(macro, bridge, HALL, MARKET):
            result["close_unconfirmed"] = True
        return dict(result, status=status)

    if not in_menu(obs, HALL, MARKET):
        if not in_world(obs, HALL) or not broker_budget(obs, sword_rank, reserve):
            return dict(result, status="broker_unavailable")
        target = obs["house"].get("broker")
        if not target:
            return dict(result, status="broker_unavailable")

        def prompt(frame):
            broker = (frame.get("house") or {}).get("broker") or {}
            return broker.get("id") == target["id"] and broker.get("promptTarget")

        # Approach the customer side of the visible stall (DeathLoopData.lua).
        approach = dict(target, x=target["x"] - 225, y=target["y"] - 100)
        if not approach_prompt(macro, bridge, HALL, approach, prompt, timeout=25):
            return dict(result, status="broker_prompt_unavailable")
        safe()
        macro.interact()

    obs = wait_menu(macro, bridge, HALL, MARKET, _menu, 5.0)
    if not obs:
        return finish("menu_unavailable")
    menu = _menu(obs)
    button = _offer(menu)
    if not button:
        return finish("offer_absent")
    if not broker_budget(obs, sword_rank, reserve):
        return finish("budget_unavailable")
    keys = obs["house"]["keys"]
    blood = obs["house"].get("titanBlood")
    result.update(keys_before=keys, blood_before=blood, offer=button)

    def still_drawn(frame):
        current = _menu(frame)
        house = frame.get("house") or {}
        return (current.get("id") == menu["id"] and _offer(current) == button
                and house.get("keys") == keys and house.get("titanBlood") == blood)

    if not click_purchase(macro, bridge, button, still_drawn):
        return finish("purchase_target_changed")

    def confirmed(frame):
        current = _menu(frame)
        house = frame.get("house") or {}
        return (current.get("id") == menu["id"] and not _offer(current)
                and house.get("keys") == keys - _PRICE
                and house.get("titanBlood") == (blood or 0) + 1)

    obs = wait_menu(macro, bridge, HALL, MARKET, confirmed, 5.0)
    if not obs:
        return finish("purchase_unconfirmed")
    result.update(keys_after=obs["house"]["keys"], blood_after=obs["house"]["titanBlood"])
    return finish("purchased")
