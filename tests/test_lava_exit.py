"""418: the way out of mapped lava is a short one, and one he can move on."""
import pytest

from agent.macro import planner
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
    assert moves[0] == 1 and set(moves) - {0, 1}


@pytest.mark.parametrize("state", [{"hp": 0}, {"petrified": True}])
def test_standing_without_control_is_no_sign_of_a_wall(act, state):
    act()
    for _ in range(8):
        act(**state)
    assert 1 not in act.policy._stall_headings
