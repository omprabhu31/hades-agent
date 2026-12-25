"""Handoff 203: a dodge costs the hero neither his way across the lava nor the search for one."""
import pytest

from agent.env import navigation
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy
from test_asphodel_crossings import island_grid
from test_bc05_combat_approach import island_observation, spread_shot

CROSSING = planner.Leg((312.5, 12.5), (12.5, 12.5))
KEY = (1, "SpreadShotUnit")
START = (-300, 12.5)


@pytest.fixture
def bank(monkeypatch):
    """A split island. A search takes `slices` slices, then finds `route`."""
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    grid.searches, grid.route, grid.slices = [], [CROSSING], 1

    def search(start, *args, **kwargs):
        grid.searches.append(start)
        for _ in range(grid.slices - 1):
            yield planner.SEARCH_PENDING
        yield grid.route

    monkeypatch.setattr(grid, "combat_search", search)
    return grid


def step(approach, position=START, *, enemy=None, replan=False, room="B_Test"):
    enemy = enemy or spread_shot(1, 425)
    obs = island_observation(position[0], [enemy], cast_ammo=0)
    obs["hero"]["y"] = position[1]
    obs["room"]["name"] = room
    action = approach.move(obs, position, enemy, 240, False, infer_stalls=False, island=True, replan=replan)
    if isinstance(action, int):
        approach.record_move(position, action)
    return action


def spent(approach):
    """The target's ordinary searches are used up, as in live107 from 60 s on."""
    approach._island_hold_counts[KEY] = navigation.MAX_ISLAND_SEARCH_SLICES


def adopted(bank):
    approach = navigation.CombatApproach()
    step(approach)
    assert CROSSING in approach._legs
    return approach


def test_a_dodge_keeps_the_crossing_for_one_slice(bank):
    approach = adopted(bank)
    before = approach._island_search_slices
    approach.pause()
    assert not approach._legs and approach.following(spread_shot(1, 425))
    assert step(approach)
    assert CROSSING in approach._legs and len(bank.searches) == 1
    assert approach._island_search_slices == before + 1


def test_a_plain_interrupt_still_drops_it(bank):
    approach = adopted(bank)
    approach.interrupt()
    assert not approach.following(spread_shot(1, 425))
    step(approach)
    assert len(bank.searches) == 2


def test_with_searches_spent_a_resume_costs_an_escalation_slice(bank):
    approach = adopted(bank)
    spent(approach)
    approach.pause()
    step(approach)
    assert CROSSING in approach._legs and len(bank.searches) == 1
    assert approach._escalation_spent == {KEY: 1}


def test_dodges_cannot_hold_a_crossing_for_ever(bank):
    """172's fault: nothing may refund a resume, at the bank either."""
    for position in (START, (-20, 12.5)):
        bank.searches.clear()
        approach = navigation.CombatApproach()
        step(approach, position)
        for decision in range(1000):
            approach.pause()
            step(approach, position)
            if not approach._legs and approach.island_searches_spent(KEY):
                break
        limit = navigation.MAX_ISLAND_SEARCH_SLICES + navigation.MAX_TARGET_ESCALATION_SLICES
        assert decision <= limit
        assert approach._escalation_spent[KEY] <= navigation.MAX_TARGET_ESCALATION_SLICES


def test_a_dodge_does_not_end_a_wider_search(bank):
    bank.slices = 5
    approach = navigation.CombatApproach()
    spent(approach)
    assert step(approach, replan=True) == 0  # held while it searches
    for moved in (-280, -260, -240):
        approach.pause()
        assert approach.following(spread_shot(1, 425)) and not approach.escalation_holding
        step(approach, (moved, 12.5))
    approach.pause()
    step(approach, (-230, 12.5))
    assert len(bank.searches) == 1 and CROSSING in approach._legs
    assert approach._escalation_spent == {KEY: 5}  # every slice paid for


def test_a_search_that_never_ends_stops_at_its_limit_through_dodges(bank):
    bank.slices = 10 ** 6
    approach = navigation.CombatApproach()
    spent(approach)
    step(approach, replan=True)
    for _ in range(navigation.MAX_ISLAND_ESCALATION_SLICES):
        approach.pause()
        step(approach)
    assert approach._escalation is None and not approach._legs
    assert approach._escalation_spent[KEY] <= navigation.MAX_ISLAND_ESCALATION_SLICES


def test_out_of_reach_after_a_dodge_he_searches_again_at_once(bank, monkeypatch):
    approach = adopted(bank)
    spent(approach)
    approach.pause()
    monkeypatch.setattr(approach, "_rejoin", lambda *args: ())
    step(approach)
    assert len(bank.searches) == 2 and approach.escalation_started


@pytest.mark.parametrize("change", [{"enemy": spread_shot(2, 425)}, {"room": "B_Other"}, {"replan": True}])
def test_it_is_not_taken_up_for_another_target_room_or_replan(bank, change):
    approach = adopted(bank)
    approach.pause()
    step(approach, **change)
    assert len(bank.searches) == 2 and approach._paused is None


def test_it_is_forgotten_after_a_run_of_dodges(bank):
    approach = adopted(bank)
    for _ in range(navigation.MAX_ROUTE_PAUSE_DECISIONS + 1):
        approach.pause()
        assert approach._paused is not None
    approach.pause()
    assert approach._paused is None and not approach.following(spread_shot(1, 425))


def test_the_wait_is_short_only_with_searches_spent_and_no_route(bank):
    enemy = spread_shot(1, 425)
    approach = adopted(bank)
    assert approach.stall_decisions(enemy) == navigation.ISLAND_STALL_DECISIONS
    spent(approach)
    assert approach.stall_decisions(enemy) == navigation.ISLAND_STALL_DECISIONS  # still has its route
    approach.pause()
    assert approach.stall_decisions(enemy) == navigation.ISLAND_STALL_DECISIONS
    approach.interrupt()
    assert approach.stall_decisions(enemy) == navigation.ISLAND_SPENT_STALL_DECISIONS
    assert approach.stall_decisions(spread_shot(2, 425)) == navigation.ISLAND_STALL_DECISIONS


def test_the_policy_pauses_for_a_reflex(monkeypatch):
    policy = HeuristicPolicy()
    calls = []
    monkeypatch.setattr(policy._combat_approach, "pause", lambda: calls.append("pause"))
    monkeypatch.setattr(policy, "_choose", lambda *args: (1, 0, 0))
    policy.act({**island_observation(-100, [spread_shot(1, 425)], cast_ammo=0), "elapsed_frames": 5})
    assert calls == ["pause"]
