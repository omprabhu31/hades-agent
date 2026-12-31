"""Answer the Tartarus assassin's close reappearance (handoff 394)."""

import math

ROOM = "A_MiniBoss03"
ENEMY = "WretchAssassinMiniboss"

# A stab begins with a teleport behind the hero. Darts start well outside
# sword reach. The bridge seldom exports either pose because it starts
# during the fade. A close, visibly abrupt reappearance is itself a tell.
_CLOSE = 200.0
_TRACK_FOR = 0.65
_MAX_STEP = 0.20
_JUMP = 100.0
# Let go of the sword on recognition. The first contact in the recorded
# stabs was about three decisions away, so dash on the next decision.
DASH_AFTER = 0.08
DASH_UNTIL = 0.22
ANSWER_FOR = 0.40
# The far corners of the blade reach about 233 units from its owner.
CLEAR_LANDING = 270.0


class StabTell:
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = None
        self.previous_at = -math.inf
        self.began = None
        self.dashed = False

    def observe(self, now, sight, hero, drawn_before):
        """Remember only a position the hero already saw in this fight."""
        if now - self.previous_at > _MAX_STEP:
            self.reset()
        before = self.previous_at
        self.previous_at = now
        if sight is None:
            self.began = None
            return

        ident, place = sight
        last = self.last
        self.last = ident, place, now
        if math.dist(place, hero) > _CLOSE:
            return
        if last is not None and last[0] == ident and now - last[2] <= _TRACK_FOR:
            missing = last[2] < before
            jumped = math.dist(last[1], place) > max(_JUMP, 900 * (now - before))
            if (missing or jumped) and drawn_before(last[1]):
                self.began, self.dashed = now, False

    def age(self, now):
        if self.began is None or now - self.began >= ANSWER_FOR:
            return None
        return now - self.began
