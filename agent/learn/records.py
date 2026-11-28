"""Metadata shared by offline and live learning runs."""

import hashlib
import re
from pathlib import Path

from agent.runs import ClipError, RunRecorder


def validate_run_name(name: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
        raise ValueError("Run name must be 1-64 letters, digits, dots, underscores or hyphens")


def checkpoint_reference(path: Path) -> dict:
    path = path.resolve()
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"checkpoint": str(path), "checkpoint_sha256": digest}


def require_episode_clip(record: dict, recorder: RunRecorder) -> None:
    # A room-visit clip is still recording when the episode ends: its ffmpeg
    # must still be running, and the recorder checks the finished file when
    # the visit ends (and stops the run if it is broken). A partial file from
    # an ffmpeg that died does not count (review).
    recorder.require_clips = True
    clip = record.get("clip")
    if clip:
        if recorder.recording(clip) or recorder.verified.get(clip):
            return
    # ClipError, so the run ends with CLIP_FAILED and PPO withdraws its
    # checkpoints (review: a plain RuntimeError escaped main).
    raise ClipError(f"Episode {record['episode']} has no recorded clip in {recorder.dir}")
