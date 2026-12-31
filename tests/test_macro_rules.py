from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.macro import choose_boon_option, choose_door, ui_to_window, world_dir_to_movement
from agent.macro import driver
from agent.macro.driver import Macro, blocking_pot
from agent.macro.rules import _BOON_BANDS, DOOR_PRIORITY, boon_decision, door_score, forced_choice

_GODS = ("Aphrodite", "Ares", "Artemis", "Athena", "Demeter", "Dionysus", "Poseidon", "Zeus")


@pytest.mark.parametrize("dx,dy,want", [
    (1, 0, "right"), (-1, 0, "left"), (0, -1, "up"), (0, 1, "down"),
    (1, -1, "up_right"), (-1, 1, "down_left"), (0, 0, None), (10, -3, "right")])
def test_world_dir_to_movement(dx, dy, want):
    assert world_dir_to_movement(dx, dy) == want


def test_ui_to_window_letterbox():
    u, v = ui_to_window(960, 540, 1512, 982)
    assert u == pytest.approx(0.5) and v == pytest.approx(0.5)
    u, v = ui_to_window(0, 0, 1512, 982)
    assert u == pytest.approx(0) and v == pytest.approx(65.75 / 982)


def test_choose_door_prefers_reward_then_distance():
    obs = {"hero": {"x": 0, "y": 0}, "doors": [
        {"id": 1, "x": 10, "y": 0, "lit": True, "reward": "RoomRewardMoneyDrop"},
        {"id": 2, "x": 500, "y": 0, "lit": True, "reward": "Boon"},
        {"id": 3, "x": 5, "y": 0, "lit": False, "reward": None},
        {"id": 4, "x": 100, "y": 0, "lit": True, "reward": "Boon"}]}
    assert choose_door(obs)["id"] == 4
    assert choose_door({"doors": []}) is None


def test_choose_boon_band_first_then_rarity_and_log_baseline():
    menu = {"options": [
        {"index": 1, "name": "ZeusWeaponTrait", "rarity": "Common"},
        {"index": 2, "name": "ZeusShoutTrait", "rarity": "Rare"},
        {"index": 3, "name": "AphroditeWeaponTrait", "rarity": "Rare"}]}
    picked, band, baseline = boon_decision(menu)
    assert picked is menu["options"][2] and band == 80 and baseline is menu["options"][1]


def test_driver_picks_divine_dash_ahead_of_heroic_cast():
    macro = Macro(Mock(), Mock(), None)
    options = [
        {"index": 1, "name": "ZeusRangedTrait", "rarity": "Heroic", "x": 940, "y": 250},
        {"index": 2, "name": "AthenaRushTrait", "rarity": "Common", "x": 940, "y": 450},
    ]
    macro.bridge.policy_obs.return_value = {"hero": {"traits": []}, "boonMenu": {"options": options}}
    macro.click_ui = Mock()
    picked = macro.pick_boon()
    macro.click_ui.assert_called_once_with(940, 450)
    assert picked["band"] == 100 and picked["rarity_first"] == options[0]


def test_exact_trait_matching_does_not_treat_zeus_revenge_as_attack():
    revenge = {"index": 1, "name": "RetaliateWeaponTrait", "rarity": "Heroic"}
    cast = {"index": 2, "name": "ZeusRangedTrait", "rarity": "Common"}
    assert choose_boon_option({"options": [revenge, cast]}) is cast


def test_boons_score_exchanges_and_missing_exchange_field_conservatively():
    exchange = {"name": "AphroditeWeaponTrait", "rarity": "Heroic",
                "replaces": {"name": "PoseidonWeaponTrait", "rarity": "Epic"}}
    cast = {"name": "ZeusRangedTrait"}
    tray = [{"name": "PoseidonWeaponTrait", "slot": "Melee"}]
    assert choose_boon_option({"options": [exchange, cast]}, tray) is cast
    assert boon_decision({"options": [exchange]}, tray)[:2] == (exchange, 80 - 72 - 4 - 12)
    del exchange["replaces"]
    assert choose_boon_option({"options": [exchange, cast]}, tray) is cast
    assert choose_boon_option({"options": [exchange, cast]}, []) is exchange


def test_boons_evaluate_ares_after_the_exchange_and_preserve_a_working_duo():
    ares = {"name": "AresWeaponTrait"}
    artemis = {"name": "ArtemisWeaponTrait"}
    assert boon_decision({"options": [ares]}, [])[1] == boon_decision({"options": [artemis]}, [])[1] == 75
    assert choose_boon_option({"options": [ares, artemis]}, [{"name": "AthenaSecondaryTrait"}]) is ares  # Merciful End

    ares["replaces"] = {"name": "AthenaWeaponTrait"}
    tray = [{"name": "AthenaWeaponTrait"}]
    assert boon_decision({"options": [ares]}, tray)[1] == 75 - 75 - 12
    assert choose_boon_option({"options": [ares]},
                              tray + [{"name": "TriggerCurseTrait"}, {"name": "AresSecondaryTrait"}]) is None
    assert choose_boon_option({"options": [{"name": "ZeusRushTrait", "replaces": {"name": "AthenaRushTrait"}}]}) is None


def test_athena_refill_prioritised_when_no_filled_pips_are_visible():
    refill = {"name": "LastStandDurationDrop"}
    menu = {"options": [{"name": "AthenaWeaponTrait"}, refill]}
    assert choose_boon_option(menu, hero={"lastStands": 0}) is refill
    assert choose_boon_option(menu, hero={}) is menu["options"][0]


@pytest.mark.parametrize("subject, duo, tray", [
    ("AresUpgrade", "PoseidonAresProjectileTrait", ["PoseidonRangedTrait", "AresRushTrait"]),
    ("DemeterUpgrade", "SelfLaserTrait", ["DemeterRangedTrait", "AresRushTrait"]),
    ("DionysusUpgrade", "SlowProjectileTrait", ["DionysusWeaponTrait", "AthenaRushTrait"]),
])
def test_no_duo_takes_the_ranged_cast_away(subject, duo, tray):
    god = subject.removesuffix("Upgrade")
    tray = [{"name": name} for name in (*tray, "ZeusWeaponTrait")]
    duo = {"name": duo, "rarity": "Legendary", "duo": True, "index": 3}

    def pick(*cards):
        return boon_decision({"options": [duo, *cards], "subject": subject}, tray)[:2]

    # The menu of live109 at A_PreBoss01 had a Call, which he never presses.
    call = {"name": f"{god}ShoutTrait", "rarity": "Epic", "duo": False, "index": 2}
    assert pick(call)[0] is call
    exchange = {"name": f"{god}WeaponTrait", "rarity": "Epic", "duo": False, "index": 1,
                "replaces": {"name": "ZeusWeaponTrait", "rarity": "Rare"}}
    card, band = pick(exchange)
    assert card is exchange and band < 0
    # A menu needs a pick: alone, or beside a card he must refuse.
    refused = {"name": f"{god}RushTrait", "rarity": "Epic", "index": 1, "replaces": {"name": "AthenaRushTrait"}}
    assert pick()[0] is duo and pick(refused)[0] is duo


def test_legendary_band_requires_a_drawn_non_duo_frame():
    legendary = {"name": "unmapped", "rarity": "Legendary", "duo": False}
    attack = {"name": "AthenaWeaponTrait", "rarity": "Common"}
    menu = {"subject": "AthenaUpgrade", "options": [legendary, attack]}
    assert boon_decision(menu)[:2] == (legendary, 92)
    legendary["duo"] = True
    assert choose_boon_option(menu) is attack
    del legendary["duo"]
    assert choose_boon_option(menu) is attack


def test_pom_prioritises_attack_and_refuses_divine_dash():
    dash = {"name": "AthenaRushTrait", "rarity": "Heroic"}
    special = {"name": "ArtemisSecondaryTrait", "rarity": "Rare"}
    attack = {"name": "ZeusWeaponTrait", "rarity": "Common"}
    assert choose_boon_option({"subject": "StackUpgrade", "options": [dash, special, attack]}) is attack
    assert choose_boon_option({"subject": "StackUpgrade", "options": [dash, special]}) is special
    assert choose_boon_option({"subject": "StackUpgrade", "options": [dash]}) is None


@pytest.mark.parametrize("name", [
    "ChaosCursePrimaryAttackTrait", "ChaosCurseSecondaryAttackTrait", "ChaosCurseCastAttackTrait",
    "ChaosCurseHealthTrait", "ChaosCurseTrapDamageTrait", "ChaosCurseMoveSpeedTrait",
    "ChaosCurseDashRangeTrait", "ChaosCurseDamageTrait", "ChaosCurseSpawnTrait", "ChaosCurseHiddenRoomReward",
])
def test_chaos_curse_refusal_only_applies_to_chaos_menus(name):
    curse = {"name": name, "rarity": "Legendary"}
    safe = {"name": "ChaosCurseNoMoneyTrait", "rarity": "Common"}
    menu = {"options": [curse, safe]}
    assert choose_boon_option(menu) is curse
    assert choose_boon_option(dict(menu, subject="TrialUpgrade")) is safe
    assert choose_boon_option({"subject": "TrialUpgrade", "options": [curse]}) is None


def test_chaos_uses_blessing_when_drawn_and_rarity_on_older_frames():
    defiance = {"name": "ChaosCurseNoMoneyTrait", "blessing": "ChaosBlessingExtraChanceTrait", "rarity": "Common"}
    other = {"name": "ChaosCurseDeathWeaponTrait", "rarity": "Epic"}
    menu = {"subject": "TrialUpgrade", "options": [other, defiance]}
    assert choose_boon_option(menu) is defiance
    del defiance["blessing"]
    assert choose_boon_option(menu) is other


def test_hammer_order_and_refusals():
    order = [
        "SwordThrustWaveTrait", "SwordHealthBufferDamageTrait", "SwordTwoComboTrait",
        "SwordDoubleDashAttackTrait", "SwordBackstabTrait", "SwordGoldDamageTrait",
    ]
    refused = [
        "SwordCursedLifeStealTrait", "SwordHeavySecondStrikeTrait", "SwordCriticalTrait",
        "SwordSecondaryDoubleAttackTrait", "SwordSecondaryAreaDamageTrait", "SwordBlinkTrait",
    ]
    menu = {"subject": "WeaponUpgrade",
            "options": [{"name": name, "rarity": "Rare"} for name in refused + list(reversed(order))]}
    for name in order:
        picked = choose_boon_option(menu)
        assert picked["name"] == name
        menu["options"].remove(picked)
    assert choose_boon_option(menu) is None


def test_locked_boon_cards_skipped():
    menu = {"options": [{"index": 1, "name": "A", "rarity": "Epic", "locked": True},
                        {"index": 2, "name": "B", "rarity": "Common"}]}
    assert choose_boon_option(menu)["index"] == 2


def test_detour_points_flank_the_straight_line():
    from agent.macro.rules import detour_points
    points = detour_points(0, 0, 100, 0)
    assert points[0] == (50, 350) and points[1] == (50, -350)
    assert [abs(y) for _, y in points] == [350, 350, 700, 700]
    assert detour_points(5, 5, 5, 5) == []


@pytest.mark.parametrize("resource", ["RoomRewardMetaPointDrop", "GemDrop", "LockKeyDrop", "GiftDrop"])
def test_progress_door_variants_match_base_and_outrank_biome_exit(resource):
    obs = {"hero": {"hp": 20, "maxHp": 50, "money": 45}}
    assert door_score({"reward": resource + "RunProgress"}, obs) == door_score({"reward": resource}, obs)
    assert door_score({"reward": resource}, obs) > door_score({"reward": "BiomeExit"}, obs)


@pytest.mark.parametrize("biome, hp, expected", [
    ("Asphodel", 100, 2), ("Asphodel", 40, 2), ("Tartarus", 100, 1), ("Tartarus", 40, 2)])
def test_marked_miniboss_door_loses_to_a_plain_one_when_the_hero_cannot_afford_it(biome, hp, expected):
    obs = {"room": {"biome": biome}, "hero": {"x": 0, "y": 0, "hp": hp, "maxHp": 100}, "doors": [
        {"id": 1, "x": 10, "y": 0, "lit": True, "reward": "Boon", "mark": "RoomElitePreview2"},
        {"id": 2, "x": 900, "y": 0, "lit": True, "reward": "Boon"}]}
    assert choose_door(obs)["id"] == expected
    # Another mark (here a boss room) is not a reason to avoid the door.
    obs["doors"][0]["mark"] = "RoomElitePreview4"
    assert choose_door(obs)["id"] == 1
    # With no other exit the marked door is still taken.
    obs["doors"] = [dict(obs["doors"][0], mark="RoomElitePreview2")]
    assert choose_door(obs)["id"] == 1


def test_door_scores_cover_reward_store_and_adjust_to_hp_and_money():
    food = {"reward": "RoomRewardHealDrop"}
    heart = {"reward": "RoomRewardMaxHealthDrop"}
    shop = {"reward": "Shop"}
    gold = {"reward": "RoomRewardMoneyDrop"}
    full = {"hero": {"hp": 50, "maxHp": 50, "money": 30}}
    low = {"hero": {"hp": 30, "maxHp": 100, "money": 150}}
    assert door_score(food, full) < door_score(heart, full)
    assert door_score(food, low) > door_score(heart, low)
    # Only a hurt hero who can pay rates a shop above its base score.
    assert door_score(shop, low) > door_score(shop, full) == DOOR_PRIORITY["Shop"]
    assert door_score(gold, full) > door_score(gold, {})
    for reward in ("Boon", "Devotion", "HermesUpgrade", "StackUpgrade", "WeaponUpgrade", "SuperGemDrop",
                   "SuperLockKeyDrop", "SuperGiftDrop", "Shop", "Story", "Hidden", "BiomeExit"):
        assert door_score({"reward": reward}, {}) > 0
    assert door_score({"reward": "TrialUpgrade"}, {}) == 0


@pytest.mark.parametrize("hp, max_hp, money, taken", [
    (21, 200, 486, "Shop"),     # live090, depth 18: passed the shop for Hermes
    (49, 175, 437, "Shop"),     # live093, depth 18: the same at 28%
    (90, 200, 200, "Shop"),     # 45% health needs 200 Obols
    (90, 200, 199, "Shop"),     # a meal is enough from 45% down (handoff 333)
    (90, 200, 49, "HermesUpgrade"),
    (60, 200, 50, "Shop"),      # 30% health needs the price of food
    (60, 200, 49, "HermesUpgrade"),
    (120, 200, 200, "Shop"),    # 60% in Asphodel with money for more than food (333)
    (120, 200, 199, "HermesUpgrade"),
    (121, 200, 486, "HermesUpgrade"),   # above 60% the boon still wins
    (200, 200, 900, "HermesUpgrade"),
    (21, 200, None, "HermesUpgrade"),   # no purse on the HUD, no promise
])
def test_a_hurt_hero_with_obols_takes_the_shop_door(hp, max_hp, money, taken):
    obs = {"hero": {"x": 0, "y": 0, "hp": hp, "maxHp": max_hp, "money": money, "lastStands": 2},
           "room": {"biome": "Asphodel"},
           "doors": [{"id": 1, "x": 100, "y": 0, "lit": True, "reward": "HermesUpgrade"},
                     {"id": 2, "x": 500, "y": 0, "lit": True, "reward": "Shop"}]}
    assert choose_door(obs)["reward"] == taken


@pytest.mark.parametrize("other, biome, stands, taken", [
    ("Story", "Tartarus", 2, "Story"),        # Sisyphus heals 40% for free
    ("Story", "Asphodel", 2, "Shop"),         # Eurydice does not heal
    ("Story", "Elysium", 2, "Story"),
    ("WeaponUpgrade", "Tartarus", 2, "WeaponUpgrade"),  # a first hammer
    ("RoomRewardMaxHealthDrop", "Tartarus", 2, "Shop"),
    ("RoomRewardMaxHealthDrop", "Tartarus", 0, "RoomRewardMaxHealthDrop"),
])
def test_what_a_badly_hurt_hero_still_takes_over_the_shop(other, biome, stands, taken):
    obs = {"hero": {"x": 0, "y": 0, "hp": 42, "maxHp": 175, "money": 247, "lastStands": stands, "traits": []},
           "room": {"biome": biome},
           "doors": [{"id": 1, "x": 500, "y": 0, "lit": True, "reward": other},
                     {"id": 2, "x": 100, "y": 0, "lit": True, "reward": "Shop"}]}
    assert choose_door(obs)["reward"] == taken


@pytest.mark.parametrize("hp, money, biome, other, taken", [
    (100, 250, "Elysium", {"reward": "StackUpgrade"}, "Shop"),
    (100, 250, "Tartarus", {"reward": "StackUpgrade"}, "StackUpgrade"),  # its fights cost 10 HP
    (100, 250, "Styx", {"reward": "StackUpgrade"}, "StackUpgrade"),
    (100, 250, "Elysium", {"reward": "Boon", "god": "ZeusUpgrade"}, "Boon"),  # nothing on the attack yet
    (90, 60, "Elysium", {"reward": "Boon", "god": "ZeusUpgrade"}, "Shop"),
    (90, 60, "Tartarus", {"reward": "RoomRewardMaxHealthDrop"}, "RoomRewardMaxHealthDrop"),
])
def test_the_gaps_of_the_shop_rule(hp, money, biome, other, taken):
    # Handoff 333: 27 doors to a shop left for a fight between 30% and 60% health.
    # A Pom is worth taking only with a boon on the attack.
    traits = [{"name": "ZeusWeaponTrait" if other["reward"] == "StackUpgrade" else "FastClearDodgeBonusTrait"}]
    obs = {"hero": {"x": 0, "y": 0, "hp": hp, "maxHp": 200, "money": money, "lastStands": 2, "traits": traits},
           "room": {"biome": biome},
           "doors": [{"id": 1, "x": 100, "y": 0, "lit": True, **other},
                     {"id": 2, "x": 500, "y": 0, "lit": True, "reward": "Shop"}]}
    assert choose_door(obs)["reward"] == taken

@pytest.mark.parametrize("depth, other, taken", [
    (29, {"reward": "RoomRewardMaxHealthDrop"}, "Shop"),  # live115: a fight for the Heart
    (34, {"reward": "RoomRewardMaxHealthDrop"}, "RoomRewardMaxHealthDrop"),  # quiet either way
    (34, {"reward": "StackUpgrade"}, "Shop"), (34, {"reward": "HermesUpgrade"}, "HermesUpgrade"),
])
def test_before_a_boss_a_shop_saves_no_fight(depth, other, taken):
    obs = {"hero": {"x": 0, "y": 0, "hp": 110, "maxHp": 200, "money": 283, "lastStands": 2,
                    "traits": [{"name": "ZeusWeaponTrait"}, {"name": "BonusDashTrait"}]},
           "room": {"biome": "Elysium", "depth": depth},
           "doors": [{"id": 1, "x": 100, "y": 0, "lit": True, **other},
                     {"id": 2, "x": 500, "y": 0, "lit": True, "reward": "Shop"}]}
    assert choose_door(obs)["reward"] == taken


POT = {"id": 1, "name": "BreakableAsphodel", "x": 100, "y": 35}


def test_blocking_pot_requires_named_obstacle_inside_route_and_reach():
    obs = {"breakables": [POT, dict(POT, x=70, y=80), dict(POT, x=175, y=0)]}
    assert blocking_pot(obs, 0, 0, 500, 0) is POT
    assert blocking_pot(obs, 0, 0, 50, 0) is None
    assert blocking_pot({"breakables": [{"x": 100, "y": 0}]}, 0, 0, 500, 0) is None
    assert blocking_pot({}, 0, 0, 500, 0) is None


@pytest.mark.parametrize("name, hit", [
    ("AsphodelTerrainRock01", True), ("AsphodelTerrainRock02", True), ("AsphodelTerrainRock03", True),
    ("AsphodelSkull", True), ("AsphodelTerrainRock04", False), ("AsphodelTerrainRock06", False), ("TartarusRubble05", False),
    ("TartarusRubble01", False), ("TartarusGhost01", False), ("AsphodelLavaJelly", False), ("LavaSplash", False),
])
def test_rocks_that_block_are_swung_at_and_scenery_he_walks_through_is_not(name, hit):
    # live104, B_Combat08: boxed in by four rocks at a magma pool for 240 s without a swing.
    rock = dict(POT, name=name)
    assert blocking_pot({"breakables": [rock]}, 0, 0, 500, 0) is (rock if hit else None)


def test_the_live104_rocks_are_swung_at_from_where_he_stood():
    rocks = [{"id": k, "name": name, "x": x, "y": y} for k, (name, x, y) in enumerate([
        ("AsphodelTerrainRock02", 4811.9, 6888.7), ("AsphodelTerrainRock02", 4851.8, 6917.7),
        ("AsphodelTerrainRock01", 4862.9, 6882.5), ("AsphodelTerrainRock01", 4836.6, 6852.0)])]
    target = 4862.0, 6712.0  # the next bend of the planned way out
    assert blocking_pot({"breakables": rocks}, 4849.6, 6899.0, *target) is rocks[0]
    assert blocking_pot({"breakables": rocks}, 4843.0, 6942.0, *target) is rocks[1]
    mine = {"id": 9, "name": "BlastCubeFusedRegenerating", "x": 4890.0, "y": 6850.0}
    assert blocking_pot({"breakables": [*rocks, mine]}, 4849.6, 6899.0, *target) is None


def test_walker_vetoes_fuses_in_arc_or_piercing_wave_path():
    pot = dict(POT, y=0)
    mine = {"id": 2, "name": "BloodMine", "x": 140, "y": -100, "fusing": True}
    obs = {"breakables": [pot, mine], "hero": {"traits": []}}
    assert blocking_pot(obs, 0, 0, 500, 0) is None
    mine.update(x=820, y=50)
    assert blocking_pot(obs, 0, 0, 500, 0) is pot
    obs["hero"]["traits"] = [{"name": "SwordThrustWaveTrait"}]
    assert blocking_pot(obs, 0, 0, 500, 0) is None
    mine["y"] = 500
    assert blocking_pot(obs, 0, 0, 500, 0) is pot


@pytest.mark.parametrize("rows,swings", [([POT], True), ([dict(POT, name="AsphodelTerrainRock01")], True), ([{"x": 100, "y": 35}], False)])
def test_stalled_walker_aims_at_pot_or_sidesteps_on_an_old_frame(monkeypatch, rows, swings):
    wall_time = [0.0]
    monkeypatch.setattr(driver, "time", SimpleNamespace(monotonic=lambda: wall_time[0],
                        sleep=lambda seconds: wall_time.__setitem__(0, wall_time[0] + seconds)))
    macro = Macro(Mock(), Mock(), SimpleNamespace(width=1920, height=1080))
    macro.bridge.policy_obs.return_value = {"hero": {"x": 0, "y": 0}, "breakables": rows}
    assert not macro.walk_to(500, 0, timeout=0.8)
    assert any(call.args[0].movement == "down" for call in macro.c.apply.call_args_list)
    if swings:
        macro.c.tap.assert_called_once_with("attack", hold_s=0.06)
        aims = [call.args[0].aim for call in macro.c.apply.call_args_list if call.args[0].aim]
        assert aims == [macro._aim_towards({}, 0, 0, POT["x"], POT["y"])]
    else:
        macro.c.tap.assert_not_called()


def test_fountain_used_once_on_a_stale_frame_and_again_in_another_room():
    macro = Macro(Mock(), Mock(), None)
    fountain = {"id": 1, "kind": "fountain", "ready": True, "usePrompt": True, "x": 0, "y": 0}
    obs = {"room": {"name": "A_Reprieve01", "depth": 7}, "interactables": [fountain]}
    macro.bridge.policy_obs.return_value = obs
    assert macro.use_interactable("fountain")
    assert not macro.use_interactable("fountain")
    macro.c.tap.assert_called_once_with("interact", hold_s=0.08)
    obs["room"]["name"] = "A_PostBoss01"
    fountain["ready"] = False
    assert not macro.use_interactable("fountain")
    fountain["ready"] = True
    assert macro.use_interactable("fountain")


def test_cure_pool_uses_fresh_poison_readiness_and_prompt_and_is_reusable():
    macro = Macro(Mock(), Mock(), None)
    pool = {"id": 1, "kind": "curePool", "ready": False, "usePrompt": False, "x": 0, "y": 0}
    obs = {"hero": {"poisoned": True}, "room": {"name": "D_Combat01"}, "interactables": [pool]}
    macro.bridge.policy_obs.return_value = obs
    assert not macro.use_interactable("curePool")
    pool["ready"] = True
    obs["hero"].pop("poisoned")
    assert not macro.use_interactable("curePool")
    obs["hero"]["poisoned"] = True

    def reach_but_lose_poison(*_args, **kwargs):
        pool["usePrompt"] = True
        obs["hero"]["poisoned"] = False
        return kwargs["until"]()

    macro.walk_to = Mock(side_effect=reach_but_lose_poison)
    assert not macro.use_interactable("curePool", approach=False)
    macro.walk_to.assert_not_called()
    assert not macro.use_interactable("curePool")
    macro.c.tap.assert_not_called()
    obs["hero"]["poisoned"] = True
    assert macro.use_interactable("curePool")
    pool["ready"] = False
    assert not macro.use_interactable("curePool")
    pool["ready"] = True
    assert macro.use_interactable("curePool")
    assert macro.c.tap.call_count == 2


def test_a_menu_of_refused_cards_still_gets_a_pick():
    # Live 2026-11-28 (eval-bc-v11b): a Pom offered only Divine Dash, the rules
    # refuse it, and the run stopped; a boon menu cannot be closed without a pick.
    macro = Macro(Mock(), Mock(), None)
    dash = {"index": 1, "name": "AthenaRushTrait", "rarity": "Common", "x": 955, "y": 370}
    macro.bridge.policy_obs.return_value = {"hero": {"traits": []},
                                            "boonMenu": {"subject": "StackUpgrade", "options": [dash]}}
    macro.click_ui = Mock()
    picked = macro.pick_boon()
    macro.click_ui.assert_called_once_with(955, 370)
    assert picked["forced"] and picked["band"] is None
    attack = {"index": 2, "name": "ZeusWeaponTrait", "rarity": "Common", "x": 955, "y": 590}
    macro.bridge.policy_obs.return_value["boonMenu"]["options"] = [dash, attack]
    assert macro.pick_boon()["forced"] is False  # the rules still choose when they can
    macro.click_ui.assert_called_with(955, 590)


def test_forced_hammer_takes_the_least_harmful_refused_card():
    # Review (Antigravity): rarity-first took Cursed Slash (-60% max HP).
    cards = [{"index": i, "name": n, "rarity": "Common"} for i, n in
             enumerate(("SwordCursedLifeStealTrait", "SwordHeavySecondStrikeTrait", "SwordBlinkTrait"), 1)]
    assert choose_boon_option({"subject": "WeaponUpgrade", "options": cards}) is None
    assert forced_choice({"subject": "WeaponUpgrade", "options": cards})["name"] == "SwordBlinkTrait"


def test_forced_chaos_takes_the_mildest_curse_not_the_rarest_blessing():
    worst = {"index": 1, "name": "ChaosCursePrimaryAttackTrait", "rarity": "Epic"}
    mild = {"index": 2, "name": "ChaosCurseHiddenRoomReward", "rarity": "Common"}
    menu = {"subject": "TrialUpgrade", "options": [worst, mild]}
    assert choose_boon_option(menu) is None
    assert forced_choice(menu) is mild


def test_forced_exchange_keeps_divine_dash_when_it_can():
    keeps = {"index": 1, "name": "ZeusWeaponTrait", "rarity": "Common", "replaces": {"name": "ZeusWeaponTrait"}}
    swaps_dash = {"index": 2, "name": "ZeusRushTrait", "rarity": "Epic", "replaces": {"name": "AthenaRushTrait"}}
    assert forced_choice({"subject": "ZeusUpgrade", "options": [swaps_dash, keeps]},
                         [{"name": "AthenaRushTrait"}]) is keeps


def test_a_card_the_game_refuses_is_set_aside_for_that_menu(monkeypatch):
    # Live033: every click on the Double Edge hammer card was refused although
    # the card showed as unlocked; the loop picked it for 240 s. The second
    # pick of the same open menu takes the next card.
    from agent.macro.driver import Macro
    macro = Macro(None, None, None)
    menu = {"subject": "WeaponUpgrade", "options": [
        {"index": 1, "name": "SwordDoubleDashAttackTrait", "god": "WeaponUpgrade", "type": "Trait",
         "rarity": "Common", "x": 955, "y": 370, "locked": False, "duo": False},
        {"index": 2, "name": "SwordSecondaryAreaDamageTrait", "god": "WeaponUpgrade", "type": "Trait",
         "rarity": "Common", "x": 955, "y": 590, "locked": False, "duo": False}]}
    macro.obs = lambda: {"room": {"name": "RoomOpening", "depth": 1}, "boonMenu": menu, "hero": {}}
    clicks = []
    macro.click_ui = lambda x, y: clicks.append(y)
    first = macro.pick_boon()
    second = macro.pick_boon()
    assert first and second and first["name"] != second["name"]
    assert len(set(clicks)) == 2


def test_refused_cards_are_bounded_and_a_closed_menu_starts_clean():
    # Review of 19d3dd9: every card refused fell back to card 1 for ever,
    # and a later menu with the same cards inherited the refusal.
    from agent.macro.driver import Macro
    macro = Macro(None, None, None)
    menu = {"subject": "WeaponUpgrade", "options": [
        {"index": i + 1, "name": name, "god": "WeaponUpgrade", "type": "Trait", "rarity": "Common",
         "x": 955, "y": 370 + 220 * i, "locked": False, "duo": False}
        for i, name in enumerate(("SwordDoubleDashAttackTrait", "SwordSecondaryAreaDamageTrait"))]}
    macro.obs = lambda: {"room": {"name": "RoomOpening", "depth": 1}, "boonMenu": menu, "hero": {}}
    macro.click_ui = lambda x, y: None
    picks = [macro.pick_boon() for _ in range(6)]
    names = [p and p["name"] for p in picks]
    assert names[:4].count("SwordDoubleDashAttackTrait") == 2 and names[:4].count("SwordSecondaryAreaDamageTrait") == 2
    assert names[4] is None  # every card refused twice: give up cleanly
    macro.boon_menu_closed()
    first_again = macro.pick_boon()
    assert first_again is not None


@pytest.mark.parametrize("hp, story", [(67, 100), (68, 100), (75, 100), (82, 100), (83, 86)])
def test_tartarus_story_beats_a_boosted_boon_near_half_health(hp, story):
    # Handoff 045 widened Story's +14 in Tartarus from 45% or less to 55% or
    # less: at 50% Story scores 100 (it was 86) and beats an attack boon for
    # an empty Attack slot (68 + 20 = 88). Above 55% it is 86 again.
    obs = {"room": {"name": "A_Combat10", "depth": 6, "biome": "Tartarus"},
           "hero": {"x": 0, "y": 0, "hp": hp, "maxHp": 150, "lastStands": 1, "money": 50, "traits": []},
           "doors": [{"id": 1, "x": 100, "y": 0, "lit": True, "reward": "Boon", "god": "ZeusUpgrade"},
                     {"id": 2, "x": 900, "y": 0, "lit": True, "reward": "Story"}]}
    boon, story_door = obs["doors"]
    assert door_score(boon, obs) == 88
    assert door_score(story_door, obs) == story
    assert choose_door(obs)["reward"] == ("Story" if story > 88 else "Boon")


def _card(name, rarity="Common", **more):
    return {"name": name, "rarity": rarity, **more}


@pytest.mark.parametrize("god", _GODS)
@pytest.mark.parametrize("dash_god", [god for god in _GODS if god != "Athena"])
def test_any_first_attack_boon_beats_every_dash_but_divine_dash(god, dash_god):
    # Handoff 177 3.5: the first attack boon is where most of the damage comes from.
    attack, dash = _card(god + "WeaponTrait"), _card(dash_god + "RushTrait", "Heroic")
    divine = _card("AthenaRushTrait")
    assert choose_boon_option({"options": [dash, attack]}, []) is attack
    assert choose_boon_option({"options": [dash, attack, divine]}, []) is divine


def test_the_attack_floor_needs_an_attack_slot_seen_to_be_empty():
    attack, dash = _card("PoseidonWeaponTrait"), _card("PoseidonRushTrait")
    menu = {"options": [attack, dash]}
    assert boon_decision(menu, [])[:2] == (attack, 72)
    assert choose_boon_option(menu, [_card("ZeusWeaponTrait")]) is dash
    assert choose_boon_option(menu, [_card("Renamed", slot="Melee")]) is dash
    # An exchange on the menu shows an attack boon the tray lacks.
    swap = {"options": [{**attack, "replaces": _card("ZeusWeaponTrait")}, dash]}
    assert choose_boon_option(swap, []) is dash
    assert boon_decision({"options": swap["options"][:1]}, [])[1] == 72 - 80 - 12


def test_static_discharge_and_trippy_shot_are_worth_a_pick():
    # Unnamed until 319, they scored 25, below every cast, and a die was spent on them.
    jolt, trippy = _card("ZeusLightningDebuff"), _card("DionysusRangedTrait")
    assert choose_boon_option({"options": [_card("ZeusRangedTrait", "Epic"), jolt]}, []) is jolt
    assert choose_boon_option({"options": [_card("ZeusShoutTrait"), jolt]}, []) is jolt
    assert choose_boon_option({"options": [_card("ZeusWeaponTrait"), jolt]}, []) is not jolt
    assert choose_boon_option({"options": [_card("DionysusSecondaryTrait", "Epic"), trippy]}, []) is trippy
    assert choose_boon_option({"options": [_card("DionysusShoutTrait"), trippy]}, []) is not trippy


def test_ares_attack_is_worth_keeping_but_not_a_swap():
    ares, zeus = _card("AresWeaponTrait"), _card("ZeusWeaponTrait")
    assert boon_decision({"options": [ares]}, [])[1] == 75
    swap = {**zeus, "replaces": ares}
    dash = _card("DionysusRushTrait")
    assert choose_boon_option({"options": [swap, dash]}, [ares]) is dash


@pytest.mark.parametrize("god", _GODS)
def test_special_boons_rank_below_casts_only_while_the_special_is_unused(god):
    special, cast = _card(god + "SecondaryTrait", "Heroic"), _card(god + "RangedTrait")
    menu = {"options": [special, cast]}
    assert choose_boon_option(menu, []) is cast
    before = _BOON_BANDS.get(special["name"], 25)
    assert boon_decision({"options": [special]}, [], use_special=True)[1] == before
    if before == _BOON_BANDS.get(cast["name"], 25):
        assert choose_boon_option(menu, [], use_special=True) is special  # rarity, as before


def test_an_exchange_of_unused_boons_scores_both_as_unused():
    swap = _card("AthenaSecondaryTrait", replaces=_card("ArtemisSecondaryTrait"))
    menu, tray = {"options": [swap]}, [_card("ArtemisSecondaryTrait")]
    assert boon_decision(menu, tray)[1] == 20 - 20 - 12
    assert boon_decision(menu, tray, use_special=True)[1] == 42 - 42 - 12


@pytest.mark.parametrize("god", _GODS)
def test_call_boons_rank_from_the_casts_up_to_a_first_attack_boon(god):
    call = _card(god + "ShoutTrait", "Heroic")
    for other in _GODS:
        assert choose_boon_option({"options": [call, _card(other + "RangedTrait")]}, []) is call
        attack = _card(other + "WeaponTrait")
        assert choose_boon_option({"options": [call, attack]}, []) is attack
    divine = _card("AthenaRushTrait")
    assert choose_boon_option({"options": [call, divine]}, [_card("ZeusWeaponTrait")]) is divine


def test_calls_are_ordered_by_their_worth_against_a_boss():
    order = ["Athena", "Aphrodite", "Ares", "Artemis", "Zeus", "Poseidon", "Demeter", "Dionysus"]
    bands = [boon_decision({"options": [_card(god + "ShoutTrait")]}, [])[1] for god in order]
    assert bands == sorted(bands, reverse=True) and len(set(bands)) == len(order) == len(_GODS)


def test_a_second_call_follows_the_rule_for_exchanges():
    owned = _card("DionysusShoutTrait")
    swap = _card("AphroditeShoutTrait", replaces=owned)
    assert boon_decision({"options": [swap]}, [owned])[1] == 62 - 56 - 12
    assert boon_decision({"options": [_card("AphroditeShoutTrait")]}, [owned])[1] == 25  # the old one is not shown


@pytest.mark.parametrize("name", ["DefensiveSuperGenerationTrait", "SuperGenerationTrait",
                                  "PreloadSuperGenerationTrait", "CriticalSuperGenerationTrait",
                                  "OnWrathDamageBuffTrait", "RegeneratingSuperTrait", "HermesShoutDodge",
                                  "RegeneratingCappedSuperTrait"])
def test_passives_for_the_call_count_only_with_one(name):
    passive, other, call = _card(name, "Epic"), _card("CritBonusTrait"), _card("ZeusShoutTrait")
    assert choose_boon_option({"options": [passive, other]}, [], use_special=True) is other
    assert boon_decision({"options": [passive]}, [])[1] == 20
    assert choose_boon_option({"subject": "StackUpgrade", "options": [passive, other]}, []) is other
    assert choose_boon_option({"options": [passive, other]}, [call]) is passive
    assert choose_boon_option({"options": [passive, _card("ZeusRangedTrait")]}, [call])["name"] == "ZeusRangedTrait"


def test_the_longer_surge_counts_only_with_poseidons_call():
    longer = _card("PoseidonShoutDurationTrait")
    assert boon_decision({"options": [longer]}, [_card("ZeusShoutTrait")])[1] == 20
    assert boon_decision({"options": [longer]}, [_card("PoseidonShoutTrait")])[1] == 52


def test_poms_follow_the_same_setting():
    special, call = _card("ZeusSecondaryTrait"), _card("ZeusShoutTrait")
    cast, other = _card("ZeusRangedTrait"), _card("CritBonusTrait")
    menu = {"subject": "StackUpgrade", "options": [special, call, cast]}
    assert choose_boon_option(menu, []) is cast
    assert choose_boon_option(menu, [], use_special=True) is special
    menu["options"] = [special, other]
    assert choose_boon_option(menu, []) is other
    menu["options"] = [special, call, other]
    assert choose_boon_option(menu, []) is call


@pytest.mark.parametrize("god", _GODS)
def test_every_olympian_door_can_fill_an_empty_attack_slot(god):
    obs = {"hero": {"traits": []}, "room": {"biome": "Tartarus"}}
    door = {"reward": "Boon", "god": god + "Upgrade"}
    assert door_score(door, obs) == 88
    obs["hero"]["traits"] = [_card("ZeusWeaponTrait"), _card("AthenaRushTrait")]
    assert door_score(door, obs) == 68


@pytest.mark.parametrize("use_special, picked", [(False, "AphroditeRushTrait"), (True, "ArtemisSecondaryTrait")])
def test_driver_ranks_boons_by_the_policys_special_setting(use_special, picked):
    macro = Macro(Mock(), Mock(), None)
    assert macro.use_special is False  # as HeuristicConfig and --use-special
    macro.use_special = use_special
    options = [
        {"index": 1, "name": "ArtemisSecondaryTrait", "rarity": "Epic", "x": 940, "y": 250},
        {"index": 2, "name": "AphroditeRushTrait", "rarity": "Common", "x": 940, "y": 450},
    ]
    macro.bridge.policy_obs.return_value = {"hero": {"traits": []}, "boonMenu": {"options": options}}
    macro.click_ui = Mock()
    assert macro.pick_boon()["name"] == picked


@pytest.mark.parametrize("biome, chosen", [("Tartarus", "Devotion"), ("Asphodel", "Shop"), ("Elysium", "Shop")])
def test_a_trial_comes_after_a_shop_where_the_spurned_god_costs_too_much(biome, chosen):
    obs = {"room": {"biome": biome}, "hero": {"x": 0, "y": 0, "hp": 150, "maxHp": 150, "lastStands": 2, "money": 100},
           "doors": [{"id": 1, "x": 0, "y": 0, "lit": True, "reward": "Devotion"},
                     {"id": 2, "x": 0, "y": 0, "lit": True, "reward": "Shop"}]}
    assert choose_door(obs)["reward"] == chosen
    obs["doors"][1]["reward"] = "GemDrop"
    assert choose_door(obs)["reward"] == "Devotion"


@pytest.mark.parametrize("hp, stands, other, chosen", [
    (150, 2, "StackUpgrade", "StackUpgrade"),  # also without an attack boon, where a Pom counts least
    (150, 2, "RoomRewardMoneyDrop", "RoomRewardMoneyDrop"),
    (150, 2, "RoomRewardMetaPointDrop", "Devotion"),
    (150, 0, "RoomRewardMetaPointDrop", "RoomRewardMetaPointDrop"),
    (150, 0, "GemDrop", "GemDrop"),
    (150, 2, "HermesUpgrade", "HermesUpgrade"),
    (75, 2, "GemDrop", "GemDrop"),
    (60, 2, "GemDrop", "GemDrop"),
    (60, 0, "GemDrop", "GemDrop"),
    (60, 0, None, "Devotion"),  # still before a door that shows nothing
])
def test_a_trial_in_elysium_by_health_and_defiances(hp, stands, other, chosen):
    obs = {"room": {"biome": "Elysium"}, "hero": {"x": 0, "y": 0, "hp": hp, "maxHp": 150, "lastStands": stands, "traits": []},
           "doors": [{"id": 1, "x": 900, "y": 0, "lit": True, "reward": other},  # farther off: a tie is a loss
                     {"id": 2, "x": 0, "y": 0, "lit": True, "reward": "Devotion"}]}
    assert choose_door(obs)["reward"] == chosen


def _hammers(*names):
    return {"subject": "WeaponUpgrade", "options": [
        {"index": i, "name": name, "rarity": "Common"} for i, name in enumerate(names, start=1)]}


def test_rail_hammers_by_what_a_held_trigger_and_the_bombs_gain():
    order = ["GunMinigunTrait", "GunGrenadeClusterTrait", "GunHeavyBulletTrait", "GunArmorPenerationTrait",
             "GunSlowGrenade", "GunExplodingSecondaryTrait", "GunChainShotTrait", "GunHomingBulletTrait",
             "GunGrenadeFastTrait"]
    for better, worse in zip(order, order[1:]):
        assert choose_boon_option(_hammers(worse, better), [], hero={"weapon": "GunWeapon"})["name"] == better


def test_rail_hammers_that_change_the_trigger_or_hurt_him_are_refused():
    refused = ("GunGrenadeDropTrait", "GunShotgunTrait", "GunInfiniteAmmoTrait")
    menu = _hammers(*refused)
    assert choose_boon_option(menu, [], hero={"weapon": "GunWeapon"}) is None
    assert forced_choice(menu)["name"] == "GunInfiniteAmmoTrait"
    assert forced_choice(_hammers(*refused[:2]))["name"] == "GunShotgunTrait"
    picked = choose_boon_option(_hammers(*refused[:2], "GunHomingBulletTrait"), [], hero={"weapon": "GunWeapon"})
    assert picked["name"] == "GunHomingBulletTrait"


def test_a_rail_hammer_counts_as_the_first_hammer_at_the_doors():
    door = {"reward": "WeaponUpgrade"}
    first = door_score(door, {"hero": {"weapon": "GunWeapon", "traits": []}})
    assert door_score(door, {"hero": {"weapon": "GunWeapon", "traits": [_card("GunMinigunTrait")]}}) == first - 10


@pytest.mark.parametrize("god", _GODS)
def test_the_rail_uses_its_special_so_its_boons_beat_a_cast_but_not_an_attack(god):
    special, cast, attack = (_card(god + suffix + "Trait") for suffix in ("Secondary", "Ranged", "Weapon"))
    rail, sword = {"weapon": "GunWeapon"}, {"weapon": "SwordWeapon"}
    assert choose_boon_option({"options": [cast, special]}, [], hero=rail) is special
    assert choose_boon_option({"options": [cast, special]}, [], hero=sword) is cast
    assert choose_boon_option({"options": [special, attack]}, [], hero=rail) is attack
    assert boon_decision({"options": [special]}, [], hero=sword) == boon_decision({"options": [special]}, [])
