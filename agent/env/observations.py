"""Fixed-size observation encoding using the bridge's visible fields."""

import math
from dataclasses import dataclass
from collections import deque

import numpy as np

from .actions import ATTACK, DASH, SPECIAL
from .camera_view import CueView

POSITION_SCALE = 1000.0  # world units per normalised unit, clipped to the Box bounds
MAX_ENEMIES = 8
MAX_TRAPS = 4
MAX_BREAKABLES = 8

HERO_FIELDS = ("hp_fraction", "cast_ammo", "last_stands", "call_pips")
ENEMY_FIELDS = ("dx", "dy", "distance", "hpFrac", "armorFrac", "shields", "boss", "elite", "present")
TRAP_FIELDS = ("dx", "dy", "disabled", "present")
BREAKABLE_FIELDS = ("dx", "dy", "present")
BASE_SIZE = (
    len(HERO_FIELDS)
    + MAX_ENEMIES * len(ENEMY_FIELDS)
    + MAX_TRAPS * len(TRAP_FIELDS)
    + MAX_BREAKABLES * len(BREAKABLE_FIELDS)
    + 1  # combat active
)

# History features (task 009). Behaviour cloning reached only ~40% movement
# accuracy because the teacher's choices depend on recent motion and button
# history that a single frame does not show. Everything here is visible to a
# player: facing and motion on screen, the HP bar dropping, their own inputs.
ACTION_SIZES = (9, 5, 8)          # movement, button, aim (agent.env.actions)
PREVIOUS_ACTIONS = 2
ATTACK_HISTORY_STEPS = 4         # an attack edge in any of these steps blocks a five-step repeat
# The teacher waits 8 decisions between reflex dashes (it plans with one
# charge, 0.74 s recharge). Without this the student saw only two previous actions, so the
# teacher's cooldown made identical inputs carry DASH or IDLE labels (review).
DASH_HISTORY_STEPS = 8
SPECIAL_HISTORY_STEPS = 9
# Motion is measured per bridge frame (0.05 s of game time), not per decision:
# decisions are ~2 frames apart in BC data, 2-3 live at speed 1 and ~6 at speed
# 3 (review 012). With 50 units/frame, a 2-frame step gives the old values.
VELOCITY_PER_FRAME = 50.0         # world units per frame per normalised unit
TRAIL_FRAMES = 12                 # 0.6 s window for the "am I stuck?" travel feature
DEFAULT_FRAME_STEP = 2            # assumed spacing when callers pass no frame number
FRAME_SECONDS = 0.05              # nominal game time per bridge frame, for the cue filter
HISTORY_SIZE = (
    2                              # facing sin, cos
    + 2                            # hero velocity dx, dy
    + 1                            # hero travel over the trail window
    + 1                            # recency of the last HP drop
    + PREVIOUS_ACTIONS * sum(ACTION_SIZES)
    + MAX_ENEMIES * 2              # velocity of each enemy slot
    + 1                            # recency of the hero's last dash press
    + 1                            # recency of the hero's last special press
    + 1                            # recency of the hero's last attack press
)
# Enemy attacks (task 014): which of the visible enemy and trap slots just
# attacked (the swing or shot is drawn on the attacker). Projectile launches are
# logging-only until a drawn cue can be verified (review 016). Kept as a
# separate block so the base layout is stable.
ATTACK_MEMORY_S = 2.0             # matches the mod's AttackMemory (seconds of world time)
ATTACK_SIZE = MAX_ENEMIES + MAX_TRAPS
HISTORY_START = BASE_SIZE + ATTACK_SIZE

WEAPON_NAMES = ("SwordWeapon", "BowWeapon", "ShieldWeapon", "SpearWeapon", "FistWeapon", "GunWeapon")
HAZARD_CLASSES = ("pot", "fuse", "plate", "lane", "lava")
# Prefixes include the elite variants. Snakestone must precede Brimstone.
_THREAT_NAMES = (
    ("snakestone", ("HeavyRangedForked",)),
    ("brimstone", ("HeavyRanged",)),
    ("witch", ("LightRanged",)),
    ("numbskull", ("Swarmer",)),
    ("wringer", ("DisembodiedHand",)),
    ("lout", ("PunchingBagUnit",)),
    ("thug", ("HeavyMelee",)),
    ("gorgon", ("FreezeShotUnit", "HitAndRunUnit")),
    ("bomber", ("BloodlessGrenadier", "BloodlessSelfDestruct", "BloodlessPitcher")),
    ("shield_crystal", ("ShieldRanged",)),
    ("flame_wheel", ("ChariotSuicide",)),
    ("satyr", ("SatyrRanged",)),
)
THREAT_CLASSES = tuple(threat for threat, _ in _THREAT_NAMES)
HERO_CUE_FIELDS = ("lava", "poisoned", "petrified", "targeted") + WEAPON_NAMES
ENEMY_CUE_FIELDS = ("windup", "windup_age", "facing_sin", "facing_cos", "storedAmmo", "beam_fire") + THREAT_CLASSES
TRAP_CUE_FIELDS = HAZARD_CLASSES
BREAKABLE_CUE_FIELDS = HAZARD_CLASSES + ("fusing",)
INTERACTABLE_FIELDS = ("dx", "dy", "fountain", "curePool", "usePrompt")
MAX_BEAMS = 8  # one Doomstone volley
BEAM_FIELDS = ("dx", "dy", "sin", "cos", "length", "age", "active", "present")
BEAM_FIRE_MEMORY_S = 0.15
CUE_START = HISTORY_START + HISTORY_SIZE
CUE_SIZE = (
    len(HERO_CUE_FIELDS) + MAX_ENEMIES * len(ENEMY_CUE_FIELDS)
    + MAX_TRAPS * len(TRAP_CUE_FIELDS) + MAX_BREAKABLES * len(BREAKABLE_CUE_FIELDS)
    + len(INTERACTABLE_FIELDS) + MAX_BEAMS * len(BEAM_FIELDS)
)
OBSERVATION_SIZE = CUE_START + CUE_SIZE


def enemy_threat_class(enemy: dict) -> str | None:
    name = enemy.get("name") or ""
    return next((threat for threat, names in _THREAT_NAMES if name.startswith(names)), None)


def hazard_class(unit: dict) -> str | None:
    name = unit.get("name") or ""
    if unit.get("fusing") or name.startswith(("BlastCubeFused", "BloodMine", "ImpulseMine")):
        return "fuse"
    if name.startswith("Breakable"):
        return "pot"
    if name in ("SpikeTrap", "DartTrap", "AxeTrapTrigger"):
        return "plate"
    if name.startswith(("DartTrapEmitter", "AxeTrap", "ArcherTrap", "SawTrap", "SpearTrap", "SpikeCube")):
        return "lane"
    if name.startswith(("Lava", "Magma")):
        return "lava"
    return None


def hazard_breakables(obs: dict) -> list[dict]:
    """Breakable rows that are pots or fuse hazards, in the bridge's order.

    Rows without a name (logs from before the 025 mod) are kept, so old data
    encodes as it always did.
    """
    return [unit for unit in obs.get("breakables", []) if not unit.get("name") or hazard_class(unit) is not None]


UnitRow = tuple[float, float, float, dict]


def unit_position(unit: dict) -> tuple[float, float] | None:
    x, y = unit.get("x"), unit.get("y")
    if x is None or y is None:
        return None
    return x, y


def nearest_units(hero: dict, units: list[dict]) -> list[UnitRow]:
    """Return (distance, dx, dy, unit) rows. World Y increases downwards."""
    origin = unit_position(hero)
    if origin is None:
        return []
    rows = []
    for unit in units:
        location = unit_position(unit)
        if location is not None:
            dx, dy = location[0] - origin[0], location[1] - origin[1]
            rows.append((math.hypot(dx, dy), dx, dy, unit))
    # ActiveEnemies comes from a Lua hash table. Break distance ties by object ID.
    return sorted(rows, key=lambda row: (row[0], row[3].get("id", 0)))



@dataclass(frozen=True)
class BeamHazard:
    """A sampled visible line in world coordinates (world Y increases down)."""

    origin: tuple[float, float]
    angle: float  # radians, counterclockwise
    length: float
    age: float
    active: bool

    @property
    def end(self) -> tuple[float, float]:
        x, y = self.origin
        return x + self.length * math.cos(self.angle), y - self.length * math.sin(self.angle)

    def distance(self, point: tuple[float, float]) -> float:
        dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
        ux, uy = math.cos(self.angle), -math.sin(self.angle)
        along = max(0.0, min(self.length, dx * ux + dy * uy))
        return math.hypot(dx - along * ux, dy - along * uy)


def beam_hazards(obs: dict) -> list[BeamHazard]:
    """Read drawn rays only. Launch records in info.shots are never rays."""
    hero = unit_position(obs.get("hero", {}))
    if hero is None:
        return []
    beams = []
    for row in obs.get("beams") or []:
        values = [row.get(key) for key in ("x", "y", "angle", "length", "age")]
        if not all(isinstance(value, (float, int)) and math.isfinite(value) for value in values):
            continue
        x, y, angle, length, age = values
        if length > 0 and age >= 0 and row.get("phase") in ("active", "preview"):
            beams.append(BeamHazard((x, y), math.radians(angle), length, age, row["phase"] == "active"))
    return sorted(beams, key=lambda beam: (beam.distance(hero), not beam.active, beam.angle))


def recent_beam_fire(unit: dict) -> bool:
    """Whether a visible single-beam Brimstone just fired."""
    if unit.get("name") not in ("HeavyRanged", "HeavyRangedElite"):
        return False
    age = unit.get("beamFiredAgo")
    return age is not None and 0 <= age <= BEAM_FIRE_MEMORY_S


def _offset(value: float) -> float:
    return max(-1.0, min(1.0, value / POSITION_SCALE))


def _fraction(value: float | None) -> float:
    return max(0.0, min(1.0, value or 0.0))


def _count(value: float | None) -> float:
    # Compress variable pip/ammo counts into [0, 1] while preserving order.
    count = max(0.0, value or 0.0)
    return count / (1.0 + count)


def visible_hud(obs: dict) -> dict:
    """Return the hero's HUD values when it is drawn (missing flag is allowed)."""
    return {} if obs.get("hud") is False else obs.get("hero", {})


def encode_observation(obs: dict) -> np.ndarray:
    """Encode hero, eight enemies, four traps, eight breakables, then combat.

    Positions and distances are divided by POSITION_SCALE and clipped to the
    bounds. Health and armour are fractions. Counts use n / (1 + n), with
    partial call fill added to full pips first. Missing values and vacant slots
    are zero. The present bit distinguishes vacant slots from overlapping units.
    """
    hero = obs.get("hero", {})
    hud = visible_hud(obs)
    max_hp = hud.get("maxHp") or 0
    hp_fraction = (hud.get("hp") or 0) / max_hp if max_hp > 0 else 0
    call_pips = (hud.get("callPips") or 0) + (hud.get("callPipPartial") or 0)
    vector = np.zeros(BASE_SIZE, dtype=np.float32)
    vector[:len(HERO_FIELDS)] = (
        _fraction(hp_fraction), _count(hud.get("castAmmo")), _count(hud.get("lastStands")), _count(call_pips),
    )
    offset = len(HERO_FIELDS)
    for index, (distance, dx, dy, enemy) in enumerate(nearest_units(hero, obs.get("enemies", []))[:MAX_ENEMIES]):
        start = offset + index * len(ENEMY_FIELDS)
        vector[start:start + len(ENEMY_FIELDS)] = (
            _offset(dx), _offset(dy), _offset(distance), _fraction(enemy.get("hpFrac")),
            _fraction(enemy.get("armorFrac")), _count(enemy.get("shields")),
            bool(enemy.get("boss")), bool(enemy.get("elite")), 1,
        )
    offset += MAX_ENEMIES * len(ENEMY_FIELDS)
    for index, (_, dx, dy, trap) in enumerate(nearest_units(hero, obs.get("traps", []))[:MAX_TRAPS]):
        start = offset + index * len(TRAP_FIELDS)
        vector[start:start + len(TRAP_FIELDS)] = (_offset(dx), _offset(dy), bool(trap.get("disabled")), 1)
    offset += MAX_TRAPS * len(TRAP_FIELDS)
    for index, (_, dx, dy, _) in enumerate(nearest_units(hero, hazard_breakables(obs))[:MAX_BREAKABLES]):
        start = offset + index * len(BREAKABLE_FIELDS)
        vector[start:start + len(BREAKABLE_FIELDS)] = (_offset(dx), _offset(dy), 1)
    vector[-1] = bool(obs.get("room", {}).get("combat"))
    return vector


def _recency(seconds_ago) -> float:
    """1 = attacked just now, falling linearly to 0 at ATTACK_MEMORY_S; 0 if not recent."""
    if seconds_ago is None:
        return 0.0
    return max(0.0, 1.0 - float(seconds_ago) / ATTACK_MEMORY_S)


def encode_attacks(obs: dict) -> np.ndarray:
    """Recent attacks by the enemy and trap slots of the base frame."""
    vector = np.zeros(ATTACK_SIZE, dtype=np.float32)
    hero = obs.get("hero", {})
    for index, (_, _, _, enemy) in enumerate(nearest_units(hero, obs.get("enemies", []))[:MAX_ENEMIES]):
        vector[index] = _recency(enemy.get("firedAgo"))
    for index, (_, _, _, trap) in enumerate(nearest_units(hero, obs.get("traps", []))[:MAX_TRAPS]):
        vector[MAX_ENEMIES + index] = _recency(trap.get("firedAgo"))
    return vector


def encode_cues(obs: dict) -> np.ndarray:
    """Visible cues in the same distance-ranked slots as the base frame."""
    vector = np.zeros(CUE_SIZE, dtype=np.float32)
    hero = obs.get("hero", {})
    vector[:len(HERO_CUE_FIELDS)] = (
        *(bool(hero.get(field)) for field in HERO_CUE_FIELDS[:4]),
        *(hero.get("weapon") == name for name in WEAPON_NAMES),
    )
    offset = len(HERO_CUE_FIELDS)
    for index, (distance, dx, dy, enemy) in enumerate(nearest_units(hero, obs.get("enemies", []))[:MAX_ENEMIES]):
        start = offset + index * len(ENEMY_CUE_FIELDS)
        windup = enemy.get("windup") or {}
        facing_sin = facing_cos = 0.0
        if distance and enemy.get("angle") is not None:
            # In world coordinates Y increases downwards. Look from the enemy
            # to the hero, so cos=1 means the enemy is facing the hero.
            delta = math.radians(enemy["angle"]) - math.atan2(dy, -dx)
            facing_sin, facing_cos = math.sin(delta), math.cos(delta)
        threat = enemy_threat_class(enemy)
        vector[start:start + len(ENEMY_CUE_FIELDS)] = (
            bool(windup), _fraction((windup.get("ago") or 0) / ATTACK_MEMORY_S),
            facing_sin, facing_cos, _count(enemy.get("storedAmmo")), recent_beam_fire(enemy),
            *(threat == kind for kind in THREAT_CLASSES),
        )
    offset += MAX_ENEMIES * len(ENEMY_CUE_FIELDS)
    for units, limit, fields in (("traps", MAX_TRAPS, TRAP_CUE_FIELDS),
                                 ("breakables", MAX_BREAKABLES, BREAKABLE_CUE_FIELDS)):
        # Only classed hazards take a slot: live 2026-11-27, background ghosts
        # (TartarusGhost01) and rubble arrive as breakables in most frames and
        # would otherwise crowd a barrel out of the nearest few.
        rows = hazard_breakables(obs) if units == "breakables" else obs.get(units, [])
        for index, (_, _, _, unit) in enumerate(nearest_units(hero, rows)[:limit]):
            start = offset + index * len(fields)
            kind = hazard_class(unit)
            vector[start:start + len(HAZARD_CLASSES)] = [kind == label for label in HAZARD_CLASSES]
            if units == "breakables":
                vector[start + len(HAZARD_CLASSES)] = bool(unit.get("fusing"))
        offset += limit * len(fields)
    ready = [unit for unit in obs.get("interactables", []) if unit.get("ready")
             and unit.get("kind") in ("fountain", "curePool")]
    nearest = nearest_units(hero, ready)
    if nearest:
        _, dx, dy, unit = nearest[0]
        vector[offset:offset + len(INTERACTABLE_FIELDS)] = (_offset(dx), _offset(dy), unit["kind"] == "fountain",
                           unit["kind"] == "curePool", bool(unit.get("usePrompt")))
    offset += len(INTERACTABLE_FIELDS)
    for beam in beam_hazards(obs)[:MAX_BEAMS]:
        vector[offset:offset + len(BEAM_FIELDS)] = (
            _offset(beam.origin[0] - hero["x"]), _offset(beam.origin[1] - hero["y"]),
            math.sin(beam.angle), math.cos(beam.angle), _fraction(beam.length / 3000.0),
            _fraction(beam.age / 2.5), beam.active, 1,
        )
        offset += len(BEAM_FIELDS)
    return vector


class HistoryEncoder:
    """Stateful encoder: the base frame plus recent visible context.

    Attack cues pass through the heuristic's `CueView` first, so an enemy out
    of view contributes its position but no pose or launch (AGENTS.md rule 5,
    handoffs 162 and 170). The filter sits here because the live env, PPO,
    evaluation and the cloning dataset all encode through this class. The
    module's stateless encode_* functions do not filter.

    Call reset() at the start of a combat episode, encode(obs) on every
    decision frame, and record_action(action) with the action taken after it.
    """

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._trail: deque = deque(maxlen=64)  # (frame, position)
        self._last_frame: int | None = None
        self._last_hp: float | None = None
        self._hit_frame: int | None = None
        self._enemy_positions: dict = {}
        self._actions: deque = deque(maxlen=PREVIOUS_ACTIONS)
        self._attack_age = ATTACK_HISTORY_STEPS + 1
        self._dash_age = DASH_HISTORY_STEPS + 1
        self._special_age = SPECIAL_HISTORY_STEPS + 1
        self._cached: np.ndarray | None = None
        self._cue_view = CueView()  # what the player saw of each attack

    def record_action(self, action) -> None:
        indices = tuple(int(a) for a in action)
        if indices[1] == ATTACK and (not self._actions or self._actions[-1][1] != ATTACK):
            self._attack_age = 1
        else:
            self._attack_age = min(self._attack_age + 1, ATTACK_HISTORY_STEPS + 1)
        if indices[1] == DASH and (not self._actions or self._actions[-1][1] != DASH):
            self._dash_age = 1
        else:
            self._dash_age = min(self._dash_age + 1, DASH_HISTORY_STEPS + 1)
        if indices[1] == SPECIAL and (not self._actions or self._actions[-1][1] != SPECIAL):
            self._special_age = 1
        else:
            self._special_age = min(self._special_age + 1, SPECIAL_HISTORY_STEPS + 1)
        self._actions.append(indices)
        self._cached = None

    def encode(self, obs: dict, frame: int | None = None) -> np.ndarray:
        """Encode one decision frame. `frame` is the bridge frame number (game
        time); without it, frames are assumed DEFAULT_FRAME_STEP apart."""
        if frame is None:
            frame = 0 if self._last_frame is None else self._last_frame + DEFAULT_FRAME_STEP
        if frame == self._last_frame and self._cached is not None:
            return self._cached  # same frame again (e.g. a step timeout): nothing new to add
        # Real time for the filter: a frame encoded twice must not age a cue.
        passed = 0 if self._last_frame is None else max(0, frame - self._last_frame)
        obs = self._cue_view.apply(obs, passed * FRAME_SECONDS)
        elapsed = None if self._last_frame is None else max(1, frame - self._last_frame)
        base = encode_observation(obs)
        history = np.zeros(HISTORY_SIZE, dtype=np.float32)
        hero = obs.get("hero", {})
        angle = hero.get("angle")
        if angle is not None:
            history[0], history[1] = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        position = unit_position(hero)
        if position is not None and self._trail and elapsed is not None:
            _, (px, py) = self._trail[-1]
            history[2] = max(-1.0, min(1.0, (position[0] - px) / elapsed / VELOCITY_PER_FRAME))
            history[3] = max(-1.0, min(1.0, (position[1] - py) / elapsed / VELOCITY_PER_FRAME))
        if position is not None and self._trail:
            # Oldest remembered position inside the window (or the oldest at all).
            window = [p for f, p in self._trail if f >= frame - TRAIL_FRAMES] or [self._trail[-1][1]]
            ox, oy = window[0]
            history[4] = _fraction(math.hypot(position[0] - ox, position[1] - oy) / POSITION_SCALE)
        if position is not None:
            self._trail.append((frame, position))
        hp = visible_hud(obs).get("hp")
        if hp is not None:
            if self._last_hp is not None and hp < self._last_hp:
                self._hit_frame = frame
            self._last_hp = hp
        if self._hit_frame is not None:
            # 1 = hit this frame; halves after 2 frames (the old per-decision decay).
            history[5] = 1.0 / (1.0 + (frame - self._hit_frame) / DEFAULT_FRAME_STEP)
        i = 6
        for action in list(self._actions)[::-1]:  # most recent first
            for size, value in zip(ACTION_SIZES, action):
                # A scripted Call has no learned button slot.
                if 0 <= value < size:
                    history[i + value] = 1.0
                i += size
        i = 6 + PREVIOUS_ACTIONS * sum(ACTION_SIZES)
        positions = {}
        for slot, (_, _, _, enemy) in enumerate(nearest_units(hero, obs.get("enemies", []))[:MAX_ENEMIES]):
            location = unit_position(enemy)
            key = enemy.get("id")
            if key is not None and location is not None:
                positions[key] = location
                previous = self._enemy_positions.get(key)
                if previous is not None and elapsed is not None:
                    start = i + slot * 2
                    history[start] = max(-1.0, min(1.0, (location[0] - previous[0]) / elapsed / VELOCITY_PER_FRAME))
                    history[start + 1] = max(-1.0, min(1.0, (location[1] - previous[1]) / elapsed / VELOCITY_PER_FRAME))
        self._enemy_positions = positions
        history[-3] = 1.0 - min(self._dash_age - 1, DASH_HISTORY_STEPS) / DASH_HISTORY_STEPS
        history[-2] = 1.0 - min(self._special_age - 1, SPECIAL_HISTORY_STEPS) / SPECIAL_HISTORY_STEPS
        history[-1] = 1.0 - min(self._attack_age - 1, ATTACK_HISTORY_STEPS) / ATTACK_HISTORY_STEPS
        self._last_frame = frame
        self._cached = np.concatenate([base, encode_attacks(obs), history, encode_cues(obs)])
        return self._cached
