"""Walking across the line of Theseus' spear (handoff 228)."""
import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

CHARGE = "TheseusSpearThrow_Charge"


def theseus(x=800.0, y=0.0, ago=None, fired=None):
    row = {"id": 6, "name": "Theseus", "boss": True, "x": x, "y": y, "angle": 180.0, "hpFrac": 1.0, "los": True}
    if ago is not None:
        row["windup"] = {"name": CHARGE, "ago": ago}
    return row | ({} if fired is None else {"firedAgo": fired})


def bull(x=150.0, y=0.0):
    return {"id": 7, "name": "Minotaur", "boss": True, "x": x, "y": y, "angle": 180.0, "hpFrac": 0.8, "los": True}


def act(policy, *enemies, aimed=False, view=0, room="C_Boss01", at=(0.0, 0.0)):
    hero = {"x": at[0], "y": at[1], "angle": 0, "hp": 100} | ({"targeted": True} if aimed else {})
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies), "hero": hero,
        "elapsed_frames": 2, "view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}})))


def side(action):
    """His speed across the line to Theseus, who stands to his right."""
    return combat_direction(action[0] - 1)[1] if action[0] and action[1] == IDLE else 0.0


def test_he_walks_one_way_across_the_line_from_before_the_first_launch_on():
    policy, sides, x, y = HeuristicPolicy(infer_stalls=False), [], 0.0, 0.0
    for tick in range(18):
        boss = theseus(ago=tick / 10) if tick < 17 else theseus(fired=0.03)
        action = act(policy, boss, bull(), aimed=tick < 17, at=(x, y))
        sides.append(side(action))
        if action[0]:
            ux, uy = combat_direction(action[0] - 1)
            x, y = x + 54 * ux, y + 54 * uy
        assert action[1] != DASH
    late = sides[13:]  # and on while it flies
    assert all(abs(s) >= 0.8 for s in late) and len({s > 0 for s in late}) == 1


def test_he_fights_on_while_it_can_not_come_yet():
    policy = HeuristicPolicy(infer_stalls=False)
    buttons = [act(policy, theseus(ago=tick / 10), bull(), aimed=True)[1] for tick in range(13)]
    assert ATTACK in buttons[:9]
    assert ATTACK not in buttons[11:]  # a swing would still hold him


def test_the_marker_is_enough_when_theseus_is_out_of_the_picture():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, theseus(), bull())
    for tick in range(15):
        action = act(policy, bull(), aimed=True)
    assert abs(side(action)) >= 0.8


def test_he_keeps_moving_even_if_he_never_saw_theseus():
    policy = HeuristicPolicy(infer_stalls=False)
    moves = [act(policy, bull(), aimed=True)[0] for _ in range(14)][12:]
    (ax, ay), (bx, by) = (combat_direction(move - 1) for move in moves)
    assert all(moves) and ax * bx + ay * by > 0


def test_whether_theseus_out_of_the_picture_has_a_row_changes_nothing():
    def run(there):
        policy = HeuristicPolicy(infer_stalls=False)
        act(policy, theseus(x=800.0), bull())
        # Out of the picture he walks to the other side, throws and has his row.
        return [act(policy, *([theseus(x=-1700.0, y=900.0, ago=tick / 10)] if there else []), bull(), aimed=tick < 16)
                for tick in range(18)]
    assert run(True) == run(False)


def test_the_spear_in_flight_does_not_depend_on_his_row_either():
    def run(there):
        policy, out = HeuristicPolicy(infer_stalls=False), []
        for tick in range(16):
            act(policy, theseus(x=1080.0, ago=tick / 10), bull(), aimed=True, view=200)
        assert act(policy, theseus(x=1080.0, fired=0.02), bull(), view=200)[1] != DASH  # not yet
        for tick in range(6):  # now out of the picture
            out.append(act(policy, *([theseus(x=1700.0, y=900.0)] if there else []), bull()))
        assert DASH in [button for _, button, _ in out[:2]]
        return out
    assert run(True) == run(False)


@pytest.mark.parametrize("fired, ready", [(0.02, True), (0.12, False)])
def test_the_flight_does_not_turn_him_back(fired, ready):
    """Neither while a walk is enough nor when only a dash would help and there is none."""
    policy, y = HeuristicPolicy(infer_stalls=False), -120.0
    for tick in range(17):
        action = act(policy, theseus(ago=tick / 10), bull(), aimed=True, at=(0.0, y))
        y += 54 * combat_direction(action[0] - 1)[1] if action[0] else 0.0
    before = side(action)
    # The released line passes 30 units ahead of him: the shorter way out of its lane is back.
    if not ready:
        policy._dash_wait = 5
    released = theseus(fired=fired) | {"y": y + 30 * (1 if before > 0 else -1)}
    after = act(policy, released, bull(), at=(0.0, y))
    assert abs(before) >= 0.8 and side(after) * before > 0


def test_it_is_over_once_the_spear_has_passed():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(16):
        act(policy, theseus(ago=tick / 10), aimed=True)
    act(policy, theseus())
    for _ in range(3):
        act(policy, theseus())
    assert policy._theseus_lines({"hero": {}, "enemies": []}, (0.0, 0.0), 0.0) == []


@pytest.mark.parametrize("room", ["C_MiniBoss01", "C_Combat01"])
def test_only_in_his_room(room):
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, bull(), room=room)
    assert policy._theseus_lines({"hero": {"targeted": True}, "enemies": []}, (0.0, 0.0), 2.0) == []


@pytest.mark.parametrize("shown", [True, False])
def test_he_does_not_walk_back_into_the_line_before_the_spear_has_come_back(shown):
    """It returns to Theseus along the line of the throw 0.26 to 0.63 s after it (handoff 270)."""
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, theseus(), bull())
    him = [theseus()] if shown else []  # else he stands beyond the edge: no row
    for tick in range(16):
        act(policy, *([theseus(ago=tick / 10)] if shown else []), bull(0.0, -400.0), aimed=True)
    act(policy, *([theseus(fired=0.05)] if shown else []), bull(0.0, -400.0))  # let go; the line is y = 0
    x, y = 0.0, 160.0
    for tick in range(12):
        move, button = act(policy, *him, bull(0.0, -400.0), at=(x, y))[:2]
        assert button != DASH
        if move:
            ux, uy = combat_direction(move - 1)
            x, y = x + 54 * ux, y + 54 * uy
        if tick < 6:
            assert y >= 95
    assert y < 95  # then on to Asterius


def thrown(policy, aim=16, rows=True):
    """He aims for `aim` decisions of 0.1 s, then the marker goes. Theseus is out of the picture."""
    act(policy, theseus(), bull(0.0, -400.0))
    for _ in range(aim):
        act(policy, bull(0.0, -400.0), aimed=True)
    return act(policy, *([theseus(x=9000.0)] if rows else []), bull(0.0, -400.0), at=(0.0, 150.0))


@pytest.mark.parametrize("aim, kept", [(8, False), (12, True)])
def test_an_aim_broken_off_leaves_no_line(aim, kept):
    policy = HeuristicPolicy(infer_stalls=False)
    thrown(policy, aim)
    assert (policy._spear_back is not None) == kept


@pytest.mark.parametrize("rows", [True, False])
def test_the_line_counts_from_the_decision_in_which_the_marker_goes(monkeypatch, rows):
    """Whether Theseus still has a row out of the picture, and whether he was ever seen throwing, is all the same."""
    policy, zones = HeuristicPolicy(infer_stalls=False), []
    threats = policy._stadium_threats
    monkeypatch.setattr(policy, "_stadium_threats", lambda *a: zones.append(threats(*a)) or zones[-1])
    policy._stadium_spear = None
    thrown(policy, rows=rows)
    assert policy._spear_back[1] in zones[-1][0] and zones[-1][2] is policy._spear_back[1]
    assert not zones[-1][1]  # no call for the dash


def test_the_line_goes_through_the_middle_of_his_last_step():
    policy = HeuristicPolicy(infer_stalls=False)
    thrown(policy)  # from y = 0 to y = 150 in the last decision
    lane = policy._spear_back[1]
    (nx, ny), (ox, oy) = lane.normals[0], lane.origin
    assert abs((0 - ox) * nx + (75 - oy) * ny) < 1


def test_the_way_back_reaches_him_when_theseus_was_last_seen_farther_off_than_it_flies():
    """Live118 and live131: he stood still in it, 1,319 and 1,337 units from that place (handoff 338)."""
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, theseus(1320.0), bull(0.0, -400.0), view=400)  # seen once, then beyond the edge
    for _ in range(16):
        act(policy, bull(0.0, -400.0), aimed=True)
    act(policy, bull(0.0, -400.0))  # let go
    assert policy._spear_back[1].clearance((0.0, 0.0), (0.0, 0.0)) < 1
    assert policy._spear_back[1].clearance((-300.0, 0.0), (-300.0, 0.0)) < 1  # nor by backing off
    assert policy._spear_back[1].clearance((0.0, 160.0), (0.0, 160.0)) > 1
