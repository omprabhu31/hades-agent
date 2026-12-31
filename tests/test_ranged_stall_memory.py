"""A heading that failed during a ranged dodge gets another try (handoff 186).

In live102 (B_Combat09) the hero stood 47 s between two Spreaders: the only
open headings had failed 270 units away, while a cast held him."""
import pytest

from agent.env.actions import IDLE
from agent.policy.heuristic import HeuristicPolicy

SECONDS = 0.1  # one decision: two bridge frames


@pytest.fixture(autouse=True)
def witch_lanes(monkeypatch):
    """The Witch stands in for any lane; outside the Furies' rooms hers are gone (handoff 294)."""
    monkeypatch.setattr(HeuristicPolicy, "_fury_room", lambda self: True)


def _scene(room):
    return {
        "room": {"name": room, "combat": True, "depth": 17},
        "hero": {"x": 100.0, "y": 200.0, "angle": 0, "hp": 40, "castAmmo": 0},
        "enemies": [{"id": 1, "name": "LightRangedElite", "x": 500.0, "y": 200.0, "angle": 180}],
    }


def _step(policy, obs, tick):
    """A Witch who keeps firing, so the dodge cue never changes."""
    obs["enemies"][0]["firedAgo"] = (tick % 8) / 10
    return policy.act({**obs, "elapsed_frames": 2, "hero": dict(obs["hero"]),
                       "enemies": [dict(enemy) for enemy in obs["enemies"]]})


def _locked(room):
    """Hold the hero in place until he gives up on every heading."""
    obs, policy = _scene(room), HeuristicPolicy()
    for tick in range(20):
        action = _step(policy, obs, tick)
        if len(policy._failed_moves) >= 7 and tuple(action[:2]) == (0, IDLE):
            return obs, policy, tick + 1
    raise AssertionError("he never gave up: the scene no longer tests anything")


@pytest.mark.parametrize("room", ["A_Boss03", "A_Combat01", "B_Combat09", "C_Combat01"])
def test_failed_headings_are_open_again_once_the_hero_has_left_the_spot(room):
    obs, policy, tick = _locked(room)
    obs["hero"]["y"] += 110  # over one terrain guard step (105)
    obs["enemies"][0]["y"] += 110
    _step(policy, obs, tick)
    assert not policy._failed_moves
    assert not policy._ranged_stall_origins and not policy._ranged_stall_times


def test_failed_headings_stay_closed_near_the_spot_at_first():
    obs, policy, tick = _locked("B_Combat09")
    before = set(policy._failed_moves)
    obs["hero"]["y"] += 60
    _step(policy, obs, tick)
    assert before <= policy._failed_moves


@pytest.mark.parametrize("room", ["A_Boss03", "B_Combat09", "C_Combat01"])
def test_a_hero_pinned_under_steady_fire_tries_again(room):
    obs, policy, tick = _locked(room)
    still = longest = walks = 0
    for later in range(tick, tick + 200):
        moved = _step(policy, obs, later)[0] > 0
        still = 0 if moved else still + 1
        longest, walks = max(longest, still), walks + moved
    assert 2.0 <= longest * SECONDS <= 3.0  # waits a while, but no longer than this
    # He tries each heading about once a wait. He does not lean on the wall.
    assert walks < 100


def test_a_failure_on_unknown_terrain_does_not_open_with_time():
    """Those have a retry of their own (handoff 094)."""
    obs, policy, tick = _locked("B_Combat09")
    move = next(iter(policy._ranged_stall_origins))
    policy._unknown_terrain_failures.add(move)
    policy._ranged_stall_times[move] = policy._game_now - 60
    obs["hero"]["y"] += 10  # moved, so this decision adds no failure
    _step(policy, obs, tick)
    assert move in policy._ranged_stall_origins


def test_place_and_time_of_a_failure_are_forgotten_together():
    obs, policy, tick = _locked("B_Combat09")
    assert set(policy._ranged_stall_times) == set(policy._ranged_stall_origins) != set()
    policy._clear_stuck_route()
    assert not policy._ranged_stall_origins and not policy._ranged_stall_times


def test_a_cast_that_holds_him_closes_no_heading():
    # live146, D_Combat06: three casts in half a second, four headings of open floor given up for 3 s, two bombs (handoff 402).
    def failed(casts):
        obs, policy = _scene("B_Combat09"), HeuristicPolicy()
        for tick in range(5):
            _step(policy, obs, tick)
            if casts:
                policy._cast_at, policy._was_rooted = policy._game_now, True
                policy._root_since = max(policy._root_since, policy._game_now - 0.1 * tick)
        return policy._failed_moves
    assert failed(False) and not failed(True)


def test_casts_without_a_break_do_not_hide_a_wall_for_good():
    from agent.policy.heuristic import _CAST_ROOTS_LONGEST
    policy = HeuristicPolicy()
    policy._root_since, policy._previous_position, policy._previous_move = 0.0, (0.0, 0.0), 1
    for tick in range(30):
        policy._game_now = tick / 10
        policy._cast_at, policy._was_rooted = policy._game_now - 0.1, True
        policy._note_stall(("ranged", "test"), (0.0, 0.0))
        if policy._failed_moves:
            break
    assert policy._failed_moves == {1} and policy._game_now <= _CAST_ROOTS_LONGEST + 0.1
