"""A made-up fight against Hades in closed loop, old policy against new (handoff 237).

    python tests/offline_hades_fight.py OLD_HEURISTIC.py [--geometry DIR] [--fights 20] [--step 0.1]

Attack times, reaches and damage are the game's data (table in
collab/handoffs/237-styx-fights.md). The rest is assumed: how far his lunges
carry, how the hero's swings hold him, his order of attacks. Left out: urns,
summoned shades, boons, casts and Calls, being knocked back or stunned, and
that the arena's pillars stop beams. So it compares two policies; it does not
forecast a fight. Measured since, in live119 (handoff 281): what the rings and
skulls reach, that every skull leaves a stone, the time between the throws of his combo, and that now and then
his pose is gone well before the blow. `--beams` is where his beams start: at his body, each 175
ahead, or all from one point 175 ahead (the game's data leaves it open). Hits on the hero are counted without ending the fight.
"""
import argparse
import math
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from agent.env.actions import ATTACK, DASH, IDLE, SPECIAL  # noqa: E402
from agent.env.navigation import combat_direction  # noqa: E402
from agent.macro import planner  # noqa: E402
from agent.policy.heuristic import HeuristicPolicy  # noqa: E402

DT = 0.01
BODY = 30.0
RING_REACH = 120.0  # so far ahead of its front the ring already hits
SKULL_REACH = 120.0
POSE_LOST = 0.04  # share of his wind-ups whose pose ends halfway (live119: 2 of 47)
APART_FROM = 90.0  # the two bodies do not walk into each other
HITS_TO_EMPTY = 90  # swings a bar lasts: sets the length of a fight, the same for both
PHASE_ONE = {"spin": 1, "thrust": 1, "cast": 1, "unseen": 1}
PHASE_TWO = {"spin": 1, "cast": 1, "combo": 1, "beam": 2, "arc": 1}
IN_A_ROW = {"thrust": 3, "spin": 2}
APART = {"unseen": 4, "combo": 4, "beam": 2, "arc": 2, "mobility": 3}
RANGE = {"spin": 350, "thrust": 350, "arc": 350, "cast": 950}


class Fight:
    def __init__(self, policy, seed, step, second=False, share=1.0, seconds=60.0, only=None, beams="body"):
        self.policy, self.rng, self.step, self.only = policy, random.Random(seed), step, only
        grid = planner.load("D_Boss01")
        self.grid = grid if grid is not None and grid.cells else None
        self.hero, self.boss = (7600.0, 8900.0), (8300.0, 8700.0)
        self.second, self.hp, self.limit = second, share, seconds
        self.now, self.angle = 0.0, 180.0
        self.pose = self.fired = None
        self.visible, self.appears, self.beams_from = True, None, beams
        self.damage, self.landed, self.dashes, self.still, self.took = Counter(), 0, 0, 0, []
        self.safe_until = self.held_until = self.lodged_until = self.dash_from = -1.0
        self.last_swing = -1.0
        self.action, self.dash_way = (0, IDLE, 0), None
        self.waves, self.rings, self.ammo = [], [], []  # a stone: [place, since when, swings it stands, number]
        self.stones = 1
        self.decide_at, self.frame = self.rng.random() * step, 0
        self.recent = []

    # The hero

    def clear(self, start, end):
        if self.grid is None:
            return True  # an open floor: the policy could not know of a wall
        return self.grid.terrain_step_clear(start, end)

    def decide(self):
        rows = []
        if self.visible and (self.appears is None or self.now - self.appears >= 0.15):  # half the fade
            row = {"id": 1, "name": "Hades", "boss": True, "x": self.boss[0], "y": self.boss[1], "los": True,
                   "angle": self.angle, "hpFrac": round(max(0.01, self.hp), 2)}
            if self.pose and (self.appears is None or self.pose[1] > self.appears):
                row["windup"] = {"kind": "pose", "name": self.pose[0], "ago": round(self.now - self.pose[1], 2)}
            elif self.pose:  # out of hiding: counted from the start of the fade
                row["windup"] = {"kind": "pose", "name": self.pose[0], "ago": round(self.now - self.appears, 2)}
            if self.fired is not None and self.now - self.fired < 2:
                row["firedAgo"] = round(self.now - self.fired, 2)
            rows.append(row)
        rows.extend({"id": number, "name": "HadesAmmo", "x": place[0], "y": place[1], "angle": 0, "hpFrac": left / 3,
                     "los": True} for place, since, left, number in self.ammo if since <= self.now)
        frame = round(self.now / 0.05)
        obs = {"room": {"name": "D_Boss01", "depth": 45, "combat": True}, "hud": {"castAmmo": 0}, "enemies": rows,
               "hero": {"x": self.hero[0], "y": self.hero[1], "angle": 0, "hp": 100, "maxHp": 100},
               "elapsed_frames": frame - self.frame,
               "doors": [{"id": ident, "x": at[0], "y": at[1]} for ident, at in (
                   self.grid.anchors.items() if self.grid else ())],
               "view": {"x": self.hero[0], "y": self.hero[1], "halfWidth": 1200, "halfHeight": 680}}
        self.frame = frame
        began = time.perf_counter()
        self.action = tuple(map(int, self.policy.act(obs)))
        self.took.append(time.perf_counter() - began)
        move, button, _ = self.action
        self.still += not move and button == IDLE
        if button == DASH and self.now - self.dash_from >= 0.8:
            self.dash_from, self.dash_way = self.now + 0.05, move or 1
            self.dashes += 1
        elif button in (ATTACK, SPECIAL) and self.now - self.last_swing >= 0.3 and self.now > self.dash_from + 0.2:
            self.last_swing, self.held_until = self.now, self.now + 0.2

    def tick(self):
        if self.now >= self.decide_at:
            self.decide_at += self.step
            self.decide()
        since = self.now - self.dash_from
        if 0 <= since < 0.2:
            way, speed = self.dash_way, 1500.0
        else:
            way, speed = (0 if self.now < self.held_until else self.action[0]), 540.0
        if 0 <= since < 0.24:
            self.safe_until = self.now + 1.5 * DT  # tested after the clock has moved on
        if way:
            ux, uy = combat_direction(way - 1)
            length = math.hypot(ux, uy)
            end = (self.hero[0] + ux / length * speed * DT, self.hero[1] + uy / length * speed * DT)
            near = math.dist(end, self.boss)
            if self.clear(self.hero, end) and (0 <= since < 0.2 or not self.visible or near >= APART_FROM
                                               or near > math.dist(self.hero, self.boss)):
                self.hero = end
        if self.last_swing > 0 and abs(self.now - self.last_swing - 0.1) < DT / 2:
            if self.visible and math.dist(self.hero, self.boss) <= 210:
                self.landed += 1
                self.hp -= 1 / HITS_TO_EMPTY
            else:
                for stone in self.ammo:
                    if stone[1] <= self.now and math.dist(self.hero, stone[0]) <= 210:
                        stone[2] -= 1
                self.ammo = [stone for stone in self.ammo if stone[2] > 0]
        self.move_shots()
        self.now += DT

    def hurt(self, kind, amount):
        if self.now < self.safe_until:
            return False
        self.damage[kind] += amount * (2 if self.now < self.lodged_until else 1)
        return True

    # What flies

    def drop(self, place, wait):
        self.stones += 1
        self.ammo.append([place, self.now + wait, 3, self.stones])

    def move_shots(self):
        kept = []
        for place, axis, gone in self.waves:
            if gone < 0:
                kept.append((place, axis, gone + 1250 * DT))
                continue
            to = math.atan2(place[1] - self.hero[1], self.hero[0] - place[0])
            turn = math.radians(70) * DT
            axis += max(-turn, min(turn, math.remainder(to - axis, math.tau)))
            place = place[0] + 1250 * DT * math.cos(axis), place[1] - 1250 * DT * math.sin(axis)
            if math.dist(place, self.hero) < SKULL_REACH and self.hurt("skull", 25):
                self.lodged_until = self.now + 6.5
                continue
            if gone >= 900:
                self.drop(place, 1.1)
            else:
                kept.append((place, axis, gone + 1250 * DT))
        self.waves = kept
        if 0 < self.lodged_until <= self.now:
            self.lodged_until = -1.0
            self.drop(self.hero, 0.0)
        for stone in [stone for stone in self.ammo if self.now - stone[1] >= 5.1]:
            self.rings.append([stone[0], self.now, 1600, 20, "stone's ring"])
            self.ammo.remove(stone)
        for ring in list(self.rings):
            place, began, reach, amount, kind = ring
            front = 875 * (self.now - began)
            flat = math.hypot(self.hero[0] - place[0], (self.hero[1] - place[1]) / 0.5)
            if front > reach or -20 < flat - front < RING_REACH and self.hurt(kind, amount):
                self.rings.remove(ring)

    # Hades

    def bearing(self):
        return math.degrees(math.atan2(self.boss[1] - self.hero[1], self.hero[0] - self.boss[0])) % 360

    def wait(self, seconds, turn=False, scale=True, off=0.0):
        end = self.now + seconds * (0.8 if scale and self.second and self.hp <= 0.5 else 1)
        while self.now < end - 1e-9:
            if turn:
                self.angle = self.bearing() + off
            self.tick()

    def lunge(self, distance, seconds, moved):
        """One tick of a lunge along his facing."""
        if moved < distance and math.dist(self.boss, self.hero) > APART_FROM:
            axis, way = math.radians(self.angle), distance / seconds * DT
            end = self.boss[0] + way * math.cos(axis), self.boss[1] - way * math.sin(axis)
            if self.clear(self.boss, end):
                self.boss = end
            return moved + way
        return moved

    def wind_up(self, pose, seconds, turn=True, off=0.0):
        if not self.visible:
            # Hidden for the first part of the wind-up, then a fade of 0.3 s, then the last part.
            left = min(0.5, seconds)
            self.pose = pose, self.now
            self.wait(seconds - left)
            self.visible, self.appears, seconds = True, self.now, left
            self.wait(0.3, turn)
        else:
            self.pose = pose, self.now
            if seconds >= 0.5 and self.rng.random() < POSE_LOST:
                self.wait(seconds * 0.4, turn, off=off)
                self.pose, seconds = None, seconds * 0.6
        self.wait(seconds, turn, off=off)
        self.pose, self.fired = None, self.now

    def approach(self, reach):
        until = self.now + 3
        while math.dist(self.boss, self.hero) > reach and self.now < until:
            self.angle = self.bearing()
            axis = math.radians(self.angle)
            end = self.boss[0] + 600 * DT * math.cos(axis), self.boss[1] - 600 * DT * math.sin(axis)
            if self.clear(self.boss, end):
                self.boss = end
            self.tick()

    def spin(self, wind_up=0.6):
        self.wind_up("HadesSpinPreview", wind_up)
        self.angle, moved, hit = self.bearing(), 0.0, False
        for tick in range(32):
            moved = self.lunge(405, 0.3, moved)
            dx, dy = self.hero[0] - self.boss[0], self.hero[1] - self.boss[1]
            if tick >= 14 and not hit and math.hypot(dx / (660 + BODY), dy / (420 + BODY)) < 1:
                hit = self.hurt("spin", 40)
            self.tick()
        self.wait(0.6 + self.rng.uniform(1.5, 2.0))

    def thrust(self, wind_up=0.35, post=0.8):
        self.angle = self.bearing()
        self.wind_up("HadesBattleBidentFlurry_Start", wind_up, turn=False)
        axis, start, moved, hit = math.radians(self.angle), self.boss, 0.0, False
        for tick in range(25):
            moved = self.lunge(250, 0.2, moved)
            dx, dy = self.hero[0] - start[0], start[1] - self.hero[1]
            along, side = dx * math.cos(axis) + dy * math.sin(axis), dx * math.sin(axis) - dy * math.cos(axis)
            if not hit and abs(side) < 100 + BODY and -BODY < along < min(900, 3000 * tick * DT + 100):
                hit = self.hurt("thrust", 30)
            self.tick()
        self.wait(post)

    def turn(self):
        """He turns to the hero by 1500 degrees a second."""
        while True:
            gap = math.degrees(math.remainder(math.radians(self.bearing() - self.angle), math.tau))
            step = 1500 * DT
            self.angle += max(-step, min(step, gap))
            if abs(gap) <= step:
                return
            self.tick()

    def throw(self):
        self.waves.append((self.boss, math.radians(self.angle), -0.1 * 1250))  # it starts 0.1 s late

    def cast(self):
        self.wind_up("HadesBattleAttackRange_StartHold", 0.5)
        self.throw()
        self.wait(0.85)

    def combo(self):
        # He throws at points straight above and below him, wherever the hero is.
        self.angle = 90.0
        self.wind_up("HadesBattleAttackRange_StartHold", 0.5, turn=False)
        self.throw()
        self.wait(0.6)
        self.angle, self.fired = 270.0, self.now  # its pose lasts no time
        self.throw()
        self.wait(0.1)
        self.turn()
        self.thrust(0.1, 1.1)

    def arc(self):
        self.wind_up("HadesBattleAttackArcOne_Start", 0.65)
        self.angle = self.bearing()  # the second swing keeps this line
        gap = 0.15 + 0.2 * (0.8 if self.hp <= 0.5 else 1.0)
        for sense in (1, -1):
            moved, hit, self.fired = 0.0, False, self.now
            for tick in range(round(gap / DT)):
                moved = self.lunge(200, 0.2, moved)
                off = sense * math.degrees(math.remainder(math.radians(self.bearing() - self.angle), math.tau))
                if (not hit and tick < 25 and -90 <= off <= min(160, -90 + 1000 * tick * DT)
                        and math.dist(self.hero, self.boss) < 400 + BODY):
                    hit = self.hurt("arc", 30)
                self.tick()
        self.spin(0.35)

    def beam(self):
        all_round = self.hp <= 0.5
        self.wind_up("HadesBattleCastBeam_Start", 1.5 if all_round else 2.0)
        spokes, apart = (range(18), 20) if all_round else ((-1, 0, 1), 30)
        for tick in range(300):
            turn = (22.5 if all_round else 30) * DT
            self.angle += max(-turn, min(turn, math.degrees(math.remainder(
                math.radians(self.bearing() - self.angle), math.tau))))
            if tick % 10 == 9:
                middle = math.radians(self.angle)
                fan = 175.0 if self.beams_from == "fan" else 0.0
                each = 175.0 if self.beams_from == "each" else 0.0
                dx = self.hero[0] - self.boss[0] - fan * math.cos(middle)
                dy = self.boss[1] - self.hero[1] - fan * math.sin(middle)
                for spoke in spokes:
                    axis = math.radians(self.angle + spoke * apart)
                    if (dx * math.cos(axis) + dy * math.sin(axis) > each
                            and abs(dx * math.sin(axis) - dy * math.cos(axis)) < 24 + BODY):
                        self.hurt("beam", 20)
                        break
            self.tick()
        self.wait(1.4)

    def mobility(self):
        for _ in range(3):
            self.wait(0.1)
            self.angle = self.rng.uniform(0, 360)
            moved = 0.0
            for _ in range(30):
                moved = self.lunge(400, 0.3, moved)
                self.tick()
        self.spin(0.35)

    def unseen(self):
        self.wind_up("HadesBattleInvisibility", 0.4)
        self.wait(1.0)
        self.visible = False
        for _ in range(50):
            axis, far = self.rng.uniform(0, math.tau), self.rng.uniform(300, 1000)
            place = 8000 + far * math.cos(axis), 8650 + 0.6 * far * math.sin(axis)
            if self.clear(place, place):
                self.boss = place
                break
        self.wait(self.rng.uniform(1, 2))

    def choose(self):
        if self.only:
            return self.rng.choice(self.only)
        weights = dict(PHASE_TWO if self.second else PHASE_ONE)
        if self.second and self.hp <= 0.5:
            weights["mobility"] = 1
        if not self.second and self.hp <= 1 / 3:
            weights["combo"] = 1
        for kind in list(weights):
            last = self.recent[-IN_A_ROW.get(kind, 99):]
            if (len(last) == IN_A_ROW.get(kind) and set(last) == {kind}
                    or kind in self.recent[-APART.get(kind, 0):] and kind in APART or
                    kind == "cast" and self.lodged_until > 0):
                del weights[kind]
        return self.rng.choices(list(weights), list(weights.values()))[0]

    def run(self):
        while self.now < self.limit:
            if self.hp <= 0:
                if self.second:
                    break
                self.hp, self.second, self.recent = 1.0, True, []
                self.boss = (8000.0, 8900.0)
                # His bar fills, and the ring comes without a wind-up.
                self.pose = None
                self.wait(self.rng.uniform(0.5, 1.7) + 0.65, scale=False)
                self.fired = self.now
                self.rings.append([self.boss, self.now + 0.1, 3000, 35, "clearing ring"])
                self.wait(1.4)
            kind = self.choose()
            self.recent.append(kind)
            if self.visible and kind in RANGE:
                self.approach(RANGE[kind])
            getattr(self, kind)()
            self.wait(0.2)
        return self


def fights(make, count, step, **options):
    return [Fight(make(), seed, step, **options).run() for seed in range(count)]


def report(name, rows):
    total = sum((row.damage for row in rows), Counter())
    seconds, damage = sum(row.now for row in rows), sum(total.values())
    landed = sum(row.landed for row in rows)
    took = sorted(1000 * one for row in rows for one in row.took)
    print(f"{name:4} {seconds:6.0f} s  damage {damage / seconds * 60:6.0f} a minute, {damage / max(1, landed):5.2f} "
          f"for each swing landed; swings landed {landed / seconds * 60:5.1f} a minute; ended "
          f"{sum(row.second and row.hp <= 0 for row in rows)}/{len(rows)}; "
          f"dashes {sum(row.dashes for row in rows) / seconds * 60:.0f} a minute; "
          f"decisions {took[len(took) // 2]:.1f} ms, one in a thousand over {took[-len(took) // 1000]:.1f}, "
          f"slowest {took[-1]:.0f}; idle {100 * sum(row.still for row in rows) / len(took):.0f}%")
    print("     by attack, a minute: " + ", ".join(
        f"{kind} {amount / seconds * 60:.0f}" for kind, amount in total.most_common()))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old", type=Path)
    parser.add_argument("--geometry", type=Path)
    parser.add_argument("--fights", type=int, default=20)
    parser.add_argument("--step", type=float, default=0.1)
    parser.add_argument("--seconds", type=float, default=300.0)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--second", action="store_true")
    parser.add_argument("--share", type=float, default=1.0)
    parser.add_argument("--beams", choices=("body", "each", "fan"), default="body")
    args = parser.parse_args()
    from offline_ranged_replay import load_policy
    if args.geometry:
        original = planner.load
        planner.load = lambda room, directory=args.geometry: original(room, directory)
    for name, kind in (("old", load_policy(args.old, "old_heuristic")), ("new", HeuristicPolicy)):
        report(name, fights(kind, args.fights, args.step, seconds=args.seconds, only=args.only,
                            second=args.second, share=args.share, beams=args.beams))


if __name__ == "__main__":
    main()
