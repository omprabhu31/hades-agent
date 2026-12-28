"""Choose and buy permanent Mirror of Night upgrades from the visible menu."""
from __future__ import annotations

import time

from .driver import MacroError

# In-game identifiers in MetaUpgradeData.lua:882-896, with target ranks.
_SURVIVAL_RANKS = (
    ("StaminaMetaUpgrade", 1),  # Greater Reflex
    ("HealthMetaUpgrade", 5),  # Thick Skin
    ("AmmoMetaUpgrade", 2),  # Infernal Soul
    ("StoredAmmoVulnerabilityMetaUpgrade", 1),  # Boiling Blood
)
_DEFIANCE = "ExtraChanceMetaUpgrade"
# Bought in this order once the ranks above and the second Death Defiance are
# in (MetaUpgradeData.lua:11-30, 362-511). live079 showed 7,413 Darkness idle
# because the plan ended there. Privileged Status comes last: he has no plan for
# status curses, but two on one enemy add damage by themselves, and live108
# still had 7,838 Darkness idle.
_LATER_RANKS = (
    (_DEFIANCE, 3),
    ("HealthMetaUpgrade", 10),
    ("StoredAmmoVulnerabilityMetaUpgrade", 5),
    ("MoneyMetaUpgrade", 10),  # Deep Pockets: spent at Charon's shop
    ("RareBoonDropMetaUpgrade", 40),  # Olympian Favor, behind the 20-key panel
    ("EpicBoonDropMetaUpgrade", 20),  # Gods' Pride, behind the 30-key panel
    ("VulnerabilityEffectBonusMetaUpgrade", 2),  # Privileged Status, 50 then 500
)
# The second side of a row, bought once the first plan is complete. Family
# Favourite: +5% damage for each different god in his build at rank 2, for 200
# Darkness. In live114 to live116 he had 1.9 gods in Tartarus, 2.8 in Asphodel,
# 3.1 in Elysium and 3.9 in the Styx; two curses on one enemy, which Privileged
# Status needs, are rare in his builds (handoff 263).
_FAMILY_FAVOURITE = "GodEnhancementMetaUpgrade"
_AUTHORITY = "RerollMetaUpgrade"
_PERSUASION = "RerollPanelMetaUpgrade"
_SWAPS = {
    "VulnerabilityEffectBonusMetaUpgrade": (_FAMILY_FAVOURITE, 200),
    _AUTHORITY: (_PERSUASION, 1000),
}
_SWAPPED_RANKS = ((_FAMILY_FAVOURITE, 2), (_PERSUASION, 4))
_PANEL_COSTS = (5, 10, 20, 30)  # MetaUpgradeLockOrder.LockedSetCosts
# The Mirror stands against the bedroom wall: live on 2026-11-26 the hero
# could get no closer than about 122 units to its anchor, so a 90-unit walk
# radius never arrived. Doors interact from up to 260, so 160 is assumed to
# be inside the Mirror's use range (to be confirmed by a live purchase).
_REACH = 160.0
_OPEN_TIMEOUT = 5.0
_PURCHASE_TIMEOUT = 3.0
_SWAP_TIMEOUT = 5.0  # the row is taken down and drawn anew with an animation
_CLOSE_TIMEOUT = 3.0
_VISIT_SECONDS = 120.0  # well inside run_agent's 240 s room watchdog; the next visit continues
_POLL_INTERVAL = 0.05


def choose_mirror_upgrade(menu: dict | None) -> dict | None:
    """Buy planned ranks from visible rows, saving Darkness for the next target."""
    if not menu or menu.get("darkness") is None:
        return None
    rows = {row["name"]: row for row in menu.get("upgrades") or ()}

    def affordable(row):
        return (row.get("canBuy") and not row.get("locked")
                and row.get("nextCost") is not None and row["nextCost"] <= menu["darkness"]
                and row.get("x") is not None and row.get("y") is not None)

    for name, rank in _SURVIVAL_RANKS:
        row = rows.get(name)
        if row and not row.get("locked") and row["rank"] < rank:
            return row if affordable(row) else None

    defiance = rows.get(_DEFIANCE)
    if defiance and affordable(defiance):
        if defiance["rank"] == 0:
            return defiance
        if defiance["rank"] == 1 and all(rows.get(name, {}).get("rank", 0) >= rank
                                         for name, rank in _SURVIVAL_RANKS):
            return defiance
    if not defiance or defiance["rank"] < 2:
        return None
    for name, rank in _LATER_RANKS + _SWAPPED_RANKS:
        row = rows.get(name)
        # A row with no next cost is at its cap.
        if row and not row.get("locked") and row["rank"] < rank and row.get("nextCost") is not None:
            if name == _PERSUASION and not _ready_for_persuasion(rows):
                return None
            return row if affordable(row) else None
    return None


def _first_side_complete(rows: dict) -> bool:
    # A missing row may still be behind a locked panel.
    return all(name in rows and not rows[name].get("locked")
               and (rows[name]["rank"] >= rank or rows[name].get("nextCost") is None)
               for name, rank in _SURVIVAL_RANKS + _LATER_RANKS if name not in _SWAPS)


def _ready_for_persuasion(rows: dict) -> bool:
    family = rows.get(_FAMILY_FAVOURITE) or {}
    return _first_side_complete(rows) and family.get("rank", 0) >= 2 and not family.get("locked")


def choose_mirror_swap(menu: dict | None) -> dict | None:
    """The row to turn to its other side, once everything planned on this side is bought."""
    if not menu or menu.get("darkness") is None or choose_mirror_upgrade(menu) is not None:
        return None
    rows = {row["name"]: row for row in menu.get("upgrades") or ()}
    if not _first_side_complete(rows):
        return None
    for name, (_, cost) in _SWAPS.items():
        if name == _AUTHORITY and not _ready_for_persuasion(rows):
            continue
        row = rows.get(name)
        swap = (row or {}).get("swap") or {}
        if (row and not row.get("locked") and swap.get("x") is not None and swap.get("y") is not None
                and menu["darkness"] >= cost):
            return row
    return None


def _choose_unlock_button(menu: dict) -> dict | None:
    button = min((row for row in menu.get("unlockButtons") or () if row.get("cost") in _PANEL_COSTS),
                 key=lambda row: row["cost"], default=None)
    if button and button.get("affordable") and button.get("x") is not None and button.get("y") is not None:
        return button
    return None


def _guard(macro) -> None:
    """Raise the runner's ObservationStalled if the stream has frozen (handoff 079).

    Taps sent straight to the controller skip the Macro's own check, so they
    call this first; a macro built without the guard makes it a no-op.
    """
    guard = getattr(macro, "_guard_observations", None)
    if callable(guard):
        guard()


def _safety(macro):
    """The controller's STOP-file and mouse-override check, then the stream
    freshness guard, so a frozen game pauses the polling wait (handoff 081)
    instead of timing out and failing or latching the step."""
    ensure_safe = getattr(getattr(macro, "c", None), "ensure_safe", None)

    def safe() -> None:
        if ensure_safe is not None:
            ensure_safe()
        _guard(macro)
    return safe


def _wait_for(bridge, condition, timeout: float, safe=None) -> dict | None:
    # Pure polling sends no input, so it must check STOP itself (review 026).
    deadline = time.monotonic() + timeout
    while True:
        if safe is not None:
            safe()
        obs = bridge.policy_obs()
        if obs is not None and condition(obs):
            return obs
        if time.monotonic() >= deadline:
            return None
        time.sleep(_POLL_INTERVAL)


def _mirror_open(obs: dict) -> bool:
    return "MetaUpgrade" in (obs.get("screens") or ())


def _in_bedroom(obs: dict) -> bool:
    return (obs.get("house") or {}).get("map") == "DeathAreaBedroom"


def _confirm_purchase(obs: dict, choice: dict) -> dict | None:
    for row in (obs.get("mirror") or {}).get("upgrades", []):
        if row["name"] == choice["name"] and row["rank"] > choice["rank"]:
            return row
    return None


def _row_shown(obs: dict, name: str) -> bool:
    return any(row["name"] == name for row in (obs.get("mirror") or {}).get("upgrades") or ())


def _panel_unlocked(obs: dict, cost: int) -> bool:
    buttons = (obs.get("mirror") or {}).get("unlockButtons")
    return buttons is not None and all(button.get("cost") != cost for button in buttons)


def _close_mirror(macro, bridge) -> None:
    obs = bridge.policy_obs() or {}
    if not _mirror_open(obs) or obs.get("screen") == "PauseScreen":
        return
    close = (obs.get("mirror") or {}).get("close")

    def closed():
        return _wait_for(bridge, lambda obs: not _mirror_open(obs), _CLOSE_TIMEOUT, safe=_safety(macro))
    if close:
        macro.click_ui(close["x"], close["y"])
        if closed() is not None:
            return
        if (bridge.policy_obs() or {}).get("screen") == "PauseScreen":
            return
    # The game also binds the close button to Cancel (MetaUpgrades.lua:267-272).
    _guard(macro)
    macro.c.tap("escape")
    if closed() is None:
        print("mirror still open after the close button and Cancel", flush=True)


def spend_darkness(macro, bridge, max_purchases: int = 100, survey: dict | None = None) -> list[dict]:
    """Visit the bedroom Mirror and log confirmed key-panel and rank purchases and swaps.

    `survey["swaps"]` says afterwards whether the Mirror offers second sides; it stays unset if no row was seen."""
    obs = bridge.policy_obs() or {}
    if max_purchases <= 0 or not _in_bedroom(obs) or obs.get("screen") == "PauseScreen":
        return []
    if not _mirror_open(obs):
        target = obs["house"].get("mirror")
        if target is None or obs.get("screens"):
            return []
        try:
            arrived = macro.walk_to(target["x"], target["y"], radius=_REACH, timeout=10)
        except MacroError:
            return []
        obs = bridge.policy_obs() or {}
        if not arrived or not _in_bedroom(obs) or obs.get("screens") or obs.get("screen") == "PauseScreen":
            return []
        macro.interact()

    purchases = []
    try:
        obs = _wait_for(bridge, lambda obs: obs.get("mirror") is not None, _OPEN_TIMEOUT, safe=_safety(macro))
        started = time.monotonic()
        rows = ((obs or {}).get("mirror") or {}).get("upgrades") or ()
        if survey is not None and rows:
            survey["swaps"] = any(row.get("selected") for row in rows)
        swapped = set()
        for step in range(max_purchases):
            if time.monotonic() - started >= _VISIT_SECONDS:
                break
            menu = (obs or {}).get("mirror") or {}
            unlock = _choose_unlock_button(menu)
            if unlock is not None:
                cost = unlock["cost"]
                macro.click_ui(unlock["x"], unlock["y"])
                obs = _wait_for(bridge, lambda obs: not _mirror_open(obs) or _panel_unlocked(obs, cost),
                                _PURCHASE_TIMEOUT, safe=_safety(macro))
                if not _panel_unlocked(obs or {}, cost):
                    break
                purchases.append({"name": "unlock_panel", "cost": cost, "currency": "keys"})
                continue
            choice = choose_mirror_upgrade(menu)
            if choice is None:
                swap = choose_mirror_swap(menu)
                # Once a visit: a second click would turn the row back.
                if swap is None or swap["name"] in swapped:
                    break
                # Leave time and one action for the first purchase after the swap.
                if swap["name"] == _AUTHORITY and (
                    step + 1 == max_purchases or time.monotonic() - started >=
                    _VISIT_SECONDS - 2 * _SWAP_TIMEOUT
                ):
                    break
                swapped.add(swap["name"])
                other = _SWAPS[swap["name"]][0]
                macro.click_ui(swap["swap"]["x"], swap["swap"]["y"])
                obs = _wait_for(bridge, lambda obs: not _mirror_open(obs) or _row_shown(obs, other),
                                _SWAP_TIMEOUT, safe=_safety(macro))
                if not _row_shown(obs or {}, other):
                    break
                purchases.append({"name": other, "swapped_from": swap["name"]})
                if other == _PERSUASION:
                    menu = obs["mirror"]
                    other_row = next(row for row in menu["upgrades"] if row["name"] == other)
                    next_cost, darkness = other_row.get("nextCost"), menu.get("darkness")
                    button = other_row.get("swap")
                    # The inactive side may have saved ranks. Its next price
                    # is only visible once it is face up.
                    if (other_row["rank"] == 0 and next_cost is not None and darkness is not None and next_cost > darkness
                            and button and button.get("x") is not None and button.get("y") is not None):
                        macro.click_ui(button["x"], button["y"])
                        obs = _wait_for(bridge, lambda obs: not _mirror_open(obs) or _row_shown(obs, _AUTHORITY),
                                        _SWAP_TIMEOUT, safe=_safety(macro))
                        if _row_shown(obs or {}, _AUTHORITY):
                            purchases.append({"name": _AUTHORITY, "swapped_from": other})
                        break
                continue
            macro.click_ui(choice["x"], choice["y"])
            obs = _wait_for(bridge, lambda obs: not _mirror_open(obs) or _confirm_purchase(obs, choice),
                            _PURCHASE_TIMEOUT, safe=_safety(macro))
            confirmed = _confirm_purchase(obs or {}, choice)
            if confirmed is None:
                break
            purchases.append({"name": choice["name"], "rank": confirmed["rank"], "cost": choice["nextCost"]})
    finally:
        _close_mirror(macro, bridge)
    return purchases
