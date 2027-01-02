"""Rows of enemy shots drawn on screen, and the six gates (handoffs 163, 168)."""
import json
import math
from pathlib import Path
import random
from types import SimpleNamespace

import pytest

from agent.bridge import BridgeMessage
from agent.bridge.game import PREFIX, GameBridge
from agent.bridge.tail import LogTailBridge
from agent.env import CombatConfig, HadesCombatEnv, combat, shot_view
from agent.env.actions import DASH, IDLE
from agent.env.shot_view import BOLTS, CHECKED_WITH_CHILL, CHECKED_WITH_COLDER_CHILL, CIRCLE, COLDER_CHILL, DEATH_ROWS, SLOWING_TRAITS, WEAPONS, ShotView
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone
from scripts import shot_probe_report as report
from scripts.shot_rows_replay import Replay
from tests.test_env_combat import FakeController

WITCH, SPREADER = "LightRangedWeapon", "SpreadShotWeapon"
ROOM = "A_Combat01"


class Grid:
    """A mapped room with one wall across x = `wall`, at y above 0 only if `half`."""
    cells = {(0, 0)}

    def __init__(self, wall=None):
        self.wall = wall
        self.aligned = True, None

    def alignment(self, doors, previous=None, *, breakables=()):
        return self.aligned

    def _intersecting_polygons(self, a, b, *, kind=None):
        if self.wall is not None and min(a[0], b[0]) <= self.wall <= max(a[0], b[0]):
            yield {"id": 1}


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def launch(t=10.0, x=-500.0, y=0.0, angle=0.0, weapon=WITCH, **fields):
    return {"seq": 1, "t": t, "weapon": weapon, "projectile": weapon, "volley": 7, "owner": 100, "x": x, "y": y,
            "angle": angle, "frenzy": False, "room": ROOM, "ownerName": "LightRanged", "heroX": 0, "heroY": 0,
            **fields}


def death(t, weapon=WITCH, index=0, **fields):
    return {"seq": 1, "t": t, "name": weapon, "weapon": weapon, "volley": 7, "owner": 100, "fireIndex": index,
            "deflected": False, **fields}


class Game:
    """Feeds a ShotView one snapshot per 0.05 s, sending events as the bridge does."""

    def __init__(self, *launches, start=10.0, **hero):
        self.view, self.t, self.frame = ShotView(), start, 100
        self.hero = {"x": 0, "y": 0, "traits": [], **hero}
        self.room = {"name": ROOM, "depth": 3, "combat": True}
        self.launches, self.deaths, self.reflects, self.extra, self.obs = list(launches), [], [], {}, {}

    def snapshot(self):
        def sent(rows):
            return [row for row in rows if row["t"] <= self.t + 1e-9 and self.t - row["t"] < 0.14]
        info = {"probe163": {"worldT": self.t, "launches": sent(self.launches), "deaths": sent(self.deaths),
                             "reflects": sent(self.reflects), **self.extra}}
        self.view.observe(self.frame, {"room": self.room, "hero": self.hero, **self.obs}, info)
        return self.view.rows()

    def step(self, frames=1):
        self.t = round(self.t + 0.05 * frames, 3)
        self.frame += frames
        return self.snapshot()

    def until(self, t):
        """Every snapshot's rows up to time t, by time."""
        out = {self.t: self.snapshot()}
        while self.t < t - 1e-9:
            rows = self.step()
            out[self.t] = rows
        return out


def test_the_model_is_the_one_the_probe_report_scored():
    assert set(BOLTS) == {WITCH, SPREADER}
    for name, weapon in BOLTS.items():
        spec = report.WEAPONS[name]
        assert (weapon.barrel, weapon.speed, weapon.range, weapon.fuse) == (
            spec["barrel"], spec["speed"], spec["range"], spec["fuse"])
        assert list(weapon.fan) == report.fan_offsets(spec["pellets"], spec["fan"], "engine")
        fired = launch(weapon=name, angle=130.0)
        view = ShotView()
        view._take_launches([fired], ROOM, 10.0)
        for shot in view.shots:
            x, y, alive, angle = report.fly(spec, fired, shot.index, 11.0, [], order="engine")
            assert alive and shot.at(11.0) == pytest.approx((x, y), abs=0.01) and shot.angle == angle


def test_gate_1_only_inside_the_smaller_box(grid):
    # From the left, out of the picture; the box starts at x = -810.
    rows = Game(launch(x=-1200)).until(11.9)
    shot = {t: -1200 + 55 + 570 * (t - 10) for t in rows}
    first = min(t for t, seen in rows.items() if seen)
    assert shot[first] >= -810
    assert not any(seen for t, seen in rows.items() if shot[t] < -810)
    # Up and down it is 350, less than the 450 of the attack cues.
    rows = Game(launch(x=0, y=-700, angle=270)).until(10.9)
    first = min(t for t, seen in rows.items() if seen)
    assert rows[first][0]["y"] >= -350 + 0.1 * 570 - 25


def test_gate_1_follows_the_picture_not_the_hero(grid):
    game = Game(launch(x=-700))
    game.obs = {"view": {"x": 400, "y": 0, "halfWidth": 1066, "halfHeight": 600}}  # box from -410
    rows = game.until(10.9)
    assert min(row["x"] for seen in rows.values() for row in seen) >= -410


def test_gate_1_a_shot_out_of_the_box_waits_again(grid):
    game = Game(launch())
    assert game.until(10.3)[10.3]
    game.obs = {"view": {"x": 1000, "y": 0, "halfWidth": 1066, "halfHeight": 600}}
    assert game.step() == []
    game.obs = {"view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}}
    assert game.step() == [] and game.step() == [] and game.step()


def test_gate_2_nothing_before_a_tenth_of_a_second(grid):
    rows = Game(launch()).until(10.5)
    assert [t for t, seen in rows.items() if not seen] == [10.0, 10.05]
    assert rows[10.1][0]["age"] == 0 and rows[10.3][0]["age"] == pytest.approx(0.2)


def test_gate_2_the_wait_starts_in_the_box_not_at_the_launch(grid):
    rows = Game(launch(x=-1200)).until(11.0)
    entered = min(t for t in rows if -1145 + 570 * (t - 10) >= -810)
    assert min(t for t, seen in rows.items() if seen) == pytest.approx(entered + 0.1)


def test_gate_3_a_row_is_rounded_and_holds_nothing_else(grid):
    game = Game(launch(x=-503, y=11, angle=23.0, volley=3), launch(seq=2, volley=4, owner=101, weapon=SPREADER, y=40))
    rows = game.until(10.4)[10.4]
    assert len(rows) == 6
    for row in rows:
        assert set(row) == {"kind", "x", "y", "direction", "age"}
        assert row["x"] % 25 == row["y"] % 25 == row["direction"] % 10 == 0
    assert {row["kind"] for row in rows} == {"bolt"}  # one sprite, so not the shooter's type
    assert rows == sorted(rows, key=lambda row: (row["x"], row["y"], row["direction"]))  # not by launch


def test_gate_3_the_same_shot_from_another_shooter_gives_the_same_rows(grid):
    rows = [Game(launch(owner=owner, volley=volley, seq=seq, ownerName=name)).until(10.6)
            for owner, volley, seq, name in ((100, 7, 1, "LightRanged"), (555, 90, 44, "Other"))]
    assert rows[0] == rows[1]


def test_gate_4_the_first_wall_ends_it(grid):
    grid.wall = -100
    rows = Game(launch()).until(12)
    assert rows[10.55] and not any(seen for t, seen in rows.items() if t > 10.6)


def test_gate_4_a_mirrored_room_mirrors_its_walls(grid):
    grid.wall, grid.aligned = 100, (True, 0)  # stored at 100, so at -100 in the game
    rows = Game(launch()).until(12)
    assert rows[10.55] and not any(seen for t, seen in rows.items() if t > 10.6)


@pytest.mark.parametrize("ending", ["wall", "death"])
def test_gate_4_a_shot_crosses_the_checked_oval_then_ends(grid, monkeypatch, ending):
    def polygons(a, b, *, kind):
        assert kind == "wall"
        if a[0] <= -300 <= b[0]:
            yield {"kind": "_Impassable_OvalUnitsOnly"}
        if ending == "wall" and a[0] <= -100 <= b[0]:
            yield {"kind": "_Impassable_Oval"}

    monkeypatch.setattr(grid, "_intersecting_polygons", polygons)
    game = Game(launch())
    if ending == "death":
        game.deaths = [death(10.6)]
    rows = game.until(11)
    assert rows[10.55]
    assert not any(seen for t, seen in rows.items() if t >= 10.65)


def test_gate_4_the_list_holds_the_checked_kind_only():
    # Another kind needs its own check against recorded shots first (user, 2026-12-30; handoff 358).
    from agent.env.shot_view import _CHECKED_SHOT_OUTLINES
    assert _CHECKED_SHOT_OUTLINES == {"_Impassable_OvalUnitsOnly"}


@pytest.mark.parametrize("outline", [
    "ChallengeSwitchBase", "ElysiumDestructiblePillarC", "PhalanxTrap",
    "_Impassable_Tile64IsoUnitsOnly",
])
def test_gate_4_unchecked_outlines_end_the_shot(grid, monkeypatch, outline):
    def polygons(a, b, *, kind):
        assert kind == "wall"
        if a[0] <= -300 <= b[0]:
            yield {"kind": outline, "stops_projectiles": False}

    monkeypatch.setattr(grid, "_intersecting_polygons", polygons)
    rows = Game(launch()).until(11)
    assert rows[10.2]
    assert not any(seen for t, seen in rows.items() if t >= 10.3)


@pytest.mark.parametrize("missing", ["map", "alignment"])
def test_gate_4_no_rows_where_the_walls_are_unknown(grid, monkeypatch, missing):
    if missing == "map":
        monkeypatch.setattr(planner, "load", lambda _: None)
    else:
        grid.aligned = False, None
    assert not any(Game(launch()).until(12).values())


def test_gate_4_its_death_ends_it_for_good(grid):
    game = Game(launch())
    game.deaths = [death(10.32)]
    rows = game.until(12)
    assert rows[10.3] and not any(seen for t, seen in rows.items() if t > 10.32)


def test_gate_4_a_death_ends_only_its_own_pellet(grid):
    game = Game(launch(weapon=SPREADER), launch(weapon=SPREADER, seq=2, owner=101))
    game.deaths = [death(10.32, SPREADER, index=3)]
    rows = game.until(10.5)
    assert len(rows[10.3]) == 10 and len(rows[10.5]) == 9
    left = [shot.index for shot in game.view.shots if shot.owner == 100]
    assert left == [0, 1, 2, 4]


@pytest.mark.parametrize("fields,left", [({"owner": None}, 0), ({"index": None}, 0), ({"volley": "<table>"}, 0),
                                         ({"volley": 8}, 1), ({"owner": 101}, 1), ({"t": 9.9}, 1),
                                         ({"name": "HarpyBeam", "weapon": "HarpyBeam"}, 1)])
def test_gate_4_an_unclear_death_ends_all_it_could_be(grid, fields, left):
    game = Game(launch())
    index = fields.pop("index", 0)
    game.deaths = [{**death(10.32, index=index), "t": 10.32, **fields}]
    game.deaths[0]["t"] = max(game.deaths[0]["t"], 9.9)
    game.until(10.5)
    assert len(game.view.shots) == left


def test_gate_4_a_death_can_arrive_before_its_launch(grid):
    game = Game(start=10.3)
    late = launch(t=10.0)
    game.extra = {"deaths": [death(10.2)]}
    game.snapshot()
    game.extra = {"launches": [late]}
    game.step()
    game.extra = {}
    assert not any(game.until(11).values())


@pytest.mark.parametrize("t", [10.05, None])
def test_gate_4_a_death_is_remembered_for_a_much_later_launch(grid, t):
    game = Game(start=10.3)
    game.extra = {"deaths": [{**death(10.05), "t": t}]}
    game.snapshot()
    game.extra = {}
    game.step(3)
    game.extra = {"launches": [launch(t=10.0)]}
    game.step()
    # Without a time, only what flew before the death arrived can be meant.
    assert game.view.shots == []


@pytest.mark.parametrize("volley", [7, None])
def test_gate_4_a_deflection_ends_it(grid, volley):
    game = Game(launch())
    game.reflects = [{"seq": 1, "t": 10.32, "name": WITCH, "volley": volley}]
    rows = game.until(12)
    assert rows[10.3] and not any(seen for t, seen in rows.items() if t > 10.32)


@pytest.mark.parametrize("fields,left", [({}, 1), ({"volley": 70}, 0), ({"volley": None}, 0), ({"name": None}, 1),
                                         ({"name": WITCH, "volley": 70}, 2), ({"name": "HarpyBeam"}, 2),
                                         ({"name": "SwordWeapon", "volley": 70}, 2)])
def test_gate_4_an_unknown_deflection_fails_closed(grid, fields, left):
    """Its volley if one matches, or every shot. Another known weapon's is no concern."""
    game = Game(launch(), launch(seq=2, volley=8, owner=101), launch(seq=3, volley=7, owner=102, weapon="HarpyBeam"))
    game.reflects = [{"seq": 1, "t": 10.32, "name": "NeverSeen", "volley": 7, **fields}]
    real = game.view.observe
    game.view.observe = lambda frame, obs, info: real(frame, obs, {**info, "heroFires": [{"weapon": "SwordWeapon"}]})
    game.until(10.3)
    assert len(game.view.shots) == 2
    game.until(10.6)
    assert len(game.view.shots) == left


def test_gate_4_an_unknown_deflection_spares_later_launches(grid):
    game = Game(launch(), launch(t=10.4, seq=2, volley=8))
    game.reflects = [{"seq": 1, "t": 10.32, "name": "NeverSeen", "volley": 70}]
    game.until(10.7)
    assert [shot.volley for shot in game.view.shots] == [8]


@pytest.mark.parametrize("t", [None, "<table>"])
def test_gate_4_an_ending_without_a_time_still_counts(grid, t):
    game = Game(launch(), launch(t=10.5, seq=2, owner=101))
    game.until(10.3)
    game.extra = {"deaths": [{**death(0), "t": t, "owner": None}]}
    assert game.step() == []
    game.extra = {}
    game.until(10.8)
    assert [shot.owner for shot in game.view.shots] == [101]  # fired after it arrived


@pytest.mark.parametrize("weapon", [WITCH, SPREADER])
def test_gate_4_the_end_of_its_range_ends_it(grid, weapon):
    game = Game(launch(weapon=weapon, x=-700))
    end = 10 + min(WEAPONS[weapon].fuse, WEAPONS[weapon].range / WEAPONS[weapon].speed)
    game.hero["x"] = 0
    rows = game.until(15.5)
    assert any(seen for t, seen in rows.items() if end - 0.8 < t < end)
    assert not any(seen for t, seen in rows.items() if t >= end) and not game.view.shots


def test_gate_4_the_end_of_its_fuse_ends_it(grid, monkeypatch):
    monkeypatch.setitem(WEAPONS, WITCH, shot_view.Weapon(55, 570, 1200, 0.5, (0,)))
    rows = Game(launch()).until(12)
    assert rows[10.45] and not any(seen for t, seen in rows.items() if t >= 10.5)


@pytest.mark.parametrize("change", [{"name": "A_Combat02"}, {"depth": 4}])
def test_gate_4_a_room_change_ends_it_for_good(grid, change):
    game = Game(launch())
    before = game.room
    assert game.until(10.3)[10.3]
    game.room = {**before, **change}
    assert game.step() == []
    game.room = before
    assert not any(game.until(11).values())


@pytest.mark.parametrize("weapon,fields", [
    ("LightRangedWeaponElite", {}), ("FreezeShotSpread", {}), ("HydraDartVolley", {}),
    ("SpreadShotMinibossCross", {"projectile": SPREADER}), ("SpreadShotMinibossRadial", {"projectile": SPREADER}),
    ("SpreadShotMinibossCone", {"projectile": SPREADER}), (WITCH, {"frenzy": True}), (WITCH, {"frenzy": None}),
    (SPREADER, {"frenzy": True}), (WITCH, {"projectile": "Other"}), (WITCH, {"volley": None}),
    (WITCH, {"volley": "<table>"}), (WITCH, {"room": "A_Combat02"}), (WITCH, {"weapon": ["LightRangedWeapon"]}),
    (SPREADER, {"eliteAttrs": ["Blink"]}), (WITCH, {"eliteSpeed": 0.3}),
])
def test_gate_5_only_the_checked_weapons(grid, weapon, fields):
    assert not any(Game({**launch(weapon=weapon), **fields}).until(12).values())


@pytest.mark.parametrize("attrs", [None, [], {}])
def test_gate_5_an_elite_without_attributes_passes(grid, attrs):
    assert Game(launch(weapon=SPREADER, elite=True, eliteAttrs=attrs)).until(10.5)[10.5]


@pytest.mark.parametrize("traits", [[{"name": "FreezeTimeDashTrait"}], [{"name": "SlowProjectileTrait"}], None,
                                    [{"name": "ZeusWeaponTrait", "god": "Zeus"}, {"name": "InstantChillKill"}],
                                    [{"name": "DemeterRetaliateTrait"}], [{"name": "IceStrikeArrayTrait"}]])
def test_gate_5_no_rows_while_a_boon_may_slow_the_shot(grid, traits):
    assert not any(Game(launch(), traits=traits).until(12).values())


CHILL = [{"name": "DemeterSecondaryTrait", "god": "Demeter"}]


@pytest.mark.parametrize("weapon,fields", [(WITCH, {}), (SPREADER, {}), ("RangedBurrowerWeapon", {}),
                                           ("RangedBurrowerWeaponElite", {"projectile": "RangedBurrowerWeapon"}),
                                           ("ArcherTrapWeapon", {"x": -700}),
                                           ("SawTrapWeapon", {"x": -700, "projectile": "SawTrapWeapon"}), ("HydraDart", {"x": -700}),
                                           ("HydraRoar", {"x": -700, "t": 10.6})])  # aimed 0.5 s before
@pytest.mark.parametrize("name", ["DemeterWeaponTrait", "DemeterRushTrait", "DemeterShoutTrait"])
def test_gate_5_demeters_chill_hides_no_checked_shot(grid, name, weapon, fields):
    game = Game({**launch(weapon=weapon), **fields}, traits=[{"name": name, "god": "Demeter"}])
    assert any(game.until(11.5).values())


def test_gate_5_every_other_weapon_is_left_out_with_chill():
    """A weapon joins only after its own live check with a boon of hers."""
    assert CHECKED_WITH_CHILL == {WITCH, SPREADER, "RangedBurrowerWeapon", "RangedBurrowerWeaponElite", "ArcherTrapWeapon",
                                    "HydraDart", "HydraRoar", "SawTrapWeapon"}


@pytest.mark.parametrize("weapon,projectile", [("FreezeShotWeapon", "FreezeShotWeapon")])
def test_gate_5_chill_hides_the_shots_not_checked_with_it(grid, weapon, projectile):
    fired = {**launch(weapon=weapon, x=-700), "projectile": projectile}
    assert any(Game(fired).until(11).values())
    for traits in (CHILL, [{"name": "DemeterRushTrait"}], [{"name": "Any", "god": "Demeter"}],
                   [{"name": "HarvestBoonTrait"}], [{"name": "BlizzardOrbTrait", "god": "Poseidon"}]):
        assert not any(Game(fired, traits=traits).until(11).values())


@pytest.mark.parametrize("name", sorted(SLOWING_TRAITS))
def test_gate_5_each_slowing_boon_hides_a_witchs_shot(grid, name):
    assert not any(Game(launch(), traits=[{"name": name, "god": "Demeter"}]).until(12).values())


@pytest.mark.parametrize("name", sorted(SLOWING_TRAITS - {COLDER_CHILL}))
def test_gate_5_a_slowing_boon_taken_in_flight_ends_a_saws_rows(grid, name):
    game = Game({**launch(weapon="SawTrapWeapon", x=-700), "projectile": "SawTrapWeapon"}, traits=CHILL)
    assert game.until(10.4)[10.4]
    game.hero["traits"] = [*CHILL, {"name": name}]
    assert not game.step()
    game.hero["traits"] = CHILL
    assert not game.step()


def test_her_colder_chill_counts_as_slowing():
    assert COLDER_CHILL in SLOWING_TRAITS


def test_gate_5_only_the_saw_keeps_its_rows_with_her_colder_chill(grid):
    """User, 2027-01-01: the saw blade alone, with this trait alone."""
    assert CHECKED_WITH_COLDER_CHILL == {"SawTrapWeapon"}
    saw = {**launch(weapon="SawTrapWeapon", x=-700), "projectile": "SawTrapWeapon"}
    colder = {"name": COLDER_CHILL, "god": "Demeter"}
    plain = Game(saw).until(10.4)[10.4]
    assert plain and Game(saw, traits=[colder]).until(10.4)[10.4] == plain
    assert Game(saw, traits=[*CHILL, colder]).until(10.4)[10.4] == plain
    for name in SLOWING_TRAITS - {COLDER_CHILL}:
        assert not any(Game(saw, traits=[colder, {"name": name}]).until(11).values())
    for weapon in CHECKED_WITH_CHILL - {"SawTrapWeapon"}:
        fired = {**launch(weapon=weapon, x=-700), "projectile": shot_view.WEAPONS[weapon].projectile or weapon}
        if weapon == "HydraRoar":
            fired["t"] = 10.6  # aimed 0.5 s before
        assert any(Game(fired, traits=CHILL).until(11.5).values())
        assert not any(Game(fired, traits=[*CHILL, colder]).until(11.5).values())


def test_gate_5_her_colder_chill_taken_and_lost_in_flight(grid):
    colder = {"name": COLDER_CHILL, "god": "Demeter"}
    saw = {**launch(weapon="SawTrapWeapon", x=-700), "projectile": "SawTrapWeapon"}
    for fired, kept in ((saw, True), (launch(x=-700), False)):
        game = Game(fired, traits=CHILL)
        assert game.until(10.4)[10.4]
        for traits in ([*CHILL, colder], CHILL):  # a shot dropped once stays dropped
            game.hero["traits"] = traits
            assert bool(game.step()) is kept


def test_gate_5_a_boon_of_hers_taken_and_lost_in_flight(grid):
    gem = {**launch(weapon="FreezeShotWeapon", x=-700, seq=2, owner=101), "projectile": "FreezeShotWeapon"}
    game = Game(launch(x=-700), gem)
    both = game.until(10.4)[10.4]
    game.hero["traits"] = CHILL
    one = game.step()
    game.hero["traits"] = []
    after = game.step()
    assert (len(both), len(one), len(after)) == (2, 1, 1)


@pytest.mark.parametrize("gap", ["frames", "lost", "error", "absent"])
def test_missed_events_drop_every_shot(grid, gap):
    game = Game(launch())
    game.extra = {"lostDeath": 2}
    assert game.until(10.3)[10.3]
    if gap == "frames":
        assert game.step(3) and game.step(4) == []
    elif gap == "lost":
        game.extra = {"lostDeath": 3}
        assert game.step() == []
    elif gap == "error":
        game.extra = {"error": "boom"}
        assert game.step() == []
    else:
        game.t, game.frame = game.t + 0.05, game.frame + 1
        game.view.observe(game.frame, {"room": game.room, "hero": game.hero}, {})
    assert not any(game.until(12).values())


def test_equal_places_are_sorted_by_age_not_launch(grid):
    game = Game(launch(), launch(t=10.2, x=-500 + 114, seq=2, owner=101))  # one on top of the other
    ages = [row["age"] for row in game.until(10.6)[10.6]]
    assert ages == sorted(ages) and ages[0] < ages[1]


def test_malformed_data_is_no_error(grid):
    view = ShotView()
    view.observe(1, None, None)
    view.observe(2, {"room": None, "hero": None}, {"probe163": None})
    odd = [[], {}, "<table>", None, float("nan"), True]
    for frame, value in enumerate(odd, 3):
        row = {"seq": value, "t": value, "name": value, "weapon": value, "projectile": value, "volley": value,
               "owner": value, "fireIndex": value, "x": value, "y": value, "angle": value, "eliteAttrs": value}
        info = {"heroFires": [{"weapon": value}, value], "probe163": {
            "worldT": 10 + frame / 20, "lostDeath": value,
            **{name: [row, value, launch(seq=value), launch(t=value)] for name in ("launches", "deaths", "reflects")}}}
        view.observe(frame, {"room": {"name": value, "depth": 1}, "doors": None,
                             "hero": {"x": 0, "y": 0, "traits": [{"name": value, "god": value}, value]}}, info)
        assert view.rows() == []


# The bridges must hand over every observation between two decisions

def lines(frames):
    return [{"k": "obs", "f": frame, "t": frame / 20, "d": {"obs": {}, "info": {}}} for frame in frames]


def test_the_log_tail_keeps_every_observation(tmp_path):
    path = tmp_path / "log.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in lines(range(3))))
    bridge = LogTailBridge(path)
    with path.open("a") as log:
        log.writelines(json.dumps(row) + "\n" for row in lines(range(3, 30)))
    assert bridge.latest_obs.frame == 29
    # It starts by skipping what may be half a line.
    assert [message.frame for message in bridge.recent_observations()] == list(range(1, 30))


def test_the_game_bridge_keeps_every_observation():
    bridge = GameBridge()
    bridge.proc = SimpleNamespace(stdout=[PREFIX + json.dumps(row) + "\n" for row in lines(range(30))])
    bridge._read()
    assert [message.frame for message in bridge.recent_observations()] == list(range(30))


# Through the env (gate 6)

class Bridge:
    def __init__(self):
        self.sent = []

    @property
    def latest_obs(self):
        return self.sent[-1]

    def policy_obs(self):
        return self.latest_obs.data["obs"]

    def recent_observations(self):
        return tuple(self.sent)

    def publish(self, frame, launches=(), deaths=(), **hero):
        t = round(10 + 0.05 * frame, 3)
        obs = {"room": {"name": ROOM, "depth": 3, "combat": True}, "enemies": [],
               "hero": {"x": 0, "y": 0, "hp": 50, "maxHp": 50, "angle": 0, "traits": [], **hero}}
        info = {"probe163": {"worldT": t, "launches": list(launches), "deaths": list(deaths)}}
        self.sent.append(BridgeMessage("obs", frame, {"obs": obs, "info": info}, t))


def play(frames, launches=(), deaths=()):
    """Every raw_obs and vector of a scripted fight with two frames a decision."""
    bridge, controller = Bridge(), FakeController()

    def publish(frame):
        now = 10 + 0.05 * frame
        def sent(rows):
            return [row for row in rows if -1e-9 <= now - row["t"] < 0.04]
        bridge.publish(frame, sent(launches), sent(deaths))

    publish(0)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(navigate=False))
    controller.on_apply = lambda: (publish(bridge.sent[-1].frame + 1), publish(bridge.sent[-1].frame + 1))
    real = env._await_snapshot

    def await_snapshot(predicate, deadline, **kwargs):
        while (found := real(lambda _: True, deadline, **kwargs)) is not None and not predicate(found):
            publish(bridge.sent[-1].frame + 1)
        return found

    env._await_snapshot = await_snapshot
    vector, info = env.reset()
    out = [(bridge.sent[-1].frame, info["raw_obs"], vector)]
    while bridge.sent[-1].frame < frames:
        vector, _, _, _, info = env.step([0, 0, 0])
        out.append((bridge.sent[-1].frame, info["raw_obs"], vector))
    return out


def test_gate_6_the_policy_sees_no_launch_field(grid):
    # Unusual values, so that any of them in the policy's input is a leak.
    fired = launch(t=10.05, x=-543.21, y=12.34, volley=987654, owner=876543, seq=765432, ownerName="SecretWitch")
    steps = play(20, [fired])
    assert any("shots" in obs for _, obs, _ in steps)
    for _, obs, _ in steps:
        text = json.dumps(obs)
        for hidden in ("probe163", "launch", "volley", "owner", "weapon", "SecretWitch", WITCH,
                       "543.21", "12.34", "987654", "876543", "765432", "10.05"):
            assert hidden not in text
        assert set(obs) <= {"room", "enemies", "hero", "shots", "elapsed_frames"}
        assert all(set(row) == {"kind", "x", "y", "direction", "age"} for row in obs.get("shots", ()))


def test_gate_6_before_the_first_row_the_input_is_as_without_the_shot(grid):
    without = play(20)
    seen = play(20, [launch(t=10.05)])
    first = next(index for index, (_, obs, _) in enumerate(seen) if "shots" in obs)
    assert first > 0
    for (_, plain, vector), (_, shown, other) in zip(without, seen):
        assert (vector == other).all()  # the learnt policy's input never has them
        shown = {key: value for key, value in shown.items() if key != "shots"}
        assert plain == shown


def test_shots_from_before_an_interruption_are_forgotten(grid, monkeypatch):
    """The mod's clock may have stood still while they crept on (handoff 431)."""
    fired = launch(t=10.05)
    shown = [frame for frame, obs, _ in play(20, [fired]) if "shots" in obs]
    pause = shown[1]
    monkeypatch.setattr(Bridge, "still_frames", lambda self, after, until: int(after < pause <= until), raising=False)
    assert [frame for frame, obs, _ in play(20, [fired]) if "shots" in obs] == [frame for frame in shown if frame < pause]


def test_rows_from_the_bridge_itself_are_dropped():
    message = BridgeMessage("obs", 1, {"obs": {}, "info": {}}, 0.0)
    view = combat._policy_view(combat._Snapshot(1, {"shots": [{"owner": 1}]}, message))
    assert "shots" not in view


def test_a_death_between_two_decisions_counts(grid):
    fired = launch(t=10.05)
    alive = {frame: "shots" in obs for frame, obs, _ in play(20, [fired])}
    decisions = sorted(alive)
    missed = next(frame for frame in range(8, 16) if frame not in alive)
    dead = {frame: "shots" in obs for frame, obs, _ in play(20, [fired], [death(round(10 + 0.05 * missed, 3))])}
    after = next(frame for frame in decisions if frame > missed)
    assert alive[after] and not dead[after]


# The dodge

def fight(shots=None, **fields):
    obs = {"room": {"name": ROOM, "depth": 3, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0, "hp": 50},
           "enemies": [{"id": 1, "name": "LightRanged", "x": 1500, "y": 0, "angle": 180, "hpFrac": 1, "los": True}],
           "elapsed_frames": 2, **fields}
    return obs if shots is None else {**obs, "shots": shots}


def bolt(x, y, direction, age=0.0):
    return {"kind": "bolt", "x": x, "y": y, "direction": direction, "age": age}


@pytest.fixture
def unmapped(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def act(*scenes):
    policy = HeuristicPolicy(infer_stalls=False)
    for scene in scenes:
        action = [int(value) for value in policy.act(scene)]
    return action, policy


@pytest.mark.parametrize("shot", [bolt(-200, 0, 0), bolt(200, 0, 180), bolt(0, -200, 270), bolt(-150, 150, 40)])
def test_he_steps_out_of_the_lane_of_a_bolt(unmapped, shot):
    (move, button, _), policy = act(fight(), fight([shot]))
    assert move and policy.reflex_movement
    zone, = policy._shot_zones
    dx, dy = combat_step(move, 54)
    assert zone.clearance((dx, dy), (dx, dy)) > zone.clearance((0, 0), (0, 0))


def combat_step(move, length):
    angle = (move - 1) * math.pi / 4
    return length * math.cos(angle), -length * math.sin(angle)


def test_he_dashes_only_when_a_walk_is_too_late(unmapped):
    assert act(fight(), fight([bolt(-250, 0, 0)]))[0][1] != DASH
    assert act(fight(), fight([bolt(-100, 0, 0)]))[0][1] == DASH
    # In time by itself, but not with the decision it takes to see the result.
    assert act(fight(), fight([bolt(-175, 0, 0)]))[0][1] == DASH


def test_a_dash_along_the_lane_is_no_escape(unmapped):
    (move, button, _), _ = act(fight(), fight([bolt(175, 0, 180)]))
    assert button == DASH and move != 5  # 5 is straight away from it


# Its wind-up is left to the reflex; a Thug's has a lane (handoff 243).
BRUTE = {"id": 9, "name": "DisembodiedHand", "x": -169, "y": 32, "angle": 0, "hpFrac": 1, "los": True}
CHARGE = {"windup": {"kind": "pose", "name": "EnemyWringerAttack_Start", "ago": 0.04}}


@pytest.mark.parametrize("room", ["A_Combat08B", "B_Combat07"])
@pytest.mark.parametrize("shot", [bolt(-150, 25, 180), bolt(150, 0, 0), bolt(-50, 0, 180), bolt(-250, 500, 0),
                                  bolt(200, 400, 0), bolt(9000, 0, 0)])
def test_a_shot_that_cannot_touch_him_leaves_a_melee_dodge_alone(unmapped, shot, room):
    scene = {**fight(enemies=[{**BRUTE, **CHARGE}]), "room": {"name": room, "depth": 3, "combat": True}}
    before = {**scene, "enemies": [BRUTE]}
    plain, _ = act(before, scene)
    action, policy = act(before, {**scene, "shots": [shot]})
    assert plain[1] == DASH and action == plain
    assert not policy._in_shot_lane


@pytest.mark.parametrize("room", ["A_Combat08B", "B_Combat07"])
@pytest.mark.parametrize("shot", [bolt(-150, 25, 180), bolt(150, 0, 0), bolt(-50, 0, 180), bolt(-250, 500, 0),
                                  bolt(200, 400, 0), bolt(9000, 0, 0)])
def test_a_shot_that_cannot_touch_him_leaves_the_way_off_a_lunge_alone(unmapped, shot, room):
    thug = {**BRUTE, "name": "HeavyMeleeElite"}
    scene = {**fight(enemies=[{**thug, "windup": {**CHARGE["windup"], "name": "EnemyWretchThugAttackCharge"}}]),
             "room": {"name": room, "depth": 3, "combat": True}}
    before = {**scene, "enemies": [thug]}
    plain, _ = act(before, scene)
    assert plain[0] and act(before, {**scene, "shots": [shot]})[0] == plain


@pytest.mark.parametrize("side, way", [(110, 3), (-110, 7)])
@pytest.mark.parametrize("ago", [0.05, 0.2])
def test_he_leaves_a_thugs_line_on_the_side_that_no_shot_crosses(unmapped, side, way, ago):
    # Without a shot he goes down here at 170 and up at 250 (243, late review).
    for gap in (170, 250):
        thug = {**BRUTE, "name": "HeavyMelee", "x": -gap, "y": 0}
        scene = fight([bolt(-300, side, 0)], enemies=[
            {**thug, "windup": {**CHARGE["windup"], "name": "EnemyWretchThugAttackCharge", "ago": ago}}])
        assert act(fight(enemies=[thug]), scene)[0][:2] == [way, IDLE]


def test_a_melee_dodge_does_not_land_in_a_lane(unmapped):
    scene = fight(enemies=[{**BRUTE, **CHARGE}])
    before = {**scene, "enemies": [BRUTE]}
    (move, _, _), _ = act(before, scene)
    x, y = combat_step(move, 300)
    shot = bolt(25 * round((x - 200) / 25), 25 * round(y / 25), 0)  # flies through where he would land
    action, policy = act(before, {**scene, "shots": [shot]})
    assert not policy._in_shot_lane and policy._shot_zones
    assert action[:2] != [move, DASH]
    assert not policy._enters_shot((0, 0), *action[:2])


def test_only_shots_that_matter_reach_the_dodge(unmapped, monkeypatch):
    """A lane beside him that neither the action nor its replacement enters."""
    received = []
    real = HeuristicPolicy._evade_ranged

    def evade(self, threats, *args, **kwargs):
        received.append(len(threats))
        return real(self, threats, *args, **kwargs)

    monkeypatch.setattr(HeuristicPolicy, "_evade_ranged", evade)
    beside = bolt(-100, 200, 0)
    policy = act(fight(), fight([beside]))[1]
    assert policy._shot_zones and not policy._in_shot_lane
    assert received and not any(received)
    act(fight(), fight([bolt(-200, 0, 0)]))
    assert received[-1] == 1


def test_a_replacement_that_enters_a_lane_is_planned_again(unmapped, monkeypatch):
    """The first plan does not know the shot: its result is checked as well."""
    received = []

    def evade(self, threats, *args, **kwargs):
        received.append(len(threats))
        return (3, IDLE, 0) if len(threats) == 1 else (7, IDLE, 0)  # up, into the lane, or down

    monkeypatch.setattr(HeuristicPolicy, "_evade_ranged", evade)
    monkeypatch.setattr(HeuristicPolicy, "_stadium_threats", lambda *_: (
        [_RangedZone((0, 5000), 10)], False, None))
    action, policy = act(fight([bolt(-100, -130, 0)]))
    assert not policy._in_shot_lane and policy._enters_shot((0, 0), 3)
    assert received[:2] == [1, 2] and action[0] == 7


def test_an_emergency_keeps_its_own_escape_over_one_into_a_lane(unmapped, monkeypatch):
    """The first plan enters the lane and the second finds nothing better."""
    monkeypatch.setattr(HeuristicPolicy, "_evade_ranged",
                        lambda self, threats, *_, **__: (3, IDLE, 0) if len(threats) == 1 else None)
    monkeypatch.setattr(HeuristicPolicy, "_stadium_threats", lambda *_: (
        [_RangedZone((0, 5000), 10)], False, None))
    monkeypatch.setattr(HeuristicPolicy, "_elysium_close_escape", lambda self, *args: (
        args[-1]((7, IDLE, 0), emergency=True) or (7, IDLE, 0)))
    action, policy = act(fight([bolt(-100, -130, 0)]))
    assert policy._enters_shot((0, 0), 3) and not policy._enters_shot((0, 0), 7)
    assert action[0] == 7


def test_the_second_plan_knows_the_rage_spokes(unmapped, monkeypatch):
    received, spokes = [], _RangedZone((0, 5000), 10)

    def evade(self, threats, *args, rage_spokes=None, **kwargs):
        received.append(rage_spokes)
        return (3, IDLE, 0) if len(received) == 1 else (7, IDLE, 0)

    monkeypatch.setattr(HeuristicPolicy, "_evade_ranged", evade)

    def rage(self, *_):
        self._alecto_rage_until, self._alecto_rage_spokes = math.inf, spokes
        return [spokes], False

    monkeypatch.setattr(HeuristicPolicy, "_alecto_threats", rage)
    act(fight([bolt(-100, -130, 0)]))
    assert received[:2] == [spokes, spokes]


def test_only_lanes_in_reach_are_kept_and_a_passed_bolt_is_none(unmapped):
    policy = act(fight())[1]

    def zones(shot):
        return policy._shot_threats({"shots": [shot]}, (0, 0))[:2]

    assert zones(bolt(-100, 200, 0))[0] and not zones(bolt(-100, 200, 0))[1]
    assert zones(bolt(-100, 700, 0)) == ([], False)
    assert zones(bolt(-25, 0, 180))[1]  # the rounding may hide that it still touches him
    assert not zones(bolt(-50, 0, 180))[1]


def test_the_way_out_of_a_pool_does_not_cross_a_lane(unmapped):
    def leave(shots):
        policy = HeuristicPolicy(infer_stalls=False)
        scene = {**fight(), "room": {"name": "B_Combat07", "depth": 3, "combat": True},
                 "magmaLandings": [{"x": 0, "y": 60, "age": 0}]}
        policy.act(scene)
        policy._magma_crossing = 7
        return [int(value) for value in policy.act({**scene, "shots": shots})], policy

    (move, button, _), policy = leave([])
    assert move and policy._leaving_lava
    # Lanes on every side of him, none over him: he waits for them to pass.
    shots = [bolt(-150, -100, 0), bolt(-150, 100, 0), bolt(-125, 150, 90), bolt(125, 150, 90)]
    (move, button, _), policy = leave(shots)
    assert policy._shot_zones and not policy._in_shot_lane
    assert (move, button) == (0, IDLE)


def test_he_leaves_a_pool_although_he_stands_in_two_lanes(unmapped):
    policy = HeuristicPolicy(infer_stalls=False)
    scene = {**fight(), "room": {"name": "B_Combat07", "depth": 3, "combat": True},
             "magmaLandings": [{"x": 0, "y": 60, "age": 0}]}
    policy.act(scene)
    policy._magma_crossing = 7
    move = int(policy.act({**scene, "shots": [bolt(-150, -75, 0), bolt(-150, 75, 0)]})[0])
    assert policy._in_shot_lane and policy._leaving_lava and move


def half_width(angle):
    """The hero's 48 by 24 octagon across a shot, from PlayerUnits.sjson."""
    nx, ny = abs(math.sin(angle)), abs(math.cos(angle))
    return max(16 * nx + 24 * ny, 48 * nx + 8 * ny)


def rounded(x, y, degrees):
    return bolt(25 * round(x / 25), 25 * round(y / 25), 10 * round(degrees / 10) % 360)


def test_the_lane_covers_every_shot_about_to_hit(unmapped):
    """Whatever the rounding hides, for hits within the look-ahead."""
    rng = random.Random(168)
    policy = act(fight())[1]
    for _ in range(3000):
        degrees, along = rng.uniform(0, 360), rng.uniform(75, 285)
        angle = math.radians(degrees)
        across = rng.uniform(-1, 1) * (24 + half_width(angle))
        x = -along * math.cos(angle) + across * math.sin(angle)
        y = along * math.sin(angle) + across * math.cos(angle)
        _, inside, _ = policy._shot_threats({"shots": [rounded(x, y, degrees)]}, (0, 0))
        assert inside, (degrees, along, across)


def test_the_lane_reaches_half_a_second_ahead(unmapped):
    policy = act(fight())[1]
    assert policy._shot_threats({"shots": [bolt(-325, 0, 0)]}, (0, 0))[1]
    assert not policy._shot_threats({"shots": [bolt(-375, 0, 0)]}, (0, 0))[1]


@pytest.mark.parametrize("speed", [450, 570])
def test_he_is_not_hit_closed_loop(unmapped, speed):
    """A bolt aimed at him from every side, steep ones included, against a hero
    who moves as he decides. A plain model of play, not evidence about it."""
    for degrees in range(0, 360, 15):
        for miss in (-30, 0, 30):
            angle = math.radians(degrees + 3)
            dx, dy = math.cos(angle), -math.sin(angle)
            shot = [-500 * dx - miss * dy, -500 * dy + miss * dx]
            hero, policy = [0.0, 0.0], HeuristicPolicy(infer_stalls=False)
            safe, velocity = 0, (0, 0)
            for tick in range(100):  # 60 a second, a decision every 6
                if tick % 6 == 0:
                    scene = fight([rounded(*shot, degrees + 3)] if tick >= 6 else None)
                    scene["hero"].update(x=hero[0], y=hero[1])
                    scene["enemies"][0].update(x=hero[0] + 1500, y=hero[1])
                    move, button, _ = (int(value) for value in policy.act(scene))
                    if safe <= 0:
                        velocity = combat_step(move, 9) if move else (0, 0)
                        if button == DASH and move:
                            safe, velocity = 15, combat_step(move, 20)
                hero = [hero[0] + velocity[0], hero[1] + velocity[1]]
                safe -= 1
                shot = [shot[0] + dx * speed / 60, shot[1] + dy * speed / 60]
                gap = hero[0] - shot[0], hero[1] - shot[1]
                along, across = gap[0] * dx + gap[1] * dy, abs(gap[0] * dy - gap[1] * dx)
                hit = abs(along) < 24 and across < 24 + half_width(angle)
                assert not hit or safe > 0, (degrees, miss, tick, hero)


def test_a_shot_on_its_way_pauses_the_stuck_clock(unmapped):
    policy = act(fight(), fight([bolt(-200, 0, 0)]))[1]
    assert policy._drawn_stuck_threat(fight(), (0, 0))
    assert not act(fight(), fight())[1]._drawn_stuck_threat(fight(), (0, 0))


@pytest.mark.parametrize("shots", [["x"], [None, 3], [{"kind": "bolt", "x": -200, "y": 0}], {"a": 1}, 5,
                                   [bolt(-200, 0, None)], [bolt(-200, 0, "0")], [bolt(-200, 0, float("nan"))],
                                   [bolt("a", 0, 0)], [{**bolt(-200, 0, 0), "kind": []}]])
def test_malformed_rows_are_ignored(unmapped, shots):
    assert act(fight(), fight(shots))[0] == act(fight(), fight())[0]


@pytest.mark.parametrize("shots", [None, [], [bolt(-600, 0, 0)], [bolt(-200, 0, 180)], [bolt(0, 700, 0)],
                                   [{**bolt(-200, 0, 0), "kind": "other"}]])
def test_no_change_without_a_bolt_on_its_way_to_him(unmapped, shots):
    plain, _ = act(fight(), fight())
    action, _ = act(fight(), fight(shots))
    assert action == plain


def test_the_replay_scores_warnings(grid, tmp_path):
    hit = 10 + (500 - 55 - 45) / 570
    rows = []
    for frame in range(40):
        t = 10 + 0.05 * frame
        sent = [row for row in (launch(), {**death(hit), "onHero": True}) if 0 <= t - row["t"] < 0.14]
        rows.append({"t": t, "k": "obs", "f": frame, "d": {
            "obs": {"room": {"name": ROOM, "depth": 3}, "hero": {"x": 0, "y": 0, "traits": []}},
            "info": {"heroDamage": [{"id": 5, "t": hit, "weapon": WITCH}] if t >= hit else [],
                     "probe163": {"worldT": t, "launches": [row for row in sent if "ownerName" in row],
                                  "deaths": [row for row in sent if "onHero" in row]}}}})
    log = tmp_path / "log.jsonl"
    log.write_text("\n".join(map(json.dumps, rows)))
    replay = Replay(str(log)).run()
    assert replay.count["hits"] == replay.count["hits with a row 0.3 s before"] == 1
    assert replay.count["rows"] == 13 and replay.drops["death"] == 1 and not replay.count["rows after the shot's death"]


# The Witches' Circle (handoff 191): the pellets of a volley leave one at a time.
CONE, RADIAL = "SpreadShotMinibossCone", "SpreadShotMinibossRadial"


class CircleGame(Game):
    def __init__(self, *launches, **fields):
        super().__init__(*launches, **fields)
        self.view = ShotView(weapons=CIRCLE)


def circle(weapon, **fields):
    return {**launch(weapon=weapon), "projectile": SPREADER, **fields}


def pellet_death(shot, index, t):
    return {"seq": 100 + index, "t": t, "name": SPREADER, "weapon": shot["weapon"], "volley": shot["volley"],
            "owner": shot["owner"], "fireIndex": index}


def test_the_circle_models_are_the_ones_the_probe_report_scored():
    assert set(CIRCLE) == {CONE, RADIAL} and not CIRCLE.keys() & WEAPONS.keys()  # off in play
    for name, weapon in CIRCLE.items():
        spec = report.WEAPONS[name]
        assert (weapon.barrel, weapon.speed, weapon.range, weapon.fuse, weapon.interval) == (
            spec["barrel"], spec["speed"], spec["range"], spec["fuse"], spec["interval"])
        assert list(weapon.fan) == report.fan_offsets(spec["pellets"], spec["fan"], spec["order"])
        fired = circle(name, angle=130.0)
        view = ShotView(weapons=CIRCLE)
        view._take_launches([fired], ROOM, 10.0)
        for shot in view.shots:
            t = shot.leaves + 0.7
            x, y, alive, angle = report.fly(spec, fired, shot.index, t, [], order=spec["order"])
            assert alive and shot.at(t) == pytest.approx((x, y), abs=0.01) and shot.angle == angle


@pytest.mark.parametrize("weapon", [CONE, RADIAL])
def test_a_pellet_gives_no_sign_before_it_leaves_and_the_delay(grid, weapon):
    rows = CircleGame(circle(weapon, x=0, y=0)).until(11.5)
    for t, seen in rows.items():
        left = sum(10 + index * 0.075 + 0.1 <= t + 1e-6 for index in range(len(CIRCLE[weapon].fan)))
        assert len(seen) <= left
    seen = {row["direction"] for now in rows.values() for row in now}
    assert seen == {offset % 360 for offset in CIRCLE[weapon].fan}


def test_a_pellet_stopped_before_it_left_never_has_a_row(grid):
    shot = circle(CONE, x=0, y=0)
    game = CircleGame(shot)
    game.deaths = [pellet_death(shot, index, 10.1) for index in (2, 3, 4)]
    assert max(len(seen) for seen in game.until(11.5).values()) == 2


def test_a_later_pellet_flies_its_whole_range(grid):
    view = ShotView(weapons=CIRCLE)
    view._take_launches([circle(RADIAL)], ROOM, 10.0)
    last = view.shots[-1]
    assert last.leaves == pytest.approx(10 + 17 * 0.075)
    assert last.at(last.leaves) == last.muzzle == last.at(10.0)
    # Towards 0 degrees, from the left edge of the box: 3.2 s after it left it has 160 to go.
    rows = CircleGame(circle(RADIAL, x=-790, y=0, angle=160)).until(14.5)[14.5]
    assert [row["x"] for row in rows if row["direction"] == 0] == [650]


def test_nothing_is_shown_while_more_deaths_may_be_waiting(grid):
    shot = circle(CONE, x=0, y=0)
    game = CircleGame(shot)
    assert game.until(10.8)[10.8]
    others = [pellet_death({**shot, "volley": 99}, index, game.t + 0.05) for index in range(DEATH_ROWS)]
    game.deaths = others[1:]
    assert game.step()
    game.deaths = others
    assert game.step() == []
    game.deaths = []
    assert game.step()


def test_the_limit_on_deaths_is_the_bridges():
    source = (Path(__file__).parents[1] / "mod/AgentBridge.lua").read_text(encoding="utf-8")
    assert f"SNAP_CAP = 6.0, 256, 3, {DEATH_ROWS}\n" in source
