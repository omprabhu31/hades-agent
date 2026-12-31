"""Trade visible surplus resources for the Blood the sword aspect still needs."""
from __future__ import annotations

import time

from .driver import MacroError
from .house_route import HALL, walk_hall
from .house_trade import click_purchase, close_menu, in_menu, wait_menu
from .mirror import _safety, _wait_for
from .sword_aspect import MAX_RANK
from .weapons import approach_prompt, in_world

MARKET = "Market"
# StoreData.lua:173-246. Each allowed offer gives exactly one item.
_KEYS = ("SuperLockKeys", "LockKeys", 15, True)
_AMBROSIA = ("SuperLockKeys", "SuperGiftPoints", 1, False)
_DIAMONDS = ("SuperGiftPoints", "SuperGems", 2, False)
_NECTAR = ("SuperGems", "GiftPoints", 10, False)
_NECTAR_RESERVE = 60
_COUNTERS = {
    "LockKeys": "keys", "SuperLockKeys": "titanBlood", "SuperGiftPoints": "ambrosia",
    "SuperGems": "diamonds", "GiftPoints": "nectar",
}
_VISIT_SECONDS = 80.0
_CLOSE_SECONDS = 4.0


def _balances(obs: dict) -> dict:
    house = obs.get("house") or {}
    return {name: house.get(name) for name in _COUNTERS.values()}


def _has(balance: int | None, minimum: int) -> bool:
    return balance is not None and balance >= minimum


def broker_budget(obs: dict, sword_rank: int | None, reserve: int) -> bool:
    balances = _balances(obs)
    # The first rank is bought only while no other aspect is in use
    # (sword_aspect.py), so nothing is traded for it here.
    if sword_rank not in range(1, MAX_RANK) or _has(balances["titanBlood"], MAX_RANK - sword_rank):
        return False
    return (_has(balances["keys"], reserve + _KEYS[2])
            or _has(balances["ambrosia"], _AMBROSIA[2])
            or _has(balances["diamonds"], _DIAMONDS[2])
            or _nectar_covers_chain(balances))


def _nectar_covers_chain(balances: dict) -> bool:
    # With one visible Diamond, a single Nectar trade can complete the pair.
    # With no Diamond count, budget enough Nectar for both.
    diamonds_needed = 1 if _has(balances["diamonds"], 1) else 2
    return _has(balances["nectar"], _NECTAR_RESERVE + diamonds_needed * _NECTAR[2])


def _menu(obs: dict) -> dict:
    if in_menu(obs, HALL, MARKET):
        menu = obs.get("broker") or {}
        if menu.get("id") is not None:
            return menu
    return {}


def _offer(menu: dict, trade: tuple) -> dict:
    buy, currency, cost, limited = trade
    return next((row for row in menu.get("rows") or ()
                 if row.get("buy") == buy and row.get("amount") == 1
                 and row.get("currency") == currency and row.get("cost") == cost
                 and row.get("limited") is limited
                 and all(row.get(key) is not None for key in ("id", "x", "y"))), {})


def _choose(menu: dict, balances: dict, reserve: int) -> dict:
    if _has(balances["keys"], reserve + _KEYS[2]) and (keys := _offer(menu, _KEYS)):
        return keys
    blood = _offer(menu, _AMBROSIA)
    if not blood:
        return {}
    if _has(balances["ambrosia"], _AMBROSIA[2]):
        return blood
    ambrosia = _offer(menu, _DIAMONDS)
    if not ambrosia:
        return {}
    if _has(balances["diamonds"], _DIAMONDS[2]):
        return ambrosia
    if _nectar_covers_chain(balances):
        return _offer(menu, _NECTAR)
    return {}


def _purchase(macro, bridge, obs, button, deadline, on_trade):
    menu, before = _menu(obs), _balances(obs)
    rows = menu["rows"]
    expected_rows = [row for row in rows if row != button] if button["limited"] else rows
    source, destination = _COUNTERS[button["currency"]], _COUNTERS[button["buy"]]
    other_counters = before.keys() - {source, destination}
    cost_after = before[source] - button["cost"]
    # A newly drawn destination must display just the item bought. Keep the
    # previous balance absent in the log and never spend from an absent counter.
    gain_after = 1 if before[destination] is None else before[destination] + 1
    trade = {"offer": button, "before": before, "after": None, "status": "purchase_unconfirmed"}

    def still_drawn(frame):
        return _menu(frame) == menu and _balances(frame) == before

    def settled(frame):
        current, after = _menu(frame), _balances(frame)
        trade["after"] = after
        current_rows = current.get("rows")
        if current.get("id") != menu["id"] or current_rows not in (rows, expected_rows):
            return True
        if any(after[name] != before[name] for name in other_counters):
            return True
        if after[source] not in (before[source], cost_after) or after[destination] not in (
            before[destination], gain_after
        ):
            return True
        if current_rows == expected_rows and after[source] == cost_after and after[destination] == gain_after:
            trade["status"] = "purchased"
            return True
        return False

    try:
        if not click_purchase(macro, bridge, button, still_drawn, deadline=deadline):
            trade["status"] = "purchase_target_changed"
            return trade, None
        frame = _wait_for(bridge, settled, max(0, min(5.0, deadline - time.monotonic())), safe=_safety(macro))
        return trade, frame if trade["status"] == "purchased" else None
    finally:
        if on_trade is not None:
            on_trade(trade)


def buy_titan_blood(macro, bridge, *, sword_rank: int | None, reserve: int, on_trade=None) -> dict:
    safe = _safety(macro)
    deadline = time.monotonic() + _VISIT_SECONDS - _CLOSE_SECONDS
    safe()
    obs = bridge.policy_obs() or {}
    result = {"sword_rank": sword_rank, "keys_reserved": reserve, "purchases": []}

    def finish(status):
        if not close_menu(macro, bridge, HALL, MARKET):
            result["close_unconfirmed"] = True
        return dict(result, status=status)

    if not broker_budget(obs, sword_rank, reserve):
        return finish("budget_unavailable")
    if not in_menu(obs, HALL, MARKET):
        target = obs["house"].get("broker")
        if not in_world(obs, HALL) or not target:
            return dict(result, status="broker_unavailable")

        def prompt(frame):
            broker = (frame.get("house") or {}).get("broker") or {}
            return broker.get("id") == target["id"] and broker.get("promptTarget")

        # Approach the customer side of the visible stall (DeathLoopData.lua).
        approach = dict(target, x=target["x"] - 225, y=target["y"] - 100)
        try:
            if not prompt(obs):
                walk_hall(macro, bridge, (approach["x"], approach["y"]), until=prompt, deadline=deadline)
        except MacroError:
            return dict(result, status="broker_prompt_unavailable")
        # The helper can use this time twice, for a straight walk and a detour, and 2.5 s more.
        walk = min(25.0, (deadline - time.monotonic() - 2.5) / 2)
        if walk <= 0:
            return finish("visit_timeout")
        if not approach_prompt(macro, bridge, HALL, approach, prompt, timeout=walk):
            return dict(result, status="broker_prompt_unavailable")
        safe()
        if time.monotonic() >= deadline:
            return finish("visit_timeout")
        frame = bridge.policy_obs() or {}
        if not in_world(frame, HALL) or not prompt(frame):
            return finish("broker_prompt_unavailable")
        macro.interact()

    obs = wait_menu(macro, bridge, HALL, MARKET, _menu, max(0, min(5.0, deadline - time.monotonic())))
    if not obs:
        return finish("menu_unavailable")
    while time.monotonic() < deadline:
        balances = _balances(obs)
        if _has(balances["titanBlood"], MAX_RANK - sword_rank):
            return finish("purchased" if result["purchases"] else "budget_unavailable")
        button = _choose(_menu(obs), balances, reserve)
        if not button:
            return finish("purchased" if result["purchases"] else "offer_absent")
        trade, obs = _purchase(macro, bridge, obs, button, deadline, on_trade)
        if not obs:
            result["unconfirmed"] = trade
            return finish(trade["status"])
        result["purchases"].append(trade)
    return finish("visit_timeout")
