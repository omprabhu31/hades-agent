"""Buy run-relevant Work Orders using only the visible Contractor menu."""
from __future__ import annotations

import time

from .driver import MacroError
from .house_route import walk_hall
from .mirror import _safety, _wait_for
from .sword_aspect import MAX_RANK

# ConditionalItemData.lua. Locked jobs are absent from the game's offer list.
_PRIORITY = (
    "TartarusReprieve", "PostBossGiftRack", "QuestLog", "AsphodelReprieve",
    "ElysiumReprieve", "HealthFountainHeal1", "HealthFountainHeal2",
)
# Only once the page offers none of the jobs above, so they never delay one:
# about one urn in 20 (more in Styx) pays 5, 10 or 15 Obols by tier
# (EnemyData.lua, ValueOptions), and his swings break urns anyway. The Infernal
# Troves (ChallengeSwitches1) are left out, because he has no plan for the timed
# fight that opens one.
_SPARE_GEMS = ("BreakableValue1", "BreakableValue2", "BreakableValue3")
_ROD = "FishingUnlockItem"
# The hero enters the hall about 3,200 units from the desk and slides along a
# wall on the way: live081 was 300 to 500 units short after 10 s.
_WALK_TIMEOUT = 25.0
_OPEN_TIMEOUT = 5.0
_REFRESH_TIMEOUT = 15.0  # The vanilla purchase presentation closes and reopens the menu.
_PAGE_TIMEOUT = 2.0
_VISIT_SECONDS = 110.0


def choose_work_order(menu: dict) -> dict | None:
    rows = {row.get("name"): row for row in menu.get("rows") or ()
            if row.get("affordable") and not row.get("purchased") and row.get("currency") == "Gems"
            and row.get("cost") is not None and row.get("x") is not None and row.get("y") is not None}
    wanted = next((rows[name] for name in _PRIORITY if name in rows), None)
    if wanted or any(row.get("name") in _PRIORITY and not row.get("purchased") for row in menu.get("rows") or ()):
        return wanted
    return next((rows[name] for name in _SPARE_GEMS if name in rows), None)


def fishing_rod(menu: dict, sword_rank: int | None) -> dict | None:
    # A missing aspect reading is not evidence that the broker no longer
    # needs Diamonds for its chain of trades towards Titan Blood.
    if sword_rank != MAX_RANK or not menu.get("workOrders"):
        return None
    return next((row for row in menu.get("rows") or ()
                 if row.get("name") == _ROD and row.get("currency") == "SuperGems"
                 and row.get("cost") == 1 and row.get("affordable") and not row.get("purchased")
                 and row.get("x") is not None and row.get("y") is not None), None)


def _in_hall(obs: dict) -> bool:
    return (obs.get("house") or {}).get("map") == "DeathArea"


def _unexpected(obs: dict) -> bool:
    return (not _in_hall(obs) or obs.get("screen") not in (None, "InGameUI")
            or any(screen != "GhostAdmin" for screen in obs.get("screens") or ()))


def _menu(obs: dict) -> dict:
    if not _unexpected(obs) and obs.get("screens") == ["GhostAdmin"]:
        return obs.get("contractor") or {}
    return {}


def _page_key(menu: dict) -> tuple:
    return menu.get("workOrders"), tuple(row["id"] for row in menu.get("rows") or ())


def _prompt(obs: dict, desk_id: int) -> bool:
    desk = (obs.get("house") or {}).get("contractor") or {}
    return desk.get("id") == desk_id and bool(desk.get("promptTarget")) and not obs.get("screens")


def buy_work_orders(macro, bridge, *, buy_rod=False, sword_rank=None) -> dict:
    """Attempt one hall visit, reporting only purchases seen on a refreshed page."""
    safe = _safety(macro)
    deadline = time.monotonic() + _VISIT_SECONDS
    purchases = []
    rod_owned = False

    def wait_for_menu(condition, timeout):
        obs = _wait_for(
            bridge, lambda obs: _unexpected(obs) or condition(_menu(obs)),
            max(0, min(timeout, deadline - time.monotonic())), safe=safe,
        )
        return _menu(obs or {})

    def click(row):
        safe()
        macro.click_ui(row["x"], row["y"])

    def turn_page(menu, control):
        previous = _page_key(menu)
        click(menu[control])
        return wait_for_menu(lambda page: bool(page) and _page_key(page) != previous, _PAGE_TIMEOUT)

    def finish(status):
        menu = _menu(bridge.policy_obs() or {})
        if menu:
            click(menu["close"])
            if not _wait_for(bridge, lambda obs: not _menu(obs), _PAGE_TIMEOUT, safe=safe):
                status = "close_unconfirmed"
        result = {"status": status, "purchases": purchases}
        return result | {"rod": True} if rod_owned else result

    safe()
    obs = bridge.policy_obs() or {}
    if _unexpected(obs):
        return finish("unexpected_screen")
    if not obs.get("screens"):
        desk = (obs.get("house") or {}).get("contractor")
        if not desk:
            return finish("desk_unavailable")
        if not _prompt(obs, desk["id"]):
            try:
                walk_hall(macro, bridge, (desk["x"], desk["y"]),
                          until=lambda frame: _prompt(frame, desk["id"]), deadline=deadline)
                macro.walk_to(
                    desk["x"], desk["y"], radius=110, timeout=_WALK_TIMEOUT,
                    until=lambda frame: _unexpected(frame) or bool(frame.get("screens"))
                    or _prompt(frame, desk["id"]),
                )
            except MacroError:
                return finish("desk_unreachable")
            obs = bridge.policy_obs() or {}
        if _unexpected(obs):
            return finish("unexpected_screen")
        if not obs.get("screens"):
            if not _prompt(obs, desk["id"]):
                return finish("prompt_unavailable")
            safe()
            macro.interact()

    menu = wait_for_menu(bool, _OPEN_TIMEOUT)
    if menu.get("workOrdersTab"):
        menu = turn_page(menu, "workOrdersTab")
    if not menu.get("workOrders"):
        return finish("menu_unavailable")

    pending, rod_page = None, None
    # A resumed menu may start on a later page. The rod only goes ahead
    # after the normal orders have been checked from the front.
    if buy_rod and sword_rank == MAX_RANK:
        while menu.get("up") and time.monotonic() < deadline:
            menu = turn_page(menu, "up")
    while menu and time.monotonic() < deadline:
        rod_owned = rod_owned or any(
            row.get("name") == "FishingUnlockItem" and row.get("purchased") for row in menu["rows"])
        if pending:
            if any(row.get("name") == pending["name"] and row.get("purchased") for row in menu["rows"]):
                purchases.append({key: pending[key] for key in ("name", "cost", "currency")})
                pending = None
                rod_page = None
                # Previously purchased rows follow all offers. Return to the front.
                while menu.get("up") and time.monotonic() < deadline:
                    menu = turn_page(menu, "up")
                continue
            if not menu.get("down"):
                return finish("purchase_unconfirmed")
        else:
            choice = choose_work_order(menu)
            if buy_rod and not choice and fishing_rod(menu, sword_rank):
                rod_page = _page_key(menu)
            if not choice and not menu.get("down") and rod_page is not None:
                while menu.get("up") and _page_key(menu) != rod_page and time.monotonic() < deadline:
                    menu = turn_page(menu, "up")
                if menu and _page_key(menu) == rod_page:
                    choice = choose_work_order(menu) or fishing_rod(menu, sword_rank)
                if not choice or time.monotonic() >= deadline:
                    return finish("rod_unavailable")
            if choice:
                before = menu["close"]["id"]
                click(choice)
                pending = choice
                menu = wait_for_menu(
                    lambda page: bool(page) and page["close"]["id"] != before, _REFRESH_TIMEOUT,
                )
                continue
            if not menu.get("down"):
                return finish("no_affordable_order")
        menu = turn_page(menu, "down")
    return finish("purchase_unconfirmed" if pending else "menu_stalled")
