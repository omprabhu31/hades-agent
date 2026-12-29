"""A cast's root is no obstacle: with Theseus alone he keeps his way to him (handoff 318)."""
import numpy as np
import pytest

from agent.env.actions import CAST, IDLE
from agent.policy import HeuristicPolicy, UnstickConfig, UnstickPolicy

RIGHT = 1
THESEUS = {"id": 6, "name": "Theseus", "boss": True, "x": 450.0, "y": 0.0, "angle": 0.0, "hpFrac": 0.9, "los": True}
BULL = {"id": 7, "name": "Minotaur", "boss": True, "x": 470.0, "y": 0.0, "angle": 0.0, "hpFrac": 0.9, "los": True}


def frame(*enemies, ammo=3, room="C_Boss01", x=0.0, frames=2):
    return {"room": {"name": room, "depth": 36, "combat": True}, "enemies": list(enemies),
            "hero": {"x": x, "y": 0.0, "angle": 0, "hp": 100, "castAmmo": ammo, "weapon": "SwordWeapon"},
            "elapsed_frames": frames, "view": {"x": 0.0, "y": 0.0, "halfWidth": 1066, "halfHeight": 600}}


def casts(ticks, *enemies, **where):
    """He stands behind Theseus and casts; as long as a cast holds him he does not move. The moves and the buttons sent."""
    policy, x, held, ammo, out = UnstickPolicy(HeuristicPolicy(infer_stalls=False)), 0.0, 0, 3, []
    for _ in range(ticks):
        move, button, _ = map(int, policy.act(frame(*enemies, ammo=ammo, x=x, **where)))
        if button == CAST:
            held, ammo = 5, ammo - 1  # five decisions of about 0.1 s
        elif held:
            held -= 1
        elif move == RIGHT:
            x += 55.0
        out.append((move, button))
    return out, x


def test_three_casts_do_not_turn_him_from_his_way_to_theseus():
    out, x = casts(24, THESEUS)
    assert sum(button == CAST for _, button in out) >= 2  # the scene is the one of the logs
    assert {move for move, _ in out} <= {0, RIGHT}
    assert x > 150


def rooted_after(seconds, *enemies, room="C_Boss01"):
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(3):
        if int(policy.act(frame(*enemies, room=room))[1]) == CAST:
            break
    else:
        pytest.fail("no cast")
    policy.act(frame(*enemies, ammo=0, room=room, frames=round(seconds / 0.05)))
    return policy.rooted_by_cast


@pytest.mark.parametrize("seconds, rooted", [(0.1, True), (0.5, True), (0.7, False), (1.0, False)])
def test_the_root_ends(seconds, rooted):
    assert rooted_after(seconds, THESEUS) is rooted


def test_only_with_theseus_alone():
    assert not rooted_after(0.1, THESEUS, BULL)
    assert not rooted_after(0.1, dict(THESEUS, name="ShadeSwordUnit", boss=False), room="C_Combat01")


class Base:
    """Always to the right; `rooted_by_cast` as told."""
    rooted_by_cast = False

    def reset(self):
        pass

    def act(self, obs):
        return np.array([RIGHT, IDLE, 0])


def test_a_wall_still_counts_after_the_root():
    base = Base()
    policy = UnstickPolicy(base, UnstickConfig(window=3, min_travel=10, escape_steps=2))
    sent = []
    for tick in range(8):
        base.rooted_by_cast = 2 <= tick < 5
        sent.append(int(policy.act({"hero": {"x": 0.0, "y": 0.0}})[0]))
    assert sent == [RIGHT] * 7 + [3]  # what came before the root is forgotten; three decisions later he turns


def test_a_sidestep_already_begun_goes_on_during_a_cast():
    base = Base()
    policy = UnstickPolicy(base, UnstickConfig(window=3, min_travel=10, escape_steps=2))
    for _ in range(3):
        policy.act({"hero": {"x": 0.0, "y": 0.0}})
    base.rooted_by_cast = True
    assert [int(policy.act({"hero": {"x": 0.0, "y": 0.0}})[0]) for _ in range(3)] == [3, 3, RIGHT]
