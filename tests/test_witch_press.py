"""Closing in on elite Witches instead of dodging every charge (live082)."""
import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

CHARGE = "EnemyWretchCasterAttackCharge"


def fight(room="A_Combat10", distance=700, name="LightRangedElite"):
    """Four charging casters east of the hero, so that a charge is always drawn."""
    enemies = [{"id": 10 + i, "name": name, "x": distance, "y": y, "angle": 180, "health": 1.0, "los": True,
                "windup": {"name": CHARGE, "ago": 0.1}}
               for i, y in enumerate((-150, -50, 50, 150))]
    return {"room": {"name": room, "depth": 11, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0, "health": 100},
            "hud": {"ammo": 0}, "enemies": enemies, "traps": [], "breakables": [], "projectiles": []}


def play(policy, obs, decisions):
    actions = []
    for step in range(decisions):
        for i, enemy in enumerate(obs["enemies"]):
            enemy["windup"]["ago"] = round(0.1 * ((step + i) % 5), 2)
        move, button, aim = map(int, policy.act(obs))
        if move:  # walk, or the stall memory would rule the heading out
            dx, dy = combat_direction(move - 1)
            obs["hero"]["x"] += 50 * dx
            obs["hero"]["y"] += 50 * dy
        actions.append((move, button, aim))
    return actions


def test_the_hero_closes_in_after_a_quiet_spell():
    policy = HeuristicPolicy()
    early = play(policy, fight(), 14)
    assert not policy._witch_pressing
    assert sum(move == 1 for move, _, _ in early) < len(early) / 2
    obs = fight()
    play(policy, obs, 9)
    assert policy._witch_pressing
    # 700 units away at the start. Since 145 the hero also stays out of each
    # volley's lane; here four Witches charge every 0.5 s without end (the
    # real elite cadence is one volley per Witch in about 1.05 s or more), so
    # the close-in is slower than the 350 units it made before.
    assert obs["hero"]["x"] > 250


def test_the_press_lasts_a_moment_after_the_first_swing_and_then_dodges_again():
    policy = HeuristicPolicy()
    play(policy, fight(), 20)
    near = play(policy, fight(distance=180), 6)
    assert any(button == ATTACK for _, button, _ in near)
    assert policy._witch_pressing
    play(policy, fight(distance=180), 12)
    assert not policy._witch_pressing


def test_another_threat_is_still_dodged_during_the_press():
    policy = HeuristicPolicy()
    play(policy, fight(), 20)
    assert policy._witch_pressing
    obs = fight()
    bomber = {"id": 50, "name": "BloodlessGrenadierElite", "x": 500, "y": 0, "angle": 180, "health": 1.0}
    obs["enemies"].append(bomber)
    for ago in (0.3, 0.5):
        bomber["windup"] = {"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": ago}
        policy.act(obs)
    del bomber["windup"]
    bomber["firedAgo"] = 0.02
    policy.act(obs)
    assert policy._witch_pressing and len(policy._lava_ranged) == 1  # the lob, and none of the Witches' lines


@pytest.mark.parametrize("room", ["A_Boss01", "B_Combat03"])
def test_no_press_in_boss_rooms_or_asphodel(room):
    policy = HeuristicPolicy()
    play(policy, fight(room), 25)
    assert not policy._witch_pressing


def test_a_new_room_starts_the_wait_again():
    policy = HeuristicPolicy()
    play(policy, fight(), 20)
    assert policy._witch_pressing
    policy.act(fight("A_Combat20"))
    assert not policy._witch_pressing


def test_a_press_that_reaches_nobody_gives_way_to_the_dodge():
    policy = HeuristicPolicy()
    pressing = []
    for step in range(120):
        obs = fight()  # the hero is back at the start each time, as if behind a wall
        for i, enemy in enumerate(obs["enemies"]):
            enemy["windup"]["ago"] = round(0.1 * ((step + i) % 5), 2)
        policy.act(obs)
        pressing.append(policy._witch_pressing)
    assert pressing[20] and pressing[-60:].count(False) >= 10
    assert max(len(run) for run in "".join("x" if on else " " for on in pressing).split()) <= 41


def test_a_brimstone_beam_is_still_tracked_during_the_press():
    policy = HeuristicPolicy()
    play(policy, fight(), 20)
    assert policy._witch_pressing
    obs = fight()
    obs["enemies"].append({"id": 60, "name": "HeavyRanged", "x": 0, "y": 900, "angle": 90, "health": 1.0, "los": True,
                           "beamFiredAgo": 0.05})
    move, _, _ = map(int, policy.act(obs))
    assert policy._witch_pressing and len(policy._lava_ranged) == 1
    assert move


def test_released_bolts_are_ignored_during_the_press_only():
    def release(policy):
        obs = fight(distance=350)
        for enemy in obs["enemies"]:
            del enemy["windup"]
            enemy["firedAgo"] = 0.02
        policy.act(obs)
        return policy._lava_ranged

    policy = HeuristicPolicy()
    play(policy, fight(), 5)
    assert release(policy)
    play(policy, fight(), 20)
    assert policy._witch_pressing
    assert not release(policy)
    assert policy._previous_button != DASH


def test_regular_witches_start_no_press():
    policy = HeuristicPolicy()
    play(policy, fight(name="LightRanged"), 25)
    assert not policy._witch_pressing


def test_swings_keep_the_dodge_on():
    policy = HeuristicPolicy()
    for _ in range(40):
        policy._previous_button = ATTACK
        policy.act(fight())
    assert not policy._witch_pressing
