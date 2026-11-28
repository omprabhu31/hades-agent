"""Per-run records: parameters, results and a video clip of every episode.

Every training or evaluation run gets its own directory, runs/<stamp>-<name>/:
  meta.json            command, all configs, seed, date, hardware, git state,
                       game build, mod hash, bridge log path
  code.tar.gz          snapshot of agent/, scripts/, mod/ as run (no git history yet)
  episodes.jsonl       one line per episode with outcome and metrics
  summary.json         aggregates, rewritten after every episode
  clips/room_NNNN_<room>.mp4
                       screen recording of each room visit, from entering
                       the room to leaving it (combat, reward, door); each
                       episode's "clip" names the visit it happened in
  clips/ep_NNNN.mp4    a combat-only clip, when no visit clip is running
  clips.jsonl          one line per room clip: whether it checked out (clean
                       ffmpeg exit, a video stream) and whether the run stopped
                       before the visit ended (partial)
`python -m scripts.compare_runs` tabulates runs side by side.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path

from agent.bridge.game import ROOT

RUNS = ROOT / "runs"
GAME_RES = Path.home() / ("Library/Application Support/Steam/steamapps/common/Hades/"
                          "Game.macOS.app/Contents/Resources")


def _git() -> dict:
    def run(*args):
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    return {"sha": run("rev-parse", "--verify", "HEAD"), "dirty": bool(run("status", "--porcelain")),
            "branch": run("branch", "--show-current")}


def _hardware() -> dict:
    mem = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()
    cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    return {"machine": platform.machine(), "cpu": cpu, "ram_bytes": int(mem or 0),
            "macos": platform.mac_ver()[0], "python": sys.version.split()[0]}


def _sha256(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


class ClipRecorder:
    """Records the screen with ffmpeg while Hades is frontmost.

    The whole display is captured (the game covers it during a run), the
    menu bar cropped off, downscaled to 960 px wide at 15 fps.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.proc: subprocess.Popen | None = None
        self.returncode: int | None = None

    def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "avfoundation", "-capture_cursor", "1", "-framerate", "30",
             "-i", "Capture screen 0:none",
             "-vf", "crop=iw:ih-66:0:66,scale=960:-2,fps=15",
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
             str(self.path)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def alive(self) -> bool:
        """ffmpeg is still recording."""
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if self.proc is None:
            return
        try:
            self.proc.communicate(b"q", timeout=10)  # 'q' lets ffmpeg finalise the mp4
        except (subprocess.TimeoutExpired, ValueError, OSError):
            self.proc.kill()
            self.proc.wait()
        self.returncode = self.proc.returncode
        self.proc = None

    def verify(self) -> bool:
        """A finished clip: ffmpeg exited cleanly and the file holds video
        (review: a partial mp4 from an ffmpeg that died was accepted)."""
        if self.returncode != 0 or not self.path.is_file() or self.path.stat().st_size == 0:
            return False
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=codec_type", "-of", "csv=p=0", str(self.path)],
                               capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return True  # no ffprobe: the clean exit and the size have to do
        return r.returncode == 0 and "video" in r.stdout


class RunRecorder:
    def __init__(self, name: str, args: dict, configs: dict, seed: int, bridge_log: str | None,
                 clips: bool = True) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.dir = RUNS / f"{stamp}-{name}"
        self.dir.mkdir(parents=True)
        self.clips = clips
        self.episodes: list[dict] = []
        build = GAME_RES / "Content" / "buildinfo.txt"
        meta = {
            "name": name, "started": datetime.now(timezone.utc).isoformat(),
            "command": [sys.executable, *sys.argv], "cwd": os.getcwd(), "args": args,
            "configs": configs, "seed": seed, "git": _git(), "hardware": _hardware(),
            "game_build": build.read_text().strip()[:200] if build.exists() else None,
            "mod_sha256": _sha256(GAME_RES / "Content" / "Scripts" / "AgentBridge.lua"),
            "mod_source_sha256": _sha256(ROOT / "mod" / "AgentBridge.lua"),
            "bridge_log": bridge_log,
        }
        (self.dir / "meta.json").write_text(json.dumps(meta, indent=1))
        with tarfile.open(self.dir / "code.tar.gz", "w:gz") as tar:
            for sub in ("agent", "scripts", "mod", "environment.yml"):
                tar.add(ROOT / sub, arcname=sub,
                        filter=lambda ti: None if "__pycache__" in ti.name else ti)
        self._clip: ClipRecorder | None = None
        self._visit_clip: ClipRecorder | None = None
        self._visit_room: str | None = None
        self._visits = 0
        # Set by runs whose episodes must have clips (evaluation, PPO): a visit
        # clip that turns out broken when it is finished then stops the run.
        self.require_clips = False
        self.clip_failures: list[str] = []
        self.verified: dict[str, bool] = {}  # finished clips (relative path) -> checked out

    @staticmethod
    def _stop_and_verify(clip) -> bool:
        clip.stop()
        return bool(getattr(clip, "verify", lambda: clip.path.is_file() and clip.path.stat().st_size > 0)())

    def _finish(self, clip, room: str | None, partial: bool) -> bool:
        """Stop and check one visit clip; record it in clips.jsonl."""
        ok = self._stop_and_verify(clip)
        rel = str(clip.path.relative_to(self.dir))
        self.verified[rel] = ok
        with open(self.dir / "clips.jsonl", "a") as f:
            f.write(json.dumps({"clip": rel, "room": room, "ok": ok, "partial": partial,
                                "time": datetime.now(timezone.utc).isoformat()}) + "\n")
        if not ok:
            self.clip_failures.append(rel)
        return ok

    def start_visit(self, room: str) -> None:
        """Start the clip of a room visit (ending the previous visit's): the
        whole visit, so walking, rewards and doors are on it too (user,
        2026-11-28: clips that stopped with combat hid where he got stuck).
        The old capture stops first: a second screen capture started while
        one runs records nothing on this Mac (measured 2026-11-28: ffmpeg
        hung and was killed), so the handover costs ffmpeg's stop and start."""
        old, old_room = self._visit_clip, self._visit_room
        self._visit_clip, self._visit_room = None, room
        ok = True if old is None else self._finish(old, old_room, partial=False)
        if self.clips:
            self._visits += 1
            safe = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in room)[:40]
            self._visit_clip = ClipRecorder(self.dir / "clips" / f"room_{self._visits:04d}_{safe}.mp4")
            self._visit_clip.start()
        self._check(ok)

    def _check(self, ok: bool) -> None:
        if not ok and self.require_clips:
            raise RuntimeError(f"Room clip {self.clip_failures[-1]} is broken in {self.dir}")

    def recording(self, clip: str) -> bool:
        """`clip` (relative to the run) is the visit clip still being recorded
        and its ffmpeg is still running."""
        live = self._visit_clip
        return (live is not None and str(live.path.relative_to(self.dir)) == clip
                and bool(getattr(live, "alive", lambda: True)()))

    def end_visit(self, partial: bool = False) -> None:
        """End the visit clip. `partial`: the run stopped before the visit was
        over (an episode budget or a stop), so it may end before the door."""
        if self._visit_clip is not None:
            clip, room = self._visit_clip, self._visit_room
            self._visit_clip = None
            ok = self._finish(clip, room, partial)
            if not partial:
                self._check(ok)

    def abort_episode(self) -> None:
        """An episode that did not start (combat reset timed out): stop only
        its own clip; the visit clip goes on (review)."""
        if self._clip is not None:
            self._clip.stop()
            self._clip = None

    def start_episode(self, index: int) -> None:
        if self.clips and self._visit_clip is None:
            self._clip = ClipRecorder(self.dir / "clips" / f"ep_{index:04d}.mp4")
            self._clip.start()
            self._t0 = time.time()

    def end_episode(self, record: dict) -> None:
        if self._clip is not None:
            record["clip"] = str(self._clip.path.relative_to(self.dir))
            self.verified[record["clip"]] = self._stop_and_verify(self._clip)
            self._clip = None
        elif self._visit_clip is not None:
            record["clip"] = str(self._visit_clip.path.relative_to(self.dir))
        self.episodes.append(record)
        with open(self.dir / "episodes.jsonl", "a") as f:
            f.write(json.dumps(record) + "\n")
        self.write_summary()

    def write_summary(self) -> None:
        eps = self.episodes
        n = len(eps)

        def mean(key):
            vals = [e[key] for e in eps if isinstance(e.get(key), (int, float))]
            return round(sum(vals) / len(vals), 3) if vals else None

        summary = {
            "episodes": n,
            "cleared": sum(e.get("outcome") == "cleared" for e in eps),
            "deaths": sum(e.get("outcome") == "dead" for e in eps),
            "clear_rate": round(sum(e.get("outcome") == "cleared" for e in eps) / n, 3) if n else None,
            "mean_return": mean("return"), "mean_damage_dealt": mean("damage_dealt"),
            "mean_damage_taken": mean("damage_taken"), "mean_game_seconds": mean("game_seconds"),
            "mean_kills": mean("kills"), "updated": datetime.now(timezone.utc).isoformat(),
        }
        (self.dir / "summary.json").write_text(json.dumps(summary, indent=1))

    def close(self) -> None:
        """Never raises: it runs in the cleanup before the speed is restored.
        A broken last clip is still recorded in clips.jsonl."""
        if self._clip is not None:
            self._clip.stop()
            self._clip = None
        try:
            self.end_visit(partial=True)
        except Exception as e:  # noqa: BLE001 - cleanup must go on (rule 6)
            print("could not finish the last room clip:", e, flush=True)
