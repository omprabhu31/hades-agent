from copy import deepcopy

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.policy import HeuristicConfig, HeuristicPolicy


def opening(*traits):
    return {
        "hero": {"x": 100, "y": 200, "angle": 0, "weapon": "SwordWeapon",
                 "traits": [{"name": name} for name in traits]},
        "room": {"name": "A_Combat01", "depth": 1, "combat": True},
        "enemies": [{"id": 12, "name": "HeavyMelee", "x": 280, "y": 200, "los": True}],
    }


def combo():
    return HeuristicPolicy(HeuristicConfig(sword_combo=True), infer_stalls=False)


def test_cruel_thrust_releases_between_swaps_and_holds_through_charges():
    policy, obs = combo(), opening("SwordCriticalTrait")  # it pays only on hit 3
    assert [policy.act(obs)[1] for _ in range(17)] == [
        ATTACK, IDLE, IDLE, ATTACK, ATTACK, IDLE, IDLE, ATTACK, ATTACK,
        ATTACK, ATTACK, IDLE, IDLE, IDLE, IDLE, IDLE, ATTACK,
    ]


@pytest.mark.parametrize("traits", [(), ("SwordCriticalTrait",)])
def test_the_base_sword_and_a_blocked_thrust_restart_after_two_hits(traits, monkeypatch):
    policy, obs = combo(), opening(*traits)
    if traits:
        monkeypatch.setattr(policy, "_dash_clears_pits", lambda *args, **kwargs: False)
    assert [policy.act(obs)[1] for _ in range(10)] == [
        ATTACK, IDLE, IDLE, ATTACK, ATTACK, IDLE, IDLE, IDLE, IDLE, ATTACK,
    ]


def test_flurry_uses_automatic_hold():
    policy, obs = combo(), opening("SwordTwoComboTrait")
    assert [policy.act(obs)[1] for _ in range(12)] == [ATTACK] * 12


@pytest.mark.parametrize("trait", [
    "SwordHeavySecondStrikeTrait", "SwordThirdStrikeChargeTrait",
    "SwordThrustWaveTrait", "SwordConsecrationTrait",
])
def test_changed_hammer_or_aspect_keeps_parent_tap(trait):
    obs = opening(trait)
    parent, policy = HeuristicPolicy(infer_stalls=False), combo()
    assert [policy.act(obs).tolist() for _ in range(12)] == [parent.act(obs).tolist() for _ in range(12)]


@pytest.mark.parametrize("interruption", ["windup", "release", "lost los", "invulnerable",
                                          "target swap", "room", "dash", "reflex", "cast",
                                          "movement", "applied dash", "petrify", "terrain",
                                          "recent damage", "hazard", "late sample"])
def test_interruption_releases_charging_attack(interruption, monkeypatch):
    policy, obs = combo(), opening()
    obs["hero"]["hp"] = 40
    for _ in range(4):
        policy.act(obs)
    assert policy._previous_button == ATTACK
    assert policy._sword_chain[1] == 2
    frame = deepcopy(obs)
    enemy = frame["enemies"][0]
    if interruption == "windup":
        enemy["windup"] = {"name": "VisibleAttackCharge", "ago": 0.1}
    elif interruption == "release":
        enemy["firedAgo"] = 0
    elif interruption == "lost los":
        enemy["los"] = False
    elif interruption == "invulnerable":
        enemy["invulnerable"] = True
    elif interruption == "target swap":
        enemy["id"] += 1
    elif interruption == "room":
        frame["room"]["depth"] += 1
    elif interruption == "dash":
        monkeypatch.setattr(policy, "_choose", lambda *args: (1, DASH, 0))
    elif interruption == "reflex":
        def reflex(*args):
            policy.reflex_movement = True
            return 1, ATTACK, 0
        monkeypatch.setattr(policy, "_choose", reflex)
    elif interruption == "cast":
        monkeypatch.setattr(policy, "_choose_combat", lambda *args, **kwargs: (0, CAST, 0))
    elif interruption == "movement":
        enemy["x"] += 200
    elif interruption == "applied dash":
        policy.note_applied_button(DASH)
    elif interruption == "petrify":
        frame["hero"]["petrified"] = True
    elif interruption == "terrain":
        monkeypatch.setattr(policy, "_adjacent_attack_clear", lambda *args: False)
    elif interruption == "recent damage":
        frame["hero"]["hp"] -= 1
    elif interruption == "hazard":
        frame["traps"] = [{"name": "ExplosiveUrn", "fusing": True, "x": 150, "y": 200}]
    elif interruption == "late sample":
        frame["elapsed_frames"] = 20
    assert policy.act(frame)[1] != ATTACK
    assert policy._sword_chain is None


def test_nova_can_charge_with_combo_enabled():
    policy = HeuristicPolicy(HeuristicConfig(sword_combo=True, use_special=True), infer_stalls=False)
    obs = opening()
    obs["enemies"].append({"id": 13, "name": "HeavyMelee", "x": 300, "y": 240, "los": True})
    assert [policy.act(obs)[1] for _ in range(4)] == [SPECIAL] * 4


@pytest.mark.parametrize("away, swings", [(280, 1), (320, 2)])
def test_a_shot_from_farther_off_does_not_stop_the_chain(away, swings):
    policy, obs = combo(), opening()
    for step in range(5):
        frame = deepcopy(obs)
        if step == 3:
            frame["enemies"].append({"id": 13, "name": "HeavyMelee", "x": 100, "y": 200 + away, "los": True,
                                     "firedAgo": 0.1})
        policy.act(frame)
    assert (policy._sword_chain[1] if policy._sword_chain else 1) == swings


@pytest.mark.parametrize("decisions", [7, 8])
def test_drawn_threat_prevents_or_releases_thrust(decisions):
    policy, obs = combo(), opening("SwordCriticalTrait")
    for _ in range(decisions):
        policy.act(obs)
    obs["enemies"].append({"id": 13, "x": 900, "y": 200, "los": True,
                           "windup": {"name": "VisibleAttackCharge", "ago": 0.1}})
    assert policy.act(obs)[1] != ATTACK
    assert policy._sword_chain is None


def test_thrust_does_not_resume_when_its_path_clears(monkeypatch):
    policy, obs = combo(), opening("SwordCriticalTrait")
    for _ in range(8):
        policy.act(obs)
    assert policy._sword_chain[1] == 3
    with monkeypatch.context() as guard:
        guard.setattr(policy, "_dash_clears_pits", lambda *args, **kwargs: False)
        assert policy.act(obs)[1] == IDLE
    assert policy.act(obs)[1] == IDLE
    assert policy._sword_chain is None


def test_the_trial_switches_the_combo_from_room_to_room_and_a_retry_keeps_its_arm():
    from types import SimpleNamespace

    from agent.policy.unstick import UnstickPolicy
    from scripts.run_agent import policy_episode

    policy = UnstickPolicy(HeuristicPolicy(HeuristicConfig(), infer_stalls=False))
    raw = opening()
    env = SimpleNamespace(step=lambda action: (None, 0.0, True, False, {"raw_obs": raw}))
    run, arms = policy_episode(policy, combo_trial=True), []
    for retry in (False, False, True, False):
        info, _, _ = run(env, None, {"raw_obs": raw, "retry_room": retry}, lambda step: None)
        arms.append(info["sword_combo"])
        assert policy.base.sword_combo is info["sword_combo"]
    assert arms == [True, False, False, True]
    policy.base.sword_combo = False
    info, _, _ = policy_episode(policy)(env, None, {"raw_obs": raw}, lambda step: None)
    assert "sword_combo" not in info and not policy.base.sword_combo
