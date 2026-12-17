"""Target choice against the Bone Hydra (first fight: live082, B_Boss01)."""
from agent.env.actions import ATTACK, DASH
from agent.policy import HeuristicPolicy


def fight(*side_heads):
    main = {"id": 1, "name": "HydraHeadImmortal", "boss": True, "x": 0, "y": -180, "angle": 270, "hpFrac": 0.66,
            "los": True}
    heads = [{"id": 10 + i, "name": name, "boss": False, "x": x, "y": y, "angle": 180, "armorFrac": 1, "los": True}
             for i, (name, x, y) in enumerate(side_heads)]
    return {"room": {"name": "B_Boss01", "depth": 24, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 90},
            "hud": {}, "enemies": [main, *heads], "traps": [], "breakables": [], "doors": []}


def test_hits_the_main_head_while_it_is_alone():
    assert HeuristicPolicy().act(fight())[1] == ATTACK


def test_goes_for_a_side_head_and_not_the_shielded_main_head():
    policy = HeuristicPolicy()
    actions = [tuple(map(int, policy.act(fight(("HydraHeadSlammer", 900, 0))))) for _ in range(3)]
    assert actions[0][:2] == (1, 0)
    assert all(button != ATTACK for _, button, _ in actions)


def test_side_heads_in_reach_are_hit():
    move, button, aim = map(int, HeuristicPolicy().act(fight(("HydraHeadLavamaker", 200, 0)) | {
        "hero": {"x": 0, "y": 0, "angle": 0}}))
    assert button == ATTACK and aim == 0


def test_the_main_head_is_the_goal_again_once_they_are_dead():
    policy = HeuristicPolicy()
    for _ in range(3):
        policy.act(fight(("HydraHeadSlammer", 900, 0)))
    assert any(policy.act(fight())[1] == ATTACK for _ in range(8))


def test_a_hit_beside_the_shielded_main_head_still_dashes_away():
    policy = HeuristicPolicy()
    obs = fight(("HydraHeadSlammer", 900, 0))
    obs["enemies"][0]["y"] = -80
    obs["hero"]["hp"], obs["hud"] = 100, True
    policy.act(obs)
    obs["hero"]["hp"] = 80
    move, button, _ = map(int, policy.act(obs))
    assert button == DASH and move in (6, 7, 8)  # away from the head to the north


def step(policy, hero, head, *others, hp=100):
    """One decision two frames after the last; `head` and `others` are enemy rows."""
    obs = fight() | {"hero": {"x": hero[0], "y": hero[1], "angle": 90, "hp": hp}, "elapsed_frames": 2}
    obs["enemies"] = [{"los": True, "boss": True, "hpFrac": 0.9, "angle": 270} | head, *others]
    return tuple(map(int, policy.act(obs)))


MAIN = {"id": 1, "name": "HydraHeadImmortal", "x": 0, "y": -140}
POSE = "EnemyHydraRangedPreAttack"


def test_leaves_the_slam_blast_on_its_fire_cue():
    policy = HeuristicPolicy()
    step(policy, (0, 0), MAIN)
    move, button, _ = step(policy, (0, 0), MAIN | {"firedAgo": 0.05})
    assert (move, button) == (7, DASH)  # south, the short way out of a flat ellipse
    # It does not walk back in before the blast.
    for age in (0.15, 0.26, 0.37, 0.48):
        move, button, _ = step(policy, (0, 180), MAIN | {"firedAgo": age})
        assert move not in (2, 3, 4) and button != DASH


def test_the_touchdown_is_not_taken_for_another_slam():
    policy = HeuristicPolicy()
    step(policy, (0, 0), MAIN)
    step(policy, (0, 0), MAIN | {"firedAgo": 0.05})
    slam = policy._hydra_heads[1].slam
    for age in (0.2, 0.4, 0.55, 0.05, 0.2):
        step(policy, (0, 180), MAIN | {"firedAgo": age})
    assert policy._hydra_heads[1].slam == slam
    assert policy._hydra_heads[1].landed == (0, -140)
    # The head pulls back, the blast stays where it landed.
    threats, _ = policy._hydra_threats((0, 310), [(600, 0, -600, MAIN | {"y": -300, "firedAgo": 0.3})])
    assert threats[0].origin == (0, -140)


def charge(policy, hero, head):
    for age in (1.2, 1.31, 1.42, 1.53):
        action = step(policy, hero, head | {"windup": {"name": POSE, "ago": age}})
    return action


def test_stands_against_the_head_while_it_fires_darts_and_keeps_swinging():
    policy = HeuristicPolicy()
    assert charge(policy, (0, 0), MAIN)[:2] == (3, 0)
    actions = []
    for volley in range(5):
        for age in (0.05, 0.16, 0.27, 0.38, 0.49, 0.59):
            actions.append(step(policy, (0, -95), MAIN | {"firedAgo": age}))
    assert all(move == 0 for move, _, _ in actions[:26])
    assert sum(button == ATTACK for _, button, _ in actions) >= 4
    assert not policy._hydra_darts


def test_dashes_across_a_dart_from_afar_just_before_it_arrives():
    policy = HeuristicPolicy()
    far = MAIN | {"y": -700}
    side = {"id": 9, "name": "HydraHeadSlammer", "x": 0, "y": -150, "angle": 270, "armorFrac": 1, "los": True}
    for age in (1.4, 1.5, 1.6):
        step(policy, (0, 0), far | {"windup": {"name": POSE, "ago": age}}, side)
    dashes = []
    for index in range(10):
        move, button, _ = step(policy, (0, 0), far | {"firedAgo": 0.05 + 0.107 * (index % 5)}, side)
        if button == DASH:
            dashes.append((index, move))
    assert dashes and dashes[0][0] >= 6 and dashes[0][1] in (1, 5)  # across, not early


def wave(age):
    return {"id": 5, "name": "HydraHeadWavemaker", "x": 700, "y": 0, "angle": 180, "armorFrac": 1, "los": True,
            "firedAgo": age}


def test_steps_out_of_the_roar_but_not_for_the_bite_that_follows():
    policy = HeuristicPolicy()
    quiet = wave(None)
    far = MAIN | {"y": -2000}
    step(policy, (0, 0), far, quiet)
    move, _, _ = step(policy, (0, 0), far, wave(0.05))
    assert move in (3, 7) and len(policy._hydra_roars) == 1
    for _ in range(60):
        step(policy, (0, 400), far, quiet)
    assert not policy._hydra_roars
    step(policy, (0, 400), far, wave(0.05))  # the bite
    assert not policy._hydra_roars


def test_other_rooms_keep_no_hydra_state():
    policy = HeuristicPolicy()
    obs = fight() | {"room": {"name": "A_Boss01", "depth": 14, "combat": True}}
    obs["enemies"][0]["firedAgo"] = 0.05
    policy.act(obs)
    assert not policy._hydra_heads
