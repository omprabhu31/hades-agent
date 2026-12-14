"""Compare estimated camera rectangles with hand-labelled room clip frames."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import subprocess
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.camera_view import half_extents


# Session 071 fixture from docs/knowledge/lightning_warnings.md.
FURY_ROOMS = {"A_Boss01", "A_Boss02", "A_Boss03"}
LOG_TIME = re.compile(rb'^\s*\{\s*"t"\s*:\s*([0-9]+(?:\.[0-9]+)?)')


@dataclass
class View:
    source: str
    x: float
    y: float
    half_width: float
    half_height: float

    def contains(self, x: float, y: float) -> bool:
        return abs(x - self.x) <= self.half_width and abs(y - self.y) <= self.half_height


def estimate_view(obs, camera, offset=(0.0, 0.0)):
    """Return a model of the world rectangle and its source or failure reason."""
    hero = obs.get("hero", {})
    position = camera.get("position")
    width, height = camera.get("width", 1920), camera.get("height", 1080)
    zoom = camera.get("zoom")
    request = camera[position] if position in ("lock", "pan") else None
    if request is not None:
        # The bridge records game time. Duration defaults to the Well's
        # current settling assumption when a script omits it.
        if camera["time"] - request["time"] < request.get("Duration", 0.3):
            return None, "camera transition in progress"
    if not camera:
        room = obs.get("room", {}).get("name")
        if room in FURY_ROOMS:
            centre, zoom, source = hero, 0.9, "legacy Fury hero-centred fixture"
        else:
            bounds = half_extents(room)
            if bounds is None:
                return None, "legacy log without a room calibration"
            if hero.get("x") is None or hero.get("y") is None:
                return None, "centre has no world location"
            return View("footage-calibrated ordinary combat",
                        hero["x"] + offset[0], hero["y"] + offset[1], *bounds), None
    else:
        hero_id = camera.get("heroId")
        ids = request.get("Ids", [request.get("Id")]) if request is not None else []
        if camera.get("trackingPlayer") is True:
            centre, source = hero, "engine hero tracking"
            if hero_id is None or ids != [hero_id]:
                request = None
        elif request is not None:
            targets = camera.get("targets", [])
            if len(ids) != 1 or len(targets) != 1 or targets[0]["id"] != ids[0]:
                return None, "camera target unresolved or multiple targets"
            centre = targets[0]
            target = "hero" if ids[0] == hero_id else "object"
            source = f"{position} on {target} {ids[0]}"
        else:
            return None, "camera centre unresolved"
    if zoom is None or zoom <= 0:
        return None, "engine zoom unavailable"
    if centre.get("x") is None or centre.get("y") is None:
        return None, "centre has no world location"
    request = request or {}
    x = centre["x"] + request.get("OffsetX", 0) + offset[0]
    y = centre["y"] + request.get("OffsetY", 0) + offset[1]
    return View(source, x, y,
                width / (2 * zoom), height / (2 * zoom)), None


def sample_log(log, room, targets, tolerance):
    """Match the nearest timed in-room observation to each requested wall time."""
    matches = {}
    earliest, latest = min(targets) - tolerance, max(targets) + tolerance
    with log.open("rb") as stream:
        for line in stream:
            # The bridge logger writes t first. Skip parsing large old rows.
            prefix = LOG_TIME.match(line)
            try:
                row = None
                if prefix:
                    timestamp = float(prefix[1])
                else:
                    row = json.loads(line)
                    timestamp = row["t"]
                if timestamp < earliest:
                    continue
                if timestamp > latest:
                    break
                if row is None:
                    row = json.loads(line)
            except (KeyError, ValueError):
                continue
            if row["k"] != "obs" or row["d"]["obs"].get("room", {}).get("name") != room:
                continue
            for target in targets:
                delta = abs(timestamp - target)
                if delta <= tolerance and (target not in matches or delta < abs(matches[target]["t"] - target)):
                    matches[target] = row
    return matches


def enemy_checks(obs, view, labels):
    """Score annotated enemy centres and retain unlabelled rows for inspection."""
    rows = []
    for enemy in obs.get("enemies", []):
        key = str(enemy["id"])
        row = {name: enemy.get(name) for name in ("id", "name", "x", "y")}
        expected = None
        if view and row["x"] is not None and row["y"] is not None:
            expected = view.contains(row["x"], row["y"])
        actual = labels.get(key)
        row.update(centre_in_view=expected, clip_visible=actual,
                   agrees=None if actual is None or expected is None else expected == actual)
        rows.append(row)
    return rows


def check_samples(clip, log, samples, offset, tolerance, centre_offset, labels, frame_dir):
    wall_times = [clip["start"] + time - offset for time in samples]
    matches = sample_log(log, clip["room"], wall_times, tolerance)
    for index, (media_time, wall_time) in enumerate(zip(samples, wall_times), start=1):
        result = {"media_s": media_time}
        if frame_dir:
            frame = frame_dir / f"sample_{index:03d}.png"
            # ffmpeg can exit successfully without producing a frame at EOF.
            frame.unlink(missing_ok=True)
            subprocess.run(
                ["ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1",
                 "-ss", str(media_time), "-i", str(clip["path"]), "-frames:v", "1",
                 "-threads", "1", str(frame)],
                check=True,
            )
            if not frame.is_file():
                raise ValueError(f"no video frame at {media_time:g} s")
            result["image"] = str(frame)
        row = matches.get(wall_time)
        if row is None:
            yield dict(result, unavailable="no in-room observation within alignment tolerance")
            continue
        obs, info = row["d"]["obs"], row["d"].get("info")
        info = info if isinstance(info, dict) else {}
        camera = info.get("camera", {})
        view, reason = estimate_view(obs, camera, centre_offset)
        checks = enemy_checks(obs, view, labels.get(media_time, {}))
        result.update(frame=row["f"], alignment_delta_s=round(row["t"] - wall_time, 3),
                      speed=row["d"].get("speed"), view=vars(view) if view else None,
                      unavailable=reason, enemies=checks)
        if camera:
            result["camera"] = camera
        elif view and clip["room"] in FURY_ROOMS:
            hero = obs["hero"]
            gate = View("legacy Fury lightning inset", hero["x"], hero["y"], 910, 450)
            result["lightning_fixture"] = [
                {"kind": warning["kind"], "x": warning["x"], "y": warning["y"],
                 "in_legacy_inset": gate.contains(warning["x"], warning["y"])}
                for warning in info.get("groundWarnings", [])
                if warning["kind"].startswith("HarpyLightning")
            ]
        result["unmatched_label_ids"] = sorted(
            labels.get(media_time, {}).keys() - {str(enemy["id"]) for enemy in checks})
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="run directory containing clips.jsonl")
    parser.add_argument("--clip", required=True, help="clip stem, e.g. room_0024")
    parser.add_argument("--log", type=Path, help="override the bridge JSONL path in meta.json")
    parser.add_argument("--sample", type=float, action="append", required=True,
                        help="clip media seconds to inspect (repeatable)")
    parser.add_argument("--offset", type=float, required=True,
                        help="media time minus log seconds since the clip record started")
    parser.add_argument("--tolerance", type=float, default=0.1, help="maximum log match error in seconds")
    parser.add_argument("--centre-offset", nargs=2, type=float, default=(0, 0), metavar=("X", "Y"),
                        help="candidate correction in world units")
    parser.add_argument("--frames-dir", type=Path, help="extract sampled PNGs here using ffmpeg")
    parser.add_argument("--labels", type=Path, help='JSON such as {"48.467": {"7": true}}')
    args = parser.parse_args()

    try:
        timing = [*args.sample, args.offset, args.tolerance, *args.centre_offset]
        if not all(map(math.isfinite, timing)) or min(args.sample) < 0 or args.tolerance < 0:
            raise ValueError("use finite times and non-negative samples and tolerance")
        with (args.run / "clips.jsonl").open() as manifest:
            clips = [json.loads(line) for line in manifest]
        clip = next((row for row in clips if Path(row["clip"]).stem == args.clip and row["ok"]), None)
        if clip is None:
            raise ValueError(f"no completed clip record for {args.clip}")
        clip["path"] = args.run / clip["clip"]
        if not clip["path"].is_file():
            raise ValueError(f"clip file missing: {clip['path']}")
        if args.log is None:
            meta = json.loads((args.run / "meta.json").read_text())
            bridge_log = meta.get("bridge_log") if isinstance(meta, dict) else None
            if not isinstance(bridge_log, str) or not bridge_log.strip():
                raise ValueError("meta.json has no bridge_log path; pass --log")
            args.log = Path(bridge_log)
        labels = {}
        if args.labels:
            labels = {float(time): rows for time, rows in json.loads(args.labels.read_text()).items()}
            if labels.keys() - set(args.sample) or any(
                not isinstance(rows, dict) or any(type(v) is not bool for v in rows.values())
                for rows in labels.values()
            ):
                raise ValueError("labels must map requested media times to enemy IDs and booleans")
        if args.frames_dir:
            args.frames_dir.mkdir(parents=True, exist_ok=True)
        print(json.dumps({"clip": str(clip["path"]), "log": str(args.log), "offset_s": args.offset,
                          "partial": clip.get("partial"), "gap": clip.get("gap"),
                          "model": "base zoom and target estimate; dynamic zoom and clamp unmodelled"}))
        results = list(check_samples(clip, args.log, args.sample, args.offset, args.tolerance,
                                     args.centre_offset, labels, args.frames_dir))
        for result in results:
            print(json.dumps(result))
        agreements = [enemy["agrees"] for result in results for enemy in result.get("enemies", [])
                      if enemy["agrees"] is not None]
        print(json.dumps({"samples_with_view": sum(bool(row.get("view")) for row in results),
                          "checked_labels": len(agreements), "disagreements": agreements.count(False)}))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
