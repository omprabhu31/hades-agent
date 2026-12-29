"""Visit a visible Well between the room reward and the exit."""

import math
import time

from .driver import REGION_EXIT_APPROACH, collectable_pickups

VISIT_SECONDS = 11.0
WALK_SECONDS = 2.5
WALK_RADII = 120, 80  # its body keeps him some 80 units from its centre; it can be used from 250
SEEK_SECONDS = 4.0
MAX_APPROACH = 650
MAX_DETOUR = 500
STYX_APPROACH = 1000  # the way to one in a cleared Styx room, wherever the door is (handoff 344)
CLOSE_SECONDS = 3.5
STILL = 12  # a button may still be settling; its height is about ten times this

FOOD_PRICE = 36  # the dearest of nine recorded offers; it gives back about 30% of his health

TONICS = (
    "TemporaryBonusDamageTrait",
    "TemporaryImprovedWeaponTrait",
    "TemporaryImprovedRangedTrait",
    "TemporaryImprovedSecondaryTrait",
    "TemporaryAlphaStrikeTrait",
    "TemporaryArmorDamageTrait",
    "TemporaryBackstabTrait",
)


def shop_reserve(room):
    """One ordinary boon and a meal, or a boon and a Pom in Styx."""
    return 250 if room == "C_PostBoss01" or room.startswith("D_") else 200


def _hurt(hero):
    hp, maximum = hero.get("hp"), hero.get("maxHp")
    return hero.get("lastStands") == 0 or bool(maximum) and hp is not None and hp <= maximum * 0.6


def may_visit(obs, door):
    """Whether a Well would be worth its while here: the room is done and there is money to spend."""
    room = obs.get("room") or {}
    name = room.get("name") or ""
    hero = obs.get("hero") or {}
    money = hero.get("money")
    if (not door or not door.get("lit")
            or not name.startswith(("A_", "B_", "C_", "D_")) or name == "D_Boss01"
            or room.get("combat") or room.get("house") or hero.get("dead")
            or hero.get("lava") or hero.get("poisoned")
            or obs.get("screen") != "InGameUI" or obs.get("screens") or obs.get("boonMenu")
            or obs.get("pickupsComplete") is False or collectable_pickups(obs)):
        return False
    # The cheapest approved tonic is 20 Obols at Heat 0. A Death Defiance (200)
    # takes precedence over the reserve once one of the three is spent: it gives
    # back half of his health, more than any shop sells for that (handoff 333).
    return money is not None and (money >= shop_reserve(name) + 20
                                  or hero.get("lastStands") in (0, 1, 2) and money >= 200
                                  or money >= FOOD_PRICE and _hurt(hero) and hero.get("maxHp")
                                  and hero.get("hp") is not None and hero["hp"] <= hero["maxHp"] * 0.75)


def well_target(obs, door):
    """Take a short diversion only where the current exit stays available."""
    hero, well = obs.get("hero") or {}, obs.get("well")
    if not well or not well.get("ready") or not may_visit(obs, door):
        return None
    here = hero.get("x"), hero.get("y")
    if None in here:
        return None
    target, exit_point = (well["x"], well["y"]), (door["x"], door["y"])
    approach = math.dist(here, target)
    extra = approach + math.dist(target, exit_point) - math.dist(here, exit_point)
    if well.get("promptTarget") or (approach <= MAX_APPROACH and extra <= MAX_DETOUR):
        return well
    # A small room of the Styx: the way back costs only time, and Hades is near.
    if obs["room"]["name"].startswith("D_") and approach <= STYX_APPROACH:
        return well
    return None


def seek_well(macro, door):
    """After a boss the open Well stands beside the way to the stairs, but not yet in the
    picture at the fountain: set out for the stairs until it is there and near (278)."""
    deadline = time.monotonic() + SEEK_SECONDS
    with macro._input_stop(deadline):
        macro._walk_geometry(door["x"], door["y"], REGION_EXIT_APPROACH, deadline, door=True, retry=True,
                             until=lambda obs: well_target(obs, door) is not None or not may_visit(obs, door))
    return well_target(macro.obs(), door)


def choose_offer(obs, *, special=False, fights_ahead=True):
    menu = obs.get("wellShop") or {}
    hero = obs.get("hero") or {}
    money = hero.get("money")
    if money is None:
        return None
    room = (obs.get("room") or {}).get("name") or ""
    reserve = shop_reserve(room)
    hp, maximum = hero.get("hp"), hero.get("maxHp")
    missing = maximum - hp if hp is not None and maximum else 0
    priority = []
    if menu.get("spentDefiance"):
        priority.append("LastStandDrop")
    priority.append("HealDropRange")
    if fights_ahead:
        if maximum and missing >= maximum * 0.10:
            priority.extend(("TemporaryDoorHealTrait", "TemporaryWeaponLifeOnKillTrait"))
        priority.extend(name for name in TONICS if special or name != "TemporaryImprovedSecondaryTrait")
    active = {trait.get("name") for trait in hero.get("traits") or ()}
    for name in priority:
        if name in active:
            continue
        # A refill, and food for the hurt (about 30 Obols), before next region's boons.
        # On the way to Hades so is all food that he can use whole, and a tenth of his
        # health in each of three rooms (45 Obols) once two tenths are missing (344).
        styx = reserve == 250
        due = (name == "LastStandDrop" or name == "HealDropRange" and (styx or _hurt(hero))
               or name == "TemporaryDoorHealTrait" and styx and missing >= maximum * 0.2)
        floor = 0 if due else reserve
        for row in menu.get("rows") or ():
            if (row.get("name") != name or row.get("greyed") or row.get("soldOut")
                    or row.get("currency") != "obols" or row.get("cost") is None
                    or money - row["cost"] < floor):
                continue
            if name == "HealDropRange" and (not row.get("healAmount") or missing < row["healAmount"]):
                continue
            return row
    return None


def _store(obs):
    return (tuple(obs.get("screens") or ()) == ("Store",)
            and obs.get("screen") in ("InGameUI", "Store"))


def _wait_for(macro, frame, deadline, condition):
    """Wait for a fresh result, or return the last fresh frame at timeout."""
    fresh = None
    while time.monotonic() < deadline:
        obs, newer, *_ = macro._snapshot()
        macro._ensure_safe()
        if newer is not None and (frame is None or newer > frame):
            fresh = obs
            if condition(obs):
                break
        time.sleep(max(0, min(0.05, deadline - time.monotonic())))
    return fresh


def buy_at_well(macro, target, *, special=False):
    """One attempt, with fresh confirmations and a recovery path for Store."""
    deadline = time.monotonic() + VISIT_SECONDS
    visit = macro._geometry_visit(macro.obs())
    bought = []
    opened = False

    def same_room(obs):
        return macro._geometry_visit(obs) == visit and not (obs.get("hero") or {}).get("dead")

    def free(obs):
        hero = obs.get("hero") or {}
        return (same_room(obs) and obs.get("screen") == "InGameUI" and not obs.get("screens")
                and not obs.get("boonMenu") and not (obs.get("room") or {}).get("combat")
                and not hero.get("lava") and not hero.get("poisoned")
                and obs.get("pickupsComplete") is not False and not collectable_pickups(obs))

    def current_well(obs):
        well = obs.get("well") or {}
        return well if free(obs) and well.get("id") == target["id"] and well.get("ready") else {}

    def arrived(obs):
        # Out of the picture for a moment it is still where it was.
        well = obs.get("well")
        return not free(obs) or bool(well) and (not current_well(obs) or well.get("promptTarget"))

    with macro._input_stop(time.monotonic() + WALK_SECONDS) as walk_end:
        for radius in WALK_RADII:
            if arrived(macro.obs()) or time.monotonic() >= walk_end:
                break
            routed = macro._walk_geometry(target["x"], target["y"], radius, walk_end, until=arrived)
            if not routed and not arrived(macro.obs()) and time.monotonic() < walk_end:
                macro.walk_to(target["x"], target["y"], radius=radius,
                              timeout=max(0, walk_end - time.monotonic()), until=arrived)

    def showing(obs):
        return same_room(obs) and _store(obs)

    with macro._input_stop(deadline):
        for _ in range(2):
            _, frame, *_ = macro._snapshot()
            fresh = _wait_for(macro, frame, min(deadline - CLOSE_SECONDS, time.monotonic() + 0.65),
                              lambda _: True)
            if fresh is None or not current_well(fresh).get("promptTarget"):
                break
            _, frame, *_ = macro._snapshot()
            macro.interact()
            fresh = _wait_for(macro, frame, min(deadline - CLOSE_SECONDS, time.monotonic() + 0.8),
                              lambda seen: not same_room(seen) or bool(seen.get("screens"))
                              or seen.get("screen") != "InGameUI")
            if fresh is None or not current_well(fresh):
                break

        obs, frame, *_ = macro._snapshot()
        opened = showing(obs)
        buy_end = deadline - CLOSE_SECONDS
        if showing(obs) and not obs.get("wellShop"):
            obs = _wait_for(macro, frame, min(buy_end, time.monotonic() + 2.0),
                            lambda seen: not showing(seen) or bool(seen.get("wellShop"))) or obs
        for _ in range(3):
            row = choose_offer(obs, special=special) if showing(obs) else None
            if row is None or time.monotonic() >= buy_end:
                break
            menu_id = obs["wellShop"]["id"]

            def ready(seen):
                choice = choose_offer(seen, special=special) if showing(seen) else None
                return (choice is not None and seen["wellShop"]["id"] == menu_id
                        and all(choice.get(key) == row.get(key) for key in ("index", "name", "cost"))
                        and math.dist((choice["x"], choice["y"]), (row["x"], row["y"])) <= STILL)

            _, frame, *_ = macro._snapshot()
            with macro._input_stop(buy_end):
                if not macro.click_ui(row["x"], row["y"], ready=ready):
                    obs = macro.obs()
                    continue

            def sold(seen):
                menu = seen.get("wellShop") or {}
                # The game takes the button away at once; its slot may not be read yet.
                return (menu.get("id") == menu_id
                        and not any(slot.get("index") == row["index"] and not slot.get("soldOut")
                                    for slot in menu.get("rows") or ()))

            after = _wait_for(macro, frame, min(buy_end, time.monotonic() + 0.65),
                              lambda seen: not showing(seen) or sold(seen))
            if after is None or not showing(after) or not sold(after):
                break
            bought.append(row["name"])
            obs = after

        # One Escape only: a second that lands as the Store goes would open the
        # pause menu. A Store that stays is left to its button, then the runner.
        for use_button in (False, True):
            obs, frame, *_ = macro._snapshot()
            if not showing(obs) or time.monotonic() >= deadline:
                break
            fresh = _wait_for(macro, frame, min(deadline, time.monotonic() + 0.65), lambda _: True)
            if fresh is None or not showing(fresh):
                break
            obs, frame, *_ = macro._snapshot()
            if not showing(obs):
                break
            if use_button:
                menu = obs.get("wellShop") or {}
                if menu.get("x") is None or menu.get("y") is None or time.monotonic() + 0.85 >= deadline:
                    break
                macro.click_ui(menu["x"], menu["y"], ready=lambda seen: showing(seen)
                               and (seen.get("wellShop") or {}).get("id") == menu["id"])
            else:
                macro.close_screen()
            _wait_for(macro, frame, min(deadline, time.monotonic() + 0.65), lambda seen: not showing(seen))

    obs = macro.obs()
    return {"opened": opened, "bought": bought,
            "store_remaining": "Store" in (obs.get("screens") or ())}
