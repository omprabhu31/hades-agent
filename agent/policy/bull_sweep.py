"""Where Asterius' axe goes, and the ways of the hero that it misses (handoff 353).

A swing is a wedge fixed to him (game data: 350 long, 150 to each side at its end)
that turns 210 degrees in 0.21 s while he lunges. The first swing of a pair starts
80 degrees to his left and ends 130 degrees to his right, the second is its mirror
image. So each reaches behind him on the side where it ends, when a dash through
him no longer protects, and only the ground straight behind him is out of both."""
import math

from agent.env.actions import AIM_SECTORS
from agent.env.navigation import combat_direction

LENGTH, HALF = 350.0, 150.0
START, TURN, SWEEP = math.radians(80), math.radians(1000), 0.21
SETTLED = 0.3  # so long before the launch his drawn facing is the swing's (365 of 365)
HERO = 20.0  # the hero's own size: with it the recorded tracks give the recorded hits
ENOUGH = 40.0  # from the wedge; more is no better
BODY = 80.0  # nearer than this he stands in the way
WALK = 540.0
DASH, DASH_SECONDS, DASH_LAG = 297.0, 0.165, 0.04
COVER = 0.05, 0.29  # a dash protects from its hits, after the order
LATE = 0.03  # a launch or an order may come so much sooner or later
_WAIT = 0.05  # until a walk ordered now begins, or twice that
_STEP = 0.015
_LUNGE = (0.0, 45.0, 100.0, 142.0, 172.0, 184.0, 196.0)  # every 0.05 s after the launch, as recorded


def lunged(since):
    if since <= 0:
        return 0.0
    step = min(since / 0.05, len(_LUNGE) - 1.001)
    low = int(step)
    return _LUNGE[low] + (_LUNGE[low + 1] - _LUNGE[low]) * (step - low)


def _to_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    part = min(1.0, max(0.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - part * dx, py - ay - part * dy)


def _gap(along, across):
    """How far a point is from the wedge that points along the first axis."""
    across = abs(across)
    if 0 <= along <= LENGTH and across <= HALF * along / LENGTH:
        return 0.0
    return min(_to_segment(along, across, 0.0, 0.0, LENGTH, HALF),
               _to_segment(along, across, LENGTH, -HALF, LENGTH, HALF))


class Swings:
    """What is left of a pair, from now on: `lefts` are the seconds until its two
    launches (negative: over so long), `axis` the line of both, `slow` how many
    times as long as usual he takes: Chill slows the swing and its lunge like all he does."""

    def __init__(self, origin, axis, lefts, clear=None, slow=1.0):
        self.origin, self.axis, self.lefts, self.slow = origin, axis, lefts, slow
        self.ahead = math.cos(axis), -math.sin(axis)
        self.room = 2 * _LUNGE[-1]
        if clear is not None:  # a wall stops his lunge
            self.room = next((part * self.room / 4 for part in (4, 3, 2, 1) if clear(origin, self._along(
                part * self.room / 4))), 0.0)
        self.gone = sum(lunged(-left / slow) for left in lefts)
        self.moments = [(at, index) for index, left in enumerate(lefts)
                        for at in (left + step * _STEP for step in range(round(SWEEP * slow / _STEP) + 1)) if at >= 0]

    def _along(self, way):
        return self.origin[0] + way * self.ahead[0], self.origin[1] + way * self.ahead[1]

    def place(self, at):
        """Where he is `at` seconds from now."""
        return self._along(min(self.room, sum(lunged((at - left) / self.slow) for left in self.lefts) - self.gone))

    def miss(self, way, cover=None, enough=ENOUGH, second=None):
        """How far the wedge stays from the hero, whose place is `way(at)`; no more
        than `enough`. `cover`: from when to when he is protected. `second`: only
        the last swing of the two (True), or only the first (False)."""
        least = enough
        for at, index in self.moments:
            if cover is not None and cover[0] <= at <= cover[1] or second is not None and bool(index) is not second:
                continue
            x, y = way(at)
            bx, by = self.place(at)
            dx, dy = x - bx, -(y - by)
            side = -1 if index else 1
            blade = self.axis + side * (START - TURN / self.slow * (at - self.lefts[index]))
            c, s = math.cos(blade), math.sin(blade)
            least = min(least, max(0.0, _gap(dx * c + dy * s, dy * c - dx * s) - HERO))
            if not least:
                break
        return least

    def past_body(self, way, begins, until):
        """Whether `way` runs into him, or nearer to him than the hero stands and may."""
        near = min(BODY, math.dist(way(begins), self.place(begins)) - 1.0)
        return any(math.dist(way(at), self.place(at)) < near
                   for at in (begins + step * 0.05 for step in range(1, int((until - begins) / 0.05) + 1)))


def _way(position, move, distance, clear):
    """The place after so much of a way along `move`, up to a wall."""
    dx, dy = combat_direction(move - 1)
    parts = (1.0, 0.75, 0.5, 0.25) if clear is not None else (1.0,)
    limit = next((distance * part for part in parts if clear is None or clear(
        position, (position[0] + dx * distance * part, position[1] + dy * distance * part))), 0.0)
    return lambda gone: (position[0] + dx * min(limit, max(0.0, gone)), position[1] + dy * min(limit, max(0.0, gone)))


def dashed(position, move, since, clear=None):
    """The rest of the way of a dash ordered `since` seconds ago, by the seconds
    from now, and when he has landed."""
    left = max(0.0, DASH_LAG + DASH_SECONDS - since)
    line = _way(position, move, DASH * min(1.0, left / DASH_SECONDS), clear)
    return lambda at: line(DASH * (at - max(0.0, DASH_LAG - since)) / DASH_SECONDS), left


def walk(way, swings, clear=None, **how):
    """The best walk out of what is left of the pair: how far the wedge misses him,
    and the heading (0: he may as well stay). Until it begins, `wait` seconds from
    now, he goes along `way`. Of equal walks the one that keeps him nearest to
    Asterius, so that he can go on fighting.

    `struck(way, until)`: how many marks of Theseus' god strike him on a way (handoff
    354). Of the walks that the wedge misses, one that fewer of them strike goes
    first: a mark costs 7 to 10 health, the axe 18."""
    return _walk(way, swings, clear, **how)[:2]


def _walk(way, swings, clear=None, *, wait=0.0, cover=None, second=None, allowed=None, struck=None):
    """As `walk`, and the marks that strike him."""
    start, end = way(wait), swings.lefts[1] + SWEEP * swings.slow
    stays = swings.miss(way, cover, second=second)
    marked = struck(way, end) if struck is not None else 0
    if stays >= ENOUGH and not marked:
        return stays, 0, 0
    best = stays > 0, -marked, stays, math.inf, 0
    him = swings.place(end)
    for move in range(1, AIM_SECTORS + 1):
        if allowed is not None and not allowed(move):
            continue
        line = _way(start, move, WALK * max(0.0, end - wait), clear)
        free, marked = ENOUGH, 0
        for late in (_WAIT, 2 * _WAIT):
            def walked(at, begins=wait + late):
                return way(at) if at < wait else line(WALK * (at - begins))
            free = swings.miss(walked, cover, free, second)
            if free < 1.0 or not best[1] and free < best[2]:
                break
            if struck is not None:
                marked = max(marked, struck(walked, end))
        else:
            if not swings.past_body(walked, wait, end):
                best = max(best, (True, -marked, free, -math.dist(line(math.inf), him), move))
    return best[2], best[4], -best[1]


def dash(position, swings, clear=None, *, allowed=None, struck=None):
    """The heading of a dash ordered now that takes him out of the pair, if he then
    walks: how far it misses him, and the heading (0: none does). `struck`: as for `walk`."""
    options, surely = [], (COVER[0] + LATE, COVER[1] - LATE)  # of the second swing, if that is the next
    for move in range(1, AIM_SECTORS + 1):
        if allowed is not None and not allowed(move):
            continue
        way, landed = dashed(position, move, 0.0, clear)
        first = ENOUGH
        for shift in (-LATE, LATE):
            first = swings.miss(way, (COVER[0] + shift, COVER[1] + shift), first, False)
        if first > 0:
            near = -math.dist(way(landed), swings.place(swings.lefts[1]))
            options.append((first, near, move, way, landed))
    best = -math.inf, 0.0, -math.inf, 0
    for first, near, move, way, landed in sorted(options, key=lambda row: row[:2], reverse=True):
        if not best[0] and (first, near) <= best[1:3]:
            break  # the walk can make it no better
        free, _, marked = _walk(way, swings, clear, wait=landed, cover=surely, second=True, struck=struck)
        if free > 0:
            best = max(best, (-marked, min(first, free), near, move))
    return best[1], best[3]
