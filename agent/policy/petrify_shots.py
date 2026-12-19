"""Estimated petrifying shots of the Asphodel mini-boss Megagorgon (handoff 152).

The bridge cannot list live shots, only the drawn launch: the head's pose,
its facing and `firedAgo`. Both volleys fire FreezeShotNonHoming, which flies
at 450, turns towards the hero at up to 75 degrees a second and lasts 2 s
(EnemyProjectiles.sjson). Stepping that flight towards the hero's visible
positions foresaw 147 of 159 recorded impact moments in five visits, and 138
of its 158 predictions were real (runtime/analysis/152/estcheck.py).
"""
import math

from agent.env.observations import unit_position

ROOM = "B_MiniBoss01"
HEAD = "HitAndRunUnit"
DASH_SECONDS = 0.21
_SPEED = 450.0
_TURN_RATE = math.radians(75)
_LIFE = 2.0
_BARREL = 70.0  # EnemyWeapons.sjson, FreezeShotWeapon
# A 30-unit contact gives 241 hits against 240 recorded; 4 more for margin.
_CONTACT = 34.0
_STEP = 0.025
# FreezeShotSpread: six shots 20 degrees apart. FreezeShotSpray: five single
# shots 0.3 s apart inside a 45-degree cone, here three equally likely lanes.
_SPREAD_LANES = (-50, -30, -10, 10, 30, 50)
_SPRAY_LANES = (-15, 0, 15)
_NEXT_TICK = 0.45  # a launch sooner than this after the last one is a spray
_SAME_LAUNCH = 0.12
_LATENCY = 0.05  # median from a dash press to its launch in the five visits
_IMMUNE = 0.24  # RushWeaponInvulnerable, PlayerWeapons.sjson
_HORIZON = 0.8


class _Shot:
    __slots__ = ("age", "x", "y", "heading", "weight", "kind", "spent")

    def __init__(self, age, x, y, heading, weight, kind):
        self.age, self.x, self.y, self.heading = age, x, y, heading
        self.weight, self.kind, self.spent = weight, kind, False

    def copy(self):
        return _Shot(self.age, self.x, self.y, self.heading, self.weight, self.kind)


def _fly(shots, start, end, seconds, *, begins=0.0, immune_until=-1.0, contacts=None) -> float:
    """Step `shots` while the hero goes from start to end; the weight landing."""
    steps = max(1, round(seconds / _STEP)) if seconds > 0 else 0
    landed = 0.0
    for index in range(steps):
        part = (index + 1) / steps
        x, y = start[0] + part * (end[0] - start[0]), start[1] + part * (end[1] - start[1])
        now, tick = begins + part * seconds, seconds / steps
        for shot in shots:
            if shot.spent or shot.age >= _LIFE:
                continue
            turn = math.remainder(math.atan2(shot.y - y, x - shot.x) - shot.heading, math.tau)
            shot.heading += max(-_TURN_RATE * tick, min(_TURN_RATE * tick, turn))
            shot.age += tick
            shot.x += _SPEED * tick * math.cos(shot.heading)
            shot.y -= _SPEED * tick * math.sin(shot.heading)
            if math.hypot(x - shot.x, y - shot.y) <= _CONTACT:
                shot.spent = True
                if now > immune_until:
                    landed += shot.weight
                    if contacts is not None:
                        contacts.append(now)
    return landed


class PetrifyShots:
    """Shots in the air, estimated from the drawn launches of one room visit."""

    def __init__(self) -> None:
        self._visit = None
        self._clear()

    def _clear(self) -> None:
        self.shots: list[_Shot] = []
        self._launched: dict = {}  # head id: time of its last launch
        self._hero = self._seen = None

    def observe(self, visit, now, hero, enemies) -> None:
        if visit != self._visit or visit[0] != ROOM:
            self._visit = visit
            self._clear()
            if visit[0] != ROOM:
                return
        if hero is None:
            return
        if self._seen is not None:
            _fly(self.shots, self._hero, hero, now - self._seen)
            self.shots = [shot for shot in self.shots if not shot.spent and shot.age < _LIFE]
        self._hero, self._seen = hero, now
        for enemy in enemies or ():
            origin, ago = unit_position(enemy), enemy.get("firedAgo")
            if not (enemy.get("name") or "").startswith(HEAD) or origin is None:
                continue
            key = enemy.get("id")
            last = self._launched.get(key, -math.inf)
            if ago is not None and ago <= 0.25 and now - ago - last >= _SAME_LAUNCH:
                self._launched[key] = now - ago
                self._launch(origin, math.radians(enemy.get("angle") or 0.0), ago, hero,
                             spray=now - ago - last < _NEXT_TICK)
            elif now - last > _NEXT_TICK:
                self._settle()

    def _launch(self, origin, facing, ago, hero, *, spray) -> None:
        """The obs does not say which volley began. Keep both readings at half
        weight until a second tick, or its absence, tells them apart."""
        if spray:
            self.shots = [shot for shot in self.shots if shot.kind != "spread?"]
            readings = (("spray", _SPRAY_LANES, 1 / 3),)
        else:
            readings = (("spread?", _SPREAD_LANES, 0.5), ("spray?", _SPRAY_LANES, 1 / 6))
        for kind, lanes, weight in readings:
            for lane in lanes:
                heading = facing + math.radians(lane)
                shot = _Shot(0.0, origin[0] + _BARREL * math.cos(heading), origin[1] - _BARREL * math.sin(heading),
                             heading, weight, kind)
                _fly([shot], hero, hero, ago)
                self.shots.append(shot)

    def _settle(self) -> None:
        """No second tick came, so the launch was the six-shot spread."""
        if any(shot.kind == "spread?" for shot in self.shots):
            self.shots = [shot for shot in self.shots if shot.kind != "spray?"]
            for shot in self.shots:
                if shot.kind == "spread?":
                    shot.kind, shot.weight = "spread", 1.0

    def landing(self, hero, end, seconds, *, dash=False, contacts=None) -> float:
        """Expected shots landing if he goes to `end` in `seconds`, then stands."""
        shots = [shot.copy() for shot in self.shots]
        immune = _LATENCY + _IMMUNE if dash else -1.0
        total = begins = 0.0
        for start, stop, length in ((hero, hero, _LATENCY), (hero, end, seconds),
                                    (end, end, _HORIZON - _LATENCY - seconds)):
            total += _fly(shots, start, stop, length, begins=begins, immune_until=immune, contacts=contacts)
            begins += length
        return total
