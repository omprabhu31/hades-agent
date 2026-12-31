"""Attacks of the Temple of Styx and of Hades, timed from what is drawn (handoff 237).

A drawn wind-up tells which attack comes, when it hits and what it covers. The
numbers are the game's own data (table in collab/handoffs/237-styx-fights.md),
those of Hades checked in his first fight (281). `StyxFights.look` turns the enemies in
view into zones for the policy's ordinary dodging and says whether only a dash
still helps. It keeps no unit that the hero cannot see.
"""

import math
from dataclasses import dataclass, replace

HADES, HADES_ROOM = "Hades", "D_Boss01"
AMMO = "HadesAmmo"

_SPIN = ("HadesSpinPreview", "HadesBattleAttackSpin_Start")
_THRUST = "HadesBattleBidentFlurry_Start"
_CAST = "HadesBattleAttackRange_StartHold"
_COMBO_CAST = "HadesBattleAttackRange_Start"
_ARC = "HadesBattleAttackArcOne_Start"
_BEAM = "HadesBattleCastBeam_Start"
_FADE = "HadesBattleInvisibility"
_WRATH = "HadesBattleWrathTwo_Start"
_BITE = "EnemyRatThugAttackBite_Start"
_DART = "SatyrRangedAttack_Start"
_MINIGUN = "SatyrMinibossRangedAttack_Start"
_RATS = ("RatThug", "RatThugElite", "RatThugMiniboss")
_SATYRS = ("SatyrRanged", "SatyrRangedElite", "SatyrRangedMiniboss")

# Pose of Hades: the attack, and seconds from its start to the launch.
_HADES = {**{pose: ("spin", 0.6) for pose in _SPIN}, _THRUST: ("thrust", 0.35), _CAST: ("cast", 0.5),
          _COMBO_CAST: ("combo", 0.2), _ARC: ("arc", 0.65), _BEAM: ("beam", 2.0)}
CUES = frozenset(_HADES) | {_BITE, _DART, _MINIGUN}
_CHAINED_SPIN = 0.35  # the spin that ends his arc combo
# A launch sooner than this before a spin he saw wind up is a stone Hades drops: 4 came 0.17 to 0.42 s early, 85 spins at most 0.02 (handoff 336).
_SPIN_EARLY = 0.1
_CHAINED_THRUST = 0.1  # the thrust that ends his cast combo
_COMBO_THROWS = 0.45, 0.75  # its second skull leaves 0.6 s after the first, a lone cast is never followed so soon
_BEAM_ALL_ROUND = 1.5
_ENRAGED = 0.8  # of every wind-up, in the second half of the second bar
# Demeter's Chill slows all he does: mostly 1.13 times as long, 1.2 with MaximumChillBonusSlow (handoff 396).
# A reading below 1.04 is none. The cold lasts 8 s from the hero's last blow.
_CHILLED, _SLOWEST, _UNSLOWED, _COLD = 1.13, 1.2, 1.04, 8.0
# An ordinary blow taken for an enraged one reads as 1.25; of a wait under 0.2 s one look's rounding is a tenth.
_NO_PACE, _SHORT = 1.23, 0.2
_LISTED = 0.15  # so long after the blow was due its launch may still show
_STRUCK = 300.0  # so near him a swing of the hero's counts as a blow
# Out of hiding he first fades in, then waits out at most the last half second of the wind-up.
_FADE_IN, _LAST_WAIT = 0.3, 0.5
_BACK = _FADE_IN + _LAST_WAIT  # at the latest he launches then
_DRAWN_FROM = 0.15  # the bridge lists him from half the fade on
_FADES = 2.0  # from his cue until he is gone
_AWAY = 0.6  # gone for longer than this, he comes back out of hiding
_EDGE = 220.0  # farther inside the picture than this, nobody leaves it between two decisions

HERO = 35.0  # room for the hero's own size
WALK = 540.0
_SWING_HOLD = 0.6  # with Flurry Slash: no swing from here, or it holds the dash back
_HOLD = 0.45  # a dodge that needs the dash: fight on until this long before the blow
_DASH = (0.05, 0.29)  # the dash protects from then until then after the decision
_SPIN_LUNGE, _SPIN_SPEED, _ARC_LUNGE = 405.0, 1350.0, 200.0  # the spin: at most, 0.3 s without friction
_ARC_LUNGES = 0.28  # seconds of it: 108 to 125 units after 0.13 s, 155 to 192 after 0.24 (live121 to live128)
_TURN = math.radians(1500)  # a second, between the throws and the thrust of his combo
_BEAM_FIRES = 3.1
# Recorded launches come up to 0.26 s after the wind-up's time (handoff 395). What he fires sooner is not the beams.
_BEAM_EARLY, _BEAM_LATE = 0.1, 0.3
_BEAM_WIDTH = 24.0 + HERO
_BEAM_LEAD = 0.3  # seconds of his turning to keep ahead of
_BEAM_TURN, _BEAM_TURN_ALL = math.radians(30), math.radians(22.5)  # a second, after the hero: three beams, eighteen
_BESIDE = 420.0  # from so near a dash leads out of the fan of three
_FAR = 520.0  # where the gaps between eighteen beams are wide enough to walk in
_MERGED = 340.0  # so near him eighteen beams leave no gap
_RING = 875.0  # speed of the growing rings
_RING_AHEAD, _RING_TAIL = 125.0, 20.0  # a ring hits from so far ahead of its front (ten hits of live119, 9 to 122) to so far behind
_STONE_NEAR, _STONE_LEAVE = 300.0, 0.7  # so far off, across, a dash through the ring works; so long before it he leaves
_RING_BRACE = 260.0  # ahead of its front, 0.3 s of its way
_RING_SOON = 0.8  # seconds of its way: from farther off no dash meets it
_SKULL_AHEAD = 120.0  # a skull, too
_STONE_RING, _PHASE_RING = 1600.0, 3000.0  # how far they grow, across
_PHASE_WAIT = 3.0  # from his bar's refill to the ring at the latest
_SKULL_CIRCLE = 1250.0 / math.radians(70)  # the tightest turn of a skull, as a radius
_HELD = 0.15  # a dart this much later than its pose says has no date
_STONE_WORN = 0.5  # health of a stone: destroyed ones were last seen below it, burnt-out ones above (live119)
_SAME_STONE = 60.0  # they lie still
_AMMO_FUSE = 5.1  # AttackAndDie waits 0.1 before the five it counts down
_URN = "HadesTombstone"
_HANDS_REACH, _HANDS_SCALE = 380.0, 0.55
_HANDS_LIVE = 0.3 + 1.0  # fuse and blast duration in EnemyProjectiles.sjson
_HANDS_APPROACH = 600.0


@dataclass
class _Attack:
    kind: str
    name: str
    began: float
    launch: float  # game time
    place: tuple[float, float]
    axis: float  # towards the hero, or his drawn facing where he no longer turns
    fired: bool = False
    all_round: bool = False
    held: bool = False  # the pose lasts longer than it should: only the launch tells when
    placed: float = -math.inf  # when `place` was last drawn after the wind-up
    turned: float = -math.inf  # his beams: when `axis` was last drawn or reckoned
    guess: bool = False  # back out of hiding, no pose seen yet: it may be any of his blows
    reckoned: bool = False  # his beams: taken as launched by the wind-up's time, no launch seen
    usual: float = 0.0  # Hades: what this wind-up takes when nothing slows him; 0 where that tells nothing
    slow: float = 1.0  # how many times as long he is taken to need for it, and once launched did
    unseen: bool = False  # taken as launched by its time, with the pose gone and no launch listed yet


@dataclass
class _Blow:
    left: float  # seconds until it can hit
    zone: object
    lasts: float = 0.0
    follows: bool = False  # no walk gets out of its way
    early: float = 0.0  # dash this much sooner than for others
    leave: bool = False  # more blows follow: get away from the start
    hold: bool = False  # Hades' cast: like his melee, no swing just before its dash


def _arc_way_left(since):
    """How far a swing of his arc combo still carries him, so long after its launch."""
    return _ARC_LUNGE * min(1.0, max(0.0, 1 - since / _ARC_LUNGES))


def _place(unit):
    x, y = unit.get("x"), unit.get("y")
    return (float(x), float(y)) if isinstance(x, (int, float)) and isinstance(y, (int, float)) else None


def _bearing(start, end) -> float:
    return math.atan2(start[1] - end[1], end[0] - start[0])


def _ahead(place, axis, reach):
    return place[0] + reach * math.cos(axis), place[1] - reach * math.sin(axis)


class StyxFights:
    def __init__(self, zone, ring):
        self._ring = ring
        self._zone = zone  # the policy's `_RangedZone`
        self.reset()

    def reset(self) -> None:
        self.attacks: dict = {}  # id -> _Attack
        self.unseen = False  # Hades has faded and not come back
        self.dash_for = math.inf  # seconds until the next blow that only a dash avoids
        self.fan = None  # where his three beams come from and point, while they are out
        self._hades_seen = None  # when he was last there
        self._hades_place = None  # and where
        self._fade_at = -math.inf  # when his fading was last drawn
        self._refilled = -math.inf  # when his second bar filled
        self._back = -math.inf  # when he reappeared
        self._arc_at = self._combo_at = -math.inf
        self._hp, self._second = None, False
        # His pace at the last launch seen, when that was, and the hero's last blow at him.
        self._slow, self._read_at, self._struck_at = 1.0, -math.inf, -math.inf
        self._chills = self._chilling_blows = False
        self._skulls: list = []  # the two his combo throws aside, as attacks of their own
        self._step_from = None  # (when, where) he was at the last decision
        self._pace = 0.0, 0.0  # his way since then, a second
        self._ammo: dict = {}  # id -> (first seen, place, health, whether it had only just appeared then)
        self._ammo_at = -math.inf  # when he last looked for them
        self._rings: list = []  # (place, when it began, how far it grows)
        self._urns: dict = {}
        self._hands: list = []  # (place, when the urn broke on screen)
        self._urns_at = -math.inf
        self.urn_escape: list = []
        self.wall_dash_offer = None  # (melee zone, seconds until contact)
        self.hold_weapon = False  # a blow of Hades is so close that a swing of Flurry Slash could block the dash

    # What is drawn -------------------------------------------------------

    @staticmethod
    def _missed(place, box) -> bool:
        """Whether one last seen there would still be in the picture, had he only walked on.

        Asked of units that are out of sight, so that it makes no difference
        whether the bridge still lists them (hard rule 5)."""
        return box is None or (box[0] + _EDGE < place[0] < box[1] - _EDGE and box[2] + _EDGE < place[1] < box[3] - _EDGE)

    def _watch_hades(self, now, him, box) -> None:
        if him is None:
            if self._hades_place is not None:
                self.unseen = now - self._fade_at < _FADES or self._missed(self._hades_place, box)
                self._hades_place = None
            return
        if self.unseen and now - self._hades_seen > _AWAY:
            self._back = now - _DRAWN_FROM
        self._hades_seen, self._hades_place, self.unseen = now, _place(him), False
        hp = him.get("hpFrac")
        if hp is not None:
            if self._hp is not None and self._hp < 0.5 and hp > self._hp + 0.4:
                self._second, self._refilled = True, now
                self.attacks.pop(him["id"], None)
            self._hp = hp
        pose = (him.get("windup") or {}).get("name")
        self._second |= pose in (_ARC, _BEAM, _WRATH)
        if pose == _FADE:
            self._fade_at = now
        fired = him.get("firedAgo")
        if fired is not None and pose is None and 0 < now - fired - self._refilled < _PHASE_WAIT:
            # His first launch with the new bar has no wind-up: the ring that clears the floor.
            self._rings.append((_place(him), now - fired + 0.1, _PHASE_RING))
            self._refilled = -math.inf

    def _wound_up(self, now, unit, position):
        """The attack this unit's drawn wind-up announces, or None."""
        pose = unit.get("windup") or {}
        cue, name, place = pose.get("name"), unit.get("name"), _place(unit)
        began = now - (pose.get("ago") or 0.0)
        axis = _bearing(place, position)
        facing = math.radians(unit["angle"]) if unit.get("angle") is not None else axis
        if name == HADES and cue in _HADES:
            kind, wait = _HADES[cue]
            all_round = kind == "beam" and self._half_gone
            if all_round:
                wait = _BEAM_ALL_ROUND
            if kind == "spin" and now - self._arc_at < 1.2:
                wait = _CHAINED_SPIN
            if kind == "thrust":
                axis = facing
                if now - self._combo_at < 0.8:
                    wait = _CHAINED_THRUST
            if self._second and self._half_gone:
                wait *= _ENRAGED
            usual, slow = wait, self._pace_guess(now)
            launch = began + usual * slow
            # The beam pose can enter the picture mid-charge, with its own clock.
            if kind != "beam" and now - self._back < _BACK + 0.2 and began < self._back + 0.2:
                launch = began + _FADE_IN + min(_LAST_WAIT, wait)
                usual, slow = 0.0, 1.0
            if self._second and self._hp == 0.5 and kind != "beam":
                usual, slow = 0.0, 1.0  # just above half or below it: how long it takes tells nothing
            if kind == "combo":
                return self._combo_from(began, facing, place, position)
            if kind in ("cast", "beam"):
                # Casts can go off to his sides.
                axis = facing
            return _Attack(kind, name, began, launch, place, axis, all_round=all_round, usual=usual, slow=slow)
        if cue == _BITE and name in _RATS:
            return _Attack("bite", name, began, began + 0.5, place, facing)
        if cue in (_DART, _MINIGUN) and name in _SATYRS:
            wait = 0.35 if cue == _MINIGUN else 0.6 if name.endswith("Elite") else 0.8
            return _Attack("dart", name, began, began + wait, place, axis)
        return None

    def _pace_guess(self, now) -> float:
        """How many times as long as usual his next wind-up takes: as the last one seen, if the hero's
        own blows keep the Chill up. That of a Call or a dash comes and goes between two attacks.
        An old reading is none: a swing near him may miss, or fall while nothing can hurt him."""
        return self._slow if self._chilling_blows and now - min(self._read_at, self._struck_at) <= _COLD else 1.0

    def _watch_chill(self, now, him, position, chill) -> None:
        self._chills, self._chilling_blows, swung = chill
        if swung and him is not None and math.dist(position, _place(him)) < _STRUCK:
            self._struck_at = now

    def _read_pace(self, attack) -> None:
        """He was seen to wind up and to launch: that shows whether he is slowed."""
        slow = (attack.launch - attack.began) / attack.usual if self._chills and attack.usual >= _SHORT else 0.0
        if 0.9 <= slow <= _NO_PACE:  # else it was not the launch of this wind-up
            attack.slow = self._slow = min(slow, _SLOWEST) if slow > _UNSLOWED else 1.0
            self._read_at = attack.launch

    @property
    def _half_gone(self) -> bool:
        """Below half of his bar his blows come faster. It can read 0 while he still fights."""
        return self._hp is not None and self._hp <= 0.5

    def _combo_from(self, thrown, facing, place, position):
        """The thrust that follows the second skull: 0.1 s, his turn to the hero, 0.1 s."""
        wait = _HADES[_COMBO_CAST][1] * (_ENRAGED if self._second and self._half_gone else 1.0) * self._pace_guess(thrown)
        axis = _bearing(place, position)
        return _Attack("combo", HADES, thrown,
                       thrown + wait + abs(math.remainder(axis - facing, math.tau)) / _TURN, place, axis)

    def _follow(self, now, step, position, seen, box) -> None:
        """Bring the known attacks up to what is drawn now."""
        for ident, unit in seen.items():
            drawn, known = self._wound_up(now, unit, position), self.attacks.get(ident)
            fired = unit.get("firedAgo")
            if known is not None and known.name != unit.get("name"):
                del self.attacks[ident]  # the number now belongs to another
                known = None
            if (drawn is None and known is not None and known.kind == "cast" and known.name == HADES and known.fired
                    and fired is not None
                    and _COMBO_THROWS[0] < now - fired - known.launch < _COMBO_THROWS[1]):
                # The second throw of his combo. Its own pose lasts no time, so
                # the launch is what shows it; then he turns and thrusts.
                drawn = self._combo_from(now - fired, known.axis + math.pi, _place(unit), position)
                self._combo_at = now
            if drawn is not None:
                held = drawn.kind == "dart" and now > drawn.launch + _HELD
                if (known is not None and known.kind == drawn.kind and not known.fired
                        and abs(known.began - drawn.began) < 0.2):
                    # One wind-up, also where his health passes a mark in the middle of it.
                    drawn.launch, drawn.all_round = known.launch, known.all_round
                    drawn.usual, drawn.slow = known.usual, known.slow
                    launched = fired is not None and now - fired > known.began + 0.05
                    if self._chills and drawn.usual and drawn.slow < _CHILLED and now > drawn.launch + 0.03 and not launched:
                        # Still winding up when the blow was due: he is slowed after all.
                        drawn.launch, drawn.slow = drawn.began + _CHILLED * drawn.usual, _CHILLED
                if held:
                    # A Satyr can stand in this pose for seconds (3.3 s in live114),
                    # still turning after him. Nothing shows when it lets go but
                    # the launch, and from there the darts still have to fly.
                    drawn.launch, drawn.held = now, True
                if drawn.kind == "combo" and known is not None and known.kind == "cast":
                    # One was thrown to each side of him, and both turn after the hero.
                    self._skulls = [replace(known, fired=True),
                                    replace(known, launch=drawn.began, fired=True, axis=known.axis + math.pi)]
                self.attacks[ident] = drawn
                continue
            if known is None:
                if unit.get("name") == HADES and now - self._back < _BACK - 0.05:
                    # Back, and about to strike with something. Of all he can
                    # do, the spin reaches farthest round him.
                    self.attacks[ident] = _Attack("spin", HADES, self._back, self._back + _BACK,
                                                  _place(unit), _bearing(_place(unit), position), guess=True)
                continue
            known.place, known.placed = _place(unit), now
            # Back in the picture as the second swing of a combo leaves, that is not the first.
            second = known.kind == "arc" and fired is not None and now - fired > known.launch + 0.2
            # Taken for slowed he may yet strike at the usual time.
            due = known.began + known.usual if known.slow > 1 else known.launch
            stone = (known.kind == "spin" and not known.guess
                     and fired is not None and now - fired < due - _SPIN_EARLY)
            # A boon's puddles leave him up to half a second before his beams do.
            puddle = known.kind == "beam" and fired is not None and now - fired < due - _BEAM_EARLY
            # Taken as launched, he may be seen to have done so later, or, taken for slowed, sooner than reckoned.
            off = now - fired - known.launch if fired is not None else math.inf
            sooner = due - known.launch if known.slow > 1 else 0.0
            if known.reckoned and off and sooner - _BEAM_EARLY * (known.slow > 1) <= off <= _BEAM_LATE:
                known.launch, known.reckoned = now - fired, False  # the real one, seen after all
                self._read_pace(known)
            elif known.unseen and off and sooner - 0.02 * (known.slow > 1) <= off <= _LISTED:
                known.launch, known.unseen = now - fired, False  # this look fell between pose and launch
                self._read_pace(known)
                if known.kind in ("spin", "arc", "cast") and unit.get("angle") is not None:
                    known.axis = math.radians(unit["angle"])
            if (fired is not None and now - fired > known.began + 0.05 and not known.fired
                    and not second and not stone and not puddle):
                known.launch, known.fired, known.held = now - fired, True, False
                self._read_pace(known)
                if known.kind in ("spin", "arc", "cast") and unit.get("angle") is not None:
                    known.axis = math.radians(unit["angle"])
            elif known.held:
                continue  # a frame can lie between pose and launch; known a while longer, still without a dodge
            elif not known.fired and now >= known.launch - 0.02:
                known.fired, known.reckoned = True, known.kind == "beam"
                known.unseen = self._chills and known.name == HADES and known.usual > 0 and not known.reckoned
                if known.kind == "arc" and unit.get("angle") is not None:
                    known.axis = math.radians(unit["angle"])  # both swings keep one line
            elif not known.fired and known.name != HADES and now < known.launch - step - 0.05:
                # Hades strikes on time even where his pose was gone long before (twice in live119).
                del self.attacks[ident]  # broken off before his eyes
                continue
            if known.kind == "arc":
                self._arc_at = now
            elif known.kind == "combo":
                self._combo_at = now
            elif known.kind == "beam" and known.fired and unit.get("angle") is not None:
                known.axis, known.turned = math.radians(unit["angle"]), now
        for ident, attack in list(self.attacks.items()):
            # Without a launch look, the visible beam wind-up still gives a time to start tracking its turn.
            if attack.kind == "beam" and ident not in seen and not attack.fired and now >= attack.launch:
                attack.fired = attack.reckoned = True
                # He turns with the hero up to the launch: within 3 degrees in 17 recorded casts (handoff 395).
                attack.axis = _bearing(attack.place, position)
            if attack.kind == "beam" and attack.fired and attack.turned < now:
                self._turn_beams(attack, now, position)
            # What has been thrown flies on without him.
            gone = (ident not in seen and not (attack.fired and attack.kind in ("cast", "dart"))
                    and (attack.held or self._missed(attack.place, box)))
            if gone or now > attack.launch + self._lasts(attack):
                del self.attacks[ident]
        for unit in seen.values():
            pose = (unit.get("windup") or {}).get("name")
            if pose == _ARC:
                self._arc_at = now
            elif pose == _COMBO_CAST:
                self._combo_at = now

    @staticmethod
    def _turn_beams(attack, now, position) -> None:
        """With his facing not drawn. His beams cross the picture also when he is out of it, and go on turning
        after the hero (handoff 375)."""
        off = math.remainder(_bearing(attack.place, position) - attack.axis, math.tau)
        turn = (_BEAM_TURN_ALL if attack.all_round else _BEAM_TURN) * max(0.0, now - max(attack.turned, attack.launch))
        attack.axis += math.copysign(min(abs(off), turn), off)
        attack.turned = now

    @staticmethod
    def _lasts(attack) -> float:
        if attack.name == "SatyrRangedMiniboss":
            return 1.5
        beams = _BEAM_FIRES * attack.slow + _BEAM_LATE * attack.reckoned  # they may have left him later than reckoned
        return {"spin": 0.32, "thrust": 0.3, "combo": 0.3, "arc": 0.6, "beam": beams,
                "cast": 1.8, "bite": 0.18, "dart": 0.75}[attack.kind]

    # What it covers ------------------------------------------------------

    def _lane(self, origin, axis, reach, width):
        return self._zone(origin, width, ((math.sin(axis), math.cos(axis)),), forward_reach=reach, near=width - 60)

    def _shot(self, attack, position, now, delay, speed, reach, width):
        """A shot towards the hero, as the last moment before it arrives."""
        axis = attack.axis if attack.fired or attack.kind == "cast" else _bearing(attack.place, position)
        off = abs(math.remainder(_bearing(attack.place, position) - axis, math.tau))
        distance = math.dist(attack.place, position)
        most, longer = math.radians(50), 1.0
        if attack.kind == "cast":
            # A skull thrown aside turns after him, on a circle at the tightest.
            bend = math.asin(min(1.0, distance / (2 * _SKULL_CIRCLE)))
            most = bend + math.atan2(width, distance)
            longer = min(off, bend) / math.sin(min(off, bend)) if min(off, bend) > 0.01 else 1.0
        if distance * longer > reach or off > most:
            return []
        start = attack.launch + delay - now
        if attack.kind == "cast":
            # He may be walking to meet it, before the launch as after it.
            meets = sum(pace * (there - here) for pace, there, here in zip(self._pace, attack.place, position))
            meets = max(0.0, min(1.5 * WALK, meets / max(1.0, distance)))
            left = (speed * start + distance * longer - _SKULL_AHEAD) / (speed + meets)
            left = max(left, start) if start > 0 else left
        else:
            left = start + max(0.0, distance * longer - 2 * HERO) / speed
        # It turns after him and is faster than his dash, so the dash goes
        # across its way or to meet it: the way out leads off a circle behind him.
        behind = _ahead(position, _bearing(attack.place, position), width)
        return [_Blow(left, self._zone(behind, 2 * width), follows=True, early=0.04,
                      hold=attack.name == HADES and attack.kind == "cast")]

    def _three_darts(self, attack, position, now):
        """Three straight darts 30 degrees apart, 0.1 s one after the other.

        Which side comes first the data does not say (ProjectileOffsetStart is
        CENTER), so each of the three ways counts as open to all of them."""
        axis = attack.axis if attack.fired else _bearing(attack.place, position)
        ways = tuple((math.sin(way), math.cos(way)) for way in (axis - math.radians(30), axis, axis + math.radians(30)))
        left = attack.launch + max(0.0, math.dist(attack.place, position) - 2 * HERO) / 2000.0 - now
        # Until the launch he turns with the hero: no walk leads out of it.
        return [_Blow(left, self._zone(attack.place, 40 + HERO, ways, forward_reach=1000.0), 0.2,
                      follows=not attack.fired)]

    def _blows(self, attack, position, now):
        place, axis, kind, start = attack.place, attack.axis, attack.kind, attack.launch - now
        if kind == "spin":
            left = start + 0.14
            if attack.fired:
                # The blast goes along with his lunge: from where he is at its start to where he stops.
                first = _SPIN_SPEED * min(0.14, max(0.0, left))
                last = max(first, _SPIN_LUNGE - _SPIN_SPEED * min(_SPIN_LUNGE / _SPIN_SPEED, max(0.0, -start)))
                return [_Blow(left, self._zone(_ahead(place, axis, (first + last) / 2),
                                               660 + HERO + (last - first) / 2, y_scale=0.65), 0.18)]
            # He turns to the hero until the launch: whichever way, the lunge follows.
            return [_Blow(left, self._zone(place, 660 + HERO + _SPIN_LUNGE, y_scale=0.78), 0.18)]
        if kind in ("thrust", "combo"):
            axis = _bearing(place, position) if kind == "combo" else axis
            return [_Blow(start + min(0.2, max(0.0, math.dist(place, position) - 100 - HERO) / 3000.0),
                          self._lane(place, axis, 900.0, 100 + HERO + 15), 0.1)]
        if kind == "cast":
            return self._shot(attack, position, now, 0.1, 1250.0, 2000.0, 110.0)
        if kind == "dart":
            if attack.name == "SatyrRangedElite":
                return self._three_darts(attack, position, now)
            burst = attack.name == "SatyrRangedMiniboss"
            blows = self._shot(attack, position, now, 0.0, 2000.0, 2000.0 if burst else 1000.0, 80.0)
            left = start + math.dist(place, position) / 2000.0
            if burst and attack.fired and left < 0.05:
                # Up to seven darts, one after the other: out of their way after the first.
                blows.append(_Blow(left, self._zone(place, 40 + HERO, ((math.sin(axis), math.cos(axis)),),
                                                    spread=math.tan(math.radians(15)), forward_reach=2000.0), 0.45))
            return blows
        if kind == "arc":
            reach = 400 + HERO
            if not attack.fired and start > -0.05:
                return [_Blow(start + 0.03, self._zone(place, reach + _ARC_LUNGE), 0.2, leave=True)]
            # Gone from the picture before the first swing, he still strikes on time, twice.
            # The second swing keeps the line of the first.
            # Each lunges anew, so what is left of both lies between him and its end.
            again = (0.15 + 0.2 * (_ENRAGED if self._half_gone else 1.0)) * attack.slow
            since = attack.placed - attack.launch  # his place is from then
            first, second = _arc_way_left(since), _arc_way_left(since - again)
            return [_Blow(start + 0.03, self._zone(_ahead(place, axis, first), reach), 0.2),
                    _Blow(start + again + 0.03, self._zone(_ahead(place, axis, first + second), reach), 0.2)]
        if kind == "bite" and attack.name == "RatThugMiniboss":
            return [_Blow(start, self._lane(place, axis, 600.0, 140 + HERO), 0.16)]  # it leaps along with the bite
        if kind == "bite":
            return [_Blow(start, self._zone(_ahead(place, axis, 120), 210 + HERO, y_scale=0.62), 0.1)]
        return []

    def _beams(self, attack, position, step):
        """Three beams 30 degrees apart, or eighteen all round. They follow the hero slowly."""
        left, distance = attack.launch - self._now, math.dist(attack.place, position)
        towards = _bearing(attack.place, position)
        if not attack.fired and left > max(0.1, step) - 0.05:  # he still turns with the hero
            if attack.all_round and left < 0.9:
                return [self._zone(attack.place, _FAR)], False
            return [], False
        axis, facing = attack.axis if attack.fired else towards, []
        off = abs(math.remainder(towards - axis, math.tau))
        if not attack.all_round and (distance <= _BESIDE or off > math.radians(30)):
            # Out of the whole fan, to his side: he needs seconds to turn there.
            sweep = distance * _BEAM_TURN * _BEAM_LEAD
            zone = self._zone(attack.place, _BEAM_WIDTH + sweep, ((math.sin(axis), math.cos(axis)),),
                              spread=math.tan(math.radians(30)), forward_reach=2300.0, near=_BEAM_WIDTH + sweep)
            urgent = zone.clearance(position, position) < 1
        else:
            spokes, apart = (range(18), 20.0) if attack.all_round else ((-1, 0, 1), 30.0)
            rate = _BEAM_TURN_ALL if attack.all_round else _BEAM_TURN

            def room(angle):
                """Beside a beam, for so much turning, as far as the gap allows; never less than the beam itself."""
                return max(_BEAM_WIDTH, min(_BEAM_WIDTH + distance * angle,
                                            0.95 * distance * math.sin(math.radians(apart / 2))))

            def swept(seconds):
                """What the beams sweep from now on. They turn after him, so all of it lies on one side of each,
                and the way out leads round with them, not straight outwards (handoff 381)."""
                turn = min(off, rate * seconds)
                middle = axis + math.copysign(turn / 2, math.remainder(towards - axis, math.tau))
                axes = [middle + math.radians(spoke * apart) for spoke in spokes]
                return self._zone(attack.place, room(turn / 2), tuple((math.sin(on), math.cos(on)) for on in axes),
                                  forward_reach=2300.0)

            # He walks in good time; the dash is for a beam that is there before his next step.
            zone = swept(max(step, _BEAM_LEAD))
            # `swept(0)`: where the gaps are narrow the room is cut short, and a beam just passed falls out of it.
            urgent = any(swept(seconds).clearance(position, position) < 1 for seconds in (step, 0.0))
            # Once he has crossed the beam Hades faces along, they all turn back after him: that one needs its
            # room on both sides, or a dash through it lands where it is a moment later.
            facing = [self._zone(attack.place, room(rate * step), ((math.sin(axis), math.cos(axis)),),
                                 forward_reach=2300.0)]
        merged = [self._zone(attack.place, _MERGED)] if attack.all_round else []
        return [zone, *facing, *merged], urgent

    def _ring_ways(self, position, now, step, open_ways, dash_ready_in=lambda seconds: True):
        """The rings on their way to him, and whether to dash now.

        A ring outruns him and is caught up by no walk. It leaves him one short
        moment for a dash across its way, a longer one for a dash to meet it."""
        self._rings = [ring for ring in self._rings if now < ring[1] + (ring[2] + 40.0) / _RING]
        # A stone that he saw appear burns out at a known time. Close to it that
        # is all the warning there is.
        coming = [(place, since + _AMMO_FUSE, _STONE_RING) for since, place, _, fresh in self._ammo.values() if fresh]
        # Beside it he only runs ahead of the ring with a dash, so he is not to be there.
        stones = [self._zone(place, _STONE_NEAR, y_scale=0.5) for place, began, _ in coming if 0 < began - now < _STONE_LEAVE]
        rings, due, headings = [], False, None
        for place, began, reach in (*self._rings, *coming):
            front = _RING * (now - began)
            flat = math.hypot(position[0] - place[0], (position[1] - place[1]) / 0.5)
            if not -_RING_TAIL < flat - front < _RING_SOON * _RING or flat > reach + _RING_AHEAD:
                continue
            if flat > front:
                self.dash_for = min(self.dash_for, max(0.0, flat - front - _RING_AHEAD) / _RING)
            ring = self._ring(place, _RING_AHEAD, y_scale=0.5, start=position, front=front, reach=reach)
            headings = open_ways() if headings is None else headings
            # A wait that lets the ring reach him first is no choice.
            ways = {wait: replace(ring, front=front + _RING * wait).ways(headings)
                    if not wait or flat - front - _RING * wait >= _RING_AHEAD else (0, 0)
                    for wait in (0.0, step + 0.02, 2 * step + 0.02, 3 * step + 0.02)}
            ready = next((wait for wait, found in ways.items() if any(found) and dash_ready_in(wait)), None)
            if ready is None:
                # No dash helps, and he does what he would have done. Only when the next one
                # is all but back does he begin no swing: it is for what comes behind the ring.
                if flat - front < _RING_BRACE and not dash_ready_in(0.0) and dash_ready_in(max(ways)):
                    due = True
                    rings.append(ring)
                continue
            # Now, unless the next decision has a better choice and even a late
            # one still has any. Or he holds himself ready for a dash that comes back in time.
            here, later, late = list(ways.values())[:3]
            now_or_never = ready > 0 or here >= later or not any(late)
            due |= now_or_never
            rings.append(replace(ring, passing=now_or_never))
        # The dash through one must not end in another.
        return stones + (rings if due else []), due

    def _watch_ammo(self, now, units, drawn) -> None:
        # Only what shows now: a number may turn up again at a place he cannot see.
        listed = {unit["id"]: unit for unit in units if unit.get("name") == AMMO and unit.get("id") is not None
                  and _place(unit) is not None and not unit.get("lastSeen") and drawn(_place(unit))}
        gap, self._ammo_at = now - self._ammo_at, now
        for ident, (since, place, left, fresh) in list(self._ammo.items()):
            unit = listed.get(ident)
            if drawn(place) and unit is not None and math.dist(_place(unit), place) < _SAME_STONE:
                if fresh and now - since > _AMMO_FUSE + 0.15:
                    self._ammo[ident] = since, place, left, False  # not burnt out when it should have: its date was wrong
                continue
            if not drawn(place) and now - since < _AMMO_FUSE:
                continue
            del self._ammo[ident]
            if fresh:
                # Gone sooner, he has destroyed it.
                if now - since > _AMMO_FUSE - 0.4:
                    self._rings.append((place, min(now, since + _AMMO_FUSE), _STONE_RING))
            elif drawn(place) and drawn(place, before=True) and left > _STONE_WORN and gap < 0.4:
                # One that lay there already when he came near tells it only by its
                # health, and not always (two of live119's seven were destroyed from
                # 0.66 and 0.84), and when only by its going before his eyes.
                self._rings.append((place, now, _STONE_RING))
        for ident, unit in listed.items():
            # New where he saw the bare ground a moment ago, it has only just appeared.
            known = self._ammo.get(ident, (now, None, 0.0, gap < 0.4 and drawn(_place(unit), before=True)))
            self._ammo[ident] = known[0], _place(unit), unit.get("hpFrac") or 0.0, known[3]

    def _watch_urns(self, now, breakables, drawn) -> None:
        """A green urn breaking in view is the warning for the hands."""
        self._hands = [(place, broke) for place, broke in self._hands if now - broke < _HANDS_LIVE]
        if breakables is None:
            self._urns.clear()  # a missing observation cannot confirm the break
            return
        visible = {}
        for unit in breakables:
            if unit.get("name") == _URN and unit.get("id") is not None:
                place = _place(unit)
                if place is not None and drawn(place):
                    visible[unit["id"]] = place
        if now - self._urns_at <= 0.25:
            self._hands.extend((place, now) for ident, place in self._urns.items()
                               if ident not in visible and drawn(place))
        self._urns, self._urns_at = visible, now

    def _hand_zones(self, position):
        zones = []
        reach = _HANDS_REACH + HERO
        for place, _ in self._hands:
            distance = math.hypot(position[0] - place[0], (position[1] - place[1]) / _HANDS_SCALE)
            if distance <= _HANDS_APPROACH:
                zones.append(self._zone(place, reach, y_scale=_HANDS_SCALE))
        return zones

    # What to do ----------------------------------------------------------

    @staticmethod
    def _latest(lasts, step) -> float:
        """Dash at the first decision with no more than this left.

        The decision falls anywhere within one step before it. The dash should
        cover the blow from its start to its end; where one step is too long
        for that, it is as often a little early as a little late."""
        first, last = _DASH[0], _DASH[1] - lasts
        return min(last, first + step + 0.02) if last - first >= step + 0.02 else (first + last + step) / 2

    def look(self, now, step, position, units, lost_sight, dash_ready_in, box=None, drawn=lambda place, before=False: True,
             open_ways=lambda: range(8), breakables=None, chill=(False, False, False)):
        """Zones to keep out of, and whether only a dash still helps.

        `units` are the enemies the bridge lists, `lost_sight` tells which of
        them the hero cannot see, `dash_ready_in(s)` whether he can dash by then,
        `box` the part of the picture in which he can, and `drawn(place)`
        whether a thing lying there shows, which reaches farther. An empty
        `breakables` list records a view of the floor with no urns left.
        `chill`: whether he holds a boon of Demeter's, whether one that chills
        with each blow of his sword, and whether he has just swung it."""
        self.fan, self._now, self.dash_for = None, now, math.inf
        self.urn_escape = []
        self.wall_dash_offer = None
        self.hold_weapon = False
        if position is None:
            return [], False
        before, self._step_from = self._step_from, (now, position)
        self._pace = (tuple((here - there) / (now - before[0]) for here, there in zip(position, before[1]))
                      if before is not None and 0 < now - before[0] < 0.5 else (0.0, 0.0))
        seen = {unit["id"]: unit for unit in units
                if unit.get("id") is not None and _place(unit) is not None and not unit.get("lastSeen") and not lost_sight(unit["id"])}
        him = next((unit for unit in seen.values() if unit.get("name") == HADES), None)
        self._watch_hades(now, him, box)
        self._watch_chill(now, him, position, chill)
        self._watch_ammo(now, units, drawn)
        self._watch_urns(now, breakables, drawn)
        self._follow(now, step, position, seen, box)
        zones, due, blows = [], False, []
        for attack in self.attacks.values():
            if attack.kind == "beam":
                beams, urgent = self._beams(attack, position, step)
                if attack.fired and not attack.all_round:
                    self.fan = attack.place, attack.axis
                zones.extend(beams)
                due |= urgent
            elif not attack.held:
                melee = attack.name == HADES and attack.kind in ("spin", "arc", "thrust", "combo")
                blows.extend((blow, melee) for blow in self._blows(attack, position, now))
        self._skulls = [skull for skull in self._skulls if now <= skull.launch + self._lasts(skull)]
        for skull in self._skulls:
            blows.extend((blow, False) for blow in self._blows(skull, position, now))
        rings, ring_due = self._ring_ways(position, now, step, open_ways, dash_ready_in)
        zones.extend(rings)
        due |= ring_due
        inside_windup = False
        # A wall-stopped dash may leave him in melee reach. It is only useful
        # if there is no persistent hazard waiting for the protection to end.
        wall_dash_safe = (not self._rings and not self._hands and not rings
                          and not any(a.kind == "beam" for a in self.attacks.values())
                          and not any(fresh and since + _AMMO_FUSE <= now + _DASH[1]
                                      for since, _, _, fresh in self._ammo.values()))
        for blow, melee in blows:
            if blow.left < -0.05 - blow.lasts:
                continue
            gap = blow.zone.clearance(position, position)
            inside = gap < 1
            walk = (1 - gap) * blow.zone.margin / WALK
            latest = self._latest(blow.lasts, step)
            urgent = inside and blow.left <= latest + blow.early
            due |= urgent
            if wall_dash_safe and melee and urgent and blow.left >= 0:
                self.wall_dash_offer = blow.zone, blow.left
            if inside and (blow.follows or walk >= blow.left - step):
                self.dash_for = min(self.dash_for, blow.left)
            if ((blow.hold or melee) and inside and not urgent and blow.left <= _SWING_HOLD
                    and (blow.follows or walk >= blow.left - step)
                    and dash_ready_in(blow.left - latest)):
                self.hold_weapon = True
            # Too deep to walk out: the dash is for the blow. Until then he fights on.
            if (not inside or urgent or blow.left <= _HOLD or walk < blow.left - step
                    or blow.leave or not dash_ready_in(blow.left - latest)) and (urgent or not blow.follows):
                zones.append(blow.zone)
            elif blow.left > _HOLD and not blow.follows:
                inside_windup = True
        # An existing dodge keeps its route and dash. An urn steers the walk
        # when there is no other attack to dodge at this decision.
        if not due and not inside_windup and all(zone.clearance(position, position) >= 1 for zone in zones):
            self.urn_escape = self._hand_zones(position)
        return zones, due
