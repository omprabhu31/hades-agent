"""Read the Tartarus assassin's close and distant reappearances (handoff 394)."""

import math
from dataclasses import dataclass

ROOM = "A_MiniBoss03"
ENEMY = "WretchAssassinMiniboss"

# A stab begins with a teleport behind the hero. Darts start well outside
# sword reach. The bridge seldom exports either pose because it starts
# during the fade. A close, visibly abrupt reappearance is itself a tell.
_CLOSE = 200.0
_DISTANT = 300.0
_TRACK_FOR = 0.65
_MAX_STEP = 0.20
_JUMP = 100.0
# He takes 0.2 s to fade in, so nobody answers the first look. The blade is
# out from about 0.35 to 0.55 s after his return, and a dash protects from
# 0.05 to 0.29 s after its press: pressed later it covers more of that.
ANSWER_AFTER = 0.08
DASH_AFTER = 0.18
DASH_UNTIL = 0.32
ANSWER_FOR = 0.55
# His stab carries him on. That is no second return: his attacks are 1.4 s apart or more.
_SAME_STAB = 1.0
# The far corners of the blade reach about 233 units from its owner.
CLEAR_LANDING = 270.0
# The three darts are launched 0.2 s apart and each waits 0.1 s before
# travelling. Keep to one side until the last dart can have passed.
_LAST_DART, _DART_SPEED, _DART_MARGIN = 0.5, 3000.0, 0.08
_DARTS_AFTER_FIRE = 0.88  # at most
_DARTS_AFTER_RETURN = 1.25
DART_CROSSING = 65.0  # dart width plus room for the hero and a margin
DART_WALK_AFTER = 0.08  # use the first look to release the cast and keep closing


@dataclass
class Volley:
    began: float
    across: tuple[float, float]
    fired: float | None = None
    firing_look: tuple[float, float] | None = None
    side: int = 0

    def active(self, now, distance):
        if self.fired is None:
            return now - self.began < _DARTS_AFTER_RETURN
        passed = _LAST_DART + distance / _DART_SPEED + _DART_MARGIN
        return now - self.fired < min(_DARTS_AFTER_FIRE, passed)


class AssassinTells:
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = None
        self.previous_at = -math.inf
        self.began = None
        self.close_at = -math.inf
        self.dashed = False
        self.volley = None

    def observe(self, now, sight, hero, drawn_before):
        """Remember only a position the hero already saw in this fight."""
        if now - self.previous_at > _MAX_STEP:
            self.reset()
        before = self.previous_at
        self.previous_at = now
        if sight is None:
            self.began = None
            self.volley = None
            return

        ident, place, fired_age = sight
        last = self.last
        self.last = ident, place, now
        if self.volley is not None and self.volley.fired is None and fired_age is not None:
            fired = now - fired_age
            if fired >= self.volley.began:
                self.volley.fired = fired
                self.volley.firing_look = hero
        if last is not None and last[0] == ident and now - last[2] <= _TRACK_FOR:
            missing = last[2] < before
            moved = math.dist(last[1], place)  # a row can fail for one look while he stands
            jumped = moved > max(_JUMP, 900 * (now - before))
            distance = math.dist(place, hero)
            lunge = distance <= _CLOSE and now - self.close_at < _SAME_STAB
            if (moved > _JUMP and missing or jumped) and not lunge and drawn_before(last[1]):
                self.began = now if distance <= _CLOSE else None
                if distance <= _CLOSE:
                    self.close_at = now
                self.dashed = False
                self.volley = None
                if distance >= _DISTANT:
                    across = (hero[1] - place[1]) / distance, (place[0] - hero[0]) / distance
                    self.volley = Volley(now, across)

    def age(self, now):
        if self.began is None or not ANSWER_AFTER <= now - self.began < ANSWER_FOR:
            return None
        return now - self.began
