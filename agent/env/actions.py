"""Map combat action indices to the existing keyboard and mouse controller."""

import math
from collections.abc import Sequence

from agent.input import Action

# Movement indices 1-8 share the aim order, with 0 reserved for no movement.
# Both start at right and turn anticlockwise, matching the calibration.
MOVEMENTS = (None, "right", "up_right", "up", "up_left", "left", "down_left", "down", "down_right")
IDLE, ATTACK, SPECIAL, CAST, DASH, CALL = range(6)
# Learned policies and their checkpoints use these five buttons.
BUTTONS = (None, "attack", "special", "cast", "dash")
_COMBAT_BUTTONS = (*BUTTONS, "call")
AIM_SECTORS = 8
SECTOR_ANGLE = math.tau / AIM_SECTORS
AIM_RADIUS_FRACTION = 0.25  # fraction of window height


def aim_sector(angle: float) -> int:
    """Quantise an anticlockwise world angle in radians to the nearest sector."""
    return math.floor(angle / SECTOR_ANGLE + 0.5) % AIM_SECTORS


# The cursor keeps this fraction of the picture from its edge, where the bars, the menu bar and the Dock begin,
_AIM_EDGE = 0.03
_AIM_EDGE_TIGHT = 0.005  # this one if he is drawn beside the edge himself,
_AIM_CLOSE = 40.0  # and never comes nearer to him than so many points: there it tells no direction.


def aim_point(angle: float, window_size: tuple[float, float], obs: dict | None = None, *,
              fallback_angle: float | None = None) -> tuple[float, float]:
    """Where in the window the cursor goes to aim in `angle`, as fractions from its top left.

    The game turns him to the cursor from where he is drawn. At a room's edge the
    camera stops and he is not in the middle of the picture: there a cursor placed
    round the middle sent whole fights of blows astray (live152, D_Mini10). The
    picture keeps its shape in the window, with bars on two sides. Without a
    picture in `obs` (the camera moves) he counts as in the middle.
    """
    width, height = window_size
    x, y = width / 2, height / 2
    half = x, y  # of the picture, in points
    view, hero = (obs or {}).get("view") or {}, (obs or {}).get("hero") or {}
    values = [view.get("x"), view.get("y"), view.get("halfWidth"), view.get("halfHeight"), hero.get("x"), hero.get("y")]
    if all(isinstance(value, (int, float)) and math.isfinite(value) for value in values):
        middle_x, middle_y, half_width, half_height, hero_x, hero_y = values
        dx, dy = hero_x - middle_x, hero_y - middle_y
        if abs(dx) < half_width and abs(dy) < half_height:
            scale = min(width / (2 * half_width), height / (2 * half_height))
            half = half_width * scale, half_height * scale
            x, y = x + dx * scale, y + dy * scale

    def reach(way, edge):
        """How far the cursor can go from him that way."""
        gone = AIM_RADIUS_FRACTION * height
        for at, side, middle, step in ((x, half[0], width / 2, math.cos(way)), (y, half[1], height / 2, -math.sin(way))):
            if abs(step) > 1e-9:
                gone = min(gone, max(0.0, side * (1 - 2 * edge) - (at - middle) * math.copysign(1, step)) / abs(step))
        return gone

    way, gone = angle, reach(angle, _AIM_EDGE)
    if gone < _AIM_CLOSE and fallback_angle is not None:
        gone = reach(angle, _AIM_EDGE_TIGHT)
        if gone < _AIM_CLOSE:
            # A checked cast bearing cannot be bent to fit the picture.
            return aim_point(fallback_angle, window_size, obs)
    if gone < _AIM_CLOSE:
        # Beside the edge and aiming out: the nearest heading that still is one.
        way, gone = next(((turned, far) for step in range(28) for turned in (angle + math.radians(5 * step),
                                                                             angle - math.radians(5 * step))
                          if (far := reach(turned, _AIM_EDGE_TIGHT)) >= _AIM_CLOSE), (angle, gone))
    return (x + gone * math.cos(way)) / width, (y - gone * math.sin(way)) / height


def decode_action(indices: Sequence[int], window_size: tuple[float, float], obs: dict | None = None, *,
                  cast_bearing: float | None = None) -> Action:
    movement, button, sector = indices
    angle = sector * SECTOR_ANGLE
    if (button == CAST and cast_bearing is not None and math.isfinite(cast_bearing)
            and abs(math.remainder(cast_bearing - angle, math.tau)) <= SECTOR_ANGLE / 2 + 1e-6):
        aim = aim_point(cast_bearing, window_size, obs, fallback_angle=angle)
    else:
        aim = aim_point(angle, window_size, obs)
    control = _COMBAT_BUTTONS[button]
    buttons = frozenset() if control is None else frozenset({control})
    return Action(movement=MOVEMENTS[movement], aim=aim, buttons=buttons)
