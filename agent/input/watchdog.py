"""Detect lost input during active combat and attempt bounded recovery."""

import math

from .controller import Action, InputOverride, InputStopped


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
# He faces the way he is told to walk, also against a wall. When the game missed
# the release of a key, its opposite cancels: he then keeps facing another way
# whatever is ordered. In live140 about half a second of input was lost, with
# the release of "up" in it: "down" then did nothing, and lava and the Hydra took
# all his health and three Death Defiances, while dashes and burns passed for
# responses (handoff 383). An attack or a cast turns him to its aim for a moment
# only.
FACING = {"right": 0, "up_right": 27, "up": 90, "up_left": 153, "left": 180, "down_left": 207, "down": 270,
          "down_right": 333}
FACING_TOLERANCE = 40.0
STUCK_KEY_FRAMES = 24  # 1.2 game seconds; recorded play without a stuck key stays below (handoff 383)
COMBAT_BUTTONS = frozenset({"attack", "special", "cast", "dash", "call"})
# Only fires that a button press causes are a response. The hero's fire ledger
# also holds automatic fires with no input: RubbleFall (RoomPresentation.lua
# fires it from the hero), Death Defiance's LastStandMetaUpgradeShield,
# HeroTouchdown, AresKillBuff, DeathAreaWeakenAphrodite, EncounterStartBuff,
# and boon add-ons such as ChainLightning (on damage). An explicit allow-list
# keeps a new automatic fire from masking a freeze. Dash is RushWeapon
# (RamWeapon with a keepsake, WeaponSets.lua HeroRushWeapons;
# RushWeaponGilgamesh, WeaponData.lua CompleteObjectivesOnFire), a call is a
# god's *ShoutWeapon, and a companion's NPC_*_Assist is fired from the hero
# only by the Assist press (AssistScripts.lua DoAssist).
RUSH_FIRES = frozenset({"RushWeapon", "RamWeapon", "RushWeaponGilgamesh"})
# The cast. UnloadAmmoThread (Powers.lua) also fires it from the hero when a
# Beowulf-loaded shield hits, after the press that threw or rushed, so a cast
# fire answers only a window that requested a cast (review round 4).
# The Hera and Beowulf aspects swap the cast press to a loading weapon
# (LoadAmmoApplicator, SelfLoadAmmoApplicator; TraitData.lua), which fires
# from the hero on that press (review round 5).
CAST_FIRES = frozenset({"RangedWeapon", "LoadAmmoApplicator", "SelfLoadAmmoApplicator"})
# Fires each Infernal Arm makes from an attack, special or dash-strike press:
# its WeaponSets.lua HeroWeaponSets variants plus add-ons that fire with one
# of them (TraitData.lua AddOnFireWeapons, PlayerWeapons.sjson AddOnFire and
# SwapOnFire, Powers.lua OnWeaponFired/OnWeaponCharge functions). Left out
# as automatic: SpearThrowImmolation (SpearImmolationThread, on a timer),
# SpearWeaponThrowInvisibleReturn (RemoveSpearBase cleanup),
# GunBombImmolation (every 0.5 s while a Lucifer bomb lives), GunBombWeapon
# (fired from the hero by GunBombDetonate when a bomb dies; review round 5),
# FistDetonationWeapon (a delayed Maim detonation), FistKillNova,
# FistKillBuff, GunReloadSelf, ShieldRevengeEmpower, ShieldBarrier and
# ShieldThrowEmpowerApplicator (on a bounce). Names that appear only in
# ObjectiveData (SwordWeaponArthur, FistWeaponGilgamesh) are kept so that an
# aspect variant still counts.
WEAPON_FIRES = {
    "SwordWeapon": ("SwordWeapon", "SwordWeapon2", "SwordWeapon3", "SwordParry", "SwordWeaponDash",
                    "SwordWeaponWave", "SwordWeaponArthur",
                    "SwordThrustWave",        # AddOnFire of the attack (SwordThrustWaveTrait)
                    "SwordNovaWave",          # AddOnFire of SwordParry (SwordSecondaryWaveTrait)
                    "ConsecrationField",      # AddOnFire of SwordParry (Aspect of Arthur)
                    "SwordSpecialMiniDash"),  # SwordParry charge (SwordBlinkTrait)
    "SpearWeapon": ("SpearWeapon", "SpearWeapon2", "SpearWeapon3", "SpearWeaponSpin", "SpearWeaponSpin2",
                    "SpearWeaponSpin3", "SpearWeaponThrow", "SpearWeaponDash",
                    "SpearWeaponThrowReturn",  # SwapOnFire of the throw: the recall press
                    "SpearRushWeapon"),        # Achilles: the second special press
    "ShieldWeapon": ("ShieldWeapon", "ShieldWeaponRush", "ShieldThrow", "ShieldWeaponDash", "ChaosShieldThrow",
                     "ShieldThrowDash"),
    "BowWeapon": ("BowWeapon", "BowSplitShot", "BowWeaponDash", "ChargeBowWeapon1", "MaxChargeBowWeapon",
                  "BowWeapon2",
                  "BowAreaRepulse"),  # AddOnFire of the attack (BowBondBoostTrait)
    "FistWeapon": ("FistWeapon", "FistWeapon2", "FistWeapon3", "FistWeapon4", "FistWeapon5", "FistWeaponSpecial",
                   "FistWeaponDash", "FistWeaponSpecialDash", "FistWeaponLandAreaAttack", "FistWeaponGilgamesh",
                   "FistNovaWave",         # AddOnFire of the special (FistSpecialWaveTrait)
                   "FistSpecialMiniDash",  # special fired (FistTeleportSpecialTrait)
                   "FistSpecialVacuum"),   # special charge (CheckVacuumNearbyEnemy)
    "GunWeapon": ("GunWeapon", "GunGrenadeToss", "GunWeaponDash", "SniperGunWeapon",
                  "SniperGunWeaponDash",
                  "GunSlowWeapon", "GunVulnerabilityWeapon"),  # AddOnFire of the grenade (GunSlowGrenade)
}
# Arms whose attack fires again and again while the button stays held, so a
# held attack keeps asking for a visible response. PlayerWeapons.sjson marks
# Fist and Gun FullyAutomatic without FireOnRelease, and no trait turns that
# off (FistHeavyAttackTrait's FullyAutomatic = false is commented out; the
# Lucifer beam keeps a 0.13 s Cooldown and RefreshProjectileOnFire). Left out
# (review round 4):
# - Sword: FullyAutomatic = false and ForceReleaseOnSwap = true, so a held
#   attack swings once. Holding it caused repeated false re-syncs.
# - Shield: a held attack charges a Bull Rush that fires on release.
# - Bow and Spear charge while held and fire on release or after a charge.
REPEATS_WHEN_HELD = frozenset({"FistWeapon", "GunWeapon"})
# Flurry Slash makes the sword's first two strikes FullyAutomatic, loops the
# second into the first and turns ForceReleaseOnSwap off (TraitData.lua
# SwordTwoComboTrait), so a held sword attack repeats with it. The boon is on
# the HUD's trait tray. Aspect of Arthur (SwordConsecrationTrait) also sets
# FullyAutomatic but keeps ForceReleaseOnSwap = true, so it is left out.
REPEATING_SWORD_TRAITS = frozenset({"SwordTwoComboTrait"})


class FacingCheck:
    """Notice that he keeps facing away from every heading he is given."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._since = self._last = None

    def update(self, frame, movement, angle):
        """`angle` is his facing at `frame`, after `movement` was ordered.
        True once it has been wrong for STUCK_KEY_FRAMES on end."""
        if (movement is None or self._last is not None and not 0 <= frame - self._last <= MAX_GAP_FRAMES
                or abs((angle - FACING[movement] + 180) % 360 - 180) <= FACING_TOLERANCE):
            self.reset()
            return False
        self._last = frame
        if self._since is None:
            self._since = frame
        if frame - self._since < STUCK_KEY_FRAMES:
            return False
        self.reset()
        return True


class CombatInputWatchdog:
    """Track the response to submitted actions, independently of the policy.

    Its hidden fire evidence is for input recovery. The environment marks
    recovery steps so PPO excludes them from optimisation.
    """

    @property
    def recovering(self):
        return self._stage != 0 or self.freed_keys

    def __init__(self, controller, focus, log):
        self.controller = controller
        self.focus = focus
        self.log = log
        self._facing = FacingCheck()
        self.reset()

    def reset(self):
        self._facing.reset()
        self.freed_keys = False  # the last check released everything and pressed the movement keys
        self._ordered = None  # the last heading asked for, also when it was a pulse
        self._stage = 0
        self._applied = None  # the action the controller holds now, neutral or not
        self._previous = None
        self._held_attack = False
        self._clear_window()

    def _clear_window(self):
        self._since = None
        self._anchor = None
        self._world_active = False
        self._directions = set()
        self._pressed = False
        self._cast = False  # a usable cast was requested in this window
        self._challenged_at = None

    def send(self, action, message, *, event="action", pulse=None, reason=None, spent=None):
        self.freed_keys = False
        if self._previous is not None:
            self.check(message, recover=False)
        parts = None if spent is None else spent()  # read before the keys: a pulse holds them for a while
        if pulse is None:
            self.controller.apply(action)
        else:
            pulse(action)  # Release before logging or running another check.
        frame = message.frame
        fields = {"frame": frame, "movement": action.movement,
                  "buttons": sorted(action.buttons), "aim": action.aim}
        if reason is not None:
            branch, ident, hold = reason
            fields["escape"] = {"branch": branch, "id": ident, "hold": hold}
        if parts is not None:
            # Seconds the caller thought, this step waited for a (settled) frame, it then took until
            # the keys, and the last step waited for its frames (handoff 238).
            fields["spent"] = [None if part is None else round(part, 3) for part in parts[:4]]
            if parts[4:] and parts[4] is not None:
                fields["thought_cpu"] = round(parts[4], 3)  # of the first, its own computing (handoff 323)
        self.log(event, **fields)
        self._ordered = action.movement
        applied = action if pulse is None else Action()
        # Presses are measured against what the controller held until now, so
        # a release by a neutral decision makes the next request a new press
        # (review round 4).
        previous_buttons = self._applied.buttons if self._applied is not None else frozenset()
        self._applied = applied
        sample = _sample(message)
        if sample is None:
            self.reset()
            self._applied = applied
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
        # A press the HUD shows cannot fire (no cast ammo, no call pip) gets
        # no visible response, so it does not challenge the input path.
        self._pressed |= bool(_usable(buttons - previous_buttons, sample))
        # Only a fresh press asks for a cast fire. A cast held across
        # decisions does not, or a delayed Beowulf unload after a later
        # window opened would answer it (review round 5).
        self._cast |= "cast" in _usable((buttons - previous_buttons) & {"cast"}, sample)
        # An attack held on an arm that repeats while held asks for a fire on
        # every swing, so it challenges the input path again after each
        # response (review round 3: holding one heading and the attack after
        # a first response never challenged, so a freeze was missed).
        held = "attack" in buttons and sample[7]
        if self._challenged_at is None and (self._pressed or len(self._directions) > 1
                                            or held and self._held_attack):
            self._challenged_at = frame
        self._held_attack = held
        if self._previous is None:
            self._previous = sample

    def release_pulse(self, frame):
        """End a timed step without giving re-sync permission to hold it."""
        self.controller.release_all()
        self._applied = Action()
        self._held_attack = False
        self.log("pulse_release", frame=frame)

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
        if recover and self._facing.update(sample[0], self._ordered, sample[2][2]):
            # The game holds a key that this class has released: free them all,
            # as after a pause. The next decision presses its own again. The
            # steps below go on from where they were: if this does not help,
            # they must still come to the refocus and the stop.
            self.log("stuck_key", frame=sample[0], room=sample[1], movement=self._ordered, facing=sample[2][2])
            self.controller.resync()
            self._applied = Action()  # nothing is held now
            self._held_attack = False
            self.freed_keys = True
            return None
        if self._since is None:
            return None  # nothing requested since the gap
        frame, room, pose, fires, enemies, hp, _, _ = sample
        _, _, _, old_fires, old_enemies, old_hp, _, _ = previous
        if _moved(self._anchor, pose) or _fired(fires[0], old_fires[0]) or (
                self._cast and _fired(fires[1], old_fires[1])):
            if self._stage:
                self.log("recovered", frame=frame, room=room)
            self._stage = 0
            self._clear_window()
            self._since, self._anchor = frame, pose
            if self._applied.movement:
                self._directions.add(self._applied.movement)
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

        if self._stage == 0:
            action = self._applied
            if not (action.movement or action.buttons & COMBAT_BUTTONS):
                # The policy has let go of everything. Replaying an older
                # request would press a button it already released, so the
                # re-sync waits for a current request (review round 4).
                return None
            self.controller.release_all()
            self._applied = None  # released: the replay is a fresh press
            self.log("resync", frame=frame, room=room)
            self._stage = 1
            self._clear_window()
            # The policy checks the gauge before trying this one-shot again.
            retry = Action(movement=action.movement, aim=action.aim, buttons=action.buttons - {"call"})
            self.send(retry, message, event="resync_action")
            return None
        self.controller.release_all()
        if self._stage == 1:
            # Forced activation would undo a human who switched away from
            # Hades since the last apply, so their override is checked first
            # and raises InputStopped like any other (review round 3).
            self.controller.ensure_safe()
            try:
                target = self.focus()
            except InputOverride:
                raise
            except InputStopped as exc:
                self.log("refocus", frame=frame, room=room, error=str(exc))
                return self._stop(frame, room, f"refocus failed: {exc}")
            self.log("refocus", frame=frame, room=room, target=target)
            # Resume on the next normal decision, after the environment has
            # checked the scene again. No held inputs during window activation.
            self._stage = 2
            self._applied = self._previous = None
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


def _fired(fire, old_fire):
    return fire is not None and (old_fire is None or fire > old_fire)


def _usable(buttons, sample):
    ammo = sample[6]
    if ammo.get("cast") is not None and ammo["cast"] <= 0:
        buttons = buttons - {"cast"}
    # The bridge sends callPips only while a Call boon gives the hero a gauge
    # and the HUD is shown (AgentBridge.lua Sections.hero). With no pip on
    # screen a call press cannot fire (review round 4).
    if ammo.get("call") is None or ammo["call"] < 1:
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
    # Weapon activations are visible outcomes. Each entry of `fires` is the
    # newest ID in the rolling ledger among input-driven fires (attack,
    # special, dash, call, assist) and among cast fires, so an expired entry
    # or an automatic fire is not a response.
    equipped = hero.get("weapon")
    ledger = (message.data.get("info") or {}).get("heroFires") or ()
    rows = [row for row in ledger if row.get("id") is not None]
    fires = (max((row["id"] for row in rows if _input_fire(row.get("weapon"), equipped)), default=None),
             max((row["id"] for row in rows if row.get("weapon") in CAST_FIRES), default=None))
    enemies = {row["id"]: (row["x"], row["y"]) for row in obs.get("enemies") or ()
               if all(row.get(field) is not None for field in ("id", "x", "y"))}
    shown = obs.get("hud") is not False
    hp = hero.get("hp") if shown else None
    # Ammo and call pips as the HUD draws them; unknown when it is hidden.
    ammo = {"cast": hero.get("castAmmo") if shown else None,
            "call": hero.get("callPips") if shown else None}
    return message.frame, (room.get("name"), room.get("depth")), pose, fires, enemies, hp, ammo, \
        _repeats_when_held(equipped, hero.get("traits") if shown else None)


def _repeats_when_held(equipped, tray):
    if equipped in REPEATS_WHEN_HELD:
        return True
    # The sword repeats only with a boon the HUD's tray shows; a hidden tray
    # is unknown, so it does not count.
    return equipped == "SwordWeapon" and any(
        isinstance(row, dict) and row.get("name") in REPEATING_SWORD_TRAITS for row in tray or ())


def _input_fire(name, equipped):
    if not isinstance(name, str):
        return False
    if name in RUSH_FIRES or name.endswith("ShoutWeapon") or (
            name.startswith("NPC_") and name.endswith("_Assist")):
        return True
    # Unknown equipped arm: accept any arm's fires rather than miss a response.
    arms = (equipped,) if equipped in WEAPON_FIRES else tuple(WEAPON_FIRES)
    return any(name in WEAPON_FIRES[arm] for arm in arms)
