"""Offline macOS probe. Run only when Hades is closed."""

import subprocess
import time

import Quartz as q

from agent.input.quartz import QuartzBackend, hid_idle_seconds


def main():
    game = subprocess.run(["pgrep", "-x", "Game.macOS"], capture_output=True)
    if game.returncode != 1:
        raise SystemExit("Probe skipped: Game.macOS is running or pgrep failed.")
    if not q.CGPreflightPostEventAccess():
        raise SystemExit("macOS Accessibility permission is required.")

    # Use the real cursor posting path without requiring a game window.
    backend = QuartzBackend.__new__(QuartzBackend)
    backend._q = q
    x, y = original = backend.cursor_position()
    _, displays, _ = q.CGGetDisplaysWithPoint((x, y), 1, None, None)
    if not displays:
        raise SystemExit("The pointer is outside the active displays.")
    bounds = q.CGDisplayBounds(displays[0])
    offset = 1 if x + 1 < q.CGRectGetMaxX(bounds) else -1
    try:
        before = hid_idle_seconds()
        backend.move_cursor((x + offset, y), dragging=None)
        time.sleep(0.1)
        moved = backend.cursor_position()
        after = hid_idle_seconds()
    finally:
        backend.move_cursor(original, dragging=None)
    print(f"Cursor {original} -> {moved}, HID idle {before:.3f} s -> {after:.3f} s")
    if moved != (x + offset, y) or before < 0.5:
        raise SystemExit("Inconclusive. Leave the mouse untouched and rerun.")
    print("HID idle reset" if after < before else "HID idle did not reset")


if __name__ == "__main__":
    main()
