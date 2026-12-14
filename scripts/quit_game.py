"""Quit Hades cleanly through its menus (a hard kill can corrupt the save).

From gameplay: Esc -> Quit -> OK (returns to the main menu after saving),
then main menu Quit, which exits at once. Coordinates are window-normalised
and were read from screenshots on 2026-11-26 (1512x982 window).

Live sessions always end by abandoning the run (user instruction, 2026-12-14):
if the bridge shows an escape attempt in progress, the script uses Esc ->
Give Up -> OK instead, the same option a player has. The game's dialog is
"Give Up & Return to Main Menu" and warns that progress since leaving the
House is lost, so the next session loads in the House, not mid-run. Both
paths end at the main menu, whose Quit exits. --keep-run skips the give-up.
Give Up was checked on screen on 2026-12-14.
Usage: python -m scripts.quit_game [--from-menu] [--keep-run]
"""
import argparse
import sys
import time

from agent.bridge import running_game_pids
from agent.input import Action, Controller
from agent.input.quartz import QuartzBackend, focus_game

PAUSE_QUIT = (0.5, 0.643)
CONFIRM_OK = (0.38, 0.522)
MAIN_QUIT = (0.089, 0.635)
# PauseScreen.sjson puts Give Up 60 UI px (of 1080) above Exit.
PAUSE_GIVE_UP = (0.5, 0.595)  # checked on screen 2026-12-14


def click(c, uv, wait):
    c.apply(Action(aim=uv))
    time.sleep(0.15)
    c.tap("attack", hold_s=0.06)
    time.sleep(wait)


def _in_run(obs):
    """True when the bridge shows an escape attempt, False in the House, None if unknown."""
    if not obs:
        return None
    if obs.get("house"):
        return False
    return bool(obs.get("inRun"))


def _latest_obs():
    try:
        from agent.bridge.tail import LogTailBridge
        return LogTailBridge().policy_obs()
    except (OSError, ValueError):
        return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from-menu", action="store_true", help="game is already at the main menu")
    p.add_argument("--keep-run", action="store_true", help="quit without giving up an escape attempt")
    a = p.parse_args()
    if not running_game_pids():
        print("Hades is not running")
        return 0
    wid, _ = focus_game()
    time.sleep(0.3)
    with Controller(QuartzBackend(wid)) as c:
        if not a.from_menu:
            give_up = False
            if not a.keep_run:
                give_up = _in_run(_latest_obs())
                if give_up is None:
                    print("no bridge observation; cannot tell whether a run is in progress", file=sys.stderr)
                    return 1
            c.tap("escape")
            time.sleep(1.2)
            # Give Up discards the run; Quit saves it. Both confirm, then load the main menu.
            click(c, PAUSE_GIVE_UP if give_up else PAUSE_QUIT, 1.2)
            click(c, CONFIRM_OK, 6.0)
            if give_up:
                print("gave up the escape attempt")
        click(c, MAIN_QUIT, 0.5)
    for _ in range(40):
        if not running_game_pids():
            print("Hades quit cleanly")
            return 0
        time.sleep(0.25)
    print("Hades still running; check the screen (python -m scripts.shot)", file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # the window vanishing mid-click means the game exited
        time.sleep(2.0)
        if not running_game_pids():
            print("Hades quit cleanly")
            raise SystemExit(0)
        raise
