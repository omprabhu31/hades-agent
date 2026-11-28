"""Build walking routes to exit doors from logged successful exits.

The macro walker has no path planner. When the straight walk to a door fails,
`Macro.take_door` falls back to a route the hero actually walked to that door
earlier. This script scans bridge logs, finds every room exit through a lit
door, keeps the hero's path over the last seconds before leaving, thins it to
points about `--spacing` apart and writes the shortest route per room and door
to runtime/door_routes.json (git-ignored, derived from logs).

Positions are the hero's own on-screen path, so this is visible map knowledge,
not hidden state.

    python -m scripts.build_door_routes runtime/logs/live025.jsonl runtime/logs/live025b.jsonl
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from agent.env.observations import visible_hud
from agent.macro import walkgraph

ROOT = Path(__file__).resolve().parents[1]
# Walking covers ~27 units per 0.05 s frame, up to ~55 with speed boons
# (Hyper Sprint, review); a dash 70-95 (300-400 in 0.21 s).
WALK_UNITS_PER_FRAME = 62.0
OUT = ROOT / "runtime" / "door_routes.json"


def door_key(room: str, x: float, y: float) -> str:
    return f"{room}|{round(x, -1):.0f}|{round(y, -1):.0f}"


def thin(path: list[tuple[float, float]], spacing: float) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for point in path:
        if not out or math.hypot(point[0] - out[-1][0], point[1] - out[-1][1]) >= spacing:
            out.append(point)
    return out


def routes_from_log(path: Path, seconds: float, spacing: float, graphs: dict | None = None,
                    trails: dict | None = None) -> dict[str, list[tuple[float, float]]]:
    """Map door key -> thinned path for each exit seen in one log; also adds
    every stay's hero path to graphs[room] (walk graph edges)."""
    found: dict[str, list[tuple[float, float]]] = {}
    room, trail, doors, stay = None, [], [], []
    last_frame, last_position, last_hp = None, None, None
    with path.open() as handle:
        for line in handle:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get("k") != "obs":
                continue
            obs = (message.get("d") or {}).get("obs")
            if not isinstance(obs, dict):
                continue
            name = (obs.get("room") or {}).get("name")
            if not name:
                continue  # loading frames have no room
            if name != room:
                if graphs is not None and room and stay:
                    walkgraph.add_path(graphs.setdefault(room, {}), stay)
                if trails is not None and room and stay:
                    walkgraph.add_trail(trails.setdefault(room, []), stay)
                if room and trail and doors:
                    hx, hy = trail[-1][1], trail[-1][2]
                    door = min(doors, key=lambda d: math.hypot(d["x"] - hx, d["y"] - hy))
                    if math.hypot(door["x"] - hx, door["y"] - hy) < 300:
                        t_end = trail[-1][0]
                        recent = [(x, y) for t, x, y in trail if t_end - t <= seconds]
                        found[door_key(room, door["x"], door["y"])] = thin(recent, spacing)
                room, trail, doors, stay = name, [], [], []
            hero = obs.get("hero") or {}
            if hero.get("x") is None or hero.get("y") is None:
                continue
            # Only walking makes a link or a trail: break where the visible
            # motion is faster than walking (a dash or knockback, e.g. across
            # A_Combat08A's gap), where the visible HP bar drops, and at gaps
            # in the log. Visible information only (review: not the ledger).
            frame = message.get("f")
            position = (float(hero["x"]), float(hero["y"]))
            hp = visible_hud(obs).get("hp")
            gap = last_frame is not None and frame is not None and frame - last_frame > 3
            fast = (last_position is not None and frame is not None and last_frame is not None and frame > last_frame
                    and math.dist(position, last_position) / (frame - last_frame) > WALK_UNITS_PER_FRAME)
            hurt = hp is not None and last_hp is not None and hp < last_hp
            last_frame, last_position, last_hp = frame, position, hp
            if (gap or fast or hurt) and stay and stay[-1] is not None:
                stay.append(None)
            stay.append((float(hero["x"]), float(hero["y"])))
            lit = [d for d in obs.get("doors") or [] if d.get("lit")]
            if lit:
                doors = lit
                trail.append((message.get("t", 0.0), float(hero["x"]), float(hero["y"])))
    # The last room of the log (a death or a stop) is floor walked too (review 028).
    if graphs is not None and room and stay:
        walkgraph.add_path(graphs.setdefault(room, {}), stay)
    if trails is not None and room and stay:
        walkgraph.add_trail(trails.setdefault(room, []), stay)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--seconds", type=float, default=12.0, help="path length kept before each exit (wall time)")
    parser.add_argument("--spacing", type=float, default=200.0)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    routes: dict[str, list] = json.loads(args.out.read_text()) if args.out.exists() else {}
    graphs: dict = {}
    trails: dict = {}
    for log in args.logs:
        for key, route in routes_from_log(log, args.seconds, args.spacing, graphs, trails).items():
            if len(route) >= 2 and (key not in routes or len(route) < len(routes[key])):
                routes[key] = [[round(x, 1), round(y, 1)] for x, y in route]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(routes, indent=1, sort_keys=True))
    print(f"{len(routes)} door routes -> {args.out}")
    graph_out = args.out.with_name("walk_graphs.json")
    graph_out.write_text(json.dumps(walkgraph.to_json(graphs)))
    print(f"{len(graphs)} room walk graphs -> {graph_out}")
    trail_out = args.out.with_name("walk_trails.json")
    trail_out.write_text(json.dumps(trails))
    print(f"{sum(len(t) for t in trails.values())} walked trails in {len(trails)} rooms -> {trail_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
