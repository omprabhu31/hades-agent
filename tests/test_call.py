"""Pressing a god's Call and fighting on behind its shield (handoff 230)."""
import json
import math

import numpy as np
import pytest

from agent.env import combat
from agent.env.actions import ATTACK, BUTTONS, CALL, CAST, DASH, IDLE, SPECIAL, decode_action
from agent.env.combat import HadesCombatEnv
from agent.input import Action
from agent.input.watchdog import CombatInputWatchdog
from agent.learn.network import ACTION_SIZES
from agent.macro import planner
from agent.policy import HeuristicConfig, HeuristicPolicy
from scripts import call_report
from tests.test_env_combat import FakeBridge, FakeController

SHIELDS = ("Athena", "Poseidon", "Ares")
FULL = {"Artemis": 5}
SECONDS = {"Athena": (1.5, 9.0), "Poseidon": (1.2, 7.2), "Ares": (1.2, 6.0)}


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def policy(**config):
    return HeuristicPolicy(HeuristicConfig(**{"use_call": True, **config}), infer_stalls=False)


def boss(x=150, y=0, **more):
    return {"id": 1, "name": "Minotaur", "x": x, "y": y, "los": True, "angle": 180, "boss": True, "hpFrac": 0.8, **more}


def foe(ident, x=150, y=0, **more):
    return {"id": ident, "name": "ShadeShieldUnit", "x": x, "y": y, "los": True, "angle": 180, "hpFrac": 1.0, **more}


def scene(god="Athena", gauge=None, *enemies, room="C_Boss01", hp=60, hud=True, traits=(), **hero):
    """A decision's observation; `gauge` in pips, None for a full one."""
    gauge = FULL.get(god, 4) if gauge is None else gauge
    row = {"x": 0, "y": 0, "angle": 0, "weapon": "SwordWeapon", "castAmmo": 0, "hp": hp, "maxHp": 100,
           "traits": [{"name": name} for name in traits]}
    if god is not None:
        row["traits"].append({"name": god + "ShoutTrait", "slot": "Shout", "god": god})
        row.update(callPips=int(gauge + 1e-9), callPipPartial=round(gauge - int(gauge + 1e-9), 2))
    if not hud:
        for field in ("hp", "maxHp", "castAmmo", "traits", "callPips", "callPipPartial"):
            row.pop(field, None)
    return {"hero": {**row, **hero}, "enemies": list(enemies), "hud": hud, "elapsed_frames": 2,
            "room": {"name": room, "depth": 30, "combat": True}}


def act(player, *args, **more):
    return [int(value) for value in player.act(scene(*args, **more))]


def started(god="Athena", *enemies, full=True, **config):
    """A policy whose Call has just been seen to drain, and the drain for each decision."""
    player = policy(**config)
    top = FULL.get(god, 4) if full else 1
    assert act(player, god, top, *(enemies or [boss()] if full else [foe(1), foe(2, 160, 40)]),
               room="C_Boss01" if full else "C_Combat05")[1] == CALL
    seconds = SECONDS[god][full]
    act(player, god, top * (1 - 0.1 / seconds), *(enemies or [boss()]), room="C_Boss01" if full else "C_Combat05")
    return player, top, seconds


# When to press

@pytest.mark.parametrize("god", ["Aphrodite", "Ares", "Artemis", "Athena", "Demeter", "Dionysus", "Poseidon", "Zeus"])
@pytest.mark.parametrize("room", ["C_Boss01", "B_MiniBoss02"])
def test_in_a_boss_room_he_waits_for_a_full_gauge(god, room):
    top = FULL.get(god, 4)
    assert act(policy(), god, top, boss(), room=room)[1] == CALL
    assert act(policy(), god, top - 0.05, boss(), room=room)[1] != CALL


@pytest.mark.parametrize("change", [{"invulnerable": True}, {"x": 1700}])
def test_the_boss_must_be_there_to_be_hurt(change):
    assert act(policy(), "Aphrodite", None, boss(**change))[1] != CALL


def test_each_call_has_its_own_reach():
    far = boss(500)
    assert act(policy(), "Artemis", None, far)[1] == CALL
    assert act(policy(), "Zeus", None, far)[1] != CALL


def test_with_a_capped_gauge_he_does_not_wait_for_a_full_one():
    assert act(policy(), "Zeus", 1, boss(), traits=["RegeneratingCappedSuperTrait"])[1] == CALL
    assert act(policy(), "Zeus", 1, boss())[1] != CALL


@pytest.mark.parametrize("enemies, pressed", [
    ([foe(1), foe(2, 160, 40)], True),
    ([foe(1)], False),
    ([foe(1, elite=True)], True),
    ([foe(1, elite=True, hpFrac=0.1)], False),  # nearly dead
    ([foe(1, elite=True, hpFrac=0.1), foe(2, 700)], True),
    ([foe(1), foe(2, 700)], False),  # the other one is far
    ([foe(1), foe(2, 160, 40, invulnerable=True)], False),
])
def test_in_other_rooms_a_pip_is_for_a_crowd_or_an_elite(enemies, pressed):
    assert (act(policy(), "Dionysus", 1, *enemies, room="C_Combat05")[1] == CALL) is pressed
    assert act(policy(), "Dionysus", 0.9, *enemies, room="C_Combat05")[1] != CALL


@pytest.mark.parametrize("god", SHIELDS)
def test_a_shield_saves_him_when_he_is_low_and_a_blow_lands(god):
    def pressed(god=god, hp=20, danger=True, gauge=1):
        player = policy()
        choose = player._choose

        def about_to_land(*args):
            action = choose(*args)
            player._call_danger = danger
            return 0, IDLE, action[2]

        player._choose = about_to_land
        return act(player, god, gauge, boss(), hp=hp)[1] == CALL

    assert pressed()
    assert not pressed(hp=30)
    assert not pressed(danger=False)
    assert not pressed(gauge=0.9)
    assert not pressed(god="Zeus")


def test_a_wind_up_or_a_lane_on_him_counts_as_a_blow():
    player = policy()
    act(player, "Athena", 1, foe(1, name="ShadeSwordUnit"), room="C_Combat05")
    assert not player._call_danger
    act(player, "Athena", 1, {"id": 3, "name": "HeavyMelee", "x": 120, "y": 0, "los": True, "angle": 180, "hpFrac": 1.0,
                              "windup": {"kind": "pose", "name": "Fury2LungeCharge", "ago": 0.1}}, room="A_Combat05")
    assert player._call_danger


# What goes first

@pytest.mark.parametrize("move, button", [(3, IDLE), (3, DASH)])
def test_a_dodge_and_a_dash_go_first(move, button):
    player = policy()

    def dodge(*_):
        player.reflex_movement = True
        return move, button, 0

    player._choose = dodge
    assert act(player, "Athena", None, boss())[:2] == [move, button]


def test_a_running_combo_is_finished_first():
    player = policy(sword_combo=True)
    keys = [act(player, "Zeus", 4 if index else 0, boss())[1] for index in range(20)]
    without = policy(sword_combo=True)
    plain = [act(without, "Zeus", 0, boss())[1] for _ in range(20)]
    press = keys.index(CALL)
    assert keys[:press] == plain[:press]
    assert plain[press] == ATTACK and press == 16  # where the next combo would begin


@pytest.mark.parametrize("ready", range(12))
def test_a_charged_special_and_the_swing_after_it_go_first(ready):
    """The gauge fills at any moment of the weave: special, swing, special, with no decision free."""
    player, plain = [policy(nova_weave=True, sword_combo=True) for _ in range(2)]
    keys, without = [], []
    for index in range(26):
        keys.append(act(player, "Zeus", 4 if index >= ready else 0, boss())[1])
        without.append(act(plain, "Zeus", 0, boss())[1])
    press = keys.index(CALL)
    assert ready <= press <= ready + 10
    assert keys[:press] == without[:press]
    assert without[press] == SPECIAL and (not press or without[press - 1] != SPECIAL)
    assert SPECIAL in keys[press + 1:]  # and the weave goes on


def test_flurry_slash_gives_way_since_it_never_ends():
    player = policy(sword_combo=True)
    traits = ["SwordTwoComboTrait"]
    assert act(player, "Zeus", 0, boss(), traits=traits)[1] == ATTACK
    assert act(player, "Zeus", 4, boss(), traits=traits)[1] == CALL


def test_a_timed_step_is_not_held_with_the_call():
    player = policy()

    def pulse(*_):
        player.approach_pulse = player._following_approach = player.reflex_movement = True
        return 1, IDLE, 0

    player._choose = pulse
    assert act(player, "Artemis", None, boss(500))[:2] == [0, CALL]
    assert not player.approach_pulse


# Once per gauge

def test_he_presses_once_and_again_only_after_a_pause():
    """The gauge never drains: the press did not take."""
    player = policy()
    keys = [act(player, "Zeus", None, boss())[1] for _ in range(45)]
    presses = [index for index, key in enumerate(keys) if key == CALL]
    assert len(presses) >= 2
    assert all(later - earlier >= 20 for earlier, later in zip(presses, presses[1:]))


def test_he_does_not_press_while_a_call_runs():
    player = policy()
    enemies = [foe(1), foe(2, 160, 40)]
    assert act(player, "Demeter", 3, *enemies, room="C_Combat05")[1] == CALL
    for index in range(1, 50):  # one pip drains in 5 s
        assert act(player, "Demeter", 3 - 0.02 * index, *enemies, room="C_Combat05")[1] != CALL
    keys = [act(player, "Demeter", 2, *enemies, room="C_Combat05")[1] for _ in range(12)]
    assert CALL in keys and CALL not in keys[:3]


# While a shield runs

@pytest.mark.parametrize("god", SHIELDS)
@pytest.mark.parametrize("full", [False, True])
def test_the_shield_counts_until_shortly_before_it_ends(god, full):
    player, top, seconds = started(god, full=full)
    assert player._call_protected
    room = "C_Boss01" if full else "C_Combat05"
    for index in range(2, round(seconds * 10)):
        act(player, god, top * (1 - 0.1 * index / seconds), boss(), room=room)
        left = seconds - 0.1 * index
        if abs(left - 0.4) > 0.06:
            assert player._call_protected == (left > 0.4), left


def test_an_unshielding_call_changes_nothing_about_dodging():
    player = policy()
    act(player, "Zeus", 4, boss())
    act(player, "Zeus", 3.9, boss())
    assert player._call is not None and not player._call_protected


def threatened(player, god, gauge):
    """A Brute's slam beside him."""
    return act(player, god, gauge, boss(windup={"kind": "pose", "name": "Fury2LungeCharge", "ago": 0.1}, name="HeavyMelee"))


def test_he_attacks_instead_of_dodging_behind_the_shield():
    exposed = policy()
    act(exposed, "Athena", 0, boss())
    assert ATTACK not in [threatened(exposed, "Athena", 0)[1] for _ in range(6)]
    player, _, seconds = started("Athena")
    actions = [threatened(player, "Athena", 4 * (1 - 0.1 * index / seconds)) for index in range(2, 9)]
    assert ATTACK in [button for _, button, _ in actions]
    assert DASH not in [button for _, button, _ in actions]


@pytest.mark.parametrize("god", ["Poseidon", "Ares"])
def test_a_surge_is_steered_into_the_boss_without_a_button(god):
    player, _, seconds = started(god, boss(300))
    assert act(player, god, 4 * (1 - 0.2 / seconds), boss(300))[:2] == [1, IDLE]
    held = act(player, god, 4 * (1 - 0.3 / seconds), boss(80))[:2]
    assert held == ([0, IDLE] if god == "Ares" else [1, IDLE])  # the wave does not stop for him


@pytest.mark.parametrize("god", ["Poseidon", "Ares"])
@pytest.mark.parametrize("guard", ["_dash_clears_pits", "_walk_clears_walls"])
def test_a_surge_keeps_to_the_floor(god, guard):
    player, _, seconds = started(god, boss(300))
    setattr(player, guard, lambda obs, position, move, *args, **more: move != 1)
    assert act(player, god, 4 * (1 - 0.2 / seconds), boss(300))[0] in (2, 8)
    setattr(player, guard, lambda *args, **more: False)
    assert act(player, god, 4 * (1 - 0.3 / seconds), boss(300))[0] == 0


def test_no_surge_starts_towards_a_pit():
    player = policy()
    player._dash_clears_pits = lambda *args, **more: False
    assert act(player, "Poseidon", None, boss())[1] != CALL


def test_he_still_leaves_lava_behind_the_shield():
    player, _, seconds = started("Athena")
    act(player, "Athena", 4 * (1 - 0.2 / seconds), boss(), lava=True)
    assert player.reflex_movement and player._emergency_move


def test_he_waits_while_the_full_call_is_presented():
    """The HUD is hidden for about 1.15 s, and nothing he presses counts."""
    player = policy()
    assert act(player, "Zeus", None, boss())[1] == CALL
    for _ in range(12):
        assert act(player, "Zeus", None, boss(), hud=False)[:2] == [0, IDLE]
    act(player, "Zeus", 3.96, boss())
    assert player._call is not None and not player._call_protected
    idle = policy()
    act(idle, "Zeus", 0, boss())
    assert ATTACK in [act(idle, "Zeus", 0, boss(), hud=False)[1] for _ in range(6)]  # hidden for another reason


def test_the_clocks_of_shots_keep_running_behind_the_shield(monkeypatch):
    """Theseus lets his spear go during the last second of the shield."""
    def run(god):
        player = policy(use_call=god is not None)
        theseus = {"id": 2, "name": "Theseus", "x": 900, "y": 0, "los": True, "angle": 180, "hpFrac": 1.0, "boss": True}
        aiming = {**theseus, "windup": {"kind": "pose", "name": "TheseusSpearThrowCharge", "ago": 0.0}}
        for index in range(15):
            gauge = 4 - 4 * 0.1 * index / 9
            act(player, god, gauge, boss(), aiming if index < 12 else theseus, targeted=index < 12)
        return player

    shielded, plain = run("Athena"), run(None)
    assert shielded._call_protected
    assert shielded._spear_flies == plain._spear_flies > 0
    assert shielded._spear_aimed is None


def test_no_dodge_from_before_the_shield_counts_after_it():
    player, _, seconds = started("Athena")
    player._dodge_cue, player._whirl_cue = (("x",), 0.0, 3), (("y",), 0.0)
    player._bolt_origins["z"] = None
    player._bow_move = 3
    act(player, "Athena", 4 * 0.2 / seconds, boss())
    assert player._dodge_cue is player._whirl_cue is None
    assert not player._bolt_origins and not player._bow_move


# Without a Call, and the way to the key

def test_without_a_call_boon_every_decision_is_as_before():
    rng = np.random.default_rng(230)
    on, off = policy(sword_combo=True, nova_weave=True), policy(sword_combo=True, nova_weave=True, use_call=False)
    x = y = 0.0
    for index in range(600):
        pose = {"kind": "pose", "name": str(rng.choice(["Fury2LungeCharge", "ShadeSpear_PreAttack", "None"])), "ago": 0.1}
        enemies = [foe(ident, *(float(v) for v in rng.uniform(-500, 500, 2)), elite=bool(rng.integers(2)),
                       **({"windup": pose} if rng.random() < 0.3 else {})) for ident in range(1, 4)]
        obs = scene(None, 0, *enemies, room="C_Boss01" if index < 300 else "C_Combat05",
                    hp=int(rng.integers(5, 100)), hud=bool(rng.random() > 0.05))
        obs["hero"].update(x=x, y=y)
        action = on.act(obs)
        np.testing.assert_array_equal(action, off.act(obs))
        if action[0]:
            x, y = x + 30 * math.cos((action[0] - 1) * math.pi / 4), y - 30 * math.sin((action[0] - 1) * math.pi / 4)


def test_the_learned_policy_keeps_its_sizes():
    assert ACTION_SIZES == (9, 5, 8) and len(BUTTONS) == CALL == 5
    env = HadesCombatEnv(FakeBridge(), FakeController())
    assert env.action_space.nvec.tolist() == [9, 5, 8]
    assert HeuristicConfig().use_call is False
    assert decode_action([0, CALL, 0], (1200, 600)).buttons == {"call"}


@pytest.mark.parametrize("pips, buttons", [(1, {"call"}), (0, set()), (None, set())])
def test_the_env_presses_the_key_only_with_a_pip(monkeypatch, pips, buttons):
    from tests.test_env_combat import FakeClock
    from tests.test_env_combat import scene as env_scene

    clock, bridge, controller = FakeClock(), FakeBridge(), FakeController()
    monkeypatch.setattr(combat, "time", clock)
    obs = env_scene()
    if pips is not None:
        obs["hero"]["callPips"] = pips
    bridge.publish(40, obs)
    env = HadesCombatEnv(bridge, controller)
    env.reset()
    clock.after(0.03, lambda: bridge.publish(42, obs))
    clock.after(0.06, lambda: bridge.publish(44, obs))
    env.step(np.array([1, CALL, 0]))
    sent = [action for action in controller.actions if action.movement == "right"]
    assert sent and set(sent[0].buttons) == buttons
    with pytest.raises(ValueError):
        env.step(np.array([1, CALL + 1, 0]))


def test_a_resync_does_not_press_the_call_again():
    """The policy looks at the gauge before it tries again."""
    from types import SimpleNamespace

    controller, sent = FakeController(), []
    watchdog = CombatInputWatchdog(controller, lambda: {}, lambda event, **fields: sent.append((event, fields)))
    for frame in range(60):
        obs = {"room": {"name": "C_Boss01", "depth": 1, "combat": True},
               "hero": {"x": 0, "y": 0, "angle": 0, "hp": 50, "callPips": 1}, "enemies": [{"id": 1, "x": frame, "y": 0}]}
        message = SimpleNamespace(frame=frame, data={"obs": obs, "info": {}})
        watchdog.check(message)
        if any(event == "resync_action" for event, _ in sent):
            break
        watchdog.send(Action("right", buttons=frozenset({"call"})), message)
    replay = next(fields for event, fields in sent if event == "resync_action")
    assert replay["buttons"] == [] and replay["movement"] == "right"


# The report

def test_the_report_joins_each_press_with_its_gauge_and_the_boss_bar(tmp_path):
    from datetime import datetime, timezone

    def when(second):
        return datetime.fromtimestamp(second, timezone.utc).isoformat()

    presses = [(100, 10.05, ["call"]), (102, 10.15, ["call"]), (104, 10.25, [])]  # one key held for two decisions
    (tmp_path / "inputs.jsonl").write_text("".join(
        json.dumps({"time": when(at), "event": "action", "frame": frame, "buttons": keys}) + "\n"
        for frame, at, keys in presses))
    rows = [(98, 9.9, 4.0, 0.80), (100, 10.0, 4.0, 0.80), (110, 11.0, None, 0.80), (120, 11.5, 3.0, 0.70),
            (160, 14.0, 0.0, 0.55), (170, 14.5, 0.2, 0.50)]
    bridge = tmp_path / "bridge.jsonl"
    bridge.write_text("".join(json.dumps({"k": "obs", "f": frame, "t": at, "d": {
        "obs": scene("Zeus", gauge or 0, boss(hpFrac=bar), hud=gauge is not None)}}) + "\n" for frame, at, gauge, bar in rows))
    reports = list(call_report.call_windows(bridge, iter(call_report.presses(tmp_path / "inputs.jsonl"))))
    assert len(reports) == 1
    report = reports[0]
    assert report["frame"] == 100 and report["boon"] == "ZeusShoutTrait" and report["pips_spent"] == 4
    assert [row["name"] for row in report["foes_within_600"]] == ["Minotaur"]
    assert report["boss_bars"][1]["fraction_lost"] == 0.25
    assert [value for _, value in report["gauge"]] == [4, None, 3, 0]


def test_the_cast_is_not_cut_short():
    player = policy()
    player._previous_button = CAST
    assert act(player, "Artemis", None, boss(500))[1] != CALL
