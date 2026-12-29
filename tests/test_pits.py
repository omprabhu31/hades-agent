"""Crossing the pit of a room cut in two while enemies stand on the far bank (handoff 261)."""
import pytest

from agent.env.actions import CAST, DASH, IDLE
from agent.env.last_seen import SEARCH_NAME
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
    assert ask((500.0, 170.0))[1] == DASH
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


def crossing_policy(**place):
    policy = HeuristicPolicy()
    policy._combat_approach.terrain_view = lambda obs: (("room", 1), ROOM, (True, None))
    row = 700.0, 0, 0, {"id": 1, "name": "HeavyRangedForked", "x": 500.0, "y": -350.0} | place
    return policy, row


def test_a_stall_before_does_not_eat_the_dash():
    """Antigravity's review: the recovery from a stall turned the dash into a walk."""
    policy, row = crossing_policy()
    obs = {"room": {"name": "D_Mini08"}, "enemies": [], "hero": {}}
    policy.act({"room": {"name": "D_Mini08", "combat": True}, "hero": {"x": 500.0, "y": 170.0}, "enemies": []})
    policy._stall_origin, policy._stall_headings = (480.0, 170.0), {1: 20}
    move, button = policy._cross_pit(obs, (500.0, 170.0), row, [row])
    assert button == DASH
    assert policy._recover_movement(obs, (500.0, 170.0), move, button, 0, None) == (move, DASH)
    policy._crossing = False
    assert policy._recover_movement(obs, (500.0, 170.0), move, button, 0, None)[1] == IDLE


def test_a_new_room_starts_anew():
    policy, row = crossing_policy()
    for _ in range(100):
        policy._cross_pit({"room": {"name": "D_Mini08", "depth": 42}}, (500.0, 500.0), row, [row])
    assert policy._cross_pit({"room": {"name": "D_Mini10", "depth": 48}}, (500.0, 500.0), row, [row])


def test_one_out_of_view_on_his_bank_keeps_him_there_and_a_place_to_search_draws_nobody_over():
    policy, row = crossing_policy()
    obs = {"room": {"name": "D_Mini08"}}
    near = 400.0, 0, 0, {"id": 2, "name": "RatThug", "x": 800.0, "y": 400.0, "lastSeen": 0.5}
    assert policy._cross_pit(obs, (500.0, 400.0), row, [row, near]) is None
    assert policy._cross_pit(obs, (500.0, 400.0), row, [row]) is not None
    policy, row = crossing_policy(name=SEARCH_NAME)
    assert policy._cross_pit(obs, (500.0, 400.0), row, [row]) is None


def test_he_neither_walks_through_a_hazard_nor_lands_on_a_mine():
    crossing = PitCrossing()
    free = crossing.step(ROOM, None, (500.0, 500.0), (500.0, -350.0))
    dx, dy = combat_direction(free[0] - 1)
    hot = (500.0 + 90 * dx, 500.0 + 90 * dy, 50.0)
    assert free[1] is False and crossing.step(ROOM, None, (500.0, 500.0), (500.0, -350.0), [hot])[0] != free[0]
    mine = (500.0, -140.0, 300.0, 0.58)  # an ellipse, as the planner gives them
    assert crossing.step(ROOM, None, (500.0, 170.0), (500.0, -350.0), [mine]) != (3, True)


@pytest.mark.parametrize("ammo, ahead, button", [(0, 220.0, DASH), (3, 450.0, CAST), (3, 530.0, DASH), (0, 450.0, DASH)])
def test_near_the_edge_he_crosses_and_from_far_off_he_does_not_cast(ammo, ahead, button):
    """Grok's review: banks are 168 and 224 units apart at the narrowest, his sword starts at 240."""
    policy = HeuristicPolicy(infer_stalls=False)
    policy._combat_approach.terrain_view = lambda obs: (("room", 1), ROOM, (True, None))
    action = policy.act({
        "room": {"name": "D_Mini08", "depth": 48, "combat": True}, "hud": {}, "elapsed_frames": 2,
        "hero": {"x": 500.0, "y": 180.0, "angle": 0, "hp": 200, "castAmmo": ammo},
        "enemies": [{"id": 1, "name": "HeavyRangedForked", "angle": 180, "hpFrac": 0.4, "los": True, "x": 500.0, "y": 180.0 - ahead}],
        "view": {"x": 500.0, "y": 180.0, "halfWidth": 960, "halfHeight": 540}})
    assert int(action[1]) == button


def test_every_length_of_dash_counts_and_the_usual_ones_after_a_while():
    crossing = PitCrossing()
    crossing.banks(ROOM, (500.0, 300.0), (500.0, -200.0))
    hole = [(500.0, -165.0, 8.0)]  # where only a dash of about 335 units ends
    assert crossing._launch((500.0, 170.0), 1, False, hole) is None
    assert crossing._launch((500.0, 170.0), 1, False, [(500.0, -98.0, 1.0)]) is None  # 268, the usual one
    assert crossing._launch((500.0, 170.0), 1, True, hole) == 2


def test_casts_that_do_nothing_do_not_keep_him():
    policy, row = crossing_policy()
    obs = {"room": {"name": "D_Mini08", "depth": 48}}
    asked = []
    for _ in range(80):
        policy._game_now += 0.1
        asked.append(policy._cross_pit(obs, (500.0, 500.0), row, [row], True) is not None)
    assert not any(asked[:55]) and all(asked[65:])


def test_no_post_stands_between_the_shortest_and_the_longest_landing():
    grid = room_of()
    post = planner.RoomGrid({**grid.geometry, "blocking_polygons": [
        *grid.geometry["blocking_polygons"], {"id": 50, "kind": "wall", "vertices": box(490, -140, 510, -135)}]})
    for room, sector in ((grid, 2), (post, None)):
        crossing = PitCrossing()
        crossing.banks(room, (500.0, 300.0), (300.0, -200.0))
        assert crossing._launch((500.0, 175.0), 1, False) == sector


def test_the_usual_shortest_dash_must_clear_the_pit():
    crossing = PitCrossing()
    crossing.banks(ROOM, (500.0, 300.0), (500.0, -200.0))
    assert crossing._launch((500.0, 210.0), 1, False) == 2
    assert crossing._launch((500.0, 225.0), 1, False) is None and crossing._launch((500.0, 225.0), 1, True) == 2
