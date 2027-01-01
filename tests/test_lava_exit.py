"""418: the way out of mapped lava is a short one, and one he can move on."""
import pytest

from agent.env.navigation import LavaView
from agent.macro import planner
from agent.policy import heuristic
from agent.policy.heuristic import HeuristicPolicy


@pytest.fixture
def act(monkeypatch):
    """A strip of lava from x -2000 to 60: the floor to the right is 38 units off, to the left 2,022."""
    def rectangle(left, top, right, bottom, object_id):
        return {"id": object_id, "vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}

    grid = planner.RoomGrid({
        "room": "B_Test", "blocking_polygons": [], "gap_polygons": [], "anchors": {10: (425, 12.5)},
        "lava_polygons": [rectangle(-2000, -200, 60, 400, 1)],
    })
    monkeypatch.setattr(planner, "load", lambda room: grid)
    policy = HeuristicPolicy()

    def step(**hero):
        obs = {"room": {"name": "B_Test", "depth": 17, "combat": True, "biome": "Asphodel"}, "screens": [],
               "hero": {"x": 22.0, "y": 12.5, "angle": 180, "hp": 60, "maxHp": 150, "lava": True,
                        "petrified": False} | hero,
               "doors": [{"id": 10, "x": 425, "y": 12.5}], "traps": [], "spawns": [],
               "enemies": [{"id": 1, "name": "BloodlessNaked", "x": 900, "y": 12.5, "hpFrac": 1, "los": True}]}
        return int(policy.act(obs)[0])

    step.policy = policy
    return step


def test_a_heading_taken_before_does_not_lead_through_the_whole_lava(act):
    act()
    act.policy._lava_exit_heading = 5  # taken while a blast was drawn on the near side
    assert act() == 1


def test_a_heading_within_the_slack_is_kept(act):
    act()
    act.policy._lava_exit_heading = 3  # 212 units against 38
    assert act() == 3


def test_he_gives_up_a_way_out_he_can_not_move_on(act):
    moves = [act() for _ in range(8)]
    looks = heuristic._LAVA_STILL_LOOKS
    assert moves[:looks + 1] == [1] * (looks + 1) and moves[looks + 1] not in (0, 1)


def walk(act, looks, shut, pace=30.0):
    """He really walks; the ways in `shut` lead into a wall the map does not show. The place he gets to."""
    x, y = 22.0, 12.5
    for look in range(looks):
        move = act(x=x, y=y)
        if move and move not in shut:
            x, y = LavaView.end((x, y), move, pace)
        if not -2000 <= x <= 60 or not -200 <= y <= 400:
            return look
    return None


def test_a_hidden_wall_does_not_draw_him_back(act):
    """The only way out is the 2,022 units to the left. (Claude's review: he went to and fro until he died.)"""
    looks = walk(act, 200, shut={1, 2, 3, 4, 6, 7, 8})
    assert looks is not None and looks < 110


def test_an_open_way_is_taken_at_once(act):
    assert walk(act, 10, shut=set()) <= 2


@pytest.mark.parametrize("state", [{"hp": 0}, {"petrified": True}])
def test_standing_without_control_is_no_sign_of_a_wall(act, state):
    act()
    for _ in range(8):
        act(**state)
    assert [act() for _ in range(3)] == [1] * 3 and not act.policy._lava_shut


def test_a_cast_that_roots_him_is_no_sign_of_a_wall(act, monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "rooted_by_cast", property(lambda self: True))
    assert {act() for _ in range(8)} == {1}


def test_dry_floor_forgets_what_was_shut(act):
    for _ in range(6):
        act()
    assert act.policy._lava_shut
    act(x=200.0, lava=False)
    assert not act.policy._lava_shut
