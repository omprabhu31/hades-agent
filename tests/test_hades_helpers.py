"""The dodges of the enemies that Hades calls up in the last fight (handoff 286)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy import heuristic
from agent.policy.heuristic import _RangedZone

STEP, BODY = 0.1, 20.0
CHARIOT_CUE, LUNGE_CUE = "ChariotAttackCharge", "EnemySkellyAttackCharge"


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def obs(*enemies, at=(0.0, 0.0), room="D_Boss01", **hero):
    return {"room": {"name": room, "depth": 45, "combat": True}, "hud": {}, "enemies": list(enemies),
            "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100, "maxHp": 100, **hero}, "elapsed_frames": 2,
            "view": {"x": at[0], "y": at[1], "halfWidth": 1200, "halfHeight": 680}}


def unit(name, at, angle, pose=None, ago=0.0, fired=None, ident=2):
    row = {"id": ident, "name": name, "x": at[0], "y": at[1], "angle": angle % 360, "hpFrac": 1.0, "armorFrac": 1.0,
           "los": True}
    if pose:
        row["windup"] = {"kind": "pose", "name": pose, "ago": round(ago, 2)}
    if fired is not None:
        row["firedAgo"] = round(fired, 2)
    return row


def posed(name, at, angle, cue, charge, age, ident=2):
    """The unit `age` seconds after its pose began, which ends in the attack after `charge`."""
    drawn = 0 <= age < charge
    return unit(name, at, angle, cue if drawn else None, age, age - charge if age >= charge else None, ident)


def facing(at, to):
    return math.degrees(math.atan2(at[1] - to[1], to[0] - at[0]))


class Hero:
    """He walks 540 a second, or dashes 400 in 0.2 s, and nothing hurts him 0.05 to 0.29 s after a dash was ordered."""

    def __init__(self, at=(0.0, 0.0)):
        self.at, self.dashed, self.way, self.now, self.buttons = at, -9.0, 0, 0.0, []

    def act(self, policy, *enemies, **more):
        move, button, _ = map(int, policy.act(obs(*enemies, at=self.at, **more)))
        if button == DASH:
            self.dashed, self.way = self.now, move
        elif button == ATTACK:
            move = 0
        self.move = move
        self.buttons.append(button)

    def tick(self, dt=0.01):
        dashing = self.now - self.dashed < 0.2 and self.way
        move, speed = (self.way, 2000.0) if dashing else (self.move, 540.0)
        if move:
            ux, uy = combat_direction(move - 1)
            self.at = self.at[0] + ux * speed * dt, self.at[1] + uy * speed * dt
        self.now += dt

    @property
    def safe(self):
        return 0.05 <= self.now - self.dashed <= 0.29

    def in_box(self, origin, angle, back, front, half):
        a, dx, dy = math.radians(angle), self.at[0] - origin[0], origin[1] - self.at[1]
        along, side = dx * math.cos(a) + dy * math.sin(a), dx * math.sin(a) - dy * math.cos(a)
        return not self.safe and back - BODY < along < front + BODY and abs(side) < half + BODY


def lunge(name, cue, charge, start, reach, lasts, box):
    """One lunge from `start` at him, along the facing it had when its pose began: whether it met him."""
    policy, hero, hit = HeuristicPolicy(infer_stalls=False), Hero(), False
    angle = facing(start, hero.at)
    for k in range(round((charge + lasts + 0.2) / STEP)):
        age = k * STEP
        done = min(1.0, max(0.0, age - charge) / lasts)
        at = (start[0] + reach * done * math.cos(math.radians(angle)),
              start[1] - reach * done * math.sin(math.radians(angle)))
        hero.act(policy, posed(name, at, angle, cue, charge, age))
        for tick in range(10):
            hero.tick()
            done = (age + tick * 0.01 - charge) / lasts
            if 0 <= done <= 1:
                at = (start[0] + reach * done * math.cos(math.radians(angle)),
                      start[1] - reach * done * math.sin(math.radians(angle)))
                hit |= hero.in_box(at, angle, *box)
    return hit


@pytest.mark.parametrize("name, cue, charge, start, reach, lasts, box", [
    ("PunchingBagUnitSuperElite", "EnemyWretchGluttonAttackCharge", 0.66, (520.0, 300.0), 650, 0.28, (-120, 80, 60)),
    ("SwarmerSuperElite", "EnemyWretchSwarmerAttackCharge", 0.5, (650.0, 0.0), 960, 0.3, (-10, 50, 40)),
])
def test_the_lunges_miss_him(name, cue, charge, start, reach, lasts, box):
    assert not lunge(name, cue, charge, start, reach, lasts, box)


def pair(after, where):
    """Two naked Bloodless lunge at him, the second `after` seconds later: how many of them met him."""
    policy, hero, hits = HeuristicPolicy(infer_stalls=False), Hero(), set()
    starts = (170.0, 0.0), (170.0 * math.cos(math.radians(where)), 170.0 * math.sin(math.radians(where)))
    begins, angles, places = (0.0, after), [None, None], list(starts)
    for k in range(round((after + 0.9) / STEP)):
        rows = []
        for i, began in enumerate(begins):
            age = k * STEP - began
            if angles[i] is None:
                angles[i] = facing(places[i], hero.at) if age >= 0 else None
            rows.append(posed("BloodlessNakedSuperElite", places[i], angles[i] or 0.0, LUNGE_CUE, 0.52, age, 2 + i))
        hero.act(policy, *rows)
        for _ in range(10):
            hero.tick()
            for i, began in enumerate(begins):
                done = (hero.now - began - 0.52) / 0.15
                if 0 <= done <= 1:
                    a = math.radians(angles[i])
                    places[i] = starts[i][0] + 262 * done * math.cos(a), starts[i][1] - 262 * done * math.sin(a)
                    if hero.in_box(places[i], angles[i], -20, 200, 80):
                        hits.add(i)
    return len(hits)


@pytest.mark.parametrize("after, where", [(0.0, 270), (0.1, 180), (0.2, 270), (0.3, 180)])
def test_two_naked_bloodless_both_miss_him(after, where):
    assert not pair(after, where)


def ram():
    """A Chariot charges him from 450 away, turning after him: whether it met him, and the hero."""
    policy, hero, hit = HeuristicPolicy(infer_stalls=False), Hero(), False
    at, angle, over = (450.0, 0.0), 180.0, False
    for k in range(20):
        age = k * STEP
        hero.act(policy, unit("ChariotSuperElite", at, angle, None if over else CHARIOT_CUE, age))
        for tick in range(10):
            hero.tick()
            if over:
                continue
            turn = math.degrees(math.remainder(math.radians(facing(at, hero.at) - angle), math.tau))
            angle += max(-3.6, min(3.6, turn))
            speed = 450 if age + tick * 0.01 < 0.5 else 1054
            at = (at[0] + speed * 0.01 * math.cos(math.radians(angle)),
                  at[1] - speed * 0.01 * math.sin(math.radians(angle)))
            hit |= age >= 0.5 and hero.in_box(at, angle, 20, 160, 80)
            over |= age >= 0.5 and math.dist(at, hero.at) <= 80
    return hit, hero


def test_the_chariots_ram_misses_him():
    hit, hero = ram()
    assert not hit and DASH in hero.buttons


def waves(name, cue, charge, start, ways, flat, speed, gain, reach, fuse, box, half, tracks):
    """Waves from 115 ahead of it along `ways` off its facing: how many of them met him."""
    policy, hero, out, hits = HeuristicPolicy(infer_stalls=False), Hero(), [], set()
    angle = facing(start, hero.at)
    for k in range(round((charge + fuse) / STEP) + 1):
        age = k * STEP
        if tracks and age < charge:
            angle = facing(start, hero.at)
        hero.act(policy, posed(name, start, angle, cue, charge, age))
        for _ in range(10):
            hero.tick()
            gone = hero.now - charge
            if gone < 0 or gone > fuse:
                continue
            if not out:
                a = math.radians(angle)
                muzzle = start[0] + 115 * math.cos(a), start[1] - 115 * math.sin(a)
                for way in ways:
                    a = math.radians(angle + way)
                    out.append((muzzle, math.degrees(math.atan2(flat * math.sin(a), math.cos(a)))))
            way = speed * gone + gain / 2 * gone * gone
            if way <= reach:
                hits |= {i for i, (o, a) in enumerate(out) if hero.in_box(o, a, way - box, way + box, half)}
    return len(hits)


@pytest.mark.parametrize("start", [(400.0, 0.0), (300.0, 250.0), (-350.0, 150.0)])
def test_the_shield_shades_slam_misses_him(start):
    assert not waves("ShadeShieldUnitSuperElite", "ShadeShield_PreSlam", 0.37, start, (-17, 0, 17), 0.5, 300, 1450,
                     1100, 1.0, 60, 80, False)


@pytest.mark.parametrize("start", [(450.0, 0.0), (400.0, 250.0), (-500.0, 150.0)])
def test_the_sword_shades_four_waves_miss_him(start):
    assert not waves("ShadeSwordUnitSuperElite", "ShadeSword_AttackSwordOverHeadPreAttack", 0.5, start,
                     (0, 90, 180, 270), 1.0, 250, 650, 900, 2.0, 30, 40, True)


def test_he_keeps_out_of_the_witchs_orb():
    policy, hero, hit = HeuristicPolicy(infer_stalls=False), Hero(), False
    start = 450.0, 0.0
    policy.act(obs())
    for k in range(13):
        age = k * STEP
        hero.act(policy, posed("LightRangedSuperElite", start, 180, "EnemyWretchCasterAttackCharge", 0.25, age))
        for _ in range(10):
            hero.tick()
            way = 55 + 570 * (hero.now - 0.25)
            hit |= hero.now >= 0.25 and hero.in_box(start, 180, way - 25, way + 25, 18)
    assert not hit


def salvo(hero_steps, name="ShadeBowUnitSuperElite", room="D_Boss01"):
    """Decisions while a bow Shade in his picture lets go and shoots, 0.45 s between two arrows."""
    policy, moves, hero = HeuristicPolicy(infer_stalls=False), [], Hero()
    for k in range(5):
        policy.act(obs(unit(name, (700.0, 0.0), 180, "ShadeBowStart", 0.8 + k * STEP), room=room, targeted=True))
    for k in range(hero_steps):
        since = k * STEP - 0.35
        fired = since % 0.45 if since >= 0 else None
        x, y = hero.at  # the Shade stays as far off, so that his approach does not end
        hero.act(policy, unit(name, (x + 700.0, y), 180, fired=fired), room=room)
        for _ in range(10):
            hero.tick()
        moves.append(hero.move)
    return policy, moves


def test_he_walks_across_the_nine_arrows():
    _, moves = salvo(30)
    late = [move for move in moves[14:] if move]  # the elite would have shot its three by then
    assert len(late) >= 12
    assert all(abs(combat_direction(move - 1)[1]) > 0.6 for move in late)


def test_a_bow_out_of_view_in_elysium_is_still_no_nine_arrows():
    policy = HeuristicPolicy(infer_stalls=False)
    for targeted in (True, False):
        policy.act(obs(room="C_Combat05", targeted=targeted))
    assert policy._bows[heuristic._BOW_UNSEEN].left == 3


def test_he_leaves_the_line_of_a_pitchers_ball():
    policy, hero = HeuristicPolicy(infer_stalls=False), Hero()
    start = 600.0, 0.0
    for k in range(9):
        age = k * STEP
        hero.act(policy, posed("BloodlessPitcherSuperElite", start, 180,
                               "Enemy_BloodlessPitcherAttack_Charge", 0.51, age))
        for _ in range(10):
            hero.tick()
    assert DASH in hero.buttons or abs(hero.at[1]) > 60


def spin(ago):
    return {**unit("Hades", (-150.0, 0.0), 0, "HadesBattleAttackSpin_Start", ago, ident=1), "boss": True}


def test_the_dash_waits_for_hades_blow_rather_than_the_ram():
    """The same ram: with his spin on its way the dash is not spent on it before the spin's own moment."""
    def dashes(with_hades):
        policy, found = HeuristicPolicy(infer_stalls=False), []
        for k in range(12):
            age = k * STEP
            rows = [unit("ChariotSuperElite", (330.0 - 25 * k, 0.0), 180, CHARIOT_CUE, 0.35 + age)]
            if with_hades:
                rows.append(spin(age))
            _, button, _ = policy.act(obs(*rows))
            if button == DASH:
                found.append((k, policy._styx.dash_for))
        return found

    alone, both = dashes(False), dashes(True)
    assert alone and both
    assert both[0][0] > alone[0][0]
    assert both[0][1] <= heuristic._SPEAR_DASH[1]


@pytest.mark.parametrize("dash_for, room, first", [
    (0.6, "D_Boss01", True), (0.1, "D_Boss01", False), (1.5, "D_Boss01", False), (math.inf, "D_Boss01", False),
    (0.6, "C_Combat05", False)])
def test_when_hades_next_blow_comes_first(dash_for, room, first):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs(room=room))
    policy._styx.dash_for = dash_for
    assert policy._hades_first() is first


def test_a_dodge_of_a_helper_keeps_out_of_hades_zones():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs())
    ring = _RangedZone((400.0, 0.0), 150.0)
    policy._styx_zones = policy._lava_ranged = [ring]
    east, west = 1, 5
    assert combat_direction(east - 1)[0] > 0.9
    assert not policy._helpers_zones_clear((0.0, 0.0), east, DASH)
    assert policy._helpers_zones_clear((0.0, 0.0), west, DASH)
    # From within: one of his is still kept to, another's he may cross on his way out.
    assert not policy._helpers_zones_clear((400.0, 0.0), east, IDLE)
    policy._styx_zones = []
    assert policy._helpers_zones_clear((400.0, 0.0), east, IDLE)


@pytest.mark.parametrize("room, here", [("C_Combat05", True), ("D_Boss01", True), ("D_Combat01", False),
                                        ("A_Combat13", False), ("B_Combat05", False)])
def test_where_elysiums_fighters_can_be(room, here):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs(room=room))
    assert policy._exalted_here() is here


def test_outside_that_fight_the_numbskulls_lane_stays_tartarus_own():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs(room="B_Combat05"))
    assert policy._lunge_of({"name": "SwarmerElite"}) is None
    policy.act(obs())
    assert policy._lunge_of({"name": "SwarmerSuperElite"}) is not None
