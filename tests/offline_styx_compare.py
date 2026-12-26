"""Outside the Temple of Styx nothing may change (handoff 237).

    python tests/offline_styx_compare.py OLD_HEURISTIC.py [--fights 150]

Made-up fights in the rooms of the other regions, among them the Styx's own
units and poses, each played in closed loop by the old policy. The new one gets
the same observations, and every action must be the same.
"""
import argparse
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from agent.env.actions import DASH  # noqa: E402
from agent.env.navigation import combat_direction  # noqa: E402
from agent.policy.heuristic import HeuristicPolicy  # noqa: E402

ROOMS = ["A_Combat05", "A_Boss01", "B_Combat03", "B_Boss01", "C_Combat05", "C_Boss01", "C_MiniBoss01", "A_MiniBoss01"]
UNITS = {
    "PunchingBagUnit": ["EnemyWretchGluttonAttackCharge"], "ThiefMineLayer": [], "HeavyMelee": ["EnemyWretchThugAttackCharge"],
    "LightRanged": ["EnemyWretchCasterAttackCharge"], "Harpy": ["FuryBeamCharge", "FuryLungeCharge", "FuryWhipWhirl_Start"],
    "ShadeSpearUnit": ["ShadeSpear_PreAttack"], "ShadeBowUnit": ["ShadeBowStart"], "Chariot": ["ChariotAttackCharge"],
    "Theseus": ["TheseusSpinPreview", "TheseusSpearThrow_Charge"], "Minotaur": ["MinotaurAttackSwings_PreAttack"],
    "RatThug": ["EnemyRatThugAttackBite_Start"], "SatyrRanged": ["SatyrRangedAttack_Start"],
    "Hades": ["HadesSpinPreview", "HadesBattleCastBeam_Start", "HadesBattleBidentFlurry_Start"],
}
BOSSES = {"Harpy", "Theseus", "Minotaur", "Hades"}


def play(old, new, seed):
    rng = random.Random(seed)
    room, x, y = rng.choice(ROOMS), 0.0, 0.0
    units = [{"id": 10 + i, "name": name, "x": rng.uniform(-900, 900), "y": rng.uniform(-600, 600), "angle": 0.0,
              "hpFrac": 1.0, "los": True, "boss": name in BOSSES}
             for i, name in enumerate(rng.choices(list(UNITS), k=rng.randint(1, 5)))]
    pose = {}
    for tick in range(80):
        now, rows = tick / 10, []
        for unit in units:
            to = math.atan2(unit["y"] - y, x - unit["x"])
            began, name = pose.get(unit["id"], (None, None))
            row = dict(unit)
            if began is None:
                unit["x"] += 25 * math.cos(to)
                unit["y"] -= 25 * math.sin(to)
                unit["angle"] = round(math.degrees(to) % 360, 1)
                if UNITS[unit["name"]] and rng.random() < 0.12:
                    pose[unit["id"]] = now, rng.choice(UNITS[unit["name"]])
            elif now - began < 0.7:
                row["windup"] = {"kind": "pose", "name": name, "ago": round(now - began, 2)}
            elif now - began < 1.6:
                row["firedAgo"] = round(now - began - 0.7, 2)
            else:
                del pose[unit["id"]]
            if rng.random() > 0.01:  # now and then one is not listed
                rows.append(row)
        obs = {"room": {"name": room, "depth": seed, "combat": True}, "hud": {"castAmmo": 1}, "enemies": rows,
               "hero": {"x": x, "y": y, "angle": 0, "hp": 100 - tick // 9, "maxHp": 100, "poisoned": tick % 3 == 0},
               "elapsed_frames": 2, "interactables": [{"id": 5, "kind": "curePool", "ready": True, "x": 300, "y": 0}],
               "view": {"x": x, "y": y, "halfWidth": 1066, "halfHeight": 600}}
        action, other = (tuple(map(int, policy.act(obs))) for policy in (old, new))
        if action != other:
            return room, tick, action, other
        if action[0]:
            ux, uy = combat_direction(action[0] - 1)
            reach = 300 if action[1] == DASH else 54
            x, y = x + ux * reach, y + uy * reach
    return None


def main():
    from offline_ranged_replay import load_policy
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old", type=Path)
    parser.add_argument("--fights", type=int, default=150)
    args = parser.parse_args()
    kind = load_policy(args.old, "old_heuristic")
    wrong = [found for seed in range(args.fights) if (found := play(kind(), HeuristicPolicy(), seed))]
    print(f"{args.fights} fights, {80 * args.fights} decisions; fights with a different action: {len(wrong)}", *wrong[:5], sep="\n")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
