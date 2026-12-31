"""Read a character's page in the Codex, standing beside them (409).

Some of the game's talks wait for a page that has been read, not only unlocked
(HasCodexEntryBeenFound, RunManager.lua:5657). Opened within 600 units of a
character, the Codex shows their page by itself (SelectNearbyUnlockedEntry,
CodexScripts.lua:220), as a player finds it."""
from __future__ import annotations

import math
import time

from . import characters
from .run_gifts import _taken_over, _unsafe, _world

SCREEN = "Codex"
NEAR = 450.0  # the game looks 600 far; he must still be beside the character
_OPEN_S = 2.0
_READ_S = 1.5  # the page is drawn 0.25 s after the book


def beside(obs) -> bool:
    hero = obs.get("hero") or {}
    here = hero.get("x"), hero.get("y")
    return None not in here and any(math.dist(here, (n["x"], n["y"])) <= NEAR for n in characters.visible(obs))


def may_open(obs) -> bool:
    return bool(_world(obs) and not _taken_over(obs) and not _unsafe(obs) and beside(obs))


def read_page(macro, visit, clock=time.monotonic, sleep=time.sleep) -> str:
    """Open the Codex, leave the page up for a moment, close it.

    "shown" says that a page was up, not whose: its title is not read."""
    macro._ensure_safe()
    obs = macro._frame_after(macro._snapshot()[1])
    if obs is None or not may_open(obs) or macro._geometry_visit(obs) != visit:
        return "not_now"

    def showing() -> bool:
        seen = macro.obs()
        return SCREEN in (seen.get("screens") or ()) and macro._geometry_visit(seen) == visit

    if macro.c.tap("codex") is False:
        return "not_sent"
    end = clock() + _OPEN_S
    while not showing():
        if clock() >= end:
            return "not_opened"
        sleep(0.05)
    end = clock() + _READ_S
    while showing() and clock() < end:
        macro._ensure_safe()
        sleep(0.05)
    if not showing():
        return "closed_early"
    return "shown" if macro.close_blocking_screens() else "not_closed"
