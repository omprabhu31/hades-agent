"""Buy only ranks of the already unlocked Zagreus aspect of Stygius."""
from __future__ import annotations

from .house_trade import click_purchase, close_menu, in_menu, wait_menu
from .mirror import _safety
from .weapons import ASPECT_SCREEN, COURTYARD, SWORD, approach_prompt, held_weapon, sword_ready

MAX_RANK = 5
_NAME = "SwordBaseUpgradeTrait"


def aspect_pedestal(obs: dict, known_rank: int | None) -> dict | None:
    if not sword_ready(obs) or known_rank == MAX_RANK:
        return None
    if known_rank is not None and not obs["house"].get("titanBlood"):
        return None  # Already surveyed; wait until the HUD shows Blood again.
    return next((row for row in obs["house"].get("weaponKits") or ()
                 if row.get("weapon") == SWORD and row.get("aspectIcon")), None)


def _menu(obs: dict) -> dict:
    if in_menu(obs, COURTYARD, ASPECT_SCREEN) and held_weapon(obs) == SWORD:
        menu = obs.get("swordAspect") or {}
        if (menu.get("weapon") == SWORD and menu.get("name") == _NAME and menu.get("id") is not None
                and menu.get("equipped") in (1, 2, 3, 4) and menu.get("rank") in range(MAX_RANK + 1)):
            return menu
    return {}


def _upgrade(menu: dict) -> dict:
    # The first rank also equips this aspect (WeaponUpgradeScripts.lua:514-526),
    # so it is bought only while no other one is in use.
    if menu.get("rank") == 0 and menu.get("equipped") != 1:
        return {}
    button = menu.get("upgrade") or {}
    if (menu.get("rank", MAX_RANK) < MAX_RANK and menu.get("blood", 0) >= 1
            and button.get("cost") == 1 and all(button.get(key) is not None for key in ("id", "x", "y"))):
        return button
    return {}


def buy_sword_ranks(macro, bridge) -> dict:
    safe = _safety(macro)
    safe()
    obs = bridge.policy_obs() or {}
    result = {"purchases": []}
    if not in_menu(obs, COURTYARD, ASPECT_SCREEN):
        target = aspect_pedestal(obs, known_rank=None)
        if not target:
            return dict(result, status="aspect_prompt_unavailable")

        def prompt(frame):
            row = aspect_pedestal(frame, known_rank=None) or {}
            return row.get("id") == target["id"] and row.get("promptTarget")

        if not approach_prompt(macro, bridge, COURTYARD, target, prompt):
            return dict(result, status="aspect_prompt_unavailable")
        safe()
        macro.interact()

    # The very first opening plays a scene of about 3.6 s before the rows are drawn.
    obs = wait_menu(macro, bridge, COURTYARD, ASPECT_SCREEN, _menu, 8.0)
    menu = _menu(obs)
    status = "menu_unavailable"
    if menu:
        selected = menu["equipped"]
        result.update(rank=menu["rank"], equipped=selected, blood=menu["blood"])
        status = "surveyed"
        for _ in range(MAX_RANK):
            button = _upgrade(menu)
            if not button:
                break

            def still_drawn(frame):
                current = _menu(frame)
                return (current.get("id") == menu["id"] and current.get("equipped") == selected
                        and current.get("rank") == menu["rank"] and current.get("blood") == menu["blood"]
                        and _upgrade(current) == button)

            if not click_purchase(macro, bridge, button, still_drawn):
                status = "purchase_target_changed"
                break

            def confirmed(frame):
                current = _menu(frame)
                return (current.get("id") == menu["id"] and current.get("equipped") == selected
                        and current.get("rank") == menu["rank"] + 1
                        and current.get("blood") == menu["blood"] - button["cost"])

            obs = wait_menu(macro, bridge, COURTYARD, ASPECT_SCREEN, confirmed, 4.0)
            if not obs:
                # The press may have spent Blood. Survey again on a later visit.
                result.pop("rank")
                status = "purchase_unconfirmed"
                break
            before = menu
            menu = _menu(obs)
            result.update(rank=menu["rank"], blood=menu["blood"])
            result["purchases"].append({
                "rank": menu["rank"], "equipped": selected, "cost": button["cost"],
                "blood_before": before["blood"], "blood_after": menu["blood"],
            })
            status = "purchased"

    if not close_menu(macro, bridge, COURTYARD, ASPECT_SCREEN):
        result["close_unconfirmed"] = True
    return dict(result, status=status)
