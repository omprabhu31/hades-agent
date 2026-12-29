"""Pure decision rules for everything outside combat (no I/O, unit-tested).

Inputs are the bridge's policy observation (on-screen information only).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .styx import HUB, LAST_DOOR

# World angles equal screen angles (calibration 2026-11-26): 0 = right,
# counter-clockwise, world y grows downwards.
_SECTORS = ["right", "up_right", "up", "up_left", "left", "down_left", "down", "down_right"]


def world_dir_to_movement(dx: float, dy: float) -> str | None:
    """Nearest of the 8 movement directions for a world-space displacement."""
    if dx == 0 and dy == 0:
        return None
    theta = math.degrees(math.atan2(-dy, dx)) % 360
    return _SECTORS[int((theta + 22.5) // 45) % 8]


def ui_to_window(x: float, y: float, win_w: float, win_h: float) -> tuple[float, float]:
    """Map the game's 1920x1080 UI layout to window-normalised (u, v).

    The game letterboxes a 16:9 picture into the window (black bars seen on
    the 1512x982 window), so scale by the limiting side and centre.
    """
    scale = min(win_w / 1920, win_h / 1080)
    ox = (win_w - 1920 * scale) / 2
    oy = (win_h - 1080 * scale) / 2
    return (ox + x * scale) / win_w, (oy + y * scale) / win_h


# Clear-oriented door values from docs/knowledge/codex/meta_progression.md.
# The synthesis puts regular resource rooms above the biome exit.
DOOR_PRIORITY = {
    "Boon": 68,
    "Devotion": 64,
    "HermesUpgrade": 73,
    "RoomRewardMaxHealthDrop": 74,
    "RoomRewardMoneyDrop": 42,
    "StackUpgrade": 49,
    "WeaponUpgrade": 90,
    "GemDrop": 14,
    "GiftDrop": 20,
    "LockKeyDrop": 18,
    "RoomRewardMetaPointDrop": 22,
    "SuperGemDrop": 42,
    "SuperGiftDrop": 39,
    "SuperLockKeyDrop": 40,
    "RoomRewardHealDrop": 10,
    "Shop": 38,
    "Story": 86,
    "Hidden": 35,
    "BiomeExit": 12,
    "TrialUpgrade": 0,  # Optional Chaos: the current route has no gate/fee handling.
}
_RUN_PROGRESS_REWARDS = {
    reward + "RunProgress": reward
    for reward in ("GemDrop", "GiftDrop", "LockKeyDrop", "RoomRewardMetaPointDrop")
}


# Routes to doors the straight walker cannot reach, taken from the hero path of
# a logged successful exit (visible map geometry, not hidden state). Keyed by
# room and the door position rounded to 10 units.
DOOR_ROUTES = {
    # Live 2026-11-27: reachable only from below; a wall blocks the straight line
    # from the north-east (runtime/logs/live025.jsonl).
    ("A_Combat08A", 2710, 7750): [(3480.0, 8260.0), (3200.0, 8100.0), (2900.0, 7960.0), (2700.0, 7860.0)],
}


def door_route(room: str | None, dx: float, dy: float, hx: float, hy: float) -> list[tuple[float, float]]:
    """The whole logged route to this door. Starting from the point nearest the
    hero failed live (2026-11-27): that point was behind the same wall.

    Hand-written routes come first, then routes built from logs by
    scripts/build_door_routes.py (runtime/door_routes.json).
    """
    route = DOOR_ROUTES.get((room, round(dx, -1), round(dy, -1)))
    if route:
        return list(route)
    built = _built_routes().get(f"{room}|{round(dx, -1):.0f}|{round(dy, -1):.0f}") or []
    return [(float(x), float(y)) for x, y in built]


_ROUTES_FILE = Path(__file__).resolve().parents[2] / "runtime" / "door_routes.json"
_ROUTES_CACHE: dict = {}


def _built_routes() -> dict:
    """runtime/door_routes.json, reloaded when the file changes."""
    try:
        mtime = _ROUTES_FILE.stat().st_mtime
    except OSError:
        return {}
    if _ROUTES_CACHE.get("mtime") != mtime:
        try:
            _ROUTES_CACHE.update(mtime=mtime, routes=json.loads(_ROUTES_FILE.read_text()))
        except (OSError, ValueError):
            return {}
    return _ROUTES_CACHE.get("routes") or {}


def detour_points(hx: float, hy: float, tx: float, ty: float,
                  offsets: tuple[float, ...] = (350.0, -350.0, 700.0, -700.0)) -> list[tuple[float, float]]:
    """Waypoints beside the straight hero-to-target line, nearest first.

    The macro walker has no path planner; when an obstacle blocks the straight
    line (live 2026-11-26: a door 480 units behind a wall in A_Combat08A held
    the hero for 14 minutes), trying points to either side of the midpoint
    usually opens a clear line to the target.
    """
    dx, dy = tx - hx, ty - hy
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return []
    px, py = -dy / length, dx / length  # unit vector perpendicular to the line
    mx, my = hx + dx / 2, hy + dy / 2
    return [(mx + px * off, my + py * off) for off in offsets]


def _hp_fraction(hero: dict) -> float | None:
    hp, maximum = hero.get("hp"), hero.get("maxHp")
    if hp is not None and maximum:
        return hp / maximum
    return None


_FOOD = "RoomRewardHealDrop"
_HEART = "RoomRewardMaxHealthDrop"
_GOD_BOON_MENUS = {
    "AphroditeUpgrade", "AresUpgrade", "ArtemisUpgrade", "AthenaUpgrade",
    "DemeterUpgrade", "DionysusUpgrade", "HermesUpgrade", "PoseidonUpgrade",
    "ZeusUpgrade",
}
_RUN_UPGRADES = _GOD_BOON_MENUS | {"TrialUpgrade", "StackUpgrade", "WeaponUpgrade"}


def preboss_shop(name: str | None) -> bool:
    return "_PreBoss" in (name or "") or name == "D_Hub"


def ware_room(name: str | None) -> bool:
    """Rooms where Charon's wares stand on the floor."""
    return "_Shop" in (name or "") or preboss_shop(name)


def _needs_food(hero: dict) -> bool | None:
    hp, max_hp = hero.get("hp"), hero.get("maxHp")
    if hp is None or not max_hp:
        return None
    return 5 * (max_hp - hp) >= max_hp


def ware_wanted(ware: dict, hero: dict | None, room: str | None = None, *, approach=False) -> bool:
    """Allow an approach on a blank HUD and require a visible balance to buy."""
    hero = hero or {}
    cost, money = ware.get("cost"), hero.get("money")
    if cost is None or cost <= 0 or (money is None and not approach):
        return False
    if money is not None and cost > money:
        return False
    kind = ware.get("kind")
    if kind == _FOOD:
        needs_food = _needs_food(hero)
        return needs_food is True or (needs_food is None and approach)
    return (kind in {_HEART, "StoreRewardRandomStack"} or kind in _RUN_UPGRADES
            or (kind == "ware" and preboss_shop(room)))


def ware_is_food(ware: dict) -> bool:
    return ware.get("kind") == _FOOD


def ware_meal_candidate(candidate: dict, purchase: dict, hero: dict | None, room: str | None) -> bool:
    """Check for a meal that paying for a Heart or mystery bag could put out of reach."""
    hero = hero or {}
    money = hero.get("money")
    kind = purchase.get("kind")
    competes_with_food = kind == _HEART or (kind == "ware" and preboss_shop(room))
    if not competes_with_food or money is None or _needs_food(hero) is not True:
        return False
    remaining = money - purchase["cost"]
    cost = candidate.get("cost")
    if cost is not None:
        return ware_is_food(candidate) and remaining < cost <= money
    # An unread consumable might be food. Reserve the usual meal allowance
    # when deciding whether to look. The drawn price alone authorises a buy.
    return candidate.get("kind") == "consumable" and remaining < 50 <= money


def ware_approach_order(ware: dict) -> int:
    """Keep the 045 consumable-first order when a price comes into range."""
    kind = ware.get("kind")
    if kind == _FOOD and ware.get("cost") is not None:
        # Visit a recognised meal before an equally ranked Heart. The
        # buyer still checks the current HP, price and purchase prompt.
        return -1
    return 1 if kind == "loot" or kind in _RUN_UPGRADES else 0


def ware_order(ware: dict, hero: dict | None = None) -> int:
    """Prioritise food with a real deficit, then Hearts and upgrades."""
    kind = ware.get("kind")
    if "cost" not in ware:
        # Task 045 ordering for legacy observations.
        return 0 if (kind == "consumable" and not ware.get("name")) or ware.get("name") in {_FOOD, _HEART} else 1
    if kind == _FOOD and _needs_food(hero or {}) is not False:
        return 0
    if kind == _HEART:
        return 1
    return 2 if kind in _RUN_UPGRADES else 3


# The icon the game draws beside the reward of a mini-boss room.
MINIBOSS_MARK = "RoomElitePreview2"


def _miniboss_penalty(door: dict, obs: dict) -> int:
    """How much less a door is worth because its drawn mark announces a mini-boss.

    From 12 to 17 December 2026 a mini-boss room cost about 20 HP more than an
    ordinary room in Tartarus and about 30 more in Asphodel (few visits there).
    Its reward is better, so a healthy hero still takes it in Tartarus.
    """
    if door.get("mark") != MINIBOSS_MARK:
        return 0
    hp = _hp_fraction(obs.get("hero") or {})
    if hp is not None and hp <= 0.5:
        return 45
    # In the Temple every wing is as likely to hold the sack, so the marked one
    # only costs health (handoff 236).
    return 20 if (obs.get("room") or {}).get("biome") in ("Asphodel", "Styx") else 0


def door_score(door: dict, obs: dict) -> int:
    """The reward's worth now, less the risk of a marked mini-boss room."""
    return _reward_score(door, obs) - _miniboss_penalty(door, obs)


def last_styx_door(door: dict, obs: dict) -> bool:
    """The hub's door to Hades: known by its place, for it shows no reward."""
    return door.get("id") == LAST_DOOR and (obs.get("room") or {}).get("name") == HUB


PREBOSS_EXITS = (12, 22, 34)  # their doors lead to the room before the boss


def _reward_score(door: dict, obs: dict) -> int:
    reward = door.get("reward")
    reward = _RUN_PROGRESS_REWARDS.get(reward, reward)
    base = DOOR_PRIORITY.get(reward, 0)
    if last_styx_door(door, obs):
        return 200  # open only once he has the sack; a Heart wing is the runner's choice
    hero = obs.get("hero") or {}
    hp = _hp_fraction(hero)
    low = hp is not None and hp <= 0.45
    biome = (obs.get("room") or {}).get("biome")
    # Near half health in Tartarus, secure the extra HP before heading into
    # the later fights. Keep the existing emergency scores at 45% or less.
    tartarus_buffer = biome == "Tartarus" and hp is not None and hp <= 0.55
    depleted = hero.get("lastStands") == 0
    money = hero.get("money")
    tray = hero.get("traits")
    traits = _tray_by_name(tray)

    if reward == "RoomRewardMaxHealthDrop":
        small_health_pool = hero.get("maxHp") is not None and hero["maxHp"] < 100
        # 89 beats an attack or dash boon (88) without beating a hammer (90)
        # when the hero still has Death Defiance and at least 100 max HP.
        bonus = 24 if low else 15 * tartarus_buffer
        return base + bonus + 8 * depleted + 8 * small_health_pool
    if reward == "RoomRewardHealDrop":
        return base + 95 * low
    if reward == "RoomRewardMoneyDrop":
        # A regular gold door's nominal payout is 100 Obols (ConsumableData.lua:732).
        closes_budget = money is not None and any(money < price <= money + 100 for price in (125, 150, 200))
        return base + 22 * closes_budget
    if reward == "Shop" and money is not None and hp is not None:
        # Food costs 50 Obols and restores 40% of maximum health. In 29 stocked
        # visits at 45% health or less with 200 Obols the hero gained about
        # 55 HP (live069 to live095, handoff 156). 99 stays below a first
        # hammer and Sisyphus (both 100), whose heal is free and certain. A
        # healthy hero keeps the base score: nothing shows a shop beats a boon.
        if money >= 50 and hp <= 0.30:
            return 99
        if money >= 200 and low:
            return 96
        # The gaps of that rule (handoff 333). 92 beats a boon for an empty
        # slot (88), not a Heart for the hurt (98).
        if money >= 50 and low:
            return 92
        if money >= 200 and hp <= 0.60 and biome in ("Asphodel", "Elysium"):
            # A room with a fight cost 44 HP in Asphodel and 79 in Elysium, but
            # 10 in Tartarus. Before the boss both doors lead to a quiet room,
            # so there a Heart (74) and Hermes (73) are worth more.
            return 72 if (obs.get("room") or {}).get("depth") in PREBOSS_EXITS else 76
    if reward == "Devotion":
        # The spurned god alone took 110 to 163 HP in four of the five Trials
        # there from live110 to live116, for one boon more: below a shop, gold
        # or a Pom, above what is of no use to this run (handoff 259).
        costly = biome in ("Asphodel", "Elysium")
        weak = low or costly and hp is not None and hp <= 0.5  # where a mini-boss's door loses most too
        return max(1, base - 36 * costly - 30 * weak - 16 * depleted)
    if reward == "WeaponUpgrade" and tray is not None:
        return base + 10 * _HAMMER_BANDS.keys().isdisjoint(traits)
    if reward == "HermesUpgrade" and tray is not None:
        return base + 12 * _HERMES_MOBILITY.isdisjoint(traits)
    if reward == "StackUpgrade" and tray is not None:
        return base + (19 if any(_slot(name, traits) == "Melee" for name in traits) else -20)
    if reward == "Boon" and tray is not None:
        god = door.get("god")
        slots = {_slot(name, traits) for name in traits}
        if god in _ATTACK_GODS and ("Melee" not in slots or god == "AthenaUpgrade" and "Rush" not in slots):
            return base + 20
    if reward == "Story":
        if tartarus_buffer:
            return base + 14
        if biome == "Elysium" and (low or depleted):
            return base + 20
    return base


def choose_door(obs: dict) -> dict | None:
    """Pick a lit exit door, preferring higher-value rewards, then nearer ones."""
    hero = obs.get("hero") or {}
    # Chaos gates cost HP and the macro has no gate handling yet (review 026).
    lit = [d for d in obs.get("doors") or [] if d.get("lit") and d.get("reward") != "TrialUpgrade"]

    def key(d):
        dist = math.hypot(d["x"] - hero.get("x", 0), d["y"] - hero.get("y", 0))
        return (-door_score(d, obs), dist)

    return min(lit, key=key, default=None)


RARITY_RANK = {"Common": 0, "Rare": 1, "Epic": 2, "Heroic": 3, "Legendary": 4}

# Exact core trait IDs also identify slots when the tray is hidden.
_OLYMPIANS = ("Aphrodite", "Ares", "Artemis", "Athena", "Demeter", "Dionysus", "Poseidon", "Zeus")
_CORE_SLOTS = {
    god + suffix + "Trait": slot
    for god in _OLYMPIANS
    for suffix, slot in (("Weapon", "Melee"), ("Rush", "Rush"), ("Secondary", "Secondary"),
                         ("Ranged", "Ranged"), ("Shout", "Shout"))
}
_ATTACK_GODS = {god + "Upgrade" for god in _OLYMPIANS}
_HERMES_MOBILITY = {"BonusDashTrait", "DodgeChanceTrait", "HermesWeaponTrait"}

_DIVINE_DASH = "AthenaRushTrait"
_ARES_CORE = {"AresWeaponTrait", "AresSecondaryTrait"}
_ATHENA_CORE = {"AthenaWeaponTrait", "AthenaSecondaryTrait"}
_WEAK_CORE = {"AphroditeWeaponTrait", "AphroditeSecondaryTrait", "AphroditeRangedTrait", "AphroditeRushTrait"}
_ARTEMIS_CRIT = {"ArtemisWeaponTrait", "ArtemisSecondaryTrait", "ArtemisRangedTrait"}
_ARTEMIS_CORE = _ARTEMIS_CRIT | {"ArtemisShoutTrait"}
_HANGOVER_CORE = {"DionysusWeaponTrait", "DionysusSecondaryTrait", "DionysusRushTrait", "DionysusShoutTrait"}
_DUO_REQUIREMENTS = {
    "TriggerCurseTrait": (_ARES_CORE, _ATHENA_CORE),
    "HeartsickCritDamageTrait": (_WEAK_CORE, _ARTEMIS_CRIT),
    "ArtemisReflectBuffTrait": (_ARTEMIS_CORE, _ATHENA_CORE),
    "DionysusAphroditeStackIncreaseTrait": (_HANGOVER_CORE, _WEAK_CORE),
    "PoisonCritVulnerabilityTrait": (_HANGOVER_CORE, _ARTEMIS_CORE),
}
_DUO_BANDS = {
    "TriggerCurseTrait": 86,
    "HeartsickCritDamageTrait": 78,
    "ArtemisReflectBuffTrait": 78,
    "DionysusAphroditeStackIncreaseTrait": 72,
    "PoisonCritVulnerabilityTrait": 72,
}
_REVIVE_BOONS = {"LastStandDurationDrop", "LastStandHealDrop", "LastStandHealTrait", "LastStandDurationTrait"}

# By what a full gauge does to a boss (handoff 230), base damage: he loses to
# bosses by too little damage and too many hits, so a shield counts as well.
_CALL_BANDS = {
    "AthenaShoutTrait": 63,     # 9 s unhurt, and the sword goes on
    "AphroditeShoutTrait": 62,  # 2,500 at once, it seeks, and bosses can be charmed
    "AresShoutTrait": 61,       # 6 s unhurt, up to 1,800 in touch, without the sword
    "ArtemisShoutTrait": 60,    # 1,000 before its criticals, it seeks from far
    "ZeusShoutTrait": 59,       # up to 1,800 beside the sword, but only within 400
    "PoseidonShoutTrait": 58,   # 7 s unhurt, 250 a touch, but hard to steer
    "DemeterShoutTrait": 57,    # about 400 and Chill, for whoever stays in it
    "DionysusShoutTrait": 56,   # Hangover alone, which stacks only so far
}

# Stygian Blade tap-policy bands. Rarity never moves a card between bands.
_BOON_BANDS = {
    _DIVINE_DASH: 100,
    "ChaosBlessingExtraChanceTrait": 92,
    "AphroditeWeaponTrait": 80,
    "DionysusWeaponTrait": 80,
    "ZeusWeaponTrait": 80,
    "AthenaWeaponTrait": 75,
    "ArtemisWeaponTrait": 75,
    "DemeterWeaponTrait": 75,
    # Level with the three above: without Poms he measured 54 and 57 damage a
    # swing, against 55 for Artemis and 51 for Athena (review of 178).
    "AresWeaponTrait": 75,
    # In five attempts his damage a second with it was level with the other
    # attack boons in the same rooms (handoff 319); last among them all the same.
    "PoseidonWeaponTrait": 72,
    "UnstoredAmmoDamageTrait": 72,
    **dict.fromkeys(_HERMES_MOBILITY, 65),
    "TrapDamageTrait": 60,
    # Static Discharge, offered only with a boon of Zeus. Rooms with it went
    # faster, in five attempts of which three count (handoff 319).
    "ZeusLightningDebuff": 60,
    "PoseidonRushTrait": 56,
    "ArtemisRangedTrait": 56,
    "AthenaRangedTrait": 56,
    "ZeusRangedTrait": 56,
    "DionysusRangedTrait": 56,  # Trippy Shot: 13 HP a room less in five attempts (handoff 319)
    "PoseidonRangedTrait": 56,
    **_CALL_BANDS,
    "AphroditeRangedTrait": 42,
    "AphroditeSecondaryTrait": 42,
    "AthenaSecondaryTrait": 42,
    "ArtemisSecondaryTrait": 42,
    "RushSpeedBoostTrait": 42,
    "RushRallyTrait": 42,
    "AphroditeRushTrait": 36,
    "DemeterRushTrait": 36,
    "ZeusRushTrait": 32,
    "ArtemisRushTrait": 25,
}
# These turn the cast into something round himself: a pulse of 325 by 195, and
# a crystal that fires at him. Over lava the cast is all he has: with the first,
# 5 of 60 casts hit in live109 (handoff 213). Any other card he may take comes
# first, an exchange with a score below zero too.
_LAST_BOONS = {
    "PoseidonAresProjectileTrait",  # Curse of Drowning
    "SelfLaserTrait",  # Cold Embrace
    # Halves the speed of enemy shots. His dodges are timed for the full speed, and
    # the rows of drawn shots are off with it (`shot_view.SLOWING_TRAITS`): live128,
    # 107 HP an Asphodel room in six with it, 53 in 155 without (handoff 330).
    "SlowProjectileTrait",
}
# Each of these four menus has one ordinary Legendary. The drawn Duo frame
# distinguishes the regular Legendary from a Duo with the same rarity label.
_GOD_LEGENDARY_BANDS = {
    "AthenaUpgrade": 92,  # Divine Protection
    "ArtemisUpgrade": 72,  # Fully Loaded
    "ZeusUpgrade": 72,  # Splitting Bolt
    "PoseidonUpgrade": 5,  # Huge Catch
}
_CHAOS_BLESSING_BANDS = {
    "ChaosBlessingExtraChanceTrait": 92,
    "ChaosBlessingMeleeTrait": 80,
    "ChaosBlessingMaxHealthTrait": 75,
    "ChaosBlessingAmmoTrait": 65,
    "ChaosBlessingRangedTrait": 56,
    "ChaosBlessingBoonRarityTrait": 42,
}
_CHAOS_CURSES = {
    "ChaosCursePrimaryAttackTrait", "ChaosCurseSecondaryAttackTrait", "ChaosCurseCastAttackTrait",
    "ChaosCurseHealthTrait", "ChaosCurseTrapDamageTrait", "ChaosCurseMoveSpeedTrait",
    "ChaosCurseDashRangeTrait", "ChaosCurseDamageTrait", "ChaosCurseSpawnTrait",
    "ChaosCurseHiddenRoomReward",
}
_HAMMER_BANDS = {
    "SwordThrustWaveTrait": 100,           # Piercing Wave
    "SwordHealthBufferDamageTrait": 90,   # Breaching Slash
    "SwordTwoComboTrait": 80,             # Flurry Slash
    "SwordDoubleDashAttackTrait": 70,     # Double Edge
    "SwordBackstabTrait": 60,             # Shadow Slash
    "SwordGoldDamageTrait": 40,           # Hoarding Slash, a passive fallback
    # The game only offers the held weapon's hammers, so the Rail's share the
    # table. He holds the trigger from 350 to 600 off and throws every bomb he
    # has (handoff 295; numbers from TraitData.lua). Left out: Spread Fire
    # (short reach), Delta Chamber (bursts, no reload) and Hazard Bomb.
    "GunMinigunTrait": 100,               # Flurry Fire: 0.6 of the wait between rounds, 6 rounds more
    "GunGrenadeClusterTrait": 90,         # Cluster Bomb: five bombs at 70%
    "GunHeavyBulletTrait": 80,            # Explosive Fire: each round hits an area, and slows
    "GunArmorPenerationTrait": 75,        # Piercing Fire: through foes and shields, +50% to armour
    "GunSlowGrenade": 70,                 # Targeting System: foes hit take +30%
    "GunExplodingSecondaryTrait": 65,     # Rocket Bomb: 80 for 60, but in a straight line
    "GunChainShotTrait": 60,              # Ricochet Fire: on to one more foe
    "GunHomingBulletTrait": 50,           # Seeking Fire: +10%, but rounds at 0.3 of the speed
    "GunGrenadeFastTrait": 45,            # Triple Bomb: three before the wait, but he throws one a wait
}
_RAIL = "GunWeapon"
# With the Rail the special is a good part of his damage: above every cast,
# level with the weakest Calls (Demeter's, Dionysus').
_RAIL_SPECIAL_BAND = 57
_POM_SLOT_BANDS = {"Melee": 80, "Secondary": 42, "Ranged": 34, "Shout": 32, "Rush": 30}
# Below every cast boon and Pom, and below cards the tables do not name (25).
_UNUSED_SLOT_BAND = 20
# These only charge or follow the Call, so they count once he has one. Never
# above a cast boon; a gauge that fills by itself or starts part full comes first.
_CALL_PASSIVES = {
    "RegeneratingCappedSuperTrait": 55, "RegeneratingSuperTrait": 55, "PreloadSuperGenerationTrait": 54, "SuperGenerationTrait": 53,
    "PoseidonShoutDurationTrait": 52, "OnWrathDamageBuffTrait": 49,
    "DefensiveSuperGenerationTrait": 47, "HermesShoutDodge": 44,
    "CriticalSuperGenerationTrait": 43,
}
# Any attack boon is ranked above these while the attack has none.
_BEST_DASH_BAND = max(band for name, band in _BOON_BANDS.items()
                      if _CORE_SLOTS.get(name) == "Rush" and name != _DIVINE_DASH)


def _tray_by_name(tray) -> dict:
    return {trait["name"]: trait for trait in (tray or ()) if trait.get("name")}


def _slot(name: str, traits: dict) -> str | None:
    return traits.get(name, {}).get("slot") or _CORE_SLOTS.get(name)


def _duo_enabled(name: str, traits: dict) -> bool:
    return all(not group.isdisjoint(traits) for group in _DUO_REQUIREMENTS[name])


def _trait_band(name: str, traits: dict, hero: dict, biome: str | None) -> int:
    if name in _DUO_BANDS:
        return _DUO_BANDS[name] if _duo_enabled(name, traits) else 25
    if name in _REVIVE_BOONS:
        # These cards require at least one maximum pip. The current HUD
        # export only counts filled pips, so zero proves a slot is empty.
        return 96 if hero.get("lastStands") == 0 else 40
    if name == "DoorHealTrait":  # After Party
        hp = _hp_fraction(hero)
        return 77 if hp is not None and hp < 0.50 else 65
    if name == "FountainDamageBonusTrait":  # Strong Drink
        return 25 if biome == "Styx" else 60
    if name in _CALL_PASSIVES:
        return _CALL_PASSIVES[name]
    if hero.get("weapon") == _RAIL and _slot(name, traits) == "Secondary":
        return max(_BOON_BANDS.get(name, 25), _RAIL_SPECIAL_BAND)
    return _BOON_BANDS.get(name, 25)


def _unused(name: str, traits: dict, use_special: bool) -> bool:
    """Whether this boon needs a button the policy never presses, or a Call he does not have."""
    return (_slot(name, traits) == "Secondary" and not use_special
            or name in _CALL_PASSIVES and traits.keys().isdisjoint(_CALL_BANDS)
            or name == "PoseidonShoutDurationTrait" and "PoseidonShoutTrait" not in traits)


def _boon_band(card: dict, subject: str | None, traits: dict, hero: dict, biome: str | None,
               use_special: bool = False, first_attack_band: int = 0) -> int | None:
    name = card.get("name")
    if subject == "WeaponUpgrade":
        # Leave Cursed Slash and hold-dependent hammers on the menu.
        return _HAMMER_BANDS.get(name)
    if subject == "StackUpgrade":
        if name == _DIVINE_DASH:
            return None
        return (_UNUSED_SLOT_BAND if _unused(name, traits, use_special)
                else _POM_SLOT_BANDS.get(_slot(name, traits), 25))
    if subject == "TrialUpgrade":
        if name in _CHAOS_CURSES:
            return None
        return _CHAOS_BLESSING_BANDS.get(card.get("blessing"), 25)
    if card.get("rarity") == "Legendary" and card.get("duo") is False and subject in _GOD_LEGENDARY_BANDS:
        return _GOD_LEGENDARY_BANDS[subject]

    exchange = card.get("replaces") or {}
    old = exchange.get("name")
    if old == _DIVINE_DASH:
        return None
    after = {trait: row for trait, row in traits.items() if trait != old}
    band = _trait_band(name, after, hero, biome)
    slot = _slot(name, traits)
    if _unused(name, after, use_special):
        band = min(band, _UNUSED_SLOT_BAND)
    elif slot == "Melee":
        band = max(band, first_attack_band)
    if exchange:
        after[name] = card
        if any(duo in traits and _duo_enabled(duo, traits) and not _duo_enabled(duo, after)
               for duo in _DUO_REQUIREMENTS):
            return None
        old_band = _trait_band(old, traits, hero, biome)
        if _unused(old, traits, use_special):
            old_band = min(old_band, _UNUSED_SLOT_BAND)
        return band - old_band - 2 * RARITY_RANK.get(exchange.get("rarity"), 0) - 12
    if slot and any(_slot(owned, traits) == slot for owned in traits):
        # Old observations omit replacements. Score an occupied-slot card
        # conservatively without guessing which boon the card would remove.
        if _DIVINE_DASH in traits and slot == "Rush":
            return None
        return min(band, 25)
    return band


def boon_decision(menu: dict | None, tray=None, *, hero: dict | None = None,
                  biome: str | None = None,
                  use_special: bool = False) -> tuple[dict | None, int | None, dict | None]:
    """Return the chosen card, its band and the same menu's rarity-first pick."""
    menu = menu or {}
    subject = menu.get("subject")
    options = [card for card in menu.get("options") or () if not card.get("locked")]
    traits = _tray_by_name(tray)
    # With the Rail he throws its special whatever the sword's setting is.
    rail = (hero or {}).get("weapon") == _RAIL
    use_special = use_special or rail
    # A hidden tray (None) does not show that the slot is empty, and an
    # exchange on the menu shows an owned boon that the tray may lack.
    owned = [*traits, *((card.get("replaces") or {}).get("name") for card in options)]
    attack_empty = tray is not None and all(_slot(name, traits) != "Melee" for name in owned)
    competing_call = max((_CALL_BANDS.get(card.get("name"), 0) for card in options), default=0)
    first_attack_band = max(_BEST_DASH_BAND, competing_call, _RAIL_SPECIAL_BAND * rail) + 1 if attack_empty else 0

    def rarity_key(card):
        return RARITY_RANK.get(card.get("rarity"), 0), -card.get("index", 0)

    def rank_key(candidate):
        band, card = candidate
        rarity, order = rarity_key(card)
        return card.get("name") not in _LAST_BOONS, band, 0 if subject == "StackUpgrade" else rarity, order

    baseline = max(options, key=rarity_key, default=None)
    ranked = [(_boon_band(card, subject, traits, hero or {}, biome, use_special, first_attack_band), card)
              for card in options]
    best = max((candidate for candidate in ranked if candidate[0] is not None),
               key=rank_key, default=None)
    if best is None:
        return None, None, baseline
    band, card = best
    return card, band, baseline


def should_reroll_boon(menu: dict, hero: dict, *, biome: str | None,
                     use_special: bool = False) -> bool:
    """Spend one die on a weak god offer. Save it for another menu if the price rises."""
    button = menu.get("reroll") or {}
    if (menu.get("subject") not in _GOD_BOON_MENUS or button.get("cost") != 1
            or button.get("usable") is not True or button.get("x") is None or button.get("y") is None):
        return False
    options = [card for card in menu.get("options") or () if not card.get("locked")]
    if not options:
        return False
    for card in options:
        name = card.get("name")
        if name == _DIVINE_DASH:
            return False
        if (card.get("duo") or card.get("rarity") == "Legendary") and name not in _LAST_BOONS and not (
                menu["subject"] == "PoseidonUpgrade" and name == "FishingTrait"):
            return False
    traits = _tray_by_name(hero.get("traits"))
    owned = [*traits, *((card.get("replaces") or {}).get("name") for card in options)]
    # An exchange can reveal an occupied slot when the tray is hidden.
    occupied = {_slot(name, traits) for name in owned}
    if "Melee" not in occupied and any(_slot(card.get("name"), traits) == "Melee" for card in options):
        return False
    if "Rush" not in occupied and any(card.get("name") == "AphroditeRushTrait" for card in options):
        return False
    _, band, _ = boon_decision(menu, hero.get("traits"), hero=hero, biome=biome, use_special=use_special)
    return band is None or band < 40


# Least harmful first, for a menu whose every card the rules refuse (a boon
# menu cannot be closed without a pick; review 2026-11-28, from TraitData.lua).
_FORCED_HAMMERS = (
    "SwordSecondaryAreaDamageTrait", "SwordSecondaryDoubleAttackTrait", "SwordBlinkTrait",
    "SwordCriticalTrait", "SwordHeavySecondStrikeTrait",
    "SwordCursedLifeStealTrait",  # Cursed Slash: -60% max HP, last
    # The Rail's, never on a menu with the sword's.
    "GunInfiniteAmmoTrait", "GunShotgunTrait",
    "GunGrenadeDropTrait",  # Hazard Bomb: four times the damage, to himself too
)
_FORCED_CURSES = (
    "ChaosCurseHiddenRoomReward", "ChaosCurseCastAttackTrait", "ChaosCurseSecondaryAttackTrait",
    "ChaosCurseSpawnTrait", "ChaosCurseDashRangeTrait", "ChaosCurseMoveSpeedTrait",
    "ChaosCurseHealthTrait", "ChaosCurseDamageTrait", "ChaosCurseTrapDamageTrait",
    "ChaosCursePrimaryAttackTrait",  # self-damage on every swing, last
)


def forced_choice(menu: dict | None, tray=None) -> dict | None:
    """The least harmful card of a menu the rules refuse entirely: refused
    hammers and Chaos curses by a fixed harm order, god boons that keep
    Divine Dash and enabled duos first, then rarity (review: rarity alone took
    Cursed Slash over a harmless hammer, and an Epic self-damage curse)."""
    menu = menu or {}
    subject = menu.get("subject")
    options = [card for card in menu.get("options") or () if not card.get("locked")]
    if not options:
        return None
    traits = _tray_by_name(tray)

    def harm(card):
        name = card.get("name")
        if subject == "WeaponUpgrade":
            return _FORCED_HAMMERS.index(name) if name in _FORCED_HAMMERS else len(_FORCED_HAMMERS)
        if subject == "TrialUpgrade":
            return _FORCED_CURSES.index(name) if name in _FORCED_CURSES else len(_FORCED_CURSES)
        old = (card.get("replaces") or {}).get("name")
        if old is None:
            return 0
        after = {trait: row for trait, row in traits.items() if trait != old}
        after[name] = card
        breaks_duo = any(duo in traits and _duo_enabled(duo, traits) and not _duo_enabled(duo, after)
                         for duo in _DUO_REQUIREMENTS)
        return 2 * (old == _DIVINE_DASH) + breaks_duo

    return min(options, key=lambda card: (harm(card), -RARITY_RANK.get(card.get("rarity"), 0),
                                          card.get("index", 0)))


def choose_boon_option(menu: dict | None, tray=None, *, hero: dict | None = None,
                       biome: str | None = None, use_special: bool = False) -> dict | None:
    """Pick a drawn card by its exact trait band, then rarity and card order."""
    return boon_decision(menu, tray, hero=hero, biome=biome, use_special=use_special)[0]
