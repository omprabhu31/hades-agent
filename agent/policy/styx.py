"""Attacks of the Temple of Styx and of Hades, timed from what is drawn (handoff 237).

A drawn wind-up tells which attack comes, when it hits and what it covers. The
numbers are the game's own data (table in collab/handoffs/237-styx-fights.md);
none of them is measured in a fight yet. `StyxFights.look` turns the enemies in
view into zones for the policy's ordinary dodging and says whether only a dash
still helps. It keeps no unit that the hero cannot see.
"""

import math
from dataclasses import dataclass

HADES, HADES_ROOM = "Hades", "D_Boss01"
AMMO = "HadesAmmo"

_SPIN = ("HadesSpinPreview", "HadesBattleAttackSpin_Start")
_THRUST = "HadesBattleBidentFlurry_Start"
_CAST = "HadesBattleAttackRange_StartHold"
_COMBO_CAST = "HadesBattleAttackRange_Start"
_ARC = "HadesBattleAttackArcOne_Start"
_BEAM = "HadesBattleCastBeam_Start"
_CLEAR = "HadesBattleAttackArcTwo_Start"
_WRATH = "HadesBattleWrathTwo_Start"
_BITE = "EnemyRatThugAttackBite_Start"
_DART = "SatyrRangedAttack_Start"
_MINIGUN = "SatyrMinibossRangedAttack_Start"
_RATS = ("RatThug", "RatThugElite", "RatThugMiniboss")
_SATYRS = ("SatyrRanged", "SatyrRangedElite", "SatyrRangedMiniboss")

# Pose of Hades: the attack, and seconds from its start to the launch.
_HADES = {**{pose: ("spin", 0.6) for pose in _SPIN}, _THRUST: ("thrust", 0.35), _CAST: ("cast", 0.5),
          _COMBO_CAST: ("combo", 0.2), _ARC: ("arc", 0.65), _BEAM: ("beam", 2.0), _CLEAR: ("ring", 1.0)}
CUES = frozenset(_HADES) | {_BITE, _DART, _MINIGUN}
_CHAINED_SPIN = 0.35  # the spin that ends his arc combo
_CHAINED_THRUST = 0.1  # the thrust that ends his cast combo
_BEAM_ALL_ROUND = 1.5
_ENRAGED = 0.8  # of every wind-up, in the second half of the second bar
_BACK = 0.5  # at most this long after he reappears he launches
_AWAY = 0.6  # gone from the picture for longer than this, he has gone unseen

HERO = 35.0  # room for the hero's own size
WALK = 540.0
_HOLD = 0.45  # a dodge that needs the dash: fight on until this long before the blow
_DASH = (-0.05, 0.15)  # of the time left; the dash protects from 0.05 to 0.29 s after the decision
_SPIN_LUNGE, _ARC_LUNGE = 190.0, 200.0
_BEAM_FIRES = 3.1
_BEAM_WIDTH = 24.0 + HERO
_BEAM_LEAD = 0.3  # seconds of his turning to keep ahead of
_BESIDE = 420.0  # from so near a dash leads out of the fan of three
_FAR = 520.0  # where the gaps between eighteen beams are wide enough to walk in
_RING = 875.0  # speed of the growing rings
_AMMO_FUSE = 5.0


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


@dataclass
class _Blow:
    left: float  # seconds until it can hit
    zone: object
    lasts: float = 0.0
    follows: bool = False  # no walk gets out of its way
    early: float = 0.0  # dash this much sooner than for others
    leave: bool = False  # more blows follow: get away from the start


def _place(unit):
    x, y = unit.get("x"), unit.get("y")
    return (float(x), float(y)) if isinstance(x, (int, float)) and isinstance(y, (int, float)) else None


def _bearing(start, end) -> float:
    return math.atan2(start[1] - end[1], end[0] - start[0])


def _ahead(place, axis, reach):
    return place[0] + reach * math.cos(axis), place[1] - reach * math.sin(axis)


class StyxFights:
    def __init__(self, zone):
        self._zone = zone  # the policy's `_RangedZone`
        self.reset()

    def reset(self) -> None:
        self.attacks: dict = {}  # id -> _Attack
        self.unseen = False  # Hades has faded and not come back
        self.fan = None  # where his three beams come from and point, while they are out
        self._hades_seen = None  # when he was last there
        self._back = -math.inf  # when he reappeared
        self._arc_at = self._combo_at = -math.inf
        self._hp, self._second = None, False
        self._ammo: dict = {}  # id -> (first seen, place)
        self._rings: list = []  # (place, when it began)

    # What is drawn -------------------------------------------------------

    def _watch_hades(self, now, him, listed) -> None:
        if him is not None:
            if self._hades_seen is not None and now - self._hades_seen > _AWAY and self.unseen:
                self._back = now
            self._hades_seen, self.unseen = now, False
            hp = him.get("hpFrac")
            if hp is not None:
                self._second |= self._hp is not None and self._hp < 0.35 and hp > self._hp + 0.4
                self._hp = hp
            pose = (him.get("windup") or {}).get("name")
            self._second |= pose in (_ARC, _BEAM, _WRATH)
        elif not listed and self._hades_seen is not None:
            self.unseen = True

    def _wound_up(self, now, unit, position):
        """The attack this unit's drawn wind-up announces, or None."""
        pose = unit.get("windup") or {}
        cue, name, place = pose.get("name"), unit.get("name"), _place(unit)
        began = now - (pose.get("ago") or 0.0)
        axis = _bearing(place, position)
        facing = math.radians(unit["angle"]) if unit.get("angle") is not None else axis
        if name == HADES and cue in _HADES:
            kind, wait = _HADES[cue]
            all_round = kind == "beam" and (self._hp or 1.0) <= 0.5
            if all_round:
                wait = _BEAM_ALL_ROUND
            if kind == "spin" and now - self._arc_at < 1.2:
                wait = _CHAINED_SPIN
            if kind == "thrust":
                axis = facing
                if now - self._combo_at < 0.8:
                    wait = _CHAINED_THRUST
            if self._second and (self._hp or 1.0) <= 0.5:
                wait *= _ENRAGED
            launch = began + wait
            if now - self._back < _BACK + 0.2:
                launch = min(launch, self._back + _BACK)
            if kind == "cast":
                axis = facing  # in his combo the two casts go off to his sides
            return _Attack(kind, name, began, launch, place, axis, all_round=all_round)
        if cue == _BITE and name in _RATS:
            return _Attack("bite", name, began, began + 0.5, place, facing)
        if cue in (_DART, _MINIGUN) and name in _SATYRS:
            wait = 0.35 if cue == _MINIGUN else 0.6 if name.endswith("Elite") else 0.8
            return _Attack("dart", name, began, began + wait, place, axis)
        return None

    def _follow(self, now, step, position, seen, listed) -> None:
        """Bring the known attacks up to what is drawn now."""
        for ident, unit in seen.items():
            drawn, known = self._wound_up(now, unit, position), self.attacks.get(ident)
            fired = unit.get("firedAgo")
            if drawn is not None:
                if (known is not None and known.kind == drawn.kind and not known.fired
                        and abs(known.began - drawn.began) < 0.2):
                    # One wind-up, also where his health passes a mark in the middle of it.
                    drawn.launch, drawn.all_round = known.launch, known.all_round
                self.attacks[ident] = drawn
                continue
            if known is None:
                if unit.get("name") == HADES and now - self._back < _BACK - 0.05:
                    # Back, and about to strike with something. Of all he can
                    # do, the spin reaches farthest round him.
                    self.attacks[ident] = _Attack("spin", HADES, self._back, self._back + _BACK,
                                                  _place(unit), _bearing(_place(unit), position))
                continue
            known.place = _place(unit)
            if fired is not None and now - fired > known.began + 0.05 and not known.fired:
                known.launch, known.fired = now - fired, True
                if known.kind in ("spin", "arc", "cast") and unit.get("angle") is not None:
                    known.axis = math.radians(unit["angle"])
            elif not known.fired and now >= known.launch - 0.02:
                known.fired = True
            elif (not known.fired and now < known.launch - step - 0.05
                  and not (known.name == HADES and now - self._back < _BACK)):
                del self.attacks[ident]  # broken off before his eyes
                continue
            if known.kind == "arc":
                self._arc_at = now
            elif known.kind == "combo":
                self._combo_at = now
            elif known.kind == "beam" and known.fired and unit.get("angle") is not None:
                known.axis = math.radians(unit["angle"])
        for ident in [ident for ident, attack in self.attacks.items()
                      if ident not in listed or now > attack.launch + self._lasts(attack)]:
            attack = self.attacks.pop(ident)
            if attack.kind == "ring" and ident in listed:
                self._rings.append((attack.place, attack.launch + 0.1))
        for unit in seen.values():
            pose = (unit.get("windup") or {}).get("name")
            if pose == _ARC:
                self._arc_at = now
            elif pose == _COMBO_CAST:
                self._combo_at = now

    @staticmethod
    def _lasts(attack) -> float:
        return {"spin": 0.32, "thrust": 0.3, "combo": 0.3, "arc": 0.6, "beam": _BEAM_FIRES,
                "cast": 1.6, "bite": 0.15, "dart": 0.75, "ring": 0.0}[attack.kind]

    # What it covers ------------------------------------------------------

    def _lane(self, origin, axis, reach, width):
        return self._zone(origin, width, ((math.sin(axis), math.cos(axis)),), forward_reach=reach, near=width - 60)

    def _shot(self, attack, position, now, delay, speed, reach, width):
        """A shot towards the hero, as the last moment before it arrives."""
        axis = attack.axis if attack.fired or attack.kind == "cast" else _bearing(attack.place, position)
        off = abs(math.remainder(_bearing(attack.place, position) - axis, math.tau))
        distance = math.dist(attack.place, position)
        if distance > reach or off > math.radians(50):
            return []
        left = attack.launch + delay + max(0.0, distance - 2 * HERO) / speed - now
        # It turns after him and is faster than his dash, so the dash goes
        # across its way or to meet it: the way out leads off a circle behind him.
        behind = _ahead(position, _bearing(attack.place, position), width)
        return [_Blow(left, self._zone(behind, 2 * width), follows=True, early=0.04)]

    def _blows(self, attack, position, now):
        place, axis, kind, start = attack.place, attack.axis, attack.kind, attack.launch - now
        if kind == "spin":
            left = start + 0.14
            on = _SPIN_LUNGE * min(1.0, max(0.0, left / 0.14))
            if attack.fired:
                return [_Blow(left, self._zone(_ahead(place, axis, on), 660 + HERO, y_scale=0.65), 0.18)]
            # He turns to the hero until the launch: whichever way, the lunge follows.
            return [_Blow(left, self._zone(place, 660 + HERO + on, y_scale=0.7), 0.18)]
        if kind in ("thrust", "combo"):
            return [_Blow(start + min(0.2, math.dist(place, position) / 3000.0),
                          self._lane(place, axis, 900.0, 100 + HERO + 15), 0.1,
                          early=0.05 * (kind == "combo"))]
        if kind == "cast":
            return self._shot(attack, position, now, 0.1, 1250.0, 2000.0, 110.0)
        if kind == "dart":
            return self._shot(attack, position, now, 0.0, 2000.0,
                              2000.0 if attack.name == "SatyrRangedMiniboss" else 1000.0, 80.0)
        if kind == "arc":
            reach = 400 + HERO
            if not attack.fired:
                return [_Blow(start + 0.03, self._zone(place, reach + _ARC_LUNGE), 0.2, leave=True)]
            axis = _bearing(place, position)
            return [_Blow(left, self._zone(_ahead(place, axis, _ARC_LUNGE * (left > 0.05)), reach), 0.2)
                    for left in (start + 0.03, start + 0.38)]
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
        axis = attack.axis if attack.fired else towards
        off = abs(math.remainder(towards - axis, math.tau))
        if not attack.all_round and (distance <= _BESIDE or off > math.radians(30)):
            # Out of the whole fan, to his side: he needs seconds to turn there.
            sweep = distance * math.radians(30) * _BEAM_LEAD
            zone = self._zone(attack.place, _BEAM_WIDTH + sweep, ((math.sin(axis), math.cos(axis)),),
                              spread=math.tan(math.radians(30)), forward_reach=2300.0, near=_BEAM_WIDTH + sweep)
        else:
            spokes, apart = (range(18), 20.0) if attack.all_round else ((-1, 0, 1), 30.0)
            axes = [axis + math.radians(spoke * apart) for spoke in spokes]
            sweep = distance * math.radians(22.5 if attack.all_round else 30.0) * step
            width = min(_BEAM_WIDTH + sweep, 0.95 * distance * math.sin(math.radians(apart / 2)))
            zone = self._zone(attack.place, max(1.0, width), tuple((math.sin(on), math.cos(on)) for on in axes),
                              forward_reach=2300.0)
        return [zone], zone.clearance(position, position) < 1

    def _ring_blows(self, position, now):
        rows, kept = [], []
        for place, began in self._rings:
            flat = math.hypot(position[0] - place[0], (position[1] - place[1]) / 0.5)
            if now < began + 3000.0 / _RING:
                kept.append((place, began))
            left = began + max(0.0, flat - 40.0) / _RING - now
            if left <= 0.3:
                # Any dash gets through the thin band; one across his line to it always counts as a way out.
                rows.append(_Blow(left, self._lane(place, _bearing(place, position),
                                                   math.dist(place, position) + 200, 90.0)))
        self._rings = kept
        return rows

    def _watch_ammo(self, now, seen, listed) -> None:
        for ident, unit in seen.items():
            if unit.get("name") == AMMO:
                self._ammo.setdefault(ident, (now, _place(unit)))
        for ident in [ident for ident in self._ammo if ident not in listed]:
            since, place = self._ammo.pop(ident)
            if now - since > _AMMO_FUSE - 0.4:  # sooner, he has destroyed it
                self._rings.append((place, now))

    # What to do ----------------------------------------------------------

    def look(self, now, step, position, units, lost_sight, dash_ready_in):
        """Zones to keep out of, and whether only a dash still helps.

        `units` are the enemies the bridge lists, `lost_sight` tells which of
        them the hero cannot see, `dash_ready_in(s)` whether he can dash by then."""
        self.fan, self._now = None, now
        if position is None:
            return [], False
        listed = {unit.get("id") for unit in units}
        seen = {unit["id"]: unit for unit in units
                if unit.get("id") is not None and _place(unit) is not None and not lost_sight(unit["id"])}
        him = next((unit for unit in seen.values() if unit.get("name") == HADES), None)
        self._watch_hades(now, him, any(unit.get("name") == HADES for unit in units))
        self._watch_ammo(now, seen, listed)
        self._follow(now, step, position, seen, listed)
        # With slow decisions the next one would come too late.
        latest = min(0.24, max(_DASH[1], _DASH[0] + 0.1 + step))
        zones, due, blows = [], False, []
        for attack in self.attacks.values():
            if attack.kind == "beam":
                beams, urgent = self._beams(attack, position, step)
                if attack.fired and not attack.all_round:
                    self.fan = attack.place, attack.axis
                zones.extend(beams)
                due |= urgent
            else:
                blows.extend(self._blows(attack, position, now))
        blows.extend(self._ring_blows(position, now))
        for blow in blows:
            if blow.left < _DASH[0] - blow.lasts:
                continue
            gap = blow.zone.clearance(position, position)
            inside = gap < 1
            walk = (1 - gap) * blow.zone.margin / WALK
            urgent = inside and blow.left <= latest + blow.early
            due |= urgent
            # Too deep to walk out: the dash is for the blow. Until then he fights on.
            if (not inside or urgent or blow.left <= _HOLD or walk < blow.left - step
                    or blow.leave or not dash_ready_in(blow.left - latest)) and (urgent or not blow.follows):
                zones.append(blow.zone)
        return zones, due
