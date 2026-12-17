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


@pytest.mark.parametrize("traits", [(), ("SwordCriticalTrait",)])  # Cruel Thrust pays only on hit 3
def test_base_sword_releases_between_swaps_and_holds_through_charges(traits):
    policy, obs = combo(), opening(*traits)
    assert [policy.act(obs)[1] for _ in range(17)] == [
        ATTACK, IDLE, IDLE, ATTACK, ATTACK, IDLE, IDLE, ATTACK, ATTACK,
        ATTACK, ATTACK, IDLE, IDLE, IDLE, IDLE, IDLE, ATTACK,
    ]


def test_blocked_thrust_restarts_after_two_hits(monkeypatch):
    policy, obs = combo(), opening()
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


@pytest.mark.parametrize("decisions", [7, 8])
def test_drawn_threat_prevents_or_releases_thrust(decisions):
    policy, obs = combo(), opening()
    for _ in range(decisions):
        policy.act(obs)
    obs["enemies"].append({"id": 13, "x": 900, "y": 200, "los": True,
                           "windup": {"name": "VisibleAttackCharge", "ago": 0.1}})
    assert policy.act(obs)[1] != ATTACK
    assert policy._sword_chain is None


def test_thrust_does_not_resume_when_its_path_clears(monkeypatch):
    policy, obs = combo(), opening()
    for _ in range(8):
        policy.act(obs)
    assert policy._sword_chain[1] == 3
    with monkeypatch.context() as guard:
        guard.setattr(policy, "_dash_clears_pits", lambda *args, **kwargs: False)
        assert policy.act(obs)[1] == IDLE
    assert policy.act(obs)[1] == IDLE
    assert policy._sword_chain is None
