"""Asterius' charge and the throw of the pair: the dash is for the blow, not for the wind-up (handoff 310)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

# As measured in live114 to live123, apart from the policy's own numbers.
RUN, RAMS, WOUND, THROWN = 1000.0, 110.0, 0.7, 3000.0


def act(policy, *enemies, at, view=0.0, room="C_Boss01"):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2,
        "view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}})))


def row(name, place, axis, **more):
    return {"id": 5 if name == "Minotaur" else 6, "name": name, "boss": True, "hpFrac": 0.9, "los": True,
            "x": place[0], "y": place[1], "angle": math.degrees(axis) % 360} | more


def bearing(start, end):
    return math.atan2(start[1] - end[1], end[0] - start[0])


class Hero:
    """Walks, dashes and is safe in a dash as in the game; a decision works 0.05 s later."""
    def __init__(self):
        self.x = self.y = 0.0
        self.dash, self.moves, self.dashes, self.buttons = None, [(0.0, 0, IDLE)], [], []

    @property
    def at(self):
        return self.x, self.y

    def decide(self, clock, action):
        self.moves.append((clock + 0.05, *action[:2]))
        self.buttons.append((clock, action[1]))
        if action[1] == DASH and (self.dash is None or clock > self.dash[0] + 0.8):
            self.dash = clock + 0.05, action[0]
            self.dashes.append(clock)

    def safe(self, clock):
        return self.dash is not None and 0 <= clock - self.dash[0] < 0.24

    def step(self, clock):
        dashing = self.dash is not None and 0 <= clock - self.dash[0] < 0.21
        move = self.dash[1] if dashing else [m for at, m, _ in self.moves if at <= clock][-1]
        if move:
            ux, uy = combat_direction(move - 1)
            speed = 14.0 if dashing else 5.4
            self.x, self.y = self.x + speed * ux, self.y + speed * uy


def charged(start, wound=WOUND, phase=0, away=9.0, unread=False):
    """One charge against the policy: whether it hit, the hero, and when Asterius arrived."""
    policy, hero, (x, y), axis = HeuristicPolicy(infer_stalls=False), Hero(), start, bearing(start, (0, 0))
    for tick in range(round((wound + 1.5) * 100)):
        clock = tick / 100
        to = bearing((x, y), hero.at)
        if clock >= wound:
            axis += max(-0.063, min(0.063, math.remainder(to - axis, math.tau)))
            x, y = x + RUN / 100 * math.cos(axis), y - RUN / 100 * math.sin(axis)
            if math.dist((x, y), hero.at) < RAMS and abs(math.remainder(to - axis, math.tau)) < 1:
                return not hero.safe(clock), hero, clock
        if tick % 10 == phase:
            more = {"hpFrac": 0.9 if wound < 1 else 0.4}
            more |= ({} if unread else {"windup": {"name": "Minotaur_BullRushCharge", "ago": clock}} if clock < wound
                    else {"firedAgo": round(clock - wound, 2)})
            hero.decide(clock, act(policy, row("Minotaur", (x, y), axis, **more), at=hero.at,
                                   view=x - 1300 if clock >= away else 0.0))
        hero.step(clock)
    return False, hero, None


@pytest.mark.parametrize("phase", [0, 3, 6, 9])
@pytest.mark.parametrize("start, wound", [((420.0, 0.0), 0.7), ((-300.0, 400.0), 0.7), ((0.0, -350.0), 0.7),
                                          ((700.0, 0.0), 1.0), ((-500.0, 100.0), 1.0)])
def test_he_dashes_when_the_charge_arrives(start, wound, phase):
    hit, hero, arrived = charged(start, wound, phase)
    assert not hit
    assert hero.dashes and min(hero.dashes) > wound  # not in the wind-up
    # Nothing that would still hold him when Asterius arrives.
    assert not any(button in (ATTACK, SPECIAL, CAST) for clock, button in hero.buttons
                   if arrived and arrived - 0.35 < clock < arrived)


def test_a_charge_whose_wind_up_he_could_not_read_shows_by_its_run():
    runs = [charged((900.0, 0.0), 0.7, phase, unread=True) for phase in range(10)]
    assert all(hero.dashes and min(hero.dashes) > 0.7 for _, hero, _ in runs)
    assert sum(hit for hit, _, _ in runs) <= 2  # without the wind-up the last moment may come too late


def thrown(waits=0.3, stands=(140.0, 0.0), phase=0, comes=True):
    """The pair's throw: Theseus walks up to the crouched Asterius, turns to the hero and flies."""
    policy, hero, bull = HeuristicPolicy(infer_stalls=False), Hero(), (150.0, 40.0)
    place, turned, axis, hit = (bull[0] + 500.0, bull[1] + 100.0), None, 0.0, None
    for tick in range(200):
        clock = tick / 100
        flies = turned is not None and clock >= turned + waits
        if turned is None and comes:
            left = math.dist(place, bull)
            if left <= 148:
                turned = clock
            else:
                place = tuple(p + (b - p) / left * 8 for p, b in zip(place, bull))
                axis = bearing(place, bull)
        elif flies and clock < turned + waits + 0.22:
            place = place[0] + THROWN / 100 * math.cos(axis), place[1] - THROWN / 100 * math.sin(axis)
            # His body strikes some 250 ahead: the recorded hits came at that distance.
            dx, dy = hero.x - place[0], place[1] - hero.y
            along, across = (dx * math.cos(axis) + dy * math.sin(axis), dy * math.cos(axis) - dx * math.sin(axis))
            if hit is None and -50 < along < 250 and abs(across) < 65:
                hit = not hero.safe(clock)
        elif turned is not None and not flies:
            axis = bearing(place, hero.at)
        if tick % 10 == phase:
            crouch = {} if flies else {"windup": {"name": "Minotaur_Crouch", "ago": clock}}
            him = {"firedAgo": round(clock - turned - waits, 2)} if flies else {}
            hero.decide(clock, act(policy, row("Minotaur", bull, 3.0, **crouch),
                                   row("Theseus", place, axis, **him), at=hero.at))
        hero.step(clock)
    return hit, hero, turned


def test_most_throws_of_the_pair_miss():
    # One dash can not cover the whole spread of the recorded waits, 0.22 to 0.40 s.
    runs = [thrown(waits, phase=phase) for waits in (0.23, 0.29, 0.30, 0.34, 0.40) for phase in range(10)]
    assert sum(bool(hit) for hit, _, _ in runs) <= 12
    assert all(any(turned < clock for clock in hero.dashes) for _, hero, turned in runs)


def test_a_crouch_without_theseus_costs_no_dash():
    _, hero, _ = thrown(comes=False)
    assert not hero.dashes


def test_out_of_view_the_charge_is_not_followed():
    """Hard rule 5: no dash on a place that is not in the picture."""
    _, hero, _ = charged((900.0, 0.0), away=0.72)
    assert not hero.dashes
