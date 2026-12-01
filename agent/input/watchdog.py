"""Detect lost input during active combat and attempt bounded recovery."""

import math

from .controller import InputStopped


# The bridge emits one observation per 0.05 game seconds. Allow 2.5 seconds
# for a dodge, attack animation or brief interruption before trying recovery.
DETECT_FRAMES = 50
RETRY_FRAMES = 40  # Two game seconds after each recovery attempt.
# A new press or heading needs time to show a fire or a turn before it counts
# as unanswered; otherwise a press after a long idle stretch would trip the
# check on the next frame. One game second covers a sword swing's wind-up.
CHALLENGE_FRAMES = 20
MAX_GAP_FRAMES = 10  # A skipped transition or long observation gap breaks the evidence.
# Hits nudge a frozen hero by 0.2-1.6 units each (live032n A_Combat02, frames
# 829721-830263: 2.7 units in total over 27 s and eleven hits), while walking
# moves it 28-36 units per frame and its first frame of motion 5.4. Measured
# from where the stall began, 8 units ignores knockback and still sees a walk
# within two frames.
POSE_TOLERANCE = 8.0
COMBAT_BUTTONS = frozenset({"attack", "special", "cast", "dash", "call"})
# Only fires that a button press causes are a response. The hero's fire ledger
# also holds automatic fires with no input: RubbleFall (RoomPresentation.lua
# fires it from the hero), Death Defiance's LastStandMetaUpgradeShield,
# HeroTouchdown, AresKillBuff, DeathAreaWeakenAphrodite, EncounterStartBuff,
# and boon add-ons such as ChainLightning (on damage). An allow-list keeps a
# new automatic fire from masking a freeze. Cast is RangedWeapon, dash
# RushWeapon (RamWeapon with a keepsake) (WeaponSets.lua HeroRushWeapons,
# HeroRangedWeapons), and a call is a god's *ShoutWeapon.
INPUT_FIRES = frozenset({"RangedWeapon", "RushWeapon", "RamWeapon"})
# Attack, special and dash-strike variants of each Infernal Arm
# (WeaponSets.lua HeroWeaponSets). Names that start with the arm's stem
# (SwordWeaponArthur, SwordThrustWave) also come from its attack or special.
WEAPON_FIRES = {
    "SwordWeapon": ("SwordWeapon2", "SwordWeapon3", "SwordParry", "SwordWeaponDash", "SwordWeaponWave"),
    "SpearWeapon": ("SpearWeapon2", "SpearWeapon3", "SpearWeaponSpin", "SpearWeaponSpin2", "SpearWeaponSpin3",
                    "SpearWeaponThrow", "SpearThrowImmolation", "SpearWeaponDash", "SpearWeaponThrowReturn",
                    "SpearWeaponThrowInvisibleReturn"),
    "ShieldWeapon": ("ShieldWeaponRush", "ShieldThrow", "ShieldWeaponDash", "ChaosShieldThrow", "ShieldThrowDash"),
    "BowWeapon": ("BowSplitShot", "BowWeaponDash", "ChargeBowWeapon1", "MaxChargeBowWeapon", "BowWeapon2"),
    "FistWeapon": ("FistWeapon2", "FistWeapon3", "FistWeapon4", "FistWeapon5", "FistWeaponSpecial",
                   "FistWeaponDash", "FistWeaponSpecialDash", "FistWeaponLandAreaAttack"),
    "GunWeapon": ("GunGrenadeToss", "GunBombWeapon", "GunWeaponDash", "SniperGunWeapon", "SniperGunWeaponDash"),
}
# Arms whose attack fires again and again while the button stays held, so a
# held attack keeps asking for a visible response. PlayerWeapons.sjson marks
# Shield, Fist and Gun FullyAutomatic without FireOnRelease. The sword is
# included on the lead's account that its combo repeats while held (its
# sjson entry says FullyAutomatic = false; unverified live, see handoff 049).
# Bow and Spear charge while held and fire on release or only after a charge,
# so holding them is not a request for a fire.
REPEATS_WHEN_HELD = frozenset({"SwordWeapon", "ShieldWeapon", "FistWeapon", "GunWeapon"})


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
        self._held_attack = False
        self._clear_window()

    def _clear_window(self):
        self._since = None
        self._anchor = None
        self._world_active = False
        self._directions = set()
        self._pressed = False
        self._challenged_at = None

    def send(self, action, message, *, event="action"):
        if self._previous is not None:
            self.check(message, recover=False)
        self.controller.apply(action)
        frame = message.frame
        self.log(event, frame=frame, movement=action.movement,
                 buttons=sorted(action.buttons), aim=action.aim)
        sample = _sample(message)
        if sample is None:
            self.reset()
            return
        buttons = action.buttons & COMBAT_BUTTONS
        if not (action.movement or buttons):
            self._held_attack = False  # applying it released the attack
            # A neutral decision asks for nothing, so it is neither evidence
            # nor a response; the window and any recovery stage carry on
            # (review: resetting here let a policy that idles between
            # requests hide a freeze for its whole length).
            return
        if self._since is None:
            self._since = frame
            self._anchor = sample[2]
        if action.movement:
            self._directions.add(action.movement)
        previous_buttons = self._action.buttons if self._action is not None else frozenset()
        # A press the HUD shows cannot fire (no cast ammo, no call pip) gets
        # no visible response, so it does not challenge the input path.
        self._pressed |= bool(_usable(buttons - previous_buttons, sample))
        # An attack held on an arm that repeats while held asks for a fire on
        # every swing, so it challenges the input path again after each
        # response (review round 3: holding one heading and the attack after
        # a first response never challenged, so a freeze was missed).
        held = "attack" in buttons and sample[7] in REPEATS_WHEN_HELD
        if self._challenged_at is None and (self._pressed or len(self._directions) > 1
                                            or held and self._held_attack):
            self._challenged_at = frame
        self._held_attack = held
        self._action = action
        if self._previous is None:
            self._previous = sample

    def check(self, message, *, recover=True):
        """Check a post-action frame. Return a stop reason when recovery fails."""
        sample = _sample(message)
        previous = self._previous
        if previous is None:
            return None  # nothing requested since the last reset or refocus
        if sample is None or previous[1] != sample[1] or sample[0] < previous[0]:
            self.reset()  # a hidden scene or another room starts afresh
            return None
        self._previous = sample
        if sample[0] - previous[0] > MAX_GAP_FRAMES:
            # A long gap in the same fight breaks the evidence, but not the
            # recovery already under way (review round 3): the next request
            # opens a new window at the current stage.
            self._clear_window()
            return None
        if self._since is None:
            return None  # nothing requested since the gap
        frame, room, pose, fire, enemies, hp, _, _ = sample
        _, _, _, old_fire, old_enemies, old_hp, _, _ = previous
        if _moved(self._anchor, pose) or (fire is not None and (old_fire is None or fire > old_fire)):
            if self._stage:
                self.log("recovered", frame=frame, room=room)
            self._stage = 0
            self._clear_window()
            self._since, self._anchor = frame, pose
            if self._action.movement:
                self._directions.add(self._action.movement)
            return None
        # Some enemies attack from a fixed position once in range. A recovery
        # stage was entered on this evidence, so it carries over to the later
        # stages; otherwise one hit against stationary enemies could start a
        # re-sync that never escalates (review round 3).
        self._world_active |= bool(self._stage) or (
            hp is not None and old_hp is not None and hp < old_hp
            or any(enemy in old_enemies and old_enemies[enemy] != xy for enemy, xy in enemies.items()))
        # Holding one heading into a wall can leave the hero facing that way.
        # A new combat press or a second requested heading makes this a probe
        # of input response, even if movement in the first heading was blocked.
        limit = RETRY_FRAMES if self._stage else DETECT_FRAMES
        if (not recover or frame - self._since < limit or not self._world_active
                or self._challenged_at is None or frame - self._challenged_at < CHALLENGE_FRAMES):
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
            # Forced activation would undo a human who switched away from
            # Hades since the last apply, so their override is checked first
            # and raises InputStopped like any other (review round 3).
            self.controller.ensure_safe()
            try:
                target = self.focus()
            except InputStopped as exc:
                self.log("refocus", frame=frame, room=room, error=str(exc))
                return self._stop(frame, room, f"refocus failed: {exc}")
            self.log("refocus", frame=frame, room=room, target=target)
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


def _moved(anchor, pose):
    # No anchor means no request is waiting for a response yet.
    return anchor is not None and (pose[2] != anchor[2]
                                   or math.dist(pose[:2], anchor[:2]) > POSE_TOLERANCE)


def _usable(buttons, sample):
    ammo = sample[6]
    if ammo.get("cast") is not None and ammo["cast"] <= 0:
        buttons = buttons - {"cast"}
    if ammo.get("call") is not None and ammo["call"] < 1:
        buttons = buttons - {"call"}
    return buttons


def _sample(message):
    obs = message.data.get("obs") or {}
    room = obs.get("room") or {}
    hero = obs.get("hero") or {}
    pose = (hero.get("x"), hero.get("y"), hero.get("angle"))
    if (not room.get("combat") or hero.get("dead") or hero.get("petrified")
            or obs.get("loading") or obs.get("screens") or obs.get("boonMenu")
            or obs.get("screen") not in (None, "InGameUI") or None in pose):
        return None
    # Weapon activations are visible outcomes. `fire` is the newest ID in the
    # rolling ledger among input-driven fires, so an expired entry or an
    # automatic fire is not a response.
    equipped = hero.get("weapon")
    fires = (message.data.get("info") or {}).get("heroFires") or ()
    fire = max((row["id"] for row in fires if row.get("id") is not None
                and _input_fire(row.get("weapon"), equipped)), default=None)
    enemies = {row["id"]: (row["x"], row["y"]) for row in obs.get("enemies") or ()
               if all(row.get(field) is not None for field in ("id", "x", "y"))}
    shown = obs.get("hud") is not False
    hp = hero.get("hp") if shown else None
    # Ammo and call pips as the HUD draws them; unknown when it is hidden.
    ammo = {"cast": hero.get("castAmmo") if shown else None,
            "call": hero.get("callPips") if shown else None}
    return message.frame, (room.get("name"), room.get("depth")), pose, fire, enemies, hp, ammo, equipped


def _input_fire(name, equipped):
    if not isinstance(name, str):
        return False
    if name in INPUT_FIRES or name.endswith("ShoutWeapon"):
        return True
    # Unknown equipped arm: accept any arm's fires rather than miss a response.
    arms = (equipped,) if equipped in WEAPON_FIRES else tuple(WEAPON_FIRES)
    return any(name == arm or name in WEAPON_FIRES[arm] or name.startswith(arm.removesuffix("Weapon"))
               for arm in arms)
