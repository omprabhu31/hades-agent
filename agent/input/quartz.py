"""Discover the Hades window and send macOS keyboard and mouse events."""

import math
import time

from .controller import Bounds, InputOverride, InputStopped, MouseButton, Point
from .timing import wait


class GameWindowNotFound(InputOverride):
    """There is no visible Hades window to control."""


class FocusUnavailable(InputStopped):
    """Hades could not become frontmost because another app still has focus."""


class SystemPromptOpen(InputOverride):
    """A macOS prompt has the keyboard while Hades still counts as frontmost."""


# Processes that draw macOS's own prompts ("Allow accessory to connect?",
# passwords, permissions). Their windows take every key without their process
# becoming the frontmost application, so the focus check below misses them: in
# live140 such a prompt cost the run, and a key meant for the game could have
# answered it (handoff 382). Notification banners belong to another process,
# take no keys and are left out.
PROMPT_OWNERS = frozenset({"UserNotificationCenter", "SecurityAgent", "CoreServicesUIAgent"})
PROMPT_MESSAGE = "A macOS prompt is open over Hades ({}); it needs a person's answer."
PROMPT_CHECK_S = 0.1  # a look at the window list takes about 0.4 ms


def open_system_prompt() -> str | None:
    """The process whose prompt is on the screen, or None."""
    import Quartz as q

    options = q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements
    for info in q.CGWindowListCopyWindowInfo(options, q.kCGNullWindowID) or ():
        if info.get("kCGWindowOwnerName") in PROMPT_OWNERS and info.get("kCGWindowAlpha", 1.0) > 0:
            return info["kCGWindowOwnerName"]
    return None


def hid_idle_seconds() -> float:
    import Quartz as q

    return q.CGEventSourceSecondsSinceLastEventType(q.kCGEventSourceStateHIDSystemState, q.kCGAnyInputEventType)


def _bounds(info) -> Bounds:
    rect = info["kCGWindowBounds"]
    return Bounds(rect["X"], rect["Y"], rect["Width"], rect["Height"])


def _find_game_window(on_screen_only: bool = True):
    import Quartz as q

    # Off-screen search lets focus_game() find Hades on another Space or
    # behind other apps; input is only ever sent once it is on screen.
    if on_screen_only:
        options = q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements
    else:
        options = q.kCGWindowListOptionAll
    windows = q.CGWindowListCopyWindowInfo(options, q.kCGNullWindowID) or ()
    game_windows = [
        info for info in windows
        if info.get("kCGWindowLayer") == 0
        and (info.get("kCGWindowOwnerName") or "").casefold() in {"game.macos", "hades"}
    ]
    if not game_windows:
        raise GameWindowNotFound("No visible Hades window found. Open or restore the game window first.")

    def window_priority(info):
        bounds = _bounds(info)
        title = info.get("kCGWindowName") or ""
        return title.casefold() == "hades", bounds.width * bounds.height

    return max(game_windows, key=window_priority)


def find_game_window() -> tuple[int, Bounds]:
    """Return the visible Hades window ID and its bounds in screen points."""
    info = _find_game_window()
    return info["kCGWindowNumber"], _bounds(info)


def focus_game(force: bool = False, *, check_stop=None) -> tuple[int, Bounds]:
    """Activate Hades and wait for macOS to report it as frontmost.

    With `force`, activation is requested even when Hades is already
    frontmost, so its window is made key again (the input watchdog's refocus:
    a dialog from another app can take key focus without becoming frontmost).
    """
    from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication, NSWorkspace

    pid = _find_game_window(on_screen_only=False)["kCGWindowOwnerPID"]
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is None:
        raise GameWindowNotFound("Hades closed while being focused.")
    workspace = NSWorkspace.sharedWorkspace()

    def is_front():
        front = workspace.frontmostApplication()
        return front is not None and front.processIdentifier() == pid

    def check_prompt():
        """Never pull the focus from under a prompt that waits for the user."""
        owner = open_system_prompt()
        if owner is not None:
            raise SystemPromptOpen(PROMPT_MESSAGE.format(owner))

    if force or not is_front():
        if check_stop is not None:
            check_stop()
        check_prompt()
        app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        for _ in range(4):
            if check_stop is not None:
                check_stop()
            time.sleep(0.05)
    if not is_front():
        # Recent macOS ignores activation requests from background processes;
        # System Events (Accessibility) can still raise the game.
        import subprocess
        if check_stop is not None:
            check_stop()
        check_prompt()
        command = ["osascript", "-e", f'tell application "System Events" to set frontmost of '
                   f'(first process whose unix id is {int(pid)}) to true']
        with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
            activation_deadline = time.monotonic() + 5.0
            try:
                while process.poll() is None:
                    if check_stop is not None:
                        check_stop()
                    if time.monotonic() >= activation_deadline:
                        raise InputStopped("System Events did not respond while raising Hades.")
                    time.sleep(0.05)
            finally:
                if process.poll() is None:
                    process.kill()
    # Switching Spaces takes longer than a plain activation.
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if check_stop is not None:
            check_stop()
        frontmost = workspace.frontmostApplication()
        if frontmost is not None and frontmost.processIdentifier() == pid:
            try:
                info = _find_game_window()
            except GameWindowNotFound:
                time.sleep(0.05)
                continue
            return info["kCGWindowNumber"], _bounds(info)
        time.sleep(0.02)
    if check_stop is not None:
        check_stop()
    if is_front():
        return find_game_window()  # Propagate a missing window after allowing time to switch Spaces.
    _find_game_window(on_screen_only=False)  # Distinguish lost focus from a closed game.
    raise FocusUnavailable("Could not bring Hades to the foreground.")


class QuartzBackend:
    """Post events to the macOS HID stream for a foreground Hades window."""

    def __init__(self, window_id: int) -> None:
        import Quartz as q
        from AppKit import NSWorkspace

        self._q = q
        self._workspace = NSWorkspace.sharedWorkspace()
        self._window_id = window_id
        self._prompt_checked = -math.inf
        self._pid = self._window_info()["kCGWindowOwnerPID"]
        if not q.CGPreflightPostEventAccess():
            raise InputStopped("macOS Accessibility permission is required to post input events.")

    def retarget(self, window_id: int) -> None:
        """Send input to `window_id` from now on, for example after the game
        recreated its window (a fullscreen toggle or display change)."""
        previous = self._window_id
        self._window_id = window_id
        try:
            self._pid = self._window_info()["kCGWindowOwnerPID"]
        except InputStopped:
            self._window_id = previous
            raise

    def _window_info(self):
        q = self._q
        windows = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionIncludingWindow, self._window_id)
        if not windows or not windows[0].get("kCGWindowIsOnscreen"):
            raise GameWindowNotFound("The Hades window is no longer visible.")
        return windows[0]

    def window_bounds(self) -> Bounds:
        frontmost = self._workspace.frontmostApplication()
        if frontmost is None or frontmost.processIdentifier() != self._pid:
            raise InputOverride("Hades is no longer the foreground application.")
        self._check_prompt()
        return _bounds(self._window_info())

    def _check_prompt(self, *, fresh: bool = False) -> None:
        """Raise while a macOS prompt is open; only a clear look is remembered.

        A press takes a `fresh` look, because it could answer the prompt.
        Releases need none: on their own they press no button, and a key left
        down for the whole Mac would be worse.
        """
        now = time.monotonic()
        if not fresh and now - self._prompt_checked < PROMPT_CHECK_S:
            return
        owner = open_system_prompt()
        if owner is not None:
            raise SystemPromptOpen(PROMPT_MESSAGE.format(owner))
        self._prompt_checked = now

    def cursor_position(self) -> Point:
        q = self._q
        event = q.CGEventCreate(None)
        if event is None:
            raise InputStopped("Quartz could not read the current cursor position.")
        point = q.CGEventGetLocation(event)
        return point.x, point.y

    def key(self, code: int, pressed: bool) -> None:
        if pressed:
            self._check_prompt(fresh=True)
        self._post(self._q.CGEventCreateKeyboardEvent(None, code, pressed))

    def move_cursor(self, point: Point, dragging: MouseButton | None) -> None:
        q = self._q
        event_type = q.kCGEventMouseMoved
        if dragging == "left":
            event_type = q.kCGEventLeftMouseDragged
        elif dragging == "right":
            event_type = q.kCGEventRightMouseDragged
        button = q.kCGMouseButtonRight if dragging == "right" else q.kCGMouseButtonLeft
        self._post(q.CGEventCreateMouseEvent(None, event_type, point, button))

        # Wait for the window server to apply the move before checking for override.
        deadline = time.monotonic() + 0.05
        while math.dist(self.cursor_position(), point) > 2.0:
            if time.monotonic() >= deadline:
                raise InputOverride("Cursor did not reach the requested point in the Hades window.")
            # Spins: other keys may be held while the cursor moves, and a
            # sleep then wakes late and extends them (review).
            wait(0.002, sleep=time.sleep)

    def mouse_button(self, button: MouseButton, pressed: bool, point: Point | None) -> None:
        if pressed:
            self._check_prompt(fresh=True)
        q = self._q
        if button == "left":
            event_type = q.kCGEventLeftMouseDown if pressed else q.kCGEventLeftMouseUp
            quartz_button = q.kCGMouseButtonLeft
        else:
            event_type = q.kCGEventRightMouseDown if pressed else q.kCGEventRightMouseUp
            quartz_button = q.kCGMouseButtonRight
        # Release at the current position so an override does not move the cursor back.
        point = self.cursor_position() if point is None else point
        event = q.CGEventCreateMouseEvent(None, event_type, point, quartz_button)
        if event is not None:
            q.CGEventSetIntegerValueField(event, q.kCGMouseEventClickState, 1)
        self._post(event)

    def _post(self, event) -> None:
        if event is None:
            raise InputStopped("Quartz could not create an input event.")
        self._q.CGEventPost(self._q.kCGHIDEventTap, event)
