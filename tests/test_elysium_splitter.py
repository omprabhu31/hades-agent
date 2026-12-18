"""Chosen movement through the normal policy entry point."""
from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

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
    launch = dict(kind="launch", owner=7, x=210, y=0, bearing=180, age=0.05)
    move, button, aim = policy.act(scene(launch))
    assert move not in (0, RIGHT)
    assert abs(combat_direction(move - 1)[1]) > 0.5
    assert (button, aim) == (IDLE, LEFT)


def test_elite_side_orb_is_guarded_without_the_centre_orb(monkeypatch):
    launch = dict(kind="launch", owner=7, x=-200, y=115, bearing=0, age=0.03)
    assert policy_with_intent(monkeypatch, button=IDLE).act(scene(launch))[0] == 0
    launch["elite"] = True
    assert policy_with_intent(monkeypatch, button=IDLE).act(scene(launch))[0] != 0


def test_seen_pop_replaces_the_flight_and_then_releases_the_hold(monkeypatch):
    policy = policy_with_intent(monkeypatch, button=IDLE)
    launch = dict(kind="launch", owner=7, x=-255, y=0, bearing=0, age=0)
    assert policy.act(scene(launch, hero=(0, 160)))[0] == 0
    pop = dict(kind="pop", owner=7, x=-45, y=0, age=0)
    move = policy.act(scene(pop))[0]
    assert move and combat_direction(move - 1)[0] > 0
    # Past the close shard front, even along the old flight line.
    for _ in range(8):
        action = policy.act(scene())
    assert action[0] == 0


def test_walk_does_not_enter_the_burst_and_leaves_existing_dash_alone(monkeypatch):
    pop = dict(kind="pop", owner=7, x=110, y=0, age=0.08)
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


def test_safe_stationary_swing_is_preserved_at_the_edge_of_a_pop(monkeypatch):
    pop = dict(kind="pop", owner=7, x=155, y=0, age=0.05)
    assert tuple(policy_with_intent(monkeypatch, RIGHT).act(scene(pop))) == (0, ATTACK, LEFT)


def test_predicted_wall_impact_turns_a_step_before_the_pop(monkeypatch):
    policy = policy_with_intent(monkeypatch, LEFT, IDLE)
    monkeypatch.setattr(policy, "_projectile_wall_stop", lambda *_: 220)
    launch = dict(kind="launch", owner=7, x=-200, y=0, bearing=0, age=0.22)
    # Wall impact is at x=75, about 0.17 s after this observation.
    move, button, _ = policy.act(scene(launch, hero=(215, 0)))
    assert move != LEFT
    assert button == IDLE
