"""Detect lost input during active combat and attempt bounded recovery."""

from .controller import InputStopped


# The bridge emits one observation per 0.05 game seconds. Allow 2.5 seconds
# for a dodge, attack animation or brief interruption before trying recovery.
DETECT_FRAMES = 50
RETRY_FRAMES = 40  # Two game seconds after each recovery attempt.
MAX_GAP_FRAMES = 10  # A skipped transition or long observation gap breaks the evidence.
COMBAT_BUTTONS = frozenset({"attack", "special", "cast", "dash", "call"})
AUTOMATIC_FIRES = frozenset({"DeathDefiance", "LastStandMetaUpgradeShield"})


class CombatInputWatchdog:
    """Track the response to submitted actions, independently of the policy."""

    def __init__(self, controller, focus, log):
        self.controller = controller
        self.focus = focus
        self.log = log
        self.reset()

    def reset(self):
        self._stage = 0
        self._action = None
        self._previous = None
        self._clear_window()

    def _clear_window(self):
        self._since = None
        self._world_active = False
        self._directions = set()
        self._pressed = False

    def send(self, action, message, *, event="action"):
        if self._previous is not None:
            self.check(message, recover=False)
        self.controller.apply(action)
        frame = message.frame
        self.log(event, frame=frame, movement=action.movement,
                 buttons=sorted(action.buttons), aim=action.aim)
        sample = _sample(message)
        buttons = action.buttons & COMBAT_BUTTONS
        if sample is None or not (action.movement or buttons):
            self.reset()
            return
        if self._since is None:
            self._since = frame
        if action.movement:
            self._directions.add(action.movement)
        previous_buttons = self._action.buttons if self._action is not None else frozenset()
        self._pressed |= bool(buttons - previous_buttons)
        self._action, self._previous = action, sample

    def check(self, message, *, recover=True):
        """Check a post-action frame. Return a stop reason when recovery fails."""
        sample = _sample(message)
        previous = self._previous
        if sample is None or previous is None or not _continuous(previous, sample):
            self.reset()
            return None
        frame, room, pose, fire, enemies, hp = sample
        _, _, old_pose, old_fire, old_enemies, old_hp = previous
        self._previous = sample
        if pose != old_pose or (fire is not None and (old_fire is None or fire > old_fire)):
            if self._stage:
                self.log("recovered", frame=frame, room=room)
            self._stage = 0
            self._clear_window()
            self._since = frame
            if self._action.movement:
                self._directions.add(self._action.movement)
            return None
        # Some enemies attack from a fixed position once in range.
        self._world_active |= (hp is not None and old_hp is not None and hp < old_hp
                               or any(enemy in old_enemies and old_enemies[enemy] != xy
                                      for enemy, xy in enemies.items()))
        # Holding one heading into a wall can leave the hero facing that way.
        # A new combat press or a second requested heading makes this a probe
        # of input response, even if movement in the first heading was blocked.
        challenged = self._pressed or len(self._directions) > 1
        limit = RETRY_FRAMES if self._stage else DETECT_FRAMES
        if not recover or frame - self._since < limit or not (self._world_active and challenged):
            return None

        self.controller.release_all()
        if self._stage == 0:
            self.log("resync", frame=frame, room=room)
            self._stage = 1
            action = self._action
            self._action = None
            self._clear_window()
            self.send(action, message, event="resync_action")
        elif self._stage == 1:
            self.log("refocus", frame=frame, room=room)
            try:
                self.focus()
            except InputStopped as exc:
                return self._stop(frame, room, f"refocus failed: {exc}")
            # Resume on the next normal decision, after the environment has
            # checked the scene again. No held inputs during window activation.
            self._stage = 2
            self._action = self._previous = None
            self._clear_window()
        else:
            return self._stop(frame, room, "no response after controller re-sync and window refocus")
        return None

    def _stop(self, frame, room, reason):
        message = f"Combat input lost in {room[0]} at frame {frame}: {reason}"
        self.log("input_lost", frame=frame, room=room, reason=message)
        return message


def _continuous(previous, sample):
    return previous[1] == sample[1] and 0 <= sample[0] - previous[0] <= MAX_GAP_FRAMES


def _sample(message):
    obs = message.data.get("obs") or {}
    room = obs.get("room") or {}
    hero = obs.get("hero") or {}
    pose = (hero.get("x"), hero.get("y"), hero.get("angle"))
    if (not room.get("combat") or hero.get("dead") or hero.get("petrified")
            or obs.get("loading") or obs.get("screens") or obs.get("boonMenu")
            or obs.get("screen") not in (None, "InGameUI") or None in pose):
        return None
    # Weapon activations are visible outcomes. The rolling ledger provides
    # their IDs, so an expired entry or an automatic revive is not a response.
    fires = (message.data.get("info") or {}).get("heroFires") or ()
    fire = max((row["id"] for row in fires if row.get("id") is not None
                and row.get("weapon") not in AUTOMATIC_FIRES), default=None)
    enemies = {row["id"]: (row["x"], row["y"]) for row in obs.get("enemies") or ()
               if all(row.get(field) is not None for field in ("id", "x", "y"))}
    hp = hero.get("hp") if obs.get("hud") is not False else None
    return message.frame, (room.get("name"), room.get("depth")), pose, fire, enemies, hp
