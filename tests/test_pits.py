"""Crossing the pit of a room cut in two while enemies stand on the far bank (handoff 261)."""
import math

import pytest

from agent.env.actions import CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.pits import PitCrossing

WIDTH = 1000.0


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def room_of(pit=150.0):
    """Two banks, 1,000 wide and 400 deep, with a pit from y = 0 to `pit` between them."""
    end = pit + 400
    walls = (box(-300, -700, WIDTH + 300, -400), box(-300, end, WIDTH + 300, end + 300),
             box(-300, -700, 0, end + 300), box(WIDTH, -700, WIDTH + 300, end + 300))
    return planner.RoomGrid({
        "room": "D_Mini08", "exits": {}, "anchors": {}, "landmarks": {},
        "blocking_polygons": [{"id": k, "kind": "wall", "vertices": wall} for k, wall in enumerate(walls)],
        "gap_polygons": [{"id": 9, "kind": "pit", "vertices": box(0, 0, WIDTH, pit)}]})


ROOM = room_of()


def play(at, enemies, *, mirror=None, name="D_Mini08", decisions=60, **hero):
    """The real policy until he dashes: the decisions it took and where the dash ends."""
    policy = HeuristicPolicy(infer_stalls=False)
    policy._combat_approach.terrain_view = lambda obs: (("room", 1), ROOM, (True, mirror))
    x, y = at
    for tick in range(decisions):
        view = planner.transform((x, y), mirror)
        action = policy.act({
            "room": {"name": name, "depth": 48, "combat": True}, "hud": {}, "elapsed_frames": 2,
            "hero": {"x": view[0], "y": view[1], "angle": 0, "hp": 200, "castAmmo": 0} | hero,
            "enemies": [{"id": k, "name": "HeavyRangedForked", "angle": 180, "hpFrac": 0.4, "los": True}
                        | dict(zip("xy", planner.transform(place, mirror))) for k, place in enumerate(enemies)],
            "view": {"x": view[0], "y": view[1], "halfWidth": 960, "halfHeight": 540}})
        move, button = int(action[0]), int(action[1])
        dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
        if mirror is not None:
            dx = -dx
        if button == DASH:
            return tick + 1, (x + dx * 310, y + dy * 310)
        if button == CAST:
            return tick + 1, None
        if move and ROOM.terrain_step_clear((x, y), (x + dx * 54, y + dy * 54)):
            x, y = x + dx * 54, y + dy * 54
    return None


@pytest.mark.parametrize("mirror", [None, 1400.0])
@pytest.mark.parametrize("at", [(100.0, 380.0), (520.0, 440.0), (930.0, 200.0), (333.0, 251.0)])
def test_he_dashes_over_to_the_enemies_bank(at, mirror):
    decisions, landing = play(at, [(700.0, -60.0)], mirror=mirror)
    assert decisions <= 20
    assert -400 <= landing[1] <= 0 <= landing[0] <= WIDTH


def test_and_back_again():
    decisions, landing = play((300.0, -300.0), [(700.0, 200.0)])
    assert decisions <= 20 and 150 <= landing[1] <= 550


def test_first_he_fights_whoever_is_on_his_own_bank():
    assert play((100.0, 380.0), [(520.0, 0.0 - 60), (900.0, 540.0)], decisions=6) is None


def test_elsewhere_and_without_a_place_to_land_nothing_changes():
    grid, crossing = ROOM, PitCrossing()
    assert crossing.step(grid, None, (500.0, 400.0), (500.0, 300.0)) is None  # the same bank
    assert crossing.step(grid, None, (500.0, 400.0), (500.0, -700.0)) is None  # no floor there
    assert crossing.step(room_of(pit=500.0), None, (500.0, 700.0), (500.0, -300.0)) is None  # too wide
    policy = HeuristicPolicy()
    policy._combat_approach.terrain_view = lambda obs: (("room", 1), grid, (True, None))
    row = 700.0, 0, 0, {"id": 1, "name": "HeavyRangedForked", "x": 500.0, "y": -350.0}
    assert policy._cross_pit({"room": {"name": "D_Mini08"}}, (500.0, 400.0), row, [row])
    assert policy._cross_pit({"room": {"name": "D_Mini05"}}, (500.0, 400.0), row, [row]) is None


def test_he_does_not_land_in_a_hazard():
    grid, crossing = ROOM, PitCrossing()
    move, dash = crossing.step(grid, None, (500.0, 170.0), (500.0, -350.0))
    assert dash
    ends = [(500.0 + combat_direction(move - 1)[0] * far, 170.0 + combat_direction(move - 1)[1] * far) for far in (280, 370)]
    zone = (*ends[0], 60.0)
    again = crossing.step(grid, None, (500.0, 170.0), (500.0, -350.0), [zone])
    assert again is not None and again != (move, True)
    assert crossing.step(grid, None, (500.0, 170.0), (500.0, -350.0), [(500.0, -200.0, 2000.0)]) is None


def test_he_waits_for_the_dash_and_gives_the_way_up_for_a_while_if_it_leads_nowhere():
    grid, policy = ROOM, HeuristicPolicy()
    policy._combat_approach.terrain_view = lambda obs: (("room", 1), grid, (True, None))
    row = 700.0, 0, 0, {"id": 1, "name": "HeavyRangedForked", "x": 500.0, "y": -350.0}
    ask = lambda at: policy._cross_pit({"room": {"name": "D_Mini08"}}, at, row, [row])
    policy._dash_wait, policy._dash_at = 5, policy._game_now
    assert ask((500.0, 170.0)) == (0, IDLE)
    policy._dash_wait, policy._dash_at = 0, None
    assert ask((500.0, 170.0))[1] == DASH and policy._pit_steps == 0
    asked = [ask((500.0, 500.0)) is not None for _ in range(240)]  # held on the spot
    assert 100 <= sum(asked) <= 140 and not all(asked[:80]) and any(asked[80:])


def test_in_a_mirrored_room_the_way_is_mirrored():
    narrow, ahead = room_of(pit=30.0), [(500.0, -260.0, 150.0)]  # only a dash to the side is left
    move, dash = PitCrossing().step(narrow, None, (500.0, 60.0), (500.0, -350.0), ahead)
    mirrored, again = PitCrossing().step(narrow, 1400.0, (900.0, 60.0), (900.0, -350.0), ahead)
    (ax, ay), (bx, by) = combat_direction(move - 1), combat_direction(mirrored - 1)
    assert dash and again and abs(ax) > 0.5 and (bx, by) == pytest.approx((-ax, ay))


def test_no_sidestep_on_the_way():
    policy = HeuristicPolicy()
    policy._combat_approach.terrain_view = lambda obs: (("room", 1), ROOM, (True, None))
    row = 700.0, 0, 0, {"id": 1, "name": "HeavyRangedForked", "x": 500.0, "y": -350.0}
    policy.reflex_movement = False
    assert policy._cross_pit({"room": {"name": "D_Mini08"}}, (100.0, 500.0), row, [row])[1] == IDLE
    assert policy.reflex_movement
