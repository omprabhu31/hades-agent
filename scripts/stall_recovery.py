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

RETURN_TIMEOUT_S = 35.0


def menu_target(rows, screen, slot):
    """Find a button only when its surrounding menu labels also match."""
    labels = [(re.sub(r"[^A-Z0-9]", "", label.upper()), x, y) for label, x, y in rows]

    def find(label, left, right):
        return next(((x, y) for text, x, y in labels if text == label and left < x < right), None)

    if screen == "pause":
        if find("PAUSED", 0.35, 0.65) and find("CONTINUE", 0.35, 0.65):
            return find("GIVEUP", 0.4, 0.6)
    elif screen == "confirm":
        if any(text.startswith("GIVEUP") and text.endswith("RETURNTOMAINMENU")
               and 0.35 < x < 0.65 for text, x, _ in labels):
            return find("OK", 0.28, 0.47)
    elif screen == "title":
        if find("HADES", 0.1, 0.4) and find("OPTIONS", 0.04, 0.18) and find("QUIT", 0.04, 0.18):
            return find("PLAY", 0.04, 0.18)
    elif screen == "slot" and slot in (2, 3, 4):
        if find("CHOOSEASAVESLOTTOBEGIN", 0.35, 0.65):
            cards = sorted((x, y, text) for text, x, y in labels if text in ("LOCATION", "EMPTYSAVESLOT"))
            # Read all four cards in order before selecting a slot. Inferring
            # the slot from its absolute x position could hit Profile1 after a resize.
            if len(cards) == 4 and max(y for _, y, _ in cards) - min(y for _, y, _ in cards) < 0.04:
                x, y, label = cards[slot - 1]
                if label == "LOCATION":
                    return next(((tx, ty) for text, tx, ty in labels if text == "THEHOUSEOFHADES"
                                 and y < ty < y + 0.06
                                 and min(cards, key=lambda card: abs(card[0] - tx)) == (x, y, label)), None)
    return None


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


def return_to_house(c, bridge, wid, room, slot):
    """Give up, reload the training save, and verify a fresh House observation."""
    if importlib.util.find_spec("Vision") is None:
        return "macOS Vision is missing; update the hades environment"
    deadline = time.monotonic() + RETURN_TIMEOUT_S

    def visible_target(screen):
        screen_deadline = min(deadline, time.monotonic() + 8.0)
        while time.monotonic() < screen_deadline:
            target = menu_target(_window_text(c, wid, screen_deadline), screen, slot)
            if target is not None:
                return target
            menu_wait(c, 0.1)
        return None

    error = pause_menu_action(c, bridge, "run", visible_target=visible_target, room=room)
    if error:
        return error
    play = visible_target("title")
    if play is None:
        return "Play was not visible on the title screen"
    click(c, play, 0.0)
    save = visible_target("slot")
    if save is None:
        return f"training slot {slot} did not visibly show the House"
    clicked_at = time.time()
    click(c, save, 0.0)

    while time.monotonic() < deadline:
        c.ensure_safe()
        message = bridge.latest_obs
        if (message is not None and message.t >= clicked_at
                and time.time() - message.t <= FRESH_S and _run_state(message.data.get("obs")) == "house"):
            return None
        menu_wait(c, 0.05)
    return "timed out waiting for the House"


if __name__ == "__main__":
    image = Path(sys.argv[2])
    subprocess.run(["screencapture", "-x", "-o", "-l", str(int(sys.argv[1])), str(image)],
                   check=True, timeout=3)
    print(json.dumps(_read_text(image)))
