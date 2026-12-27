import pytest

from agent.env.camera_view import EDGE_MARGIN, half_extents, on_screen


@pytest.mark.parametrize("axis,sign", [("x", -1), ("x", 1), ("y", -1), ("y", 1)])
def test_camera_edges_with_and_without_margin(axis, sign):
    hero = {"x": 100, "y": 300}
    room = "B_Combat05"
    width, height = half_extents(room)
    extent = width if axis == "x" else height
    inside = {**hero, axis: hero[axis] + sign * (extent - 1)}
    edge = {**hero, axis: hero[axis] + sign * (extent + EDGE_MARGIN - 1)}
    outside = {**hero, axis: hero[axis] + sign * (extent + EDGE_MARGIN + 1)}
    assert on_screen(hero, room, inside, margin=0)
    assert not on_screen(hero, room, edge, margin=0)
    assert on_screen(hero, room, edge)
    assert not on_screen(hero, room, outside)


def test_camera_keeps_units_without_a_complete_location():
    assert on_screen({}, "B_Combat05", {"x": 3000, "y": 200})
    assert on_screen({"x": 100, "y": 300}, "B_Combat05", {"x": float("nan"), "y": 200})
    assert on_screen({"x": 100, "y": 300}, "B_Combat05", {"x": True, "y": 200})


def test_off_screen_is_wider_than_what_a_cue_needs():
    from agent.env.camera_view import CueView

    view = CueView()
    rows = [{"id": ident, "name": "X", "x": x, "y": y} for ident, x, y in
            ((1, 0, 0), (2, 1010, 0), (3, 1100, 0), (4, 1300, 0), (5, 0, -640), (6, 0, 720), (7, 0, 820), (8, 0, -800))]
    obs = {"room": {"name": "C_Combat09", "depth": 31}, "hero": {"x": 0, "y": 0}, "enemies": rows}
    view.apply({**obs, "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})
    assert [view.off_screen(ident) for ident in range(1, 10)] == [
        False, False, False, True, False, False, True, True, False]
    assert view.lost_sight(3)  # its cues can't be read, but a part of it may be in the picture
    view.apply(obs)  # the camera moves: the last picture and one round the hero, here the same
    assert [ident for ident in range(1, 9) if view.off_screen(ident)] == [4, 7, 8]
    view.apply({**obs, "hero": {"x": 900, "y": 0}})
    assert [ident for ident in range(1, 9) if view.off_screen(ident)] == [7, 8]
    fresh = CueView()
    fresh.apply(obs)
    assert not any(fresh.off_screen(ident) for ident in range(1, 9))  # nothing is known without a picture


def test_what_lies_on_the_ground_shows_well_inside_every_picture():
    from agent.env.camera_view import CueView

    view = CueView()
    obs = {"room": {"name": "D_Boss01", "depth": 56}, "hero": {"x": 0, "y": 0}, "enemies": []}
    assert not view.drawn((0, 0))  # nothing is known without a picture
    view.apply({**obs, "view": {"x": 0, "y": 0, "halfWidth": 1280, "halfHeight": 720}})
    assert view.drawn((1170, 610)) and not view.drawn((1190, 0)) and not view.drawn((0, 630)) and not view.drawn(None)
    assert not view.drawn((0, 0), before=True)
    view.apply({**obs, "view": {"x": 600, "y": 0, "halfWidth": 1280, "halfHeight": 720}})
    assert view.drawn((1700, 0)) and not view.drawn((1700, 0), before=True)
    assert view.drawn((-1000, 0), before=True) and not view.drawn((-1000, 0))
