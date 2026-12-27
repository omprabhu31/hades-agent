"""Chosen movement through the normal policy entry point."""
import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.elysium_splitter import SplitterThreat

RIGHT, UP, LEFT = 1, 3, 5


def scene(*events, hero=(0, 0), room="C_Combat99", enemies=()):
    return {"room": {"name": room, "depth": 31, "combat": True}, "screen": "InGameUI",
            "hero": {"x": hero[0], "y": hero[1], "angle": 0}, "enemies": list(enemies),
            "splitShotEvents": list(events), "traps": [], "breakables": []}


def policy_with_intent(monkeypatch, move=0, button=ATTACK):
    policy = HeuristicPolicy()
    monkeypatch.setattr(policy, "_choose", lambda *_: (move, button, LEFT))
    return policy


def test_nearby_orb_turns_a_head_on_step_and_releases_a_rooted_swing(monkeypatch):
    policy = policy_with_intent(monkeypatch, RIGHT)
    launch = dict(kind="launch", x=210, y=0, bearing=180, age=0.05)
    move, button, aim = policy.act(scene(launch))
    assert move not in (0, RIGHT)
    assert abs(combat_direction(move - 1)[1]) > 0.5
    assert (button, aim) == (IDLE, LEFT)


def test_elite_side_orb_is_guarded_without_the_centre_orb(monkeypatch):
    launch = dict(kind="launch", x=-200, y=115, bearing=0, age=0.03)
    assert policy_with_intent(monkeypatch, button=IDLE).act(scene(launch))[0] == 0
    launch["elite"] = True
    assert policy_with_intent(monkeypatch, button=IDLE).act(scene(launch))[0] != 0


def test_seen_pop_replaces_the_flight_and_then_releases_the_hold(monkeypatch):
    policy = policy_with_intent(monkeypatch, button=IDLE)
    launch = dict(kind="launch", x=-255, y=0, bearing=0, age=0)
    assert policy.act(scene(launch, hero=(0, 160)))[0] == 0
    pop = dict(kind="pop", x=-51, y=0, age=0)
    move = policy.act(scene(pop))[0]
    assert move and combat_direction(move - 1)[0] > 0
    # Past the close shard front, even along the old flight line.
    for _ in range(8):
        action = policy.act(scene())
    assert action[0] == 0
    # Without retirement, the original flight would now be at this position.
    assert policy.act(scene(hero=(370, 0)))[0] == 0


def test_walk_does_not_enter_the_burst_and_leaves_existing_dash_alone(monkeypatch):
    pop = dict(kind="pop", x=110, y=0, age=0.08)
    move = policy_with_intent(monkeypatch, RIGHT, IDLE).act(scene(pop))[0]
    assert move != RIGHT
    assert tuple(policy_with_intent(monkeypatch, UP, DASH).act(scene(pop))) == (UP, DASH, LEFT)
    assert policy_with_intent(monkeypatch, RIGHT, IDLE).act(scene(pop, room="B_Combat01"))[0] == RIGHT


def test_last_part_of_drawn_charge_changes_the_chosen_step(monkeypatch):
    enemy = dict(id=7, name="SplitShotUnit", x=165, y=0, angle=180,
                 windup=dict(name="EnemyWretchCasterAttackCharge_SplitShot", ago=0.05))
    assert policy_with_intent(monkeypatch, RIGHT, IDLE).act(scene(enemies=[enemy]))[0] == RIGHT
    enemy["windup"]["ago"] = 0.45
    assert policy_with_intent(monkeypatch, RIGHT, IDLE).act(scene(enemies=[enemy]))[0] != RIGHT


@pytest.mark.parametrize(("point", "drawn"), [
    ((1000, 0), True), ((-950, 0), True), ((0, -440), True), ((0, 530), True),
    ((1100, 0), False), ((-1005, 0), False), ((0, -451), False), ((0, 540), False),
])
def test_splitter_windup_uses_the_wider_known_picture_only(point, drawn):
    enemy = dict(id=7, name="SplitShotUnit", x=point[0], y=point[1], angle=180,
                 windup=dict(name="EnemyWretchCasterAttackCharge_SplitShot", ago=0.45))
    view = dict(x=0, y=0, halfWidth=1199.5, halfHeight=674.5)
    obs = dict(scene(enemies=[enemy]), view=view)
    threat = SplitterThreat()

    def unobstructed(_point, _angle, reach):
        return reach

    assert bool(threat.observe(obs, (0, 0), 1.0, unobstructed)) is drawn
    assert not threat.observe(dict(obs, view=None), (0, 0), 1.0, unobstructed)
    enemy["name"] = "HeavyRanged"
    assert not threat.observe(obs, (0, 0), 1.0, unobstructed)


@pytest.mark.parametrize(("point", "drawn"), [
    ((463, 0), True), ((-463, 0), True), ((0, -201), True), ((0, 201), True),
    ((466, 0), False), ((-466, 0), False), ((0, -204), False), ((0, 204), False),
])
def test_splitter_windup_keeps_its_least_clearances_when_zoomed_in(point, drawn):
    enemy = dict(id=7, name="SplitShotUnit", x=point[0], y=point[1], angle=180,
                 windup=dict(name="EnemyWretchCasterAttackCharge_SplitShot", ago=0.45))
    obs = dict(scene(enemies=[enemy]), view=dict(x=0, y=0, halfWidth=564.5, halfHeight=317.4))
    assert bool(SplitterThreat().observe(obs, (0, 0), 1.0, lambda _point, _angle, reach: reach)) is drawn


def test_safe_stationary_swing_is_preserved_at_the_edge_of_a_pop(monkeypatch):
    pop = dict(kind="pop", x=155, y=0, age=0.05)
    assert tuple(policy_with_intent(monkeypatch, RIGHT).act(scene(pop))) == (0, ATTACK, LEFT)


def test_predicted_wall_impact_turns_a_step_before_the_pop(monkeypatch):
    policy = policy_with_intent(monkeypatch, LEFT, IDLE)
    monkeypatch.setattr(policy, "_projectile_wall_stop", lambda *_: 220)
    launch = dict(kind="launch", x=-200, y=0, bearing=0, age=0.22)
    # Wall impact is at x=75, about 0.17 s after this observation.
    move, button, _ = policy.act(scene(launch, hero=(215, 0)))
    assert move != LEFT
    assert button == IDLE


def test_ownerless_pop_is_avoided_without_a_seen_launch(monkeypatch):
    policy = policy_with_intent(monkeypatch, button=IDLE)
    move, button, _ = policy.act(scene(dict(kind="pop", x=-80, y=0, age=0)))
    assert (move, button) == (RIGHT, DASH)


def test_malformed_splitshot_events_leave_the_planned_step_alone(monkeypatch):
    policy = policy_with_intent(monkeypatch, RIGHT, IDLE)
    malformed = (False, {}, {"kind": "pop", "x": 0, "y": 0},
                 {"kind": "pop", "x": [], "y": 0, "age": 0},
                 {"kind": "pop", "x": 0, "y": 0, "age": float("nan")},
                 {"kind": "pop", "x": 0, "y": 0, "age": -0.1},
                 {"kind": "launch", "x": 0, "y": 0, "age": 0, "bearing": "east"})
    assert tuple(policy.act(scene(*malformed))) == (RIGHT, IDLE, LEFT)
    assert tuple(policy.act(dict(scene(), splitShotEvents={"kind": "pop"}))) == (RIGHT, IDLE, LEFT)


def test_splitter_dodge_respects_the_active_spawn_guard():
    pop = dict(kind="pop", x=-80, y=0, age=0)
    view = dict(scene(pop), spawns=[{"x": 100, "y": 0}])
    move, _, _ = HeuristicPolicy().act(view)
    assert move and combat_direction(move - 1)[0] <= 1e-6


def test_splitter_dodge_respects_the_armed_plate_skirt(monkeypatch):
    pop = dict(kind="pop", x=-80, y=0, age=0)
    view = dict(scene(pop), traps=[{"name": "SpikeTrap", "x": 180, "y": 0, "disabled": False}])
    move, _, _ = policy_with_intent(monkeypatch, button=IDLE).act(view)
    assert move not in (0, RIGHT)


def test_the_walk_to_an_enemy_gives_way_to_an_orb_but_a_dodge_does_not(monkeypatch):
    """235: the planner marks its walk as a reflex too, only to keep the wrappers off its route."""
    launch = dict(kind="launch", x=210, y=0, bearing=180, age=0.05)
    for planned in (True, False):
        policy = HeuristicPolicy()

        def choose(*_):
            policy.reflex_movement = True
            policy._following_approach = policy.approach_pulse = planned
            return RIGHT, IDLE, LEFT

        monkeypatch.setattr(policy, "_choose", choose)
        move = policy.act(scene(launch))[0]
        assert move and (move != RIGHT) == planned and policy.reflex_movement
        assert not planned or not (policy._following_approach or policy.approach_pulse)


def burst(monkeypatch, move=0, button=ATTACK, *, gap=30, age=0.04, before=None, **rows):
    """His action when an orb bursts `gap` units to his left (handoff 266)."""
    policy = policy_with_intent(monkeypatch, move, button)
    policy.act(dict(scene(), **rows))
    if before is not None:
        before(policy)
    pop = dict(kind="pop", x=-gap, y=0, age=age)
    return policy, tuple(policy.act(dict(scene(pop), **rows)))


def test_he_dashes_when_an_orb_bursts_on_him(monkeypatch):
    """The orb's hit stuns him until its ten shards go: no step gets him away."""
    policy, (move, button, aim) = burst(monkeypatch)
    assert move and (button, aim) == (DASH, LEFT) and policy.reflex_movement
    _, (move, button, _) = burst(monkeypatch, move=UP, button=IDLE)
    assert (move, button) == (UP, DASH)  # the way he meant to go, if it is safe


def test_no_dash_at_a_burst_that_is_far_or_over(monkeypatch):
    assert burst(monkeypatch, gap=130)[1][1] != DASH
    assert burst(monkeypatch, age=0.19)[1][1] != DASH
    assert burst(monkeypatch, age=0.15)[1][1] == DASH  # 0.05 s left: worth a try
    assert burst(monkeypatch, gap=95, age=0)[1][1] != DASH  # 0.26 s left: the next decision is soon enough


def test_a_burst_too_late_to_dash_does_not_hide_the_next(monkeypatch):
    policy = policy_with_intent(monkeypatch)
    pops = [dict(kind="pop", x=-30, y=0, age=0.18), dict(kind="pop", x=30, y=0, age=0.06)]
    assert policy.act(scene(*pops))[1] == DASH


def test_the_burst_dash_does_not_land_on_a_chariot(monkeypatch):
    chariot = dict(id=5, name="Chariot", x=400, y=0, angle=0)
    ends = {}
    for enemies in ((), (chariot,)):
        _, (move, button, _) = burst(monkeypatch, RIGHT, IDLE, enemies=list(enemies))
        assert button == DASH
        ends[bool(enemies)] = combat_direction(move - 1)[0]
    assert ends[False] > 0.9 > ends[True]


def test_the_burst_dash_keeps_out_of_a_flame_wheels_blast(monkeypatch):
    wheel = dict(id=5, name="ChariotSuicide", x=380, y=0, angle=180,
                 windup={"name": "SuicideChariotAttackCharge", "ago": 0.2})
    ends = {}
    for enemies in ((), (wheel,)):
        policy, (move, button, _) = burst(monkeypatch, RIGHT, IDLE, enemies=list(enemies))
        assert button == DASH
        ends[bool(enemies)] = combat_direction(move - 1)[0]
    assert ends[False] > 0.9 > ends[True]


def test_the_burst_dash_waits_for_its_charge(monkeypatch):
    def spent(policy):
        policy._dash_wait, policy._dash_at = 5, policy._game_now
    assert burst(monkeypatch, before=spent)[1][1] != DASH


def test_the_burst_dash_does_not_land_on_an_armed_plate(monkeypatch):
    traps = [{"name": "SpikeTrap", "x": 0, "y": -450, "disabled": False}]
    policy, (move, button, _) = burst(monkeypatch, move=UP, button=IDLE, traps=traps)
    assert button == DASH and move != UP


def test_a_worse_danger_keeps_its_walk_unless_the_orb_hit_him(monkeypatch):
    for gaps, dashes in (((100,), False), ((30,), True), ((80, 30), True)):
        policy = HeuristicPolicy()

        def choose(*_):
            policy._emergency_move = policy.reflex_movement = True
            return RIGHT, IDLE, LEFT

        monkeypatch.setattr(policy, "_choose", choose)
        action = policy.act(scene(*(dict(kind="pop", x=-gap, y=0, age=0.04) for gap in gaps)))
        assert (action[1] == DASH) == dashes
