"""Quit Hades cleanly through its menus (a hard kill can corrupt the save).

In an escape attempt: Esc -> Give Up -> OK (discards the run); in the House:
Esc -> Quit -> OK (saves). Both return to the main menu, whose Quit exits at
once; --from-menu does only that last step. Coordinates are window-normalised
and were read from screenshots on 2026-11-26 (1512x982 window).

Live sessions always end by abandoning the run (user instruction, 2026-12-14):
if the bridge shows an escape attempt in progress, the script uses Esc ->
Give Up -> OK instead, the same option a player has. The game's dialog is
"Give Up & Return to Main Menu" and warns that progress since leaving the
House is lost, so the next session loads in the House, not mid-run. Both
paths end at the main menu, whose Quit exits. The script acts only on a
fresh, settled bridge state (the mod running in this game; no load, death or
screen in progress) and checks that Escape paused the game; otherwise it stops
and leaves the menus to a person. --keep-run is for debugging outside live
sessions only: it skips the give-up and these checks.
Known limit: the bridge logs nothing while the pause menu is open, so the menu
and its dialog are inferred, not seen: silence straight after a live frame is
taken as the pause. If the logger itself died in that 0.3 s window and the
Escape was lost, the clicks could land on the game; the game then stays up and
the script exits 1 (it never kills the game).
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
# Measured on screen; the 1080-px UI is letterboxed in the 1512x982 window, so do
# not derive it from the 60 px gap to Exit in PauseScreen.sjson.
PAUSE_GIVE_UP = (0.5, 0.595)  # checked on screen 2026-12-14


def click(c, uv, wait):
    c.apply(Action(aim=uv))
    time.sleep(0.15)
    c.tap("attack", hold_s=0.06)
    time.sleep(wait)


FRESH_S = 0.5        # the bridge logs about 20 observations a second while unpaused
STABLE_S = 0.6       # the same state over this long counts as settled
MIN_FRAMES = 5       # distinct, advancing frames seen while settling
SETTLE_TIMEOUT_S = 60.0
PAUSE_CHECK_S = 1.0  # the bridge stops logging while the pause menu is open


def _run_state(obs):
    """'run', 'house', or None while loading, dying or on any other screen."""
    if not obs or obs.get("loading") or obs.get("screen") != "InGameUI":
        return None
    if obs.get("screens"):
        return None  # a Lua overlay (boon menu, dialogue, shop...) would take the Escape
    if obs.get("house"):
        return "house"
    if (obs.get("hero") or {}).get("dead"):
        return None  # wait for the House to load after a death
    return "run" if obs.get("inRun") else None


def settled_state(bridge, now=time.time, sleep=time.sleep, timeout=SETTLE_TIMEOUT_S):
    """Wait for a fresh, stable 'run' or 'house' state; None if it never settles.

    Fresh observations tie the decision to the running game's mod (a log left
    over from an earlier session is stale), and stability rides out room loads
    and the walk back to the House after a death. A game already paused also
    gives no fresh observations, so it is left for a person to handle.
    """
    deadline = now() + timeout
    since, last, frames, top = None, None, 0, -1
    while now() < deadline:
        m = bridge.latest_obs
        state = None
        if m is not None and now() - m.t <= FRESH_S and (m.frame or 0) >= top:
            state = _run_state(m.data.get("obs"))
        if state is None or state != last:
            since, last, frames, top = (now(), state, 0, -1) if state else (None, None, 0, -1)
        if state is not None:
            if (m.frame or 0) > top:  # a cached, frozen frame does not count
                frames, top = frames + 1, m.frame or 0
            if now() - since >= STABLE_S and frames >= MIN_FRAMES:
                return state
        sleep(0.1)
    return None


def next_frame(bridge, frame, now=time.time, sleep=time.sleep, timeout=0.3):
    """The first observation newer than frame within timeout, or None.

    Pressing Escape straight after a new frame means the stream was live at
    that moment, so its silence afterwards is evidence of the pause menu; a
    room load keeps logging LoadScreen frames instead of going quiet.
    """
    end = now() + timeout
    while now() < end:
        m = bridge.latest_obs
        if m is not None and (m.frame or 0) > frame:
            return m
        sleep(0.01)
    return None


def paused(bridge, frame, now=time.time, sleep=time.sleep):
    """True once no observation newer than frame arrives for PAUSE_CHECK_S.

    The caller then checks the last frame logged before the pause, so a room
    change between settling and Escape cannot slip through.
    """
    start = now()
    end = start + PAUSE_CHECK_S
    while now() < end:
        m = bridge.latest_obs
        if m is not None and (m.frame or 0) > frame:
            frame = m.frame
            end = now() + PAUSE_CHECK_S
            if end - start > 3 * PAUSE_CHECK_S:
                return False  # still logging: the game is not paused
        sleep(0.1)
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from-menu", action="store_true", help="game is already at the main menu")
    p.add_argument("--keep-run", action="store_true", help="debugging outside live sessions only: quit without giving up or state checks")
    a = p.parse_args()
    if not running_game_pids():
        print("Hades is not running")
        return 0
    wid, _ = focus_game()
    time.sleep(0.3)
    with Controller(QuartzBackend(wid)) as c:
        if not a.from_menu:
            give_up, bridge = False, None
            if not a.keep_run:
                from agent.bridge.tail import LogTailBridge
                try:
                    bridge = LogTailBridge()
                except (OSError, ValueError) as e:
                    print(f"no bridge log ({e}); quit through the menus by hand", file=sys.stderr)
                    return 1
                state = settled_state(bridge)
                if state is None:
                    print("no fresh, settled bridge state (mod not loaded, game paused, or a "
                          "load, death or screen in progress); quit through the menus by hand",
                          file=sys.stderr)
                    return 1
                give_up = state == "run"
                live = next_frame(bridge, bridge.latest_obs.frame or 0)
                if live is None or _run_state(live.data.get("obs")) != state:
                    print("bridge stream stalled or changed before Escape; quit through the "
                          "menus by hand", file=sys.stderr)
                    return 1
                frame = live.frame or 0
            c.tap("escape")
            time.sleep(0.2)
            if bridge is not None:
                if not paused(bridge, frame):
                    print("Escape did not open the pause menu; check the screen", file=sys.stderr)
                    return 1
                last = bridge.latest_obs
                if _run_state(last.data.get("obs")) != state:
                    # The state changed just before the pause: do not guess.
                    print("game state changed as Escape was pressed; the pause menu is open, "
                          "finish by hand", file=sys.stderr)
                    return 1
            time.sleep(1.0)
            # Give Up discards the run; Quit saves it. Both confirm, then load the main menu.
            click(c, PAUSE_GIVE_UP if give_up else PAUSE_QUIT, 1.2)
            click(c, CONFIRM_OK, 6.0)
            if give_up:
                print("requested Give Up on the escape attempt")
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
