"""Project the pre-boss ware rule over recorded visits. See the shop note.

A projection, not a replay: the game was not run. For each A_PreBoss01 visit
it reads the wares on entry, the purchases the macro made (an Obol drop and
the ware vanishing), their prices and their HP effect, then steps the new
rule (rules.ware_wanted and ware_order, one press per ware) over the same
wares. A ware the macro never bought has an unknown price and contents: a
projected press on it is listed with a question mark and the projection
goes on as if it were not bought, so those rows are conditional.

Usage: python tests/offline_preboss_shop_projection.py runtime/logs/live032.jsonl
"""

import argparse
import json

from agent.macro.rules import ware_order, ware_wanted

KEYS = (b"A_PreBoss01", b"A_Boss01", b'"room_start"')
ATTRIBUTE_FRAMES = 12  # a purchase's HP change shows within this many frames of its Obol drop


def visits(path):
    out, visit, meg_wait = [], None, None
    with open(path, "rb") as stream:
        for line in stream:
            if not any(key in line for key in KEYS):
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue  # a recording can end in a partial line
            if row["k"] == "event":
                if row["d"].get("type") == "room_start":
                    room = (row["d"].get("detail") or {}).get("room")
                    if room == "A_PreBoss01":
                        visit = {"frame": row["f"], "frames": []}
                        out.append(visit)
                    else:
                        meg_wait = visit if room == "A_Boss01" else None
                        visit = None
                continue
            if row["k"] != "obs":
                continue
            obs = row["d"].get("obs") or {}
            name = (obs.get("room") or {}).get("name")
            hero = obs.get("hero") or {}
            if hero.get("hp") is None:
                continue
            if visit is not None and name == "A_PreBoss01":
                visit["frames"].append((row["f"], hero, obs.get("pickups") or []))
            elif meg_wait is not None and name == "A_Boss01":
                meg_wait["meg"] = (row["f"], hero["hp"], hero["maxHp"], hero.get("money"))
                meg_wait = None
    return out


def purchases(frames):
    """(ware id, price, hp before, hp and max hp after) for each Obol drop."""
    found = []
    for i in range(1, len(frames)):
        (_, before, _), (frame, after, _) = frames[i - 1], frames[i]
        drop = (before.get("money") or 0) - (after.get("money") or 0)
        if drop <= 0:
            continue
        present = {p["id"] for p in frames[i - 1][2]}
        # A bought boon stays on the floor until its menu opens, after
        # Charon's line (live032: up to 3,000 frames); the ware is the first
        # one to vanish after the drop.
        gone = set()
        for _, _, later_pickups in frames[i:]:
            gone = present - {p["id"] for p in later_pickups}
            if gone:
                break
        later = max(frames[i:i + ATTRIBUTE_FRAMES], key=lambda f: f[1]["hp"])[1]
        found.append({"frame": frame, "ids": sorted(gone), "price": drop,
                      "hp": (before["hp"], before["maxHp"]), "after": (later["hp"], later["maxHp"])})
    return found


def effect(purchase):
    (hp, top), (hp2, top2) = purchase["hp"], purchase["after"]
    if top2 > top:
        return "heart", top2 - top
    if hp2 > hp:
        return "heal", None  # food restores 40% of max HP, capped at max
    return None, None


def project(entry, wares, known):
    """Step the rule over the entry wares. known: id -> (price, effect).
    Returns the hero after, the ids pressed in order and the unknown ids."""
    hero = dict(entry)
    pressed, order, unknown = set(), [], []
    while True:
        rows = [w for w in wares if w["id"] not in pressed and ware_wanted(w, hero)]
        if not rows:
            return hero, order, unknown
        ware = sorted(rows, key=ware_order)[0]
        pressed.add(ware["id"])
        order.append(ware["id"])
        if ware["id"] not in known:
            unknown.append(ware["id"])
            continue  # projected as not bought
        price, (kind, extra) = known[ware["id"]]
        if price > hero["money"]:
            order[-1] = -ware["id"]  # refused by the game: no state change, however often pressed
            continue
        hero["money"] -= price
        if kind == "heal":
            hero["hp"] = min(hero["maxHp"], hero["hp"] + round(0.4 * hero["maxHp"]))
        elif kind == "heart":
            hero.update(hp=hero["hp"] + extra, maxHp=hero["maxHp"] + extra)


def label(ware):
    return ware.get("name") or "consumable"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log")
    args = parser.parse_args()
    print("| Entry frame | Entry HP | Entry Obols | Wares on entry | Bought (price, HP after) | Meg entry HP, Obols "
          "| Rule presses, in order | Projected HP, Obols on leaving | Difference from actual leaving |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for visit in visits(args.log):
        if not visit["frames"]:
            continue
        frame, hero, pickups = visit["frames"][0]
        entry = {"hp": hero["hp"], "maxHp": hero["maxHp"], "money": hero["money"]}
        wares = [p for p in pickups if not p.get("blocking")]
        names = {p["id"]: label(p) for p in pickups}
        meg = visit.get("meg")
        meg_text = f"{meg[1]}/{meg[2]}, {meg[3]}" if meg else "not reached"
        if not wares:
            reward = ", ".join(label(p) for p in pickups) or "none"
            print(f"| {frame} | {entry['hp']}/{entry['maxHp']} | {entry['money']} | no shop (reward: {reward}) "
                  f"| — | {meg_text} | — | — | — |")
            continue
        bought = purchases(visit["frames"])
        known = {}
        for b in bought:
            if len(b["ids"]) == 1:
                known[b["ids"][0]] = (b["price"], effect(b))
        actual = "; ".join(f"{'/'.join(names.get(i, '?') for i in b['ids']) or '?'} ({b['price']}, "
                           f"{b['after'][0]}/{b['after'][1]})" for b in bought) or "nothing"
        last = visit["frames"][-1][1]
        projected, order, unknown = project(entry, wares, known)

        def step(i):
            name = names[abs(i)]
            if i < 0:
                return name + " (refused: too dear)"
            if i in unknown:
                return name + " (?)"
            price, (kind, _) = known[i]
            return f"{name} ({price}{', ' + kind if kind else ''})"
        rule = ", ".join(step(i) for i in order) or "nothing"
        proj_text = f"{projected['hp']}/{projected['maxHp']}, {projected['money']}"
        diff = (f"HP {projected['hp'] - last['hp']:+d}, max HP {projected['maxHp'] - last['maxHp']:+d}, "
                f"Obols {projected['money'] - last['money']:+d}")
        if unknown:
            proj_text += " if (?) not bought"
        print(f"| {frame} | {entry['hp']}/{entry['maxHp']} | {entry['money']} | "
              f"{', '.join(label(w) for w in wares)} | {actual} | {meg_text} | {rule} | {proj_text} | {diff} |")


if __name__ == "__main__":
    main()
