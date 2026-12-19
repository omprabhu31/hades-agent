"""Game-clock readiness through the combat policy's normal decision path."""

import pytest

from agent.env.actions import DASH
from agent.policy import HeuristicPolicy
from test_asphodel_crusher import crusher
from test_megagorgon_shots import scene as gorgon_scene
from test_policy_heuristic import _asphodel_lava_scene, scene


def windup(name, pose, distance):
    obs = scene((distance, 0))
    obs["enemies"][0].update(id=1, name=name, windup={"name": pose, "ago": 0.05})
    return obs


def touchdown():
    return crusher(40, 0)


def whirl():
    return windup("Harpy", "FuryWhipWhirlCharge", 195)


def start_dash(policy):
    policy.act(scene() | {"elapsed_frames": 0})
    policy.note_applied_button(DASH)


@pytest.mark.parametrize("elapsed_frames, ready", [(16, False), (17, True)])
@pytest.mark.parametrize("threat", [
    "touchdown", "whirl", "directional", "beam", "petrify",
    "unmapped-lava", "mapped-lava", "damage",
])
def test_protective_dash_clock(monkeypatch, threat, elapsed_frames, ready):
    policy = HeuristicPolicy(infer_stalls=False)
    start_dash(policy)
    if threat == "petrify":
        policy.act(gorgon_scene((0, 0), pose=0.45, frames=4, petrified=True))
        policy.act(gorgon_scene((0, 0), fired=0.05, frames=2, petrified=True))
        obs = gorgon_scene((0, 0), fired=0.55)
        elapsed_frames -= 6
    else:
        policy.act(scene() | {"elapsed_frames": 2})
        elapsed_frames -= 2
        if threat == "touchdown":
            obs = touchdown()
        elif threat == "whirl":
            obs = whirl()
        elif threat == "directional":
            obs = windup("HeavyMelee", "EnemyWretchThugAttackCharge", 200)
        elif threat == "beam":
            obs = windup("Harpy", "FuryBeamCharge", 200)
        elif threat == "damage":
            obs = scene((20, 0), hp=35)
        elif threat == "mapped-lava":
            obs = _asphodel_lava_scene(monkeypatch, scene((650, 0)), [(10, -500, 600, 700)])
            obs["hero"]["lava"] = True
        else:
            obs = _asphodel_lava_scene(monkeypatch, scene((650, 0)), [(900, 0, 1300, 400)])
            obs["hero"]["lava"] = True
            obs["traps"] = [{"id": 3, "name": "BloodMine", "x": 100, "y": 200}]

    assert (policy.act(obs | {"elapsed_frames": elapsed_frames})[1] == DASH) == ready


@pytest.mark.parametrize("threat", [touchdown, whirl])
def test_held_dash_releases_without_spending_the_new_cue(threat):
    policy = HeuristicPolicy(infer_stalls=False)
    start_dash(policy)
    obs = threat()
    assert policy.act(obs | {"elapsed_frames": 17})[1] != DASH
    obs["enemies"][0]["windup"]["ago"] += 0.05
    assert policy.act(obs | {"elapsed_frames": 1})[1] == DASH


def test_doomstone_approach_waits_for_the_decision_counter():
    policy = HeuristicPolicy(infer_stalls=False)
    start_dash(policy)
    obs = scene((690, 60))
    stone = obs["enemies"][0]
    stone.update(id=1, name="HeavyRangedSplitterMiniboss", angle=33, firedAgo=0)
    policy.act(obs | {"elapsed_frames": 15})
    stone.update(x=100, y=-330, firedAgo=0.1)
    # North crosses the spoke on foot but lands in a gap. The other
    # headings already failed to make progress.
    policy._failed_moves = set(range(1, 9)) - {3}
    assert policy.act(obs | {"elapsed_frames": 2})[1] != DASH
