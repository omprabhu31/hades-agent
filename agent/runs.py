"""Per-run records: parameters, results and a video clip of every episode.

Every training or evaluation run gets its own directory, runs/<stamp>-<name>/:
  meta.json            command, all configs, seed, date, hardware, git state,
                       game build, mod hash, bridge log path
  code.tar.gz          snapshot of agent/, scripts/, mod/ as run (no git history yet)
  episodes.jsonl       one line per episode with outcome and metrics
  rescues.jsonl        unscored heuristic attempts after learned step limits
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


class ClipError(RuntimeError):
    """A room clip a clip-requiring run needs did not check out."""


def probe_video(path: Path, strict: bool = False, min_seconds: float = 0.0) -> bool:
    """The file holds a video stream at least `min_seconds` long (ffprobe).
    A probe that errors or times out fails; with no ffprobe installed only
    `strict` runs fail (review)."""
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_type:format=duration", "-of", "default=noprint_wrappers=1", str(path)],
                           capture_output=True, text=True, timeout=20, start_new_session=True)
    except subprocess.TimeoutExpired:
        return False
    except OSError:
        return not strict
    if r.returncode != 0 or r.stderr.strip() or "codec_type=video" not in r.stdout:
        return False
    try:
        duration = float(r.stdout.split("duration=")[1].split()[0])
    except (IndexError, ValueError):
        return min_seconds <= 0
    return duration >= min_seconds


def join_segments(segments: list[Path], out: Path) -> bool:
    """Concatenate finished segments into one clip without re-encoding. Any
    error output fails the join, even with exit status 0 (review: a truncated
    segment was skipped with a 0 exit and the clip came out short)."""
    if not segments:
        return False
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{seg}'\n" for seg in segments))
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                            "-i", str(listing), "-c", "copy", str(out)], capture_output=True, timeout=60,
                           start_new_session=True)  # a terminal Ctrl-C must not cut the join (review)
        return r.returncode == 0 and not r.stderr.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False
    finally:
        listing.unlink(missing_ok=True)


class SegmentCapture:
    """Records the screen with ffmpeg for the whole run, in SEGMENT_S pieces
    named by the epoch second they start (no time zone or DST; one folder per
    capture, so a restart never mixes names).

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
             str(self.folder / "%s.mp4")],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            # Its own session: a terminal Ctrl-C reaches the runner, which
            # then stops the capture cleanly, not ffmpeg mid-segment (review).
            start_new_session=True)

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if self.proc is None:
            return
        deadline = time.monotonic() + 10
        interrupted = None
        try:
            self.proc.communicate(b"q", timeout=10)  # 'q' lets ffmpeg finish the last segment
        except (subprocess.TimeoutExpired, ValueError, OSError):
            pass
        except KeyboardInterrupt as e:
            # A Ctrl-C during the stop: make sure ffmpeg (in its own session)
            # has the 'q', which the interrupt may have pre-empted, then give
            # it the rest of its grace period to finish the segment rather
            # than killing it mid-write (review).
            interrupted = e
            try:
                stdin = getattr(self.proc, "stdin", None)
                if stdin is not None and not stdin.closed:
                    stdin.write(b"q")
                    stdin.close()
            except (OSError, ValueError):
                pass
            try:
                self.proc.wait(timeout=max(0.0, deadline - time.monotonic()))
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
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
        if interrupted is not None:
            raise interrupted

    def segments(self) -> list[tuple[float, Path]]:
        """(start epoch time, path), oldest first."""
        rows = []
        for path in self.folder.glob("*.mp4"):
            if path.stem.isdigit():
                rows.append((float(path.stem), path))
        return sorted(rows)

    def wait_footage(self, timeout: float = 3.0) -> bool:
        """Wait until the first segment holds data: capture starts about 1 s
        after ffmpeg (measured), and the first input must be on the clip."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if any(path.stat().st_size > 0 for _, path in self.segments()):
                return True
            time.sleep(0.1)
        return False


def episode_interrupted(episode: dict) -> bool:
    return episode.get("interrupted") is True or episode.get("outcome") == "interrupted"


def episode_input_lost(episode: dict) -> bool:
    return bool(episode.get("input_lost")) or episode.get("outcome") == "input_lost"


def episode_excluded(episode: dict) -> bool:
    return episode_input_lost(episode) or episode_interrupted(episode)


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
        self._captures: list = []  # every capture of the run, one folder each
        self._jobs: list = []  # (visit, future, segment paths) of joins in progress
        self._unraised: list[str] = []  # broken clips not yet reported by poll()
        self._worker = None  # one thread joins clips, off the input loop (review)
        self._visit: dict | None = None  # the visit being recorded: index, room, start, path
        self._pending: list[dict] = []  # visits over, waiting for their last segment to close
        self._door_at: float | None = None  # last door use in the current visit, not yet confirmed
        self._door_gap = False  # the capture restarted after that door use: the next visit has a hole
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
            # ffmpeg died mid-run: the visits it covered have a hole, and so
            # does the visit a pending door press will open (review).
            for visit in ([self._visit] if self._visit else []) + self._pending:
                visit["gap"] = True
            if self._door_at is not None:
                self._door_gap = True
            self._capture = None
        if self._capture is None:
            self._capture = SegmentCapture(self.dir / "clips" / "segments" / f"g{len(self._captures) + 1}")
            self._captures.append(self._capture)
            self._capture.start()

    def start_capture(self) -> None:
        """Start the run's capture before anything happens, and wait until it
        records (review: the House exit and the first chamber's entry were
        before the first footage)."""
        self._ensure_capture()
        if self._capture is not None and hasattr(self._capture, "wait_footage"):
            if not self._capture.wait_footage() and self.require_clips:
                # No footage before the first input: the first room's entry
                # would be missing from its clip (review).
                raise ClipError(f"The screen capture recorded nothing in {self.dir}")

    def _open(self, room: str | None, at: float) -> None:
        self._visits += 1
        self._visit = {"index": self._visits, "room": room, "start": at, "gap": self._door_gap,
                       "path": self.dir / "clips" / f"room_{self._visits:04d}.mp4"}
        self._door_gap = False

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
        """A door (or the House exit) is about to be used: remember when. The
        split itself waits for the next room (start_visit), as the press may
        not take; a later press replaces this one."""
        # The press is recorded only once the running capture has footage, so
        # a capture that just restarted cannot miss it; the caller presses
        # after this returns (review: a retry cleared the gap one second
        # before the new capture recorded anything).
        ready = True
        if self._capture is not None and hasattr(self._capture, "wait_footage"):
            ready = self._capture.wait_footage()
        self._door_at = time.time()
        self._door_gap = not ready

    def end_visit(self, partial: bool = False) -> None:
        """The visit is over without a new room (the House after a death, or
        the end of the run when `partial`)."""
        self._door_at, self._door_gap = None, False
        self._close(time.time(), partial)
        self.poll()

    def _segments(self) -> list[tuple[float, Path]]:
        rows = []
        for capture in self._captures:
            rows.extend(capture.segments())
        return sorted(rows)

    def poll(self) -> None:
        """Hand finished visits whose footage is complete (a segment starting
        after their end exists, or the capture has stopped) to the join
        worker, and record joins that are done. Raises ClipError for a broken
        clip when clips are required."""
        if self._capture is not None and not self._capture.alive() and not self._stopping:
            self._ensure_capture()
        segments = self._segments()
        waiting = []
        for visit in self._pending:
            closed = (self._capture is None or self._stopping
                      or any(start > visit["end"] + SEGMENT_S for start, _ in segments))
            if closed:
                self._submit(visit, segments)
            else:
                waiting.append(visit)
        self._pending = waiting
        self._collect(wait=False)
        self._prune()
        if self._unraised and self.require_clips:
            first, self._unraised = self._unraised[0], []
            raise ClipError(f"Room clip {first} is broken in {self.dir}")

    def _submit(self, visit: dict, segments: list[tuple[float, Path]]) -> None:
        # A segment holds [its start, the next one's start); keep those that
        # overlap the visit, with a segment of slack either side.
        chosen = []
        for i, (start, path) in enumerate(segments):
            end = segments[i + 1][0] if i + 1 < len(segments) else math.inf
            if end >= visit["start"] - SEGMENT_S and start <= visit["end"] + SEGMENT_S:
                chosen.append(path)
        # The clip must cover the visit, less the slack the first segment's
        # late start and the segment grain allow (review: a truncated join
        # passed for a visit 2 s longer than the clip).
        need = max(0.0, visit["end"] - visit["start"] - 2 * SEGMENT_S)
        strict = self.require_clips

        def work(chosen=chosen, out=visit["path"], gap=visit.get("gap")):
            return (not gap and join_segments(chosen, out) and probe_video(out, strict=strict, min_seconds=need))

        if self._worker is None:
            from concurrent.futures import ThreadPoolExecutor
            self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clip-join")
        self._jobs.append((visit, self._worker.submit(work), chosen))

    def _collect(self, wait: bool) -> list[str]:
        """Record finished joins; with `wait`, all of them. Returns the
        clips that failed."""
        failed, still = [], []
        for visit, future, chosen in self._jobs:
            if not wait and not future.done():
                still.append((visit, future, chosen))
                continue
            try:
                ok = bool(future.result(timeout=120))
            except Exception:  # noqa: BLE001 - a join that crashed or hung is a broken clip
                ok = False
            rel = self._rel(visit["path"])
            self.verified[rel] = ok
            if not ok:
                self.clip_failures.append(rel)
                self._unraised.append(rel)
                failed.append(rel)
            with open(self.dir / "clips.jsonl", "a") as f:
                f.write(json.dumps({"clip": rel, "room": visit["room"], "start": round(visit["start"], 2),
                                    "end": round(visit["end"], 2), "ok": ok, "partial": visit.get("partial", False),
                                    "gap": visit.get("gap", False), "segments": len(chosen),
                                    "time": datetime.now(timezone.utc).isoformat()}) + "\n")
        self._jobs = still
        return failed

    def wait_joins(self) -> list[str]:
        """Finish every join in progress (tests and close)."""
        return self._collect(wait=True)

    def _rel(self, path: Path) -> str:
        return str(path.relative_to(self.dir))

    def _prune(self) -> None:
        """Delete segments no visit, join or pending door press can still need."""
        if not self._captures:
            return
        starts = [v["start"] for v in ([self._visit] if self._visit else []) + self._pending]
        if self._door_at is not None:
            starts.append(self._door_at)  # the House exit: kept until the first room is seen (review)
        keep_from = min(starts, default=time.time()) - 2 * SEGMENT_S
        in_use = {path for _, _, chosen in self._jobs for path in chosen}
        segments = self._segments()
        for i, (start, path) in enumerate(segments[:-1]):  # never the one being written
            if segments[i + 1][0] < keep_from and path not in in_use:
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

    def record_rescue(self, record: dict, outcome: str) -> None:
        # The scored episode was already written before the PPO update.
        # Replace the log atomically so it always has one row per episode.
        fields = {"rescued": True, "rescue_outcome": outcome}
        path = self.dir / "episodes.jsonl"
        pending = path.with_suffix(".tmp")
        with pending.open("w") as handle:
            for episode in self.episodes:
                handle.write(json.dumps({**episode, **fields} if episode is record else episode) + "\n")
        pending.replace(path)
        record.update(fields)
        self.write_summary()

    def write_summary(self) -> None:
        eps = [e for e in self.episodes if not episode_excluded(e)]
        n = len(eps)

        def mean(key):
            vals = [e[key] for e in eps if isinstance(e.get(key), (int, float))]
            return round(sum(vals) / len(vals), 3) if vals else None

        summary = {
            "episodes": len(self.episodes),
            "excluded": len(self.episodes) - n,
            "input_lost": sum(episode_input_lost(e) for e in self.episodes),
            "interrupted": sum(episode_interrupted(e) for e in self.episodes),
            "rescued": sum(e.get("rescued", False) for e in self.episodes),
            "cleared": sum(e.get("outcome") == "cleared" for e in eps),
            "deaths": sum(e.get("outcome") == "dead" for e in eps),
            "clear_rate": round(sum(e.get("outcome") == "cleared" for e in eps) / n, 3) if n else None,
            "mean_return": mean("return"), "mean_damage_dealt": mean("damage_dealt"),
            "mean_damage_taken": mean("damage_taken"), "mean_game_seconds": mean("game_seconds"),
            "mean_kills": mean("kills"), "updated": datetime.now(timezone.utc).isoformat(),
        }
        (self.dir / "summary.json").write_text(json.dumps(summary, indent=1))

    def close(self) -> None:
        """Stop the capture and finish every clip. Never raises for a broken
        clip (it runs in the cleanup before the speed is restored; failures
        are in clip_failures and clips.jsonl). A Ctrl-C during it is held
        until the clips are finished, then raised (review)."""
        interrupted = None
        self._close(time.time(), partial=True)
        self._stopping = True
        if self._capture is not None:
            try:
                self._capture.stop()
            except KeyboardInterrupt as e:
                interrupted = e
                self._capture.stop()
            if (getattr(self._capture, "returncode", 0) or 0) not in (0, 255):
                # ffmpeg ended abnormally: its last segments may be cut short.
                for visit in self._pending:
                    visit["gap"] = True
        for _ in range(2):
            try:
                try:
                    self.poll()
                except ClipError:
                    pass
                self.wait_joins()
                break
            except KeyboardInterrupt as e:
                interrupted = interrupted or e
        if self._worker is not None:
            self._worker.shutdown(wait=False)
        if interrupted is not None:
            raise interrupted
