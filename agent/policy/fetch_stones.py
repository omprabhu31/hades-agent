"""Value and patience for a short walk to a drawn Bloodstone (handoff 285)."""

import math

from agent.env.observations import unit_position

# Seconds of sword damage a replacement cast is worth after its casting time.
# The live116–119 damage samples vary widely, so use a small, capped Pom bonus.
_CAST_WORTH = {
    "DionysusRangedTrait": (1.3, 0.18, 1.9),
    "ZeusRangedTrait": (0.15, 0.08, 0.4),
    "AresRangedTrait": (0.15, 0.08, 0.4),
    "AphroditeRangedTrait": (0.0, 0.04, 0.2),
}
PICKUP_REACH = 85.0  # the usual pickup is within about 100 units
_PROGRESS = 24.0
_PATIENCE = 0.45
_MAX_TRY = 1.6
_REST = 2.0
_PAUSE = 0.25  # no decision takes so long: he had something else to do in between
_FLOOR_LIFETIME = 25.0
_FIRST_LODGED_WORTH = 1.3


def detour_budget(traits, ammo, speed, *, all_on_floor=False):
    levels = {}
    for trait in traits or ():
        name = trait.get("name") or ""
        if trait.get("slot") == "Ranged" or name.endswith("RangedTrait"):
            levels[name] = levels.get(name, 0) + 1
    worth = max((min(cap, base + pom * (levels[name] - 1))
                 for name, (base, pom, cap) in _CAST_WORTH.items() if name in levels), default=0.0)
    # Boiling Blood adds about a quarter to sword hits after the first lodging.
    # An unknown cast boon might not lodge, so only count the measured cases.
    if not ammo and all_on_floor and (not levels or levels.keys() == {"ZeusRangedTrait"}):
        worth = max(worth, _FIRST_LODGED_WORTH)
    return speed * worth / (1 + 2 * ammo)


def detour_cost(start, stone, target, in_reach):
    gap = math.dist(start, stone)
    walk = max(0.0, gap - PICKUP_REACH)
    if in_reach or not walk:
        return walk
    touch = tuple(a + (b - a) * walk / gap for a, b in zip(start, stone))
    return max(0.0, walk + math.dist(touch, target) - math.dist(start, target))


class StoneFetch:
    def __init__(self):
        self.visit = None
        self.active = None
        self.rest = {}
        self.floor = {}
        self.visible = {}
        self.most_held = 0
        self.asked = -math.inf

    def observe(self, visit, now, ammo, pickups, drawn):
        if self.visit != visit:
            self.__init__()
            self.visit = visit
        if ammo is not None:
            self.most_held = max(ammo, self.most_held)
        self.visible = {row["id"]: point for row in pickups or ()
                        if row.get("name") == "AmmoPack" and type(row.get("id")) is int
                        and drawn(point := unit_position(row))}
        self.floor = {ident: (point, born) for ident, (point, born) in self.floor.items()
                      if now - born < _FLOOR_LIFETIME and (ident in self.visible or not drawn(point))}
        for ident, point in self.visible.items():
            self.floor[ident] = point, self.floor.get(ident, (point, now))[1]

    @property
    def all_on_floor(self):
        return self.most_held > 0 and len(self.floor) == self.most_held

    def choose(self, now, start, stones, target, in_reach, budget, step):
        self.rest = {ident: until for ident, until in self.rest.items() if now < until}
        away, self.asked = now - self.asked, now
        if self.active is not None:
            ident, best, improved, began = self.active
            if away > _PAUSE and ident in stones:
                # A dodge in between is no failed walk: go on from where it left him.
                best, improved, began = math.dist(start, stones[ident]), improved + away, began + away
            point = stones.get(ident)
            if point is None:
                self.active = None
            else:
                gap = math.dist(start, point)
                if gap <= best - _PROGRESS:
                    best, improved = gap, now
                if now - improved < _PATIENCE and now - began < _MAX_TRY:
                    move = step(point) if gap > PICKUP_REACH else 0
                    if move:
                        self.active = ident, best, improved, began
                    # Keep the same stone through a brief obstruction.
                    return move
                self.rest[ident] = now + _REST
                self.active = None

        options = []
        for ident, point in stones.items():
            gap = math.dist(start, point)
            if ident in self.rest or gap <= PICKUP_REACH:
                continue
            cost = detour_cost(start, point, target, in_reach)
            if cost <= budget + 1e-6 and gap <= PICKUP_REACH + 650:
                options.append((cost, gap, ident, point))
        for _, gap, ident, point in sorted(options):
            move = step(point)
            if move:
                self.active = ident, gap, now, now
                return move
        return 0
