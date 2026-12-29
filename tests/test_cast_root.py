"""The root of a cast is no obstacle, and a wall is still noticed between casts (handoff 318)."""
import numpy as np
import pytest

from agent.env.actions import CAST, DASH, IDLE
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


def rooted_after(seconds, *enemies, room="C_Boss01", weapon="SwordWeapon"):
    policy = HeuristicPolicy(infer_stalls=False)

    def scene(**more):
        obs = frame(*enemies, room=room, **more)
        obs["hero"].update(weapon=weapon, gunAmmo=0)  # the empty rail casts while it reloads
        return obs

    for _ in range(6):
        if int(policy.act(scene())[1]) == CAST:
            break
    else:
        pytest.fail("no cast")
    policy.act(scene(ammo=0, frames=round(seconds / 0.05)))
    return policy.rooted_by_cast


SHADE = dict(THESEUS, name="ShadeSwordUnit", boss=False)


@pytest.mark.parametrize("seconds, rooted", [(0.1, True), (0.5, True), (0.7, False), (1.0, False)])
@pytest.mark.parametrize("enemies, room, weapon", [
    ((THESEUS,), "C_Boss01", "SwordWeapon"), ((THESEUS, BULL), "C_Boss01", "SwordWeapon"),
    ((SHADE,), "C_Combat01", "SwordWeapon"), ((SHADE,), "C_Combat01", "GunWeapon")])
def test_the_root_ends_in_every_room_and_with_both_weapons(enemies, room, weapon, seconds, rooted):
    assert rooted_after(seconds, *enemies, room=room, weapon=weapon) is rooted


class Base:
    """Always to the right; `rooted_by_cast` as told."""
    rooted_by_cast = False

    def reset(self):
        pass

    def act(self, obs):
        return np.array([RIGHT, IDLE, 0])


def walk(rooted, places, **config):
    """The headings sent; `rooted` and `places` for each decision."""
    base = Base()
    policy = UnstickPolicy(base, UnstickConfig(**config))
    sent = []
    for base.rooted_by_cast, x in zip(rooted, places):
        sent.append(int(policy.act({"hero": {"x": float(x), "y": 0.0}})[0]))
    return sent


def first_turn(sent):
    return next((k for k, move in enumerate(sent) if move != RIGHT), None)


def test_no_turn_for_a_root_on_a_free_way():
    # He walks, casts three times and is pushed back a little, and walks on.
    places = [0, 55, 110, 165] + [165, 150, 130, 120, 115] + [115] * 9 + [120, 175, 230, 285, 340, 395]
    rooted = [False] * 3 + [True] * 15 + [False] * 6
    assert first_turn(walk(rooted, places)) is None
    assert first_turn(walk([False] * len(places), places)) is not None  # without the cut


@pytest.mark.parametrize("before", range(1, 6))
def test_a_wall_counts_before_and_after_the_root(before):
    # `before` decisions at the wall, a root of six, then the rest at the wall: five free steps in all.
    rooted = [False] * before + [True] * 6 + [False] * 10
    turn = first_turn(walk(rooted, [0] * len(rooted)))
    assert sum(not held for held in rooted[:turn]) == 5
    assert turn == 11


@pytest.mark.parametrize("free", [1, 2, 3])
def test_casts_without_end_at_a_wall_do_not_hide_it(free):
    # He casts again after every `free` free decisions, too few for a verdict of their own.
    rooted = ([True] * 6 + [False] * free) * 12
    turn = first_turn(walk(rooted, [0] * len(rooted)))
    assert turn is not None and sum(not held for held in rooted[:turn]) <= 6
    assert turn <= 6 * (6 // free + 1) + 6


def test_a_recoil_is_not_a_step_back():
    # Pushed back 80 in the root. Free steps of 10 make 50 in five: over the limit of 40, so no turn.
    places = [0, 10, 20] + [0, -30, -60] + [-60, -50, -40, -30, -20, -10]
    assert first_turn(walk([False] * 2 + [True] * 4 + [False] * 6, places)) is None


def test_a_sidestep_already_begun_goes_on_during_a_cast():
    sent = walk([False] * 3 + [True] * 3, [0] * 6, window=3, min_travel=10, escape_steps=2)
    assert sent == [RIGHT, RIGHT, 3, 3, 3, RIGHT]


def test_nothing_of_a_root_is_left_after_a_reset():
    base = Base()
    policy = UnstickPolicy(base, UnstickConfig(window=3, min_travel=10))
    base.rooted_by_cast = True
    policy.act({"hero": {"x": 0.0, "y": 0.0}})
    policy.reset()
    base.rooted_by_cast = False
    assert [int(policy.act({"hero": {"x": 50.0 * k, "y": 0.0}})[0]) for k in range(6)] == [RIGHT] * 6


def endless(ticks, policy, ammo=3):
    """He stands still and casts whenever he can: whether the policy says a cast holds him, the button and the move, each decision."""
    out = []
    for _ in range(ticks):
        move, button, _ = map(int, policy.act(frame(SHADE, ammo=ammo, room="C_Combat01")))
        out.append((getattr(policy, "base", policy).rooted_by_cast, button, move))
    return out


def test_casts_upon_casts_hold_him_for_a_second_and_a_half_at_most():
    policy = HeuristicPolicy(infer_stalls=False)
    out = endless(40, policy)
    first = next(k for k, (_, button, _) in enumerate(out) if button == CAST)
    presses = [k for k, (_, button, _) in enumerate(out) if button == CAST]
    assert max(b - a for a, b in zip(presses, presses[1:])) <= 5  # one within the root of the other, 0.1 s a decision
    held = [rooted for rooted, _, _ in out[first:]]
    assert 14 <= held.index(False) <= 16 and not any(held[16:])
    # A pause ends it; the next cast holds him again.
    endless(10, policy, ammo=0)
    again = endless(10, policy)
    first = next(k for k, (_, button, _) in enumerate(again) if button == CAST)
    assert all(rooted for rooted, _, _ in again[first:])


def test_a_wall_is_noticed_under_casts_without_a_break():
    out = endless(40, UnstickPolicy(HeuristicPolicy(infer_stalls=False)))
    first = next(k for k, (_, button, _) in enumerate(out) if button == CAST)
    ahead = out[first][2] or RIGHT
    turn = next((k for k, (_, _, move) in enumerate(out) if k > first and move not in (0, ahead)), None)
    assert turn is not None and turn - first <= 25, out



def pressing(policy, gap, decisions, frames):
    """He presses a cast every `gap` seconds, whatever he would choose: (time since the first press, whether it holds him) at each look."""
    last, first, out = None, None, []
    for _ in range(decisions):
        before = policy._game_now + frames * 0.05
        due = last is None or before - last >= gap - 1e-9
        policy._choose = lambda *a, due=due, **k: (RIGHT, CAST if due else IDLE, 0)
        policy.act(frame(SHADE, room="C_Combat01", frames=frames))
        if due:
            last = policy._game_now
            first = last if first is None else first
        out.append((policy._game_now - first, policy.rooted_by_cast))
    return out


@pytest.mark.parametrize("gap, frames", [(0.65, 1), (0.7, 2)])
def test_a_press_just_after_the_root_is_no_break(gap, frames):
    # No decision between the end of a root and the next press: he has not been free (Claude's review).
    out = pressing(HeuristicPolicy(infer_stalls=False), gap, 40, frames)
    assert any(held for _, held in out) and not any(held for since, held in out if since >= 1.5), out


def test_a_free_decision_between_two_roots_is_a_break():
    out = pressing(HeuristicPolicy(infer_stalls=False), 1.0, 40, 2)
    assert any(held for since, held in out if since > 3), out


@pytest.mark.parametrize("sent", [IDLE, DASH])
def test_a_cast_that_was_never_sent_holds_nobody(sent):
    policy = HeuristicPolicy(infer_stalls=False)
    pressing(policy, 9.0, 1, 2)
    assert policy.rooted_by_cast
    policy.note_applied_button(sent)
    assert not policy.rooted_by_cast
    # The next one counts from its own press.
    policy._choose = lambda *a, **k: (RIGHT, CAST, 0)
    policy.act(frame(SHADE, room="C_Combat01"))
    assert policy.rooted_by_cast


def test_a_dash_ends_the_root_and_the_next_cast_begins_a_new_one():
    policy = HeuristicPolicy(infer_stalls=False)
    pressing(policy, 9.0, 1, 2)
    assert policy.rooted_by_cast
    policy._choose = lambda *a, **k: (RIGHT, DASH, 0)
    policy.act(frame(SHADE, room="C_Combat01"))
    assert policy._dash_at == policy._game_now and not policy.rooted_by_cast
    policy._choose = lambda *a, **k: (RIGHT, CAST, 0)
    policy.act(frame(SHADE, room="C_Combat01"))
    assert policy.rooted_by_cast and policy._root_since == policy._game_now


def test_a_dash_in_the_root_leaves_the_wall_behind():
    # Five decisions at a wall, a cast, a dash of 300 out of it, and one short step there.
    base = Base()
    policy = UnstickPolicy(base, UnstickConfig())
    base.act = lambda obs: np.array([RIGHT, DASH if obs["dash"] else IDLE, 0])
    sent = []
    for x, base.rooted_by_cast, dash in [(0, False, 0)] * 5 + [(0, True, 0), (0, False, 1), (300, False, 0), (302, False, 0)]:
        sent.append(int(policy.act({"hero": {"x": float(x), "y": 0.0}, "dash": dash})[0]))
    assert sent == [RIGHT] * 9
