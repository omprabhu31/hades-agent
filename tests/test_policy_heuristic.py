"""Scripted decisions on synthetic scenes with visible values only."""

import math
import random

import numpy as np
import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicConfig, HeuristicPolicy, UnstickConfig, UnstickPolicy


def scene(*targets, facing=0, hp=40, ammo=0):
    return {
        "hero": {"x": 100, "y": 200, "angle": facing, "hp": hp, "castAmmo": ammo},
        "enemies": [{"x": 100 + dx, "y": 200 + dy} for dx, dy in targets],
    }


def test_attacks_nearest_enemy_in_band_and_facing_it():
    action = HeuristicPolicy().act(scene((-250, 0), (0, -240), facing=90))
    np.testing.assert_array_equal(action, [0, ATTACK, 2])
    assert action.dtype == np.int64


@pytest.mark.parametrize(("distance", "expected"), [
    (99, [5, ATTACK, 0]), (100, [0, ATTACK, 0]), (179, [0, ATTACK, 0]), (240, [0, ATTACK, 0]),
    (241, [1, IDLE, 0]), (280, [1, IDLE, 0]), (281, [1, CAST, 0]), (551, [1, IDLE, 0]),
])
def test_spacing_and_cast_boundaries(distance, expected):
    np.testing.assert_array_equal(HeuristicPolicy().act(scene((distance, 0), ammo=3)), expected)


def test_turns_towards_enemy_and_handles_angle_wrap():
    policy = HeuristicPolicy()
    np.testing.assert_array_equal(policy.act(scene((120, 0), facing=180)), [1, IDLE, 0])
    np.testing.assert_array_equal(policy.act(scene((120, 0), facing=350)), [0, ATTACK, 0])


def test_clear_sword_target_can_be_aimed_at_without_a_turn_step():
    obs = scene((120, 0), facing=180)
    obs["enemies"][0]["los"] = True
    policy = HeuristicPolicy()
    assert tuple(policy.act(obs)) == (0, ATTACK, 0)
    assert policy.act(obs)[1] == IDLE


def test_cast_releases_between_presses_and_requires_ammo():
    policy = HeuristicPolicy()
    np.testing.assert_array_equal(policy.act(scene((-400, 0), ammo=0)), [5, IDLE, 4])
    np.testing.assert_array_equal(policy.act(scene((-400, 0), ammo=3)), [5, CAST, 4])
    np.testing.assert_array_equal(policy.act(scene((-400, 0), ammo=3)), [5, IDLE, 4])
    np.testing.assert_array_equal(policy.act(scene((-400, 0), ammo=2)), [5, CAST, 4])


def test_attack_presses_are_five_decisions_apart_and_reset_clears_cooldown():
    policy = HeuristicPolicy()
    obs = scene((200, 0), ammo=3)
    assert [policy.act(obs)[1] for _ in range(6)] == [ATTACK, IDLE, IDLE, IDLE, IDLE, ATTACK]
    policy.reset()
    assert policy.act(obs)[1] == ATTACK


def test_crush_shot_stops_at_the_blast_the_trait_aims_for():
    # AphroditeProjectile travels 200 and bursts in a radius of 200, and the
    # trait sets AutoLockRange to 440. From 440 up, live070c hit 11 of 70.
    def crush(distance):
        obs = scene((distance, 0), ammo=3)
        obs["hero"]["traits"] = [{"name": "AphroditeRangedTrait", "slot": "Ranged"}]
        return HeuristicPolicy().act(obs)

    np.testing.assert_array_equal(crush(440), [1, CAST, 0])
    np.testing.assert_array_equal(crush(441), [1, IDLE, 0])
    # The base stone still spends ammo at the same distance.
    np.testing.assert_array_equal(HeuristicPolicy().act(scene((441, 0), ammo=3)), [1, CAST, 0])


def test_attack_takes_precedence_even_if_a_configuration_overlaps_the_cast_band():
    policy = HeuristicPolicy(HeuristicConfig(cast_min=160))
    assert policy.act(scene((200, 0), ammo=3))[1] == ATTACK


@pytest.mark.parametrize("cue", [
    {"windup": {"name": "VisibleAttackCharge", "ago": 0.2}},
    {"firedAgo": 0.12},
])
def test_adjacent_attack_cue_interrupts_far_priority_until_melee_leaves_reach(cue):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((-80, 0), (600, 0))
    melee, ranged = obs["enemies"]
    melee.update(id=1, name="HeavyMelee")
    ranged.update(id=2, name="HeavyRanged")
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])

    melee.update(cue)
    np.testing.assert_array_equal(policy.act(obs), [5, IDLE, 4])
    for field in cue:
        melee.pop(field)
    obs["hero"]["angle"] = 180
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 4])

    melee["x"] = obs["hero"]["x"] - 241
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])
    melee["x"] = obs["hero"]["x"] - 80
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])


def test_stalled_pursuit_switches_to_melee_until_it_dies():
    policy = HeuristicPolicy()
    obs = scene((-120, 0), (600, 0))
    melee, ranged = obs["enemies"]
    melee.update(id=1, name="HeavyMelee")
    ranged.update(id=2, name="HeavyRanged")
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])
    obs["hero"]["x"] += 20
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])

    np.testing.assert_array_equal(policy.act(obs), [5, IDLE, 4])
    obs["hero"]["x"] -= 20
    obs["hero"]["angle"] = 180
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 4])
    obs["enemies"] = [ranged]
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])


def test_adjacent_thug_windup_still_dodges_and_early_release_can_be_punished():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((150, 0), (0, -600))
    melee, ranged = obs["enemies"]
    melee.update(id=1, name="HeavyMelee", windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.1})
    ranged.update(id=2, name="HeavyRanged")
    assert policy.act(obs)[1] == DASH
    melee.pop("windup")
    melee["firedAgo"] = 0.12
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])


@pytest.mark.parametrize("boss", [False, True])
def test_adjacent_bomber_retreats_while_swinging_at_close_range(boss):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((80, 0), (0, -600))
    bomber, distant = obs["enemies"]
    bomber.update(id=1, name="BloodlessGrenadierElite", firedAgo=0.20)
    distant.update(id=2, name="Harpy" if boss else "HeavyRanged", boss=boss)

    np.testing.assert_array_equal(policy.act(obs), [5, ATTACK, 0])
    obs["hero"]["x"] -= 25
    bomber["firedAgo"] = 0.30
    assert tuple(policy.act(obs)[1:]) == (IDLE, 0)
    obs["enemies"].remove(bomber)
    np.testing.assert_array_equal(policy.act(obs), [3, IDLE, 2])


def test_asphodel_retreat_continues_when_walking_turns_the_hero():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((70, 0))
    obs["room"] = {"name": "B_Combat01", "depth": 18, "combat": True}
    obs["enemies"][0].update(id=1, name="BloodlessNaked")
    for _ in range(2):
        action = policy.act(obs)
        assert action[0] == 5
        _apply_ranged_move(obs, action, stride=55)
    assert obs["hero"]["angle"] == 180
    for _ in range(3):
        np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])


def test_asphodel_close_retreat_can_restart_when_the_same_target_is_still_close():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((70, 0))
    obs["room"] = {"name": "B_Combat01", "depth": 18, "combat": True}
    obs["enemies"][0].update(id=1, name="BloodlessNaked")

    # The target stays close. After starting the retreat, backing away
    # changes Zagreus's facing for the rest of the commitment.
    np.testing.assert_array_equal(policy.act(obs), [5, ATTACK, 0])
    obs["hero"]["angle"] = 180
    for _ in range(3):
        np.testing.assert_array_equal(policy.act(obs), [5, IDLE, 0])

    # The usual facing cue can start a fresh commitment as soon as the old
    # one expires, even though the enemy never left the close band.
    obs["hero"]["angle"] = 0
    np.testing.assert_array_equal(policy.act(obs), [5, IDLE, 0])
    obs["hero"]["angle"] = 180
    for _ in range(3):
        assert policy.act(obs)[0] == 5

    # Without the facing cue, the next expiry allows an aimed swing.
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])


@pytest.mark.parametrize("windup", [False, True])
def test_asphodel_close_bomber_backstep_needs_a_drawn_windup(windup, monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    # Isolate the ordinary spacing decision. The drawn blast reflex has its
    # own coverage and otherwise takes priority over this backstep.
    monkeypatch.setattr(policy, "_windup_reflex", lambda *_: None)
    monkeypatch.setattr(policy, "_asphodel_threats", lambda *_: ([], False))
    obs = scene((80, 0))
    obs["room"] = {"name": "B_MiniBoss01", "depth": 18, "combat": True}
    bomber = obs["enemies"][0]
    bomber.update(id=1, name="BloodlessGrenadierElite", firedAgo=0.2)
    if windup:
        bomber["windup"] = {"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0.1}
    np.testing.assert_array_equal(policy.act(obs), [5 if windup else 0, ATTACK, 0])
    bomber.pop("windup", None)
    obs["hero"]["angle"] = 180
    np.testing.assert_array_equal(policy.act(obs), [2, IDLE, 0])


@pytest.mark.parametrize("cooldown", [0, 3])
def test_asphodel_bomber_outside_facing_swings_only_when_ready(cooldown):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((80, 0), facing=180)
    obs["room"] = {"name": "B_MiniBoss01", "depth": 18, "combat": True}
    obs["enemies"][0].update(id=1, name="BloodlessGrenadierElite")
    policy._attack_cooldown = cooldown

    if cooldown:
        # Both recovery steps must move even when facing away.
        for _ in range(2):
            np.testing.assert_array_equal(policy.act(obs), [2, IDLE, 0])
    else:
        np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])


def test_dashes_away_on_recent_visible_damage_and_then_lets_memory_expire():
    policy = HeuristicPolicy()
    np.testing.assert_array_equal(policy.act(scene((50, 0))), [5, ATTACK, 0])
    np.testing.assert_array_equal(policy.act(scene((50, 0), hp=38)), [5, DASH, 0])
    # The dash cooldown turns the old every-other-step re-dash into a walk.
    np.testing.assert_array_equal(policy.act(scene((50, 0), hp=38)), [5, IDLE, 0])
    np.testing.assert_array_equal(policy.act(scene((50, 0), hp=38)), [5, IDLE, 0])
    np.testing.assert_array_equal(policy.act(scene((50, 0), hp=38)), [5, IDLE, 0])
    np.testing.assert_array_equal(policy.act(scene((50, 0), hp=38)), [5, ATTACK, 0])


def test_reset_clears_damage_memory_and_hidden_hud_cannot_trigger_cast_or_dash():
    policy = HeuristicPolicy()
    policy.act(scene((50, 0)))
    assert policy.act(scene((50, 0), hp=30))[1] == DASH
    policy.reset()
    assert policy.act(scene((50, 0), hp=29))[1] == ATTACK
    obs = {**scene((400, 0), hp=20, ammo=2), "hud": False}
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 0])
    obs = {**scene((50, 0), hp=19, ammo=2), "hud": False}
    np.testing.assert_array_equal(policy.act(obs), [5, IDLE, 0])


def test_waits_and_keeps_facing_when_no_target_is_visible():
    np.testing.assert_array_equal(HeuristicPolicy().act(scene(facing=270)), [0, IDLE, 6])


def test_lunge_uses_nearest_active_threat_and_dashes_away_from_nearest_hazard():
    policy = HeuristicPolicy()
    obs = scene((-100, 0), (200, 0), (400, 0))
    obs["enemies"][1].update(id=1, windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.05})
    obs["enemies"][2].update(id=2, windup={"name": "EnemyWretchGluttonAttackCharge", "ago": 0.2})
    # A dart lane to the south steers the dodge north; the nearer pot to the
    # north is not a hazard and is ignored.
    obs["breakables"] = [{"name": "BreakablePot", "x": 100, "y": 150}]
    obs["traps"] = [{"name": "DartTrapEmitter", "x": 100, "y": 400}]
    np.testing.assert_array_equal(policy.act(obs), [3, DASH, 0])
    obs["enemies"][1]["windup"]["ago"] = 0.15
    obs["hero"]["y"] -= 10  # moving (not walled), but far short of a dash
    np.testing.assert_array_equal(policy.act(obs), [3, IDLE, 0])
    # With almost no displacement over two decisions, the next fresh cue uses the
    # opposite side even though the hazard is still to the south. The dash
    # cooldown makes it walk there first, then dash.
    obs["enemies"][1]["windup"]["ago"] = 0.0
    # Eight decisions after the dash (0.74 s recharge) it may dash again.
    walks = []
    for _ in range(6):
        for unit in (obs["hero"], *obs["enemies"]):
            unit["y"] += 10  # walking south, the scene moving with the hero
        walks.append(policy.act(obs).tolist())
    assert walks == [[7, IDLE, 0]] * 6
    for unit in (obs["hero"], *obs["enemies"]):
        unit["y"] += 10  # still making progress, so south is not walled
    np.testing.assert_array_equal(policy.act(obs), [7, DASH, 0])


def test_far_lunge_walks_then_dashes_when_it_closes():
    policy = HeuristicPolicy()
    obs = scene((250, 0))
    obs["enemies"][0].update(id=1, windup={"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.05})
    np.testing.assert_array_equal(policy.act(obs), [3, IDLE, 0])  # beyond 200: walk across
    obs["hero"]["y"] -= 20  # the walk north made progress
    obs["enemies"][0].update(x=180, y=180, windup={"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.15})
    np.testing.assert_array_equal(policy.act(obs), [3, DASH, 0])  # same cue, now close: dash


def test_blocked_whirl_dodge_dashes_once_the_landing_clears():
    policy = HeuristicPolicy()
    obs = scene((195, 0))
    obs["enemies"][0].update(id=1, name="Harpy", windup={"name": "FuryWhipWhirlCharge", "ago": 0.0})
    # Plates on every candidate landing: away (west), +-45 and +-90 degrees.
    obs["traps"] = [{"name": "SpikeTrap", "x": 100 + round(300 * math.cos(math.radians(a))),
                     "y": 200 - round(300 * math.sin(math.radians(a))), "disabled": False}
                    for a in (180, 135, 225, 90, 270)]
    np.testing.assert_array_equal(policy.act(obs), [5, IDLE, 0])
    obs["traps"] = obs["traps"][:3]  # north and south clear; +90 (south) is tried first
    obs["enemies"][0]["windup"]["ago"] = 0.1
    np.testing.assert_array_equal(policy.act(obs), [7, DASH, 0])


def test_lunge_dodge_never_lands_on_an_armed_plate():
    def lunge(*plates):
        obs = scene((200, 0))
        obs["enemies"][0].update(id=1, windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.05})
        obs["traps"] = [{"name": name, "x": 100 + dx, "y": 200 + dy, "disabled": off} for name, dx, dy, off in plates]
        return HeuristicPolicy().act(obs)

    np.testing.assert_array_equal(lunge(), [3, DASH, 0])  # north by default
    # A spike plate where the northward dash ends sends it south.
    np.testing.assert_array_equal(lunge(("SpikeTrap", 0, -300, False)), [7, DASH, 0])
    # A disabled plate does not.
    np.testing.assert_array_equal(lunge(("SpikeTrap", 0, -300, True)), [3, DASH, 0])
    # Both sides blocked, the north plate nearer: the diagonal away from the
    # attacker on the far side from that plate (south-west).
    np.testing.assert_array_equal(lunge(("SpikeTrap", 0, -300, False), ("SpikeTrap", 0, 310, False)), [6, DASH, 0])
    # Every candidate blocked: walk south (away from the nearest plate)
    # instead of dashing onto spikes.
    blocked = [("SpikeTrap", round(r * math.cos(math.radians(a))), round(-r * math.sin(math.radians(a))), False)
               for a, r in ((90, 300), (270, 310), (135, 310), (225, 310))]
    np.testing.assert_array_equal(lunge(*blocked), [7, IDLE, 0])


def test_whirl_dashes_once_per_wind_up_then_walks_out():
    policy = HeuristicPolicy()
    obs = scene((195, 0))
    obs["enemies"][0].update(id=1, name="Harpy", windup={"name": "FuryWhipWhirlCharge", "ago": 0.0})
    actions = []
    for step in range(14):  # the same wind-up outlasts the 8-decision dash cooldown
        obs["enemies"][0]["windup"]["ago"] = 0.1 * step
        obs["hero"]["x"] -= 20  # walking west
        obs["enemies"][0]["x"] -= 20  # the Fury keeps pace inside its radius
        actions.append(policy.act(obs).tolist())
    assert actions[0] == [5, DASH, 0]
    assert actions[1:] == [[5, IDLE, 0]] * 13
    # A new wind-up (its age restarts) earns a new dash.
    obs["enemies"][0]["windup"]["ago"] = 0.0
    assert policy.act(obs)[1] == DASH


def test_whirl_leaves_radius_then_punishes_after_the_attack():
    policy = HeuristicPolicy()
    obs = scene((195, 0), (0, -150))
    obs["enemies"][0].update(id=1, name="Harpy", windup={"name": "FuryWhipWhirlCharge", "ago": 0})
    np.testing.assert_array_equal(policy.act(obs), [5, DASH, 0])
    obs["enemies"][0]["x"] = 665
    np.testing.assert_array_equal(policy.act(obs), [0, IDLE, 0])
    obs["enemies"][0].update(x=295, windup=None, firedAgo=0.3)
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])


def test_lava_dashes_back_on_fresh_cue_only_even_in_an_unstick_escape():
    policy = UnstickPolicy(HeuristicPolicy(), UnstickConfig(window=2, escape_steps=8))
    obs = scene((400, 0))
    policy.act(obs)
    assert policy.act(obs)[0] == 3  # ordinary unstick sidestep
    obs["hero"].update(x=130, onLava=True)
    assert policy.act(obs)[1] == IDLE  # old raw onLava field has no effect
    obs["hero"].update(x=150, lava=True)
    np.testing.assert_array_equal(policy.act(obs), [5, DASH, 0])
    assert all(policy.act(obs)[1] != DASH for _ in range(4))
    obs["hero"]["lava"] = False
    policy.act(obs)
    obs["hero"]["lava"] = True
    assert policy.act(obs)[1] == DASH


@pytest.mark.parametrize(("name", "offset", "disabled", "expected"), [
    # A plate outside its 110 trigger zone does not stop the fight; next to
    # an armed axe he steps away and still swings (live 2026-11-27: a full
    # plate reflex with no swing held a fight for three minutes).
    ("SpikeTrap", 120, False, [0, ATTACK, 0]), ("DartTrap", 120, True, [0, ATTACK, 0]),
    ("AxeTrapTrigger", 121, False, [0, ATTACK, 0]), ("AxeTrap", 160, False, [5, ATTACK, 0]),
    ("DartTrapEmitter", 100, False, [0, ATTACK, 0]),
])
def test_armed_plate_and_axe_clearance(name, offset, disabled, expected):
    obs = scene((200, 0))
    obs["traps"] = [{"name": name, "x": 100 + offset, "y": 200, "disabled": disabled}]
    np.testing.assert_array_equal(HeuristicPolicy().act(obs), expected)


def test_leaves_a_visible_fuse_footprint_and_wont_light_an_unlit_one_inside_it():
    obs = scene((210, 0))
    barrel = {"name": "BlastCubeFused", "x": 310, "y": 200}
    obs["breakables"] = [barrel]
    assert HeuristicPolicy().act(obs)[1] == IDLE
    barrel["fusing"] = True
    np.testing.assert_array_equal(HeuristicPolicy().act(obs), [5, DASH, 0])


def test_piercing_wave_can_light_a_fuse_only_with_an_enemy_in_its_blast():
    obs = scene((200, 0))
    obs["hero"]["traits"] = [{"name": "SwordThrustWaveTrait"}]
    obs["breakables"] = [{"name": "BlastCubeFused", "x": 750, "y": 200}]
    assert HeuristicPolicy().act(obs)[1] == IDLE
    obs["enemies"].append({"x": 900, "y": 200})
    assert HeuristicPolicy().act(obs)[1] == ATTACK


@pytest.mark.parametrize(("names", "distance", "expected_aim"), [
    (("HeavyRangedElite", "LightRanged"), 300, 0),
    (("LightRanged", "DisembodiedHand"), 300, 0),
    (("DisembodiedHand", "PunchingBagUnit"), 150, 0),
    (("DisembodiedHand", "PunchingBagUnit"), 151, 2),
    (("PunchingBagUnitElite", "HeavyMelee"), 300, 0),
    (("FreezeShotUnit", "BloodlessGrenadierElite"), 300, 0),
    (("ShieldRangedElite", "ChariotSuicide"), 300, 0),
    (("SatyrRangedMiniboss", "HeavyRangedForked"), 300, 0),
])
def test_regional_kill_order(names, distance, expected_aim):
    obs = scene((distance, 0), (0, -100))
    for enemy, name in zip(obs["enemies"], names, strict=True):
        enemy["name"] = name
    assert HeuristicPolicy().act(obs)[2] == expected_aim


def test_spawner_outranks_a_nearer_thug():
    from agent.policy.heuristic import _target_priority
    spawner = (400.0, 400.0, 0.0, {"name": "LightSpawner"})
    thug = (150.0, 150.0, 0.0, {"name": "HeavyMelee"})
    assert _target_priority(spawner) < _target_priority(thug)


@pytest.mark.parametrize(("distance", "move"), [(900, 3), (601, 3), (600, 1), (400, 1)])
def test_bomber_charge_saves_the_dash_for_release(distance, move):
    obs = {"hero": {"x": 0, "y": 0, "angle": 0, "hp": 50}, "hud": {"hp": 50, "maxHp": 50},
           "enemies": [{"id": 1, "name": "BloodlessGrenadierElite", "x": distance, "y": 0, "hpFrac": 1,
                        "windup": {"kind": "pose", "name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0.1}}]}
    np.testing.assert_array_equal(HeuristicPolicy().act(obs), [move, IDLE, 0])


def test_armed_plate_behind_the_hero_does_not_stop_the_attack():
    obs = scene((200, 0))
    obs["traps"] = [{"name": "DartTrap", "x": 20, "y": 200, "disabled": False}]  # behind, 80 away
    assert HeuristicPolicy().act(obs)[1] == ATTACK


def test_lit_mine_escape_prefers_a_sideways_dash_to_a_plate_landing():
    obs = scene((600, 0))
    obs["breakables"] = [{"name": "BloodMine", "x": -50, "y": 200, "fusing": True}]  # 150 to the west
    np.testing.assert_array_equal(HeuristicPolicy().act(obs)[:2], [1, DASH])  # straight away (east)
    obs["traps"] = [{"name": "SpikeTrap", "x": 100 + round(300 * math.cos(math.radians(a))),
                     "y": 200 - round(300 * math.sin(math.radians(a))), "disabled": False} for a in (0, 45, -45)]
    np.testing.assert_array_equal(HeuristicPolicy().act(obs)[:2], [3, DASH])  # north, clear of plates and blast


def test_walled_dodge_walks_another_way():
    def walk(policy, obs, enemy, dx, dy):
        for unit in (obs["hero"], enemy):
            unit["x"] += dx
            unit["y"] += dy
        enemy["windup"]["ago"] += 0.1
        return policy.act(obs).tolist()

    # Whirl: west and south-west walled, north-west open.
    policy = HeuristicPolicy()
    obs = scene((195, 0))
    fury = obs["enemies"][0]
    fury.update(id=1, name="Harpy", windup={"name": "FuryWhipWhirlCharge", "ago": 0.0})
    assert policy.act(obs)[1] == DASH  # west
    assert [walk(policy, obs, fury, -20, 0) for _ in range(3)] == [[5, IDLE, 0]] * 3  # moving west
    assert walk(policy, obs, fury, 0, 0)[0] == 6   # west walled: south-west
    assert walk(policy, obs, fury, 0, 0)[0] == 4   # south-west walled too: north-west
    assert walk(policy, obs, fury, -14, -14)[0] == 4  # progress: keep it

    # Lunge: a far Numbskull draws a walk north into a wall, before any dash.
    lunge = HeuristicPolicy()
    obs = scene((250, 0))
    pest = obs["enemies"][0]
    pest.update(id=1, windup={"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.0})
    assert lunge.act(obs).tolist() == [3, IDLE, 0]
    assert walk(lunge, obs, pest, 0, 0) == [7, IDLE, 0]  # walled: cross the other way
    assert walk(lunge, obs, pest, 0, 20) == [7, IDLE, 0]  # moving south
    pest["x"] -= 80  # now 170 away, inside dash range
    assert walk(lunge, obs, pest, 0, 20) == [7, DASH, 0]  # dashes south, not back into the north wall

    # The wall is the only plate-free side: walk, never dash into it.
    lunge = HeuristicPolicy()
    obs = scene((250, 0))
    pest = obs["enemies"][0]
    pest.update(id=1, windup={"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.0})
    obs["traps"] = [{"name": "SpikeTrap", "x": 100 + round(300 * math.cos(math.radians(a))),
                     "y": 200 - round(300 * math.sin(math.radians(a))), "disabled": False}
                    for a in (270, 225, 135)]  # south and both diagonals away from the pest
    assert lunge.act(obs).tolist() == [3, IDLE, 0]
    pest["windup"]["ago"] = 0.1
    lunge.act(obs)  # north made no progress: walled
    pest["x"] -= 80  # now inside dash range
    pest["windup"]["ago"] = 0.2
    assert lunge.act(obs)[1] == IDLE

    # Replaying logs, the motion is another policy's, so no wall is inferred.
    replay = HeuristicPolicy(infer_stalls=False)
    obs = scene((250, 0))
    pest = obs["enemies"][0]
    pest.update(id=1, windup={"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.0})
    replay.act(obs)
    assert walk(replay, obs, pest, 0, 0) == [3, IDLE, 0]

    # Nor is a replayed dash judged blocked by the logged player's motion.
    replay = HeuristicPolicy(infer_stalls=False)
    obs = scene((200, 0))
    thug = obs["enemies"][0]
    thug.update(id=1, windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.05})
    assert replay.act(obs)[:2].tolist() == [3, DASH]
    replay.act(obs)
    replay.act(obs)
    assert replay._blocked_move is None


def test_unstick_override_is_reported_to_the_heuristic():
    base = HeuristicPolicy()
    policy = UnstickPolicy(base, UnstickConfig(window=2, escape_steps=8))
    obs = scene((400, 0))
    policy.act(obs)
    assert policy.act(obs)[0] == 3  # unstick sidestep replaces the heuristic's move 1
    assert base._previous_move == 3


def test_sidestep_diagonals_never_point_at_the_attacker():
    from agent.policy.heuristic import _HALF_TURN
    policy = HeuristicPolicy()
    for axis in range(8):
        for away in range(8):
            for sector in policy._sidestep_order(axis * math.pi / 4, away, [])[2:]:
                assert (sector - away) % 8 in (1, 7), (axis, away, sector)
                assert sector != (away + _HALF_TURN) % 8


def test_boss_is_the_target_unless_an_add_is_close():
    obs = scene((300, 0), (0, -400))  # Meg east, a Witch north and nearer the kill order
    obs["enemies"][0].update(name="Harpy", boss=True)
    obs["enemies"][1].update(name="LightRanged")
    assert HeuristicPolicy().act(obs)[2] == 0  # aim at the boss
    obs["enemies"][1]["y"] = 200 - 200  # the Witch comes within 250
    assert HeuristicPolicy().act(obs)[2] == 2


def test_boss_room_punish_respects_the_add_range():
    from agent.policy.heuristic import _ADD_CLEAR_RANGE
    policy = HeuristicPolicy()
    policy._recovery_target = (7, "HeavyMelee")
    obs = scene((400, 0), (0, -300))
    obs["enemies"][0].update(name="Harpy", boss=True, id=1)
    obs["enemies"][1].update(name="HeavyMelee", id=7, firedAgo=0.3)  # 300 away: beyond the add range
    assert 300 > _ADD_CLEAR_RANGE
    assert policy.act(obs)[2] == 0  # stays on the boss
    obs["enemies"][1]["y"] = 200 - 240  # 240 away: inside the add range, and the punish window is open
    assert policy.act(obs)[2] == 2


def test_circles_a_bomber_between_swings_and_switches_side():
    # A stationary bomber; the hero walks 50 units per decision and his body
    # turns to face his movement, as in the game.
    import math as _m
    policy = HeuristicPolicy()
    hero = {"x": 0.0, "y": 0.0, "angle": 0.0, "hp": 50}
    bomber = {"x": 200.0, "y": 0.0, "name": "BloodlessGrenadierElite"}
    presses, strafes, distances = 0, set(), []
    for _ in range(40):
        move, button, _aim = (int(v) for v in policy.act({"hero": dict(hero), "enemies": [bomber]}))
        presses += button == ATTACK
        if move:
            angle = (move - 1) * 45.0
            hero["angle"] = angle
            hero["x"] += 50 * _m.cos(_m.radians(angle))
            hero["y"] -= 50 * _m.sin(_m.radians(angle))
            if button != ATTACK:
                strafes.add(move)
        distances.append(_m.dist((hero["x"], hero["y"]), (bomber["x"], bomber["y"])))
    assert presses >= 5  # still swinging regularly
    assert strafes & {2, 8} and strafes & {4, 6}  # stepped off the spot on both sides
    assert max(distances) < 330  # never walked out of reach for long
    # A Witch at the same range is still fought standing.
    obs = scene((200, 0))
    obs["enemies"][0]["name"] = "LightRanged"
    assert HeuristicPolicy().act(obs)[0] == 0


def test_witch_bolts_are_walked_across_only_in_boss_rooms():
    obs = scene((200, 0), (0, -440))
    obs["enemies"][1].update(id=2, name="LightRanged", windup={"name": "EnemyWretchCasterAttackCharge", "ago": 0.1})
    policy = HeuristicPolicy()
    policy.act(obs)
    assert not policy.reflex_movement  # an ordinary room: no dodge for a bolt
    obs["enemies"][0].update(name="Harpy", boss=True)
    policy = HeuristicPolicy()
    action = policy.act(obs)
    assert policy.reflex_movement and action[1] == IDLE and action[0] in (1, 5)  # walk across the line


def test_unstick_fires_when_the_hero_slides_without_progress():
    class Walker:
        reflex_movement = False

        def reset(self):
            pass

        def act(self, _obs):
            return np.array([1, IDLE, 0])  # always east

    policy = UnstickPolicy(Walker(), UnstickConfig(window=4, escape_steps=3))
    moves = []
    for step in range(5):
        # Sliding north 20 units per decision: moving, but never east.
        moves.append(int(policy.act({"hero": {"x": 0, "y": -20 * step}})[0]))
    assert moves[-1] != 1  # the escape took over


def test_a_vetoed_swing_steps_to_a_new_angle():
    obs = scene((150, 0))
    obs["breakables"] = [{"name": "BlastCubeFused", "x": 250, "y": 200}]  # unlit urn beside the target
    action = HeuristicPolicy().act(obs)
    assert action[1] == IDLE and action[0] != 0


def test_unstick_counts_a_turn_around_as_progress():
    class Walker:
        reflex_movement = False
        moves = [1, 1, 1, 5, 5, 5]

        def reset(self):
            pass

        def act(self, _obs):
            return np.array([self.moves.pop(0), IDLE, 0])

    policy = UnstickPolicy(Walker(), UnstickConfig(window=6, escape_steps=3))
    xs = [0, 50, 100, 150, 100, 50]  # three steps east, then back west, all at walking pace
    moves = [int(policy.act({"hero": {"x": x, "y": 0}})[0]) for x in xs]
    assert moves == [1, 1, 1, 5, 5, 5]  # no escape


def test_bolt_dodge_needs_clearance_from_the_line_not_distance():
    policy = HeuristicPolicy()
    boss = {"id": 1, "name": "Harpy", "boss": True, "x": 300, "y": 0}
    witch = {"id": 2, "name": "LightRanged", "x": 600, "y": 0,
             "windup": {"name": "EnemyWretchCasterAttackCharge", "ago": 0.1}}
    def at(x, y, ago):
        witch["windup"]["ago"] = ago
        policy.act({"hero": {"x": x, "y": y, "angle": 0, "hp": 50}, "enemies": [dict(boss), dict(witch)]})
        return policy.reflex_movement
    assert at(0, 0, 0.1)            # dodging the bolt
    assert at(-200, 0, 0.2)         # 200 along the line: still on it
    assert not at(-200, 160, 0.3)   # 160 off the line: clear, back to the boss


def test_unstick_measures_progress_along_the_applied_movement():
    class Walker:
        reflex_movement = False

        def reset(self):
            pass

        def act(self, _obs):
            return np.array([1, IDLE, 0])  # asks for east

    policy = UnstickPolicy(Walker(), UnstickConfig(window=4, escape_steps=3))
    moves = []
    for step in range(6):
        moves.append(int(policy.act({"hero": {"x": 0, "y": -50 * step}})[0]))
        policy.note_applied_movement(3)  # the navigator sent north, and north is where he went
    assert moves == [1] * 6  # a detour making progress is not an obstacle


def test_a_dash_the_env_sent_counts_against_the_heuristic_charge():
    policy = HeuristicPolicy()
    policy.act(scene((400, 0)))
    policy.note_applied_button(DASH)  # the navigator's gap dash
    obs = scene((200, 0))
    obs["enemies"][0].update(id=1, windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.05})
    assert policy.act(obs)[1] == IDLE  # no charge: walk the dodge


def test_never_steps_onto_an_armed_plate_and_steps_off_one():
    # Walking east towards a target far away; a plate 140 ahead: the next
    # step would enter its trigger zone, so he goes round it.
    obs = scene((600, 0))
    obs["traps"] = [{"name": "SpikeTrap", "x": 100 + 140, "y": 200, "disabled": False}]
    move = HeuristicPolicy().act(obs)[0]
    assert move not in (0, 1)
    # Standing on one: step off, and the swing is not held back.
    obs = scene((200, 0))
    obs["traps"] = [{"name": "SpikeTrap", "x": 100 + 30, "y": 200, "disabled": False}]
    move, button, _ = HeuristicPolicy().act(obs)
    assert move == 5 and button == ATTACK


def test_goes_round_a_plate_on_one_side_without_oscillating():
    # Review scenario (the live A_Combat04 oscillation): plate between the
    # hero and a Witch out of reach; walk 50 units per decision.
    import math as _m
    policy = HeuristicPolicy()
    hero = {"x": 0.0, "y": 0.0, "angle": 0.0, "hp": 50}
    witch = {"x": 245.0, "y": 70.0, "name": "LightRanged"}
    plate = {"name": "SpikeTrap", "x": 135.0, "y": 0.0, "disabled": False}
    ys = []
    for _ in range(12):
        move, _button, _aim = (int(v) for v in policy.act({"hero": dict(hero), "enemies": [witch], "traps": [plate]}))
        if move:
            angle = (move - 1) * 45.0
            hero["angle"] = angle
            hero["x"] += 50 * _m.cos(_m.radians(angle))
            hero["y"] -= 50 * _m.sin(_m.radians(angle))
        ys.append(hero["y"])
        assert _m.hypot(hero["x"] - 135, hero["y"]) > 100  # never in the trigger zone
    signs = {1 if y > 1 else -1 if y < -1 else 0 for y in ys} - {0}
    assert len(signs) <= 1  # one side only
    assert _m.hypot(hero["x"] - witch["x"], hero["y"] - witch["y"]) < 240  # and he got to her


def test_meg_beam_dashes_through_up_close_and_walks_across_far_away():
    def obs(distance, ago=0.1):
        o = scene((distance, 0))
        o["enemies"][0].update(id=1, name="Harpy", boss=True, windup={"name": "FuryBeamCharge", "ago": ago})
        return o
    policy = HeuristicPolicy()
    np.testing.assert_array_equal(policy.act(obs(200)), [1, DASH, 0])  # through her, eastwards
    assert policy.act(obs(200, 0.2))[1] == IDLE  # once per wind-up
    far = HeuristicPolicy().act(obs(800))
    assert far[1] == IDLE and far[0] in (3, 7)  # across the line


def test_keeps_circling_meg_through_the_beam_volleys():
    import math as _m
    policy = HeuristicPolicy()
    hero = {"x": 0.0, "y": 0.0, "angle": 0.0, "hp": 50}
    meg = {"id": 1, "name": "Harpy", "boss": True, "x": 800.0, "y": 0.0,
           "windup": {"name": "FuryBeamCharge", "ago": 0.3}}
    policy.act({"hero": dict(hero), "enemies": [dict(meg)]})
    meg["windup"] = None  # the pose ends as the volleys start
    meg["x"] = 300.0
    distances, moves = [], []
    for _ in range(12):
        move = int(policy.act({"hero": dict(hero), "enemies": [dict(meg)]})[0])
        moves.append(move)
        if move:
            angle = (move - 1) * 45.0
            hero["angle"] = angle  # facing follows movement, as in the game
            hero["x"] += 50 * _m.cos(_m.radians(angle))
            hero["y"] -= 50 * _m.sin(_m.radians(angle))
        distances.append(_m.hypot(hero["x"] - meg["x"], hero["y"] - meg["y"]))
    assert all(moves)  # never standing in line
    assert min(distances) > 150  # circling her, not walking into her
    assert policy._beam_left == 40 - 13  # counted every decision, the cue decision included

def test_swings_at_meg_in_reach_between_orbit_steps_and_a_wall_reverses_the_orbit():
    import math as _m
    policy = HeuristicPolicy()
    hero = {"x": 0.0, "y": 0.0, "angle": 0.0, "hp": 50}
    meg = {"id": 1, "name": "Harpy", "boss": True, "x": 200.0, "y": 0.0,
           "windup": {"name": "FuryBeamCharge", "ago": 0.3}}
    policy.act({"hero": dict(hero), "enemies": [dict(meg)]})
    meg["windup"] = None
    presses = 0
    for _ in range(20):
        move, button, _aim = (int(v) for v in policy.act({"hero": dict(hero), "enemies": [dict(meg)]}))
        presses += button == ATTACK
        if move:
            angle = (move - 1) * 45.0
            hero["angle"] = angle
            hero["x"] += 40 * _m.cos(_m.radians(angle))
            hero["y"] -= 40 * _m.sin(_m.radians(angle))
    assert presses >= 2  # still swinging at her during the volleys

    # A wall: the orbit makes no progress, so it reverses instead of pinning.
    policy = HeuristicPolicy()
    hero = {"x": 0.0, "y": 0.0, "angle": 0.0, "hp": 50}
    meg = {"id": 1, "name": "Harpy", "boss": True, "x": 600.0, "y": 0.0,
           "windup": {"name": "FuryBeamCharge", "ago": 0.3}}
    policy.act({"hero": dict(hero), "enemies": [dict(meg)]})
    meg["windup"] = None
    first = int(policy.act({"hero": dict(hero), "enemies": [dict(meg)]})[0])
    second = int(policy.act({"hero": dict(hero), "enemies": [dict(meg)]})[0])  # did not move
    assert first in (3, 7) and second in (3, 7) and first != second
    assert policy.reflex_movement  # unstick yields to the orbit


def test_a_trap_redirected_orbit_step_into_a_wall_still_reverses():
    policy = HeuristicPolicy()
    hero = {"x": 0.0, "y": 0.0, "angle": 0.0, "hp": 50}
    meg = {"id": 1, "name": "Harpy", "boss": True, "x": 600.0, "y": 0.0,
           "windup": {"name": "FuryBeamCharge", "ago": 0.3}}
    # A plate straight north: the orbit's north step is turned aside.
    plate = {"name": "SpikeTrap", "x": 0.0, "y": -150.0, "disabled": False}
    obs = lambda: {"hero": dict(hero), "enemies": [dict(meg)], "traps": [dict(plate)]}
    policy.act(obs())
    meg["windup"] = None
    first = int(policy.act(obs())[0])
    second = int(policy.act(obs())[0])  # the redirected step hit a wall: no movement
    assert first != 3 and second != first  # it noticed and changed course


def _walk_round(plates, steps=40):
    import math as _m
    policy = HeuristicPolicy()
    hero = {"x": 100.0, "y": 200.0, "angle": 0.0, "hp": 50}
    target = {"x": 700.0, "y": 200.0}
    path = []
    for _ in range(steps):
        traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
        move = int(policy.act({"hero": dict(hero), "enemies": [dict(target)], "traps": traps})[0])
        if move:
            angle = (move - 1) * 45.0
            hero["angle"] = angle
            hero["x"] += 50 * _m.cos(_m.radians(angle))
            hero["y"] -= 50 * _m.sin(_m.radians(angle))
        path.append((hero["x"], hero["y"], move))
        for x, y in plates:
            assert _m.hypot(hero["x"] - x, hero["y"] - y) > 100, path  # never in a trigger
    return path


def _reaches_the_target(path):
    import math as _m
    return any(_m.hypot(x - 700, y - 200) <= 240 for x, y, _ in path)


def test_the_skirt_takes_the_other_side_when_a_second_plate_closes_the_first():
    # Review layout: heading east; plates at (165, -10) and (0, 115) relative.
    path = _walk_round([(100 + 165, 200 - 10), (100, 200 + 115)])
    assert path[0][2] != 0  # a clear way exists (north)
    assert _reaches_the_target(path), path


def test_two_plates_along_the_flank_do_not_loop():
    # Review note: plates at (165, -10) and (100, 115) relative used to loop 7, 3.
    path = _walk_round([(100 + 165, 200 - 10), (100 + 100, 200 + 115)])
    assert _reaches_the_target(path), path


def test_a_kept_sense_that_loops_between_plates_turns_round():
    # Review layout: plates at (165, -10) and (310, 205) relative looped 5, 1.
    path = _walk_round([(100 + 165, 200 - 10), (100 + 310, 200 + 205)])
    assert _reaches_the_target(path), path

def test_standing_through_a_swing_is_not_a_skirt_loop():
    policy = HeuristicPolicy()
    obs = scene((200, 0))  # in the band: he stands and swings
    obs["traps"] = [{"name": "SpikeTrap", "x": 100 + 60, "y": 200 + 120, "disabled": False}]
    policy._skirt = (1, (160.0, 320.0))
    for _ in range(4):
        policy.act(obs)
    assert policy._skirt_commit == 0  # three stationary decisions did not trigger a commitment


def test_skirt_state_resets_when_its_plate_is_disabled():
    policy = HeuristicPolicy()
    policy._skirt, policy._skirt_commit = (1, (240.0, 200.0)), 4
    policy._skirt_trail.extend([(0.0, 0.0), (50.0, 0.0)])
    obs = scene((600, 0))
    obs["traps"] = [{"name": "SpikeTrap", "x": 240, "y": 200, "disabled": True},
                    {"name": "SpikeTrap", "x": 900, "y": 900, "disabled": False}]
    policy.act(obs)
    assert policy._skirt is None and policy._skirt_commit == 0 and not policy._skirt_trail


def test_a_walled_dodge_step_does_not_bypass_the_skirt_commitment():
    policy = HeuristicPolicy()
    policy._walk_cue, policy._failed_moves = ("cue",), {3}  # north is a known wall this cue
    policy.reflex_movement = True
    policy._skirt, policy._skirt_commit = (1, (200.0, 200.0)), 4
    obs = {"traps": [{"name": "SpikeTrap", "x": 200, "y": 200, "disabled": False}]}
    move = policy._keep_off_traps(3, (0.0, 0.0), obs)
    assert move != 3  # the commitment's detour, not the walled step


def test_dodges_do_not_count_as_a_skirt_loop():
    policy = HeuristicPolicy()
    policy._skirt = (1, (300.0, 0.0))
    obs = {"traps": [{"name": "SpikeTrap", "x": 300, "y": 0, "disabled": False}]}
    policy.reflex_movement = True
    for position in [(0.0, 0.0), (60.0, 0.0), (0.0, 0.0)]:  # two dodges, there and back
        policy._keep_off_traps(1, position, obs)
    assert policy._skirt == (1, (300.0, 0.0)) and policy._skirt_commit == 0


def test_a_dodge_off_a_plate_clears_the_loop_trail():
    policy = HeuristicPolicy()
    policy._skirt = (1, (300.0, 0.0))
    policy._skirt_trail.extend([(0.0, 0.0), (60.0, 0.0), (120.0, 0.0)])
    policy.reflex_movement = True
    obs = {"traps": [{"name": "SpikeTrap", "x": 0, "y": 0, "disabled": False},  # standing on it
                     {"name": "SpikeTrap", "x": 300, "y": 0, "disabled": False}]}  # the skirted plate is still there
    policy._keep_off_traps(1, (10.0, 0.0), obs)  # the step-off branch
    assert not policy._skirt_trail


def test_megs_beam_is_tracked_even_when_a_nearer_lunge_takes_the_reflex():
    obs = {"hero": {"x": 0, "y": 0, "angle": 0, "hp": 50},
           "enemies": [{"id": 1, "name": "Harpy", "boss": True, "x": 800, "y": 0,
                        "windup": {"name": "FuryBeamCharge", "ago": 0.1}},
                       {"id": 2, "name": "HeavyMelee", "x": 200, "y": 0,
                        "windup": {"name": "EnemyWretchThugAttackCharge", "ago": 0.05}}]}
    policy = HeuristicPolicy()
    action = policy.act(obs)
    assert action[1] == DASH  # the nearer lunge is dodged (the beam alone would walk)
    assert policy._beam_left > 0 and policy._beam_from == (1, "Harpy")


def test_a_swing_the_env_replaced_does_not_hold_the_attack_cooldown():
    policy = HeuristicPolicy()
    assert policy.act(scene((200, 0)))[1] == ATTACK
    policy.note_applied_button(DASH)  # the navigator's gap dash replaced the swing
    assert policy._attack_cooldown == 0


def test_stepping_off_one_plate_never_lands_on_the_next():
    import math as _m
    policy = HeuristicPolicy()
    hero = {"x": 60.0, "y": 0.0, "angle": 0.0, "hp": 50}
    plates = [(0.0, 0.0), (200.0, 0.0)]
    traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
    for _ in range(6):
        move = int(policy.act({"hero": dict(hero), "enemies": [{"x": 900.0, "y": 0.0}], "traps": traps})[0])
        if move:
            a = _m.radians((move - 1) * 45.0); hero["angle"] = (move - 1) * 45.0
            hero["x"] += 50 * _m.cos(a); hero["y"] -= 50 * _m.sin(a)
        nearest = min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates)
        if nearest > 100:
            break
    assert min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100  # off both, not ping-ponging


def test_between_two_close_plates_he_leaves_sideways_instead_of_ping_ponging():
    import math as _m
    for start in (20.0, 120.0):
        policy = HeuristicPolicy()
        hero = {"x": start, "y": 0.0, "angle": 0.0, "hp": 50}
        plates = [(0.0, 0.0), (190.0, 0.0)]
        traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
        for _ in range(8):
            move = int(policy.act({"hero": dict(hero), "enemies": [{"x": 900.0, "y": 0.0}], "traps": traps})[0])
            if move:
                a = _m.radians((move - 1) * 45.0); hero["angle"] = (move - 1) * 45.0
                hero["x"] += 50 * _m.cos(a); hero["y"] -= 50 * _m.sin(a)
            if min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100:
                break
        assert min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100, (start, hero)


def test_stepping_off_a_plate_never_enters_another_on_the_way():
    import math as _m
    for separation in (140, 160, 180):
        for start in range(0, 60, 10):
            policy = HeuristicPolicy()
            hero = {"x": float(start), "y": 0.0, "angle": 0.0, "hp": 50}
            plates = [(0.0, 0.0), (float(separation), 0.0)]
            traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
            for _ in range(8):
                move = int(policy.act({"hero": dict(hero), "enemies": [{"x": 900.0, "y": 0.0}], "traps": traps})[0])
                if move:
                    a = _m.radians((move - 1) * 45.0); hero["angle"] = (move - 1) * 45.0
                    hero["x"] += 50 * _m.cos(a); hero["y"] -= 50 * _m.sin(a)
                # Never inside the second plate, which he did not start in.
                assert _m.hypot(hero["x"] - separation, hero["y"]) > 100, (separation, start, hero)
                if min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100:
                    break


def test_three_plate_pocket_is_left_without_entering_another_plate():
    import math as _m
    from agent.env.navigation import Navigator
    side = 210.0
    plates = [(0.0, 0.0), (side, 0.0), (side / 2, side * _m.sqrt(3) / 2)]
    traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
    for walk in (35.0, 50.0):
        policy, nav = HeuristicPolicy(), Navigator({}, {})
        hero = {"x": 80.0, "y": 90.0, "angle": 0.0, "hp": 50}
        started = {i for i, (x, y) in enumerate(plates) if _m.hypot(80 - x, 90 - y) <= 100}
        for k in range(12):
            obs = {"hero": dict(hero), "enemies": [{"x": 900.0, "y": 90.0}], "traps": traps, "room": {"name": "R"}}
            move = int(nav.adjust(policy.act(obs), obs, frame=2 * k)[0])
            if move:
                a = _m.radians((move - 1) * 45.0); hero["angle"] = (move - 1) * 45.0
                hero["x"] += walk * _m.cos(a); hero["y"] -= walk * _m.sin(a)
            for i, (x, y) in enumerate(plates):
                if i not in started:
                    assert _m.hypot(hero["x"] - x, hero["y"] - y) > 100, (walk, k, hero)
            if min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100:
                break
        assert min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100, (walk, hero)


def test_the_escape_that_never_meets_the_next_plate_beats_one_that_does():
    from agent.env.navigation import Navigator
    obs = {"hero": {"x": 50.0, "y": -20.0, "angle": 0.0, "hp": 50}, "enemies": [{"x": 900.0, "y": -20.0}],
           "traps": [{"name": "SpikeTrap", "x": 0, "y": 0, "disabled": False},
                     {"name": "SpikeTrap", "x": 200, "y": 0, "disabled": False}],
           "room": {"name": "R"}}
    move = int(HeuristicPolicy().act(obs)[0])
    assert move == 2
    # The shallower two-key movement crosses the second plate on this ray.
    # The input guard takes the north exit, which stays clear of that plate.
    assert int(Navigator({}, {}).adjust([move, IDLE, 0], obs)[0]) == 3


def test_a_short_step_keeps_a_certified_exit_instead_of_reversing():
    import math as _m
    from agent.env.navigation import Navigator
    side = 190.0
    plates = [(0.0, 0.0), (side, 0.0), (side / 2, side * _m.sqrt(3) / 2)]
    traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
    policy, nav = HeuristicPolicy(), Navigator({}, {})
    hero = {"x": 50.0, "y": 95.0, "angle": 0.0, "hp": 50}
    started = {i for i, (x, y) in enumerate(plates) if _m.hypot(50 - x, 95 - y) <= 100}
    for k in range(10):
        obs = {"hero": dict(hero), "enemies": [{"x": 900.0, "y": 0.0}], "traps": traps, "room": {"name": "R"}}
        move = int(nav.adjust(policy.act(obs), obs, frame=2 * k)[0])
        if move:
            a = _m.radians((move - 1) * 45.0); hero["angle"] = (move - 1) * 45.0
            hero["x"] += 35 * _m.cos(a); hero["y"] -= 35 * _m.sin(a)
        for i, (x, y) in enumerate(plates):
            if i not in started:
                assert _m.hypot(hero["x"] - x, hero["y"] - y) > 100, (k, hero)
        if min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100:
            break
    assert min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100, hero


def _walk_out_of_triangle(start, strides, side=190.0):
    """Policy and navigator together, walking the given stride pattern; returns
    (entered a plate not started in, out of every plate)."""
    import math as _m
    from agent.env.navigation import Navigator
    plates = [(0.0, 0.0), (side, 0.0), (side / 2, side * _m.sqrt(3) / 2)]
    traps = [{"name": "SpikeTrap", "x": x, "y": y, "disabled": False} for x, y in plates]
    policy, nav = HeuristicPolicy(), Navigator({}, {})
    hero = {"x": start[0], "y": start[1], "angle": 0.0, "hp": 50}
    started = {i for i, (x, y) in enumerate(plates) if _m.hypot(start[0] - x, start[1] - y) <= 100}
    for k in range(12):
        obs = {"hero": dict(hero), "enemies": [{"x": 900.0, "y": 90.0}], "traps": traps, "room": {"name": "R"}}
        move = int(nav.adjust(policy.act(obs), obs, frame=2 * k)[0])
        if move:
            a = _m.radians((move - 1) * 45.0); hero["angle"] = (move - 1) * 45.0
            stride = strides[k % len(strides)]
            hero["x"] += stride * _m.cos(a); hero["y"] -= stride * _m.sin(a)
        if any(_m.hypot(hero["x"] - x, hero["y"] - y) <= 100 for i, (x, y) in enumerate(plates) if i not in started):
            return True, False
        if min(_m.hypot(hero["x"] - x, hero["y"] - y) for x, y in plates) > 100:
            return False, True
    return False, False


def test_a_short_step_then_a_normal_one_does_not_reach_the_next_plate():
    # Review 028 (Antigravity): an east way out certified for 76 was kept
    # after a 35-unit step, and the next 55-unit step entered the plate at 190.
    for strides in ((35, 55), (55, 35), (35,), (55,)):
        assert _walk_out_of_triangle((30.0, 55.0), strides) == (False, True), strides


def test_a_way_out_that_never_meets_the_next_plate_beats_a_quick_one_that_nearly_does():
    # Review 028 (Antigravity): north-east left at 54 but met the plate at 190
    # at 58, so a 60-unit stride landed on it; south-west leaves at 75 and
    # never meets another plate.
    for strides in ((60,), (55,), (35,), (35, 55)):
        assert _walk_out_of_triangle((55.0, 74.85), strides) == (False, True), strides


def test_a_kept_way_out_ends_once_he_is_off_the_true_trigger_or_dashes():
    policy = HeuristicPolicy()
    traps = [{"name": "SpikeTrap", "x": 0.0, "y": 0.0, "disabled": False}]
    # 105 from the plate: inside the planning margin, outside the true trigger.
    policy._exit.update(sector=4, robust=True)
    policy.act({"hero": {"x": 105.0, "y": 0.0, "angle": 0.0, "hp": 50}, "enemies": [{"x": 900.0, "y": 0.0}],
                "traps": traps})
    assert not policy._exit
    policy._exit.update(sector=4, robust=True)
    policy.note_applied_button(DASH)  # the navigator's gap dash
    assert not policy._exit
    policy = HeuristicPolicy()  # a fresh dash charge
    policy.act(scene((50, 0)))
    policy._exit.update(sector=4, robust=True)
    assert policy.act(scene((50, 0), hp=30))[1] == DASH  # its own dodge after a hit
    assert not policy._exit


def test_the_navigator_drops_a_kept_way_out_on_a_dash_or_a_new_room():
    from agent.env.navigation import Navigator
    on_plate = {"hero": {"x": 60.0, "y": 0.0}, "room": {"name": "R"},
                "traps": [{"name": "SpikeTrap", "x": 0, "y": 0, "disabled": False}]}
    nav = Navigator({}, {})
    nav._exit_state.update(sector=4, robust=True)
    nav.adjust([1, DASH, 0], on_plate, frame=0)
    assert not nav._exit_state
    nav._exit_state.update(sector=4, robust=True)
    nav.adjust([1, IDLE, 0], {**on_plate, "room": {"name": "S"}, "traps": []}, frame=2)
    assert not nav._exit_state


def test_brimstone_visible_firing_cue_prompts_a_side_step_without_a_ray():
    obs = scene((350, 0), ammo=1)
    obs["enemies"][0].update(name="HeavyRanged", beamFiredAgo=0.05)
    policy = HeuristicPolicy()
    move, button, _ = policy.act(obs)
    assert move in (3, 7) and button == IDLE
    obs["enemies"][0].pop("beamFiredAgo")
    assert tuple(policy.act(obs)[:2]) == (0, CAST)  # handoff 178


@pytest.mark.parametrize("enemy", ["LightRangedElite", "Swarmer"])  # Bombers: test_opening_cast.py
def test_walks_into_sword_range_instead_of_casting_at_ranged_threats(enemy):
    obs = scene((430, 0), ammo=1)
    obs["enemies"][0]["name"] = enemy
    assert tuple(HeuristicPolicy().act(obs)[:2]) == (1, IDLE)


def test_nova_holds_through_charge_and_has_a_cooldown():
    obs = scene((180, 0), (200, 40))
    obs["hero"]["weapon"] = "SwordWeapon"
    policy = HeuristicPolicy(HeuristicConfig(use_special=True))
    assert [policy.act(obs)[1] for _ in range(4)] == [SPECIAL] * 4
    assert policy.act(obs)[1] != SPECIAL
    assert HeuristicPolicy().act(obs)[1] == ATTACK


def test_nova_needs_a_crowd_or_visible_armour_and_a_clear_blast():
    obs = scene((180, 0))
    obs["hero"]["weapon"] = "SwordWeapon"
    config = HeuristicConfig(use_special=True)
    assert HeuristicPolicy(config).act(obs)[1] == ATTACK
    obs["enemies"][0]["armorFrac"] = 0.8
    assert HeuristicPolicy(config).act(obs)[1] == SPECIAL
    obs["breakables"] = [{"name": "BlastCubeFused", "x": -300, "y": 200}]
    assert HeuristicPolicy(config).act(obs)[1] != SPECIAL
    obs["hero"]["weapon"] = "BowWeapon"
    obs["breakables"].clear()
    assert HeuristicPolicy(config).act(obs)[1] != SPECIAL


def test_quantised_fast_walk_is_guarded_by_both_combat_layers():
    from agent.env.navigation import Navigator, _keep_off_traps
    from agent.macro.walkgraph import trap_zones

    obs = scene((800, 0))
    obs["room"] = {"name": "R"}
    obs["traps"] = [{"name": "SpikeTrap", "x": 274, "y": 200}]
    zones = trap_zones(obs)
    assert _keep_off_traps(1, (100, 200), zones, step=70) == 1
    assert math.dist((100 + 60, 200), (274, 200)) > zones[0][2]
    assert math.dist((100 + 760 * 0.1, 200), (274, 200)) <= 100

    heuristic = HeuristicPolicy().act(obs)
    navigated = Navigator({}, {}).adjust([1, IDLE, 0], obs)
    for move in (heuristic[0], navigated[0]):
        assert move in (2, 3, 7, 8)  # both guards turn clear of the trap
        angle = (move - 1) * math.pi / 4
        end = (100 + 76 * math.cos(angle), 200 - 76 * math.sin(angle))
        assert math.dist(end, (274, 200)) > 100


@pytest.mark.parametrize("plate_y", [50, 0])
def test_brimstone_cue_chooses_the_opposite_perpendicular_when_a_plate_blocks_north(plate_y):
    obs = scene((350, 0))
    obs["enemies"][0].update(name="HeavyRanged", beamFiredAgo=0)
    obs["traps"] = [{"name": "SpikeTrap", "x": 100, "y": plate_y}]
    assert tuple(HeuristicPolicy().act(obs)) == (7, IDLE, 0)


def test_elite_brimstone_cue_uses_the_same_reflex():
    obs = scene((350, 0))
    obs["enemies"][0].update(name="HeavyRangedElite", beamFiredAgo=0)
    assert tuple(HeuristicPolicy().act(obs)) == (3, IDLE, 0)


def test_brimstone_cue_avoids_walking_into_a_lit_fuse():
    obs = scene((350, 0))
    obs["enemies"][0].update(name="HeavyRanged", beamFiredAgo=0)
    obs["breakables"] = [{"name": "BlastCubeFused", "x": 100, "y": -20, "fusing": True}]
    assert tuple(HeuristicPolicy().act(obs)) == (7, IDLE, 0)


@pytest.mark.parametrize(("targets", "armour", "should_press"), [
    (((40, -160), (-40, -170)), False, True),
    (((0, -140), (250, 0)), False, False),
    (((0, -180),), True, True),
    (((39, -100), (155, -80)), False, False),  # north sector, despite the exact bearing leaning east
])
def test_nova_uses_the_offset_ellipse_in_the_pressed_aim(targets, armour, should_press):
    obs = scene(*targets, facing=90)
    obs["hero"]["weapon"] = "SwordWeapon"
    if armour:
        obs["enemies"][0]["armorFrac"] = 0.8
    _, button, aim = HeuristicPolicy(HeuristicConfig(use_special=True)).act(obs)
    assert aim == 2
    assert (button == SPECIAL) == should_press


def test_nova_keeps_the_tested_aim_until_the_charge_finishes():
    obs = scene((120, 0), (180, 0))
    obs["hero"]["weapon"] = "SwordWeapon"
    policy = HeuristicPolicy(HeuristicConfig(use_special=True))
    assert tuple(policy.act(obs)) == (0, SPECIAL, 0)
    obs["enemies"] = scene((0, -120))["enemies"]
    assert tuple(policy.act(obs)) == (0, SPECIAL, 0)


def _apply_combat_walk(obs, action, stride=54):
    move, button, _ = action
    assert button != DASH
    if move:
        angle = (int(move) - 1) * 45
        obs["hero"]["x"] += stride * math.cos(math.radians(angle))
        obs["hero"]["y"] -= stride * math.sin(math.radians(angle))
        obs["hero"]["angle"] = angle


@pytest.mark.parametrize(("name", "sidestep"), [
    ("HeavyRanged", True),
    ("HeavyRangedElite", True),
    ("HeavyRangedSplitterMiniboss", False),
    ("HeavyRangedSplitterFragment", False),
])
def test_only_single_beam_brimstones_strafe_on_firing_cue(name, sidestep):
    obs = scene((500, 0))
    obs["enemies"][0]["name"] = name
    policy = HeuristicPolicy()
    trace = []
    for tick in range(4):
        obs["enemies"][0]["beamFiredAgo"] = tick * 0.04
        action = policy.act(obs)
        trace.append(tuple(action))
        _apply_combat_walk(obs, action)
    if sidestep:
        assert trace[0][:2] == (3, IDLE)
        assert obs["hero"]["y"] != 200
    else:
        assert trace == [(1, IDLE, 0)] * 4


@pytest.mark.parametrize(("start", "expected"), [
    (488, [False, False, True, True]),
    (508, [False, False, False, True]),
])
def test_nova_barrel_extends_north_reach_to_380(start, expected):
    obs = scene((0, -start), facing=0)
    obs["hero"]["weapon"] = "SwordWeapon"
    obs["enemies"][0]["armorFrac"] = 0.8
    policy = HeuristicPolicy(HeuristicConfig(use_special=True))
    presses = []
    for _ in expected:
        action = policy.act(obs)
        assert action[2] == 2
        presses.append(action[1] == SPECIAL)
        _apply_combat_walk(obs, action)
    assert presses == expected


@pytest.mark.parametrize(("rear", "should_press"), [(210, True), (250, False)])
def test_nova_barrel_shortens_rear_reach_while_aiming_north(rear, should_press):
    obs = scene((0, -200), (0, rear), facing=0)
    obs["hero"]["weapon"] = "SwordWeapon"
    obs["enemies"][1]["armorFrac"] = 0.8
    policy = HeuristicPolicy(HeuristicConfig(use_special=True))
    for _ in range(4):
        action = policy.act(obs)
        assert action[2] == 2
        assert (action[1] == SPECIAL) == should_press
        _apply_combat_walk(obs, action)


def test_brimstone_cue_uses_trap_exit_when_the_strafe_fan_is_blocked():
    obs = scene((500, 0))
    obs["enemies"][0].update(name="HeavyRanged", beamFiredAgo=0)
    obs["traps"] = [
        {"name": "SpikeTrap", "x": 0, "y": 160},
        {"name": "SpikeTrap", "x": 140, "y": 220},
    ]
    policy = HeuristicPolicy()
    trace = []
    for tick in range(4):
        obs["enemies"][0]["beamFiredAgo"] = tick * 0.04
        action = policy.act(obs)
        trace.append(tuple(action))
        _apply_combat_walk(obs, action)
    assert trace[0] == (2, IDLE, 0)
    assert all(math.dist((obs["hero"]["x"], obs["hero"]["y"]), (trap["x"], trap["y"])) > 100
               for trap in obs["traps"])


@pytest.mark.parametrize(("plates", "exit_moves"), [
    ([(20, 200), (100, 90), (100, 310)], {1}),
    ([(130, 200), (135, 80), (135, 320)], {4, 6}),
])
def test_brimstone_cue_leaves_armed_plate_with_blocked_strafe_fan(plates, exit_moves):
    obs = scene((500, 0))
    obs["enemies"][0]["name"] = "HeavyRanged"
    obs["traps"] = [{"name": "SpikeTrap", "x": x, "y": y} for x, y in plates]
    policy = HeuristicPolicy()
    side = None
    for age in (0, 0.05, 0.10, 0.15):
        obs["enemies"][0]["beamFiredAgo"] = age
        action = policy.act(obs)
        if age == 0:
            assert action[0] in exit_moves
        _apply_combat_walk(obs, action)
        position = (obs["hero"]["x"], obs["hero"]["y"])
        assert all(math.dist(position, plate) > 100 for plate in plates[1:])
        if exit_moves == {4, 6}:
            assert action[0] != 0
            lateral = position[1] - 200
            if side is None:
                side = math.copysign(1, lateral)
            assert side * lateral > 1e-6, (age, action, position)
        if age > 0 or exit_moves == {1}:
            assert math.dist(position, plates[0]) > 100


def _brimstone_beam(origin, bearing, fired_at, ident=1):
    """A seen launch, not a measured ray: origin, initial bearing, age."""
    return {"id": ident, "est": True, "x": origin[0], "y": origin[1],
            "estBearing": bearing, "firedAt": fired_at}


def test_a_drawn_brimstone_beam_is_left_until_it_cannot_catch_the_hero():
    obs = scene((400, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1)
    # The crystal is due east. The launch bearing lies along that line, through the hero.
    obs["beams"] = [_brimstone_beam((500, 200), 180, 0.0)]
    policy = HeuristicPolicy()
    sides = set()
    for tick in range(8):
        obs["beams"][0]["firedAt"] = 0.5 + tick * 0.1  # its first moments do no harm
        move, button, _ = policy.act(obs)
        assert button == IDLE
        assert move in (3, 7)  # off the line, not along it, past the 0.15 s cue
        sides.add(move)
    assert len(sides) == 1  # one side for the whole fuse


def test_a_late_beam_does_not_cancel_a_swing_the_fuse_will_not_reach():
    # After 2.49 s of the 16 degree turn, 0.10 s of angle is still left and
    # the fuse has 0.01 s. The swing lock is longer than that remainder.
    obs = scene((0, -100), facing=90)
    obs["hero"].update(x=400, y=650)
    obs["enemies"][0].update(name="HeavyRanged", id=1, x=400, y=550)
    obs["beams"] = [_brimstone_beam((0, 200), 0, 2.49)]
    move, button, _ = HeuristicPolicy().act(obs)
    assert button == ATTACK
    assert move == 0


def test_a_swing_stands_when_the_beam_cannot_arrive_during_it():
    # 85 units off the drawn line. At 16 degrees per second the turn onto the
    # body is longer than the sword's 11-frame attack lock.
    obs = scene((0, -100), facing=90)
    obs["hero"].update(x=400, y=285)
    obs["enemies"][0].update(name="HeavyRanged", id=1, x=400, y=185)
    obs["beams"] = [_brimstone_beam((0, 200), 16, 1.0)]  # has turned to 0 since
    move, button, _ = HeuristicPolicy().act(obs)
    assert button == ATTACK
    assert move == 0
    # Just off the segment, the same turn lands during the swing.
    obs["hero"]["y"] = 252
    obs["enemies"][0]["y"] = 152
    move, button, _ = HeuristicPolicy().act(obs)
    assert button == IDLE
    assert move in (3, 7)


def test_beam_escape_does_not_walk_into_a_wall_or_lava(monkeypatch):
    from agent.env.navigation import LavaView

    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [{"vertices": [(-500, 140), (700, 140), (700, 175), (-500, 175)]}],
        "gap_polygons": [],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = scene((400, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1)
    obs.update(room={"name": "TestRoom", "depth": 2, "combat": True},
               doors=[{"id": 1, "x": 0, "y": 0}],
               beams=[_brimstone_beam((500, 200), 180, 1.0)])
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    _apply_ranged_move(obs, action, stride=policy._brimstone_stride())
    assert obs["hero"]["y"] > 200  # south, not into the wall on the north
    # Lava closes both sides. Keep the east walk that was already clear of it.
    lava = scene((400, 0))
    lava["enemies"][0].update(name="HeavyRanged", id=1)
    lava["beams"] = [_brimstone_beam((500, 200), 180, 1.0)]
    lava["traps"] = [{"name": "LavaTile", "x": 100, "y": 40},
                     {"name": "LavaTile", "x": 100, "y": 360}]
    held = HeuristicPolicy()
    held._lava_view = LavaView(lava)
    kept = held._off_brimstone(lava, (100, 200), (1, IDLE, 0), [])
    # Both sides of the beam step into a lava tile. Keep the clear east walk.
    assert kept[0] == 1
    end = LavaView.end((100, 200), kept[0], held._brimstone_stride())
    assert min(math.dist(end, (100, 40)), math.dist(end, (100, 360))) > 150


def test_a_lava_exit_that_starts_in_the_pool_is_kept():
    from agent.env.navigation import LavaView

    obs = scene((400, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1)
    obs["beams"] = [_brimstone_beam((500, 200), 180, 1.0)]
    obs["traps"] = [{"name": "LavaTile", "x": 100, "y": 280}]
    policy = HeuristicPolicy()
    policy._lava_view = LavaView(obs)
    # North walks out of the pool. Every such step still starts in the lava.
    assert tuple(policy._off_brimstone(obs, (100, 200), (3, IDLE, 0), [])) == (3, IDLE, 0)


def test_a_safe_dodge_is_not_replaced_by_a_step_into_lava():
    from agent.env.navigation import LavaView

    obs = scene((400, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1)
    obs["beams"] = [_brimstone_beam((500, 200), 164, 1.0)]  # has turned to 180 since
    obs["hero"]["y"] = 220  # just south of the line, so the first side is south
    obs["traps"] = [{"name": "LavaTile", "x": 100, "y": 360}]
    policy = HeuristicPolicy()
    policy._lava_view = LavaView(obs)
    kept = policy._off_brimstone(obs, (100, 220), (3, IDLE, 0), [])
    assert kept[0] != 7
    end = LavaView.end((100, 220), kept[0], policy._brimstone_stride())
    assert math.dist(end, (100, 360)) > 150


def test_a_walk_across_the_beam_is_not_clear():
    obs = scene((0, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1, x=0, y=0)
    obs["beams"] = [_brimstone_beam((0, 0), 16, 1.0)]  # has turned to 0 since
    obs["hero"].update(x=400, y=80)
    policy = HeuristicPolicy()
    policy._decision_seconds = 0.3  # 162 units, (400, 80) to (400, -82)
    kept = policy._off_brimstone(obs, (400, 80), (3, IDLE, 0), [])
    assert kept[0] != 3


def test_a_step_that_starts_on_the_beam_does_not_cross_its_centreline():
    # Re-check of 22a922c: committed to the north side, the policy swapped an
    # outward step from (400, 40) for one ending at (400, -122), across the line.
    obs = scene((0, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1, x=0, y=0)
    obs["beams"] = [_brimstone_beam((0, 0), 16, 1.0)]  # has turned to 0 since
    obs["hero"].update(x=400, y=40)
    policy = HeuristicPolicy()
    policy._decision_seconds = 0.3  # 162 units
    policy._brim_side[1] = -1
    move, button, _ = policy._off_brimstone(obs, (400, 40), (7, IDLE, 0), [])
    assert button == IDLE and move
    end = LavaView_end((400, 40), move, policy._brimstone_stride())
    assert end[1] > 40 + 1  # outward on the side it started, not across the line
    for portion in (i / 20 for i in range(21)):
        assert (40 + (end[1] - 40) * portion) > 0


def test_a_step_that_starts_on_the_beam_never_closes_in_on_its_tip():
    # Re-check of d3f4aa7: the segment ends at (870, 0). A step from
    # (875, 40) to about (1020, -32) ends further away, but first comes within
    # 38 of the tip (from 40.3).
    from agent.policy.heuristic import _brimstone_line_distance
    obs = scene((0, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1, x=0, y=0)
    obs["beams"] = [_brimstone_beam((0, 0), 16, 1.0)]  # has turned to 0 since
    obs["hero"].update(x=875, y=40)
    policy = HeuristicPolicy()
    policy._decision_seconds = 0.3  # 162 units
    policy._brim_side[1] = -1
    frame = policy.estimate_brimstone(obs)[0]
    assert frame[3] == 870
    start = _brimstone_line_distance(frame, (875, 40))
    move, button, _ = policy._off_brimstone(obs, (875, 40), (0, IDLE, 0), [])
    end = LavaView_end((875, 40), move, policy._brimstone_stride()) if move else (875, 40)
    for portion in (i / 100 for i in range(101)):
        point = (875 + (end[0] - 875) * portion, 40 + (end[1] - 40) * portion)
        assert _brimstone_line_distance(frame, point) >= start - 1e-6


def test_a_beam_sidestep_keeps_the_exposure_limit_when_the_exit_touches_two_pools():
    # Re-check of d3f4aa7: at a 162-unit stride the vetted walk north clears
    # the first pool after 20 units and reaches a second one past the lava
    # guard's check (24.7% submerged). South stays in the first pool (100%).
    obs = scene((400, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1)
    obs["beams"] = [_brimstone_beam((500, 200), 164, 1.0)]  # has turned to 180 since
    obs["hero"]["y"] = 210
    policy = HeuristicPolicy()
    policy._decision_seconds = 0.3  # 162 units
    policy._lava_view = _mapped_lava(obs, [(-200, 190, 400, 900), (-200, -300, 400, 68)])
    stride = policy._brimstone_stride()
    north = policy._brimstone_lava((100, 210), LavaView_end((100, 210), 3, stride))
    assert north[0] and north[2] == 2 and abs(north[1] - 40 / 162) < 0.01
    move, button, _ = policy._off_brimstone(obs, (100, 210), (3, IDLE, 0), [])
    assert move != 7
    exposure = policy._brimstone_lava((100, 210), LavaView_end((100, 210), move, stride))[1]
    assert exposure <= north[1] + 1e-3


def LavaView_end(start, move, stride):
    from agent.env.navigation import LavaView
    return LavaView.end(start, move, stride)


def _mapped_lava(obs, tiles):
    from agent.env.navigation import LavaView
    grid = planner.RoomGrid({
        "room": "B_Test", "blocking_polygons": [], "gap_polygons": [],
        "lava_polygons": [
            {"id": i, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}
            for i, (left, top, right, bottom) in enumerate(tiles)],
    })
    return LavaView(obs, grid)


def test_a_beam_sidestep_keeps_a_vetted_mapped_lava_exit():
    # Re-check of 22a922c: with mapped lava the sidestep swapped a vetted exit
    # north (out of the pool) for a step south that stays submerged.
    obs = scene((400, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1)
    obs["beams"] = [_brimstone_beam((500, 200), 164, 1.0)]  # has turned to 180 since
    obs["hero"]["y"] = 210  # just south of the line, so the first side is south
    policy = HeuristicPolicy()
    policy._decision_seconds = 0.2  # 108 units
    policy._lava_view = _mapped_lava(obs, [(-200, 190, 400, 900)])
    stride = policy._brimstone_stride()
    exit_lava = policy._brimstone_lava((100, 210), LavaView_end((100, 210), 3, stride))
    assert exit_lava[0] and exit_lava[1] < 1  # the vetted walk leaves the pool
    move, button, _ = policy._off_brimstone(obs, (100, 210), (3, IDLE, 0), [])
    starts_in, exposure, pools = policy._brimstone_lava((100, 210), LavaView_end((100, 210), move, stride))
    assert pools == 1 and exposure <= exit_lava[1] + 1e-3
    assert move == 3


def test_a_beam_sidestep_does_not_leave_one_pool_for_another():
    obs = scene((400, 0))
    obs["enemies"][0].update(name="HeavyRanged", id=1)
    obs["beams"] = [_brimstone_beam((500, 200), 164, 1.0)]  # has turned to 180 since
    obs["hero"]["y"] = 210
    policy = HeuristicPolicy()
    policy._decision_seconds = 0.2  # 108 units
    # The hero stands near the south edge of one pool. South leaves it within
    # 20 units and enters a second pool; north leaves within 70.
    policy._lava_view = _mapped_lava(obs, [(-200, 140, 400, 230), (-200, 260, 400, 900)])
    stride = policy._brimstone_stride()
    south = policy._brimstone_lava((100, 210), LavaView_end((100, 210), 7, stride))
    assert south[2] == 2  # the probe: out of one pool and into another
    north = policy._brimstone_lava((100, 210), LavaView_end((100, 210), 3, stride))
    move, button, _ = policy._off_brimstone(obs, (100, 210), (3, IDLE, 0), [])
    starts_in, exposure, pools = policy._brimstone_lava((100, 210), LavaView_end((100, 210), move, stride))
    assert move and pools == 1 and exposure <= north[1] + 1e-3


def test_a_wall_cuts_the_estimated_beam(monkeypatch):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [{"vertices": [(300, -400), (340, -400), (340, 400), (300, 400)]}],
        "gap_polygons": [],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = scene((50, 0), facing=0)
    obs["hero"].update(x=450, y=200)
    obs["enemies"][0].update(name="HeavyRanged", id=1, x=500, y=200)
    obs.update(room={"name": "TestRoom", "depth": 2, "combat": True},
               doors=[{"id": 1, "x": 0, "y": 0}],
               beams=[_brimstone_beam((0, 200), 0, 1.0)])
    frames = HeuristicPolicy().estimate_brimstone(obs)
    assert frames and frames[0][3] < 310
    move, button, _ = HeuristicPolicy().act(obs)
    assert button == ATTACK


def test_optional_beam_rows_do_not_change_heuristic_actions():
    obs = scene((0, -10), facing=90)
    obs["hero"]["y"] = 254
    obs["enemies"][0]["name"] = "HeavyRanged"
    plain, supplied = HeuristicPolicy(), HeuristicPolicy()
    for tick in range(8):
        ray = {"x": -400 + tick, "y": 200, "angle": 0, "length": 1200,
               "age": tick / 10, "phase": "active"}
        action = plain.act(obs)
        np.testing.assert_array_equal(supplied.act({**obs, "beams": [ray]}), action)
        assert supplied.reflex_movement == plain.reflex_movement
        _apply_combat_walk(obs, action)


def _apply_ranged_move(obs, action, stride=54):
    move, button, _ = action
    if move:
        dx, dy = combat_direction(move - 1)
        stride = 300 if button == DASH else stride
        obs["hero"]["x"] += stride * dx
        obs["hero"]["y"] += stride * dy
        obs["hero"]["angle"] = math.degrees(math.atan2(-dy, dx)) % 360


def _meg_bearing(meg, hero):
    return math.degrees(math.atan2(-(hero["y"] - meg["y"]), hero["x"] - meg["x"])) % 360


def _run_meg_volley(policy, obs, *, start_ago=0.0, dt=0.1, lag=0.1, spread=2.5, root=0, before=None,
                    blocked=0, moves=None, idle=False, times=None, missing=(), frames=True,
                    elapsed_first=None, frame_seconds=0.05):
    """Closed loop over one beam attack: Meg holds FuryBeamCharge for 0.5 s,
    then fires 15 ticks 0.25 s apart (each at the first decision at or after
    it). She keeps turning to face the hero at every decision, and each tick
    aims at where the hero was `lag` seconds earlier. With 0.1 s this matches
    live032, where her facing after a launch was off the shot by a median of
    5 degrees (p90 14, max 17, modulo the spokes). Five spokes 35 degrees
    apart leave 90 units out at 800 units/s; each spoke fires at both edges
    of the +-`spread` degree spread. A tick hits when one of its projectiles
    passes within 45 units of the hero's swept path; each tick counts at
    most once in the volley.
    The hero walks 540 units/s. `root` holds the hero still for that many
    decisions after a swing; the first `blocked` moves do not happen. With
    `idle`, the first decision sees her without a pose, one decision before
    the charge sample at `start_ago` (as in a live fight). `times` replaces
    the even cadence with explicit decision times (game seconds from the
    pose onset), and the decisions at the indices in `missing` see no Meg.
    With `frames`, each decision after the first carries `elapsed_frames`
    as the env adds it (decision times rounded to bridge frames of
    `frame_seconds` of game time; live032 frames were 0.0514-0.0525 s);
    `elapsed_first` gives the first decision one too (a later volley).
    Pose ages are rounded to 0.01 s, as the bridge reports them."""
    meg, hero = obs["enemies"][0], obs["hero"]
    if times is None:
        times, t = [], start_ago - dt if idle else start_ago
        while t < 0.5 + 15 * 0.25 + 2.6:
            times.append(t)
            t += dt
    if frames and frame_seconds != 0.05:
        # Decisions fall on bridge frames: keep the first decision's phase
        # and put the rest a whole number of frames after it.
        times = [times[0] + round((t - times[0]) / frame_seconds) * frame_seconds for t in times]
    shots, fired, held, history, ticks = [], 0, 0, [], set()
    presses = 0
    enemies = obs["enemies"]
    for index, t in enumerate(times):
        dt = times[index + 1] - t if index + 1 < len(times) else dt
        obs["enemies"] = [enemy for enemy in enemies if enemy is not meg] if index in missing else enemies
        obs.pop("elapsed_frames", None)
        if frames and index:
            obs["elapsed_frames"] = round((t - times[index - 1]) / frame_seconds)
        elif frames and elapsed_first is not None:
            obs["elapsed_frames"] = elapsed_first
        meg["windup"] = {"name": "FuryBeamCharge", "ago": round(t, 2)} if 0 <= round(t, 6) < 0.5 else None
        history.append((t, hero["x"], hero["y"]))
        if t >= 0.5:
            meg["angle"] = _meg_bearing(meg, hero)
        while fired < 15 and 0.5 + 0.25 * fired <= t + 1e-9:
            _, x, y = next((row for row in reversed(history) if row[0] <= t - lag + 1e-9), history[0])
            aim = _meg_bearing(meg, {"x": x, "y": y})
            age = t - 0.5 - 0.25 * fired
            for spoke in range(-2, 3):
                for edge in ((-spread, spread) if spread else (0.0,)):
                    ray = math.radians(aim + 35 * spoke + edge)
                    ux, uy = math.cos(ray), -math.sin(ray)
                    reach = 90 + 800 * age
                    shots.append([meg["x"] + reach * ux, meg["y"] + reach * uy, ux, uy, reach, fired])
            fired += 1
        if before is not None:
            before(t)
        action = policy.act(obs)
        presses += action[1] == ATTACK
        if moves is not None:
            moves.append(int(action[0]))
        if action[1] == ATTACK and root:
            held = root
        start = hero["x"], hero["y"]
        if blocked:
            blocked -= 1
        elif held:
            held -= 1
        else:
            _apply_ranged_move(obs, action, stride=540 * dt)
        end = hero["x"], hero["y"]
        for shot in list(shots):
            x0, y0 = shot[0], shot[1]
            shot[0] += 800 * dt * shot[2]
            shot[1] += 800 * dt * shot[3]
            shot[4] += 800 * dt
            for f in (0.0, 0.25, 0.5, 0.75, 1.0):
                hx, hy = start[0] + f * (end[0] - start[0]), start[1] + f * (end[1] - start[1])
                if math.dist((hx, hy), (x0 + f * (shot[0] - x0), y0 + f * (shot[1] - y0))) <= 45:
                    ticks.add(shot[5])
                    shots.remove(shot)
                    break
            else:
                if shot[4] > 2000:
                    shots.remove(shot)
    obs["enemies"] = enemies
    obs.pop("elapsed_frames", None)
    return len(ticks), presses


def _meg_ring(distance, heading):
    obs = scene()
    angle = math.radians(heading)
    obs["enemies"] = [{"id": 1, "name": "Harpy", "boss": True,
                       "x": 100 + distance * math.cos(angle), "y": 200 - distance * math.sin(angle)}]
    obs["enemies"][0]["angle"] = _meg_bearing(obs["enemies"][0], obs["hero"])
    return obs


@pytest.mark.parametrize("distance", [250, 600, 900, 1500])
@pytest.mark.usefixtures("open_view")
def test_meg_beam_is_dodged_while_she_keeps_turning(distance):
    # Reviews of 56ba1c7 and f5ff6e3: the fan follows the hero and her facing
    # after a tick is not the shot. Over these eight headings a blind walk
    # east takes 6, 24, 21 and 26 hits; f5ff6e3 took 50, 28, 13 and 2.
    hits = [_run_meg_volley(HeuristicPolicy(), _meg_ring(distance, heading))[0]
            for heading in range(0, 360, 45)]
    assert sum(hits) <= 8, hits


def _even(first, dt=0.1, hitch_after=None, hitch=0.0, idle=True):
    """Decision times from her pose onset: one idle decision, then an even
    cadence from `first`, with one decision lengthened by `hitch`."""
    times, t, index = [first - dt] if idle else [], first, 0
    while t < 0.5 + 15 * 0.25 + 2.6:
        times.append(round(t, 6))
        t += dt + (hitch if index == hitch_after else 0.0)
        index += 1
    return times


def _jittered(rng, first, dt, jitter):
    times, t = [first - dt], first
    while t < 0.5 + 15 * 0.25 + 2.6:
        times.append(round(t, 6))
        t += dt + rng.choice((-jitter, 0.0, jitter))
    return times


def _run_meg_two_volleys(policy, obs, first_dt, second_dt, phase=0.05, frame_seconds=0.05):
    """A volley at `first_dt` per decision, then one at `second_dt` in the
    same room (the decision length changes between volleys)."""
    _run_meg_volley(policy, obs, times=_even(phase, first_dt), frame_seconds=frame_seconds)
    obs["enemies"][0]["angle"] = _meg_bearing(obs["enemies"][0], obs["hero"])
    return _run_meg_volley(policy, obs, times=_even(phase, second_dt), frame_seconds=frame_seconds,
                           elapsed_first=round(second_dt / frame_seconds))


def _meg_case(case, rng):
    """Keyword arguments for one scene of a named beam case (handoff 041)."""
    kind, *args = case
    if kind == "even":  # even cadence, random phase, idle first
        dt, = args
        return {"times": _even(rng.uniform(0, dt), dt)}
    if kind == "single":  # one charge sample at 0.3 s per decision
        return {"times": _even(rng.uniform(0.2, 0.3), 0.3)}
    if kind == "jitter":
        dt, jitter = args
        return {"times": _jittered(rng, rng.uniform(0, dt), dt, jitter)}
    if kind == "times":
        times, missing = args
        return {"times": times, "missing": missing}
    if kind == "two":
        return {"two": args}
    if kind == "frames":  # random phase, `count` bridge frames of `seconds` per decision
        seconds, count = args
        dt = seconds * count
        return {"times": _even(rng.uniform(0, dt), dt), "frame_seconds": seconds}
    raise ValueError(kind)


# Every case raised in the reviews of 041, by name: (case, scene limit).
MEG_CASES = {
    "0.1 s, random phase": ("even", 0.1),
    "0.15 s, random phase": ("even", 0.15),
    "0.2 s, random phase": ("even", 0.2),
    "0.3 s, random phase": ("even", 0.3),
    "0.35 s, random phase": ("even", 0.35),
    "0.4 s, random phase": ("even", 0.4),
    "0.3 s, single charge sample": ("single",),
    "0.15 +- 0.05 s jitter": ("jitter", 0.15, 0.05),
    "0.1 +- 0.05 s jitter": ("jitter", 0.1, 0.05),
    "0.1 s, 0.35 s gap before the only sample": ("times", [-0.3, 0.4] + _even(0.5, idle=False), ()),
    "0.1 s, only sample at 0.45 after a 0.5 s gap": ("times", [-0.05, 0.45] + _even(0.55, idle=False), ()),
    "0.1 s, sample at 0.1 then a 0.4 s gap": ("times", [-0.05, 0.1] + _even(0.5, idle=False), ()),
    "0.1 s, 0.3 s decision after two samples": ("times", _even(0.0, hitch_after=1, hitch=0.2), ()),
    "0.1 s, sample at age 0 then a 0.55 s gap": ("times", [-0.1, 0.0] + _even(0.55, idle=False), ()),
    "0.1 s, Meg missing before the only sample": ("times", [-0.05, 0.05] + _even(0.55, idle=False), {0}),
    "0.1 s, Meg missing at 0.15": ("times", _even(0.05), {2}),
    "0.1 s, Meg missing at 0.25": ("times", _even(0.05), {3}),
    "0.1 s then 0.2 s volleys": ("two", 0.1, 0.2),
    "0.1 s then 0.3 s volleys": ("two", 0.1, 0.3),
    "0.1 s, Meg missing during firing": ("times", _even(0.05), {9, 10}),
    "2 frames of 0.0515 s, random phase": ("frames", 0.0515, 2),
    "2 frames of 0.0525 s, random phase": ("frames", 0.0525, 2),
    "2 frames at a 75 ms bridge interval": ("frames", 0.075, 2),
    "4 frames of 0.0525 s, random phase": ("frames", 0.0525, 4),
}


def meg_case_hits(policy_type, name, distances=(250, 600, 900), headings=range(0, 360, 45), seed=41,
                  frame_seconds=None):
    """Total beam hits of a named case over its scenes. `frame_seconds`
    sets the bridge frame length where the case does not."""
    rng = random.Random(seed)
    total = 0
    for distance in distances:
        for heading in headings:
            kwargs = _meg_case(MEG_CASES[name], rng)
            if frame_seconds is not None:
                kwargs.setdefault("frame_seconds", frame_seconds)
            obs = _meg_ring(distance, heading)
            if "two" in kwargs:
                total += _run_meg_two_volleys(policy_type(), obs, *kwargs["two"],
                                              frame_seconds=kwargs.get("frame_seconds", 0.05))[0]
            else:
                total += _run_meg_volley(policy_type(), obs, **kwargs)[0]
    return total


# Limits on hits over the 24 scenes (250, 600 and 900 units, 8 headings),
# at or just above this policy's and never above b8a0d24's in the 0.1 s
# cases. Each comment gives b8a0d24 / 172a2b0 / 10b1b6d / this policy / a
# blind walk east; `python tests/offline_meg_synthetic.py --scenes test`
# prints the full table.
MEG_LIMITS = {
    "0.1 s, random phase": 12,  # 8 / 8 / 8 / 8 / 45
    "0.15 s, random phase": 18,  # 13 / 13 / 13 / 13 / 41
    "0.2 s, random phase": 16,  # 11 / 11 / 11 / 11 / 36
    "0.3 s, random phase": 34,  # 68 / 22 / 30 / 30 / 38
    "0.35 s, random phase": 36,  # 110 / 43 / 31 / 31 / 24
    "0.4 s, random phase": 46,  # 93 / 80 / 42 / 42 / 23
    "0.3 s, single charge sample": 31,  # 139 / 24 / 27 / 27 / 35
    "0.15 +- 0.05 s jitter": 30,  # 39 / 60 / 25 / 25 / 38
    "0.1 +- 0.05 s jitter": 24,  # 113 / 95 / 26 / 19 / 44
    "0.1 s, 0.35 s gap before the only sample": 22,  # 22 / 22 / 13 / 18 / 32
    "0.1 s, only sample at 0.45 after a 0.5 s gap": 24,  # 24 / 24 / 4 / 20 / 44
    "0.1 s, sample at 0.1 then a 0.4 s gap": 8,  # 40 / 1 / 29 / 4 / 39
    "0.1 s, 0.3 s decision after two samples": 36,  # 241 / 31 / 31 / 31 / 42
    "0.1 s, sample at age 0 then a 0.55 s gap": 8,  # 60 / 310 / 47 / 4 / 33
    "0.1 s, Meg missing before the only sample": 16,  # 30 / 235 / 6 / 12 / 34
    "0.1 s, Meg missing at 0.15": 8,  # 68 / 5 / 5 / 5 / 44
    "0.1 s, Meg missing at 0.25": 9,  # 69 / 5 / 6 / 6 / 44
    "0.1 s then 0.2 s volleys": 16,  # 15 / 106 / 12 / 12 / 0 (second volley)
    "0.1 s then 0.3 s volleys": 40,  # 70 / 169 / 34 / 34 / 0 (second volley)
    "0.1 s, Meg missing during firing": 15,  # 324 / 324 / 12 / 11 / 44
    "2 frames of 0.0515 s, random phase": 15,  # 10 / 21 / 29 / 11 / 48
    "2 frames of 0.0525 s, random phase": 15,  # 15 / 10 / 11 / 11 / 45
    "2 frames at a 75 ms bridge interval": 18,  # 13 / 13 / 75 / 13 / 41
    "4 frames of 0.0525 s, random phase": 24,  # 20 / 20 / 20 / 19 / 42
}


@pytest.mark.parametrize("name", list(MEG_CASES))
@pytest.mark.usefixtures("open_view")
def test_meg_beam_is_dodged_in_every_reviewed_case(name):
    # Reviews of b8a0d24, c8116bc and 172a2b0: every estimate of the decision
    # length from her pose ages failed some case (one long decision, a missed
    # observation, a zero-age sample, a cadence change, jitter). The clock now
    # follows the bridge frames the env passes as elapsed_frames.
    assert meg_case_hits(HeuristicPolicy, name) <= MEG_LIMITS[name]


def test_an_early_long_decision_does_not_stretch_the_walk():
    # Review of 10b1b6d: one 8-frame decision early in a room made the upper
    # median 0.4 s, so the next walk check was about 216 units, in every
    # ranged fight. A lasting slowdown still takes over.
    policy = HeuristicPolicy()
    obs = scene((500, 0))
    obs["room"] = {"name": "A_Combat01", "depth": 2, "combat": True}
    obs["enemies"][0].update(id=2, name="LightRangedElite", angle=180)
    for elapsed in (None, 8, 2):
        obs.pop("elapsed_frames", None)
        if elapsed is not None:
            obs["elapsed_frames"] = elapsed
        policy.act(obs)
    assert policy._decision_seconds == pytest.approx(0.1)
    for _ in range(2):
        obs["elapsed_frames"] = 6
        policy.act(obs)
    assert policy._decision_seconds == pytest.approx(0.3)


@pytest.mark.parametrize(("seconds", "frames"), [(0.0515, 2), (0.0525, 2), (0.075, 2), (0.0525, 4)])
def test_seconds_per_frame_are_calibrated_from_pose_ages(seconds, frames):
    # Review of 10b1b6d: a bridge frame is one wait(Interval), which ends on
    # the first render frame after it (live032: 0.0514-0.0525 s), and the
    # interval can be changed. Pose ages give the ratio directly.
    policy = HeuristicPolicy()
    obs = scene((500, 0))
    witch = obs["enemies"][0]
    witch.update(id=2, name="LightRangedElite", angle=180)
    for step in range(6):
        if step:
            obs["elapsed_frames"] = frames
        witch["windup"] = {"name": "EnemyWretchCasterAttackCharge", "ago": round(0.03 + step * frames * seconds, 2)}
        policy.act(obs)
    assert policy.frame_seconds == pytest.approx(seconds, abs=0.0015)
    policy.reset()  # a new room keeps the calibration
    assert policy.frame_seconds == pytest.approx(seconds, abs=0.0015)


def test_meg_lanes_stay_while_she_is_missing_during_firing():
    # Review of 10b1b6d: one observation without Meg dropped every lane of
    # the shots already in flight, and the hero walked into one.
    policy = HeuristicPolicy()
    obs = _meg_ring(600, 0)
    _run_meg_volley(policy, obs, times=_even(0.05)[:12])  # through the fourth tick
    lanes, _ = policy._meg_lanes({"room": obs.get("room")}, [], (obs["hero"]["x"], obs["hero"]["y"]))
    assert lanes


def test_meg_one_long_decision_does_not_stretch_the_walk():
    # Review of c8116bc: a one-off long decision must not size the walk
    # against every ranged threat; a lasting slowdown does within three.
    policy = HeuristicPolicy()
    _run_meg_volley(policy, _meg_ring(400, 0), times=_even(0.0, hitch_after=1, hitch=0.4))
    assert policy._decision_seconds == pytest.approx(0.1)
    _run_meg_volley(policy, _meg_ring(400, 0), times=_even(0.0, 0.3)[:4], elapsed_first=6)
    assert policy._decision_seconds == pytest.approx(0.3)


def test_meg_decision_length_does_not_carry_into_the_next_room():
    # Review of b8a0d24: after Meg at 0.3 s, a Witch fight at 0.1 s kept the
    # 213-unit walk guard instead of 105.
    policy = HeuristicPolicy()
    obs = _meg_ring(400, 0)
    obs["room"] = {"name": "A_Boss01", "depth": 10, "combat": True}
    _run_meg_volley(policy, obs, dt=0.3)
    assert policy._decision_seconds > 0.25
    obs["enemies"][0]["windup"] = None
    policy.act(obs)
    assert policy._decision_seconds > 0.25  # same room: the measurement stands
    witch = scene((500, 0))
    witch["room"] = {"name": "A_PostBoss01", "depth": 11, "combat": True}
    witch["enemies"][0].update(id=2, name="LightRangedElite", angle=180,
                               windup={"name": "EnemyWretchCasterAttackCharge", "ago": 0.1})
    policy.act(witch)
    assert policy._decision_seconds == pytest.approx(0.1)


@pytest.mark.usefixtures("open_view")
def test_meg_beam_without_frames_assumes_the_full_speed_step():
    # Fallback for a raw_obs without elapsed_frames (old logs, the first
    # decision of an episode): 0.1 s per decision, as before round 3.
    hits = sum(_run_meg_volley(HeuristicPolicy(), _meg_ring(distance, heading), frames=False)[0]
               for distance in (250, 600, 900) for heading in range(0, 360, 45))
    assert hits <= 10


def test_swings_at_rooted_meg_between_her_beam_ticks():
    # She is rooted while firing (RootOwnerWhileFiring): swing from the gaps
    # in melee range without standing in the next re-aimed fan.
    hits = presses = 0
    for heading in range(0, 360, 45):
        h, p = _run_meg_volley(HeuristicPolicy(), _meg_ring(200, heading), root=3)
        hits += h
        presses += p
    assert presses >= 30
    assert hits <= 2 * 8


@pytest.mark.usefixtures("open_view")
def test_meg_beam_and_witch_leave_both_lanes_after_a_blocked_step():
    obs = scene((1500, 0), (0, 500))
    meg, witch = obs["enemies"]
    meg.update(id=1, name="Harpy", boss=True, angle=145)
    witch.update(id=2, name="LightRangedElite", angle=90)
    moves = []

    def witch_cue(t):
        if t < 0.15:
            witch["windup"] = {"name": "EnemyWretchCasterAttackCharge", "ago": 0.3 + t}
        else:
            witch["windup"] = None
            witch["firedAgo"] = t - 0.2
            if t < 1.0:
                assert abs(obs["hero"]["x"] - witch["x"]) > 27.5

    hits, _ = _run_meg_volley(HeuristicPolicy(), obs, start_ago=0.3, before=lambda t: witch_cue(t - 0.3),
                              blocked=1, moves=moves)
    assert moves[0] != moves[1]  # the blocked first step is not repeated
    assert hits == 0  # and Meg's re-aimed fans miss while the Witch lane is kept


def test_meg_lunge_can_be_punished_off_the_locked_lane():
    obs = scene((200, 0))
    meg = obs["enemies"][0]
    meg.update(id=1, name="Harpy", boss=True, angle=130)
    policy = HeuristicPolicy()
    buttons = []
    for age in (0.45, 0.55, 0.65, 0.75, None, None, None):
        meg["windup"] = None if age is None else {"name": "FuryLungeCharge", "ago": age}
        action = policy.act(obs)
        buttons.append(action[1])
        _apply_ranged_move(obs, action)
    assert DASH not in buttons
    assert buttons.count(ATTACK) >= 2


def _lunge_box(obs, origin, angle):
    """Hero position in HarpyLunge's frame: along her facing, and across it
    on the +Y side of the offset hitbox (EnemyProjectiles.sjson:6327)."""
    dx, dy = obs["hero"]["x"] - origin[0], obs["hero"]["y"] - origin[1]
    axis = math.radians(angle)
    return dx * math.cos(axis) - dy * math.sin(axis), dx * math.sin(axis) + dy * math.cos(axis)


def _in_lunge_box(obs, origin, angle):
    along, across = _lunge_box(obs, origin, angle)
    return -78 <= along <= 875 and -75 <= across <= 200


@pytest.mark.parametrize("across", [100, 170, -60])
def test_meg_lunge_leaves_the_offset_hitbox(across):
    # Live032: 14 of 18 matched lunge hits were 98-184 units off the lane
    # centre, all on the +Y side; a symmetric 55-unit lane missed them.
    angle = 180.0
    obs = scene()
    axis = math.radians(angle)
    along = 450
    meg = {"id": 1, "name": "Harpy", "boss": True, "angle": angle}
    meg["x"] = 100 - along * math.cos(axis) - across * math.sin(axis)
    meg["y"] = 200 + along * math.sin(axis) - across * math.cos(axis)
    obs["enemies"] = [meg]
    origin = meg["x"], meg["y"]
    assert _in_lunge_box(obs, origin, angle)
    policy = HeuristicPolicy()
    for step in range(12):
        t = step / 10
        meg["windup"] = {"name": "FuryLungeCharge", "ago": t} if t < 0.82 else None
        _apply_ranged_move(obs, policy.act(obs))
        if 0.82 <= t <= 1.12:
            assert not _in_lunge_box(obs, origin, angle), (t, _lunge_box(obs, origin, angle))


@pytest.mark.parametrize("dt", [0.1, 0.2, 0.3])
def test_meg_lunge_lane_stays_guarded_after_an_early_last_charge_sample(dt):
    # Review of 56ba1c7: with only an early sample of the charge (slow
    # decisions or a faster game), the lane must last through the release
    # in game time. Here the hero is beside the box and Meg is in reach.
    angle = 270.0  # facing south (+y)
    obs = scene()
    meg = {"id": 1, "name": "Harpy", "boss": True, "angle": angle, "x": 100 - 120, "y": 200 - 300}
    obs["enemies"] = [meg]
    origin = meg["x"], meg["y"]
    assert not _in_lunge_box(obs, origin, angle)
    policy = HeuristicPolicy()
    t = 0.3
    meg["windup"] = {"name": "FuryLungeCharge", "ago": 0.2}
    policy.act(obs)
    meg["windup"] = {"name": "FuryLungeCharge", "ago": 0.2 + dt}
    obs["elapsed_frames"] = round(dt / 0.05)  # every later decision, as the env adds it
    while t < 1.2:
        _apply_ranged_move(obs, policy.act(obs), stride=540 * dt)
        meg["windup"] = None  # the next sample is after the charge
        if t + dt >= 0.82:
            assert not _in_lunge_box(obs, origin, angle), (t, _lunge_box(obs, origin, angle))
        t += dt


def _run_meg_lunge(policy, obs, dt):
    """Closed loop over one lunge aimed at the hero: the charge pose for
    0.82 s, then she travels 700 units at 3000 units/s. True when the
    hero's swept walk enters the offset box during the release."""
    meg, hero = obs["enemies"][0], obs["hero"]
    angle = meg["angle"]
    origin = meg["x"], meg["y"]
    axis = math.radians(angle)
    t, inside = 0.0, False
    while t < 2.0:
        if t > 0:
            obs["elapsed_frames"] = round(dt / 0.05)  # as the env adds it
        meg["windup"] = {"name": "FuryLungeCharge", "ago": round(t, 3)} if t < 0.82 else None
        if 0.82 <= t < 1.12:
            reach = min(700.0, (t - 0.82 + dt) * 3000)
            meg["x"], meg["y"] = origin[0] + reach * math.cos(axis), origin[1] - reach * math.sin(axis)
        start = hero["x"], hero["y"]
        _apply_ranged_move(obs, policy.act(obs), stride=540 * dt)
        if 0.82 <= t < 1.12 + 1e-9:
            for f in (0.0, 0.5, 1.0):
                probe = {"hero": {"x": start[0] + f * (hero["x"] - start[0]),
                                  "y": start[1] + f * (hero["y"] - start[1])}}
                inside |= _in_lunge_box(probe, origin, angle)
        t += dt
    return inside


@pytest.mark.parametrize("dt", [0.2, 0.3])
def test_meg_lunge_box_is_kept_clear_with_slow_decisions(dt):
    # Review of f5ff6e3: at 0.3 s per decision a 162-unit walk crossed the
    # box past the 105-unit guard (18 of 60 scenes). The walk and its guard
    # now follow the measured decision length.
    entered = [(distance, heading) for distance in (150, 250, 400, 600) for heading in range(0, 360, 30)
               if _run_meg_lunge(HeuristicPolicy(), _meg_ring(distance, heading), dt)]
    assert not entered


def test_meg_lunge_lane_is_released_after_the_release_window():
    # Review of f5ff6e3: the lane did not count down while the pose showed,
    # so it lasted to about 1.9 s and spent dashes on a phantom lane.
    obs = _meg_ring(600, 0)
    policy = HeuristicPolicy()
    held = []
    t = 0.0
    while t < 1.6:
        obs["enemies"][0]["windup"] = {"name": "FuryLungeCharge", "ago": round(t, 3)} if t < 0.82 else None
        policy.act(obs)
        held.append((round(t, 1), policy._meg_lunge is not None))
        t += 0.1
    assert all(on for when, on in held if when <= 1.1), held
    assert not any(on for when, on in held if when >= 1.2), held


def _stone_clearance(obs):
    hero, stone = obs["hero"], obs["enemies"][0]
    dx, dy = hero["x"] - stone["x"], hero["y"] - stone["y"]
    angle = math.atan2(-dy, dx) - math.radians(stone["angle"])
    return math.hypot(dx, dy) * abs(math.sin(math.remainder(angle, math.pi / 4)))


def test_elite_witch_yields_to_approach_after_clearing_volley():
    obs = scene((500, 0))
    witch = obs["enemies"][0]
    witch.update(id=1, name="LightRangedElite", angle=180)
    policy = HeuristicPolicy()
    for tick in range(8):
        if tick < 2:
            witch["windup"] = {"name": "EnemyWretchCasterAttackCharge", "ago": tick * 0.1}
        else:
            witch.pop("windup", None)
            witch["firedAgo"] = (tick - 2) * 0.1
        _apply_ranged_move(obs, policy.act(obs))
    assert obs["hero"]["x"] > 200
    assert abs(200 - obs["hero"]["y"]) >= 27.5


def test_elite_witch_escape_swings_at_faced_target():
    obs = scene((200, 0))
    obs["enemies"][0].update(id=1, name="LightRangedElite", angle=180,
                             windup={"name": "EnemyWretchCasterAttackCharge", "ago": 0})
    move, button, _ = HeuristicPolicy().act(obs)
    assert move in (2, 3, 7, 8)  # out of the side of the lane
    assert button == ATTACK


def test_doomstone_repeat_fire_cues_expire_and_leave_an_opening():
    obs = scene((400, 0))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0)
    policy = HeuristicPolicy(infer_stalls=False)
    reflexes = []
    attacks = 0
    for tick in range(100):
        # The bridge gives fragments and rays the same generic fire cue.
        stone["firedAgo"] = (tick % 9) / 10
        move, button, _ = policy.act(obs)
        reflexes.append(policy.reflex_movement)
        attacks += button == ATTACK
        if tick in (20, 40):
            assert move in (2, 3, 4, 6, 7, 8)  # step off the horizontal spoke
        if tick >= 43:
            _apply_ranged_move(obs, (move, button, 0))
    assert all(reflexes[:43])
    assert not any(reflexes[43:])
    assert obs["hero"]["x"] >= stone["x"] - policy.config.attack_range
    assert attacks > 0

    # The stone turns and starts another volley. Put the hero on its first
    # spoke, outside sword range, to check that the new cue can still step off.
    angle = math.radians(22.5)
    obs["hero"].update(x=stone["x"] + 400 * math.cos(angle),
                       y=stone["y"] - 400 * math.sin(angle), angle=202.5)
    stone["firedAgo"] = 0.2
    policy.act(obs)
    stone.update(angle=22.5, firedAgo=0)
    move, _, _ = policy.act(obs)
    assert move and policy.reflex_movement
    _apply_ranged_move(obs, (move, IDLE, 0))
    assert _stone_clearance(obs) > 20


def test_prefers_unmarked_doomstone_to_a_distant_split_stone():
    obs = scene((420, 0), (0, -380))
    stone, fragment = obs["enemies"]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", boss=False)
    fragment.update(id=2, name="HeavyRangedSplitterFragment")
    assert tuple(HeuristicPolicy().act(obs)) == (1, IDLE, 0)


def test_doomstone_reanchors_when_a_real_volley_arrives_during_a_held_pattern():
    obs = scene((-205, -125), facing=153)
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0)
    policy = HeuristicPolicy()
    for tick in range(4):
        stone["firedAgo"] = tick * 0.1
        _apply_ranged_move(obs, policy.act(obs))
        assert _stone_clearance(obs) >= 50
    hero = obs["hero"]
    stone["angle"] = math.degrees(math.atan2(stone["y"] - hero["y"], hero["x"] - stone["x"]))
    stone["firedAgo"] = 0
    assert _stone_clearance(obs) < 1e-6
    action = policy.act(obs)
    _apply_ranged_move(obs, action)
    assert action[0]
    assert _stone_clearance(obs) >= 20


def test_doomstone_aims_on_the_spot_when_the_turn_would_cross_a_spoke():
    obs = scene((-204, -125))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0)
    policy = HeuristicPolicy()
    for tick in range(5):
        stone["firedAgo"] = tick * 0.1
        assert tuple(policy.act(obs)) == (0, IDLE, 3)
        assert _stone_clearance(obs) >= 50
    # Once the observed hero faces the target, use the safe swing.
    obs["hero"]["angle"] = 135
    assert tuple(policy.act(obs)) == (0, ATTACK, 3)


def test_doomstone_uses_a_clear_gap_to_aim_and_attack_without_walking():
    obs = scene((-204, -125))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0, firedAgo=0, los=True)
    policy = UnstickPolicy(HeuristicPolicy(infer_stalls=False))
    policy._escape = 3
    policy._escape_move = 7
    assert _stone_clearance(obs) >= 50
    assert tuple(policy.act(obs)) == (0, ATTACK, 3)
    assert policy._escape == 0
    stone["firedAgo"] = 0.1
    assert tuple(policy.act(obs)) == (0, IDLE, 3)


def test_doomstone_safe_hold_vetoes_an_armed_unstick_escape():
    obs = scene((-204, -125))
    obs["enemies"][0].update(id=1, name="HeavyRangedSplitterMiniboss", angle=0, firedAgo=0)
    base = HeuristicPolicy(infer_stalls=False)
    policy = UnstickPolicy(base)
    # A southward escape was armed before the volley. Its next step crosses
    # the south-east diagonal spoke, even though the current gap is safe.
    policy._escape = 3
    policy._escape_move = 7
    assert _stone_clearance(obs) >= 50
    assert tuple(policy.act(obs)) == (0, IDLE, 3)
    assert policy._escape == 0
    assert not policy.reflex_movement


def test_doomstone_safe_hold_survives_combat_stall_recovery():
    obs = scene((0, 650))
    obs["room"] = {"name": "TestRoom", "combat": True}
    policy = HeuristicPolicy()
    for _ in range(10):
        assert policy.act(obs)[0] == 7
    obs["enemies"] = scene((-204, -125))["enemies"]
    obs["enemies"][0].update(id=1, name="HeavyRangedSplitterMiniboss", angle=0, firedAgo=0)
    assert policy.act(obs)[0] == 0
    assert policy._stall_origin is not None
    assert not policy.reflex_movement


def test_doomstone_ignores_a_moving_reset_and_guards_a_settled_release():
    obs = scene((400, 0))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    assert policy._splitter_cues
    stone["firedAgo"] = 0.1
    policy.act(obs)

    stone.update(x=560, angle=45, firedAgo=0)
    assert tuple(policy.act(obs)) == (1, IDLE, 0)
    stone["firedAgo"] = 0.1
    assert tuple(policy.act(obs)) == (1, IDLE, 0)
    assert not policy._splitter_cues

    stone["firedAgo"] = 0
    move, _, _ = policy.act(obs)
    assert move and policy.reflex_movement
    _apply_ranged_move(obs, (move, IDLE, 0))
    assert _stone_clearance(obs) > 20


@pytest.mark.parametrize(("tick", "shift", "turn", "keep"), [
    (12, 60, 10, False),
    (12, 60, 0, True),
    (12, 0, 10, True),
    (38, 60, 10, True),
])
def test_doomstone_early_walk_and_turn_expiry_preserves_the_tail(tick, shift, turn, keep):
    obs = scene((400, 0))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0)
    policy = HeuristicPolicy(infer_stalls=False)
    for step in range(tick):
        stone["firedAgo"] = step / 10 if step <= 20 else None
        policy.act(obs)
    assert policy._splitter_cues

    stone.update(x=stone["x"] + shift, angle=turn, firedAgo=tick / 10 if tick <= 20 else None)
    policy.act(obs)
    assert bool(policy._splitter_cues) is keep
    for _ in range(43 - tick):
        stone["firedAgo"] = None
        policy.act(obs)
    assert not policy._splitter_cues


def test_doomstone_can_refire_from_same_pose_after_a_quiet_interval():
    obs = scene((400, 0))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0)
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(52):
        stone["firedAgo"] = (tick % 9 if tick < 36 else tick - 36) / 10
        policy.act(obs)
    assert not policy._splitter_cues

    stone.update(angle=45, firedAgo=0)
    move, _, _ = policy.act(obs)
    assert move and policy.reflex_movement
    _apply_ranged_move(obs, (move, IDLE, 0))
    assert _stone_clearance(obs) > 20


def test_doomstone_uses_a_checked_walk_when_the_direct_approach_crosses_a_spoke():
    obs = scene((240, -330))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=20)
    policy = HeuristicPolicy(infer_stalls=False)
    assert policy.act(obs)[0] == 2

    stone["firedAgo"] = 0
    move, button, _ = policy.act(obs)
    assert (move, button) == (3, IDLE)
    assert policy.reflex_movement
    _apply_ranged_move(obs, (move, button, 0))
    assert _stone_clearance(obs) >= 50
    assert math.dist((obs["hero"]["x"], obs["hero"]["y"]), (stone["x"], stone["y"])) < math.hypot(240, 330)


def test_doomstone_dashes_into_sword_range_when_the_only_approach_walk_crosses_a_spoke():
    obs = scene((690, 60))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=33, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    launch_stone = stone.copy()
    stone.update(x=100, y=-330, firedAgo=0.1)
    # Model failed movement in the other headings while the old ray guard
    # remains active. North crosses a spoke on foot but lands in a safe gap.
    policy._failed_moves = set(range(1, 9)) - {3}
    action = policy.act(obs)
    assert tuple(action[:2]) == (3, DASH)
    assert policy.reflex_movement
    _apply_ranged_move(obs, action)
    assert _stone_clearance({**obs, "enemies": [launch_stone]}) >= 50
    assert math.dist((obs["hero"]["x"], obs["hero"]["y"]), (stone["x"], stone["y"])) <= policy.config.attack_range


def test_doomstone_damage_breaks_out_of_a_believed_safe_gap():
    obs = scene((-205, -125), facing=149)
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0, firedAgo=0)
    policy = HeuristicPolicy()
    policy.act(obs)
    obs["hero"]["hp"] -= 2
    stone["firedAgo"] = 0.1
    move, button, _ = policy.act(obs)
    assert move
    assert button == DASH


def test_two_bombers_escape_and_hold_clear_through_the_cue_lifetime():
    obs = scene((200, 0), (-200, 0))
    for index, enemy in enumerate(obs["enemies"]):
        enemy.update(id=index + 1, name="BloodlessGrenadierElite")
    policy = HeuristicPolicy()
    for tick in range(14):
        for enemy in obs["enemies"]:
            enemy["firedAgo"] = tick / 10
        action = policy.act(obs)
        if tick >= 3:
            assert not action[0]
        _apply_ranged_move(obs, action)
        if tick >= 2:
            for enemy in obs["enemies"]:
                dx = obs["hero"]["x"] - enemy["x"]
                dy = obs["hero"]["y"] - enemy["y"]
                assert math.hypot(dx, dy / 0.58) > 280
    for enemy in obs["enemies"]:
        enemy["firedAgo"] = 1.4
    assert policy.act(obs)[0]
    assert not policy.reflex_movement


def test_joint_witch_brimstone_escape_leaves_both_lines():
    obs = scene((500, 0), (0, 400))
    witch, beam = obs["enemies"]
    witch.update(id=1, name="LightRangedElite", angle=180)
    beam.update(id=2, name="HeavyRanged", angle=90)
    policy = HeuristicPolicy()
    for tick in range(6):
        if tick < 2:
            witch["windup"] = {"name": "EnemyWretchCasterAttackCharge", "ago": tick / 10}
            beam["beamFiredAgo"] = tick / 10
        else:
            witch.pop("windup", None)
            beam.pop("beamFiredAgo", None)
            witch["firedAgo"] = (tick - 2) / 10
        _apply_ranged_move(obs, policy.act(obs))
        if tick >= 4:
            assert abs(obs["hero"]["x"] - 100) >= 100
            assert abs(obs["hero"]["y"] - 200) >= 27.5


def test_clear_witch_lane_yields_to_close_damage_dash():
    obs = scene((20, 0), (500, -120))
    obs["enemies"][1].update(id=1, name="LightRangedElite", angle=180, firedAgo=0)
    policy = HeuristicPolicy()
    policy.act(obs)
    obs["hero"]["hp"] -= 5
    obs["enemies"][1]["firedAgo"] = 0.1
    assert tuple(policy.act(obs)[:2]) == (5, DASH)


def test_released_witch_bolt_allows_approach_outside_the_lane():
    obs = scene((500, -60))
    obs["enemies"][0].update(id=1, name="LightRangedElite", angle=180, firedAgo=0)
    policy = HeuristicPolicy()
    assert tuple(policy.act(obs)[:2]) == (1, IDLE)
    assert policy.ranged_guard_only


def test_elite_witch_guards_a_late_bolt_until_it_passes():
    obs = scene((750, 0))
    witch = obs["enemies"][0]
    witch.update(id=1, name="LightRangedElite", angle=180, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)

    obs["elapsed_frames"] = 2
    for tick in range(1, 12):
        witch["firedAgo"] = tick / 10
        action = policy.act(obs)
    # This bolt still threatens the hero after the old 0.7 s guard.
    assert tuple(action[:2]) in ((3, IDLE), (7, IDLE))

    for tick in range(12, 17):
        witch["firedAgo"] = tick / 10
        action = policy.act(obs)
    # The hero can approach once the bolt has passed.
    assert tuple(action[:2]) == (1, IDLE)


def _late_bolt(hero_distance, ticks, *, gone=False, room=None):
    """A bolt flown straight at the hero; the caster then leaves its spot."""
    obs = scene((hero_distance, 0))
    obs["room"] = {**(obs.get("room") or {}), "name": "A_Combat01"}
    witch = obs["enemies"][0]
    witch.update(id=1, name="LightRangedElite", angle=180, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    obs["elapsed_frames"] = 2
    far = scene((1500, 900))["enemies"][0]
    for tick in range(1, ticks + 1):
        if gone:
            obs["enemies"] = [{**far, "id": 2, "name": "LightMelee"}]  # the witch died
        else:
            witch.update(x=far["x"], y=far["y"], firedAgo=tick / 10)  # it blinked away
        if room and tick == ticks:
            obs["room"] = {**obs["room"], "name": room}
        action = policy.act(obs)
    return policy, action


@pytest.mark.parametrize("gone", [False, True])
def test_a_late_bolt_keeps_its_lane_when_the_caster_moves_or_dies(gone):
    policy, action = _late_bolt(750, 11, gone=gone)
    (zone, _launch), = policy._witch_bolts
    assert zone.origin == (850, 200)  # where it was fired from
    assert tuple(action[:2]) in ((3, IDLE), (7, IDLE))


def test_a_slow_decision_does_not_walk_through_the_bolt():
    """At 0.3 s a decision one step covers 162 units, past the bolt's tail."""
    obs = scene((750, 0))
    witch = obs["enemies"][0]
    witch.update(id=1, name="LightRangedElite", angle=180, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    obs["elapsed_frames"] = 6
    for tick in range(1, 5):
        witch["firedAgo"] = 0.3 * tick
        move = policy.act(obs)[0]
        assert move != 1, tick  # straight at the witch
    assert move in (2, 3, 7, 8)  # out of the side of the lane


def test_space_behind_a_flying_bolt_is_free():
    policy, near = _late_bolt(450, 11)
    assert policy._witch_bolts  # still in flight, past this hero
    assert tuple(near[:2]) not in ((3, IDLE), (7, IDLE))
    policy, _ = _late_bolt(750, 25)
    assert not policy._witch_bolts


def test_a_late_bolt_does_not_follow_the_hero_into_the_next_room():
    policy, _ = _late_bolt(750, 11, room="A_Combat02")
    assert not policy._witch_bolts


def test_unstick_keeps_a_checked_approach_during_a_witch_volley():
    obs = scene((500, -40))
    witch = obs["enemies"][0]
    witch.update(id=1, name="LightRangedElite", angle=180)
    policy = UnstickPolicy(HeuristicPolicy(infer_stalls=False), UnstickConfig(window=3))
    # The same stationary observations ordinarily trigger a north escape.
    for _ in range(3):
        action = policy.act(obs)
    assert action[0] == 3
    for tick in range(4):
        witch["firedAgo"] = tick / 10
        action = policy.act(obs)
        assert tuple(action[:2]) == (1, IDLE)
        _apply_ranged_move(obs, action)
        assert obs["hero"]["y"] == 200


@pytest.mark.parametrize("damage", [False, True])
def test_witch_escape_checks_mapped_wall(damage, monkeypatch):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [{"vertices": [(-500, 140), (700, 140), (700, 175), (-500, 175)]}],
        "gap_polygons": [],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = scene((500, 0))
    obs.update(room={"name": "TestRoom", "depth": 2, "combat": True},
               doors=[{"id": 1, "x": 0, "y": 0}])
    policy = HeuristicPolicy(infer_stalls=False)
    if damage:
        policy.act(obs)
        obs["hero"]["hp"] -= 5
        obs["doors"] = []  # retain the same room alignment during the dash
    obs["enemies"][0].update(id=1, name="LightRangedElite", angle=180,
                             windup={"name": "EnemyWretchCasterAttackCharge", "ago": 0})
    action = policy.act(obs)
    assert action[1] == (DASH if damage else IDLE)
    _apply_ranged_move(obs, action)
    assert obs["hero"]["y"] > 200


def test_ranged_stall_survives_threat_set_change():
    obs = scene((500, 0), (700, 0))
    witch, second = obs["enemies"]
    for i, enemy in enumerate(obs["enemies"]):
        enemy.update(id=i, name="LightRangedElite", angle=180)
    policy = HeuristicPolicy()
    witch["firedAgo"] = 0
    first = policy.act(obs)[0]
    assert first in (3, 7)
    witch["firedAgo"] = 0.1
    action = policy.act(obs)
    assert action[0] == (7 if first == 3 else 3)
    _apply_ranged_move(obs, action, stride=10)
    witch["firedAgo"] = 0.2
    second["firedAgo"] = 0
    policy.act(obs)
    assert first in policy._failed_moves


def test_doomstone_fragment_reset_keeps_older_ray_until_expiry():
    obs = scene((400, 0))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0)
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(4):
        stone["firedAgo"] = tick / 10
        policy.act(obs)
    stone.update(firedAgo=0, angle=22.5)
    for tick in range(2):
        stone["firedAgo"] = tick / 10
        _apply_ranged_move(obs, policy.act(obs))
    assert abs(obs["hero"]["y"] - 200) >= 50
    for tick in range(2, 41):
        stone["firedAgo"] = tick / 10 if tick <= 20 else None
        policy.act(obs)
    obs["hero"].update(x=100, y=200, angle=0)
    assert policy.act(obs)[0] == 1  # the vertical clearance is no longer required


def test_bomber_lob_outside_cluster_selection_range_keeps_approaching():
    obs = scene((325, 0))
    obs["enemies"][0].update(id=1, name="BloodlessGrenadierElite", firedAgo=0)
    policy = HeuristicPolicy()
    assert tuple(policy.act(obs)[:2]) == (1, IDLE)
    assert not policy.reflex_movement


def test_ranged_escape_avoids_visible_lava_tile():
    obs = scene((500, 0))
    obs["enemies"][0].update(id=1, name="LightRangedElite", angle=180,
                             windup={"name": "EnemyWretchCasterAttackCharge", "ago": 0})
    obs["traps"] = [{"name": "LavaTile", "x": 100, "y": 0}]
    action = HeuristicPolicy().act(obs)
    _apply_ranged_move(obs, action)
    assert obs["hero"]["y"] > 200


def test_fully_blocked_doomstone_escape_falls_back_to_a_swing():
    obs = scene((200, 0))
    obs["enemies"][0].update(id=1, name="HeavyRangedSplitterMiniboss", angle=0, firedAgo=0)
    obs["traps"] = [{"name": "LavaTile", "x": 100 + x, "y": 200 + y}
                    for x, y in ((100, 0), (-100, 0), (0, -100), (0, 100))]
    _, button, _ = HeuristicPolicy().act(obs)
    assert button == ATTACK


def test_close_elite_bomber_keeps_the_drawn_lob_reflex_after_release():
    obs = scene((203, 0))
    bomber = obs["enemies"][0]
    bomber.update(id=1, name="BloodlessGrenadierElite")
    policy = HeuristicPolicy(infer_stalls=False)
    ordinary = HeuristicPolicy(infer_stalls=False)
    for tick in range(9):
        if tick == 0:
            bomber["windup"] = {"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0}
        else:
            bomber.pop("windup", None)
            bomber["firedAgo"] = (tick - 2) / 10 if tick >= 2 else None
            if tick == 2:
                obs["hero"].update(x=100, y=200, angle=0)
        normal_obs = {**obs, "enemies": [{**bomber, "name": "BloodlessGrenadier"}]}
        action = policy.act(obs)
        np.testing.assert_array_equal(action, ordinary.act(normal_obs))
        if tick != 0:
            _apply_ranged_move(obs, action)


@pytest.mark.parametrize("first_age", [0.0, 0.1])
def test_bomber_fire_outside_selection_range_stays_unclassified_after_approach(first_age):
    obs = scene((325, 0))
    bomber = obs["enemies"][0]
    bomber.update(id=1, name="BloodlessGrenadierElite", firedAgo=0.5 if first_age else 0)
    policy = HeuristicPolicy(infer_stalls=False)
    _apply_ranged_move(obs, policy.act(obs))
    bomber["firedAgo"] = 0.1
    assert tuple(policy.act(obs)[:2]) == (1, IDLE)
    assert not policy.reflex_movement


def _set_combat_walls(obs, monkeypatch, walls):
    grid = planner.RoomGrid({
        "anchors": {"1": (0, 0)},
        "blocking_polygons": [{"vertices": vertices} for vertices in walls],
        "gap_polygons": [],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs.update(room={"name": "TestRoom", "depth": 2, "combat": True},
               doors=[{"id": 1, "x": 0, "y": 0}])
    return grid


def test_doomstone_holds_in_a_terrain_blocked_spoke(monkeypatch):
    obs = scene((270, -15))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0)
    _set_combat_walls(obs, monkeypatch, [
        [(-500, 150), (800, 150), (800, 175), (-500, 175)],
        [(-500, 225), (800, 225), (800, 250), (-500, 250)],
    ])
    policy = HeuristicPolicy(infer_stalls=False)
    initial = _stone_clearance(obs)
    for tick in range(6):
        stone["firedAgo"] = tick / 10
        action = policy.act(obs)
        assert action[0] == 0
        _apply_ranged_move(obs, action)
        assert _stone_clearance(obs) >= initial


def test_meg_orbit_cannot_replace_checked_witch_step():
    obs = scene((650, 0), (350, -40))
    meg, witch = obs["enemies"]
    meg.update(id=1, name="Harpy", boss=True,
               windup={"name": "FuryBeamCharge", "ago": 0})
    witch.update(id=2, name="LightRangedElite", angle=180)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)  # arm the orbit, then observe the Witch's released bolt
    meg.pop("windup")
    for tick in range(4):
        witch["firedAgo"] = tick / 10
        action = policy.act(obs)
        _apply_ranged_move(obs, action)
        assert abs(obs["hero"]["y"] - witch["y"]) >= 27.5
    assert obs["hero"]["x"] > 100


def test_close_damage_dash_tries_a_terrain_clear_alternative(monkeypatch):
    obs = scene((20, 0), (500, -150))
    witch = obs["enemies"][1]
    witch.update(id=2, name="LightRangedElite", angle=180, firedAgo=0)
    grid = _set_combat_walls(obs, monkeypatch, [
        [(40, 195), (70, 195), (70, 205), (40, 205)],
    ])
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    obs["hero"]["hp"] -= 5
    witch["firedAgo"] = 0.1
    action = policy.act(obs)
    assert action[1] == DASH
    assert action[0] == 7  # the west and west-diagonal dashes fail the wall check
    _apply_ranged_move(obs, action)
    end = (obs["hero"]["x"], obs["hero"]["y"])
    assert grid.terrain_step_clear((100, 200), end)
    assert abs(end[1] - witch["y"]) >= 27.5


def test_doomstone_dashes_when_the_only_walk_would_deepen_exposure(monkeypatch):
    obs = scene((60, -30))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=0, firedAgo=0)
    _set_combat_walls(obs, monkeypatch, [
        [(-500, 150), (800, 150), (800, 175), (-500, 175)],
        [(-500, 225), (800, 225), (800, 250), (-500, 250)],
        [(40, 150), (75, 150), (75, 250), (40, 250)],
    ])
    policy = HeuristicPolicy(infer_stalls=False)
    initial = _stone_clearance(obs)
    action = policy.act(obs)
    assert tuple(action[:2]) == (1, DASH)
    _apply_ranged_move(obs, action)
    assert _stone_clearance(obs) > initial
    for tick in range(1, 4):
        stone["firedAgo"] = tick / 10
        action = policy.act(obs)
        _apply_ranged_move(obs, action)
        assert _stone_clearance(obs) >= initial


def test_moving_bomber_fire_does_not_start_a_stationary_cluster():
    obs = scene((260, 0))
    bomber = obs["enemies"][0]
    bomber.update(id=1, name="BloodlessGrenadierElite", firedAgo=0.5)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    bomber.update(x=300, firedAgo=0)
    for tick in range(3):
        bomber["firedAgo"] = tick / 10
        action = policy.act(obs)
        assert action[1] == (ATTACK if tick == 0 else IDLE)
        assert not policy.reflex_movement
        _apply_ranged_move(obs, action)


def test_bomber_cluster_uses_windup_range_when_hero_retreats_before_release():
    obs = scene()
    bomber = {"id": 1, "name": "BloodlessGrenadierElite", "x": 4240.7, "y": 8338.4}
    obs["enemies"] = [bomber]
    policy = HeuristicPolicy(infer_stalls=False)
    # Stationary live032 Bomber before the release at 1795936877.562.
    for x, y, age in ((3996, 8182, 1.58), (3996, 8182, 1.68), (3980, 8185.3, 1.74),
                      (3961.4, 8189.2, 1.80)):
        obs["hero"].update(x=x, y=y, angle=333.4)
        bomber.update(firedAgo=age, angle=134.9)
        policy.act(obs)
    obs["hero"].update(x=3947.7, y=8192.1)
    bomber["angle"] = 172.2
    for age in (0.04, 0.14, 0.24, 0.34):
        bomber["firedAgo"] = age
        _apply_ranged_move(obs, policy.act(obs))
        assert math.hypot(obs["hero"]["x"] - bomber["x"],
                          (obs["hero"]["y"] - bomber["y"]) / 0.58) > 280
    assert policy.reflex_movement


def test_bomber_lob_windup_sidestep_stays_clear_of_released_witch_bolt():
    obs = scene((660, 30), (300, -80))
    bomber, witch = obs["enemies"]
    bomber.update(id=1, name="BloodlessGrenadierElite",
                  windup={"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0})
    witch.update(id=2, name="LightRangedElite", angle=180, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(3):
        bomber["windup"]["ago"] = witch["firedAgo"] = tick / 10
        action = policy.act(obs)
        assert action[0]
        _apply_ranged_move(obs, action)
        assert abs(obs["hero"]["y"] - witch["y"]) > 27.5


@pytest.mark.parametrize(("enemy_name", "pose", "distance", "witch_position", "witch_angle", "radius"), [
    ("BloodlessGrenadier", "Enemy_BloodlessGrenadierSelfDestruct_Charge", 150, (-200, 0), 180, 340),
    ("Thug", "EnemyWretchThugAttackCharge", 150, (400, 225), 180, None),
    ("Harpy", "FuryWhipWhirlCharge", 400, (-500, 50), 8, 550),
])
def test_windup_replacement_still_escapes_its_attacker(
    enemy_name, pose, distance, witch_position, witch_angle, radius,
):
    obs = scene((distance, 0), witch_position)
    enemy, witch = obs["enemies"]
    enemy.update(id=1, name=enemy_name, angle=180, boss=enemy_name == "Harpy",
                 windup={"name": pose, "ago": 0})
    witch.update(id=2, name="LightRangedElite", angle=witch_angle, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert action[1] == DASH
    _apply_ranged_move(obs, action)
    hero = obs["hero"]
    assert hero["x"] <= 100
    if radius is not None:
        assert math.hypot(hero["x"] - enemy["x"], hero["y"] - enemy["y"]) >= radius
    else:
        assert abs(hero["y"] - enemy["y"]) >= 55
    radians = math.radians(witch_angle)
    lane_gap = ((hero["x"] - witch["x"]) * math.sin(radians)
                + (hero["y"] - witch["y"]) * math.cos(radians))
    assert abs(lane_gap) >= 27.5
    enemy.pop("windup")
    witch["firedAgo"] = 0.1
    _apply_ranged_move(obs, policy.act(obs))


def test_lava_replacement_keeps_moving_towards_entry_side():
    obs = scene((150, 0), (-200, 0))
    enemy, witch = obs["enemies"]
    enemy.update(id=1, name="Thug")
    witch.update(id=2, name="LightRangedElite", angle=180, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    # The hero's facing is east and no displacement establishes an entry
    # vector. West is the backtrack, but the released bolt blocks that dash.
    obs["hero"]["lava"] = True
    witch["firedAgo"] = 0.1
    action = policy.act(obs)
    assert action[1] == DASH
    _apply_ranged_move(obs, action)
    assert obs["hero"]["x"] < 100
    assert abs(obs["hero"]["y"] - witch["y"]) >= 27.5


def test_cue_escape_off_the_walkable_grid_does_not_hold(monkeypatch):
    obs = scene((500, 0))
    witch = obs["enemies"][0]
    witch.update(id=1, name="LightRangedElite", angle=180, firedAgo=0)
    # A door-aligned map can still put the hero inside an obstructed cell.
    _set_combat_walls(obs, monkeypatch, [
        [(-100, 0), (300, 0), (300, 400), (-100, 400)],
    ])
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert action[0]
    assert not policy.ranged_guard_only
    _apply_ranged_move(obs, action)
    assert obs["hero"]["y"] != 200


def test_overlapping_doomstone_gaps_allow_small_worst_gap_tradeoff():
    obs = scene((154, 109), (-358, -87))
    for index, (stone, angle) in enumerate(zip(obs["enemies"], (201, 83))):
        stone.update(id=index, name="HeavyRangedSplitterMiniboss", angle=angle, firedAgo=0)
    policy = HeuristicPolicy(infer_stalls=False)
    before = sorted(min(50, _stone_clearance({**obs, "enemies": [stone]})) for stone in obs["enemies"])
    action = policy.act(obs)
    assert action[0] and action[1] != DASH
    _apply_ranged_move(obs, action)
    after = sorted(min(50, _stone_clearance({**obs, "enemies": [stone]})) for stone in obs["enemies"])
    assert before[0] - 2.5 <= after[0] < before[0]
    assert after[1] > before[1]


def test_stalled_combat_can_dash_on_a_failed_heading_to_escape_windup(monkeypatch):
    obs = scene((150, 0))
    obs["room"] = {"name": "TestRoom", "combat": True}
    policy = HeuristicPolicy()
    # Both lateral headings failed before the visible wind-up began.
    walks = iter([3, 7] * 5)
    with monkeypatch.context() as frozen:
        frozen.setattr(policy, "_choose", lambda *_: (next(walks), IDLE, 0))
        for _ in range(10):
            policy.act(obs)

    obs["enemies"][0].update(id=1, name="HeavyMelee",
                             windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.1})
    move, button, aim = policy.act(obs)
    assert button == DASH and move in (3, 7) and aim == 0


def test_stalled_combat_keeps_the_close_damage_dash(monkeypatch):
    # Codex review of f2eeedb: recovery turned the damage dash into a walk.
    obs = scene((150, 0), hp=50)
    obs["room"] = {"name": "TestRoom", "combat": True}
    policy = HeuristicPolicy()
    walks = iter([3, 7] * 6)
    with monkeypatch.context() as frozen:
        frozen.setattr(policy, "_choose", lambda *_: (next(walks), IDLE, 0))
        for _ in range(12):
            policy.act(obs)
    assert policy._stall_origin is not None

    hit = scene((90, 0), hp=40)
    hit["room"] = obs["room"]
    hit["enemies"][0].update(id=1, name="HeavyMelee")
    move, button, _ = policy.act(hit)
    assert button == DASH and move == 5


def test_stalled_combat_damage_dash_never_enters_a_mapped_pit(monkeypatch):
    # Codex review of 6697086: the kept dash skipped the mapped-pit check.
    obs = scene((150, 0), hp=50)
    grid = _set_combat_walls(obs, monkeypatch, [])
    grid.geometry["gap_polygons"] = [{"vertices": [(-400, 100), (60, 100), (60, 300), (-400, 300)]}]
    pit = planner.RoomGrid(grid.geometry)
    monkeypatch.setattr(planner, "load", lambda room: pit)
    policy = HeuristicPolicy()
    walks = iter([3, 7] * 6)
    with monkeypatch.context() as frozen:
        frozen.setattr(policy, "_choose", lambda *_: (next(walks), IDLE, 0))
        for _ in range(12):
            policy.act(obs)
    assert policy._stall_origin is not None

    hit = scene((90, 0), hp=40)
    hit.update(room=obs["room"], doors=obs["doors"])
    hit["enemies"][0].update(id=1, name="HeavyMelee")
    move, button, _ = policy.act(hit)
    assert not (button == DASH and move == 5)


def test_stalled_combat_keeps_the_vetted_doomstone_gap_tradeoff():
    obs = scene((0, 650))
    obs["room"] = {"name": "TestRoom", "combat": True}
    policy = HeuristicPolicy()
    for _ in range(10):
        assert policy.act(obs)[0] == 7

    obs["enemies"] = scene((154, 109), (-358, -87))["enemies"]
    for index, (stone, angle) in enumerate(zip(obs["enemies"], (201, 83))):
        stone.update(id=index, name="HeavyRangedSplitterMiniboss", angle=angle, firedAgo=0)
    np.testing.assert_array_equal(policy.act(obs), [1, ATTACK, 7])


def test_off_grid_fallback_never_walks_into_a_mapped_pit(monkeypatch):
    # Fresh Codex review of f49c3a7: with walls east, west and south and a
    # mapped gap north, every terrain check failed and the fallback walked
    # north into the gap. The fallback ignores wall clearance but not pits.
    obs = scene((500, 0))
    witch = obs["enemies"][0]
    witch.update(id=1, name="LightRangedElite", angle=180, firedAgo=0)
    grid = _set_combat_walls(obs, monkeypatch, [
        [(130, 0), (220, 0), (220, 400), (130, 400)],
        [(-20, 0), (70, 0), (70, 400), (-20, 400)],
        [(-20, 230), (220, 230), (220, 400), (-20, 400)],
    ])
    gap = [(-20, 40), (220, 40), (220, 172), (-20, 172)]
    grid.geometry["gap_polygons"] = [{"vertices": gap}]
    pit = planner.RoomGrid(grid.geometry)
    monkeypatch.setattr(planner, "load", lambda room: pit)
    policy = HeuristicPolicy(infer_stalls=False)
    start = (obs["hero"]["x"], obs["hero"]["y"])
    action = policy.act(obs)
    _apply_ranged_move(obs, action)
    end = (obs["hero"]["x"], obs["hero"]["y"])
    assert not any(pit._intersecting_polygons(start, end, kind="gap"))


def test_gap_step_clear_keeps_hero_width_and_lets_him_leave_a_pit():
    # Review of 9c88ed2: a centreline test missed a pit edge 10 units off the
    # path, and every heading failed for a hero whose centre was in a gap.
    from agent.policy.heuristic import gap_step_clear
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [],
                             "gap_polygons": [{"vertices": [(110, 0), (300, 0), (300, 170), (110, 170)]}]})
    assert not gap_step_clear(grid, (100, 200), (100, 95))      # hero width clips the pit edge
    assert gap_step_clear(grid, (60, 200), (60, 95))            # 50 off the edge: clear
    inside = (150, 100)
    assert gap_step_clear(grid, inside, (40, 100))              # moving out of the pit
    assert not gap_step_clear(grid, inside, (250, 100))         # deeper in


def test_unstick_does_not_rotate_into_a_vetoed_pit():
    # Review of 9c88ed2: after six stationary decisions Unstick rotated a
    # checked east walk to north, into the pit.
    import numpy as np
    from agent.policy import UnstickPolicy

    class Base:
        reflex_movement = False

        def reset(self):
            pass

        def act(self, obs):
            return np.array([1, 0, 0])

        def movement_allowed(self, move):
            return move not in (3,)  # north (sector 2 -> move 3) leads into the pit

    policy = UnstickPolicy(Base())
    obs = {"hero": {"x": 100.0, "y": 200.0}}
    moves = [int(policy.act(obs)[0]) for _ in range(12)]
    assert 3 not in moves


def test_gap_step_clear_rejects_crossing_a_pit_it_starts_beside():
    # Review of 2be8ac7: from 10 units off a pit, a step across the whole pit
    # ended further away and passed the overlap exception.
    from agent.policy.heuristic import gap_step_clear
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [],
                             "gap_polygons": [{"vertices": [(110, 0), (300, 0), (300, 200), (110, 200)]}]})
    assert not gap_step_clear(grid, (100, 100), (350, 100))
    assert gap_step_clear(grid, (100, 100), (40, 100))


def test_unstick_rechecks_each_escape_step_against_the_veto():
    # Review of 2be8ac7: later escape steps reused a heading the veto rejected.
    import numpy as np
    from agent.policy import UnstickPolicy
    state = {"y": 200.0}

    class Base:
        reflex_movement = False

        def reset(self):
            pass

        def act(self, obs):
            return np.array([1, 0, 0])

        def movement_allowed(self, move):
            # North is always a pit; south is clear at first, then leads into one.
            return move != 3 and not (move == 7 and state["y"] >= 250)

    policy = UnstickPolicy(Base())
    sent = []
    for _ in range(20):
        move = int(policy.act({"hero": {"x": 100.0, "y": state["y"]}})[0])
        sent.append((move, state["y"]))
        if move == 7:
            state["y"] += 54
    assert any(move == 7 for move, _ in sent)  # the escape did go south
    assert all(not (move == 7 and y >= 250) for move, y in sent)


def test_gap_step_clear_rejects_crossing_from_just_inside_a_pit():
    # Review of 06b9254: from 5 units inside a pit's west edge, a step east
    # across the pit passed because distance reads 0 everywhere inside.
    from agent.policy.heuristic import gap_step_clear
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [],
                             "gap_polygons": [{"vertices": [(110, 0), (170, 0), (170, 200), (110, 200)]}]})
    assert not gap_step_clear(grid, (115, 100), (220, 100))
    assert gap_step_clear(grid, (115, 100), (40, 100))


def test_gap_step_clear_catches_a_thin_pit_between_samples():
    # Review of 43a8bbe: an 11-sample test missed a 10-unit-wide pit.
    from agent.policy.heuristic import gap_step_clear
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [],
                             "gap_polygons": [{"vertices": [(110, 0), (120, 0), (120, 200), (110, 200)]}]})
    assert not gap_step_clear(grid, (114, 100), (219, 100))


def _asphodel_lava_scene(monkeypatch, obs, tiles):
    geometry = {
        "room": "B_Test",
        "blocking_polygons": [],
        "gap_polygons": [],
        "lava_polygons": [
            {"id": i, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}
            for i, (left, top, right, bottom) in enumerate(tiles)
        ],
        "landmarks": {1: ("BreakableAsphodel", -800, -800)},
    }
    grid = planner.RoomGrid(geometry)
    monkeypatch.setattr(planner, "load", lambda room: grid)
    # No door anchor yet, as during combat.
    obs.update(room={"name": "B_Test", "depth": 18, "combat": True},
               breakables=[{"id": 1, "name": "BreakableAsphodel", "x": -800, "y": -800}])
    return obs


def test_combat_walks_around_visible_lava_over_consecutive_decisions(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((700, 0)), [(170, 165, 370, 235)])
    policy = UnstickPolicy(HeuristicPolicy(infer_stalls=False))
    for _ in range(8):
        previous = (obs["hero"]["x"], obs["hero"]["y"])
        _apply_ranged_move(obs, policy.act(obs))
        current = (obs["hero"]["x"], obs["hero"]["y"])
        for i in range(11):
            x, y = (a + (b - a) * i / 10 for a, b in zip(previous, current))
            assert not (170 <= x <= 370 and 165 <= y <= 235)
    assert obs["hero"]["x"] > 370


def test_adjacent_bomber_retreat_turns_away_from_lava(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((80, 0)), [(40, 185, 65, 215)])
    obs["enemies"][0].update(id=1, name="BloodlessGrenadierElite", firedAgo=0.20)
    policy = HeuristicPolicy(infer_stalls=False)

    move, button, aim = policy.act(obs)
    assert (button, aim) == (ATTACK, 0)
    assert not policy.movement_allowed(5)  # the direct retreat crosses lava
    assert move and policy.movement_allowed(move)
    assert combat_direction(move - 1)[0] < 0


@pytest.mark.parametrize("ammo", [0, 1], ids=["walk", "moving-cast"])
def test_recent_mapped_lava_contact_deflects_side_approach_and_keeps_cast(monkeypatch, ammo):
    obs = _asphodel_lava_scene(monkeypatch, scene((400, -22), ammo=ammo), [(105, 210, 115, 250)])
    obs["room"]["name"] = "B_Combat01"
    # The eastward path misses the old 35-unit contact buffer by 17 units.
    dry_pose = {**obs["hero"], "y": 160}
    dry_obs = {**obs, "hero": dry_pose}
    button = CAST if ammo else IDLE
    np.testing.assert_array_equal(HeuristicPolicy(infer_stalls=False).act(dry_obs), [1, button, 0])

    policy = UnstickPolicy(HeuristicPolicy(infer_stalls=False))
    obs["hero"].update(x=112, y=212)
    assert policy.act(obs)[0] != 0
    assert policy.base._leaving_lava
    np.testing.assert_array_equal(policy.act(dry_obs), [2, button, 0])
    assert not policy.base.movement_allowed(1)
    assert policy.base.movement_allowed(2)
    assert policy.reflex_movement

    # The same motion is available again after the short contact window.
    moves = [policy.act(dry_obs)[0] for _ in range(12)]
    assert moves[-1] == 1


def test_stall_recovery_tries_another_heading_clear_of_recent_lava(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((400, -22)), [(105, 210, 115, 250)])
    obs["room"]["name"] = "B_Combat01"
    policy = HeuristicPolicy()
    obs["hero"].update(x=112, y=212)
    policy.act(obs)
    assert policy._leaving_lava

    obs["hero"].update(x=100, y=160)
    # Reproduce a stalled pose whose previously chosen escape heads east,
    # over dry terrain but towards the recent contact.
    policy._stall_origin = (100, 160)
    policy._previous_position = policy._stall_origin
    policy._escape_heading = 1
    move, button, aim = policy.act(obs)

    assert not policy.movement_allowed(1)
    assert (button, aim) == (IDLE, 0)
    assert move not in (0, 1) and policy.movement_allowed(move)
    assert move == policy._escape_heading and policy.approach_pulse


def test_lava_escape_rechecks_shortest_bank_across_a_tile_seam(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((620, 0), facing=270),
                               [(-350, 90, 500, 220), (-350, 220, 500, 850)])
    policy = HeuristicPolicy(infer_stalls=False)
    # Moving north to the boundary takes several slowed steps. The vignette
    # is absent on entry and lingers after leaving, as seen in live032.
    obs["hero"]["y"] = 245
    policy._dash_wait = 10  # the preceding dash put him on lava
    for tick in range(7):
        obs["hero"]["lava"] = tick > 0
        action = policy.act(obs)
        assert tuple(action[:2]) == (3, IDLE)
        _apply_ranged_move(obs, action, stride=25)
    assert obs["hero"]["y"] == 70
    for _ in range(3):
        _apply_ranged_move(obs, policy.act(obs))
        assert obs["hero"]["y"] < 90


def test_asphodel_route_retries_another_crusher_after_corner_loop(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((0, -675), (-1200, 580), ammo=3),
                               [(-90, -150, 150, 100)])
    for object_id, enemy in enumerate(obs["enemies"], 2):
        enemy.update(id=object_id, name="CrusherUnit")
    policy = HeuristicPolicy()
    # Replay the repeated lateral motion at a lava corner. Every walk is
    # guarded but none puts the northern Crusher in range.
    for tick in range(24):
        obs["hero"].update(x=100 + (tick % 3 - 1) * 45, y=200 + tick % 2 * 35)
        action = policy.act(obs)
        if action[2] == 5:
            break
    assert action[2] == 5
    # Once the alternate route reaches clear cast range, engage that Crusher.
    obs["hero"].update(x=-640, y=580)
    assert policy.act(obs)[1] == CAST


def test_lava_vignette_on_mapped_dry_floor_sustains_escape(monkeypatch):
    from agent.env.navigation import Navigator

    obs = _asphodel_lava_scene(monkeypatch, scene((0, -675)), [(-300, 100, 65, 350)])
    obs["enemies"][0].update(id=2, name="CrusherUnit")
    policy = UnstickPolicy(HeuristicPolicy())
    nav = Navigator({}, {})
    obs["hero"].update(x=140, angle=180)
    policy.act(obs)
    obs["hero"].update(x=100, lava=True)
    obs["breakables"].append({"id": 2, "name": "LavaSplash", "x": -190, "y": 200})
    action = policy.act(obs)
    assert tuple(nav.adjust(action, obs, paused=policy.reflex_movement)[:2]) == (1, DASH)
    # The emitter goes away after firing, but the visible contact cue lasts.
    obs["breakables"].pop()
    obs["hero"]["x"] = 200
    action = policy.act(obs)
    assert policy.base._unmapped_lava_heading == 1
    assert tuple(nav.adjust(action, obs, paused=True)[:2]) == (1, IDLE)
    # 300 units from the touch the hero stands on dry ground (live082).
    obs["hero"]["x"] = 400
    policy.act(obs)
    assert policy.base._unmapped_lava_heading is None


def test_a_new_burn_restarts_the_unmapped_lava_escape(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((0, -675)), [(-300, 100, 65, 350)])
    obs["enemies"][0].update(id=2, name="CrusherUnit")
    obs["room"]["name"] = "B_Combat01"
    policy = HeuristicPolicy()
    obs["hero"].update(x=100, lava=True, hp=40)
    policy.act(obs)
    obs["hero"]["x"] = 400
    policy.act(obs)
    assert policy._unmapped_lava_heading is None
    obs["hero"]["x"] = 200  # back inside the limit with the vignette still drawn: still over
    policy.act(obs)
    assert policy._unmapped_lava_heading is None
    for _ in range(6):
        policy.act(obs)
    # One loss beside a skull that has just struck is its hit, not a burn.
    skull = {"id": 9, "name": "SwarmerElite", "x": 420, "y": 200, "firedAgo": 0.05, "hpFrac": 1}
    obs["enemies"].append(skull)
    obs["hero"].update(x=400, hp=37)
    policy.act(obs)
    assert policy._unmapped_lava_heading is None
    obs["hero"]["hp"] = 36  # a second loss 0.1 s later ticks like lava
    policy.act(obs)
    assert policy._unmapped_lava_heading is not None
    obs["enemies"].remove(skull)
    obs["hero"]["x"] = 700
    for _ in range(6):
        policy.act(obs)
    assert policy._unmapped_lava_heading is None
    obs["hero"]["hp"] = 34  # nobody near
    policy.act(obs)
    assert policy._unmapped_lava_heading is not None
    assert policy._recent_lava_contact[0] == (700, 200)


def test_crusher_retry_cycles_through_three_peers(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((750, 0), (0, -850), (-950, 0)),
                               [(-90, -150, 150, 100)])
    for object_id, enemy in enumerate(obs["enemies"], 2):
        enemy.update(id=object_id, name="CrusherUnit")
    policy = HeuristicPolicy()
    monkeypatch.setattr(policy._combat_approach, "move", lambda *args, **kwargs: 1)
    aims = []
    for tick in range(90):
        obs["hero"]["y"] = 200 + 10 * (tick % 2)
        aim = policy.act(obs)[2]
        if not aims or aim != aims[-1]:
            aims.append(aim)
    assert aims[:4] == [0, 2, 4, 0]


@pytest.mark.parametrize("ammo, clear", [(0, True), (3, False)])
def test_crusher_cast_range_keeps_retry_when_attack_is_unavailable(monkeypatch, ammo, clear):
    obs = _asphodel_lava_scene(monkeypatch, scene((750, 0), (0, -850), ammo=ammo),
                               [(-90, -150, 150, 100)])
    for object_id, enemy in enumerate(obs["enemies"], 2):
        enemy.update(id=object_id, name="CrusherUnit")
    policy = HeuristicPolicy()
    monkeypatch.setattr(policy._combat_approach, "move", lambda *args, **kwargs: 1)
    monkeypatch.setattr(policy, "_adjacent_attack_clear", lambda *args: clear)
    for tick in range(18):
        obs["hero"]["y"] = 200 + 10 * (tick % 2)
        action = policy.act(obs)
    assert action[2] == 2
    obs["hero"]["x"] = 380  # primary is within cast range, but no usable cast
    assert policy.act(obs)[2] == 2
    obs["hero"]["castAmmo"] = 3
    monkeypatch.setattr(policy, "_adjacent_attack_clear", lambda *args: True)
    assert policy.act(obs)[2] == 0


def test_crusher_retry_counts_progress_along_a_detour(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((750, 0), (0, -850)),
                               [(-90, -150, 150, 100)])
    for object_id, enemy in enumerate(obs["enemies"], 2):
        enemy.update(id=object_id, name="CrusherUnit")
    policy = HeuristicPolicy()
    approach = policy._combat_approach

    def move(current, position, enemy, *args, **kwargs):
        visit, grid, (_, mirror) = approach.terrain_view(current)
        approach._route_key = (visit, grid, mirror), (enemy["id"], enemy["name"]), None, ()
        approach._legs = [planner.Leg((100, 800))]
        return 7

    monkeypatch.setattr(approach, "move", move)
    for tick in range(24):
        obs["hero"]["y"] = 200 + 12 * tick
        assert policy.act(obs)[2] == 0


@pytest.mark.parametrize("hazard", ["fuse", "lob"])
def test_visible_blast_takes_priority_over_unmapped_lava(monkeypatch, hazard):
    def decide(vignette):
        obs = _asphodel_lava_scene(monkeypatch, scene((200, 0)), [(1000, 0, 1300, 400)])
        policy = HeuristicPolicy(infer_stalls=False)
        if hazard == "lob":
            bomber = obs["enemies"][0]
            bomber.update(id=2, name="BloodlessGrenadier",
                          windup={"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0.1})
            policy.act(obs)
            del bomber["windup"]
            bomber["firedAgo"] = 0
        else:
            obs["traps"] = [{"id": 3, "name": "BlastCubeFused", "x": -100, "y": 200, "fusing": True}]
        obs["hero"]["lava"] = vignette
        return tuple(policy.act(obs))

    dry = decide(False)
    assert dry[1] == DASH
    assert decide(True) == dry


def test_unmapped_lava_does_not_claim_reflex_when_all_exits_are_blocked(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((200, 0)), [(900, 0, 1300, 400)])
    obs["hero"]["lava"] = True
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr("agent.env.navigation.LavaView.terrain_clear", lambda *args: False)
    assert policy.act(obs)[1] == ATTACK
    assert not policy._leaving_lava


@pytest.mark.parametrize("kind", ["mine", "lob"])
def test_unmapped_lava_dash_requires_the_short_landing_to_clear_blast(monkeypatch, kind):
    from agent.policy.heuristic import _RangedZone

    obs = _asphodel_lava_scene(monkeypatch, scene((650, 0)), [(900, 0, 1300, 400)])
    obs["hero"]["lava"] = True
    policy = HeuristicPolicy(infer_stalls=False)
    if kind == "mine":
        obs["traps"] = [{"id": 3, "name": "BloodMine", "x": 100, "y": 200}]
    else:
        zone = _RangedZone((100, 200), 315)
        monkeypatch.setattr(policy, "_ranged_threats", lambda *args: ([zone], False))
        # Exercise fallback landing validation independently of lob priority.
        monkeypatch.setattr(policy, "_evade_ranged", lambda *args, **kwargs: None)
    move, button, _ = policy.act(obs)
    assert move
    if kind == "mine":
        # A vertical dash can clear the mine's elliptical footprint.
        assert button == DASH and move in (3, 7)
    else:
        assert button == IDLE
    assert policy._leaving_lava


@pytest.mark.parametrize("name", ["BloodlessGrenadier", "BloodlessGrenadierElite"])
def test_bomber_charge_can_be_punished_before_dodging_the_lob(name):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((200, 0))
    bomber = obs["enemies"][0]
    bomber.update(id=1, name=name, windup={"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0.1})
    assert tuple(policy.act(obs)) == (0, ATTACK, 0)

    del bomber["windup"]
    bomber["firedAgo"] = 0
    action = policy.act(obs)
    assert action[1] == DASH
    _apply_ranged_move(obs, action)
    for tick in range(1, 10):
        bomber["firedAgo"] = tick / 10
        _apply_ranged_move(obs, policy.act(obs))
        dx, dy = obs["hero"]["x"] - 100, obs["hero"]["y"] - 200
        assert math.hypot(dx, dy / 0.58) > 280


def test_lob_guard_survives_shooter_removal_but_does_not_cross_rooms():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((530, 0))
    obs["room"] = {"name": "B_Test", "depth": 16}
    bomber = obs["enemies"][0]
    bomber.update(id=1, name="BloodlessGrenadier", windup={"name": "Enemy_BloodlessGrenadierAttack_Charge"})
    policy.act(obs)
    del bomber["windup"]
    bomber["firedAgo"] = 0
    policy.act(obs)

    obs["enemies"] = []
    assert policy.act(obs)[0]  # the hero is still standing at the inferred centre
    obs["room"]["depth"] += 1
    assert not policy.act(obs)[0]


@pytest.mark.parametrize("blocker", ["blocking_polygons", "gap_polygons"])
def test_ranged_replay_blocks_a_pulse_through_aligned_terrain(monkeypatch, blocker):
    from offline_ranged_replay import ORDINARY_LOB, Volley, simulate

    geometry = {"anchors": {"1": (0, 0)}, "blocking_polygons": [], "gap_polygons": []}
    geometry[blocker] = [{"vertices": [(140, 150), (145, 150), (145, 250), (140, 250)]}]
    grid = planner.RoomGrid(geometry)
    monkeypatch.setattr(planner, "load", lambda room: grid)

    class WalkEast:
        reflex_movement = approach_pulse = False
        config = HeuristicConfig()

        def __init__(self, *, infer_stalls):
            pass

        def act(self, obs):
            return 1, IDLE, 0

    obs = scene()
    obs.update(room={"name": "A_Test", "depth": 4}, doors=[{"id": 1, "x": 0, "y": 0}])
    volley = Volley(ORDINARY_LOB, 7, 1, (100, 200), 0)
    result = simulate([(1, obs)], volley, WalkEast)
    assert result[1][1] == (100, 200)


def test_lob_dash_chooses_nearest_clear_landing_when_sword_range_is_unreachable():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((80, 0))
    bomber = obs["enemies"][0]
    bomber.update(id=1, name="BloodlessGrenadier", windup={"name": "Enemy_BloodlessGrenadierAttack_Charge"})
    policy.act(obs)
    del bomber["windup"]
    # The previous sample is at release. The hero has stepped back before
    # this sample, so both the straight retreat and the short-axis dash clear.
    obs["hero"]["x"] -= 108
    bomber["firedAgo"] = 0.1
    move, button, _ = policy.act(obs)
    assert button == DASH
    assert move in (3, 7)  # each short-axis landing is closer than dashing straight away


def test_lob_escape_walk_avoids_a_swing_from_inside_the_blast():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((200, 0))
    bomber = obs["enemies"][0]
    bomber.update(id=1, name="BloodlessGrenadier", windup={"name": "Enemy_BloodlessGrenadierAttack_Charge"})
    policy.act(obs)
    assert policy.act(obs)[1] == IDLE  # release the previous sword press
    # A dash is still recharging when the lob is released and the sword is ready.
    policy._dash_wait = 4
    policy._attack_cooldown = 0
    del bomber["windup"]
    bomber["firedAgo"] = 0
    move, button, _ = policy.act(obs)
    assert move and button == IDLE


def _magma_scene(monkeypatch, target, *pools):
    monkeypatch.setattr(planner, "load", lambda room: None)
    obs = scene(target)
    obs["room"] = {"name": "B_Combat09", "depth": 17, "combat": True}
    obs["magmaLandings"] = [{"x": x, "y": y} for x, y in pools]
    return obs


def test_magma_walk_routes_round_ellipse(monkeypatch):
    obs = _magma_scene(monkeypatch, (700, 0), (300, 200))
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(11):
        start = obs["hero"]["x"], obs["hero"]["y"]
        action = policy.act(obs)
        obs.pop("magmaLandings", None)
        _apply_ranged_move(obs, action)
        end = obs["hero"]["x"], obs["hero"]["y"]
        assert not policy._lava_view.intervals(start, end, magma_only=True)
    assert obs["hero"]["x"] > 450


def test_magma_leaves_by_short_axis_then_swings_with_lingering_vignette(monkeypatch):
    obs = _magma_scene(monkeypatch, (0, -200), (100, 220))
    policy = HeuristicPolicy(infer_stalls=False)
    assert tuple(policy.act(obs)[:2]) == (3, IDLE)
    obs.pop("magmaLandings")
    obs["hero"].update(y=100, angle=90, lava=True)
    assert policy.act(obs)[1] == ATTACK


def test_magma_keeps_swinging_from_dry_ground(monkeypatch):
    obs = _magma_scene(monkeypatch, (80, 0), (-75, 200))
    policy = HeuristicPolicy(infer_stalls=False)
    for decision in range(11):
        action = policy.act(obs)
        obs.pop("magmaLandings", None)
        if decision % 5 == 0:
            assert tuple(action[:2]) == (0, ATTACK)


def test_magma_crosses_if_every_forward_step_is_wet(monkeypatch):
    obs = _magma_scene(monkeypatch, (700, 0), (260, 200), (100, 300), (100, 100))
    policy = HeuristicPolicy(infer_stalls=False)
    first = policy.act(obs)
    assert tuple(first[:2]) == (1, IDLE)
    obs.pop("magmaLandings")
    _apply_ranged_move(obs, first)
    for _ in range(7):
        _apply_ranged_move(obs, policy.act(obs))
    assert obs["hero"]["x"] > 410


@pytest.mark.parametrize("change_room", [True, False])
def test_magma_memory_expires_after_eight_seconds_or_a_new_room(monkeypatch, change_room):
    obs = _magma_scene(monkeypatch, (200, 0), (100, 200))
    policy = HeuristicPolicy(infer_stalls=False)
    assert policy.act(obs)[1] == IDLE
    obs.pop("magmaLandings")
    if change_room:
        obs["room"]["depth"] += 1
    else:
        for _ in range(79):
            assert policy.act(obs)[0]
        obs["elapsed_frames"] = 4
    assert policy.act(obs)[1] == ATTACK
    assert not policy._lava_view.magma


def test_magma_routes_on_the_same_bank_without_triggering_an_island_search(monkeypatch):
    obs = _asphodel_lava_scene(monkeypatch, scene((700, 0)), [(700, 600, 900, 800)])
    obs["magmaLandings"] = [{"x": 300, "y": 200}]
    policy = HeuristicPolicy(infer_stalls=False)
    routes = []

    def record_route(*args, **kwargs):
        routes.append((kwargs["island"], kwargs["magma"]))

    monkeypatch.setattr(policy._combat_approach, "move", record_route)
    policy.act(obs)
    assert routes == [(False, ((300, 200, 150, 0.6),))]


def test_magma_memory_survives_retry_in_same_room(monkeypatch):
    obs = _magma_scene(monkeypatch, (200, 0), (100, 200))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    obs.pop("magmaLandings")
    policy.retry_room()
    assert policy.act(obs)[1] == IDLE
    assert policy._lava_view.magma == ((100, 200, 150, 0.6),)


@pytest.mark.parametrize("lob_x", [-500, 400])
def test_magma_crossing_with_live_ranged_threat_keeps_moving(monkeypatch, lob_x):
    from agent.policy.heuristic import _RangedZone

    obs = _magma_scene(monkeypatch, (700, 0), (260, 200), (100, 300), (100, 100))
    obs["enemies"].append({"id": 2, "name": "BloodlessGrenadier", "x": 600, "y": -400})
    policy = HeuristicPolicy(infer_stalls=False)
    lob = _RangedZone((lob_x, 200), 200 if lob_x == 400 else 300, y_scale=0.6)
    policy._frame_room = ("B_Combat09", 17)
    policy._lob_zones.append(((2, "BloodlessGrenadier"), lob, 4))
    for _ in range(8):
        start = obs["hero"]["x"], obs["hero"]["y"]
        action = policy.act(obs)
        obs.pop("magmaLandings", None)
        _apply_ranged_move(obs, action)
        end = obs["hero"]["x"], obs["hero"]["y"]
        assert lob.clearance(start, end) >= 1
    if lob_x == -500:
        assert obs["hero"]["x"] > 410


def test_magma_leaves_a_pool_with_lava_beyond_every_exit(monkeypatch):
    # Antigravity review of e841081: the look-ahead past the pool reached a
    # bank on every side, and he stood in the pool until it ended.
    from agent.env.navigation import COMBAT_GUARD_STEP, LavaView

    obs = _magma_scene(monkeypatch, (700, 0), (100, 200))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    obs.pop("magmaLandings")
    policy._magma_crossing = 1
    intervals = LavaView.intervals

    def banks_beyond(self, start, end, **kwargs):
        if kwargs.get("include_magma") is False and math.dist(start, end) >= COMBAT_GUARD_STEP - 1:
            return [(0.9, 1.0)]
        return intervals(self, start, end, **kwargs)

    monkeypatch.setattr(LavaView, "intervals", banks_beyond)
    assert policy.act(obs)[0] != 0


def test_magma_uses_rear_heading_if_pool_crossing_hits_static_lava(monkeypatch):
    from agent.env.navigation import LavaView

    obs = _asphodel_lava_scene(monkeypatch, scene((700, 0)), [(155, 180, 180, 220)])
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    _, grid, _ = policy._combat_approach.terrain_view(obs)
    policy._lava_view = LavaView(obs, grid, magma=[(260, 200), (145, 300), (145, 100)])
    action = policy._guard_lava(obs, (100, 200), 1, IDLE, 0, None)
    assert action[0] in (4, 5, 6)
    assert policy._lava_view.open_walk((100, 200), action[0])


def test_magma_uses_only_remaining_life_after_delayed_publish(monkeypatch):
    obs = _magma_scene(monkeypatch, (200, 0), (100, 200))
    obs["magmaLandings"][0]["age"] = 7.9
    policy = HeuristicPolicy(infer_stalls=False)
    assert policy.act(obs)[1] == IDLE
    obs.pop("magmaLandings")
    obs["elapsed_frames"] = 4
    assert policy.act(obs)[1] == ATTACK


@pytest.mark.parametrize("blocked_by", ["ranged_hold", "fuse"])
def test_magma_stationary_swing_respects_ranged_and_fuse_checks(monkeypatch, blocked_by):
    obs = _magma_scene(monkeypatch, (0, -190), (260, 200))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    if blocked_by == "fuse":
        obs["breakables"] = [{"name": "BlastCubeFused", "x": 100, "y": 120}]
    check_walk = (lambda move: bool(move)) if blocked_by == "ranged_hold" else None
    _, button = policy._guard_lava(obs, (100, 200), 1, ATTACK, 2, check_walk)
    assert button != ATTACK
