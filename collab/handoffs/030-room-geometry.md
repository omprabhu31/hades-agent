# 030: Room geometry for path planning
Status: OPEN
Owner: Codex (research and parser)

## Goal
Find out whether the walls, pillars, tables, pits and gaps of each Hades room can be read offline from the game's own room files, and if so, write a parser that turns one room into a walkability description the macro can plan walks on (including where a dash crosses a gap). The user, watching runs on 2026-11-28, called the out-of-combat pathfinding "rather atrocious" round walls, corners, stones and tables, and noted that gap dashes are used in combat but not after it.

## Context
- Today the macro (`agent/macro/driver.py` `walk_to`, `walk_planned`, `take_door`; `agent/macro/walkgraph.py`) has no wall map. It walks straight, sidesteps on a stall, tries a few dashes (Tartarus only), ring points round the door and routes recorded from earlier successful exits (`runtime/door_routes.json`, walk graph and trails from logged positions). `docs/plan.md` "Room geometry" notes that no script exposes a walkability map and that `IsLocationBlocked` takes an object id, not a point. `docs/engine_cfuncs.txt` lists the engine functions scripts can call.
- Room files: `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Maps/<Room>.map_text` (JSON: thing groups only, no positions) and `.../Content/macOS/Maps/<Room>.thing_bin` (binary; likely the placed obstacles with positions, scale, angle and collision geometry). Obstacle definitions (names, collision shapes or `Points`) may be in `.../Content/Game/Obstacles/*.sjson`.
- Ground truth to check against, from our own logs (read-only): `runtime/logs/live0*.jsonl` (one JSON object per line; obs lines are `{"k": "obs", "d": {"obs": {"hero": {"x", "y"}, "doors": [...], "room": {"name"}}}}`; files are 0.3-1.7 GB, so stream them and keep memory well under 4 GB). Hero positions should never lie inside a solid obstacle; door positions should match door objects in the file. Rooms where the agent got stuck: A_Combat08A (door across a gap), A_Combat07, A_Combat24.
- Rule 5 (visible information only): walls, pillars, pits and gaps are drawn on screen, so their static geometry may be policy input. Hidden values (spawn points not yet used, scripted triggers, reward tables) must not be.

## Scope
- May create: `scripts/room_geometry.py` (parser and a CLI that writes `runtime/geometry/<Room>.json` and, optionally, a PNG preview under `runtime/geometry/`), `tests/test_room_geometry.py` (on small synthetic byte strings built in the test, never on game files), and a findings note `docs/knowledge/room_geometry.md`.
- Must not touch: anything else in the repo; the game install (read only); save files; `collab/STATUS.md`. No game launch, no input to the game, no network.
- Never commit or copy game files or data derived wholesale from them (rule 9: `runtime/` is git-ignored; keep extracted geometry there). Quote game files only as short cited excerpts.
- No new dependencies unless pinned in `environment.yml` and justified in the report.

## Acceptance criteria
1. `docs/knowledge/room_geometry.md` answers, with evidence (byte offsets, field names, worked examples): what `thing_bin` holds; how a placed obstacle's position, angle, scale and collision shape are found; which obstacle kinds block walking, which are pits or gaps (dashable), and how the game marks them; coordinate units and axes compared with the bridge's hero x/y.
2. If parseable: `python -m scripts.room_geometry A_Combat08A` writes `runtime/geometry/A_Combat08A.json` with blocking polygons (and gap polygons if distinguishable) in bridge world coordinates, and a preview PNG with the logged hero positions of that room overlaid. Report the share of logged hero positions (all rooms in live029 and live030) that fall inside a blocking polygon (expect near 0) and the door match.
3. If not parseable, say exactly where it fails and propose the next best route (engine probes from the mod, learning from logged positions, or a screen channel), with costs.
4. `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests` clean. Do not commit; the lead reviews and commits.

## Report

- Added [the offline parser and CLI](../../scripts/room_geometry.py), [seven synthetic tests](../../tests/test_room_geometry.py) and [the findings note](../../docs/knowledge/room_geometry.md). The CLI read all 169 installed SGB1 maps in an offline format sweep. Eight legacy maps require a separate decoder. A_Combat08A exports 288 blocking candidates and zero identifiable short gap proxies. Its JSON and hero/door preview are under the ignored `runtime/geometry/` directory.
- Ran `/opt/miniconda3/bin/conda run -n hades python -m scripts.room_geometry A_Combat08A` and the same command with `--audit`. Checked the JSON, opened the preview and decoded the PNG with `ffmpeg`. The audit streamed 335,200 hero samples across 31 rooms, with 124,092,416 bytes maximum resident memory. Raw overlaps were 31,652 (9.44%). After alignment by visible doors, 16,224 (4.84%) remained. Of 106 distinct log/room/door/position tuples, 50 matched directly, 43 were consistent with reflection and 13 had no placement ID. A_Combat08A door 430012 matches directly in both logs and has a reflected observation in live030.
- Ran `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests`. The final checkout passed all 480 tests and Pyflakes. An earlier shared-checkout snapshot failed the unrelated 3× sidestep regression, including on an isolated rerun of that test. The suite passed after the separate macro change landed.
- Open for the lead: collisions are static candidates and the residual overlap exceeds the near-zero target. A_Combat08A's observed dash crossing has no proven polygon marker. Confirm visible footprints and learn directed dash edges from observed traversals before using geometry in the macro. No game, save or runtime integration changes were made.
