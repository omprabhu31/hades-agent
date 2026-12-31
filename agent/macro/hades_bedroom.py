"""The story errand that holds Zagreus in the Great Hall (handoff 388).

After Persephone's eighth meeting the bedroom door stays shut until he has
looked at the portrait in Hades' bedroom (DeathLoopData.lua:2777-2804,
4802-4814). Achilles unlocks that room in a talk (NPCData.lua:9347)."""
from __future__ import annotations

import time

from .driver import MacroError
from .house import _CONVERSATION_TIMEOUT, _MENU_TIMEOUT, _only_screen, _safety, _wait, _world, talk_to
from .house_route import HALL, walk_hall
from .weapons import approach_prompt, in_world

HADES_BEDROOM = "DeathAreaBedroomHades"
_LOAD_TIMEOUT = 15.0
_WAY_TIMEOUT = 30.0  # the points through the Hall
_APPROACH_TIMEOUT = 12.0  # the last stretch, twice at most


def _house(bridge) -> dict:
    return (bridge.policy_obs() or {}).get("house") or {}


def _door(house: dict) -> dict | None:
    return next((e for e in house.get("exits") or () if e.get("to") == HADES_BEDROOM), None)


def _go(macro, bridge, map_name: str, place) -> bool:
    """Walk to the thing `place` finds in the House row, until its use prompt is drawn."""
    def shown(obs) -> bool:
        return in_world(obs, map_name) and bool((place(obs.get("house") or {}) or {}).get("usePrompt"))

    target = place(_house(bridge))
    if target is None:
        return False
    if map_name == HALL and not shown(bridge.policy_obs() or {}):
        try:
            walk_hall(macro, bridge, (target["x"], target["y"]), until=shown, deadline=time.monotonic() + _WAY_TIMEOUT)
        except MacroError:
            return False
    # Ends at the prompt, an overlay or another map, and reads the prompt again at the end.
    return approach_prompt(macro, bridge, map_name, target, shown, timeout=_APPROACH_TIMEOUT) is not None


def wait_for_exit(macro, bridge, map_name: str) -> bool:
    """After a press at a door: False when he still stands in the open room.

    A frame without a House is the load; an open screen says nothing about the door."""
    _wait(bridge, map_name, lambda obs: obs.get("screen") == "LoadScreen", _LOAD_TIMEOUT, safe=_safety(macro))
    return not in_world(bridge.policy_obs() or {}, map_name)


def enter(macro, bridge) -> dict:
    """From the Hall: hear Achilles out, then go through Hades' door."""
    if _house(bridge).get("map") != HALL:
        return {"status": "house_unavailable"}
    talk = talk_to(macro, bridge, "NPC_Achilles_01").get("status")
    result = {"achilles": talk}
    if not _go(macro, bridge, HALL, _door):
        return dict(result, status="door_shut")
    macro.interact()
    return dict(result, status="left" if wait_for_exit(macro, bridge, HALL) else "still_in_hall")


def look_at_portrait(macro, bridge) -> dict:
    """In Hades' bedroom: use the portrait and click its lines away."""
    if not _go(macro, bridge, HADES_BEDROOM, lambda house: house.get("portrait")):
        return {"status": "portrait_unreachable"}
    macro.interact()
    if _wait(bridge, HADES_BEDROOM, lambda obs: _only_screen(obs, "Dialog"), _MENU_TIMEOUT, safe=_safety(macro)) is None:
        return {"status": "no_dialogue"}
    done = _wait(bridge, HADES_BEDROOM, _world, _CONVERSATION_TIMEOUT, dialogue_macro=macro, safe=_safety(macro))
    return {"status": "looked" if done is not None else "dialogue_open"}
