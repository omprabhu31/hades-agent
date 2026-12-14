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
