"""Keep pursuing the spawner when its summons take damage near the bank."""

import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import ATTACK, CAST, DASH, IDLE, aim_sector
from agent.env.combat import bank_pulse_reach
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy, heuristic


@pytest.fixture
def bank(monkeypatch):
    """Local combat geometry from live080, frame 74800."""
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat02", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Combat02 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "B_Combat02", "depth": 18, "combat": True},
        "hero": {"x": 3622, "y": 7687.4, "angle": 270, "castAmmo": 3},
        "hud": True,
        "doors": [{"id": 543985, "x": 6404.9, "y": 6600.2},
                  {"id": 543989, "x": 6108.1, "y": 7174.7}],
        "enemies": [{"id": 1, "name": "LightSpawnerElite", "x": 3691.8, "y": 6571.3,
                     "armorFrac": 1, "los": True},
                    {"id": 2, "name": "SwarmerElite", "x": 3552.3, "y": 6661,
                     "hpFrac": 1, "los": True},
                    *[{"id": key, "name": "SwarmerElite", "x": x, "y": y, "armorFrac": 1, "los": True}
                      for key, (x, y) in enumerate(((3649.9, 6506.8), (3736.8, 6468.6),
                                                   (3545, 6597.6), (3885.6, 6446.9),
                                                   (3801.7, 6482.9)), start=3)]],
        "breakables": [{"name": "BreakableAsphodel", "x": x, "y": y}
                       for x, y in ((3032.1, 6919), (3071.9, 6913.6), (3193.3, 7692.2),
                                    (4046.8, 6590.4), (4004.8, 6565.5), (3974, 6613.5),
                                    (4023.4, 6632.4))],
        "elapsed_frames": 7,
    }
    aligned, mirror = grid.alignment(obs["doors"])
    assert aligned
    return obs, navigation.LavaView(obs, grid, mirror)


def test_reaches_and_attacks_the_spawner_from_the_recorded_bank(bank):
    obs, view = bank
    hero = obs["hero"]
    spawner = obs["enemies"][0]
    goal = spawner["x"], spawner["y"]
    assert view.intervals((hero["x"], hero["y"]), goal)

    policy, navigator = UnstickPolicy(HeuristicPolicy()), navigation.Navigator({}, {})
    policy.configure_bank_pulses(bank_pulse_reach(1))
    # 403 decisions since ordinary steps replaced pulses on open ground (385
    # before), but sooner on the clock: 61.5 s against 76.1 s.
    for step in range(1, 451):
        start = hero["x"], hero["y"]
        action = policy.act(obs)
        pulse = policy.short_bank_pulse
        move, button, aim = map(int, navigator.adjust(
            action, obs, frame=7 * step, paused=policy.reflex_movement,
            approach_pulse=policy.approach_pulse,
            bank_guard=policy.bank_pulse_guard if pulse else None))
        policy.note_applied_movement(move)
        if button != action[1]:
            policy.note_applied_button(button)
        spawner_aim = aim_sector(math.atan2(start[1] - goal[1], goal[0] - start[0]))
        if button == ATTACK and aim == spawner_aim and math.dist(start, goal) <= policy.base.config.attack_range:
            assert view.grid.attack_clear(planner.transform(start, view.mirror),
                                          planner.transform(goal, view.mirror))
            return
        if button == CAST:
            hero["castAmmo"] -= 1
        if move:
            stride = planner.LAVA_DASH_DISTANCE if button == DASH else (18 if pulse else 50)
            end = view.end(start, move, stride)
            if button == DASH or view.terrain_clear(start, end):
                assert not view.intervals(end, end)
                hero.update(x=end[0], y=end[1], angle=(move - 1) * 45)
    pytest.fail("the hero never reached melee range and swung towards the spawner")


def test_summon_damage_does_not_reset_spawner_progress(bank):
    obs, _ = bank
    policy = HeuristicPolicy()
    policy.configure_bank_pulses(bank_pulse_reach(1))
    policy.act(obs)
    policy.act(obs)
    before = policy._island_stuck_decisions
    obs["enemies"][1]["hpFrac"] = 0.5
    policy.act(obs)
    assert policy._island_stuck_decisions > before

    obs["enemies"][0]["armorFrac"] = 0.5
    policy.act(obs)
    assert policy._island_stuck_decisions == 0


def test_biting_summon_gets_one_swing_then_the_route_resumes(bank):
    obs, _ = bank
    policy = HeuristicPolicy(infer_stalls=False)
    policy.configure_bank_pulses(bank_pulse_reach(1))
    hero = obs["hero"]
    summon = obs["enemies"][1]
    summon.update(x=hero["x"] + 600, y=hero["y"])  # in view before it bites
    policy.act(obs)
    pursuit = policy._spawner_pursuit
    assert pursuit is not None
    summon.update(x=hero["x"] + 100, y=hero["y"], firedAgo=0.2)
    _, button, aim = policy.act(obs)
    assert (button, aim) == (ATTACK, 0)
    assert policy._spawner_pursuit == pursuit

    summon["hpFrac"] = 0.5
    before = policy._island_stuck_decisions
    move, button, _ = policy.act(obs)
    assert button != ATTACK and move
    assert policy._spawner_pursuit == pursuit
    assert policy._island_stuck_decisions > before


@pytest.mark.parametrize("second_spawner", [False, True])
def test_exhausted_spawner_is_deferred(bank, monkeypatch, second_spawner):
    obs, _ = bank
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    key = policy._spawner_pursuit
    assert key is not None
    if second_spawner:
        obs["enemies"].append(dict(obs["enemies"][0], id=9, x=3720))

    approach = policy._combat_approach
    approach.no_route = True
    assert policy._following_approach
    monkeypatch.setattr(approach, "island_searches_spent", lambda enemy_key: enemy_key == key[1:])
    policy.act(obs)
    until = policy._spawner_deferred[key]
    assert until - policy._decision_index == heuristic._SPAWNER_RETRY_DECISIONS
    if second_spawner:
        assert policy._spawner_pursuit[1] == 9
        obs["enemies"].pop()
    else:
        assert policy._spawner_pursuit is None

    while policy._decision_index < until - 1:
        policy.act(obs)
        assert policy._spawner_pursuit is None
    policy.act(obs)
    assert policy._spawner_pursuit == key


def test_gives_up_after_a_bounded_stall_even_with_search_left(bank, monkeypatch):
    obs, _ = bank
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(heuristic, "_SPAWNER_STALL_DECISIONS", 3)
    # Simulate replans that report progress along a leg at the same pose.
    monkeypatch.setattr(policy._combat_approach, "route_progress",
                        lambda position, enemy=None: navigation.COMBAT_GUARD_STEP if enemy else None)
    for _ in range(3):
        policy.act(obs)
        assert policy._spawner_pursuit is not None
    policy.act(obs)
    assert policy._spawner_pursuit is None
    (until,) = policy._spawner_deferred.values()
    assert until - policy._decision_index == heuristic._SPAWNER_TIMEOUT_RETRY_DECISIONS


def test_pacing_new_ground_without_getting_nearer_ends_the_pursuit(bank, monkeypatch):
    obs, _ = bank
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(heuristic, "_SPAWNER_NO_NEARER_DECISIONS", 6)
    monkeypatch.setattr(policy._combat_approach, "route_progress",
                        lambda position, enemy=None: navigation.COMBAT_GUARD_STEP if enemy else None)
    policy.act(obs)
    for _ in range(5):
        obs["hero"]["x"] += 60  # along the bank, away from the spawner
        policy.act(obs)
        assert policy._spawner_pursuit is not None
        assert policy._spawner_progress_at == policy._decision_index
    obs["hero"]["x"] += 60
    policy.act(obs)
    assert policy._spawner_pursuit is None


def test_a_given_up_spawner_is_not_the_target_and_keeps_the_narrow_pulse(bank, monkeypatch):
    obs, _ = bank
    policy = HeuristicPolicy(infer_stalls=False)
    policy.configure_bank_pulses(bank_pulse_reach(1))
    policy.act(obs)
    policy.act(obs)
    spawner = policy._spawner_pursuit[1]
    policy._island_stuck_decisions = 300
    policy.bank_pulse_guard = 30
    policy._spawner_nearer_at = -10_000
    asked = []
    move = navigation.CombatApproach.move
    # On the class: the narrow-bank recovery replaces the approach object.
    monkeypatch.setattr(navigation.CombatApproach, "move", lambda self, o, p, enemy, *a, **k: (
        asked.append(enemy["id"]) or move(self, o, p, enemy, *a, **k)))
    for _ in range(5):
        policy.act(obs)
    assert policy._spawner_pursuit is None
    assert asked and spawner not in asked
    assert policy.bank_pulse_guard == 30


def test_a_bomber_beside_the_hero_also_gets_a_swing(bank):
    obs, _ = bank
    policy = HeuristicPolicy(infer_stalls=False)
    policy.configure_bank_pulses(bank_pulse_reach(1))
    hero = obs["hero"]
    obs["enemies"][1].update(x=hero["x"] + 600, y=hero["y"])  # in view before it attacks
    policy.act(obs)
    pursuit = policy._spawner_pursuit
    obs["enemies"][1].update(name="BloodlessNaked", x=hero["x"] + 100, y=hero["y"], firedAgo=0.2)
    _, button, aim = policy.act(obs)
    assert (button, aim) == (ATTACK, 0)
    assert policy._spawner_pursuit == pursuit


def test_same_bank_spawner_does_not_change_normal_combat(bank, monkeypatch):
    obs, view = bank
    hero = obs["hero"]
    spawner, summon = obs["enemies"][:2]
    spawner.update(x=hero["x"] + 180, y=hero["y"])
    summon.update(x=hero["x"], y=hero["y"] + 100, firedAgo=0.2)
    assert not view.intervals((hero["x"], hero["y"]), (spawner["x"], spawner["y"]))
    policy = HeuristicPolicy(infer_stalls=False)
    actual = [tuple(policy.act(obs)) for _ in range(12)]
    assert policy._spawner_pursuit is None
    monkeypatch.setattr(heuristic, "_ISLAND_SPAWNERS", set())
    normal = HeuristicPolicy(infer_stalls=False)
    assert actual == [tuple(normal.act(obs)) for _ in range(12)]


def _walk_to_swing(obs, view, seconds):
    """Closed loop with still enemies: (time to a close swing, pulses, steps)."""
    hero, spawner = obs["hero"], obs["enemies"][0]
    policy, navigator = UnstickPolicy(HeuristicPolicy()), navigation.Navigator({}, {})
    policy.configure_bank_pulses(bank_pulse_reach(1))
    frame = pulses = steps = 0
    while frame * 0.05 < seconds:
        start = hero["x"], hero["y"]
        action = policy.act(obs)
        pulse = policy.short_bank_pulse and int(action[1]) == IDLE
        move, button, _ = map(int, navigator.adjust(
            action, obs, frame=frame, paused=policy.reflex_movement, approach_pulse=policy.approach_pulse,
            bank_guard=policy.base.bank_pulse_guard if pulse else None))
        policy.note_applied_movement(move)
        if button != action[1]:
            policy.note_applied_button(button)
        if button == ATTACK and math.dist(start, (spawner["x"], spawner["y"])) <= policy.base.config.attack_range:
            return frame * 0.05, pulses, steps
        if move:
            dash = button == DASH
            end = view.end(start, move, planner.LAVA_DASH_DISTANCE if dash else 18 if pulse else 53)
            if not pulse and not dash:
                # The key may stay down for the whole guard segment.
                assert not view.intervals(start, view.end(start, move, navigation.COMBAT_GUARD_STEP))
            if dash or view.terrain_clear(start, end):
                assert not view.intervals(end, end)
                hero.update(x=end[0], y=end[1], angle=(move - 1) * 45)
            pulses += pulse
            steps += not pulse and not dash
        obs["elapsed_frames"] = 7 if pulse else 2
        frame += obs["elapsed_frames"]
    pytest.fail("never reached the spawner")


def test_open_ground_on_a_crossing_route_is_walked(bank, monkeypatch):
    obs, view = bank
    monkeypatch.setattr(navigation.CombatApproach, "_shut_slot", lambda *args: False)  # else he goes round the edge
    seconds, pulses, steps = _walk_to_swing(obs, view, 120)
    assert steps > pulses  # every one of these was a pulse before
    assert pulses  # the edge itself still gets them


def test_he_goes_round_the_slot_at_the_edge(bank):
    """61 s of taps before handoff 422, with open ground beside it."""
    obs, view = bank
    seconds, pulses, _ = _walk_to_swing(obs, view, 120)
    assert seconds < 10 and not pulses


def test_open_walk_needs_the_whole_guard_segment_dry(bank):
    _, view = bank
    start = 3622, 7687.4
    open_moves = [move for move in range(1, 9) if view.open_walk(start, move)]
    assert open_moves
    for move in range(1, 9):
        wet = view.intervals(start, view.end(start, move, navigation.COMBAT_GUARD_STEP))
        assert not (wet and view.open_walk(start, move))
    move = open_moves[0]
    x, y = view.end(start, move, navigation.COMBAT_GUARD_STEP)
    assert not view.open_walk(start, move, [(x, y, 40.0)])


def test_navigator_stops_a_planned_walk_that_the_edge_has_come_too_close_for(bank):
    obs, view = bank
    hero = obs["hero"]
    up = 3
    kwargs = dict(frame=0, paused=True, approach_pulse=True)
    assert view.open_walk((hero["x"], hero["y"]), up)
    assert navigation.Navigator({}, {}).adjust([up, IDLE, 0], obs, **kwargs)[0] == up
    # The pose at input time is nearer the bank than the one planned from.
    while view.open_walk((hero["x"], hero["y"]), up):
        hero["y"] -= 10
    assert not view.intervals((hero["x"], hero["y"]), (hero["x"], hero["y"]))
    short = view.end((hero["x"], hero["y"]), up, navigation.COMBAT_WALK_STEP)
    assert not view.intervals((hero["x"], hero["y"]), short)  # only the recheck refuses it
    assert navigation.Navigator({}, {}).adjust([up, IDLE, 0], obs, **kwargs)[0] == 0


def test_a_pursuit_takes_skull_lunges_but_no_other_wind_up(bank):
    obs, _ = bank
    hero = obs["hero"]
    lunge = {"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.1}
    skull = {"id": 20, "name": "SwarmerElite", "x": hero["x"] + 120, "y": hero["y"], "angle": 180, "hpFrac": 1,
             "los": True, "windup": lunge}
    policy = HeuristicPolicy()
    policy.configure_bank_pulses(bank_pulse_reach(1))
    policy.act(obs)
    assert policy._spawner_pursuit is not None
    obs["enemies"].append(skull)
    policy.act(obs)
    assert policy._dodge_cue is None and policy._previous_button != DASH
    skull.update(name="BloodlessNaked", windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.1})
    policy.act(obs)
    assert policy._recovery_target == (20, "BloodlessNaked")


def test_a_pursuit_that_gets_no_closer_dodges_skull_lunges_again(bank):
    obs, _ = bank
    hero = obs["hero"]
    policy = HeuristicPolicy()
    policy.configure_bank_pulses(bank_pulse_reach(1))
    policy.act(obs)
    obs["enemies"].append({"id": 20, "name": "SwarmerElite", "x": hero["x"] + 120, "y": hero["y"], "angle": 180,
                           "hpFrac": 1, "los": True, "windup": {"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.1}})
    policy.act(obs)
    assert policy._recovery_target is None
    policy._spawner_progress_at -= heuristic._SKULL_LUNGE_PROGRESS_DECISIONS
    policy.act(obs)
    assert policy._spawner_pursuit is not None
    assert policy._recovery_target == (20, "SwarmerElite")


def test_skull_lunges_are_dodged_without_a_pursuit():
    obs = {"room": {"name": "B_Combat05", "depth": 14, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0},
           "enemies": [{"id": 20, "name": "SwarmerElite", "x": 150, "y": 0, "angle": 180, "hpFrac": 1, "los": True,
                        "windup": {"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.1}}]}
    policy = HeuristicPolicy()
    policy.act(obs)
    assert policy._recovery_target == (20, "SwarmerElite")
    # In Tartarus he walks off the lunge's line instead (handoff 225).
    obs["room"] = {"name": "A_Combat05", "depth": 4, "combat": True}
    policy = HeuristicPolicy()
    move, button, _ = policy.act(obs)
    assert policy._lout_lunges and button != DASH and move not in (0, 1, 5)


@pytest.fixture
def two_banks(monkeypatch):
    grid = planner.RoomGrid({
        "anchors": {"1": (100, 200)},
        "blocking_polygons": [], "gap_polygons": [],
        "lava_polygons": [{"id": 1, "vertices": [(400, -2000), (900, -2000),
                                                 (900, 2000), (400, 2000)]}],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    return {
        "room": {"name": "B_Test", "combat": True},
        "hero": {"x": 250, "y": 200, "angle": 0},
        "doors": [{"id": 1, "x": 100, "y": 200}],
        "enemies": [
            {"id": 1, "name": "LightSpawnerElite", "x": 1050, "y": 200, "hpFrac": 1, "los": True},
            {"id": 2, "name": "SwarmerElite", "x": 320, "y": 200, "hpFrac": 1, "los": True},
        ],
        "elapsed_frames": 2,
    }


def test_stalled_pursuit_swings_at_a_summon_after_crossing(two_banks):
    obs = two_banks
    spawner, summon = obs["enemies"]
    spawner["x"] = 1250
    policy = HeuristicPolicy()
    near_bank = [tuple(policy.act(obs)) for _ in range(15)]
    assert all(button != ATTACK for _, button, _ in near_bank)
    pursuit = policy._spawner_pursuit
    assert pursuit is not None

    obs["hero"]["x"] = 1000
    summon.update(x=1000, y=130)
    actions = [tuple(policy.act(obs)) for _ in range(15)]
    assert policy._stall_origin == (1000, 200)
    assert any((button, aim) == (ATTACK, 2) for _, button, aim in actions)
    assert policy._spawner_pursuit == pursuit


def test_prefers_the_spawner_on_the_hero_side(two_banks):
    obs = two_banks
    obs["enemies"].append(dict(obs["enemies"][0], id=3, x=180))
    obs["hero"]["angle"] = 180
    policy = HeuristicPolicy()
    _, button, aim = policy.act(obs)
    assert (button, aim) == (ATTACK, 4)
    assert policy._spawner_pursuit is None
