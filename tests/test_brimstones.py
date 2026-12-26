"""The beams of the Brimstones, followed from what he saw (handoff 244)."""
import math

import pytest

from agent.policy import HeuristicPolicy
from agent.policy.brimstones import FUSE, TURN, WARM, Brimstones


def crystal(x=0, y=0, ident=1, **more):
    return {"id": ident, "name": "HeavyRanged", "x": x, "y": y, "hpFrac": 1.0, **more}


def row(age, bearing=0.0, x=0, y=0, ident=1):
    return {"id": ident, "est": True, "x": x, "y": y, "estBearing": bearing, "firedAt": age}


def watch(tracker, now, hero, *, rows=(), enemies=(), lost=(), fell=False):
    tracker.observe("visit", now, hero, list(rows), list(enemies), lambda ident: ident in lost, lambda place: fell)


def bearing_to(hero):
    return math.degrees(math.atan2(-hero[1], hero[0])) % 360


def test_the_beam_follows_him_step_by_step():
    # Up across the line and back again: it goes after him at 16 degrees a
    # second, and does not jump to the far edge of a cone about its launch.
    tracker, y = Brimstones(), 0.0
    watch(tracker, 10.0, (500, 0), rows=[row(0.0)])
    for step in range(1, 11):
        y -= 50
        watch(tracker, 10 + step / 10, (500, y), rows=[row(step / 10)])
    assert tracker.beams[1].bearing == pytest.approx(TURN * 1.0, abs=0.5)  # he is at 45 degrees
    for step in range(11, 16):
        y += 100
        watch(tracker, 10 + step / 10, (500, y), rows=[row(step / 10)])
    # Three more steps up, two back: he is through it and has it behind him.
    assert tracker.beams[1].bearing == pytest.approx(TURN * 1.1)


def test_a_long_decision_turns_the_beam_along_his_way():
    # From one side of its line to the other in half a second: it goes after
    # him to the first side before it turns round.
    slow, fast = Brimstones(), Brimstones()
    watch(slow, 10.0, (500, 100), rows=[row(0.0)])
    watch(fast, 10.0, (500, 100), rows=[row(0.0)])
    for step in range(1, 11):
        watch(fast, 10 + step / 20, (500, 100 - 20 * step), rows=[row(step / 20)])
    watch(slow, 10.5, (500, -100), rows=[row(0.5)])
    assert slow.beams[1].bearing == pytest.approx(fast.beams[1].bearing, abs=0.1)
    assert abs(math.remainder(slow.beams[1].bearing, 360)) < 4  # 8 if it went straight for where he ended


def test_he_can_walk_off_a_beam_he_has_seen_from_its_launch():
    tracker = Brimstones()
    for step in range(16):
        hero = (500, -54.0 * step)  # 540 a second, across the line
        watch(tracker, 10 + step / 10, hero, rows=[row(step / 10)])
        behind = math.remainder(bearing_to(hero) - tracker.beams[1].bearing, 360)
    assert behind > 30


def test_a_launch_seen_without_a_row_goes_to_where_he_was():
    tracker = Brimstones()
    watch(tracker, 10.0, (500, 0), enemies=[crystal()])
    watch(tracker, 10.1, (500, -54), enemies=[crystal()])
    watch(tracker, 10.2, (500, -108), enemies=[crystal(firedAgo=0.2)])
    beam = tracker.beams[1]
    assert beam.launch == pytest.approx(10.0)
    assert beam.bearing == pytest.approx(TURN * 0.2, abs=0.1)  # from 0, where he stood at the launch
    watch(tracker, 10.3, (500, -108), enemies=[crystal(firedAgo=0.3)])
    assert tracker.beams[1] is beam  # one launch, one beam


def test_a_crystal_out_of_view_keeps_its_beam_where_he_last_saw_it():
    tracker = Brimstones()
    watch(tracker, 10.0, (500, 0), enemies=[crystal(firedAgo=0.0)])
    # What the row says of it now is not his to know.
    watch(tracker, 10.5, (500, 0), enemies=[crystal(x=90, y=90, firedAgo=0.5)], rows=[row(0.5, 40.0, 90, 90)], lost={1})
    assert tracker.beams[1].place == (0, 0) and tracker.beams[1].bearing == pytest.approx(0)
    watch(tracker, 10.0 + FUSE + 0.1, (500, 0))
    assert not tracker.beams


def test_a_launch_out_of_view_is_not_known():
    tracker = Brimstones()
    watch(tracker, 10.0, (500, 0), enemies=[crystal(firedAgo=0.0)], rows=[row(0.0)], lost={1})
    assert not tracker.beams


def test_a_beam_ends_with_its_crystal_and_with_its_row():
    tracker = Brimstones()
    watch(tracker, 10.0, (500, 0), rows=[row(0.0)], enemies=[crystal()])
    watch(tracker, 10.5, (500, 0), fell=True)  # in the picture, and gone
    assert not tracker.beams
    watch(tracker, 11.0, (500, 0), rows=[row(0.0)], enemies=[crystal()])
    watch(tracker, 11.5, (500, 0), enemies=[crystal(firedAgo=0.5)])  # the bridge's row went early
    assert not tracker.beams


def test_a_new_room_forgets_the_beams():
    tracker = Brimstones()
    watch(tracker, 10.0, (500, 0), rows=[row(0.0)])
    tracker.observe("next", 10.1, (500, 0), [], [], lambda ident: False, lambda place: False)
    assert not tracker.beams


def test_health_lost_off_every_known_beam_gives_away_another():
    tracker, far = Brimstones(), crystal(-620, 0, 2)
    seen = [crystal(0, -600), far]
    watch(tracker, 10.0, (0, 0), enemies=seen)
    tracker.burnt(10.0, (0, 0), seen, True)
    assert not tracker.beams  # a beam he knows explains it
    tracker.burnt(10.0, (0, 0), seen, False)
    beam = tracker.beams[1]
    assert set(tracker.beams) == {1} and beam.launch == pytest.approx(10.0 - WARM)
    assert beam.bearing == pytest.approx(270)  # down to him
    tracker.burnt(10.1, (0, 0), seen, False)  # it still burns, though he has left that line
    assert set(tracker.beams) == {1}  # unless the first line runs through him
    tracker.burnt(10.2, (300, 0), seen, False)
    assert set(tracker.beams) == {1, 2}


def test_a_beam_that_burns_him_past_a_wall_is_not_stopped_by_it():
    tracker = Brimstones()
    watch(tracker, 10.0, (500, 0), rows=[row(1.0)])
    tracker.burnt(10.0, (500, 0), [crystal(), crystal(400, 300, 2)], False)
    assert tracker.beams[1].pierces and set(tracker.beams) == {1}


def fight(hero=(500, 0), room="A_Combat11", **more):
    return {"room": {"name": room, "depth": 5, "combat": True},
            "hero": {"x": hero[0], "y": hero[1], "angle": 90, "hp": 50, "traits": []}, "hud": {},
            "enemies": [crystal(**more)], "traps": [], "breakables": [], "doors": [], "elapsed_frames": 2,
            "view": {"x": hero[0], "y": hero[1], "halfWidth": 1010, "halfHeight": 580}}


def test_the_policy_walks_off_a_beam_whose_launch_only_he_saw():
    # No row in `beams`: the bridge gives one only for crystals near him.
    policy, moves = HeuristicPolicy(), []
    for step in range(9):
        moves.append(policy.act(fight(firedAgo=round(0.1 * step, 2)))[0])
    assert policy._brimstones.beams and set(moves[-3:]) <= {2, 3, 4, 6, 7, 8}  # off the line, not along it


def test_the_policy_learns_of_a_beam_from_the_health_it_costs():
    policy = HeuristicPolicy()
    policy.act(fight())
    burnt = fight()
    burnt["hero"]["hp"] = 49
    policy.act(burnt)
    assert 1 in policy._brimstones.beams
    for change in ({"room": "B_Combat03"}, {}):  # elsewhere a point of health has other causes; so has a blow
        policy = HeuristicPolicy()
        policy.act(fight(**change))
        hurt = fight(**change)
        hurt["hero"]["hp"] = 49 if change else 44
        policy.act(hurt)
        assert not policy._brimstones.beams


def test_only_health_drawn_in_this_room_tells_of_a_beam():
    for first, then in (({"hud": False}, {"hud": False}), ({}, {"room": {"name": "A_Combat12", "depth": 6, "combat": True}})):
        policy = HeuristicPolicy()
        policy.act({**fight(), **first})
        hurt = {**fight(), **then}
        hurt["hero"]["hp"] = 49
        policy.act(hurt)
        assert not policy._brimstones.beams
    policy = HeuristicPolicy()
    low = fight()
    low["hero"]["hp"] = 2
    policy.act(low)
    del low["hero"]["hp"]
    policy.act(low)
    assert not policy._brimstones.beams


def test_a_burn_is_laid_only_to_crystals_he_has_seen():
    def scene(x, hp, picture=True, middle=0):
        obs = fight((0, 0), x=x)
        obs["hero"]["hp"] = hp
        obs["view"]["x"] = middle
        if not picture:
            del obs["view"]
        return obs
    policy = HeuristicPolicy()
    policy.act(scene(940, 50, False))
    policy.act(scene(940, 49, False))  # no picture yet, and past the edge of what he can be sure to see
    assert not policy._brimstones.beams
    policy = HeuristicPolicy()
    for x in range(580, 900, 40):
        policy.act(scene(x, 50, middle=-300))  # it drifts out of the picture: only its last place is his to know
    policy.act(scene(900, 49, middle=-300))
    (last,) = [enemy for enemy in policy.known_enemies if enemy["id"] == 1]
    assert last["lastSeen"] and last["x"] == 860  # the last with a part of it in the picture
    assert policy._brimstones.beams[1].place == (last["x"], 0)
    policy = HeuristicPolicy()
    policy.act(scene(940, 50))
    policy.act(scene(940, 49))  # drawn, though too near the edge for its attacks to be read
    assert policy._brimstones.beams[1].place == (940, 0)


def test_the_side_he_took_is_for_one_beam_only():
    policy = HeuristicPolicy()
    policy._brim_side = {1: 1, 2: -1}
    policy._off_brimstone(fight(firedAgo=0.3), (500, 0), (0, 0, 0), [])
    assert 2 not in policy._brim_side


def test_a_beam_too_young_to_hurt_does_not_explain_the_loss():
    policy, young = HeuristicPolicy(), crystal(0, 300, 2)
    for ago, hp in ((0.1, 50), (0.2, 49)):
        obs = fight(firedAgo=ago)
        obs["enemies"].append(young)
        obs["hero"]["hp"] = hp
        policy.act(obs)
    assert set(policy._brimstones.beams) == {1, 2}


def test_a_cast_waits_while_any_beam_is_out():
    policy = HeuristicPolicy()
    obs = fight(firedAgo=0.3)
    policy.act(obs)
    assert policy._rooting_exposed(obs, obs["hero"], (500, 0), [], [])
