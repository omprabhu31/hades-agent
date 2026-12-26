"""Build the local Asphodel bank cache after rebuilding the room geometry.

Run from the checkout with python -m scripts.build_lava_ways.
"""
import json

from agent.macro import planner
from agent.policy.lava_ways import build_atlas, cache_key


def main():
    directory = planner.GEOMETRY_DIR.parent / "analysis" / "262" / "lava-ways"
    directory.mkdir(parents=True, exist_ok=True)
    for source in sorted(planner.GEOMETRY_DIR.glob("B_*.json")):
        key = cache_key(source)
        grid = planner.load(source.stem)
        if grid is None or not grid.lava_ids:
            continue
        rows, links = build_atlas(grid)
        if key != cache_key(source):
            raise RuntimeError(f"Geometry changed while building {source.name}")
        temporary = directory / f"{source.stem}.tmp"
        temporary.write_text(json.dumps({"key": key, "rows": rows, "links": links},
                                        separators=(",", ":")))
        temporary.replace(directory / source.name)
        print(source.stem, sum(map(len, links.values())), flush=True)


if __name__ == "__main__":
    main()
