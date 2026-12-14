"""Experimental hero-tracking rectangle from ordinary combat footage."""

import math

# RoomDataTartarus.lua specifies the ordinary chamber zooms. RunData.lua
# substitutes ZoomFractionSwitch only with console menus enabled. Asphodel
# combat rooms inherit BaseAsphodel's zoom in RoomDataAsphodel.lua.
ROOM_ZOOM = {
    **{f"A_Combat{room}": 0.95 for room in (
        "01", "04", "05", "06", "07", "08A", "08B", "09", "15", "17", "19", "21", "24",
    )},
    **{f"A_Combat{room}": 0.90 for room in ("03", "10", "11", "12", "16", "18", "20")},
    **{f"A_Combat{room}": 0.85 for room in ("02", "13", "14", "25")},
    **{f"B_Combat{room:02}": 0.88 for room in (*range(1, 11), 21, 22)},
}
# World half extents at unit zoom and an outward allowance for camera motion
# and sprites overlapping the frame edge. See docs/knowledge/camera_view.md.
HALF_WIDTH = 960.0
HALF_HEIGHT = 550.0
EDGE_MARGIN = 250.0


def half_extents(room: str) -> tuple[float, float] | None:
    zoom = ROOM_ZOOM.get(room)
    if zoom is None:
        return None
    return HALF_WIDTH / zoom, HALF_HEIGHT / zoom


def _point(unit: dict) -> tuple[float, float] | None:
    x, y = unit.get("x"), unit.get("y")
    if all(isinstance(value, (int, float)) and not isinstance(value, bool)
           and math.isfinite(value) for value in (x, y)):
        return x, y
    return None


def on_screen(hero: dict, room: str, unit: dict, *, margin: float = EDGE_MARGIN) -> bool:
    """Keep a point inside the padded view or when the view is unknown."""
    bounds = half_extents(room)
    centre, point = _point(hero), _point(unit)
    if bounds is None or centre is None or point is None:
        return True
    return all(abs(value - origin) <= half + margin
               for value, origin, half in zip(point, centre, bounds))


def enemy_view(obs: dict) -> dict:
    """Withhold only enemy rows outside the model during ordinary combat."""
    room = obs.get("room") or {}
    name = room.get("name")
    if (name not in ROOM_ZOOM or room.get("combat") is not True or obs.get("loading")
            or obs.get("screen") not in (None, "InGameUI") or not obs.get("enemies")):
        return obs
    hero = obs.get("hero") or {}
    return {**obs, "enemies": [unit for unit in obs["enemies"] if on_screen(hero, name, unit)]}
