# 377: Characters are known only where he sees them
Status: REVIEWED (two Claude sessions and a fresh Codex session; all findings taken); live check open
Owner: Codex
## Goal
In Tartarus, Asphodel and Elysium the agent acts only on characters (story rooms, Thanatos after his contest) that a person could see or has seen, and still finds them and gets out of their rooms.
## Context
- Hard rule 5 of `AGENTS.md`: visible information only. Found by two reviews of 374. `mod/AgentBridge.lua`, `Sections.runCharacters`: only the Temple and the surface (`pictureOnly`) check that a character is in the picture; elsewhere `obs.npcs` holds his place wherever he is.
- After a contest Thanatos teleports up to 2,244 units away (`runtime/analysis/374/report.md`, table of five contests), and the runner walks straight to him. His room stays locked until the hero comes near him.
- Python already has the tests for what is seen: `agent/macro/styx.py` `visible_characters`, `in_picture` (a narrow inset), and `cue_box(None, view)` in `agent/env/lightning.py` (to near the picture's edge), as 374 uses it. In live137 Thanatos was drawn 917 units from the middle of a picture that reaches 1,129: inside the wide box, outside the inset.
- What a person does: remembers where he last saw the character, sees him go, and walks round the room to look for him.
## Wanted
1. How often, in recorded sessions, was a character approached who had not been in the picture yet, by room and distance? (live131 to live136 are enough.)
2. A rule: a character counts from the first look at which he is in the picture (wide box) or has a drawn prompt; then his last seen place is remembered for the visit; a remembered place that comes into the picture without him is dropped.
3. A search when an exit waits on a character nobody has seen or whose place was dropped: known places of the room on its map, nearest first, in reach, bounded in time, under the existing guards and the room watchdog. No hidden position may choose the search's direction.
4. The filter in Python for every reader of `obs.npcs`, and in the mod so that the rows are not sent at all.
5. Replays: story rooms and contests of the recorded sessions still get their approach; the added time.
## Scope
`mod/AgentBridge.lua` (`runCharacters` only), `agent/macro/`, the runner's story and locked-room branch, tests. Not the game, the saves, the installed mod, other handoffs.
## Acceptance criteria
Tests that fail on the old code; `pyflakes scripts agent` clean; no use of an unseen character's place in the policy path; the mod change read-only.
## Report

### Changes

- `mod/AgentBridge.lua` gates the first three regions' rows on the wide camera box or a drawn use prompt. An unknown camera admits only prompts. The bridge changes observation export only.
- `agent/macro/characters.py` applies the same box to older bridge rows and remembers the last seen place per visit. Seeing that place empty drops it. Prompt and gift data are used on the frame where they are drawn.
- `scripts/run_agent.py`, `agent/macro/driver.py` and `agent/macro/styx.py` use filtered rows for talk, gift and prompt guards. The runner can pursue a remembered place while the camera is elsewhere. A talk walk ends when the place is disproved or the character is seen elsewhere. The extra round from 374 still requires a character seen standing at his new place.
- When the exit stays locked, the search walks to the nearest untried viewpoint from the aligned map or walked trails. A coarse sample of indoor floor gives combat rooms with sparse trails more coverage. Sisyphus' room uses the walkway from the recorded route, and Eurydice's room uses the existing ledge crossing. Movement uses the guarded walkers and stops on a sighting, reward, open exit, screen change, combat or room change.

### Recorded approaches

The live131 to live136 bridge cuts give the first frame where the old locked-room branch could approach each character. The runner's approach lines have no timestamps, so these are eligibility counts and distances, rather than counts of individual calls or retries. All 16 story-room visits had an unseen first candidate. The first eligible frame included 20 unseen character candidates and 10 previously seen ones across 26 visits. The four extra candidates were Bouldy in Sisyphus' room.

| Room | Unseen candidates | Visits | Hero-to-candidate distance in world units | Time to an allowed approach on recorded camera poses |
| --- | ---: | ---: | ---: | ---: |
| A_Story01 | 8 | 4 | 1,262.2–1,647.2 | 2.659–6.284 s |
| B_Story01 | 7 | 7 | 2,312.9–2,863.4 | 11.746–13.084 s |
| C_Story01 | 5 | 5 | 1,683.0–1,686.9 | 3.833–6.030 s |
| Fought rooms with Thanatos | 0 | 10 | First eligible candidates already seen | 0 s at first eligibility |

The nearest old candidate in A_Story01 was 1,262.2–1,468.7 units away. In seven fought visits Thanatos later jumped 841.8–2,195.7 units to an unseen place. Five jumps occurred on frames eligible for an approach. The recorded camera rediscovered him after 4.367–9.074 s. A smaller move in live136 also put him out of the picture, with the old place still remembered. Separately, the live137 jump of 824.2 units ended inside the wide box, so 374's renewed approach needs no search on that frame.

### Replay and checks

- All 30 candidates became eligible for a visible or remembered approach on the original camera paths, and the original recordings show all 26 exits lighting. This checks eligibility against the observed trajectories.
- The original 16/16 story and 8/8 relocation results used 540 units/s. The review reran the waypoint search at slower paces with the revised budget. The model uses starting and camera poses from the old run. It ends at first sight and leaves out dialogue and the exit. Some search movement replaces the old approach walk, so the change in room-exit time remains unmeasured.

| Simulated pace (units/s) | Story sightings | Time before story sighting | Relocation sightings | Time before relocation sighting |
| ---: | ---: | ---: | ---: | ---: |
| 540 | 16/16 | 2.27–8.00 s | 8/8 | 0.68–10.53 s |
| 280 | 16/16 | 4.37–15.42 s | 8/8 | 1.32–20.31 s |
| 230 | 16/16 | 5.33–18.77 s | 8/8 | 1.61–24.73 s |

- The model uses simplified movement, especially the entrance fallback and dash. It omits live input settles and does not establish a new clear from the resulting poses. The traces and scripts are in `runtime/analysis/377/`.
- The targeted `pytest -q` selection over character, story, Thanatos, bridge and interruption tests passed 57 tests. `pytest -q tests/test_off_floor_start.py tests/test_blocking_pickups.py` passed 73. `python -m pyflakes scripts agent` and `git diff --check` passed. The wide-picture Lua regression fails against the old bridge when the camera starts moving.
- The first cut assumed a fixed order for room fields and had to be replaced. The first search model with entrances, exits and trails alone missed the Tartarus story room and six Asphodel relocations. The known walkway and coarse floor viewpoints closed those gaps in the model. Early targeted tests exposed missing camera setup in the gift fixture and an accidentally visible combat frame in the unseen-character fixture. Both fixtures were corrected before the passing run.
- The lead's full suite, independent review and live checks remain open. The live game, saves and installed mod were untouched.

### Review fixes

- Search now gets 90 seconds per visit, with 36 seconds reserved before the room watchdog for talk. It counts 12 reached viewpoints separately from 24 refusal units. A rejected route spends two units and a timed-out leg spends one, allowing one retry. A remembered place is a search destination, so those walks leave the twelve talk attempts available when the character is next drawn. Patroclus still receives at most one Nectar before talking.
- A fought room searches only if a character was seen during that visit. An unknown map orientation leaves the search active. In story rooms it uses short walks towards the exit until the map aligns or a character is drawn, then uses the ordinary talk, gift and prompt guards.
- Search plans disallow walking across lava. The search releases its leg deadline before any rescue from lava. The bridge and Python filter unprefixed run rooms as well. House readers and the existing Styx and surface visibility rules are preserved. The trail builder stores raw world positions without orientation metadata, so mirrored searches use the aligned map without those trails.
- Install the bridge and Python changes together for the live check.
- Reran `search.py` at 540, 280 and 230 units/s and aggregated the results with `review-summary.py`. The focused `pytest -q` selection passed 69 tests, the off-floor and blocking-pickup tests passed 73, and `python -m pyflakes scripts agent` passed. In-memory mutations of the time limit, reached and refused limits, watchdog reserve and settle delay each failed the corresponding regression check. The focused run initially caught the prior five-second deadline in the test fixture. Updating that assertion to the revised ten-second deadline resolved it.

### After the second review (lead)

Verdict: merge, with small findings. Taken by the lead, tested, not reviewed again: a leg that ends within the last 0.75 s of its limit (no dash fits in any more) counts as cut short; without an aligned map he goes to where he last saw the character, in fought rooms too; when no viewpoint is left the search ends only until the character is seen somewhere else. Tests for these, for the way out of the lava after a leg, and for a new room.

Live check: every story room and every contest with Thanatos of the next session is looked at (`stalls.jsonl`: `character_search`, `talk_renewed`): the time to the first sight, and whether he left the room. Revert if two of them end in the room watchdog or in `talk_give_up`. The mod and Python must be installed together.
