"""Unlock one visible courtyard pedestal and confirm the sword before leaving."""
from __future__ import annotations

import time

from .driver import MacroError
from .house import _only_screen, _wait
from .mirror import _safety, _wait_for

COURTYARD = "RoomPreRun"
SWORD = "SwordWeapon"
# WeaponData.lua and GameStateFlagData.lua. Missing pedestals can come and
# go between escapes as the game's start-of-run flags take effect.
WEAPON_COSTS = (
    ("BowWeapon", 1), ("ShieldWeapon", 3), ("SpearWeapon", 4),
    ("FistWeapon", 8), ("GunWeapon", 8),
)
ASPECT_SCREEN = "WeaponUpgradeScreen"


def house_map(obs: dict) -> str | None:
    return (obs.get("house") or {}).get("map")


def in_world(obs: dict, map_name: str) -> bool:
    return (house_map(obs) == map_name and obs.get("screen") in (None, "InGameUI")
            and not obs.get("screens"))


def held_weapon(obs: dict) -> str | None:
    return (obs.get("hero") or {}).get("weapon")


def sword_ready(obs: dict) -> bool:
    return in_world(obs, COURTYARD) and held_weapon(obs) == SWORD


def _kit(obs: dict, weapon: str) -> dict:
    kits = (obs.get("house") or {}).get("weaponKits") or ()
    return next((row for row in kits if row.get("weapon") == weapon), {})


def next_unlock(obs: dict) -> dict | None:
    if not sword_ready(obs):
        return None
    keys = obs["house"].get("keys")
    for name, cost in WEAPON_COSTS:
        row = _kit(obs, name)
        if row.get("locked") is False:
            continue
        if row.get("locked") is True and row.get("cost") == cost and keys is not None and keys >= cost:
            return row
        break
    return None


def remaining_weapon_keys(obs: dict) -> int:
    """Reserve the full known price of each pedestal still locked or absent."""
    return sum(cost for name, cost in WEAPON_COSTS if _kit(obs, name).get("locked") is not False)


def approach_prompt(macro, bridge, map_name: str, target: dict, prompt, *, timeout=10) -> dict | None:
    """Reach a sole drawn interaction prompt, aborting on an overlay or map change."""
    safe = _safety(macro)
    safe()
    obs = bridge.policy_obs() or {}
    if not in_world(obs, map_name):
        return None
    if not prompt(obs):
        try:
            macro.walk_to(target["x"], target["y"], radius=90, timeout=timeout,
                          until=prompt, abort=lambda frame: not in_world(frame, map_name))
            obs = bridge.policy_obs() or {}
            if in_world(obs, map_name) and not prompt(obs):
                # Something stands in the straight line. Failing to get back to
                # the sword ends the session, so go round it.
                macro.walk_with_detours(target["x"], target["y"], radius=90,
                                        deadline=time.monotonic() + timeout)
        except MacroError:
            return None
        obs = _wait_for(bridge, lambda frame: not in_world(frame, map_name) or prompt(frame),
                        2.5, safe=safe) or {}
    return obs if in_world(obs, map_name) and prompt(obs) else None


def _at_kit(obs: dict, target: dict) -> bool:
    row = _kit(obs, target["weapon"])
    return row.get("id") == target["id"] and bool(row.get("promptTarget"))


def _unexpected(obs: dict) -> bool:
    # Skelly can start a conversation after a pedestal is used.
    return not in_world(obs, COURTYARD) and not (
        house_map(obs) == COURTYARD and _only_screen(obs, "Dialog")
    )


def restore_sword(macro, bridge) -> dict:
    """Attempt one re-equip. The runner owns the per-visit recovery budget."""
    safe = _safety(macro)
    safe()
    obs = bridge.policy_obs() or {}
    result = {"weapon_before": held_weapon(obs)}
    if sword_ready(obs):
        return dict(result, status="already_equipped", weapon_after=SWORD)
    target = _kit(obs, SWORD)
    if not in_world(obs, COURTYARD):
        return dict(result, status="unexpected_screen")
    if not held_weapon(obs) or target.get("locked") is not False:
        return dict(result, status="sword_unavailable")
    obs = approach_prompt(macro, bridge, COURTYARD, target, lambda frame: _at_kit(frame, target))
    if not obs:
        return dict(result, status="sword_prompt_unavailable")
    if sword_ready(obs):
        return dict(result, status="already_equipped", weapon_after=SWORD)
    if not held_weapon(obs) or _kit(obs, SWORD).get("locked") is not False:
        return dict(result, status="sword_unavailable")
    safe()
    macro.interact()
    obs = _wait(bridge, COURTYARD, lambda frame: sword_ready(frame) or _unexpected(frame),
                7.0, dialogue_macro=macro, safe=safe) or {}
    return dict(result, status="sword_restored" if sword_ready(obs) else "sword_unconfirmed",
                weapon_after=held_weapon(obs))


def unlock_weapon(macro, bridge) -> dict:
    """Send at most one unlock press. Verify the exact cost and equipment change."""
    safe = _safety(macro)
    safe()
    obs = bridge.policy_obs() or {}
    target = next_unlock(obs)
    if not target:
        return {"status": "no_affordable_weapon"}
    name, cost = target["weapon"], target["cost"]
    result = {"weapon": name, "cost": cost}
    obs = approach_prompt(macro, bridge, COURTYARD, target, lambda frame: _at_kit(frame, target))
    choice = next_unlock(obs or {})
    if not choice or choice["id"] != target["id"]:
        return dict(result, status="unlock_prompt_unavailable")
    before = obs["house"]["keys"]

    def confirmed(frame):
        return (in_world(frame, COURTYARD) and held_weapon(frame) == name
                and _kit(frame, name).get("locked") is False
                and frame["house"].get("keys") == before - cost)

    safe()
    macro.interact()
    obs = _wait(bridge, COURTYARD, lambda frame: confirmed(frame) or _unexpected(frame),
                8.0, dialogue_macro=macro, safe=safe) or {}
    result.update(status="unlocked" if confirmed(obs) else "unlock_unconfirmed",
                  keys_before=before, keys_after=(obs.get("house") or {}).get("keys"),
                  weapon_after=held_weapon(obs))
    if obs.get("screens"):
        result["screens"] = obs["screens"]
    if in_world(obs, COURTYARD) and held_weapon(obs) not in (None, SWORD):
        result["restore"] = restore_sword(macro, bridge)
    return result
