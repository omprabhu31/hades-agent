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


def test_the_trial_changes_the_arm_from_room_to_room_and_a_retry_keeps_it():
    from types import SimpleNamespace

    from agent.policy.unstick import UnstickPolicy
    from scripts.run_agent import policy_episode

    policy = UnstickPolicy(HeuristicPolicy(HeuristicConfig(), infer_stalls=False))
    raw = opening()
    env = SimpleNamespace(step=lambda action: (None, 0.0, True, False, {"raw_obs": raw}))
    run, arms = policy_episode(policy, sword_trial=116), []
    # A pause before a new room's first decision marks it as a retry too, and
    # one that ends the visit's first episode leaves the next unmarked.
    for depth, retry in ((1, False), (2, False), (2, True), (2, False), (3, True), (4, False)):
        raw["room"]["depth"] = depth
        initial = {"raw_obs": raw, "retry_room": retry}
        info, _, _ = run(env, None, initial, lambda step: None)
        arms.append(info["sword_arm"])
        assert initial["sword_arm"] == arms[-1]  # known before the first step, for an interrupted episode
        assert policy.base.nova_weave is (arms[-1] == "weave")
    assert arms == ["tap", "weave", "weave", "weave", "tap", "weave"]
    info, _, _ = policy_episode(policy, sword_trial=117)(env, None, {"raw_obs": raw}, lambda step: None)
    assert info["sword_arm"] == "weave"  # an odd seed starts with the other arm
    policy.base.nova_weave = False
    info, _, _ = policy_episode(policy)(env, None, {"raw_obs": raw}, lambda step: None)
    assert "sword_arm" not in info


def weave():
    return HeuristicPolicy(HeuristicConfig(nova_weave=True), infer_stalls=False)


def test_the_weave_fits_a_swing_between_two_specials():
    policy, obs = weave(), opening()
    # Charge 0.4 s, wait for the lock to end, swing, charge again 0.8 s after the press.
    assert [policy.act(obs)[1] for _ in range(20)] == [
        SPECIAL, SPECIAL, SPECIAL, SPECIAL, IDLE, IDLE, ATTACK, IDLE,
        SPECIAL, SPECIAL, SPECIAL, SPECIAL, IDLE, IDLE, ATTACK, IDLE,
        SPECIAL, SPECIAL, SPECIAL, SPECIAL,
    ]


def test_the_weave_keeps_time_by_the_clock():
    policy, obs = weave(), opening()
    frame = {**obs, "elapsed_frames": 4}  # 0.2 s a decision
    assert [policy.act(f)[1] for f in (obs, *[frame] * 11)] == [
        SPECIAL, SPECIAL, IDLE, ATTACK, SPECIAL, SPECIAL, IDLE, ATTACK, SPECIAL, SPECIAL, IDLE, ATTACK]


@pytest.mark.parametrize("trait", [
    "SwordConsecrationTrait", "SwordBlinkTrait", "ChaosCurseSecondaryAttackTrait",
    "SwordHeavySecondStrikeTrait", "SwordCursedLifeStealTrait",
])
def test_some_traits_keep_him_tapping(trait):
    policy, parent, obs = weave(), HeuristicPolicy(infer_stalls=False), opening(trait)
    assert [policy.act(obs).tolist() for _ in range(12)] == [parent.act(obs).tolist() for _ in range(12)]


@pytest.mark.parametrize("danger", ["trap", "hit", "lightning", "lane"])
def test_a_new_danger_breaks_off_the_charge(danger, monkeypatch):
    policy, obs = weave(), opening()
    obs["hero"]["hp"] = 40
    assert [policy.act(obs)[1] for _ in range(2)] == [SPECIAL] * 2
    frame = deepcopy(obs)
    if danger == "trap":
        monkeypatch.setattr(policy, "_attack_blocked_by_hazard", lambda *args: True)
    elif danger == "hit":
        frame["hero"]["hp"] = 30
    elif danger == "lightning":
        monkeypatch.setattr(policy, "_lightning_threats", lambda *args: (setattr(policy, "_lightning_drawn", True), ([], False))[1])
    elif danger == "lane":
        choose = policy._choose_combat
        monkeypatch.setattr(policy, "_choose_combat", lambda *args, **options: choose(*args, **{**options, "combined": True}))
    assert policy.act(frame)[1] != SPECIAL
    assert not policy._weaving


def test_the_two_special_rules_do_not_mix():
    policy, obs = HeuristicPolicy(HeuristicConfig(nova_weave=True, use_special=True), infer_stalls=False), opening()
    obs["enemies"].append({"id": 13, "name": "HeavyMelee", "x": 300, "y": 240, "los": True})
    assert [policy.act(obs)[1] for _ in range(7)] == [SPECIAL] * 4 + [IDLE, IDLE, ATTACK]


@pytest.mark.parametrize("x, y, fires", [
    (500, 200, True), (530, 200, False),   # along his aim, 100 + 80 + 340
    (100, 440, True), (100, 455, False),   # the blast is flatter north and south
])
def test_the_weave_reaches_as_far_as_the_blast_on_the_ground(x, y, fires):
    policy, obs = weave(), opening()
    obs["enemies"][0].update(x=x, y=y)
    assert bool(policy.act(obs)[1] == SPECIAL) is fires


@pytest.mark.parametrize("change", [
    {"windup": {"name": "VisibleAttackCharge", "ago": 0.1}}, {"los": False}, {"invulnerable": True}, {"firedAgo": 0.1},
])
def test_no_special_under_a_threat_or_without_a_target(change):
    policy, obs = weave(), opening()
    obs["enemies"][0].update(change)
    assert policy.act(obs)[1] != SPECIAL


def test_a_dodge_lets_go_of_the_special_and_a_lost_charge_may_start_again(monkeypatch):
    policy, obs = weave(), opening()
    assert [policy.act(obs)[1] for _ in range(2)] == [SPECIAL] * 2
    with monkeypatch.context() as dodge:
        dodge.setattr(policy, "_choose", lambda *args: (1, DASH, 0))
        assert policy.act(obs).tolist() == [1, DASH, 0]
    assert SPECIAL in [policy.act(obs)[1] for _ in range(2)]


def test_a_dash_after_the_blast_keeps_the_cooldown(monkeypatch):
    policy, obs = weave(), opening()
    assert [policy.act(obs)[1] for _ in range(4)] == [SPECIAL] * 4
    with monkeypatch.context() as dodge:
        dodge.setattr(policy, "_choose", lambda *args: (1, DASH, 0))
        policy.act(obs)
    assert SPECIAL not in [policy.act(obs)[1] for _ in range(3)]


def test_a_button_the_env_replaced_loses_the_charge():
    policy, obs = weave(), opening()
    policy.act(obs)
    policy.note_applied_button(DASH)
    assert not policy._weaving and policy._weave_at < 0


def charge(policy, obs, presses):
    assert [policy.act(obs)[1] for _ in range(presses)] == [SPECIAL] * presses


@pytest.mark.parametrize("wanted", [ATTACK, CAST, DASH])
def test_nothing_is_pressed_while_the_special_locks_him(wanted, monkeypatch):
    policy, obs = weave(), opening()
    charge(policy, obs, 4)
    monkeypatch.setattr(policy, "_choose", lambda *args: (0, wanted, 0))
    assert not policy._dash_wait
    assert [policy.act(obs)[1] for _ in range(3)] == [IDLE, IDLE, wanted]
    assert bool(policy._dash_wait) is (wanted == DASH)  # only the press that counts is booked


def test_no_protective_dash_in_the_lock_but_one_during_the_charge():
    policy, obs = weave(), opening()
    charge(policy, obs, 2)
    assert policy._protective_dash_ready and not policy._weave_lock_left
    policy._game_now = policy._weave_at + 0.4
    assert not policy._protective_dash_ready
    assert policy._weave_lock_left == pytest.approx(0.15)
    policy._game_now = policy._weave_at + 0.56
    assert policy._protective_dash_ready


def test_the_stone_gaze_dodge_breaks_off_a_charge(monkeypatch):
    from test_megagorgon_shots import volley

    original, made = HeuristicPolicy._dodge_petrify, {}
    for on in (True, False):
        made[on] = []

        def wrapped(self, obs, position, movement, button, check_walk):
            self.nova_weave = on
            action = original(self, obs, position, 0, SPECIAL, check_walk)
            self.nova_weave = False
            made[on].append(action)
            return 0, IDLE

        with monkeypatch.context() as patch:
            patch.setattr(HeuristicPolicy, "_dodge_petrify", wrapped)
            volley((400, 0), steps=8)
    assert DASH in [button for _, button in made[True]]
    assert set(made[False]) == {(0, SPECIAL)}  # the older rule's special is held as before


def test_the_stone_breaks_off_a_charge():
    policy, obs = weave(), opening()
    charge(policy, obs, 2)
    policy.act({**obs, "hero": {**obs["hero"], "petrified": True}})
    assert not policy._weaving and policy._weave_at < 0 and policy._swing_at < 0


def test_a_guard_that_moves_him_lets_go_of_the_special(monkeypatch):
    policy, obs = weave(), opening()
    charge(policy, obs, 2)
    monkeypatch.setattr(policy, "_leave_ledge", lambda obs, position, movement, button: (3, button))
    assert policy.act(obs)[:2].tolist() == [3, IDLE]
    assert not policy._weaving


def test_unsticks_sidestep_does_not_move_a_charge():
    from agent.policy.unstick import UnstickPolicy

    policy, obs = UnstickPolicy(weave()), opening()
    policy._escape, policy._escape_move = 5, 3
    assert policy.act(obs)[:2].tolist() == [0, SPECIAL]
    assert not policy._escape


def test_no_free_swing_in_the_stadium_during_a_charge():
    from test_stadium import ASTERIUS, THESEUS

    policy = weave()
    theseus, bull = THESEUS | {"x": 0, "y": 180, "angle": 270}, ASTERIUS | {"x": 0, "y": -360}  # his back open
    row = lambda unit: ((unit["x"] ** 2 + unit["y"] ** 2) ** 0.5, unit["x"], unit["y"], {**unit, "los": True})
    policy._frame_room = ("C_Boss01", 1)
    swing = lambda: policy._stadium_opportunistic_swing(
        {"hero": {"x": 0, "y": 0}}, (0, 0), 0.0, [row(theseus), row(bull)], [row(bull)], [], [])
    assert swing()[1] == ATTACK
    policy._weaving = True
    assert swing() is None
