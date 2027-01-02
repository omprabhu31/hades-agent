"""Read the bridge stream from scripts/run_game.py's JSONL log.

This lets tools attach to the one running game (launched by run_game.py)
instead of launching it themselves. It offers the same read/command methods
as GameBridge that consumers use: policy_obs(), latest_obs, command().
"""
from __future__ import annotations

import json
import os
import time
from collections import deque
from pathlib import Path

from .game import RECENT_OBSERVATIONS, ROOT, BridgeMessage, send_command

LOGS = ROOT / "runtime" / "logs"


# The game cannot be paused without a key, and no key may go out under a macOS
# prompt (handoff 382). live163: 17 minutes at 0.1 cost a run all its lives.
PAUSE_SPEED = 0.005
# An older mod cuts PAUSE_SPEED to 0.1. Frames are 0.05 s of game time down to
# that speed and shorter below it.
OLD_PAUSE_SPEED = 0.1


def _nearly_still(message: BridgeMessage) -> bool:
    speed = message.data.get("speed")
    return isinstance(speed, (int, float)) and speed < OLD_PAUSE_SPEED


class LogTailBridge:
    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            path = LOGS / ((LOGS / "CURRENT").read_text().strip() + ".jsonl")
        self.path = Path(path)
        self._f = open(self.path, "rb")
        self._f.seek(0, os.SEEK_END)
        # Start from the most recent observation already in the file.
        self._f.seek(max(0, self._f.tell() - 200_000))
        self._f.readline()
        self._buf = b""
        self._latest: BridgeMessage | None = None
        self.magma_observations: deque[BridgeMessage] = deque(maxlen=64)
        self.observations: deque[BridgeMessage] = deque(maxlen=RECENT_OBSERVATIONS)
        self.messages: list[BridgeMessage] = []
        self._still_frames: deque[int] = deque(maxlen=20_000)  # far more than one pause budget
        self.on_observation = None  # called with every observation, in order; latest_obs skips some
        self.poll()

    def poll(self) -> None:
        """Read whatever has been appended since the last call."""
        chunk = self._f.read()
        if not chunk:
            return
        self._buf += chunk
        *lines, self._buf = self._buf.split(b"\n")
        for raw in lines:
            if not raw.strip():
                continue
            try:
                m = json.loads(raw)
            except json.JSONDecodeError:
                continue
            msg = BridgeMessage(m.get("k", "?"), m.get("f"), m.get("d"), m.get("t", 0.0))
            if msg.kind == "obs":
                if (msg.data.get("obs") or {}).get("magmaLandings"):
                    self.magma_observations.append(msg)
                self.observations.append(msg)
                if msg.frame is not None and _nearly_still(msg):
                    self._still_frames.append(msg.frame)
                self._latest = msg
                if self.on_observation is not None:
                    self.on_observation(msg)
            else:
                self.messages.append(msg)
                del self.messages[:-1000]

    @property
    def latest_obs(self) -> BridgeMessage | None:
        self.poll()  # always fresh, so callers can read it like GameBridge's
        return self._latest

    def policy_obs(self) -> dict | None:
        m = self.latest_obs
        return None if m is None else m.data.get("obs")

    def recent_magma_observations(self) -> tuple[BridgeMessage, ...]:
        return tuple(self.magma_observations)

    def still_frames(self, after: int, until: int) -> int:
        """Frames of an interruption in (after, until]: next to no game time."""
        return sum(after < frame <= until for frame in self._still_frames)

    def wake(self) -> None:
        """Normal speed again if an agent died during its pause. Best effort."""
        message = self.latest_obs
        if message is None or not _nearly_still(message):
            return
        try:
            self.command("speed", value=1.0, timeout=5.0)
        except (TimeoutError, OSError, RuntimeError) as error:
            print("could not restore speed 1.0:", error, flush=True)

    def recent_observations(self) -> tuple[BridgeMessage, ...]:
        return tuple(self.observations)

    def wait_new_obs(self, after_frame: int | None, timeout: float = 2.0) -> BridgeMessage:
        deadline = time.monotonic() + timeout
        while True:
            m = self.latest_obs
            if m is not None and (after_frame is None or (m.frame or 0) > after_frame):
                return m
            if time.monotonic() > deadline:
                raise TimeoutError("no new observation")
            time.sleep(0.01)

    def command(self, cmd: str, timeout: float = 10.0, *, check_stop=None, **fields) -> dict:
        if check_stop is not None:
            check_stop()
        seq = send_command(cmd, **fields)
        reply = "pong" if cmd == "ping" else "ack"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if check_stop is not None:
                check_stop()
            self.poll()
            for m in self.messages:
                if m.kind == reply and (m.data or {}).get("seq") == seq:
                    if "error" in m.data:
                        raise RuntimeError(m.data["error"])
                    return m.data
            time.sleep(0.05)
        raise TimeoutError(f"no {reply} for {cmd}")
