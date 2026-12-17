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
