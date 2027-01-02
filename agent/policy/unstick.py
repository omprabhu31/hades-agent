"""Wrap a policy so the hero sidesteps when walking into an obstacle.

Live run 2026-11-26 (A_Combat24): the heuristic walked straight at enemies
behind a block and stood still for three minutes. The policy cannot see room
geometry, so detect "trying to move but not moving" from visible positions and
sidestep at +/-90 degrees, alternating sides on repeated sticks.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from agent.env.actions import DASH


@dataclass(frozen=True)
class UnstickConfig:
    window: int = 6          # decisions to look back
    min_travel: float = 40.0  # world units over the window while moving
    escape_steps: int = 8


class UnstickPolicy:
    def __init__(self, base, config: UnstickConfig | None = None) -> None:
        self.base = base
        self.config = config or UnstickConfig()
        self.reset()

    def reset(self) -> None:
        self._reset(self.base.reset)

    def retry_room(self) -> None:
        self._reset(getattr(self.base, "retry_room", self.base.reset))

    def _reset(self, reset_base) -> None:
        reset_base()
        self._trail: deque = deque(maxlen=self.config.window)
        self._escape = 0
        self.escape_applied = False
        self._escape_move = 0
        self._side = 1
        self._rooted = False  # by a cast, when he last chose

    def act(self, raw_obs: dict) -> np.ndarray:
        self.escape_applied = False
        action = self.base.act(raw_obs)
        if getattr(self.base, "stuck_recovery", False):
            # The base just forgot a failed route. A sidestep armed from that
            # route would walk straight back into it.
            self._trail.clear()
            self._escape = 0
            return action
        if self.reflex_movement or self.short_bank_pulse:
            # Dodges, hazard escapes and certified pulses steer themselves.
            self._trail.clear()
            self._escape = 0
            return action
        hero = raw_obs.get("hero") or {}
        pos = (hero.get("x"), hero.get("y"))
        if None in pos:
            return action
        if self._escape > 0 and not getattr(self.base, "movement_allowed", lambda move: True)(self._escape_move):
            # The cached escape heading now leads into a mapped pit (review of 2be8ac7).
            self._escape = 0
        if self._escape > 0:
            self._escape -= 1
            action = action.copy()
            action[0] = self._escape_move
            self._trail.clear()
            self.escape_applied = True
            self._note_applied(action)
            return action
        # Standing still in a cast tells nothing about the way ahead: two or three
        # casts used to pass for a wall, and he walked sideways for eight
        # decisions (handoff 318). The root is cut out of the trail. What came
        # before stays, so that casts at a wall do not hide it for long.
        rooted, was_rooted = bool(getattr(self.base, "rooted_by_cast", False)), self._rooted
        self._rooted = rooted
        if was_rooted and self._trail:
            (x, y), _ = self._trail.pop()
            dx, dy = pos[0] - x, pos[1] - y
            self._trail = deque((((a + dx, b + dy), move) for (a, b), move in self._trail), maxlen=self.config.window)
        self._trail.append((pos, int(action[0])))
        if was_rooted and action[1] == DASH:
            self._trail.clear()  # what stopped him is behind him
            return action
        if rooted:
            return action
        if len(self._trail) == self._trail.maxlen and all(m for _, m in self._trail):
            # Travel along the directions asked for, step by step: each
            # observed step is projected on the movement sent before it.
            # Sliding along a wall moves the hero without progress (live
            # 2026-11-27, A_Combat15); a turn-around is still progress (review).
            trail = list(self._trail)
            along = 0.0
            for ((ax, ay), move), ((bx, by), _) in zip(trail, trail[1:]):
                angle = (move - 1) * math.pi / 4
                along += math.cos(angle) * (bx - ax) - math.sin(angle) * (by - ay)
            if along < self.config.min_travel:
                # Rotate the intended direction by 90 degrees (2 of 8 sectors).
                sector = int(action[0]) - 1
                allowed = getattr(self.base, "movement_allowed", lambda move: True)
                options = [(sector + 2 * side) % 8 + 1 for side in (self._side, -self._side)]
                options = [move for move in options if allowed(move)]
                if not options:
                    # Both turns lead into a mapped pit (review of 9c88ed2).
                    self._trail.clear()
                    return action
                self._escape_move = options[0]
                self._side = -self._side
                self._escape = self.config.escape_steps
                self._trail.clear()
                action = action.copy()
                action[0] = self._escape_move
                self.escape_applied = True
                self._note_applied(action)
        return action

    @property
    def stuck_recovery(self) -> bool:
        return bool(getattr(self.base, "stuck_recovery", False))

    @property
    def reflex_movement(self) -> bool:
        return bool(getattr(self.base, "reflex_movement", False))

    @property
    def escape_reason(self):
        return getattr(self.base, "escape_reason", None)

    @property
    def wading(self) -> int:
        return getattr(self.base, "wading", 0)

    @property
    def guarded_spawn_wait(self) -> bool:
        return bool(getattr(self.base, "guarded_spawn_wait", False))

    @property
    def known_enemies(self):
        return getattr(self.base, "known_enemies", None)

    @property
    def spawn_wait_ranged_clear(self):
        return getattr(self.base, "spawn_wait_ranged_clear", None)

    @property
    def approach_pulse(self) -> bool:
        return bool(getattr(self.base, "approach_pulse", False))

    def configure_bank_pulses(self, guard: float | None) -> None:
        configure = getattr(self.base, "configure_bank_pulses", None)
        if configure is not None:
            configure(guard)

    @property
    def bank_pulse_guard(self) -> float | None:
        return getattr(self.base, "bank_pulse_guard", None)

    @property
    def short_bank_pulse(self) -> bool:
        return bool(getattr(self.base, "short_bank_pulse", False))

    def note_applied_movement(self, movement: int) -> None:
        """The env changed the movement after this wrapper (navigation).
        Progress is then measured along the movement actually sent (review:
        a detour north round a pit showed no progress east)."""
        if self._trail and movement:
            position, _ = self._trail[-1]
            self._trail[-1] = (position, int(movement))
        note = getattr(self.base, "note_applied_movement", None)
        if note is not None:
            note(int(movement))

    def note_applied_button(self, button: int, *, learner_override: bool = False) -> None:
        note = getattr(self.base, "note_applied_button", None)
        if note is not None:
            if learner_override:
                note(int(button), learner_override=True)
            else:
                note(int(button))

    def _note_applied(self, action: np.ndarray) -> None:
        # Tell the base policy which movement was actually sent, so its wall
        # inference does not blame its own (overridden) choice (review).
        note = getattr(self.base, "note_applied_movement", None)
        if note is not None:
            note(int(action[0]))
