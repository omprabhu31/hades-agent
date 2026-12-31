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


_AIM_EDGE = 0.03  # fraction of the window the cursor keeps from its edge, where the menu bar and the Dock wait


def aim_point(angle: float, window_size: tuple[float, float], obs: dict | None = None) -> tuple[float, float]:
    """Where in the window the cursor goes to aim in `angle`, as fractions from its top left.

    The game turns him to the cursor from where he is drawn. At a room's edge the
    camera stops and he is not in the middle of the picture: there a cursor placed
    round the middle sent whole fights of blows astray (live152, D_Mini10). The
    picture keeps its shape in the window, with bars on two sides. Without a
    picture in `obs` (the camera moves) he counts as in the middle.
    """
    width, height = window_size
    x, y = width / 2, height / 2
    view, hero = (obs or {}).get("view") or {}, (obs or {}).get("hero") or {}
    values = [view.get("x"), view.get("y"), view.get("halfWidth"), view.get("halfHeight"), hero.get("x"), hero.get("y")]
    if all(isinstance(value, (int, float)) and math.isfinite(value) for value in values):
        left, top, half_width, half_height, hero_x, hero_y = values
        if half_width > 0 and half_height > 0:
            scale = min(width / (2 * half_width), height / (2 * half_height))
            drawn = x + (hero_x - left) * scale, y + (hero_y - top) * scale
            if 0 < drawn[0] < width and 0 < drawn[1] < height:
                x, y = drawn
    dx, dy = math.cos(angle), -math.sin(angle)
    reach = AIM_RADIUS_FRACTION * height
    # Near the edge the cursor comes nearer to him: cut off there it would point elsewhere.
    for start, way, side in ((x, dx, width), (y, dy, height)):
        room = (side * (1 - _AIM_EDGE) - start if way > 0 else start - side * _AIM_EDGE)
        if abs(way) > 1e-9:
            reach = min(reach, max(0.0, room) / abs(way))
    return (x + reach * dx) / width, (y + reach * dy) / height


def decode_action(indices: Sequence[int], window_size: tuple[float, float], obs: dict | None = None) -> Action:
    movement, button, sector = indices
    aim = aim_point(sector * SECTOR_ANGLE, window_size, obs)
    control = _COMBAT_BUTTONS[button]
    buttons = frozenset() if control is None else frozenset({control})
    return Action(movement=MOVEMENTS[movement], aim=aim, buttons=buttons)
