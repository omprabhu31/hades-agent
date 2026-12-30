"""The fans of beams of the Snakestones in the Temple of Styx (handoff 267).

A Snakestone aims one beam at the hero and one to each side (the elite two),
360 units apart at his distance. For 0.8 s they are drawn thin and do no harm.
All of them turn after him by 18 degrees a second at most, so the fan closes on
him. Launched so and followed step by step, some beam lay within 45 units of
the hero in all 391 recorded hits by known launches (live114, live116,
live117); the aimed one alone in 331.

A step off the aimed beam therefore leads towards the next. He must be out of
the whole fan in time, or dash through it. `burns` plays a way forward against
the turning beams and counts what it costs.

Launches he saw count: crystals whose `firedAgo` has passed `CueView`. One out
of view stays where he last saw it. A fan from a crystal he was not looking at
gives itself away when it burns him (`burnt`, handoff 299). So does a beam that
gets past what the map gives as a wall (`pierced`, handoff 320).

Demeter's Chill slows a crystal and its beams with it: they burn on after their
usual time (`lingers`, handoff 360).
"""

import math
from collections import deque
from dataclasses import dataclass, replace

from agent.policy.brimstones import FUSE, WARM

SIDES = {"HeavyRangedForked": 1, "HeavyRangedForkedElite": 2}  # beams on each side of the aimed one
SPACING = 360.0  # ProjectileSpacing (EnemyWeapons.sjson), at the hero's distance
TURN = 18.0  # degrees a second, MaxAdjustRate (EnemyProjectiles.sjson)
REACH = 1330.0  # Range 1300 and a barrel of 30
HALF = 50.0  # half a beam's width with his body
TICK = 0.1  # seconds between two burns of one fan
_SPARED = 0.15  # one decision
# The longest a fan is taken to last: ten stacks of 4% (DemeterSlow, PlayerProjectiles.sjson).
# With MaximumChillBonusSlow it can be a little longer still.
SLOWED = FUSE / 0.6
_HARMLESS = 0.35  # seconds on him without a loss that show that a fan past its time is over
_SAME = 0.25  # two readings of one launch differ by less; a crystal fires every 3.9 s


def _bearing(origin, place) -> float:
    return math.degrees(math.atan2(origin[1] - place[1], place[0] - origin[0]))


@dataclass
class Fan:
    launch: float  # game time
    turned: float  # when the bearings are right
    place: tuple[float, float]
    beams: list[float]  # bearings in degrees
    felt: bool = False  # not seen fired: what is known of it is a guess
    pierces: bool = False  # it burnt him past what the map gives as a wall
    spared: float = -math.inf  # when it last lay on him, walls apart, and he lost nothing
    fuse: float = FUSE  # how long it lasts
    quiet: float = 0.0  # seconds past its usual time that it lay on him and he lost nothing

    def stop(self, wall):
        return _nothing_stops if self.pierces else wall


class Fans:
    def __init__(self) -> None:
        self._visit = None
        self.fans: dict = {}  # crystal id: Fan
        self._ended: dict = {}  # the same of those he saw fired whose usual time is over
        self._trail: deque = deque()  # (game time, the hero's place)
        self._places: dict = {}  # crystal id: where he last saw it, and its kind
        self._away: dict = {}  # its id: when its cues last could not be read
        self._edge: set = set()  # ids last seen where their cues cannot be read

    def observe(self, visit, now, hero, enemies, lost, fell, drawn=lambda place: False) -> None:
        """`lost(id)`: its cues cannot be read. `drawn(place)`: what stands there shows for
        certain. `fell(place)`: cannot have left the view from there."""
        if visit != self._visit or self._trail and now < self._trail[-1][0]:
            self._visit = visit
            self.fans.clear()
            self._ended.clear()
            self._trail.clear()
            self._places.clear()
            self._away.clear()
            self._edge.clear()
        if not self._trail or now > self._trail[-1][0]:
            self._trail.append((now, hero))
        while now - self._trail[0][0] > FUSE + 0.5:
            self._trail.popleft()
        shown = {enemy.get("id"): enemy for enemy in enemies or ()
                 if enemy.get("name") in SIDES and enemy.get("x") is not None and not lost(enemy.get("id"))}
        # Near the picture's edge its launch cannot be read, but he sees where it
        # stands, also when a throw has just taken it there (handoff 339).
        bodies = {enemy["id"]: enemy for enemy in enemies or ()
                  if enemy.get("id") not in shown and enemy.get("name") in SIDES
                  and None not in (enemy.get("id"), enemy.get("x"), enemy.get("y"))
                  and not enemy.get("lastSeen") and drawn((enemy["x"], enemy["y"]))}
        for ident, enemy in bodies.items():
            self._places[ident] = (float(enemy["x"]), float(enemy["y"])), enemy["name"]
            if ident in self.fans:
                self.fans[ident].place = self._places[ident][0]
        self._edge = (self._edge | set(bodies)) - set(shown)

        def struck(ident, place):
            """Whether he sees that it is not there any more."""
            return ident not in shown and ident not in bodies and (fell(place) or ident in self._edge and drawn(place))

        # From here on only what he has seen himself: whether a crystal he does
        # not see still has a row must not matter.
        for ident, (place, _) in list(self._places.items()):
            if ident not in shown:
                self._away[ident] = now
                if struck(ident, place):
                    del self._places[ident]
        for ident, enemy in shown.items():
            if ident not in self._places:
                self._away[ident] = now  # until now he did not know of it
            self._places[ident] = (float(enemy["x"]), float(enemy["y"])), enemy["name"]
            place, age, fan = (float(enemy["x"]), float(enemy["y"])), enemy.get("firedAgo"), self.fans.get(ident)
            if fan is not None:
                fan.place = place
            if age is None or age > FUSE or fan is not None and not fan.felt and abs(now - age - fan.launch) < _SAME:
                continue
            self._ended.pop(ident, None)
            launch, target = now - age, self._hero_at(now - age)
            aim = _bearing(place, target)
            self.fans[ident] = Fan(launch, launch, place, _beams(aim, _gap(place, target), enemy["name"]))
        for ident, fan in list(self.fans.items()):
            if now - fan.launch > fan.fuse or struck(ident, fan.place):
                del self.fans[ident]
                if fan.fuse == FUSE and not fan.felt:
                    self._ended[ident] = fan
        for ident, fan in list(self._ended.items()):
            fan.place = self._places.get(ident, (fan.place,))[0]
            if now - fan.launch > SLOWED or struck(ident, fan.place):
                del self._ended[ident]
        for fan in (*self.fans.values(), *self._ended.values()):
            while fan.turned < now:
                when = min(now, fan.turned + TICK / 2)
                _turn(fan.beams, fan.place, self._hero_at(when), when - fan.turned)
                fan.turned = when

    def on_him(self, now, hero, wall) -> bool:
        """Whether a burning beam of a fan he knows lies on him. `wall` as in `burns`."""
        return any(now - fan.launch >= WARM - TICK and any(
            _touches(fan.place, beam, hero, fan.stop(wall)) for beam in fan.beams) for fan in self.fans.values())

    def _over_him(self, now, hero):
        """The burning fans he saw fired that lie on him, walls apart."""
        return [fan for fan in self.fans.values() if not fan.felt and now - fan.launch >= WARM - TICK
                and any(_touches(fan.place, beam, hero, _nothing_stops) for beam in fan.beams)]

    def spare(self, now, hero, wall, seconds=0.0) -> None:
        """He has lost no health since the last decision: whatever lies on him is stopped.
        A fan past its usual time turns after him and would lie on him for good:
        after a while without harm it is over. `seconds`: how long he could have
        been hurt since the last decision."""
        for fan in self._over_him(now, hero):
            fan.spared = now
        for fans in (self._ended, self.fans):
            for ident, fan in list(fans.items()):
                if now - fan.launch > FUSE and self._on(fan, hero, wall):
                    fan.quiet += seconds
                    if fan.quiet >= _HARMLESS:
                        del fans[ident]

    def hurt(self, hero, wall) -> None:
        """He has lost health: what lies on him may be what does it."""
        for fan in (*self.fans.values(), *self._ended.values()):
            if self._on(fan, hero, wall):
                fan.quiet = 0.0

    @staticmethod
    def _on(fan, hero, wall) -> bool:
        return any(_touches(fan.place, beam, hero, fan.stop(wall)) for beam in fan.beams)

    def pierced(self, now, hero, wall) -> bool:
        """He loses health where only a wall of the map keeps a burning beam he knows
        off him: the map is wrong there, and this fan stops at nothing; of two the
        nearer. Not one that lay on him a moment ago and did nothing: that wall is
        real, and something else burns him (handoff 320). Whether there was one."""
        if self.on_him(now, hero, wall):
            return False
        through = [fan for fan in self._over_him(now, hero) if now - fan.spared > _SPARED]
        if through:
            min(through, key=lambda fan: math.dist(fan.place, hero)).pierces = True
        return bool(through)

    def lingers(self, now, hero, wall) -> bool:
        """He loses health where a fan lay whose usual time is over: its crystal is
        slowed, and it burns on. For how long is not known: the longest is taken.
        Only for a hero whose boons slow (handoff 360). Whether there was one."""
        on_him = [ident for ident, fan in self._ended.items() if self._on(fan, hero, wall)]
        if on_him:
            ident = min(on_him, key=lambda ident: math.dist(self._ended[ident].place, hero))
            self.fans[ident] = replace(self._ended.pop(ident), fuse=SLOWED, quiet=0.0)
        return bool(on_him)

    def burnt(self, now, hero, wall) -> None:
        """He loses health from one decision to the next, as in a beam, off every
        beam he knows. A crystal out of view within the time of a fan can have
        fired it. The nearest of these whose beam gets to him is taken: its aimed
        beam lies on him, the others have closed in by now, and they have only
        just begun to burn."""
        for ident, (place, name) in sorted(self._places.items(), key=lambda known: math.dist(known[1][0], hero)):
            toward = _bearing(place, hero)
            if (ident not in self.fans and now - self._away.get(ident, -math.inf) <= FUSE
                    and _touches(place, toward, hero, wall)):
                gap = max(0.0, _gap(place, hero) - TURN * (WARM + TICK))
                self.fans[ident] = Fan(now - WARM - TICK, now, place, _beams(toward, gap, name), felt=True)
                self._ended.pop(ident, None)
                return

    def burns(self, now, way, until, wall, shielded=(math.inf, math.inf)) -> int:
        """How often the beams burn him on `way` (seconds from now: his place)
        up to `until`. `wall(place, bearing, reach)`: how far a beam gets."""
        count = 0
        for fan in self.fans.values():
            age, beams, stop = now - fan.launch, list(fan.beams), fan.stop(wall)
            for step in range(1, math.ceil(min(until, fan.fuse - age) / TICK) + 1):
                at = step * TICK
                point = way(at)
                _turn(beams, fan.place, point, TICK)
                if age + at < WARM or shielded[0] <= at <= shielded[1]:
                    continue
                count += any(_touches(fan.place, beam, point, stop) for beam in beams)
        return count

    def _hero_at(self, when):
        """His place at a time gone by, on a straight line between two decisions."""
        after = self._trail[-1]
        for before in reversed(self._trail):
            if before[0] <= when:
                part = (when - before[0]) / (after[0] - before[0]) if after[0] > before[0] else 0.0
                return tuple(a + (b - a) * part for a, b in zip(before[1], after[1]))
            after = before
        return after[1]


def _nothing_stops(place, bearing, reach):
    return reach


def _gap(place, hero) -> float:
    """Degrees between two beams of a fan as it is fired at him."""
    return math.degrees(math.atan2(SPACING, max(1.0, math.dist(place, hero))))


def _beams(aim, gap, name) -> list[float]:
    return [aim + gap * side for side in range(-SIDES[name], SIDES[name] + 1)]


def _touches(origin, beam, hero, wall) -> bool:
    """Whether a beam from there with this bearing lies on him, walls and its reach counted."""
    away, aside = math.dist(origin, hero), math.radians(math.remainder(beam - _bearing(origin, hero), 360))
    if away > REACH + HALF:
        return False
    return away <= HALF or (abs(aside) < math.pi / 2 and away * abs(math.sin(aside)) <= HALF
                            and wall(origin, beam, REACH) >= away * math.cos(aside) - HALF)


def _turn(beams, origin, place, seconds) -> None:
    """Turn the bearings after `place`."""
    toward, most = _bearing(origin, place), TURN * seconds
    for index, beam in enumerate(beams):
        beams[index] = beam + max(-most, min(most, math.remainder(toward - beam, 360)))
