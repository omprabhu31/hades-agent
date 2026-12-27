"""The Adamant Rail in hand: when to hold the trigger, let go, throw a bomb (handoff 295).

`GunWeapon` (PlayerWeapons.sjson, WeaponData.lua) fires on while the trigger is
held, 12 rounds of 10 damage that home on whoever is nearest his aim within
710. The empty rail reloads only once the trigger is let go: 0.2 s, then 0.75.
`GunGrenadeToss` leaves when its button is let go and lands where the cursor
is; 60 damage and a stun of 0.7 s, 400 wide and 240 high, once every 1.5 s.
The rounds left are drawn beside him.
"""
from __future__ import annotations

import math

RAIL = "GunWeapon"
REACH = 640.0            # of 710: they move, and he measures from their middle
BOMB_WIDE, BOMB_HIGH = 330.0, 190.0  # of 400 by 240
BOMB_EVERY = 1.6
KEEP_OFF = 330.0         # nearer than this he backs off while he cannot fire
HOLD, RELOAD = 1.7, 1.1  # seconds, when the rounds left are not drawn


def held(hero: dict) -> bool:
    return hero.get("weapon") == RAIL


class Rail:
    def __init__(self) -> None:
        self.bomb_at = -math.inf
        self._fired = 0.0  # seconds of firing out of this magazine
        self._firing_from: float | None = None
        self._empty_at = -math.inf

    def note(self, now: float, firing: bool) -> None:
        """What he pressed in the end, for the clock that stands in for the drawn count."""
        if self._firing_from is not None:
            self._fired += now - self._firing_from
        self._firing_from = now if firing else None
        if not firing and self._fired >= HOLD:
            # Only an empty rail reloads: a bomb in between leaves it as it was.
            self._empty_at, self._fired = now, 0.0

    def loaded(self, now: float, rounds: int | None) -> bool:
        if rounds is not None:
            return rounds > 0
        fired = self._fired + (now - self._firing_from if self._firing_from is not None else 0.0)
        return fired < HOLD and now - self._empty_at >= RELOAD

    def bomb_ready(self, now: float) -> bool:
        return now - self.bomb_at >= BOMB_EVERY


def bomb_covers(dx: float, dy: float, angle: float, thrown: float) -> bool:
    """Whether a bomb thrown `thrown` far at `angle` reaches an enemy at (dx, dy) from him."""
    x, y = dx - thrown * math.cos(angle), dy + thrown * math.sin(angle)
    return math.hypot(x / BOMB_WIDE, y / BOMB_HIGH) <= 1
