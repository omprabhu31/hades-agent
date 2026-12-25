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
            if not approach._legs:
                break
        assert decision == navigation.MAX_TARGET_RESUMES
        assert approach._resumes == {KEY: navigation.MAX_TARGET_RESUMES}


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
    for _ in range(navigation.MAX_ROUTE_PAUSE_DECISIONS):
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


def test_the_short_wait_ends_with_a_fair_share_spent(bank):
    enemy, other = spread_shot(1, 425), (2, "SpreadShotUnit")
    approach = navigation.CombatApproach()
    spent(approach)
    for used in ({KEY: navigation.SHORT_STALL_TARGET_SLICES}, {other: navigation.SHORT_STALL_VISIT_SLICES}):
        approach._escalation_spent = {key: slices - 1 for key, slices in used.items()}
        assert approach.stall_decisions(enemy) == navigation.ISLAND_SPENT_STALL_DECISIONS
        approach._escalation_spent = used
        assert approach.stall_decisions(enemy) == navigation.ISLAND_STALL_DECISIONS


@pytest.mark.parametrize("renew", ["fresh_attempt", "refunded_attempt"])
def test_a_new_attempt_refunds_no_resume(bank, renew):
    approach = adopted(bank)
    approach._resumes[KEY] = navigation.MAX_TARGET_RESUMES
    approach = getattr(approach, renew)()
    step(approach)
    assert CROSSING in approach._legs
    approach.pause()
    step(approach)
    assert not approach._legs or len(bank.searches) == 3  # dropped, at most searched for anew
    assert approach._resumes[KEY] == navigation.MAX_TARGET_RESUMES


def test_the_visit_has_a_resume_limit_too(bank):
    approach = adopted(bank)
    approach._resumes = {(2, "X"): navigation.MAX_VISIT_RESUMES}
    assert not approach._charge_resume(KEY)
    approach.terrain_view({"room": {"name": "B_Other", "depth": 3}})
    assert approach._charge_resume(KEY)


def test_an_abandoned_route_is_not_taken_up_again(bank):
    approach = adopted(bank)
    approach.pause()
    approach.abandon_stalled_route()
    assert not approach.following(spread_shot(1, 425))
    step(approach)
    assert not approach._legs and not approach._resumes  # its ordinary search failed here


def test_a_new_room_ends_what_a_dodge_kept(bank):
    other = {"room": {"name": "B_Other", "depth": 3}}
    approach = adopted(bank)
    approach.pause()
    approach.terrain_view(other)
    assert not approach.following(spread_shot(1, 425))
    bank.slices = 10
    approach = navigation.CombatApproach()
    step(approach)
    spent(approach)
    step(approach, replan=True)
    approach.pause()
    assert approach.following(spread_shot(1, 425))
    approach.terrain_view(other)
    assert not approach.following(spread_shot(1, 425)) and not approach._island_pending


@pytest.fixture
def danger(monkeypatch):
    monkeypatch.setattr(planner, "combat_zones", lambda obs: ([(*START, 60)], [(*START, 50)]))


def test_inside_a_danger_zone_it_waits_but_not_for_ever(bank, danger):
    approach = navigation.CombatApproach()
    approach._paused = ((approach.terrain_view(island_observation(-300, [], cast_ammo=0))[0], bank, None), KEY), [CROSSING]
    step(approach)
    assert approach._paused is not None and not approach._legs and not approach._resumes
    for _ in range(navigation.MAX_ROUTE_PAUSE_DECISIONS):
        step(approach)
    assert approach._paused is None


def test_another_target_ends_it_inside_a_danger_zone_too(bank, danger):
    approach = navigation.CombatApproach()
    approach._paused = ((approach.terrain_view(island_observation(-300, [], cast_ammo=0))[0], bank, None), KEY), [CROSSING]
    step(approach, enemy=spread_shot(2, 425))
    assert approach._paused is None


def test_a_wider_search_ends_when_its_target_is_gone(bank):
    bank.slices = 100
    approach = navigation.CombatApproach()
    spent(approach)
    step(approach, replan=True)
    for _ in range(navigation.MAX_ROUTE_PAUSE_DECISIONS):
        approach.pause()
    assert approach.following(spread_shot(1, 425))
    approach.pause()
    assert not approach.following(spread_shot(1, 425))
    assert not approach._island_pending and approach._escalation is None


def test_it_is_rejoined_only_from_a_clear_waypoint(bank):
    near, far = planner.Leg((-250, 12.5)), planner.Leg((-150, 12.5))
    legs = near, far, CROSSING
    clear = {(-150, 12.5), (-250, 12.5)}
    bank.terrain_step_clear = lambda a, b, **_: b in clear
    assert navigation.CombatApproach._rejoin(bank, START, legs, (), 100) == legs[1:]
    clear.discard((-150, 12.5))
    assert navigation.CombatApproach._rejoin(bank, START, legs, (), 100) == legs
    clear.clear()
    assert navigation.CombatApproach._rejoin(bank, START, legs, (), 100) == ()
    # At the takeoff itself no walk is needed.
    assert navigation.CombatApproach._rejoin(bank, (-20, 12.5), legs, (), 100) == legs[2:]


def test_it_is_not_rejoined_through_a_danger_zone(bank):
    legs = planner.Leg((-150, 12.5)), CROSSING
    rejoin = navigation.CombatApproach._rejoin
    assert rejoin(bank, START, legs, (), 100) == (CROSSING,)
    assert rejoin(bank, START, legs, ((-220, 12.5, 40),), 100) == ()


def test_a_resume_dropped_at_once_refunds_no_takeoff_attempt(bank):
    near = (-20, 12.5)
    enemy = spread_shot(1, 425)
    approach = navigation.CombatApproach()
    step(approach, near)
    approach._legs = [CROSSING]
    approach._route_key = (*approach._route_key[:4], 440)  # planned for another strike range
    approach._bank_attempts[KEY] = 20
    approach.pause()
    step(approach, near, enemy=enemy)
    assert approach._bank_attempts.get(KEY, 0) >= 20


@pytest.mark.parametrize("x, kept, chosen", [(-40, True, 2), (100, True, 1), (-40, False, 1)])
def test_after_a_dodge_he_turns_on_a_near_enemy_on_his_bank(bank, x, kept, chosen):
    """300 units off on his bank; 400 off across the lava; or no dodge, and the crossing goes on."""
    far, near = spread_shot(1, 425), spread_shot(2, x if x < 0 else 100)
    policy = HeuristicPolicy(infer_stalls=False)
    obs = {**island_observation(START[0], [far], cast_ammo=0), "elapsed_frames": 6}
    policy.act(obs)
    approach = policy._combat_approach
    approach._legs = [CROSSING]
    if kept:
        approach.pause()
    row = [(abs(e["x"] - START[0]), e["x"] - START[0], 0, e) for e in (far, near)]
    target = policy._reachable_lava_target({**obs, "enemies": [far, near]}, START, row, [], [], 0, 0)
    assert target[3]["id"] == chosen


def test_the_short_wait_counts_decisions_on_one_target():
    policy = HeuristicPolicy()
    first, second = spread_shot(1, 425), spread_shot(2, 425)
    for enemy in (first, second):
        policy._combat_approach._island_hold_counts[enemy["id"], enemy["name"]] = navigation.MAX_ISLAND_SEARCH_SLICES
    wait = navigation.ISLAND_SPENT_STALL_DECISIONS
    policy._island_idle_decisions = 5
    assert not policy._island_stalled(first)
    policy._island_idle_decisions = 5 + wait
    assert policy._island_stalled(first)
    assert not policy._island_stalled(second)
    policy._island_idle_decisions += wait - 1
    assert not policy._island_stalled(second)
    policy._island_idle_decisions += 1
    assert policy._island_stalled(second)
    policy._island_idle_decisions = wait - 1  # progress in between started the count again
    assert not policy._island_stalled(second)
    policy._island_idle_decisions = navigation.ISLAND_STALL_DECISIONS
    assert policy._island_stalled(first)  # the ordinary wait spans targets


def test_the_policy_searches_wider_after_the_short_wait(bank):
    """Through act: the first wider search of a target with its searches spent."""
    bank.route = None
    policy = HeuristicPolicy(infer_stalls=False)
    policy.configure_bank_pulses(48)
    obs = {**island_observation(-300, [dict(spread_shot(1, 425), hpFrac=1.0)], cast_ammo=0), "elapsed_frames": 6}
    policy.act(obs)
    spent(policy._combat_approach)
    policy._combat_approach._island_failures.clear()
    for decision in range(100):
        policy.act(obs)
        if policy._combat_approach.escalation_started:
            break
    assert decision <= navigation.ISLAND_SPENT_STALL_DECISIONS


def test_the_narrow_bank_check_refunds_no_resume(bank):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.configure_bank_pulses(48)
    policy._lava_view = None
    policy._combat_approach._resumes = {KEY: 7}
    policy._island_stuck_decisions = navigation.NARROW_BANK_IDLE_DECISIONS
    before = policy._combat_approach
    policy._narrow_stuck_bank(island_observation(-300, [spread_shot(1, 425)], cast_ammo=0), START)
    assert policy._combat_approach is not before and policy._combat_approach._resumes == {KEY: 7}


def test_the_policy_pauses_for_a_reflex(monkeypatch):
    policy = HeuristicPolicy()
    calls = []
    monkeypatch.setattr(policy._combat_approach, "pause", lambda: calls.append("pause"))
    monkeypatch.setattr(policy, "_choose", lambda *args: (1, 0, 0))
    policy.act({**island_observation(-100, [spread_shot(1, 425)], cast_ammo=0), "elapsed_frames": 5})
    assert calls == ["pause"]
