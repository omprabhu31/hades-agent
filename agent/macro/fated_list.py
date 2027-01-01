"""Collect fulfilled prophecies from the visible Fated List."""
from __future__ import annotations

import time

from .driver import MacroError
from .mirror import _safety, _wait_for

SCREEN = "QuestLog"
_BEDROOM = "DeathAreaBedroom"
_WALK_SECONDS = 10.0
_OPEN_SECONDS = 5.0
_UPDATE_SECONDS = 3.0
_CLOSE_SECONDS = 2.0
_VISIT_SECONDS = 35.0
# Only the drawn title takes a click: the button has no picture of its own, and its text ends 10
# units left of the row's place. The game puts its own cursor here (QuestLogScreen.lua, TeleportCursor).
_TITLE_X = -30


def _house(obs):
    return obs.get("house") or {}


def _on_screen(obs, *screens):
    return (_house(obs).get("map") == _BEDROOM and obs.get("screen") in (None, "InGameUI")
            and tuple(obs.get("screens") or ()) == screens)


def _menu(obs):
    return (obs.get("fatedList") or {}) if _on_screen(obs, SCREEN) else {}


def _page(menu):
    return tuple(row["id"] for row in menu.get("rows") or ())


def collect_prophecies(macro, bridge, collected=None) -> dict:
    """Use the scroll once and report only rewards confirmed by its redrawn titles.

    `collected` is filled as they are confirmed, so that the caller still has
    the names when an interruption ends the visit.
    """
    collected = [] if collected is None else collected
    safe = _safety(macro)
    started = time.monotonic()
    # Reserve time for a close click and, if needed, the menu's Cancel binding.
    deadline = started + _VISIT_SECONDS - 2 * (_CLOSE_SECONDS + 1)
    clicked = set()

    def current():
        return bridge.policy_obs() or {}

    def wait(condition, seconds):
        return _wait_for(bridge, condition, max(0, min(seconds, deadline - time.monotonic())), safe=safe)

    def wait_menu(condition, seconds, *, opening=False):
        def changed(obs):
            if opening and _on_screen(obs):
                return False
            return not _on_screen(obs, SCREEN) or condition(_menu(obs))

        obs = wait(changed, seconds)
        if obs is None:
            return {}, None
        if not _on_screen(obs, SCREEN):
            return {}, "unexpected_screen"
        return _menu(obs), None

    def finish(status):
        def closed(obs):
            return SCREEN not in (obs.get("screens") or ())

        obs = current()
        if not closed(obs):
            close = _menu(obs).get("close")
            if close:
                safe()
                macro.click_ui(close["x"], close["y"], ready=lambda frame: _menu(frame).get("close") == close)
                obs = _wait_for(bridge, closed, _CLOSE_SECONDS, safe=safe) or current()
            if _on_screen(obs, SCREEN):
                safe()
                macro.close_screen()
                obs = _wait_for(bridge, closed, _CLOSE_SECONDS, safe=safe) or current()
            if not closed(obs):
                status = "close_unconfirmed"
        return {"status": status, "collected": collected, "seconds": round(time.monotonic() - started, 3)}

    safe()
    obs = current()
    if not _on_screen(obs):
        return finish("unexpected_screen")
    scroll = _house(obs).get("fatedList") or {}
    if not scroll.get("notice"):
        return finish("no_notice")

    def prompt(frame):
        target = _house(frame).get("fatedList") or {}
        return _on_screen(frame) and target.get("id") == scroll["id"] and target.get("promptTarget")

    if not prompt(obs):
        try:
            # DeathLoopData.lua gives the scroll a 200-unit interaction range.
            # A prompt ends the walk even if the furniture prevents arrival.
            macro.walk_to(scroll["x"], scroll["y"], radius=150, timeout=_WALK_SECONDS,
                          until=prompt, abort=lambda frame: not _on_screen(frame))
        except MacroError:
            return finish("scroll_unreachable")
        obs = current()
        if not _on_screen(obs):
            return finish("unexpected_screen")
        if not prompt(obs):
            obs = wait(lambda frame: not _on_screen(frame) or prompt(frame), 0.5)
            if obs is None:
                return finish("prompt_unavailable")
    safe()
    obs = current()
    if not _on_screen(obs):
        return finish("unexpected_screen")
    if not prompt(obs):
        return finish("prompt_unavailable")
    if not macro.interact():
        return finish("menu_unavailable")

    menu, error = wait_menu(lambda shown: "rows" in shown, _OPEN_SECONDS, opening=True)
    if error or not menu:
        return finish(error or "menu_unavailable")
    close_id = menu["close"]["id"]

    def same_menu(shown):
        return (shown.get("close") or {}).get("id") == close_id and "rows" in shown

    while time.monotonic() < deadline:
        rows = menu["rows"]
        down = menu.get("down") if rows and rows[-1]["state"] == "ready" else None
        for row in rows:
            if row["state"] != "ready":
                continue
            if time.monotonic() >= deadline:
                return finish("visit_timeout")
            if row["id"] in clicked:
                return finish("collection_unconfirmed")

            def ready(frame):
                shown = _menu(frame)
                return time.monotonic() < deadline and same_menu(shown) and row in shown["rows"]

            def confirmed(shown):
                return same_menu(shown) and any(
                    item["id"] == row["id"] and item["state"] == "collected" for item in shown["rows"])

            # Once more if nothing came of it and the title is still gold: the first may have come too early.
            for _ in range(2):
                safe()
                if not macro.click_ui(row["x"] + _TITLE_X, row["y"], ready=ready):
                    return finish("collection_unconfirmed" if _on_screen(current(), SCREEN) else "unexpected_screen")
                clicked.add(row["id"])
                menu, error = wait_menu(confirmed, _UPDATE_SECONDS)
                if error:
                    return finish(error)
                if menu:
                    break
            else:
                return finish("collection_unconfirmed")
            collected.append(row["name"])
        if not down:
            return finish("collected" if collected else "nothing_ready")
        page = _page(menu)

        def can_turn(frame):
            shown = _menu(frame)
            return (time.monotonic() < deadline and same_menu(shown) and _page(shown) == page
                    and shown.get("down") == down)

        if time.monotonic() >= deadline:
            return finish("visit_timeout")
        safe()
        if not macro.click_ui(down["x"], down["y"], ready=can_turn):
            return finish("page_unconfirmed" if _on_screen(current(), SCREEN) else "unexpected_screen")
        menu, error = wait_menu(lambda shown: same_menu(shown) and bool(_page(shown)) and _page(shown) != page,
                                _UPDATE_SECONDS)
        if error or not menu:
            return finish(error or "page_unconfirmed")
    return finish("visit_timeout")
