"""Tiny Vermin's drawn wind-up and sudden changes of position (handoff 410)."""

import math
from dataclasses import dataclass

from agent.env.observations import unit_position

ROOM = "D_MiniBoss03"
ENEMY = "CrawlerMiniBoss"
RAM_CUE = "CastDustBullRushLeft"

# live151: Ram movement usually starts around 1.5-1.65 s and reaches
# roughly 1900 units/s. The cue is gone before release.
_RAM_START = 1.57
_RAM_END = 2.25
_RAM_SPEED = 1850.0
RAM_WIDTH = 130.0
_RAM_REACH = 1100.0
_DASH_LEAD = 0.05
_ROOT_WINDOW = 0.65  # allow a cast or sword special already ordered to finish

# live151: A burrow moves at least 229 units between adjacent frames.
# Damage reached 338 units at the nearest sample. Use a margin for the
# missing fraction of a frame and the unknown shape of the hitbox.
_SAMPLE_GAP = 0.18
_JUMP_DISTANCE = 210.0
_JUMP_SPEED = 2050.0
# A slow decision hides a short jump's speed. He had stood still for at least
# 1.35 s before each of them, so after a stand a lower speed will do.
_STOOD = 0.30
_STANDS = 20.0  # units between two looks
_STOOD_SPEED = 1200.0
WAVE_RADIUS = 400.0
SWING_STEP = 120.0  # about as far as a swing of the sword carries him
_WAVE_EARLY = 0.78
_WAVE_FIRES = 0.6  # a shot this long after the jump announces the wave (0.77 s at the earliest)
_WAVE_AFTER = 0.35  # which strikes with it or up to 0.27 s later
_WAVE_END = 1.45
_WALK_SPEED = 540.0


@dataclass
class _Ram:
    began: float
    late: bool
    spent: bool = False


class TinyVermin:
    def __init__(self):
        self.reset()

    def reset(self):
        self._sample = None
        self._stands = None  # since when he has stood where he is
        self.ram = None
        self.wave = self._burst = None
        self._wave_spent = False
        self.place = None
        self.closing = False

    def observe(self, now, position, enemy):
        """Consume only the current filtered, on-screen observation."""
        previous, self._sample = self._sample, None
        self.place = unit_position(enemy) if enemy is not None else None
        self.closing = False
        if self.ram is not None and now - self.ram.began > _RAM_END:
            self.ram = None
        if self.wave is not None and now - self.wave[0] > _WAVE_END:
            self.wave = None
        if self.place is None or position is None or enemy.get("id") is None:
            self._stands = None
            return
        fired = enemy.get("firedAgo")
        if (self.wave is not None and self._burst is None and fired is not None
                and now - fired > self.wave[0] + _WAVE_FIRES):
            self._burst = now - fired
        if self.wave is not None and self._burst is not None and now - self._burst > _WAVE_AFTER:
            self.wave = None

        ident = enemy["id"]
        self._sample = now, self.place, ident
        if previous is not None and previous[2] != ident:
            self.ram = self.wave = None
        windup = enemy.get("windup") or {}
        winding = windup.get("name") == RAM_CUE
        if winding:
            began = now - (windup.get("ago") or 0.0)
            if self.ram is None or began > self.ram.began + 0.6:
                self.ram = _Ram(began, bool(windup.get("late")))
        stands, self._stands = self._stands, now
        if previous is None or previous[2] != ident:
            return
        elapsed = now - previous[0]
        if not 0 < elapsed <= _SAMPLE_GAP:
            return
        distance = math.dist(previous[1], self.place)
        if distance <= _STANDS and stands is not None:
            self._stands = stands
        stood = stands is not None and previous[0] - stands >= _STOOD
        speed = _STOOD_SPEED if stood else _JUMP_SPEED
        if not winding and self.ram is None and distance >= _JUMP_DISTANCE and distance > speed * elapsed:
            self.wave, self._burst = (now, self.place), None
            self._wave_spent = False
        if not winding:
            closed = math.dist(previous[1], position) - math.dist(self.place, position)
            self.closing = distance > 900.0 * elapsed and closed > 0.5 * distance

    def ram_left(self, now, position):
        """Time to contact from the visible range and the rush's observed pace."""
        if self.ram is None or self.ram.spent or self.place is None or position is None:
            return math.inf
        distance = math.dist(self.place, position)
        if distance > _RAM_REACH:
            return math.inf
        age = now - self.ram.began
        travel = max(0.0, distance - RAM_WIDTH) / _RAM_SPEED
        if self.closing and (age >= 1.2 or self.ram.late):
            return travel
        if self.ram.late or age >= _RAM_START + 0.13 or travel > 0.10:
            # If release is late, wait to see him move. A dash on the old
            # wind-up clock can end before the ram has even started.
            return math.inf
        return max(0.0, _RAM_START - age) + travel

    @property
    def reserve_dash(self):
        return self.ram is not None and not self.ram.spent

    def hold_weapon(self, now, position):
        if self.ram is None or self.ram.spent:
            return False
        age = now - self.ram.began
        return ((self.ram.late or age >= _RAM_START - _ROOT_WINDOW)
                and (self.place is None or position is None or math.dist(self.place, position) <= _RAM_REACH))

    def ram_due(self, now, position, cadence):
        return self.ram_left(now, position) <= _DASH_LEAD + cadence

    def wave_due(self, now, position, cadence):
        if self.wave is None or self._wave_spent:
            return False
        if self._burst is not None and now - self._burst > _WAVE_AFTER - 0.13:
            return False  # its shield would come after the last blow
        jumped, place = self.wave
        left = _WAVE_EARLY - (now - jumped)
        return left <= _DASH_LEAD + cadence and (
            WAVE_RADIUS - math.dist(position, place) > _WALK_SPEED * max(0.0, left)
        )

    def note_dash(self, *, wave, sent=True):
        """The dash was ordered; `sent` False: it never reached the game."""
        if wave:
            self._wave_spent = sent
        elif self.ram is not None:
            self.ram.spent = sent
