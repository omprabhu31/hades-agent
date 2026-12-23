"""Rows of enemy shots drawn on screen, and the six gates (handoffs 163, 168)."""
import json
import math

import pytest

from agent.bridge import BridgeMessage
from agent.env import CombatConfig, HadesCombatEnv, combat, shot_view
from agent.env.actions import DASH
from agent.env.shot_view import WEAPONS, ShotView
from agent.macro import planner
from agent.policy import HeuristicPolicy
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
    assert set(WEAPONS) == {WITCH, SPREADER}
    for name, weapon in WEAPONS.items():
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


@pytest.mark.parametrize("volley", [7, None])
def test_gate_4_a_deflection_ends_it(grid, volley):
    game = Game(launch())
    game.reflects = [{"seq": 1, "t": 10.32, "name": WITCH, "volley": volley}]
    rows = game.until(12)
    assert rows[10.3] and not any(seen for t, seen in rows.items() if t > 10.32)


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
    ("LightRangedWeaponElite", {}), ("FreezeShotSpread", {}), ("HydraDart", {}), ("RangedBurrowerWeapon", {}),
    ("SpreadShotMinibossRadial", {"projectile": SPREADER}), (WITCH, {"frenzy": True}), (WITCH, {"frenzy": None}),
    (SPREADER, {"frenzy": True}), (WITCH, {"projectile": "Other"}), (WITCH, {"volley": None}),
    (WITCH, {"volley": "<table>"}), (WITCH, {"room": "A_Combat02"}),
])
def test_gate_5_only_the_checked_weapons(grid, weapon, fields):
    assert not any(Game(launch(weapon=weapon, **fields)).until(12).values())


@pytest.mark.parametrize("traits", [[{"name": "FreezeTimeDashTrait"}], [{"name": "SlowProjectileTrait"}], None])
def test_gate_5_no_rows_while_a_boon_may_slow_the_shot(grid, traits):
    assert not any(Game(launch(), traits=traits).until(12).values())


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
