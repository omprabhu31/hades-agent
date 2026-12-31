"""The story errand that holds Zagreus in the Great Hall (handoff 388).

After Persephone's eighth meeting the bedroom door stays shut until he has
looked at the portrait in Hades' bedroom (DeathLoopData.lua:2777-2804,
4802-4814). Achilles unlocks that room in a talk (NPCData.lua:9347)."""
from __future__ import annotations

from .driver import MacroError
from .house import _CONVERSATION_TIMEOUT, _MENU_TIMEOUT, _PROMPT_TIMEOUT, _only_screen, _safety, _wait, _world, talk_to
from .house_route import HALL, walk_hall

HADES_BEDROOM = "DeathAreaBedroomHades"
_LOAD_TIMEOUT = 15.0


def _house(bridge) -> dict:
    return (bridge.policy_obs() or {}).get("house") or {}


def _door(house: dict) -> dict | None:
    return next((e for e in house.get("exits") or () if e.get("to") == HADES_BEDROOM), None)


def _go(macro, bridge, map_name: str, place) -> bool:
    """Walk to the thing `place` finds in the House row, until its use prompt is drawn."""
    def shown(obs=None) -> bool:
        obs = obs if obs is not None else bridge.policy_obs() or {}
        return _world(obs) and bool((place(obs.get("house") or {}) or {}).get("usePrompt"))

    target = place(_house(bridge))
    if target is None:
        return False
    try:
        if not shown():
            if map_name == HALL:
                walk_hall(macro, bridge, (target["x"], target["y"]))
            macro.walk_with_detours(target["x"], target["y"], radius=110, timeout=15)
    except MacroError:
        pass  # the prompt decides
    return _wait(bridge, map_name, shown, _PROMPT_TIMEOUT, safe=_safety(macro)) is not None


def enter(macro, bridge) -> dict:
    """From the Hall: hear Achilles out, then go through Hades' door."""
    if _house(bridge).get("map") != HALL:
        return {"status": "house_unavailable"}
    talk = talk_to(macro, bridge, "NPC_Achilles_01").get("status")
    result = {"achilles": talk}
    if not _go(macro, bridge, HALL, _door):
        return dict(result, status="door_shut")
    macro.interact()
    # Leaving the Hall ends the wait at once; a frame without a House is the load.
    _wait(bridge, HALL, lambda obs: False, _LOAD_TIMEOUT, safe=_safety(macro))
    left = _house(bridge).get("map") != HALL
    return dict(result, status="left" if left else "still_in_hall")


def look_at_portrait(macro, bridge) -> dict:
    """In Hades' bedroom: use the portrait and click its lines away."""
    if not _go(macro, bridge, HADES_BEDROOM, lambda house: house.get("portrait")):
        return {"status": "portrait_unreachable"}
    macro.interact()
    if _wait(bridge, HADES_BEDROOM, lambda obs: _only_screen(obs, "Dialog"), _MENU_TIMEOUT, safe=_safety(macro)) is None:
        return {"status": "no_dialogue"}
    done = _wait(bridge, HADES_BEDROOM, _world, _CONVERSATION_TIMEOUT, dialogue_macro=macro, safe=_safety(macro))
    return {"status": "looked" if done is not None else "dialogue_open"}
