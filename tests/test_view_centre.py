"""The cue box lies where the camera is, not where the hero is (handoff 166)."""
import copy
from types import SimpleNamespace

import pytest

from agent.env import combat
from agent.env.camera_view import EDGE_MARGIN, CueView, clamp_centre, enemy_view, half_extents, rendered_view
from agent.env.lightning import cue_box, in_box, landing_box, visible_lightning
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.elysium_splitter import SplitterThreat
from agent.policy.petrify_shots import ROOM as PETRIFY_ROOM, PetrifyShots

# Asphodel's usual two corners at zoom 0.88: half a view is 1090.5 by 613.5.
HALF = 1090.5, 613.5
CORNERS = [(-2000, -1500), (2000, 1500)]
REGION = 2000 - HALF[0], 1500 - HALF[1]  # 909.5, 886.5
DIAMOND = [(0, -1000), (1000, 0), (0, 1000), (-1000, 0)]


@pytest.fixture(autouse=True)
def no_terrain(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def camera(points=CORNERS, soft=0, zoom=0.88, **fields):
    ids = list(range(100, 100 + len(points)))
    return {"heroId": 1, "zoom": zoom, "width": 1920, "height": 1080, "time": 50.0, "position": "pan",
            "pan": {"command": "PanCamera", "Id": 1, "Duration": 2, "time": 10.0},
            "clamp": {"command": "SetCameraClamp", "Ids": ids, "SoftClamp": soft, "time": 9.0,
                      "points": [{"id": i, "x": x, "y": y} for i, (x, y) in zip(ids, points)]},
            "targets": [{"id": 1, "x": 0, "y": 0}], **fields}


def centre(hero, cam):
    view = rendered_view(cam, {"x": hero[0], "y": hero[1]})
    return view and (view["x"], view["y"])


@pytest.mark.parametrize("soft,hero,expected", [
    (0, (300, -200), (300, -200)),                              # inside: the hero
    (0, (1900, 0), (REGION[0], 0)),                             # hard stop
    (0, (-1900, 1400), (-REGION[0], REGION[1])),
    (0.75, (1900, 0), (1900 + 0.75 * (REGION[0] - 1900), 0)),   # a quarter of the way beyond
    (0.001, (1900, 0), (1900 - 0.001 * (1900 - REGION[0]), 0)),
])
def test_rectangle(soft, hero, expected):
    assert centre(hero, camera(soft=soft)) == pytest.approx(expected, abs=0.06)


@pytest.mark.parametrize("soft,hero,expected", [
    (0, (400, 400), (400, 400)), (0, (800, 800), (500, 500)), (0.75, (800, 800), (575, 575)),
    (0, (0, 1300), (0, 1000)), (0.75, (-1400, 0), (-1100, 0)),
])
def test_polygon(soft, hero, expected):
    assert centre(hero, camera(DIAMOND, soft)) == pytest.approx(expected, abs=0.06)
    # Listed order matters, its direction and start do not.
    assert centre(hero, camera(DIAMOND[::-1], soft)) == pytest.approx(expected, abs=0.06)


def test_a_concave_polygon_keeps_its_notch():
    notch = [(0, 0), (1000, 0), (1000, 1000), (500, 200), (0, 1000)]
    assert clamp_centre((500, 100), notch, 0, HALF) == (500, 100)
    x, y = clamp_centre((500, 600), notch, 0, HALF)
    assert abs(x - 500) > 100 and y < 600


def test_degenerate_regions():
    # Narrower than the picture: the engine's own order of bounds, the far side.
    assert clamp_centre((0, 0), [(-500, -2000), (500, 2000)], 0, HALF) == (500 - HALF[0], 0)
    assert clamp_centre((70, 80), [(0, 0), (0, 900)], 0, HALF) == (70, 80)


@pytest.mark.parametrize("points,soft", [(CORNERS, 0), (CORNERS, 0.75), (DIAMOND, 0), (DIAMOND, 0.75)])
def test_mirrored_rooms_mirror_the_view(points, soft):
    mirrored = [(-x, y) for x, y in points]
    for hero in ((1900, 300), (700, -1300), (100, 50)):
        x, y = centre(hero, camera(points, soft))
        assert centre((-hero[0], hero[1]), camera(mirrored, soft)) == pytest.approx((-x, y), abs=0.11)


@pytest.mark.parametrize("change", [
    {"zoom": None}, {"zoom": 0}, {"position": "UnlockCamera"}, {"position": None}, {"width": None},
    {"time": 11.9},                                                      # still panning
    {"pan": {"Id": 7, "Duration": 0, "time": 10.0}},                     # panned to something else
    {"pan": {"Ids": [1, 7], "Duration": 0, "time": 10.0}},
    {"pan": {"Id": 1, "Duration": 0, "OffsetY": 200, "time": 10.0}},
    {"clamp": None}, {"clamp": {"command": "ClearCameraClamp", "time": 9.0}},
])
def test_no_view_is_made_up(change):
    assert rendered_view(camera() | change, {"x": 0, "y": 0}) is None


def test_missing_camera_hero_or_marker():
    assert rendered_view(None, {"x": 0, "y": 0}) is None
    assert rendered_view(camera(), {}) is None
    lost = camera()
    del lost["clamp"]["points"][0]
    assert rendered_view(lost, {"x": 0, "y": 0}) is None


def test_a_lock_on_another_unit_centres_there():
    boss = camera(position="lock", lock={"Id": 7, "Duration": 1.25, "time": 10.0},
                  targets=[{"id": 7, "x": 600, "y": 100}])
    assert centre((-300, 0), boss) == (600, 100)


def test_only_centre_and_half_size():
    view = rendered_view(camera(), {"x": 1900, "y": 0})
    assert view == {"x": 909.5, "y": 0, "halfWidth": 1090.5, "halfHeight": 613.5}


# -- the box -------------------------------------------------------------------

def view_at(x, y=0, wide=HALF[0], high=HALF[1]):
    return {"x": x, "y": y, "halfWidth": wide, "halfHeight": high}


def test_the_box_follows_the_picture_and_shrinks_with_zoom():
    hero = {"x": 1900, "y": 0}
    assert cue_box(hero, view_at(900)) == pytest.approx((-8.75, 1890.5, -450, 613.5 * 860 / 1080))
    assert cue_box(hero, view_at(900, wide=872.5, high=490.5)) == pytest.approx((900 - 872.5 * 5 / 6, 1672.5, -375.5, 490.5 * 860 / 1080))
    left, right, top, bottom = landing_box(cue_box(hero, view_at(900)))
    assert (left, right, top, bottom) == pytest.approx((291.25, 1590.5, -300, 613.5 * 860 / 1080 - 150), abs=1e-5)


@pytest.mark.parametrize("wide,high", [(872.5, 490.5), (960, 540), (1010.5, 568), (1066.5, 600), (1280, 720)])
def test_the_box_keeps_its_margin_to_each_side_of_the_picture(wide, high):
    left, right, top, bottom = cue_box({"x": 0, "y": 0}, view_at(0, wide=wide, high=high))
    across, up = min(910, wide - 100), min(450, high - 115)
    assert across <= right <= wide - 100
    assert (left + wide) * 1920 / (2 * wide) == pytest.approx(160)  # clear of the boon icons at any zoom
    assert top == -up  # the top never widens
    assert (high - bottom) * 1080 / (2 * high) == pytest.approx(110)  # above the health bar at any zoom


def test_a_callers_own_limit_holds_on_every_side():
    assert cue_box({"x": 0, "y": 0}, view_at(0, wide=1280, high=720), half=(810, 350)) == (-810, 810, -350, 350)


@pytest.mark.parametrize("bad", [None, {}, [], view_at(None), view_at(float("nan")), view_at(True), view_at(0, wide=0)])
def test_without_a_view_the_stricter_of_two_boxes(bad):
    hero = {"x": 1000, "y": 0}
    assert cue_box(hero, bad) == (90, 1910, -450, 450)
    assert cue_box(hero, bad, view_at(500)) == (90, 1410, -450, 450)
    empty = cue_box(hero, bad, view_at(-4000))
    assert not any(in_box(empty, (x, 0)) for x in range(-5000, 2000, 50))
    assert cue_box({}, bad, view_at(500)) is None


def scene(hero, *xs, view=None, room="B_Combat05", **cue):
    cue = cue or {"windup": {"kind": "pose", "name": "Charge", "ago": 0.2}, "firedAgo": 0.05}
    obs = {"room": {"name": room, "depth": 3, "combat": True}, "hero": {"x": hero, "y": 0, "angle": 0},
           "enemies": [{"id": i, "name": "LightRanged", "x": x, "y": 0, "hpFrac": 1, **cue} for i, x in enumerate(xs)]}
    return obs | ({"view": view} if view else {})


def cued(obs):
    return [row["x"] for row in obs["enemies"] if "windup" in row]


def test_cues_visible_in_only_one_of_the_two_views():
    # He is 1000 units right of the picture's centre. 1950 is close to him but
    # off the picture, 60 is far from him but on it.
    xs = 1950, 60, 1700
    assert cued(CueView().apply(scene(1900, *xs), 0.1)) == [1950, 1700]
    assert cued(CueView().apply(scene(1900, *xs, view=view_at(900)), 0.1)) == [60, 1700]


def test_a_lost_view_keeps_the_last_one_of_the_visit():
    cues = CueView()
    cues.apply(scene(1900, 1700, view=view_at(900)), 0.1)
    assert cued(cues.apply(scene(1900, 1950, 60, 1700), 0.1)) == [1700]
    assert cued(cues.apply(scene(1900, 1950, 60, 1700, room="B_Combat06"), 0.1)) == [1950, 1700]


def test_the_same_room_at_another_depth_is_a_new_visit():
    cues = CueView()
    cues.apply(scene(1900, 1700, view=view_at(900)), 0.1)
    again = scene(1900, 1950, 60, 1700)
    again["room"]["depth"] = (again["room"].get("depth") or 0) + 5
    assert cued(cues.apply(again, 0.1)) == [1950, 1700]


def test_a_malformed_camera_record_gives_no_view():
    hero = {"x": 0, "y": 0}
    broken = camera()
    broken["clamp"]["points"][0] = {"id": 100}
    assert rendered_view(broken, hero) is None
    empty = camera()
    empty["pan"]["Ids"] = []
    assert rendered_view(empty, hero) is None
    silent = camera()
    silent["clamp"]["SoftClamp"] = None  # the bridge reads nil as 0
    assert rendered_view(silent, hero) == rendered_view(camera(soft=0), hero)


def test_beams_use_the_view():
    beams = [{"id": 1, "est": True, "x": 1950, "y": 0, "estBearing": 180, "firedAt": 0.1},
             {"id": 2, "est": True, "x": 60, "y": 0, "estBearing": 0, "firedAt": 0.1}]
    kept = CueView().apply(scene(1900, view=view_at(900)) | {"beams": beams}, 0.1)["beams"]
    assert [beam["id"] for beam in kept] == [2]


def test_lightning_uses_the_view_and_the_one_before():
    rows = [{"kind": "HarpyLightning", "x": x, "y": 0, "age": 0.4} for x in (1950, 60, 1700)]
    hero = {"x": 1900, "y": 0}
    assert [row["x"] for row in visible_lightning(rows, hero, view_at(900))] == [60, 1700]
    assert [row["x"] for row in visible_lightning(rows, hero, None, view_at(900))] == [1700]

    def snap(frame, room="A_Boss01", **fields):
        obs = {"room": {"name": room, "depth": 3}, "hero": hero, **fields}
        return combat._Snapshot(frame, obs, SimpleNamespace(frame=frame, t=frame,
                                                            data={"info": {"groundWarnings": rows}}))

    def seen(*snaps):
        return [row["x"] for row in combat._policy_view(*snaps).get("groundWarnings", ())]

    before = snap(1, view=view_at(900))
    assert seen(snap(2, view=view_at(900)), before) == [60, 1700]
    assert seen(snap(2), before) == [1700]
    assert seen(snap(2, room="A_Boss02"), before) == [1950, 1700]


def test_a_long_camera_move_keeps_the_last_picture_for_lightning():
    hero = {"x": 1900, "y": 0}
    rows = [{"kind": "HarpyLightning", "x": x, "y": 0, "age": 0.4} for x in (1950, 60, 1700)]
    env = combat.HadesCombatEnv.__new__(combat.HadesCombatEnv)
    env._check_observations, env._last_seen = None, None

    def seen(frame, room="A_Boss01", depth=3, **fields):
        obs = {"room": {"name": room, "depth": depth}, "hero": hero, **fields}
        message = SimpleNamespace(frame=frame, t=frame, data={"obs": obs, "info": {"groundWarnings": rows}})
        env.bridge = SimpleNamespace(latest_obs=message, policy_obs=lambda: obs)
        before = env._last_seen
        view = combat._policy_view(env._latest_snapshot(), before)
        return [row["x"] for row in view.get("groundWarnings", ())]

    assert seen(1, view=view_at(900)) == [60, 1700]
    assert [seen(frame) for frame in range(2, 6)] == [[1700]] * 4
    assert seen(6, view={"x": "bad"}) == [1700]
    assert seen(7, depth=4) == [1950, 1700]  # the same room later in the run


def test_splitter_and_petrify_gates_use_the_view():
    def charging(x, view):
        obs = {"enemies": [{"id": 1, "name": "SplitShotUnit", "x": x, "y": 0, "angle": 180,
                            "windup": {"name": "EnemyWretchCasterAttackCharge_SplitShot", "ago": 0.4}}], "view": view}
        return SplitterThreat().observe(obs, (1900, 0), 1.0, lambda point, angle, reach: reach)
    assert charging(200, view_at(900)) and not charging(200, None)
    assert charging(1800, view_at(900))
    assert charging(1900, None) and not charging(1900, view_at(900))

    def shots(x, view):
        tracker = PetrifyShots()
        for step, ago in enumerate((2.0, 0.05)):
            tracker.observe((PETRIFY_ROOM, 3), step * 0.1, (1900, 0),
                            [{"id": 1, "name": "HitAndRunUnitElite", "x": x, "y": 0, "angle": 0, "firedAgo": ago}], view)
        return tracker.shots
    assert shots(100, view_at(900)) and not shots(100, None)


def test_the_whole_row_filter_is_centred_there_too():
    wide = half_extents("B_Combat05")[0] + EDGE_MARGIN
    obs = scene(1900, 1900 - wide - 50, 900 + wide + 50)
    assert [row["x"] for row in enemy_view(obs)["enemies"]] == [900 + wide + 50]
    obs["view"] = view_at(900)
    assert [row["x"] for row in enemy_view(obs)["enemies"]] == [1900 - wide - 50]


def test_the_policy_reads_the_view_and_never_the_camera():
    seen, camera_only = HeuristicPolicy(infer_stalls=False), HeuristicPolicy(infer_stalls=False)
    obs = scene(1900, 1950, view=view_at(900))
    before = copy.deepcopy(obs)
    seen.act(obs)
    camera_only.act(scene(1900, 1950) | {"camera": camera(), "info": {"camera": camera()}})
    assert obs == before
    assert seen._cue_view.box == pytest.approx((-8.75, 1890.5, -450, 613.5 * 860 / 1080))
    assert camera_only._cue_view.box == (990, 2810, -450, 450)
