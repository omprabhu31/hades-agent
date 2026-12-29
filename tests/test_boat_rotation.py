"""A missed Asphodel boat yields to another lit boat (handoff 082).

`take_door` already counts a boat it chose and failed to use. `_boat_choice`
used to ignore that count and repeat the higher-scored boat.
"""
import types

import pytest

from agent.macro import planner
from agent.macro.driver import Macro


# Both anchors sit outside the 260-unit press range, and the lower-scored
# boat is the nearer one, so a later choice of it is the miss count at work.
PADS = {1: (900.0, 0.0, 80), 2: (0.0, 400.0, 80)}


def _boats(plan, failures=None):
    room = "B_Combat02"
    doors = [{"id": 1, "x": 900.0, "y": 0.0, "lit": True, "reward": "WeaponUpgrade"},
             {"id": 2, "x": 0.0, "y": 400.0, "lit": True, "reward": "Shop"}]
    obs = {"room": {"name": room, "depth": 8, "biome": "Asphodel", "combat": False, "exitsUnlocked": True},
           "hero": {"x": 0.0, "y": 0.0}, "screens": [], "screen": "InGameUI", "doors": doors}
    macro = Macro.__new__(Macro)
    macro.new_visit()
    macro.obs = lambda: obs
    macro.hero_xy = lambda: (0.0, 0.0)
    macro.interact = lambda: pytest.fail("pressed without reaching a boat")
    macro.dash_towards = lambda *args, **kwargs: None
    macro.walk_to = lambda *args, **kwargs: False
    macro.walk_planned = lambda *args, **kwargs: False

    def walk_geometry(*args, boat=False, recover_off_floor=False, **kwargs):
        assert not (boat and recover_off_floor)
        return False

    macro._walk_geometry = walk_geometry
    grid = types.SimpleNamespace(
        boat_interactions=dict(PADS),
        lava_ids=(), lava_intervals=lambda start, end: (), plan=plan)
    macro._geometry_view = lambda current: (grid, None)
    if failures:
        macro._door_walk_failures = {(room, 8): dict(failures)}
    chosen = []

    def walk_boat(target, radius, deadline, goal_ok, *, crossing):
        chosen.append((target, crossing))
        return False

    macro._walk_boat = walk_boat
    return macro, chosen


def _dry_plan(start, target, radius, zones, **kwargs):
    return [planner.Leg(point=target)]


def test_a_missed_boat_yields_to_another_lit_boat():
    """Two lit boats, both reachable on foot. The higher score is tried
    first. After that miss the next call takes the other boat, and once
    both have been missed it returns to whichever has fewer misses."""
    macro, chosen = _boats(_dry_plan)
    for _ in range(4):
        assert macro.take_door(budget=30) is None
    assert [target for target, _ in chosen] == [PADS[1][:2], PADS[2][:2], PADS[1][:2], PADS[2][:2]]
    assert all(crossing is False for _, crossing in chosen)
    visit = ("B_Combat02", 8)
    assert macro._door_walk_failures[visit] == {(1, 900.0, 0.0): 2, (2, 0.0, 400.0): 2}


def test_dry_routes_precede_lava_walks_within_one_miss_count():
    """At the same miss count a dry route still beats a magma walk, even
    when the walk belongs to the higher-scored boat. A lava boat with
    fewer misses is tried before a dry boat that has been missed more."""
    def plan(start, target, radius, zones, **kwargs):
        if target[0] == 900.0:
            if not kwargs.get("lava_crossing"):
                return None
            return [planner.Leg(point=target, lava_walk=True)]
        return [planner.Leg(point=target)]

    macro, chosen = _boats(plan)
    assert macro.take_door(budget=30) is None
    assert chosen == [(PADS[2][:2], False)]

    macro, chosen = _boats(plan, failures={(2, 0.0, 400.0): 1})
    assert macro.take_door(budget=30) is None
    assert chosen == [(PADS[1][:2], True)]


@pytest.mark.parametrize("hp, walk, taken", [
    (50, False, 1),   # the shop is worth 99, Darkness 22: he dashes across
    (50, True, 2),    # not if he had to walk through the lava
    (200, False, 2),  # healthy, the shop is worth 38
])
def test_a_much_better_boat_is_worth_a_dash_across_the_lava(hp, walk, taken):
    """live114 and live118, B_Combat01: at 35 and 30% health he took Darkness
    and Gems, because the way to the shop's boat crossed the lava."""
    def plan(start, target, radius, zones, *, lava_crossing, **kwargs):
        if target == PADS[2][:2]:
            return [planner.Leg(point=target)]
        return [planner.Leg(point=target, takeoff=(400.0, 0.0), lava_walk=walk)] if lava_crossing else None

    macro, _ = _boats(plan)
    obs = macro.obs()
    obs["hero"].update(hp=hp, maxHp=200, money=157)
    obs["doors"][0]["reward"], obs["doors"][1]["reward"] = "Shop", "RoomRewardMetaPointDrop"
    door, _, _, crossing = macro._boat_choice(obs)
    assert (door["id"], crossing) == (taken, "dash" if taken == 1 else False)
    if taken == 1:  # the dash fails: no other way across, and the dry boat is next
        macro.walk_to = lambda *args, **kwargs: pytest.fail("walked on after the failed dash")
        assert macro.take_door(budget=30) is None
        assert macro._boat_choice(obs)[0]["id"] == 2


def test_the_dash_to_a_better_boat_never_becomes_a_walk_through_the_lava(monkeypatch):
    """Codex's review of 333: the way is planned again on the way there."""
    seen = []
    macro, _ = _boats(_dry_plan)
    macro._lava_room = lambda: False
    macro._walk_geometry = lambda *args, **kwargs: seen.append(kwargs.get("lava_walks", True)) or False
    macro._snapshot = lambda: (None, None, 1.0, 0.0)
    for crossing in ("dash", True, False):
        Macro._walk_boat(macro, (900.0, 0.0), 80, 1e9, None, crossing=crossing)
    assert seen == [False, True, True]


def test_a_plan_without_lava_walks_only_dashes():
    from test_asphodel_crossings import island_grid
    wide = island_grid(240)  # too wide for a dash, not for a walk
    options = dict(allow_dash=False, tight=True, lava_crossing=True)
    assert any(leg.lava_walk for leg in wide.plan((12.5, 12.5), (425, 12.5), 30, **options))
    legs = wide.plan((12.5, 12.5), (425, 12.5), 30, lava_walks=False, **options)
    assert legs is None or not any(leg.lava_walk for leg in legs)
