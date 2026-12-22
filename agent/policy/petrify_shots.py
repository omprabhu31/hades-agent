"""Estimated petrifying shots of the Asphodel mini-boss Megagorgon (handoff 152).

The bridge cannot list live shots, only the drawn launch: the head's pose,
its facing and `firedAgo`. Both volleys fire FreezeShotNonHoming, which flies
at 450, turns towards the hero at up to 75 degrees a second and lasts 2 s
(EnemyProjectiles.sjson). At decision time, on five recorded visits, 71% of
alerts were followed by a hit within 0.85 s (25% of all decisions were), and
82% of the impacts on a free hero had an alert at least 0.1 s before. The
contact radius was fitted on the same visits.
"""
import math

from agent.env.camera_view import HALF_HEIGHT, HALF_WIDTH
from agent.env.lightning import picture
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
_WEIGHT = {"spread": 1.0, "spray": 1 / 3}  # a spray tick is one shot in one lane
_NEXT_TICK = 0.45  # a launch sooner than this after the last one is a spray
_FRESH = 0.25  # older launches are not started from the head's current pose
# RoomDataAsphodel.lua, B_MiniBoss01 ZoomFraction. The obs has no camera
# position, so the box is centred on the hero and pulled in for camera lag.
_ZOOM = 0.85
_VIEW_INSET = 100.0
_LATENCY = 0.05  # median from a dash press to its launch in the five visits
_IMMUNE = 0.24  # RushWeaponInvulnerable, PlayerWeapons.sjson
_HORIZON = 0.8


class _Shot:
    __slots__ = ("age", "x", "y", "heading", "weight", "kind", "volley", "spent")

    def __init__(self, age, x, y, heading, weight, kind, volley):
        self.age, self.x, self.y, self.heading = age, x, y, heading
        self.weight, self.kind, self.volley, self.spent = weight, kind, volley, False

    def copy(self):
        return _Shot(self.age, self.x, self.y, self.heading, self.weight, self.kind, self.volley)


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


def _in_camera(centre, point) -> bool:
    """Whether the player surely saw something drawn at `point`."""
    return (abs(point[0] - centre[0]) <= HALF_WIDTH / _ZOOM - _VIEW_INSET
            and abs(point[1] - centre[1]) <= HALF_HEIGHT / _ZOOM - _VIEW_INSET)


class PetrifyShots:
    """Shots in the air, estimated from the drawn launches of one room visit."""

    def __init__(self) -> None:
        self._visit = None
        self._clear()

    def _clear(self) -> None:
        self.shots: list[_Shot] = []
        self._fired: dict = {}  # head id: (firedAgo, when read, launch was on camera)
        self._open: dict = {}  # head id: (volley, launch time) while its kind is unknown
        self._volley = 0
        self._current: dict = {}  # head id: the volley its later spray ticks belong to
        self._hero = self._seen = None

    def observe(self, visit, now, hero, enemies, view=None) -> None:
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
            if not (enemy.get("name") or "").startswith(HEAD) or origin is None or ago is None:
                continue
            key = enemy.get("id")
            since, on_camera = self._since_last_launch(key, ago, now)
            if since is None:
                self._fired[key] = ago, now, on_camera
                continue
            in_camera = _in_camera((picture(view) or hero)[:2], origin)
            elapsed = now - self._fired[key][1] if key in self._fired else 0.0
            self._fired[key] = ago, now, in_camera
            if in_camera and ago <= _FRESH:
                # A tick he did not see says nothing about this one.
                spray = on_camera and since < max(_NEXT_TICK, elapsed + 0.15)
                self._launch(origin, math.radians(enemy.get("angle") or 0.0), ago, hero, spray=spray, key=key)
        for key, (volley, born) in list(self._open.items()):
            if now - born > _NEXT_TICK:
                del self._open[key]
                self._settle(volley, "spread")

    def _since_last_launch(self, key, ago, now):
        """(seconds between this head's last two launches, the earlier one was
        on camera), with None seconds when there is no new launch.

        Only `firedAgo` starting again marks a launch. Comparing launch times
        would invent one when the game clock and the frame clock drift apart.
        """
        if key not in self._fired:
            return math.inf, False
        last, read, on_camera = self._fired[key]
        since = last + (now - read) - ago
        # A spray ticks every 0.3 s, so over a shorter wait a new launch always
        # lowers the age. Over a longer one it may not.
        if ago < last - 0.02 or (now - read >= 0.28 and since >= 0.15):
            return since, on_camera
        return None, on_camera

    def _launch(self, origin, facing, ago, hero, *, spray, key=None) -> None:
        """The obs does not say which volley began. Keep both readings at half
        weight until a second tick, or its absence, tells them apart."""
        if not spray or key not in self._current:
            self._volley += 1
            self._current[key] = self._volley
        if spray:
            if key in self._open:
                self._settle(self._open.pop(key)[0], "spray")
            readings = (("spray", _SPRAY_LANES, 1.0),)
        else:
            self._open[key] = self._current[key], self._seen - ago
            readings = (("spread", _SPREAD_LANES, 0.5), ("spray", _SPRAY_LANES, 0.5))
        for kind, lanes, chance in readings:
            for lane in lanes:
                heading = facing + math.radians(lane)
                shot = _Shot(0.0, origin[0] + _BARREL * math.cos(heading), origin[1] - _BARREL * math.sin(heading),
                             heading, chance * _WEIGHT[kind], kind, self._current[key])
                _fly([shot], hero, hero, ago)
                self.shots.append(shot)

    def _settle(self, volley, kind) -> None:
        """Keep one reading of this volley, now certain. Others are untouched."""
        self.shots = [shot for shot in self.shots if shot.volley != volley or shot.kind == kind]
        for shot in self.shots:
            if shot.volley == volley:
                shot.weight = _WEIGHT[kind]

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
