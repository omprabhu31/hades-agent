"""Per-run records: parameters, results and a video clip of every episode.

Every training or evaluation run gets its own directory, runs/<stamp>-<name>/:
  meta.json            command, all configs, seed, date, hardware, git state,
                       game build, mod hash, bridge log path
  code.tar.gz          snapshot of agent/, scripts/, mod/ as run (no git history yet)
  episodes.jsonl       one line per episode with outcome and metrics
  summary.json         aggregates, rewritten after every episode
  clips/room_NNNN.mp4  screen recording of each room visit, from the door
                       into the room to the door out (combat, reward, door);
                       each episode's "clip" names the visit it happened in.
                       One capture runs for the whole run in 2 s segments
                       (clips/segments/, deleted once used); a visit's clip is
                       joined from the segments between its confirmed room
                       boundaries, with up to a segment of slack either side
  clips.jsonl          one line per room clip: its room, start and end (wall
                       time), whether it checked out (a video stream), and
                       whether the run stopped before the visit ended (partial)
`python -m scripts.compare_runs` tabulates runs side by side.
"""
from __future__ import annotations

import hashlib
import json
import math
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


SEGMENT_S = 2.0  # capture segment length; a clip's boundaries are this coarse


def probe_video(path: Path, strict: bool = False) -> bool:
    """The file holds a video stream (ffprobe). A probe that errors or times
    out fails; with no ffprobe installed only `strict` runs fail (review)."""
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_type", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return False
    except OSError:
        return not strict
    return r.returncode == 0 and "video" in r.stdout


def join_segments(segments: list[Path], out: Path) -> bool:
    """Concatenate finished segments into one clip without re-encoding."""
    if not segments:
        return False
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{seg}'\n" for seg in segments))
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                            "-i", str(listing), "-c", "copy", str(out)], capture_output=True, timeout=60)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
    finally:
        listing.unlink(missing_ok=True)


class SegmentCapture:
    """Records the screen with ffmpeg for the whole run, in SEGMENT_S pieces
    named by the wall time they start (local time, to the second).

    The whole display is captured (the game covers it during a run), the menu
    bar cropped off, downscaled to 960 px wide at 15 fps, a key frame every
    segment. One capture, never two: a second screen capture started while
    one runs records nothing on this Mac (measured 2026-11-28).
    """

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.proc: subprocess.Popen | None = None
        self.returncode: int | None = None

    def start(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        frames = int(15 * SEGMENT_S)
        self.proc = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "avfoundation", "-capture_cursor", "1", "-framerate", "30",
             "-i", "Capture screen 0:none",
             "-vf", "crop=iw:ih-66:0:66,scale=960:-2,fps=15",
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
             "-g", str(frames), "-keyint_min", str(frames), "-sc_threshold", "0",
             "-f", "segment", "-segment_time", str(SEGMENT_S), "-reset_timestamps", "1", "-strftime", "1",
             str(self.folder / "%Y%m%d-%H%M%S.mp4")],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if self.proc is None:
            return
        try:
            self.proc.communicate(b"q", timeout=10)  # 'q' lets ffmpeg finish the last segment
        except (subprocess.TimeoutExpired, ValueError, OSError):
            pass
        finally:
            # Whatever stopped the wait, a Ctrl-C included, ffmpeg does not
            # outlive the stop (review: a second Ctrl-C left it recording).
            if self.proc.poll() is None:
                self.proc.kill()
                try:
                    self.proc.wait(timeout=5)  # bounded (review)
                except subprocess.TimeoutExpired:
                    pass
            self.returncode = self.proc.returncode
            self.proc = None

    def segments(self) -> list[tuple[float, Path]]:
        """(start wall time, path), oldest first."""
        rows = []
        for path in self.folder.glob("*.mp4"):
            try:
                rows.append((time.mktime(time.strptime(path.stem, "%Y%m%d-%H%M%S")), path))
            except ValueError:
                continue
        return sorted(rows)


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
        self._capture: SegmentCapture | None = None
        self._visit: dict | None = None  # the visit being recorded: index, room, start, path
        self._pending: list[dict] = []  # visits over, waiting for their last segment to close
        self._door_at: float | None = None  # last door use in the current visit, not yet confirmed
        self._visits = 0
        self._stopping = False
        # Runs whose episodes must have clips (evaluation, PPO) set this from
        # the start (review): a clip that does not check out then stops the
        # run, and main() reports CLIP_FAILED.
        self.require_clips = False
        self.clip_failures: list[str] = []
        self.verified: dict[str, bool] = {}  # joined clips (relative path) -> checked out

    # -- capture --------------------------------------------------------------

    def _ensure_capture(self) -> None:
        if not self.clips or self._stopping:
            return
        if self._capture is not None and not self._capture.alive():
            # ffmpeg died mid-run: the visits it covered have a hole.
            for visit in ([self._visit] if self._visit else []) + self._pending:
                visit["gap"] = True
            self._capture = None
        if self._capture is None:
            self._capture = SegmentCapture(self.dir / "clips" / "segments")
            self._capture.start()

    def start_capture(self) -> None:
        """Start the run's capture before anything happens (review: the House
        exit and the first chamber's entry were before the first clip)."""
        self._ensure_capture()

    # -- visits ---------------------------------------------------------------

    def _open(self, room: str | None, at: float) -> None:
        self._visits += 1
        self._visit = {"index": self._visits, "room": room, "start": at, "gap": False,
                       "path": self.dir / "clips" / f"room_{self._visits:04d}.mp4"}

    def _close(self, at: float, partial: bool) -> None:
        if self._visit is not None:
            self._visit.update(end=at, partial=partial)
            self._pending.append(self._visit)
            self._visit = None

    def start_visit(self, room: str) -> None:
        """A new room visit is confirmed (its room is on screen). The last
        visit ends, and this one starts, at the last door use if there was
        one (so the transition and the entry belong to this room), else now.
        Splitting only here, never at a door press that may have missed, keeps
        a visit in one clip (review). Clips cover the whole visit (user,
        2026-11-28: clips that stopped with combat hid where he got stuck)."""
        self._ensure_capture()
        at = self._door_at if self._door_at is not None else time.time()
        self._door_at = None
        self._close(at, partial=False)
        if self.clips:
            self._open(room, at)
        self.poll()

    def cut_clip(self) -> None:
        """The door was used: remember when. The split itself waits for the
        next room (start_visit), as the press may not have taken."""
        self._door_at = time.time()

    def end_visit(self, partial: bool = False) -> None:
        """The visit is over without a new room (the House after a death, or
        the end of the run when `partial`)."""
        self._door_at = None
        self._close(time.time(), partial)
        self.poll()

    def poll(self) -> None:
        """Join the clips of finished visits whose footage is complete: a
        segment starting after their end exists (or the capture has stopped).
        Raises for a broken clip when clips are required."""
        if self._capture is not None and not self._capture.alive() and not self._stopping:
            self._ensure_capture()
        if not self._pending:
            self._prune()
            return
        segments = self._capture.segments() if self._capture is not None else []
        done = []
        for visit in self._pending:
            closed = (self._capture is None or self._stopping
                      or any(start > visit["end"] + SEGMENT_S for start, _ in segments))
            if closed:
                self._join(visit, segments)
                done.append(visit)
        self._pending = [v for v in self._pending if v not in done]
        self._prune()
        failed = [v for v in done if not self.verified.get(self._rel(v["path"]))]
        if failed and self.require_clips:
            raise RuntimeError(f"Room clip {self._rel(failed[0]['path'])} is broken in {self.dir}")

    def _rel(self, path: Path) -> str:
        return str(path.relative_to(self.dir))

    def _join(self, visit: dict, segments: list[tuple[float, Path]]) -> None:
        # A segment holds [its start, the next one's start); keep those that
        # overlap the visit, with a segment of slack either side.
        chosen = []
        for i, (start, path) in enumerate(segments):
            end = segments[i + 1][0] if i + 1 < len(segments) else math.inf
            if end >= visit["start"] - SEGMENT_S and start <= visit["end"] + SEGMENT_S:
                chosen.append(path)
        ok = (not visit.get("gap") and join_segments(chosen, visit["path"])
              and probe_video(visit["path"], strict=self.require_clips))
        rel = self._rel(visit["path"])
        self.verified[rel] = ok
        if not ok:
            self.clip_failures.append(rel)
        with open(self.dir / "clips.jsonl", "a") as f:
            f.write(json.dumps({"clip": rel, "room": visit["room"], "start": round(visit["start"], 2),
                                "end": round(visit["end"], 2), "ok": ok, "partial": visit.get("partial", False),
                                "gap": visit.get("gap", False), "segments": len(chosen),
                                "time": datetime.now(timezone.utc).isoformat()}) + "\n")

    def _prune(self) -> None:
        """Delete segments no visit can still need."""
        if self._capture is None:
            return
        keep_from = min([v["start"] for v in ([self._visit] if self._visit else []) + self._pending],
                        default=time.time()) - 2 * SEGMENT_S
        segments = self._capture.segments()
        for i, (start, path) in enumerate(segments[:-1]):  # never the one being written
            if segments[i + 1][0] < keep_from:
                path.unlink(missing_ok=True)

    def recording(self, clip: str) -> bool:
        """`clip` belongs to the current or a waiting visit and the capture
        is running."""
        visits = ([self._visit] if self._visit else []) + self._pending
        return (self._capture is not None and self._capture.alive()
                and any(self._rel(v["path"]) == clip and not v.get("gap") for v in visits))

    def broken_episode_clips(self) -> list[str]:
        """Clips named by episodes, or room clips, that did not check out."""
        named = [e["clip"] for e in self.episodes if e.get("clip") and not self.verified.get(e["clip"])]
        return sorted(set(named) | (set(self.clip_failures) if self.require_clips else set()))

    def abort_episode(self) -> None:
        """An episode that did not start (combat reset timed out): nothing to
        stop, the room's recording goes on (review)."""

    def start_episode(self, index: int) -> None:
        self._t0 = time.time()

    def end_episode(self, record: dict) -> None:
        if self._visit is not None:
            record["clip"] = self._rel(self._visit["path"])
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
        """Stop the capture and join the last clips. Never raises for a broken
        clip (it runs in the cleanup before the speed is restored); a Ctrl-C
        during the stop gets one bounded retry, so ffmpeg is not left running
        (review)."""
        self._close(time.time(), partial=True)
        self._stopping = True
        if self._capture is not None:
            try:
                self._capture.stop()
            except KeyboardInterrupt:
                self._capture.stop()
                raise
        try:
            require, self.require_clips = self.require_clips, False
            try:
                self.poll()
            finally:
                self.require_clips = require
        except Exception as e:  # noqa: BLE001 - cleanup must go on (rule 6)
            print("could not finish the last room clips:", e, flush=True)
