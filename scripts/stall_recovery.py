"""Read the visible menus used to return a stalled escape to the House."""
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scripts.quit_game import FRESH_S, _run_state, click, menu_wait, pause_menu_action
from scripts import run_baseline

RESUMED = "closed the menus and resumed the run"
BEFORE_ESCAPE = "changed before Escape"
MENU_TIMEOUT_S = 12.0
RETURN_TIMEOUT_S = 25.0
UNWIND_TIMEOUT_S = 8.0
# Where Vision places each card's text, as fractions of the window width, in
# the archived slot screens of live076-089 (3024 x 1964 window): "LOCATION:"
# and the location under it are left-aligned in the card, "(EMPTY SAVE SLOT)"
# is centred. Cards are 0.156 apart. Each card is identified by its expected
# position, never by counting boxes from the left, so a misread label cannot
# shift the choice onto Profile 1 (review of b36bde7).
SLOT_LABEL_X = (0.253, 0.408, 0.564, 0.719)
SLOT_EMPTY_X = (0.282, 0.438, 0.594, 0.750)
SLOT_HOUSE_X = (0.285, 0.440, 0.596, 0.751)
SLOT_LABEL_Y, SLOT_VALUE_Y = 0.367, 0.389
SLOT_TOLERANCE = 0.015
SLOT_MIN_GAP = 0.12


# Vision takes some capitals of the menus' font for one another: "CIVE UP" for
# GIVE UP and "OUIT" for QUIT on live137's pause menu, and once a Cyrillic O.
_LOOKALIKES = str.maketrans("GQ0\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425", "COOABEKMHOPCTX")


def _shape(text):
    return re.sub(r"[^A-Z0-9]", "", text.upper().translate(_LOOKALIKES))


def menu_target(rows, screen, slot):
    """Find a button only when its surrounding menu labels also match."""
    labels = [(_shape(label), x, y) for label, x, y in rows]

    def find(label, left, right):
        return next(((x, y) for text, x, y in labels if text == _shape(label) and left < x < right), None)

    def button(label, left, right, height):
        """A button to be clicked: read once only, and at its own height."""
        found = [(x, y) for text, x, y in labels if text == _shape(label) and left < x < right]
        return found[0] if len(found) == 1 and abs(found[0][1] - height) < 0.03 else None

    pause = find("PAUSED", 0.35, 0.65)
    if not pause and (rest := find("AUSED", 0.35, 0.65)):
        # Vision can split the title: live106 read "P" and "AUSED" on one line.
        pause = next((rest for text, x, y in labels
                      if text == "P" and 0 < rest[0] - x < 0.15 and abs(rest[1] - y) < 0.02), None)
        # live111: the P was not read at all. Then the rest of the menu must be
        # there, in its order from top to bottom, and no button of a dialog.
        menu = [rest, *(find(label, 0.45, 0.55)
                        for label in ("CONTINUE", "SETTINGS", "CONTROLS", "DISPLAY", "GIVEUP", "QUIT"))]
        # Give Up must be read once only: it is the one to be clicked.
        if (not pause and all(menu) and all(a[1] < b[1] for a, b in zip(menu, menu[1:]))
                and sum(text == _shape("GIVEUP") for text, _, _ in labels) == 1
                and not any(text in ("OK", "CANCEL") for text, _, _ in labels)):
            pause = rest
    paused = pause and find("CONTINUE", 0.35, 0.65)
    dialog = any(text.startswith(_shape("GIVEUP")) and text.endswith("RETURNTOMAINMENU")
                 and 0.35 < x < 0.65 for text, x, _ in labels)
    slots = find("CHOOSEASAVESLOTTOBEGIN", 0.35, 0.65)
    if screen == "pause" and paused and not dialog:
        return button("GIVEUP", 0.4, 0.6, 0.595)
    if screen == "confirm" and dialog:
        return button("OK", 0.28, 0.47, 0.522)
    if screen == "title" and not slots:
        if find("HADES", 0.1, 0.4) and find("OPTIONS", 0.04, 0.18) and find("QUIT", 0.04, 0.18):
            return find("PLAY", 0.04, 0.18)
    if screen == "unwind":
        if dialog:
            return "Give Up confirmation"
        if slots:
            return "save-slot selector"
        if paused:
            return "pause menu"
    if screen == "slot" and slots and slot in (2, 3, 4):
        # The cards are read to the letter: a save must not be taken for another.
        return _slot_target([(re.sub(r"[^A-Z0-9]", "", label.upper()), x, y) for label, x, y in rows], slot)
    return None


def _slot_target(labels, slot):
    """Return the training card's location text only if all four cards read cleanly."""
    def near(value, expected, tolerance=SLOT_TOLERANCE):
        return abs(value - expected) < tolerance

    boxes = [(text, x, y) for text, x, y in labels if text in ("LOCATION", "EMPTYSAVESLOT")]
    if len(boxes) != 4 or any(not near(y, SLOT_LABEL_Y, 0.02) for _, _, y in boxes):
        return None
    xs = sorted(x for _, x, _ in boxes)
    if any(b - a < SLOT_MIN_GAP for a, b in zip(xs, xs[1:])):
        return None
    bands = [[text for text, x, _ in boxes
              if (text == "LOCATION" and near(x, SLOT_LABEL_X[i])) or (text == "EMPTYSAVESLOT" and near(x, SLOT_EMPTY_X[i]))]
             for i in range(4)]
    if any(len(band) != 1 for band in bands) or bands[slot - 1] != ["LOCATION"]:
        return None
    # Any location text under the target card must be the House, read once.
    values = [(text, x, y) for text, x, y in labels
              if near(y, SLOT_VALUE_Y, 0.02) and abs(x - SLOT_HOUSE_X[slot - 1]) < 0.06]
    if len(values) != 1 or values[0][0] != "THEHOUSEOFHADES" or not near(values[0][1], SLOT_HOUSE_X[slot - 1]):
        return None
    return values[0][1], values[0][2]


def _read_text(path):
    """Read a saved window capture using macOS Vision."""
    import Quartz
    import Vision
    from Foundation import NSURL

    source = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(str(path)), None)
    image = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None)
    ok, error = handler.performRequests_error_([request], None)
    if not ok:
        raise OSError(str(error))
    rows = []
    for observation in request.results():
        candidates = observation.topCandidates_(1)
        if candidates:
            (x, y), (w, h) = observation.boundingBox()
            rows.append((candidates[0].string(), x + w / 2, 1 - y - h / 2))
    return rows


def _window_text(c, wid, deadline):
    # Keep capture and recognition outside the runner so STOP can cancel a
    # pending scan even if macOS is slow to return an image or recognise it.
    with tempfile.TemporaryDirectory(prefix="hades-menu-") as directory:
        image = Path(directory) / "window.png"
        command = [sys.executable, "-m", "scripts.stall_recovery", str(wid), str(image)]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as scan:
            try:
                while time.monotonic() < deadline:
                    c.ensure_safe()
                    try:
                        output, error = scan.communicate(timeout=0.05)
                        if scan.returncode:
                            detail = error.strip().splitlines()
                            raise OSError(detail[-1] if detail else "window scan failed")
                        return json.loads(output)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if scan.poll() is None:
                    scan.kill()
    return []


def _profile1_files():
    """Size and modification time of every Profile 1 file. Read only."""
    return {path.name: (path.stat().st_size, path.stat().st_mtime_ns)
            for path in sorted(run_baseline.SAVE_DIR.glob("Profile1*"))}


def _training_profile_error(slot, profile1):
    """Say why the loaded save might not be the training slot, or None."""
    try:
        if _profile1_files() != profile1:
            return "PROFILE 1 FILES CHANGED during recovery; stop and check the saves by hand"
        run_baseline.require_training_slot(slot)
    except (OSError, RuntimeError) as exc:
        return (f"could not verify that training slot {slot} is the loaded save: {exc}; "
                "do not run live_stop.sh (Quit would save this profile): quit by hand without saving")
    return None


def still_in_run(error):
    """Whether a failed recovery left the escape running, with every menu
    closed, so that the caller may try again."""
    return bool(error) and (RESUMED in error or BEFORE_ESCAPE in error)


def return_to_house(c, bridge, wid, room, slot, *, anywhere=False):
    """Give up, reload the training save, and verify a fresh House observation.

    `anywhere` allows it in a fight or with a menu open (see pause_menu_action)."""
    if importlib.util.find_spec("Vision") is None:
        return "macOS Vision is missing; update the hades environment"
    try:
        run_baseline.require_training_slot(slot)
        profile1 = _profile1_files()
    except (OSError, RuntimeError) as exc:
        return f"could not verify the active training profile before Give Up: {exc}"

    last_scan_error = None
    stage = None

    def read_screen(deadline):
        nonlocal last_scan_error
        try:
            return _window_text(c, wid, deadline)
        except (OSError, ValueError) as exc:  # Includes JSONDecodeError.
            last_scan_error = str(exc)
            return []

    def visible_target(screen):
        nonlocal stage, last_scan_error
        stage = screen
        last_scan_error = None
        deadline = time.monotonic() + MENU_TIMEOUT_S
        while time.monotonic() < deadline:
            target = menu_target(read_screen(deadline), screen, slot)
            if target is not None:
                return target
            menu_wait(c, 0.1)
        return None

    def failed(error):
        if stage is None:  # Escape was never sent.
            return error
        if last_scan_error:
            error += f" (scan error: {last_scan_error})"
        # Back out only from a recognised menu. Wait for it to change after
        # each Escape instead of toggling a menu or acting during a save load.
        deadline = time.monotonic() + UNWIND_TIMEOUT_S
        closed = set()
        while time.monotonic() < deadline:
            message = bridge.latest_obs
            if (stage in ("pause", "confirm") and message is not None and time.time() - message.t <= FRESH_S
                    and _run_state(message.data.get("obs")) == "run"):
                return f"{error}; {RESUMED} (quit_game can finish)"
            rows = read_screen(deadline)
            if menu_target(rows, "title", slot):
                return f"{error}; left at the title screen (finish with quit_game --from-menu)"
            screen = menu_target(rows, "unwind", slot)
            if screen and screen not in closed and len(closed) < 2:
                c.tap("escape")
                closed.add(screen)
                menu_wait(c, 0.4)
            else:
                menu_wait(c, 0.1)
        return f"{error}; could not reach a quit-ready screen after the {stage} step; check the screen by hand"

    error = pause_menu_action(c, bridge, "run", visible_target=visible_target, room=room, anywhere=anywhere)
    if error:
        return failed(error)
    play = visible_target("title")
    if play is None:
        return failed("Play was not visible on the title screen")
    click(c, play, 0.0)
    save = visible_target("slot")
    if save is None:
        return failed(f"training slot {slot} did not visibly show the House")
    stage = "save load"
    deadline = time.monotonic() + RETURN_TIMEOUT_S
    clicked_at = time.time()
    click(c, save, 0.0)

    while time.monotonic() < deadline:
        c.ensure_safe()
        message = bridge.latest_obs
        if (message is not None and message.t >= clicked_at
                and time.time() - message.t <= FRESH_S and _run_state(message.data.get("obs")) == "house"):
            # A fresh House frame alone would also pass for Profile 1.
            return _training_profile_error(slot, profile1)
        menu_wait(c, 0.05)
    profile_error = _training_profile_error(slot, profile1)
    return profile_error or failed("timed out waiting for the House")


if __name__ == "__main__":
    image = Path(sys.argv[2])
    subprocess.run(["screencapture", "-x", "-o", "-l", str(int(sys.argv[1])), str(image)],
                   check=True, timeout=3)
    print(json.dumps(_read_text(image)))
