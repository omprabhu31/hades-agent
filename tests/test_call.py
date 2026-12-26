"""Pressing a god's Call and fighting on behind its shield (handoff 230)."""
import json
import math

import numpy as np
import pytest

from agent.env import combat
from agent.env.actions import ATTACK, BUTTONS, CALL, CAST, DASH, IDLE, SPECIAL, decode_action
from agent.env.combat import HadesCombatEnv
from agent.env.last_seen import SEARCH_NAME, boss_bars
from agent.input import Action
from agent.input.watchdog import CombatInputWatchdog
from agent.learn.network import ACTION_SIZES
from agent.macro import planner
from agent.policy import HeuristicConfig, HeuristicPolicy, heuristic
from agent.policy.heuristic import _SHOT_KIND, _RangedZone
from agent.policy.unstick import UnstickPolicy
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


WHIRL = {"kind": "pose", "name": "TheseusSpinPreview", "ago": 0.1}
LUNGE = {"kind": "pose", "name": "Fury2LungeCharge", "ago": 0.1}


def lunging(x=150, **more):
    return foe(3, x, **{"name": "HeavyMelee", "windup": LUNGE, **more})


def spent_dash(player):
    """His dash is some decisions away from being back."""
    player._dash_wait, player._dash_at = 9, -0.3


@pytest.mark.parametrize("god", SHIELDS)
def test_a_shield_saves_him_when_he_is_low_and_can_not_get_clear(god):
    def pressed(god=god, hp=20, gauge=1, enemy=None, ready=False):
        player = policy(sword_combo=True, nova_weave=True)
        if not ready:
            spent_dash(player)
        action = act(player, god, gauge, enemy or lunging(), hp=hp, room="A_Combat05")
        assert player._call_danger is (enemy is None)
        return action[1] == CALL

    assert pressed()
    assert not pressed(hp=30)
    assert not pressed(enemy=foe(3, name="HeavyMelee"))
    assert not pressed(gauge=0.9)
    assert not pressed(god="Zeus")
    assert not pressed(ready=True)  # he dashes


@pytest.mark.parametrize("button, pressed", [(DASH, False), (IDLE, True)])
def test_a_dash_goes_before_the_rescue_but_a_walk_too_short_does_not(button, pressed):
    player = policy()

    def dodge(*_):
        player.reflex_movement = player._emergency_move = player._call_danger = True
        player._call_zones = [_RangedZone((0, 0), 400)]
        return 3, button, 0

    player._choose = dodge
    assert (act(player, "Athena", 1, boss(100), hp=20)[1] == CALL) is pressed


def test_a_special_still_held_is_let_go_before_the_rescue():
    def pressed(before):
        player = policy(nova_weave=True)
        spent_dash(player)

        def held(*_):
            player._call_danger = True
            return 0, SPECIAL, 0

        player._choose = held
        player._previous_button = before
        return act(player, "Athena", 1, boss(), hp=20)[1] == CALL

    assert pressed(IDLE) and not pressed(SPECIAL)


@pytest.mark.parametrize("drawn", [False, True])
def test_a_chariot_and_a_spear_line_are_blows(monkeypatch, drawn):
    ram = policy()
    monkeypatch.setattr(ram, "_chariot_pursuit", lambda targets: targets if drawn else [])
    monkeypatch.setattr(ram, "_chariot_escape", lambda *_: (3, IDLE, 0))
    act(ram, "Athena", 1, foe(1, 300), room="C_Combat05")
    assert ram._call_danger is drawn
    spear = policy()
    monkeypatch.setattr(spear, "_keep_off_spears",
                        lambda obs, position, move, button, check: (3, IDLE) if drawn else (move, button))
    act(spear, "Athena", 1, foe(1, 300), room="C_Combat05")
    assert spear._call_danger is drawn


def test_a_shot_that_arrives_before_he_is_out_leaves_no_time():
    for x, now in ((70, True), (300, False)):
        player = policy()
        obs = scene("Athena", 1, boss(700))
        obs["shots"] = [{"kind": _SHOT_KIND, "x": x, "y": 0, "direction": 180}]
        player.act(obs)
        assert player._call_danger and player._call_now is now


def test_a_wind_up_or_a_lane_on_him_counts_as_a_blow():
    player = policy()
    act(player, "Athena", 1, foe(1, name="ShadeSwordUnit"), room="C_Combat05")
    assert not player._call_danger
    act(player, "Athena", 1, {"id": 3, "name": "HeavyMelee", "x": 120, "y": 0, "los": True, "angle": 180, "hpFrac": 1.0,
                              "windup": {"kind": "pose", "name": "Fury2LungeCharge", "ago": 0.1}}, room="A_Combat05")
    assert player._call_danger


def test_he_walks_out_when_that_gets_him_clear():
    player = policy()
    act(player, "Athena", 1, lunging(), room="A_Combat05")
    player._dash_wait = 0
    assert player._call_escape((0, 0), 7) == (False, False)
    assert player._call_escape((0, 0), 0) == (True, False)  # standing never does
    assert player._call_escape((0, 0), 5) == (True, False)  # nor along its line
    spent_dash(player)
    assert player._call_escape((0, 0), 7) == (True, False)
    assert player._call_escape((0, 0), 5) == (True, True)
    player._call_zones = []  # a chariot, say: no footprint
    assert player._call_escape((0, 0), 5) == (True, False)
    assert player._call_escape((0, 0), 0) == (True, True)


def test_a_blow_that_lands_now_leaves_one_decision_to_walk():
    player = policy()
    act(player, "Athena", 1, lunging(), room="A_Combat05")
    player._call_zones, player._dash_wait = [_RangedZone((0, 0), 100)], 0
    assert player._call_escape((0, 0), 1) == (False, False)
    player._call_now = True
    assert player._call_escape((0, 0), 1) == (True, False)


@pytest.mark.parametrize("lane, pressed", [(0, True), (400, False)])
def test_a_shot_on_its_way_to_him_is_a_blow(lane, pressed):
    shot = {"kind": _SHOT_KIND, "x": 250, "y": lane, "direction": 180}
    player = policy()
    spent_dash(player)
    obs = scene("Athena", 1, boss(700), hp=20)
    obs["shots"] = [shot]
    assert (int(player.act(obs)[1]) == CALL) is pressed
    assert player._call_danger is pressed


def test_an_attack_zone_on_him_is_a_blow(monkeypatch):
    player = policy()
    monkeypatch.setattr(player, "_stadium_threats", lambda *_: ([_RangedZone((0, 0), 300)], False, None))
    spent_dash(player)
    assert act(player, "Athena", 1, boss(700), hp=20)[1] == CALL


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


def test_he_does_not_stop_a_dash_with_the_call():
    player = policy()
    act(player, "Zeus", 0, boss())
    player.note_applied_button(DASH)
    player._dodge_cue = None
    keys = [act(player, "Zeus", 4, boss())[1] for _ in range(8)]
    assert CALL not in keys[:2] and CALL in keys


@pytest.mark.parametrize("hp", [60, 20])
def test_a_locked_weave_goes_first(monkeypatch, hp):
    for left, pressed in ((0, True), (2, False)):
        monkeypatch.setattr(HeuristicPolicy, "_weave_lock_left", property(lambda _: left))
        assert (act(policy(), "Athena", 4, boss(), hp=hp)[1] == CALL) is pressed


@pytest.mark.parametrize("flag", ["_leaving_lava", "_on_lava"])
def test_lava_goes_before_even_the_rescue(flag):
    def pressed(lava):
        player = policy()
        choose = player._choose

        def on_it(*args):
            action = choose(*args)
            setattr(player, flag, lava)
            player._call_danger = True
            return 0, IDLE, action[2]

        player._choose = on_it
        return act(player, "Athena", 1, boss(), hp=20)[1] == CALL

    assert pressed(False) and not pressed(True)


@pytest.mark.parametrize("change", [{"screens": ["BoonMenu"]}, {"loading": True}, {"screen": "TraitTray"}])
def test_no_press_under_a_menu_or_while_loading(change):
    assert policy().act(scene("Zeus", None, boss()))[1] == CALL
    assert policy().act({**scene("Zeus", None, boss()), **change})[1] != CALL


@pytest.mark.parametrize("combat", [False, None])
def test_no_press_outside_a_fight(combat):
    obs = scene("Zeus", None, boss())
    obs["room"]["combat"] = combat
    assert policy().act(obs)[1] != CALL


# Whom it must reach

def test_a_wall_stops_all_but_the_seeking_calls():
    for god in ("Zeus", "Dionysus", "Athena", "Poseidon", "Ares"):
        assert act(policy(), god, None, boss(los=False))[1] != CALL
    for god in ("Aphrodite", "Artemis", "Demeter"):
        assert act(policy(), god, None, boss(los=False))[1] == CALL


def test_he_must_see_whom_he_calls_on():
    assert act(policy(), "Aphrodite", None, boss(0, 450))[1] == CALL
    assert act(policy(), "Aphrodite", None, boss(0, 1200))[1] != CALL  # 1,200 is in reach, but below the picture


def test_demeters_winter_is_half_as_high_as_it_is_wide():
    def pressed(x, y):
        return act(policy(), "Demeter", 1, boss(x, y), hp=20)[1] == CALL

    assert pressed(700, 0) and pressed(0, 350)
    assert not pressed(0, 420)


ADD = foe(9, 100, 30, elite=True)


@pytest.mark.parametrize("change", [{"invulnerable": True}, {"x": 700}])
@pytest.mark.parametrize("room", ["C_Boss01", "B_MiniBoss02", "C_Combat05"])
def test_nothing_is_spent_on_an_add_while_the_boss_can_not_be_hit(change, room):
    assert act(policy(), "Zeus", None, boss(**change), ADD, foe(8, 90, -60), room=room)[1] != CALL
    assert act(policy(), "Zeus", None, boss(), ADD, room=room)[1] == CALL


def test_the_boss_is_remembered_when_he_is_not_drawn():
    player = policy()
    act(player, "Zeus", 1, boss(700), ADD, foe(8, 90, -60))
    assert act(player, "Zeus", 4, ADD, foe(8, 90, -60))[1] != CALL
    assert act(policy(), "Zeus", 4, ADD, foe(8, 90, -60))[1] != CALL  # the room says so too


def test_a_missing_bar_counts_as_a_full_one():
    enemy = foe(1, elite=True)
    del enemy["hpFrac"]
    assert act(policy(), "Zeus", 1, enemy, room="C_Combat05")[1] == CALL


# Single pips in a boss fight, by a forecast

def fight(god, start, now, *others, bar=0.8, left=0.6, hp=60, traits=(), room="C_Boss01", **more):
    """The gauge goes from `start` to `now` while the boss's bar goes from `bar` to `left`."""
    player = policy()
    act(player, god, start, boss(1700, hpFrac=bar), *others, hp=hp, traits=traits, room=room)
    return player, act(player, god, now, boss(hpFrac=left, **more), *others, hp=hp, traits=traits, room=room)[1] == CALL


@pytest.mark.parametrize("god", ["Zeus", "Dionysus", "Artemis", "Demeter"])
def test_a_pip_is_spent_when_the_gauge_will_not_fill(god):
    # A fifth of the bar gave 0.5 pips: 1.5 + 0.8 * 0.5 / 0.2 * 0.6 = 2.7.
    assert fight(god, 1.0, 1.5)[1]
    assert not fight(god, 0.5, 2.5)[1]  # 2.5 + 0.8 * 2 / 0.2 * 0.6 = 7.3
    assert not fight(god, 1.0, 1.5, left=0.7)[1]  # too early to tell
    assert fight(god, 1.0, 1.2, left=0.65)[1]  # just enough
    assert not fight(god, 1.0, 1.5, x=1700)[1]
    assert not fight(god, 1.0, 1.5, invulnerable=True)[1]


def test_the_trust_in_the_forecast_decides_a_close_one():
    # The bar gives 5 pips each: 2 + 0.8 * 5 * 0.6 = 4.4, and 1.5 + 2.4 = 3.9.
    assert not fight("Zeus", 1.0, 2.0)[1]
    assert fight("Zeus", 0.5, 1.5)[1]


@pytest.mark.parametrize("god", ["Athena", "Ares", "Poseidon", "Aphrodite"])
def test_the_others_keep_their_pips(god):
    assert not fight(god, 1.0, 1.5)[1]


@pytest.mark.parametrize("god", ["Athena", "Ares", "Aphrodite", "Zeus"])
def test_a_boss_nearly_dead_or_low_health_ends_the_saving(god):
    assert fight(god, 1.0, 1.5, bar=0.2, left=0.1)[1]
    assert not fight(god, 1.0, 1.5, bar=0.13, left=0.11)[1]
    assert fight(god, 1.0, 1.5, left=0.78, hp=24)[1]
    assert not fight(god, 1.0, 1.5, left=0.78, hp=26)[1]
    assert not fight(god, 1.0, 1.5, bar=0.2, left=0.1, x=1700)[1]


def test_spent_pips_count_as_gained():
    player = policy()
    for gauge, bar in ((1.0, 1.0), (2.0, 0.9), (1.0, 0.9), (1.5, 0.8)):
        obs = scene("Zeus", gauge, boss(hpFrac=bar))
        player._observe_call(obs, obs["hero"], boss_bars(obs))
    assert player._call_gained == pytest.approx(1.5)
    # 1.5 + 0.8 * 1.5 / 0.2 * 0.8 = 6.3
    assert not player._call_falls_short(4) and player._call_falls_short(6.4)


def test_two_bosses_share_the_forecast_and_a_dead_one_counts_as_lost():
    other = boss(700, 100, id=2, name="Theseus", hpFrac=1.0)
    # One bar of two lost a fifth: only a tenth of the whole, so he waits.
    assert not fight("Zeus", 1.0, 1.2, other)[1]
    assert fight("Zeus", 1.0, 1.2, other, left=0.5)[1]
    player = policy()
    act(player, "Zeus", 1.0, boss(300, hpFrac=0.1), {**other, "x": 100})
    assert player._boss_share_left() == pytest.approx(0.55)
    act(player, "Zeus", 1.0, {**other, "x": 100})
    assert player._boss_share_left() == pytest.approx(0.5)


def test_a_boss_out_of_view_is_not_dead():
    player = policy()
    act(player, "Zeus", 1.0, boss(780, hpFrac=0.4), boss(100, id=2, hpFrac=1.0))
    act(player, "Zeus", 1.0, boss(100, id=2, hpFrac=1.0))
    assert player._boss_share_left() == pytest.approx(0.7)
    act(player, "Zeus", 1.0)
    assert player._boss_share_left() == pytest.approx(0.7)


def test_hades_has_a_second_bar():
    player = policy()

    def left(bar):
        act(player, "Zeus", 0.5, boss(700, name="Hades", hpFrac=bar), room="D_Boss01")
        return player._boss_share_left()

    assert [left(bar) for bar in (1.0, 0.5, 0.05)] == pytest.approx([1.0, 0.75, 0.525])
    assert [left(bar) for bar in (0.3, 0.7, 1.0, 0.2)][1:] == pytest.approx([0.35, 0.5, 0.1])


def test_smouldering_air_saves_nothing():
    """Its gauge never holds more than the pip, whatever the god."""
    air = ["RegeneratingCappedSuperTrait"]
    for god in ("Zeus", "Aphrodite", "Athena"):
        assert act(policy(), god, 1, boss(), traits=air)[1] == CALL
    for room, enemy in (("C_Boss01", boss), ("C_Combat05", lambda x, **more: foe(1, x, **more))):
        player = policy()
        spent_dash(player)
        blow = enemy(100, windup=WHIRL, invulnerable=True)
        assert (act(player, "Athena", 1, blow, traits=air, room=room)[1] == CALL) is (enemy is boss)


@pytest.mark.parametrize("god", SHIELDS)
def test_a_shield_pip_is_for_a_blow_he_can_not_escape(god):
    def pressed(gained=0.5, windup=WHIRL, ready=False, hp=60, use=god):
        player = policy()
        act(player, use, 1.5 - gained, boss(900, hpFrac=0.8), hp=hp)
        if not ready:
            spent_dash(player)
        return act(player, use, 1.5, boss(100, hpFrac=0.6, windup=windup), hp=hp)[1] == CALL

    assert not pressed(windup=LUNGE)  # he walks out of this one, dash or not

    assert pressed()
    assert not pressed(windup=None)
    assert not pressed(ready=True)
    assert not pressed(gained=1.4)  # the gauge will fill
    assert not pressed(use="Aphrodite")


def test_leaving_the_room_forgets_the_call_and_the_fight():
    player, _ = fight("Zeus", 1.0, 1.5)
    assert player._call is not None and player._boss_bars and player._call_gained
    act(player, "Zeus", 0.0, foe(1, 600), room="C_Combat05")
    assert player._call is None and not player._boss_bars and not player._call_gained
    assert act(player, "Zeus", 1.0, foe(1), foe(2, 160, 40), room="C_Combat05")[1] == CALL


# Once per gauge

def test_he_presses_once_and_again_only_after_a_pause():
    """The gauge never drains: the press did not take."""
    player = policy()
    keys = [act(player, "Zeus", None, boss())[1] for _ in range(45)]
    presses = [index for index, key in enumerate(keys) if key == CALL]
    assert len(presses) >= 2 and presses[1] - presses[0] <= 10
    assert all(later - earlier >= 6 for earlier, later in zip(presses, presses[1:]))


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
    """The HUD is hidden for 0.13 s of game time, and nothing he presses counts."""
    player = policy()
    assert act(player, "Zeus", None, boss())[1] == CALL
    for _ in range(3):
        assert act(player, "Zeus", None, boss(), hud=False)[:2] == [0, IDLE]
    act(player, "Zeus", 3.96, boss())
    assert player._call is not None and not player._call_protected
    idle = policy()
    act(idle, "Zeus", 0, boss())
    assert ATTACK in [act(idle, "Zeus", 0, boss(), hud=False)[1] for _ in range(6)]  # hidden for another reason


@pytest.mark.parametrize("targeted", (True, False))
def test_the_clocks_of_shots_keep_running_behind_the_shield(targeted):
    """Theseus lets his spear go during the last second of the shield."""
    def run(god):
        player = policy(use_call=god is not None)
        theseus = {"id": 2, "name": "Theseus", "x": 900, "y": 0, "los": True, "angle": 180, "hpFrac": 1.0, "boss": True}
        aiming = {**theseus, "windup": {"kind": "pose", "name": "TheseusSpearThrow_Charge", "ago": 0.0}}
        for index in range(15):
            gauge = 4 - 4 * 0.1 * index / 9
            act(player, god, gauge, boss(), aiming if index < 12 else theseus, targeted=targeted and index < 12)
        return player

    shielded, plain = run("Athena"), run(None)
    assert shielded._call_protected
    assert shielded._spear_flies == plain._spear_flies > 0
    assert shielded._spear_aimed is None


def theseus(x=120, y=0, **more):
    return {"id": 2, "name": "Theseus", "x": x, "y": y, "los": True, "angle": 180, "hpFrac": 0.6, "boss": True, **more}


@pytest.mark.parametrize("pose", (None, "TheseusSpearThrow_Charge"))
def test_he_goes_round_theseus_shield_behind_athenas(pose):
    """The Call keeps blows off him; it does not carry the sword through a shield."""
    him = theseus(**({"windup": {"kind": "pose", "name": pose, "ago": 0.4}} if pose else {}))
    player, _, seconds = started("Athena")
    moves = [act(player, "Athena", 4 * (1 - 0.1 * index / seconds), him) for index in range(2, 7)]
    assert player._call_protected
    assert not any(button == ATTACK for _, button, _ in moves)
    assert any(button == IDLE and move for move, button, _ in moves)
    act(player, "Athena", 4 * 0.2 / seconds, him)
    assert not player._call_protected


def test_behind_theseus_back_he_swings_during_the_call():
    player, _, seconds = started("Athena")
    moves = [act(player, "Athena", 4 * (1 - 0.1 * index / seconds), theseus(angle=0)) for index in range(2, 8)]
    assert ATTACK in [button for _, button, _ in moves]


@pytest.mark.parametrize("gain", (0.2, 0.35, 0.5))
def test_a_blow_that_fills_the_gauge_before_the_call_starts_hides_nothing(gain):
    """The pip is spent from the higher gauge; he presses once and the shield ends in time."""
    player = policy()
    threatened(player, "Athena", 2.0)
    player._call = heuristic._CallPress("AthenaShoutTrait", player._game_now, 2.0, 1, 1.5)
    start = player._game_now
    act(player, "Athena", 2.0 + gain, boss())
    pressed, began = [], player._game_now
    for _ in range(30):
        run = player._game_now + 0.11 - began
        pressed.append(act(player, "Athena", 2.0 + gain - min(1.0, run / 1.5), boss())[1] == CALL)
        if player._game_now - began >= 1.5:
            break
        assert player._call is not None, player._game_now - start
    assert not any(pressed) and not player._call_protected


def test_the_wait_for_the_presented_call_has_an_end():
    player = policy()
    assert act(player, "Zeus", None, boss())[1] == CALL
    frozen = [act(player, "Zeus", None, boss(), hud=False) and player._call_frozen for _ in range(12)]
    assert frozen[0] and not any(frozen[7:])


def test_the_shield_also_ends_by_the_clock():
    """A gauge that drains more slowly than it should does not hold it up."""
    player, _, seconds = started("Athena")
    for index in range(2, 200):
        act(player, "Athena", 4 - 0.02 * index, boss())
        if not player._call_protected:
            break
    assert player._call is not None and player._game_now - player._call.began <= seconds - 0.3


def test_the_call_is_over_once_the_gauge_rises_again():
    player, _, _ = started("Athena")
    act(player, "Athena", 2.0, boss())
    assert player._call_protected
    act(player, "Athena", 2.1, boss())
    assert player._call is None and not player._call_protected


@pytest.mark.parametrize("gauge, pressed", ((1.5, True), (3.9, False), (4.0, True)))
def test_a_full_gauge_is_also_for_a_blow_he_can_not_escape(monkeypatch, gauge, pressed):
    player = policy()
    player._boss_bars, player._call_room = {}, None
    act(player, "Athena", gauge, boss(), hp=60)
    monkeypatch.setattr(player, "_call_escape", lambda *_: (True, True))
    monkeypatch.setattr(player, "_call_falls_short", lambda *_: gauge < 3)
    player._call = None
    hud = scene("Athena", gauge, boss(), hp=60)
    press = player._call_press(hud, hud["hero"], (0, 0), 0, False, (True, True))
    assert (press is not None) == pressed


def test_a_surge_does_not_follow_a_boss_out_of_the_picture():
    player, _, seconds = started("Poseidon")
    player._cue_view.off_screen = lambda ident: True
    for x, y in ((150, 0), (0, -900)):
        last = act(player, "Poseidon", 4 * (1 - 0.2 / seconds), boss(x, y))
        assert last[0] == 1, (x, y)  # on where he faces
        seconds -= 0.5


def test_poseidons_way_is_kept_when_a_timed_step_was_due(monkeypatch):
    kept = {}
    for god in ("Poseidon", "Ares"):
        player = policy()
        choose = player._choose

        def pulse(*args, _choose=choose, _player=player, **more):
            result = _choose(*args, **more)
            _player.approach_pulse = True
            return result

        player._choose = pulse
        move, button, _ = act(player, god, None, boss())
        assert button == CALL
        kept[god] = move
    assert kept["Poseidon"] and not kept["Ares"]


def test_the_place_of_an_unseen_boss_is_not_followed(monkeypatch):
    player = policy()
    act(player, "Zeus", 0, boss())
    seen = player._boss_bars[1].place
    monkeypatch.setattr(heuristic, "cue_in_view", lambda *_: False)
    act(player, "Zeus", 0, boss(x=2500))
    assert player._boss_bars[1].place == seen


def test_no_dodge_from_before_the_shield_counts_after_it():
    player, _, seconds = started("Athena")
    player._dodge_cue, player._whirl_cue = (("x",), 0.0, 3), (("y",), 0.0)
    player._bolt_origins["z"] = None
    player._bow_move = 3
    act(player, "Athena", 4 * 0.2 / seconds, boss())
    assert player._dodge_cue is player._whirl_cue is None
    assert not player._bolt_origins and not player._bow_move


def test_ares_may_start_his_surge_standing_beside_a_pit():
    for god, pressed in (("Ares", True), ("Poseidon", False)):
        player = policy()
        player._dash_clears_pits = lambda *args, **more: False
        assert (act(player, god, None, boss(80))[1] == CALL) is pressed
    player = policy()
    assert act(player, "Ares", None, boss(150))[:2] == [0, CALL]  # nor does he step without need


def test_a_surge_starts_on_the_clear_heading_next_to_his():
    player = policy()
    player._walk_clears_walls = lambda obs, position, move, *args, **more: move != 1
    move, button, _ = act(player, "Poseidon", None, boss(300))
    assert button == CALL and move in (2, 8)


def test_beams_fuses_and_petrifying_shots_are_nothing_behind_the_shield():
    def reactions(protected):
        player, _, seconds = started("Athena")
        gauge = 4 * (1 - 0.2 / seconds)
        if not protected:
            player._call = None
        seen = []
        player._dodge_petrify = lambda obs, position, move, button, check: seen.append("petrify") or (move, button)
        player.elysium_splitter_steps = True
        player._splitshot_step = lambda obs, position, move, button, check: seen.append("splitter") or (move, button)
        player._off_brimstone = lambda obs, position, action, fuses: seen.append("beam") or action
        obs = scene("Athena", gauge, boss(400))
        obs["beams"] = [{"est": True, "x": 300, "y": 0, "estBearing": 180, "firedAt": 0.2}]
        obs["breakables"] = [{"name": "BlastCubeFused", "id": 7, "x": 40, "y": 0, "fusing": True}]
        fused = player.act(obs)[1] == DASH or player._emergency_move
        return seen, fused

    assert reactions(False)[1] and {"petrify", "beam", "splitter"} == set(reactions(False)[0])
    assert reactions(True) == ([], False)


# The wrappers after the policy

def test_no_wrapper_turns_or_replaces_a_press():
    player = policy()
    wrapped = UnstickPolicy(player)
    wrapped._escape, wrapped._escape_move = 5, 3  # a sidestep is under way
    action = wrapped.act(scene("Poseidon", None, boss(300)))
    assert action[:2].tolist() == [1, CALL]
    assert wrapped.reflex_movement  # which also pauses the navigator


def test_a_press_that_was_not_sent_is_forgotten():
    player = policy()
    assert act(player, "Zeus", None, boss())[1] == CALL
    player.note_applied_button(CALL)
    assert player._call is not None
    player.note_applied_button(DASH)
    assert player._call is None
    player, *_ = started("Athena")
    player._previous_button = CALL
    player.note_applied_button(IDLE)
    assert player._call is not None  # it drains, so it was sent


def test_a_special_that_gives_way_does_not_cost_the_swing_its_pause():
    player = policy(nova_weave=True)
    player._choose = lambda *_: (0, SPECIAL, 0)
    player._attack_cooldown = 3
    assert act(player, "Zeus", 4, boss())[1] == CALL
    assert player._attack_cooldown == 2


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


# With the bridge's picture in the frames (handoff 234): bosses out of it

VIEW = {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}


def look(player, *args, view=VIEW, **more):
    return [int(value) for value in player.act({**scene(*args, **more), "view": view})]


def test_the_bar_of_a_boss_he_has_not_seen_yet_counts():
    player = policy()
    look(player, "Zeus", 1.0, boss(2500, hpFrac=0.8))
    assert player._boss_share_left() == pytest.approx(0.8)
    assert player._boss_bars[1].place is None  # the bar says nothing of where he is
    look(player, "Zeus", 1.5, boss(-3000, hpFrac=0.6))
    assert player._boss_share_left() == pytest.approx(0.6) and player._boss_bars[1].place is None


def test_a_boss_who_dashed_out_is_not_dead_because_his_place_is_empty():
    player, other = policy(), boss(200, 100, id=2, name="Theseus", hpFrac=1.0)
    look(player, "Zeus", 1.0, boss(300, hpFrac=0.8), other)
    look(player, "Zeus", 1.0, boss(2500, hpFrac=0.6), other)
    assert player._boss_share_left() == pytest.approx(0.8)
    assert player._boss_bars[1].place == (300, 0)
    look(player, "Zeus", 1.0, other)  # now his bar is gone too
    assert player._boss_share_left() == pytest.approx(0.5)


def test_the_forecast_goes_on_while_the_boss_is_out_of_the_picture():
    def pressed(left):
        player = policy()
        look(player, "Zeus", 1.0, boss(300, hpFrac=0.8))
        look(player, "Zeus", 1.5, boss(2500, hpFrac=left))
        assert player._call_falls_short(4) == (left == 0.6)
        return look(player, "Zeus", 1.5, boss(2500, hpFrac=left), foe(9, 100, 30, elite=True), hp=60)[1] == CALL

    assert not pressed(0.6) and not pressed(0.75)  # nor is a pip spent on an add


def test_with_the_picture_he_calls_on_a_boss_in_it_only():
    assert look(policy(), "Aphrodite", None, boss(300))[1] == CALL
    for view in (VIEW, None):
        player = policy()
        look(player, "Aphrodite", 0, boss(1150))
        assert look(player, "Aphrodite", None, boss(1400), view=view)[1] != CALL  # remembered, 1,150 away


@pytest.mark.parametrize("god", ["Poseidon", "Ares"])
@pytest.mark.parametrize("name", [SEARCH_NAME, "Minotaur"])
def test_a_surge_is_not_steered_to_a_place_with_nobody_in_the_picture(god, name):
    player, _, seconds = started(god, boss(300))
    player._last_seen.apply = lambda obs, *_: {**obs, "enemies": [
        {"id": -234, "name": name, "x": 0, "y": -900, "hpFrac": 1.0, "los": False, "lastSeen": True}]}
    move = look(player, god, 4 * (1 - 0.2 / seconds))[0]
    assert move == (1 if god == "Poseidon" else 0)  # on where he faces; Ares' blades turn round him
