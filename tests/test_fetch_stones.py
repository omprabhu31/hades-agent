import pytest

from agent.env.actions import CAST, DASH, IDLE, SPECIAL
from agent.policy.fetch_stones import StoneFetch, detour_budget, detour_cost
from agent.policy.heuristic import HeuristicPolicy, _RangedZone


DIO = {"name": "DionysusRangedTrait"}
ZEUS = {"name": "ZeusRangedTrait"}


def test_worth_by_boon_poms_and_stones_in_hand():
    worth = lambda traits, ammo=0: detour_budget(traits, ammo, 540)
    assert 0 == worth([]) < worth([ZEUS]) < worth([ZEUS, ZEUS]) < worth([DIO])
    assert worth([DIO]) < worth([DIO, DIO])
    assert worth([DIO] * 50) < 2 * worth([DIO])
    assert worth([DIO], 2) < worth([DIO], 1) < worth([DIO])


def test_ares_cast_does_not_lodge_either():
    ares = {"name": "AresRangedTrait"}
    assert 0 < detour_budget([ares], 0, 540) < detour_budget([DIO], 0, 540)
    assert detour_budget([ares], 0, 540, all_on_floor=True) == detour_budget([ares], 0, 540)


def test_first_lodged_stone_is_worth_more_with_zeus_or_no_boon():
    for traits in ([], [ZEUS]):
        assert detour_budget(traits, 0, 540, all_on_floor=True) == detour_budget([DIO], 0, 540)
        assert detour_budget(traits, 1, 540, all_on_floor=True) == detour_budget(traits, 1, 540)
    assert detour_budget([DIO], 0, 540, all_on_floor=True) == detour_budget([DIO], 0, 540)


def test_only_seen_stones_count_as_on_the_floor():
    fetch = StoneFetch()
    visit = ("A_Boss01", 12)
    first = {"id": 1, "name": "AmmoPack", "x": 1, "y": 0}
    second = {**first, "id": 2, "x": 2}
    fetch.observe(visit, 0, 2, (), lambda point: True)
    fetch.observe(visit, 1, 0, [first, second], lambda point: point[0] <= 1)
    assert not fetch.all_on_floor
    fetch.observe(visit, 2, 0, [second], lambda point: point[0] > 1)
    assert fetch.all_on_floor
    assert set(fetch.visible) == {2}
    fetch.observe(visit, 3, 0, [second], lambda point: True)
    assert not fetch.all_on_floor
    fetch.observe(("A_Boss02", 13), 4, 0, [second], lambda point: True)
    assert not fetch.all_on_floor


def test_price_is_extra_walk_out_of_reach_and_full_walk_in_reach():
    assert detour_cost((0, 0), (300, 0), (600, 0), False) == 0
    assert detour_cost((0, 0), (300, 0), (200, 0), True) == 215
    assert detour_cost((0, 0), (-300, 0), (600, 0), False) == 430


def test_stalled_choice_waits_then_tries_another_stone():
    fetch = StoneFetch()
    stones = {1: (0, -270), 2: (-290, 0)}

    def choose(now, x=0):
        return fetch.choose(now, (x, 0), stones, (350, 0), False,
                            600, lambda point: 3 if point == stones[1] else 5)

    assert choose(0) == 3
    assert choose(0.2, -60) == 3  # now closer to the other one
    assert choose(0.4) == 3
    assert choose(0.5) == 5      # missed the progress deadline
    assert choose(0.7) == 5
    assert choose(0.9) == 5
    assert choose(1.0) == 0     # both resting, so combat gets the decision


def _walk(fetch, now, start, stone=(0, -400), budget=5000):
    return fetch.choose(now, start, {1: stone}, (350, 0), False, budget, lambda point: 3)


def test_a_dodge_costs_no_patience():
    fetch = StoneFetch()
    assert _walk(fetch, 0, (0, 0)) == 3
    assert _walk(fetch, 0.7, (150, 0)) == 3  # he dodged, and is farther off now
    assert _walk(fetch, 0.9, (150, 0)) == 3
    assert _walk(fetch, 1.0, (150, 0)) == 3
    assert _walk(fetch, 1.2, (150, 0)) == 0  # but standing still 0.45 s of his own does


def test_no_walk_lasts_for_ever_and_none_begins_far_off():
    fetch = StoneFetch()
    assert [_walk(fetch, k / 10, (0, 4 * -k), (0, -700)) for k in range(5)] == [3] * 5  # 4 a step is no progress
    assert _walk(fetch, 0.5, (0, -20), (0, -700)) == 0
    fetch = StoneFetch()
    assert all(_walk(fetch, k / 10, (0, -30 * k), (0, -700)) == 3 for k in range(16))
    assert _walk(fetch, 1.7, (0, -480), (0, -700)) == 0
    assert _walk(StoneFetch(), 0, (0, 0), (0, -735)) == 3
    assert _walk(StoneFetch(), 0, (0, 0), (0, -736)) == 0


def test_the_cheapest_stone_first():
    stones = {1: (-300, 0), 2: (300, 0)}
    fetch = StoneFetch()
    fetch.choose(0, (0, 0), stones, (600, 0), False, 600, lambda point: 5 if point[0] < 0 else 1)
    assert fetch.active[0] == 2


def test_a_stone_out_of_the_picture_counts_only_as_long_as_it_can_lie_there():
    fetch = StoneFetch()
    fetch.observe(("A_Boss01", 12), 0, 1, [{"id": 1, "name": "AmmoPack", "x": 0, "y": 0}], lambda point: True)
    fetch.observe(("A_Boss01", 12), 24, 0, (), lambda point: False)
    assert fetch.all_on_floor
    fetch.observe(("A_Boss01", 12), 26, 0, (), lambda point: False)
    assert not fetch.all_on_floor


def observation(stone=(0, -230), *, name="A_Test", enemy=None, combat=True, **hero):
    enemy = enemy or {"id": 42, "name": "Hades" if name == "D_Boss01" else "Thug",
                      "x": 400, "y": 0, "hpFrac": 1, "los": True, "angle": 180}
    return {"hero": {"x": 0, "y": 0, "angle": 0, "hp": 100, "castAmmo": 0, "traits": [DIO], **hero},
            "room": {"name": name, "depth": 1, "combat": combat},
            "view": {"x": 0, "y": 0, "halfWidth": 1000, "halfHeight": 550},
            "enemies": [enemy], "pickups": [{"id": 10, "name": "AmmoPack", "x": stone[0], "y": stone[1]}],
            "elapsed_frames": 2}


def decide(obs):
    return tuple(HeuristicPolicy().act(obs))


def without_stones(obs):
    return decide({**obs, "pickups": []})


def test_picture_edge_and_undrawn_hud():
    visible = observation((0, -450))
    assert decide(visible)[:2] == (3, IDLE)
    invisible = observation((0, -451))
    assert decide(invisible) == without_stones(invisible)
    assert decide({**visible, "hud": False}) == without_stones({**visible, "hud": False})


def test_wall_blocks_pickup(monkeypatch):
    obs = observation()
    expected = without_stones(obs)
    policy = HeuristicPolicy()

    class Wall:
        geometry = {}

        @staticmethod
        def terrain_step_clear(start, end):
            return end[1] > -50

    monkeypatch.setattr(policy._combat_approach, "move", lambda *args, **kwargs: None)
    original = policy._combat_approach.terrain_view

    # Give the pickup check a mapped wall without changing the enemy route.
    monkeypatch.setattr(policy._combat_approach, "terrain_view",
                        lambda obs: (("A_Test", 1), Wall(), (True, False))
                        if policy._stone_target is not None else original(obs))
    assert tuple(policy.act(obs)) == expected


def test_windup_dodge_first():
    obs = observation()
    obs["enemies"][0].update(x=150, name="HeavyMelee",
                             windup={"kind": "pose", "name": "EnemyWretchThugAttackCharge", "ago": 0.54})
    expected = without_stones(obs)
    assert expected[1] == DASH
    assert decide(obs) == expected


def test_no_fight_and_soul_catcher():
    for obs in (observation(combat=False), observation(name="C_MiniBoss02")):
        assert decide(obs) == without_stones(obs)


def test_cure_pool_first(monkeypatch):
    obs = observation(name="D_Combat01", poisoned=True)
    monkeypatch.setattr(HeuristicPolicy, "_to_cure_pool",
                        lambda self, *args: (7, IDLE, 0))
    assert decide(obs) == without_stones(obs) == (7, IDLE, 0)


def test_in_elysium_too_but_not_across_a_line_of_fire(monkeypatch):
    obs = observation(name="C_Combat01")
    assert decide(obs)[:2] == (3, IDLE)
    monkeypatch.setattr(HeuristicPolicy, "_theseus_lines", lambda self, *args: [(1.0, 0.0)])
    monkeypatch.setattr(HeuristicPolicy, "_cross_bow_lines",
                        lambda self, obs, position, movement, button, check_walk: (movement, button))
    assert decide(obs) == without_stones(obs)


def test_a_weaving_special_gives_way_like_a_swing(monkeypatch):
    enemy = {"id": 42, "name": "Thug", "x": 150, "y": 0, "hpFrac": 1, "los": True, "angle": 180}
    monkeypatch.setattr(HeuristicPolicy, "_choose", _planned(SPECIAL, enemy))
    obs = observation(enemy=enemy)
    assert without_stones(obs)[1] == SPECIAL
    assert decide(obs)[:2] == (3, IDLE)
    monkeypatch.setattr(HeuristicPolicy, "_choose", _planned(DASH, enemy))
    assert decide(obs) == without_stones(obs)


def _planned(button, enemy):
    """A decision of `_choose` that is an ordinary one at this enemy."""
    def choose(self, obs, hero, hud, position):
        self._stone_target = 150.0, 150.0, 0.0, enemy
        self._stone_context = [self._stone_target], [], []
        return (0 if button == SPECIAL else 5), button, 0
    return choose


def test_a_stone_at_the_enemys_feet_or_a_wall_is_in_reach():
    # The enemy's body bars the last of the way, but the stone is picked up before that.
    enemy = {"id": 42, "name": "Thug", "x": 0, "y": -420, "hpFrac": 1, "los": True, "angle": 270}
    obs = observation((0, -360), enemy=enemy)
    policy = HeuristicPolicy()
    policy.act(obs)
    assert policy._stones.active is not None


def _fetches(monkeypatch, obs, prepare=lambda policy: None):
    """Whether an ordinary decision gives way to the stone, whatever else the fight's rules would do."""
    planned = _planned(IDLE, obs["enemies"][0])

    def choose(self, *args):
        prepare(self)
        return planned(self, *args)

    monkeypatch.setattr(HeuristicPolicy, "_choose", choose)
    policy = HeuristicPolicy()
    policy.act(obs)
    return policy._stones.active is not None


def test_not_while_hades_is_faded(monkeypatch):
    obs = observation(name="D_Boss01")
    assert _fetches(monkeypatch, obs)
    assert not _fetches(monkeypatch, obs, lambda policy: setattr(policy._styx, "unseen", True))


def test_not_while_theseus_aims_his_spear(monkeypatch):
    obs = observation(name="C_Boss01")
    assert _fetches(monkeypatch, obs)
    obs["hero"]["targeted"] = True  # his first look, long before the throw
    assert not _fetches(monkeypatch, obs)


def test_not_during_a_bosss_windup_except_hades(monkeypatch):
    def scene(room, name, pose):
        enemy = {"id": 42, "name": name, "boss": True, "x": 700, "y": 0, "hpFrac": 1, "los": True, "angle": 180}
        return observation(name=room, enemy={**enemy, **({"windup": {"kind": "pose", "name": pose, "ago": 0.1}}
                                                         if pose else {})})

    assert _fetches(monkeypatch, scene("A_Boss01", "Harpy", None))
    assert not _fetches(monkeypatch, scene("A_Boss01", "Harpy", "HarpyBeamPreAttack"))
    assert _fetches(monkeypatch, scene("D_Boss01", "Hades", "HadesPreAttack"))


def test_not_into_the_ground_a_hydras_slam_covers(monkeypatch):
    def scene(pose):
        enemy = {"id": 42, "name": "HydraHeadImmortal", "boss": True, "x": 470, "y": -100, "hpFrac": 1,
                 "los": True, "angle": 180, "windup": {"kind": "pose", "name": pose, "ago": 0.1}}
        return observation(enemy=enemy)  # no map here, so the rest of the Hydra's room rules stay out of it

    assert _fetches(monkeypatch, scene("EnemyHydraRoarPreAttack"))
    assert not _fetches(monkeypatch, scene("EnemyHydraLungePreAttack"))


def test_not_through_a_long_lunge(monkeypatch):
    from agent.policy.heuristic import _LUNGE_REACH
    pose, reach = max(_LUNGE_REACH.items(), key=lambda item: item[1])
    assert reach > 400

    def scene(name):
        enemy = {"id": 42, "name": "Thug", "x": 390, "y": 0, "hpFrac": 1, "los": True, "angle": 180,
                 "windup": {"kind": "pose", "name": name, "ago": 0.1}}
        return observation(enemy=enemy)

    assert _fetches(monkeypatch, scene("Harmless"))
    assert not _fetches(monkeypatch, scene(pose))


def _set(**state):
    return lambda policy: [setattr(policy, name, value) for name, value in state.items()]


@pytest.mark.parametrize("state", [
    {"_failed_moves": {2, 3, 4}}, {"_sword_chain": 1}, {"_beam_left": 3},
    {"_wave_commitment": (3, 1)}, {"_crossing": True}, {"_strafed": True}, {"reflex_movement": True},
    {"_stall_origin": (0, 0)}, {"_petrify_press": True}, {"_ranged_terrain_unknown": True},
    {"_previous_button": DASH}, {"_previous_button": CAST},
    {"_lava_ranged": (_RangedZone((0, -90), 60),)}, {"_wave_lanes": [_RangedZone((0, -90), 60)]},
], ids=str)
def test_what_he_is_doing_already_comes_first(monkeypatch, state):
    obs = observation()
    assert _fetches(monkeypatch, obs)
    assert not _fetches(monkeypatch, obs, _set(**state))


def test_not_when_a_guard_changed_the_decision(monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "_leave_ledge", lambda self, obs, position, movement, button: (7, button))
    assert not _fetches(monkeypatch, observation())


@pytest.mark.parametrize("change", [{"lastSeen": True}, {"x": 1600}], ids=str)
def test_only_with_the_enemy_in_the_picture(monkeypatch, change):
    enemy = {"id": 42, "name": "Thug", "x": 700, "y": 0, "hpFrac": 1, "los": True, "angle": 180}
    assert _fetches(monkeypatch, observation(enemy=enemy))
    assert not _fetches(monkeypatch, observation(enemy={**enemy, **change}))


def test_not_while_poisoned(monkeypatch):
    assert not _fetches(monkeypatch, observation(poisoned=True))


def test_not_through_an_enemy_or_a_hot_trap(monkeypatch):
    enemy = {"id": 42, "name": "Thug", "x": 0, "y": -140, "hpFrac": 1, "los": True, "angle": 0}
    assert not _fetches(monkeypatch, observation((0, -330), enemy=enemy))
    obs = observation()
    monkeypatch.setattr("agent.policy.heuristic.planner.combat_zones", lambda obs: ([(0, -110, 60)], []))
    assert not _fetches(monkeypatch, obs)


def test_not_across_lava_nor_in_asphodel_without_its_map(monkeypatch):
    class Lava:
        def __getattr__(self, name):
            return ()

        @staticmethod
        def intervals(start, end):
            return [(0.2, 0.4)] if end[1] < -50 else []

    original = HeuristicPolicy._fetch_stone

    def with_lava(self, *args):
        self._lava_view = Lava()
        try:
            return original(self, *args)
        finally:
            self._lava_view = None

    with monkeypatch.context() as patch:
        patch.setattr(HeuristicPolicy, "_fetch_stone", with_lava)
        assert not _fetches(patch, observation())
    assert not _fetches(monkeypatch, observation(name="B_NoMap"))


def test_without_a_use_for_the_stone_he_keeps_swinging(monkeypatch):
    def scene(x):
        return observation(traits=[], castAmmo=1, enemy={"id": 42, "name": "Thug", "x": x, "y": 0, "hpFrac": 1,
                                                         "los": True, "angle": 180})
    assert not _fetches(monkeypatch, scene(150))


def test_a_walk_under_way_ends_when_the_stone_is_worth_nothing_any_more(monkeypatch):
    enemy = {"id": 42, "name": "Thug", "x": 150, "y": 0, "hpFrac": 1, "los": True, "angle": 180}
    monkeypatch.setattr(HeuristicPolicy, "_choose", _planned(SPECIAL, enemy))
    policy = HeuristicPolicy()
    assert tuple(policy.act(observation(enemy=enemy)))[:2] == (3, IDLE)
    assert tuple(policy.act(observation(enemy=enemy, traits=[], castAmmo=2)))[1] == SPECIAL
