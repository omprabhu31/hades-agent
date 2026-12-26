# 233: no dodge turns on an enemy out of the picture
Status: DONE (merged)
Owner: Claude (lead)
## Goal
Hard rule 5. The shared scorer of dodges (`_evade_ranged`) takes its aim, its way out and its targets from the nearest enemies, whether they are in the picture or not. 229 closed this in the two rooms with Theseus and Asterius and left the others open.
## Context
- `CueView.lost_sight` asks whether an enemy's cues can be read. That box is narrower than the picture, and using it here in all rooms broke two tuned dodges whose enemy stands in the picture near its edge.
- The bridge sends the picture itself (`obs.view`).
## The change
- `agent/env/camera_view.py`: `CueView.off_screen(id)`: the enemy's place is more than 165 units outside the picture, 200 below it (a body stands above its place; with the error of the picture's centre from 166). Without the bridge's picture the answer is no, as nothing is known.
- `agent/policy/heuristic.py`: `_evade_ranged` leaves those out in every room; in the two boss rooms `lost_sight` stays. With no target left the aim falls back to where he last saw Megaera; that place is now forgotten with the room and not renewed while she is out of the picture.
## Checks
- **Replay** of live111 (`runtime/analysis/233/cmp.sh`): 6 of 23,240 decisions differ.
- Tests in `tests/test_camera_view.py` and `tests/test_sword_shades.py`; the second fails without the change. Suite in three parts: 1,495 passed; 1,382 passed, 10 skipped, 1 xfailed; 1,210 passed; pyflakes clean.
## Review (Antigravity; Claude for Codex: both merge after fixes)
Taken and tested, not re-reviewed: the escape from lava turned away from the nearest enemy, seen or not; Megaera's place (above) and the larger allowance at the bottom. Not taken: without a picture from the bridge (camera moves) nothing is filtered.
## Open
Walking towards an enemy out of the picture uses its present place, in all rooms; `enemy_view` passes enemies up to 250 units outside. A player would go by where they last saw them. Not judged here. Megaera's running volley is scored from her present place, also out of the picture; so are a Doomstone's volley and the Bombers' tracks.
