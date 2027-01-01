"""Enemy shots drawn on screen, as rows for the policy (handoffs 163, 168, 174, 196, 199, 200, 290, 327, 373).

No script call returns a live shot's position, so it is calculated from the
launch in the logging-only `info.probe163`. The launch itself is hidden
information. The user allowed the calculated position as a narrow exception to
hard rule 5 (2026-12-22), behind the six gates of handoff 163 section 3:

1. Rows only inside `BOX`, or `WAVE_BOX` for most waves, well within the picture.
2. No row, count or other sign of a shot before it has been there for `DELAY`.
3. A row is kind, position to 25 units, direction to 10 degrees and time since
   it was first shown. Nothing about the shooter, launch, volley or time left.
4. A shot goes for good at the first blocking wall, at its recorded death,
   at a deflection, at the end of its range or fuse and on a room change.
   The wall check skips only the checked outline kinds.
5. Only the weapons in `WEAPONS`, which passed the live check, and not in the
   states in which their speed was not checked.
6. The launch stays in `info`. Only `rows()` goes to the policy.

Whatever leaves one of these undecided (an unmapped room, missed frames, a row
the bridge lost, an event that fits two shots) hides or drops the shot.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from agent.macro import planner

from .lightning import CAMERA_HALF_HEIGHT, CAMERA_HALF_WIDTH, cue_box, in_box, picture

BOX = (810.0, 350.0)  # half width and height round the centre of the picture
# The Wave-Makers' waves have a wider one, the inset in which attack cues count as
# seen (`cue_box`). The user allowed it once checked (2026-12-26, handoff 245): no
# recorded wave was out of the picture while it had a row there. Not for the second
# wave of an elite's pair, whose direction is off by up to 19 degrees at times.
WAVE_BOX = (CAMERA_HALF_WIDTH, CAMERA_HALF_HEIGHT)
DELAY = 0.1           # game seconds in the box before the first row
POSITION_STEP = 25
FLOOR = 0.65          # how flat the tilted floor is drawn (ProjectileAngleOffsetScaleY of the Hydra's Roars)
SLANT = 0.35          # and how much shorter a length straight up or down it
DIRECTION_STEP = 10
# Gate 4, handoff 358. The game marks this outline as unit-only, and recorded
# shots pass it. Other map marks can depend on the state of a room object.
_CHECKED_SHOT_OUTLINES = frozenset({"_Impassable_OvalUnitsOnly"})
# The Witch and the Spreader draw the same sprite (EnemyProjectileIn with
# EnemyProjectileLight, EnemyProjectiles.sjson), so a player can't tell them apart.
BOLT, WAVE = "bolt", "wave"
DART = "dart"  # the Hydra's (EnemyProjectiles.sjson, HydraDart): a sprite of its own
# A Wave-Maker's wave is aimed at where the hero was (handoff 173).
CHAIN_AIM = 0.3    # his second wave: this long after the first ...
CHAIN_GAP = 1.5    # ... if it follows within this time, so with no leap between
TURN_RATE = 400.0  # degrees a second: after a leap he turns to the hero first
HERO_PATH = 3.0    # seconds of the hero's own path kept for that
HERO_GAP = 0.1     # longest gap in it that is filled in
_STEP = 1 / 60     # the game moves a shot in steps, and speeds it up before each


@dataclass(frozen=True)
class Weapon:
    barrel: float
    speed: float
    range: float
    fuse: float
    fan: tuple[int, ...]  # degrees from the shooter's facing, by FireIndex
    kind: str = BOLT
    delay: float = 0.0
    acceleration: float = 0.0
    projectile: str | None = None  # its name if it is not the weapon's
    aim: float | None = None       # aimed at where the hero was this long before the launch
    first: str | None = None       # the second of a pair: the weapon of the first
    interval: float = 0.0          # the pellets leave one at a time, this far apart
    turn: float = 0.0              # it follows the hero, turning this many degrees a second
    trusted: float = math.inf      # its place was right in the live check up to this age only
    box: tuple[float, float] = BOX  # gate 1 for this weapon
    touch: float = 0.0             # once this near him it has hit, or its way on is not known
    floor: bool = False            # the fan lies on the tilted floor, and its shots start slower up and down it

    @property
    def lifetime(self) -> float:
        return self.flight(1.0)

    def flight(self, start: float) -> float:
        """How long a shot flies that starts at this share of its speed."""
        speed = self.speed * start
        if not self.acceleration:
            return min(self.fuse, self.delay + self.range / speed)
        end = math.sqrt(speed ** 2 + 2 * self.acceleration * self.range)
        return min(self.fuse, self.delay + (end - speed) / self.acceleration)

    def travelled(self, age: float, start: float = 1.0) -> float:
        age = max(0.0, age - self.delay)
        return self.speed * start * age + self.acceleration * age * (age + _STEP) / 2

    def heading(self, facing: float, offset: float) -> float:
        """The way one shot of the fan flies, in degrees as drawn."""
        if not self.floor:
            return facing + offset
        angle = math.radians(facing + offset)
        return math.degrees(math.atan2(FLOOR * math.sin(angle), math.cos(angle)))


# The models scored by scripts/shot_probe_report.py; a test keeps them equal.
BOLTS = {
    "LightRangedWeapon": Weapon(55, 570, 1200, 5, (0,)),
    "SpreadShotWeapon": Weapon(70, 450, 1600, 5, (0, -25, 25, -50, 50)),
}
_WAVE_NAME = "BloodlessWaveFistWeapon"
WAVES = {
    _WAVE_NAME: Weapon(85, 150, 1300, 8, (0,), WAVE, 0.08, 1050, _WAVE_NAME, 0.5, box=WAVE_BOX),
    f"{_WAVE_NAME}Elite": Weapon(85, 150, 1300, 8, (0,), WAVE, 0.08, 1050, _WAVE_NAME, 0.5, box=WAVE_BOX),
    f"{_WAVE_NAME}Elite2": Weapon(85, 150, 1300, 8, (0,), WAVE, 0.08, 1050, _WAVE_NAME, 0.4,
                                  f"{_WAVE_NAME}Elite"),
}
# The Witches' Circle fires the Spreader's own projectile, so it looks the same.
# Its Cross turns each volley by a random angle, fails the check and is left out.
# These two pass it, but are OFF in play: with their rows he dodges so much that
# the modelled fight takes twice as long and costs more HP (handoff 191).
CIRCLE = {
    "SpreadShotMinibossCone": Weapon(0, 450, 1600, 5, (40, 20, 0, -20, -40),
                                     projectile="SpreadShotWeapon", interval=0.075),
    "SpreadShotMinibossRadial": Weapon(0, 450, 1600, 5, tuple(range(180, -180, -20)),
                                       projectile="SpreadShotWeapon", interval=0.075),
}
# The Hydra's aimed dart follows the hero. It passed the live check on 111 darts
# of six sessions and the clip check on three fights (handoff 196). Her fanned
# HydraDartVolley is another weapon, was never logged, and is left out. Those that
# flew for over 2.05 s were up to 1,355 units off (handoff 305): no row from 2 s on.
DARTS = {"HydraDart": Weapon(150, 550, 1600, 2.9, (0,), DART, turn=90, trusted=2.0)}
# The Dracons' dart (handoff 200): its own magenta sprite, BoneDraconDartWeapon,
# and the same flight as the Hydra's. An elite fires three of them. The few that
# flew for over 2 s were up to 537 units off, so those lose their row at 2 s.
BONE_DART = "bone_dart"
BURROWERS = {name: Weapon(85, 550, 1600, 2.9, (0,), BONE_DART, projectile="RangedBurrowerWeapon", turn=90,
                          trusted=2.0)
             for name in ("RangedBurrowerWeapon", "RangedBurrowerWeaponElite")}
# The Gorgons' petrifying shot (handoff 373): a dark gem of its own, PetrifyShot,
# slower than a dart and quicker to turn. Those whose path came within reach of him
# and flew on (he was dashing, or his Call made him immune) ended up to 1,041 units
# off, so such a shot is not followed any further. The age limit is the darts'.
# The Megagorgon's volleys are other weapons, not checked, and are left out.
PETRIFY = "petrify"
GORGONS = {"FreezeShotWeapon": Weapon(70, 410, 3000, 2.2, (0,), PETRIFY, turn=130, trusted=2.0, touch=45)}
# Elysium's ballista bolt (handoff 199). It has no range or fuse to speak of and
# ends at the first thing it meets; the longest logged flight took 7.75 s.
BALLISTA = "ballista"
# The Temple's saw blade (handoff 290): the same, with a picture of its own.
SAW = "saw"
TRAPS = {"ArcherTrapWeapon": Weapon(180, 500, 9999, 8, (0,), BALLISTA),
         "SawTrapWeapon": Weapon(180, 700, 9999, 8, (0,), SAW)}
# The three waves of a side head of the Hydra (handoff 327). It stops turning to him
# 0.5 s before they leave, so they go to where he was then, flattened like their
# fan (ProjectileAngleOffsetScaleY); the facing in the launch row is often a later
# one. Up and down the picture they start slower. On 417 deaths of seven sessions
# not used for this model it was 31 units off at the 90th percentile.
# The main head's Roars are other weapons, not checked, and are left out.
ROAR = "roar"
ROARS = {"HydraRoar": Weapon(0, 300, 1600, 8.5, (0, -10, 10), ROAR, 0.08, 450, aim=0.5, floor=True)}
# The allow-list: only these give rows. All passed the live check: the bolts in
# live096, the waves on 82 held-out launches of live097 and live098 (handoff 173),
# the darts and the ballista as in their handoffs (196, 199, 200), the saw blades as
# in 290, the Hydra's waves as in 327, the Gorgons' shots as in 373.
WEAPONS = {**BOLTS, **WAVES, **DARTS, **BURROWERS, **GORGONS, **TRAPS, **ROARS}
# Boons that change a shot's speed, or its shooter's clock, as Frenzy does, by an
# amount that was not checked live. The first two slow the shots themselves
# (Powers.lua:753, TraitData.lua). The others set ElapsedTimeMultiplier on
# enemies in TraitData.lua.
SLOWING_TRAITS = {
    "FreezeTimeDashTrait", "SlowProjectileTrait",
    "DemeterRetaliateTrait", "InstantChillKill", "ShieldLoadAmmo_DemeterRangedTrait", "StationaryRiftTrait",
    "IceStrikeArrayTrait",
    "MaximumChillBonusSlow",  # a second slowdown once every enemy is fully chilled
    "CollisionTouchTrait", "HermesRushAreaSlow", "HermesPlannedRushTrait", "HermesPlannedRushTrait2",
}
# With any other boon of Demeter only these weapons give rows: her Chill slows the
# enemy, not a shot that has left, but each has to pass a live check with such a
# boon first (handoffs 282 and 303; user, 2026-12-27). The first three did in live124,
# the ballista and the Hydra's darts and Roars in live130 and live133 (357), the
# saw blades in live133 to live146 (403), the elite Dracon's darts in live144 to
# live159 (426). The Gorgons' shots are not in it: too few
# that missed him with such a boon (373).
CHILLING_GOD = "Demeter"
# Hers too, though neither their name nor the tray's god says so: the boon tray
# gives no god or another's (TraitData.lua).
CHILLING_TRAITS = {
    "HarvestBoonTrait", "ZeroAmmoBonusTrait", "MaximumChillBlast", "InstantChillKill", "CastNovaTrait",
    "HealingPotencyTrait", "NoLastStandRegenerationTrait", "SelfLaserTrait", "HomingLaserTrait",
    "JoltDurationTrait", "BlizzardOrbTrait", "IceStrikeArrayTrait", "StationaryRiftTrait",
}
CHECKED_WITH_CHILL = {"SpreadShotWeapon", "LightRangedWeapon", "RangedBurrowerWeapon",
                      "RangedBurrowerWeaponElite", "ArcherTrapWeapon", "HydraDart", "HydraRoar", "SawTrapWeapon"}
# With her second slowdown on the tray, and no other slowing trait, only these. It
# was kept out as an unchecked slowdown of enemies; the blades' places were as good
# with it (423; user, 2027-01-01).
COLDER_CHILL = "MaximumChillBonusSlow"
CHECKED_WITH_COLDER_CHILL = {"SawTrapWeapon"}
# The bridge sends each launch, death and deflection in three snapshots.
MAX_FRAME_STEP = 3
# At most this many deaths fit in a snapshot (SNAP_CAP in AgentBridge.lua).
# When a Circle caster dies up to 70 pellets end at once, and the last of their
# deaths arrive half a second late.
DEATH_ROWS = 32
_LOSS_COUNTERS = ("lostDeath", "overflowDeath", "lostReflect", "overflowReflect")
_EVENT_MEMORY = 10.0  # longer than the bridge keeps a row (6 s) or a shot flies
_SLACK = 1e-6
# A deflection row of the hero (`_PlayerUnit`) names no shot. It takes the shots
# this near him, and all of the shooter it names. In live097 a deflected shot was
# up to 279 from him, wherever the boon reaches; the rest covers the model's error.
HERO_NAME = "_PlayerUnit"
HERO_ID = 40000
DEFLECT_REACH = 400.0


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def _table(value) -> dict:
    return value if isinstance(value, dict) else {}


def _slows(trait) -> bool:
    name = _table(trait).get("name")
    return isinstance(name, str) and name in SLOWING_TRAITS


def _chills(trait) -> bool:
    name, god = _table(trait).get("name"), _table(trait).get("god")
    return god == CHILLING_GOD or isinstance(name, str) and (CHILLING_GOD in name or name in CHILLING_TRAITS)


def chilled(traits) -> bool:
    """Whether a boon on the tray lets the hero chill his enemies (Demeter's)."""
    return any(map(_chills, traits or ()))


def unmeasured_slow(traits) -> bool:
    """Whether a boon on the tray slows Theseus or his marks by an amount that was not
    measured. The second slowdown of a full Chill was, at Epic, in live130 (handoff 354)."""
    return any(_slows(trait) and _table(trait).get("name") != "MaximumChillBonusSlow" for trait in traits or ())


def _event_key(kind: str, row: dict) -> tuple[str, str]:
    """The same event in each snapshot that repeats it, whatever its fields hold."""
    return kind, repr(sorted(row.items(), key=lambda item: str(item[0])))


def _event_rows(probe: dict, name: str) -> list[dict]:
    value = probe.get(name)  # an empty Lua table can arrive as {}
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


@dataclass
class Ending:
    """A death or deflection, remembered for launches that arrive after it."""
    row: dict
    time: float            # when it happened, or when it arrived if it does not say
    arrived: float
    unknown: bool = False  # a deflection of nobody knows what
    matched: bool = False  # it named a volley that was flying
    hero: tuple[float, float] | None = None  # where he was at that time, if both are known


@dataclass(eq=False)
class Shot:
    """One pellet. Hidden data: never part of an observation."""
    weapon: str
    model: Weapon
    owner: float
    volley: float
    index: int
    launched: float
    muzzle: tuple[float, float]
    angle: float
    entered: float | None = None  # when it came into the box, if it is there now
    shown: float | None = None    # when it had its first row
    visible: bool = False         # whether it has a row now
    path: list[tuple[float, float, float]] = field(default_factory=list)  # flown so far, if it follows him
    checked: int = 0  # steps of the path already checked for walls
    touched: bool = False  # it has been as near him as `touch` of its weapon

    @property
    def start(self) -> float:
        """The share of its speed it starts with: the picture is tilted."""
        return 1 - SLANT * abs(math.sin(math.radians(self.angle))) if self.model.floor else 1.0

    @property
    def leaves(self) -> float:
        """When this pellet of the volley is fired. Until then nothing is drawn."""
        return self.launched + self.index * self.model.interval

    def follow(self, now: float, hero_at: Callable[[float], tuple[float, float] | None]) -> bool:
        """Fly on to `now`, turning to where the hero was at each step.

        False if he was not seen for a part of it: then nobody knows the path."""
        if not self.path:
            self.path.append((self.leaves, *self.muzzle))
        time, x, y = self.path[-1]
        while now - time > _SLACK:
            step, hero = min(_STEP, now - time), hero_at(time)
            if hero is None:
                return False
            turn = (math.degrees(math.atan2(y - hero[1], hero[0] - x)) - self.angle + 180) % 360 - 180
            self.angle += max(-self.model.turn * step, min(self.model.turn * step, turn))
            angle = math.radians(self.angle)
            time, x, y = (time + step, x + self.model.speed * step * math.cos(angle),
                          y - self.model.speed * step * math.sin(angle))
            self.path.append((time, x, y))
            self.touched |= math.dist((x, y), hero) < self.model.touch
        return True

    def at(self, now: float) -> tuple[float, float]:
        if self.path:  # the nearest step, at most 5 units off
            return min(self.path, key=lambda point: abs(point[0] - now))[1:]
        travelled = self.model.travelled(now - self.leaves, self.start)
        angle = math.radians(self.angle)
        return (self.muzzle[0] + travelled * math.cos(angle),
                self.muzzle[1] - travelled * math.sin(angle))


class ShotView:
    """Follows the shots through every bridge snapshot and makes the rows.

    `on_end(shot, reason)` is for scoring in scripts/shot_rows_replay.py.
    `weapons` replaces the allow-list, for replays and tests only.
    """

    def __init__(self, on_end: Callable[[Shot, str], None] | None = None,
                 weapons: dict[str, Weapon] | None = None) -> None:
        self._on_end = on_end
        self._weapons = WEAPONS if weapons is None else weapons
        self._names = {*self._weapons, *(weapon.projectile for weapon in self._weapons.values())} - {None}
        self.shots: list[Shot] = []
        self.frame: int | None = None
        self._visit = None
        self._now: float | None = None
        self._others: set[str] = set()  # names seen on other weapons' shots
        self._forget()

    def _forget(self) -> None:
        """A new room visit, or a new game."""
        self._drop_all("room")
        self._view = None
        self._alignment = None
        self._slowed = None  # unknown until the boon tray has been seen
        self._chilled = self._colder = False
        self._losses: dict = {}
        self._launches: dict = {}  # (seq, time): time, launches already taken
        self._endings: dict[tuple, Ending] = {}
        self._hero_path: deque[tuple[float, float, float]] = deque()
        self._first_waves: dict[tuple, tuple[float, float, float]] = {}  # by owner and second weapon

    def _drop(self, shots: list[Shot], reason: str) -> None:
        for shot in shots:
            self.shots.remove(shot)
            if self._on_end is not None:
                self._on_end(shot, reason)

    def _drop_all(self, reason: str) -> None:
        self._drop(list(self.shots), reason)

    def rows(self) -> list[dict]:
        """What the policy may know of the shots in the last snapshot.

        Sorted by position, since the launch order would tell volleys apart."""
        rows = []
        for shot in self.shots:
            if not shot.visible:
                continue
            x, y = (POSITION_STEP * round(value / POSITION_STEP) for value in shot.at(self._now))
            rows.append({"kind": shot.model.kind, "x": x, "y": y,
                         "direction": DIRECTION_STEP * round(shot.angle / DIRECTION_STEP) % 360,
                         "age": round(self._now - shot.shown, 2)})
        return sorted(rows, key=lambda row: (row["x"], row["y"], row["direction"], row["age"]))

    def observe(self, frame: int, obs: dict, info: dict) -> None:
        """Take the next snapshot. Skipping more than two in a row loses the shots."""
        obs, info = _table(obs), _table(info)
        room, hero, probe = _table(obs.get("room")), _table(obs.get("hero")), _table(info.get("probe163"))
        name = room.get("name") if isinstance(room.get("name"), str) else None
        visit, now = (name, room.get("depth")), _number(probe.get("worldT"))
        restarted = (self.frame is not None and frame < self.frame
                     or None not in (now, self._now) and now < self._now)
        if visit != self._visit or restarted:
            self._visit = visit
            self._forget()
        skipped = self.frame is not None and frame - self.frame > MAX_FRAME_STEP
        self.frame = frame
        if now is None or probe.get("error"):
            self._drop_all("no data")
            return
        self._now = now
        losses = {counter: probe.get(counter) for counter in _LOSS_COUNTERS}
        if skipped or self._losses and losses != self._losses:
            self._drop_all("missed events")
        self._losses = losses
        if isinstance(hero.get("traits"), list):
            slowing = {trait["name"] for trait in hero["traits"] if _slows(trait)}
            self._colder = slowing == {COLDER_CHILL}
            self._slowed = bool(slowing) and not self._colder
            self._chilled = any(map(_chills, hero["traits"]))

        self._follow_hero(hero, now)
        self._take_launches(_event_rows(probe, "launches"), name, now)
        self._note_others(_event_rows(probe, "launches"), _event_rows(info, "heroFires"))
        # Before the events: a deflection is matched by where the dart was then.
        self._drop([shot for shot in self.shots if shot.model.turn and not shot.follow(now, self._hero_at)],
                   "path unknown")
        # Launches and deaths queue separately in the bridge, so a death can
        # arrive before its launch: match every remembered one each time.
        # Deflections first, or a death in the same snapshot hides the volley.
        for kind in ("reflects", "deaths"):
            for row in _event_rows(probe, kind):
                if self._concerns_us(kind, row):
                    time = _number(row.get("t"))
                    place = None if time is None else self._hero_at(time)
                    time = now if time is None else time
                    key = _event_key(kind, row)
                    if key not in self._endings:
                        self._endings[key] = Ending(row, time, now, kind == "reflects" and not self._ours(row.get("name")),
                                                    hero=place)
        for (kind, _), ending in self._endings.items():
            if kind == "reflects":
                self._drop(self._deflected(ending), "deflect")
            else:
                self._drop(self._ended_by_death(ending), "death")
        self._endings = {key: ending for key, ending in self._endings.items()
                         if now - ending.arrived <= _EVENT_MEMORY}
        if self._slowed is not False:
            self._drop_all("slowed")
        elif self._colder:
            self._drop([shot for shot in self.shots if shot.weapon not in CHECKED_WITH_COLDER_CHILL], "slowed")
        elif self._chilled:
            self._drop([shot for shot in self.shots if shot.weapon not in CHECKED_WITH_CHILL], "slowed")
        # With a full list more deaths may be waiting, and any shot could be one.
        self._advance(obs, hero, name, now, hidden=len(_event_rows(probe, "deaths")) >= DEATH_ROWS)

    def _note_others(self, launches, hero_fires) -> None:
        for row in (*launches, *hero_fires):
            self._others.update(value for value in (row.get("weapon"), row.get("projectile"))
                                if isinstance(value, str) and value not in self._names)

    def _ours(self, name) -> bool:
        return isinstance(name, str) and name in self._names

    def _follow_hero(self, hero, now) -> None:
        x, y = _number(hero.get("x")), _number(hero.get("y"))
        if None not in (x, y) and (not self._hero_path or now > self._hero_path[-1][0]):
            self._hero_path.append((now, x, y))
        while self._hero_path and now - self._hero_path[0][0] > HERO_PATH:
            self._hero_path.popleft()

    def _hero_at(self, time) -> tuple[float, float] | None:
        """Where the hero was, or None if he was not seen around that time."""
        after = None
        for row in reversed(self._hero_path):
            if row[0] <= time:
                if after is None:
                    return row[1:] if time - row[0] <= _SLACK else None
                if after[0] - row[0] > HERO_GAP:
                    return None
                part = (time - row[0]) / (after[0] - row[0])
                return row[1] + part * (after[1] - row[1]), row[2] + part * (after[2] - row[2])
            after = row
        return None

    def _aim(self, name, owner, t, x, y) -> float | None:
        """The direction of a wave, or None if it can't be told. Not the facing
        in the row: he starts to turn to the hero again before he fires."""
        weapon = self._weapons[name]

        def towards(time):
            hero = self._hero_at(time)
            return None if hero is None else math.degrees(math.atan2(y - hero[1], hero[0] - x))

        if weapon.first is None:
            return towards(t - weapon.aim)
        first = self._first_waves.pop((owner, name), None)
        if first is None:
            return None
        if t - first[0] <= CHAIN_GAP:
            return towards(first[0] + CHAIN_AIM)
        leap = math.degrees(math.atan2(first[2] - y, x - first[1]))
        angle = towards(t - weapon.aim)
        for _ in range(4):  # the turn's length depends on where it ends
            if angle is not None:
                turn = abs((angle - leap + 180) % 360 - 180)
                angle = towards(t - weapon.aim - turn / TURN_RATE)
        return angle

    def _concerns_us(self, kind, row) -> bool:
        """Whether an event can be about a followed shot. A deflection is, unless
        it names another known weapon: none has been seen live, so what its
        fields hold is not confirmed."""
        if kind == "deaths":
            return all(value is None or self._ours(value) for value in (row.get("name"), row.get("weapon")))
        return not (isinstance(row.get("name"), str) and row["name"] in self._others)

    def _take_launches(self, rows, room, now) -> None:
        self._launches = {key: t for key, t in self._launches.items() if now - t <= _EVENT_MEMORY}
        for row in sorted(rows, key=lambda row: _number(row.get("t")) or 0.0):  # first waves first
            t = _number(row.get("t"))
            values = [_number(row.get(key)) for key in ("x", "y", "angle", "owner", "volley", "seq")]
            # Frenzy speeds up its shots; other elite attributes were not checked.
            if (not isinstance(row.get("weapon"), str) or row["weapon"] not in self._weapons
                    or row.get("projectile") != (self._weapons[row["weapon"]].projectile or row["weapon"])
                    or row.get("frenzy") is not False or row.get("eliteAttrs") or row.get("eliteSpeed") is not None
                    or row.get("room") != room or t is None or t > now + _SLACK or None in values):
                continue
            weapon = self._weapons[row["weapon"]]
            x, y, facing, owner, volley, seq = values
            if (seq, t) in self._launches:
                continue
            self._launches[seq, t] = t
            if weapon.aim is not None:
                facing = self._aim(row["weapon"], owner, t, x, y)
                for name, other in self._weapons.items():
                    if other.first == row["weapon"]:
                        self._first_waves[owner, name] = t, x, y
                if facing is None:
                    continue
            # The picture is tilted, so the barrel is shorter up and down it.
            angle = math.radians(facing)
            barrel = weapon.barrel * (1 - SLANT * abs(math.sin(angle)))
            muzzle = x + barrel * math.cos(angle), y - barrel * math.sin(angle)
            self.shots.extend(Shot(row["weapon"], weapon, owner, volley, index, t, muzzle,
                                   weapon.heading(facing, offset))
                              for index, offset in enumerate(weapon.fan))

    def _ended_by_death(self, ending: Ending) -> list[Shot]:
        """The pellet of this death, or everything it could be."""
        row = ending.row
        volley, owner, index = (_number(row.get(key)) for key in ("volley", "owner", "fireIndex"))
        shots = [shot for shot in self.shots
                 if row.get("name") in (shot.model.projectile or shot.weapon, None) and row.get("weapon") in (shot.weapon, None)
                 and ending.time >= shot.launched - _SLACK
                 and (volley is None or volley == shot.volley)
                 and (owner is None or owner == shot.owner)]
        exact = [shot for shot in shots if shot.index == index]
        return exact or ([] if self._has_index(shots, index) else shots)

    @staticmethod
    def _has_index(shots, index) -> bool:
        """Whether `index` names a pellet, which has then ended already."""
        return index is not None and all(index in range(len(shot.model.fan)) for shot in shots)

    def _deflected(self, ending: Ending) -> list[Shot]:
        """A deflection names no pellet, so its whole volley goes. If its name
        is unknown and no such volley is flying, every shot could be the one.

        A row of the hero names the shooter at most: see DEFLECT_REACH. One
        with a volley was never seen, so nothing is known of what it means."""
        row, volley = ending.row, _number(ending.row.get("volley"))
        flying = [shot for shot in self.shots if ending.time >= shot.launched - _SLACK]
        if row.get("name") == HERO_NAME:
            shooter = _number(row.get("attackerId"))
            if volley is not None or ending.hero is None or shooter is None or row.get("triggeredById") != HERO_ID:
                return flying
            return [shot for shot in flying
                    if shot.owner == shooter or math.dist(shot.at(ending.time), ending.hero) <= DEFLECT_REACH]
        same = [shot for shot in flying if volley in (shot.volley, None)
                and (ending.unknown or row["name"] in (shot.weapon, shot.model.projectile))]
        if same:
            ending.matched = True  # the bridge repeats it, and the next volley is not it
        return same if same or ending.matched or not ending.unknown else flying

    def _wall_check(self, obs, room):
        """Whether a segment meets a wall of this room, or None if it isn't mapped."""
        grid = planner.load(room)
        if grid is None or not grid.cells:
            return None
        self._alignment = grid.alignment(obs.get("doors") or (), self._alignment,
                                         breakables=obs.get("breakables") or ())
        aligned, mirror = self._alignment
        if not aligned:
            return None
        return lambda start, end: any(
            item.get("kind") not in _CHECKED_SHOT_OUTLINES
            for item in grid._intersecting_polygons(
                planner.transform(start, mirror), planner.transform(end, mirror), kind="wall"))

    def _advance(self, obs, hero, room, now, hidden=False) -> None:
        boxes = {half: cue_box(hero, obs.get("view"), self._view, half=half)
                 for half in {shot.model.box for shot in self.shots}}
        if picture(obs.get("view")) is not None:
            self._view = obs["view"]
        # Also without shots: the doors that align the map may be gone later.
        hits_wall = self._wall_check(obs, room)
        for shot in list(self.shots):
            shot.visible = False
            if now < shot.leaves:  # and if the caster is stopped first, it never is
                continue
            if now - shot.leaves >= shot.model.flight(shot.start):
                self._drop([shot], "range")
                continue
            if now - shot.leaves >= shot.model.trusted:
                self._drop([shot], "unchecked age")
                continue
            if shot.touched:
                self._drop([shot], "touched")
                continue
            point = shot.at(now)
            if hits_wall is None:
                if shot.model.turn:  # an unchecked piece may have met a wall
                    self._drop([shot], "unmapped")
                shot.entered = None
                continue
            pieces = [(shot.muzzle, point)]
            if shot.model.turn:  # its path bends, so check every step flown since the last snapshot
                points = [row[1:] for row in shot.path[shot.checked:]]
                pieces, shot.checked = list(zip(points, points[1:])), len(shot.path) - 1
            if any(hits_wall(start, end) for start, end in pieces):
                self._drop([shot], "wall")
                continue
            if not in_box(boxes[shot.model.box], point):
                shot.entered = None
                continue
            if shot.entered is None:
                shot.entered = now
            if now - shot.entered >= DELAY - _SLACK and not hidden:
                shot.visible = True
                if shot.shown is None:
                    shot.shown = now
