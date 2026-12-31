"""Guard clicks on House purchase controls against a changing screen."""
from __future__ import annotations

import time

from agent.input import Action

from .mirror import _safety, _wait_for
from .rules import ui_to_window
from .weapons import house_map, in_world


def in_menu(obs: dict, map_name: str, screen: str) -> bool:
    return (house_map(obs) == map_name and obs.get("screen") in (None, "InGameUI")
            and obs.get("screens") == [screen])


def wait_menu(macro, bridge, map_name: str, screen: str, condition, timeout: float) -> dict:
    obs = _wait_for(
        bridge, lambda frame: condition(frame) or
        not (in_world(frame, map_name) or in_menu(frame, map_name, screen)),
        timeout, safe=_safety(macro),
    ) or {}
    return obs if in_menu(obs, map_name, screen) and condition(obs) else {}


def _newer_obs(bridge, safe, timeout: float = 0.6) -> dict | None:
    """The observation of a frame later than the latest one: that one may have
    been drawn before the cursor settled. None if none comes in time."""
    latest = getattr(bridge, "latest_obs", None)
    if latest is None:
        return bridge.policy_obs()
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        safe()
        newer = bridge.latest_obs
        if (newer.frame or 0) > (latest.frame or 0):
            return newer.data.get("obs")
        time.sleep(0.01)
    return None


def click_purchase(macro, bridge, button: dict, still_drawn, *, deadline: float | None = None) -> bool:
    """Recheck the exact offer after moving the cursor and before pressing."""
    safe = _safety(macro)
    safe()
    if not still_drawn(bridge.policy_obs() or {}) or (deadline is not None and time.monotonic() >= deadline):
        return False
    aim = ui_to_window(button["x"], button["y"], macro.bounds.width, macro.bounds.height)
    macro.c.apply(Action(aim=aim))
    hover_until = time.monotonic() + 0.15  # allow hover to settle, as in Macro.click_ui
    if deadline is not None:
        hover_until = min(hover_until, deadline)
    while time.monotonic() < hover_until:
        safe()
        time.sleep(0.025)
    if not still_drawn(_newer_obs(bridge, safe) or {}) or (deadline is not None and time.monotonic() >= deadline):
        return False
    safe()
    macro.c.tap("attack", hold_s=0.06)
    return True


def close_menu(macro, bridge, map_name: str, screen: str) -> bool:
    safe = _safety(macro)
    safe()
    obs = bridge.policy_obs() or {}
    if in_menu(obs, map_name, screen):
        macro.close_screen()
        obs = _wait_for(bridge, lambda frame: not in_menu(frame, map_name, screen), 3.0, safe=safe) or {}
    return screen not in (obs.get("screens") or ()) and bool(obs)
