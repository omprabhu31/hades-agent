"""Asterius' charge and the throw of the pair: the dash is for the blow, not for the wind-up (handoff 310)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

# As measured in live114 to live123, apart from the policy's own numbers.
RUN, RAMS, WOUND, THROWN = 1000.0, 110.0, 0.7, 3000.0
CHARGE, CROUCH, AIMS = "Minotaur_BullRushCharge", "Minotaur_Crouch", "TheseusSpearThrow_Charge"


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


STARTS = [((420.0, 0.0), 0.7), ((-300.0, 400.0), 0.7), ((0.0, -350.0), 0.7), ((700.0, 0.0), 1.0), ((-500.0, 100.0), 1.0)]


@pytest.mark.parametrize("phase", [0, 3, 6, 9])
@pytest.mark.parametrize("start, wound", STARTS)
def test_he_dashes_when_the_charge_arrives(start, wound, phase):
    _, hero, arrived = charged(start, wound, phase)
    assert hero.dashes and min(hero.dashes) > wound - 0.15  # not in the wind-up, but for the end of it from close by
    # Nothing that would still hold him when Asterius arrives.
    assert not any(button in (ATTACK, SPECIAL, CAST) for clock, button in hero.buttons
                   if arrived and arrived - 0.35 < clock < arrived)


def test_most_charges_miss():
    # The rest are second passes: here he turns back on the hero at once, which no log has shown.
    runs = [charged(start, wound, phase)[0] for start, wound in STARTS for phase in range(10)]
    assert sum(runs) <= 0.15 * len(runs)


def test_a_charge_whose_wind_up_he_could_not_read_shows_by_its_run():
    runs = [charged((900.0, 0.0), 0.7, phase, unread=True) for phase in range(10)]
    assert all(hero.dashes and min(hero.dashes) > 0.7 for _, hero, _ in runs)
    assert sum(hit for hit, _, _ in runs) <= 2  # without the wind-up the last moment may come too late


def thrown(waits=0.27, turns_after=0.0, phase=0, comes=True, way=0.0):
    """The pair's throw: Theseus walks up to the crouched Asterius, turns to the hero, aims once more and flies."""
    policy, hero = HeuristicPolicy(infer_stalls=False), Hero()
    x, y = (150.0, 300.0) if turns_after else (150.0, 40.0)
    bull, place = ((a * math.cos(way) - b * math.sin(way), a * math.sin(way) + b * math.cos(way))
                   for a, b in ((x, y), (x + 300.0, y + 60.0)))
    stood, axis, hit = None, 0.0, None
    for tick in range(260):
        clock = tick / 100
        turned = stood is not None and clock >= stood + turns_after
        flown = clock - (stood + turns_after + waits) if turned else -1.0
        if stood is None and comes:
            left = math.dist(place, bull)
            if left <= 146:
                stood = clock
            else:
                place = tuple(p + (b - p) / left * 2.55 for p, b in zip(place, bull))
                axis = bearing(place, bull)
        elif turned and flown < 0.005:
            axis = bearing(place, hero.at)
        elif 0 <= flown < 0.2:
            place = place[0] + THROWN / 100 * math.cos(axis), place[1] - THROWN / 100 * math.sin(axis)
            dx, dy = hero.x - place[0], place[1] - hero.y
            along, across = (dx * math.cos(axis) + dy * math.sin(axis), dy * math.cos(axis) - dx * math.sin(axis))
            if -50 < along < 250 and abs(across) < 200:  # his box, from the game's data
                hit = hit or not hero.safe(clock)
        if tick % 10 == phase:
            crouch = {} if flown >= 0 else {"windup": {"name": CROUCH, "ago": clock}}
            him = {"firedAgo": round(flown, 2)} if flown >= 0 else {}
            move, button, aim = act(policy, row("Minotaur", bull, 3.0, **crouch),
                                    row("Theseus", place, axis, **him), at=hero.at)
            if turns_after and button != DASH:
                move = 0  # beside Asterius he would stand where Theseus looks already: nothing to be seen then
            hero.decide(clock, (move, button, aim))
        hero.step(clock)
    return hit, hero, stood


@pytest.mark.parametrize("waits, turns_after", [((0.23, 0.27, 0.30), 0.0), ((0.34, 0.37, 0.40), 0.25)])
def test_most_throws_of_the_pair_miss(waits, turns_after):
    # One dash can not cover the whole spread of the recorded waits: without it all of them hit.
    runs = [thrown(wait, turns_after, phase, way=way) for wait in waits for phase in range(0, 10, 2)
            for way in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0)]
    assert sum(bool(hit) for hit, _, _ in runs) <= 0.45 * len(runs)


def test_a_crouch_without_theseus_costs_no_dash():
    _, hero, _ = thrown(comes=False)
    assert not hero.dashes


def test_out_of_view_the_charge_is_not_followed():
    """Hard rule 5: no dash on a place that is not in the picture."""
    _, hero, _ = charged((900.0, 0.0), away=0.72)
    assert not hero.dashes


# Look by look -----------------------------------------------------------------

class Looks:
    """One policy, a hero who stays at (0, 0), and rows as he would see them, 0.1 s apart."""
    def __init__(self):
        self.policy = HeuristicPolicy(infer_stalls=False)

    def __call__(self, *rows, frames=2, view=(0.0, 0.0), room="C_Boss01", weapon="SwordWeapon", hp=100, rounds=None):
        picture = {} if view is None else {"view": {"x": view[0], "y": view[1], "halfWidth": 1066, "halfHeight": 600}}
        self.move, self.button, self.aim = map(int, self.policy.act({
            "room": {"name": room, "depth": 36, "combat": True}, "hud": True, "enemies": list(rows),
            "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": hp, "weapon": weapon, "gunAmmo": rounds}, "elapsed_frames": frames, **picture}))
        return self.button

    def wants(self, button):
        """From now on he would like to press this, whatever the threats: what is left of it?"""
        choose = self.policy._choose

        def pressing(*args, **more):
            choose(*args, **more)
            return 0, button, 1
        self.policy._choose = pressing
        return self


def bull(x, pose=None, ago=0.0, **more):
    return row("Minotaur", (x, 0.0), math.pi, **({"windup": {"name": pose, "ago": ago}} if pose else {}), **more)


def theseus(x, degrees=180.0, **more):
    return row("Theseus", (x, 0.0), math.radians(degrees), **more)


def came(look, x=280.0, degrees=180.0):
    """He walks up to the crouched Asterius (at 145) and has just stopped."""
    for i, ahead in enumerate((75.0, 50.0, 25.0, 0.0)):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(x + ahead, degrees))
    return 0.4


def test_a_long_gap_over_the_start_of_the_run_does_not_end_the_charge():
    look = Looks()
    look(bull(470.0, CHARGE, 0.2))
    assert look(bull(330.0, firedAgo=0.1), frames=12) == DASH


def test_a_wind_up_broken_off_costs_nothing():
    look = Looks()
    look(bull(220.0, CHARGE, 0.1))
    for x in (180.0, 140.0, 100.0, 60.0):
        assert look(bull(x)) != DASH
        assert look.policy._rush is None and not look.policy._rush_near


@pytest.mark.parametrize("after", [dict(), dict(firedAgo=0.02)])
def test_one_who_walks_or_stands_does_not_charge(after):
    look = Looks()
    look(bull(700.0, CHARGE, 0.65))
    look(bull(690.0, **after))
    look(bull(642.0))
    assert look.policy._rush is None


def test_the_rams_own_launch_does_not_end_a_run_that_goes_on():
    look = Looks()
    look(bull(750.0, CHARGE, 0.65))
    look(bull(700.0, firedAgo=0.05))
    for x in (597.0, 494.0, 391.0):
        assert look(bull(x, firedAgo=0.01)) != DASH
        assert look.policy._rush is not None
    assert DASH in (look(bull(288.0, firedAgo=0.01)), look(bull(185.0, firedAgo=0.01)))


@pytest.mark.parametrize("bar, dashes", [(0.9, True), (0.5, False), (0.0, False)])
def test_with_his_bar_at_half_the_wind_up_is_longer(bar, dashes):
    look = Looks()
    look(bull(140.0, CHARGE, 0.6, hpFrac=bar))
    assert look.policy._rush_due == dashes


def test_a_wind_up_he_came_upon_may_end_at_any_moment():
    look = Looks()
    look(bull(420.0, CHARGE, 0.4), view=(-1400.0, 0.0))
    assert look.policy._rush is None  # hard rule 5: the pose could not be read
    look(bull(420.0, CHARGE, 0.5))
    assert look.policy._rush_near and not look.policy._rush_due


def test_a_charge_is_followed_by_his_place_when_only_the_pose_can_not_be_read():
    look = Looks()
    look(bull(700.0, CHARGE, 0.6))
    view = 0.0, 560.0 - 100.0  # he runs near the upper edge: drawn, but cropped
    buttons = [look(bull(x), view=view) for x in (640.0, 537.0, 434.0, 331.0, 228.0)]
    assert look.policy._cue_view.lost_sight(5)
    assert DASH in buttons


def test_a_charge_out_of_view_for_a_moment_is_not_forgotten_but_not_kept_for_ever():
    for gone, back, kept in ((3, 600.0, True), (30, 60.0, False)):
        look = Looks()
        look(bull(900.0, CHARGE, 0.6))
        for _ in range(gone):
            assert look(bull(900.0), view=(-1400.0, 0.0)) != DASH
        look(bull(back))
        assert (look.policy._rush is not None) == kept


def test_a_remembered_place_is_no_charge():
    look = Looks()
    look(bull(700.0, CHARGE, 0.6))
    for x in (640.0, 537.0, 434.0, 331.0, 228.0):
        assert look(bull(x, lastSeen=0.1), view=(0.0, 460.0)) != DASH


def test_nothing_is_kept_for_the_next_room():
    look = Looks()
    came(look)
    look(bull(700.0, CHARGE, 0.6), theseus(280.0))
    look.policy._bull_runs = 1
    assert look.policy._rush is not None and look.policy._theseus_at is not None
    look(room="C_Combat01")
    policy = look.policy
    assert (policy._rush, policy._throw, policy._theseus_at, policy._bull_at, policy._bull_runs) == (None,) * 4 + (0,)


def test_he_keeps_to_one_side_of_the_run():
    for start in ((800.0, 0.0), (-700.0, 300.0), (0.0, -560.0)):
        for phase in range(10):
            _, hero, _ = charged(start, phase=phase)
            until = min(hero.dashes, default=9.0)
            moves = [move for at, move, _ in hero.moves if 0.75 < at < until and move]
            assert not any((b - a) % 8 == 4 for a, b in zip(moves, moves[1:]))


# The pair's throw, look by look

def test_he_who_walks_up_and_turns_is_about_to_be_thrown():
    look = Looks()
    age = came(look)
    assert DASH in [look(bull(145.0, CROUCH, age + 0.1 * i), theseus(280.0)) for i in range(2)]


@pytest.mark.parametrize("degrees", [150.0, 0.0])
def test_facing_elsewhere_he_is_not(degrees):
    look = Looks()
    age = came(look, degrees=degrees)
    for i in range(8):
        assert look(bull(145.0, CROUCH, age + 0.1 * i), theseus(280.0, degrees)) != DASH
        assert not look.policy._rush_near


def test_far_from_asterius_he_is_not():
    look = Looks()
    age = came(look, x=500.0)
    for i in range(8):
        assert look(bull(145.0, CROUCH, age + 0.1 * i), theseus(500.0)) != DASH
        assert not look.policy._rush_near


def test_one_who_stood_there_all_the_time_is_not():
    look = Looks()
    for i in range(15):
        assert look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0)) != DASH
        assert not look.policy._rush_near


def test_turning_for_blows_of_his_own_tells_nothing():
    look = Looks()
    for i in range(12):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0, 180.0 + 13 * (i % 2), firedAgo=0.05 + 0.1 * (i % 2)))
        assert not look.policy._rush_near


def test_his_own_spear_comes_first_and_then_the_throw():
    look = Looks()
    age = came(look)
    for i in range(6):
        assert look(bull(145.0, CROUCH, age + 0.1 * i), theseus(280.0, windup={"name": AIMS, "ago": 0.1 * i})) != DASH
        assert not look.policy._rush_near
    due = []
    for i in range(6):
        look(bull(145.0, CROUCH, age + 0.6 + 0.1 * i), theseus(280.0, firedAgo=0.05 + 0.1 * i))
        due.append(look.policy._rush_due)
    assert due.index(True) == 4  # 0.45 s after the spear; the recorded throws came at 0.53 and 0.62


def test_one_dash_for_a_crouch_unless_he_comes_anew():
    look = Looks()
    age = came(look)
    # He turns away and back again on his spot.
    buttons = [look(bull(145.0, CROUCH, age + 0.1 * i), theseus(280.0, 90.0 if 10 <= i < 13 else 180.0))
               for i in range(20)]
    assert buttons.count(DASH) == 1
    for i, x in enumerate((330.0, 305.0, 280.0, 280.0, 280.0)):
        buttons.append(look(bull(145.0, CROUCH, age + 2.0 + 0.1 * i), theseus(x)))
    assert buttons.count(DASH) == 2


def test_the_crouch_may_be_over_before_he_flies():
    look = Looks()
    for i in range(3):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0, 100.0))
    look(bull(145.0, CROUCH, 0.3), theseus(280.0))  # turned where he stood: the dash is not due yet
    assert look.policy._rush_near and not look.policy._rush_due
    assert look(bull(145.0), theseus(280.0)) == DASH
    for _ in range(3):
        look(bull(145.0), theseus(280.0))
    assert look.policy._throw is None


def test_the_dash_is_not_due_for_ever(monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", property(lambda self: False))
    look = Looks()
    age, due = came(look), []
    for i in range(12):
        look(bull(145.0, CROUCH, age + 0.1 * i), theseus(280.0))
        due.append(look.policy._rush_due)
    assert any(due[:3]) and not any(due[7:])


def test_a_new_pose_ends_the_pair_and_so_does_the_flight():
    look = Looks()
    came(look)
    look(bull(700.0, CHARGE, 0.0), theseus(700.0))
    assert look.policy._throw is None and not look.policy._throw_due
    look = Looks()
    came(look)
    look(bull(145.0, firedAgo=0.03), theseus(190.0, firedAgo=0.03))
    assert not look.policy._throw_due


# What he presses

def near_the_end(look, **more):
    for ago in (0.4, 0.5):
        look(bull(240.0, CHARGE, ago), **more)
    return look.button


def pair_near(look, x=280.0, **more):
    for i, ahead in enumerate((75.0, 50.0, 25.0, 0.0, 0.0)):
        look(bull(x - 135.0, CROUCH, 0.1 * i), theseus(x + ahead), **more)
    return look.button


@pytest.mark.parametrize("wants", [ATTACK, SPECIAL, CAST])
def test_no_weapon_just_before_either_arrives(wants):
    assert near_the_end(Looks().wants(wants)) == IDLE
    assert pair_near(Looks().wants(wants)) == IDLE
    assert Looks().wants(wants)(bull(400.0, CHARGE, 0.0)) == wants  # there is time


def test_out_of_the_throws_reach_he_fights_on():
    assert pair_near(Looks().wants(CAST), x=900.0) == CAST


def test_the_rails_shots_hold_nobody():
    assert near_the_end(Looks().wants(ATTACK), weapon="GunWeapon") == ATTACK
    assert near_the_end(Looks().wants(CAST), weapon="GunWeapon") == IDLE


@pytest.mark.parametrize("weapon", ["SwordWeapon", "GunWeapon"])
@pytest.mark.parametrize("wants", [ATTACK, SPECIAL, CAST])
def test_no_weapon_ends_the_protection_of_the_dash(wants, weapon):
    """Also when nothing of the threat is left at the next look (handoff 311)."""
    for ends in ("throw", "charge"):
        look = Looks()
        if ends == "throw":
            age = came(look)
            assert DASH in [look(bull(145.0, CROUCH, age + 0.1 * i), theseus(280.0))
                            for i in range(2) if look.button != DASH]
        else:
            look(bull(330.0, CHARGE, 0.65))
            assert look(bull(228.0, firedAgo=0.05)) == DASH
        look.wants(wants)
        assert [look(weapon=weapon) for _ in range(3)] == [IDLE, IDLE, wants]


def test_after_any_other_dash_he_strikes_at_once():
    look = Looks()
    look.policy._choose, choose = lambda *args, **more: (3, DASH, 1), look.policy._choose
    look()
    look.policy._choose = choose
    assert look.wants(ATTACK)() == ATTACK


# Second review

def test_before_the_first_picture_neither_is_read():
    """Hard rule 5: until then nobody can tell what is in view."""
    look = Looks()
    look(bull(140.0, CHARGE, 0.62), view=None)
    assert look.policy._rush is None and not look.policy._rush_near and not look.policy._rush_due
    for i, ahead in enumerate((75.0, 50.0, 25.0, 0.0, 0.0)):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0 + ahead), view=None)
        assert look.policy._throw is None and look.policy._theseus_at is None and not look.policy._rush_due
    look = Looks()
    look(bull(140.0, CHARGE, 0.62))
    assert look.policy._rush_due


def later_due(look, age, x=280.0):
    due = []
    for i in range(6):
        look(bull(145.0, CROUCH, age + 0.1 * i), theseus(x))
        due.append(look.policy._throw_due)
    return any(due)


@pytest.mark.parametrize("frames, kept", [(4, True), (20, False)])
def test_what_he_did_before_a_long_gap_tells_nothing(frames, kept):
    look = Looks()
    for i, ahead in enumerate((75.0, 50.0, 25.0)):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0 + ahead))
    assert look.policy._throw.told
    look(bull(145.0, CROUCH, 0.2 + 0.05 * frames), theseus(280.0), frames=frames)
    assert later_due(look, 0.3 + 0.05 * frames) == kept


@pytest.mark.parametrize("looks, kept", [(1, True), (6, False)])
def test_theseus_out_of_view_for_long_has_to_come_anew(looks, kept):
    look = Looks()
    for i, ahead in enumerate((75.0, 50.0, 25.0)):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0 + ahead))
    for i in range(looks):
        look(bull(145.0, CROUCH, 0.3 + 0.1 * i), theseus(2000.0))
    assert later_due(look, 0.3 + 0.1 * looks) == kept


def test_his_own_spear_before_a_long_gap_tells_nothing():
    look = Looks()
    look(bull(145.0, CROUCH, 0.0), theseus(280.0, windup={"name": AIMS, "ago": 0.7}))
    look(bull(145.0, CROUCH, 0.5), theseus(280.0, firedAgo=0.45), frames=10)
    assert look.button != DASH and not later_due(look, 0.6)


@pytest.mark.parametrize("dead", ["Theseus", "Minotaur"])
@pytest.mark.parametrize("bar", [None, 0.0])
def test_with_one_of_them_dead_there_is_no_throw(dead, bar):
    look = Looks()
    age = came(look)
    assert look.policy._throw is not None
    rows = {"Minotaur": bull(145.0, CROUCH, age), "Theseus": theseus(280.0)}
    if bar is None:
        del rows[dead]
    else:
        rows[dead]["hpFrac"] = bar
    for _ in range(1 if bar is not None else 4):
        look(*rows.values())
        assert not look.policy._throw_due
    assert look.policy._throw is None or not look.policy._throw.told and look.policy._throw.stands is None
    # Whatever the other one goes on doing.
    rows = [bull(145.0, CROUCH, age + 0.5)] if dead == "Theseus" else [theseus(280.0)]
    assert look(*rows) != DASH and not look.policy._throw_due


def test_a_boss_out_of_view_for_a_look_is_not_dead():
    look = Looks()
    age = came(look)
    assert DASH in [look(bull(145.0, CROUCH, age + 0.1 * i), theseus(280.0)) for i in range(2)]
    look(bull(145.0, CROUCH, age + 0.2), theseus(2000.0))
    assert look.policy._throw.spent  # the dash for this crouch is still made


def test_one_who_walks_away_from_asterius_is_not_about_to_be_thrown():
    look = Looks()
    for i, short in enumerate((75.0, 50.0, 25.0, 0.0)):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(290.0 - short))
        assert not look.policy._throw.told
    assert not later_due(look, 0.4, 290.0)


def test_nor_is_one_who_turns_as_he_walks_away():
    look = Looks()
    for i, x in enumerate((215.0, 240.0, 265.0)):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(x, 100.0))
    look(bull(145.0, CROUCH, 0.3), theseus(290.0))
    assert not later_due(look, 0.4, 290.0)


def test_nor_is_one_who_came_and_went_on():
    look = Looks()
    for i, x in enumerate((250.0, 225.0, 200.0, 225.0, 250.0, 275.0)):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(x))
    assert not look.policy._throw.told
    assert not later_due(look, 0.6, 275.0)


def test_a_turn_where_he_stands_tells_it_without_a_walk():
    look = Looks()
    for i in range(3):
        look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0, 100.0))
    assert later_due(look, 0.3)


def test_the_hold_goes_by_the_time_not_by_the_walk():
    look = Looks().wants(CAST)
    look(bull(575.0, CHARGE, 0.59))
    assert look.button == CAST  # there is time
    look(bull(575.0, CHARGE, 0.69))
    assert look.policy._rush_near and look.button == IDLE


def test_with_slow_decisions_the_dash_is_made_at_the_last_that_helps():
    look = Looks()
    for i, ahead in enumerate((187.5, 125.0, 62.5, 0.0)):  # 0.25 s apart
        look(bull(145.0, CROUCH, 0.25 * i), theseus(280.0 + ahead), frames=5)
    assert not look.policy._throw_due  # he may only just have come
    look = Looks()
    for i, ahead in enumerate((160.0, 97.5, 35.0, 0.0)):
        look(bull(145.0, CROUCH, 0.25 * i), theseus(280.0 + ahead), frames=5)
    assert look.button == DASH  # stood for 0.11 s: the next look comes at 0.36 s


def test_the_rail_fires_on_while_he_walks_out_of_the_way():
    """Through the whole policy, with nothing replaced."""
    look = Looks()
    look.policy._rail.bomb_at = 0.0
    rail = dict(weapon="GunWeapon", rounds=12)
    buttons = []
    for ago in (0.3, 0.4, 0.5):
        look.policy._rail.bomb_at = look.policy._game_now  # on cooldown
        look(bull(240.0, CHARGE, ago), **rail)
        buttons.append((bool(look.move), look.button))
    assert look.policy._rush_zones
    assert buttons[1:] == [(True, ATTACK)] * 2
    look.policy._rail.bomb_at = -9.0
    look(bull(240.0, CHARGE, 0.51), **rail)
    assert look.button == ATTACK  # a bomb would hold him
    empty = dict(weapon="GunWeapon", rounds=0)
    look = Looks()
    for ago in (0.4, 0.5):
        look.policy._rail.bomb_at = look.policy._game_now
        look(bull(240.0, CHARGE, ago), **empty)
    assert look.move and look.button == IDLE


def test_in_another_attacks_way_as_well_the_rail_rests():
    look = Looks()
    for i, spear in enumerate((dict(windup={"name": AIMS, "ago": 0.7}), dict(firedAgo=0.05),
                               dict(windup={"name": "TheseusSpearThrow_CatchLoop", "ago": 0.05}))):
        look.policy._rail.bomb_at = look.policy._game_now
        look(bull(240.0, CHARGE, 0.3 + 0.1 * i), theseus(-400.0, 0.0, **spear),
             weapon="GunWeapon", rounds=12)
    assert look.policy._rush_zones and look.policy._stadium_spear.outbound_at is None  # the spear comes back as well
    assert look.button == IDLE


def test_the_hold_after_the_dash_ends_with_the_room():
    look = Looks()
    look(bull(330.0, CHARGE, 0.65))
    assert look(bull(228.0, firedAgo=0.05)) == DASH
    look.wants(ATTACK)
    assert look(room="C_Combat01") == ATTACK


@pytest.mark.parametrize("comes", ["charge", "throw"])
def test_a_hit_meanwhile_does_not_spend_the_dash(comes):
    look = Looks()
    if comes == "charge":
        look(bull(240.0, CHARGE, 0.35))
        look(bull(240.0, CHARGE, 0.45), hp=80)
    else:
        for i in range(3):
            look(bull(145.0, CROUCH, 0.1 * i), theseus(280.0, 100.0))
        look(bull(145.0, CROUCH, 0.3), theseus(280.0), hp=80)
    assert look.policy._rush_zones and not look.policy._rush_due
    assert look.button != DASH
