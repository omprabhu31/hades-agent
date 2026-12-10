# 090: Lightning warning live check from session 071 (analysis only)
Status: DONE
Owner: Grok

## Goal
Decide, with evidence, whether the drawn Fury lightning warnings the mod logs in `info.groundWarnings` are trustworthy enough to move into `obs` for a step-off policy: rows appear when the decal does, sit where it is drawn, and retire when it detonates. Lightning is now the largest damage source in Fury fights.

## Context
- Why now: in live071 the hit ledger (`info.heroDamage`) for the 11 Tartarus boss fights shows Alecto's chase lightning (`HarpyLightningChase` and `...Rage`) at about 520 damage over 4 fights, Megaera's `HarpyLightning` about 210 over 4, and Tisiphone's `HarpyLightningLine` and `HarpyLightningCardinal` about 100 over 3. Tisiphone's lunge side beams (086) did only 4, 0 and 6.
- The checklist to follow is `docs/knowledge/lightning_warnings.md`, section "Live check" (first volley, enraged chase, drawn edge vs the 300 x 150 ellipse, camera view, callback lag, strike retirement incl. after a map load). Also `docs/knowledge/enemies_bosses.md` (Fury sections) and handoffs 050, 066.
- Data (git-ignored, in the main checkout; read only, do not copy into the repo):
  - bridge log `runtime/logs/live071b.jsonl` (every observation; `d.info.groundWarnings`, `d.info.groundWarningDiagnostics`, `d.info.heroDamage`, `d.info.shots`);
  - run dir `runs/20261207T041858Z-heuristic-live071/`: `episodes.jsonl` (room, outcome, clip), `clips/room_NNNN.mp4` (normal-speed room clips), `inputs.jsonl`.
  - Boss episodes: A_Boss02 (Alecto) 8, 20, 43, 131; A_Boss01 (Megaera) 68, 95, 108, 120; A_Boss03 (Tisiphone) 57, 83, 143. Map clip names to episodes through `episodes.jsonl`.
- A quick script that sums `heroDamage` by weapon per boss room is fine to rewrite; it deduplicates ledger rows by (t, weapon, amount, hpAfter).

## Scope
- Analysis only. May write: this handoff's Report section, and a new results section in `docs/knowledge/lightning_warnings.md` (session 071). Throwaway scripts stay outside the repo or under `scripts/` only if they are reusable and clean (then say so).
- Must not change: agent code, the mod, tests, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- Do not launch the game, touch saves or install the mod.
- Every number must trace to a command you ran on the logs or a clip frame you looked at; label anything inferred. Report negative or inconclusive results as they are.
- Repo is public: no absolute home paths, secrets or personal details in committed text; quote game scripts only as short cited excerpts. British English, no em-dashes.
- Commit on branch `research/090-lightning-071` only, staging specific paths.

## Acceptance criteria
For each Fury with lightning in live071:
1. Every lightning hit in `heroDamage`: was there a row covering the hero's position at the hit, its age, and the hero's distance to the centre in ellipse units.
2. Rows vs `groundWarningDiagnostics`: published vs popped vs launches; any desync, overflow, droppedByReset, deathBeforeLaunch; first volley of each fight present or not.
3. Clip checks on a sample (at least 3 volleys per Fury, including one enraged Alecto chase): decal onset vs first row (lag), drawn edge vs 300 x 150, centre position, retirement at detonation, any off-camera rows.
4. A verdict per check: PASS, FAIL (with the failing case) or NOT MEASURABLE (why), and a recommendation: move rows to obs as they are, with named fixes, or not yet.

## Report

Read-only scan of the session 071 bridge log (166,209 observations, every boss observation parsed) and the heuristic-live071 room clips. Game speed on every boss observation was 1. Observations are contiguous (median frame step 1, no gaps). Warning age advances by 0.05 s per observation (median 0.05, maximum 0.07). Ellipse units below are sqrt((dx/300)^2 + (dy/150)^2), with 300 and 150 the strike radii used as semi-axes. A value of 1 is the damage edge. Clips are 960 by 602 at 15 fps (one frame is 0.067 s). Media time sits later than the clip record's start; the offset was read from HUD HP against the damage ledger (about 3.6 s on Meg's `room_0127`, about 2.6 s on Alecto's `room_0024`, about 3.6 s on Tisiphone's `room_0169`).

Lightning damage in the eleven boss fights, deduplicated by (t, weapon, amount, hpAfter): Alecto 522 (chase 225, rage 297) over episodes 8, 20, 43 and 131; Megaera 207 over episodes 108 and 120, and 0 in episodes 68 and 95; Tisiphone 96 (line 72, cardinal 24) over episodes 83 and 143, and 0 in episode 57. Ninety-four hits, all 6 or 9.

### 1. Hits against rows

Verdict: **PASS** for all three Furies.

The observation that first lists a hit has often already dropped the row (the death hook and the snapshot land in the same poll). Matching each hit to the track whose last sample is 0 to 3 observations earlier: 94/94 hits have the hero inside the 300 by 150 ellipse. Ellipse distance min/median/max 0 / 0.46 / 0.979. The matched row's last age is 0.70 to 0.75 on every hit. The gap is 1 observation (0.05 s) for 77 hits, 0 for 5, 2 for 10, and 3 (0.15 s) for two hits (one Megaera hit in episode 120, one Tisiphone line hit in episode 83), both still inside the ellipse (0.464 and 0.547).

Per fight, hits inside that retiring row: Alecto 20/20, 18/18, 15/15, 5/5; Megaera 6/6 and 17/17; Tisiphone 4/4 and 9/9. No lightning hits in the three fights that never fired it.

### 2. Diagnostics and the first volley

Verdict: **PASS** on every fight that fired lightning. **NOT MEASURABLE** as a first-volley test in episodes 68, 95 and 57, because no lightning was requested.

Where a lightning weapon fired, `request`, `queued`, `launchEvent`, `popped` and `published` are equal, and the number of warning tracks equals `published`. No `desync`, `overflow`, `droppedByReset`, `deathBeforeLaunch`, `projectileMismatch` or `unexpectedVolleyAfter`.

| Fight | Source | Published (= popped = launches) |
| --- | --- | --- |
| Alecto ep 8 | Chase, ChaseRage | 15, 14 |
| Alecto ep 20 | Chase, ChaseRage | 10, 16 |
| Alecto ep 43 | Chase, ChaseRage | 5, 22 |
| Alecto ep 131 | Chase | 8 |
| Meg ep 108 | HarpyLightning | 27 |
| Meg ep 120 | HarpyLightning | 63 |
| Tisiphone ep 83 | Line | 15 |
| Tisiphone ep 143 | Line, Cardinal | 30, 30 |

ChaseRage in episodes 20 and 43 has `autoEquipBaseline` 1 and `queuedOnReturn` one below `published`. That first equip still published. Every track's first age is 0.01 to 0.06, so the first sample is the poll after the launch, including the first volley of each fight that fired. Episodes 68, 95 and 57 have empty diagnostics, no lightning shots and no lightning hits.

After each boss, the next gameplay observation (DeathArea or A_PostBoss01) has an empty warning list. The log has two bridge hellos, both before the first boss, so a return to the main menu was not in this session.

### 3. Clips

Sample, at least three volleys a Fury, including the enraged chase. A volley is a cluster of rows whose onsets are within 1.2 s.

**Callback lag.** Verdict: **NOT MEASURABLE** at the 0.05 s bar. Clips are 15 fps.

On Meg episode 108, `room_0127`, the first volley (three circles, onset age 0.06) has no floor ring at 0.08 s before the first row or on the row's own frame, and a clear ring by about 0.15 s after it. The ring is still up on the frame of the last sample (last age about 0.74) and one circle has become a strike column about 0.13 s later. The same clip's later four-circle volley (ledger offset 61.6 s) shows two rings, one cut by the left edge. A last volley at 5 HP is under the death vignette and shows no clear ring.

**Enraged chase.** Alecto episode 20, `room_0024`, the ChaseRage run (16 published, one `autoEquipBaseline`). A ring is faint about 0.3 s after the first rage row and clear, with the hero standing in it, about 0.8 s after that row. The logged centre of those first strikes is the hero's position. A later frame in the same run shows the ring still on the floor with a strike column in it while Alecto has moved off it. An ordinary chase frame 0.2 s after episode 20's first Chase row is covered by her impervious flash and does not show a ring. That ordinary onset is inconclusive on the clip.

**Tisiphone.** Episode 143, `room_0169`, three line volleys. No floor rings on the frame before the first row; several dark rings are up about 0.3 to 0.5 s after the first, second and third onsets (five, then more, logged). Rings are partly cut by the bottom edge on the first volley and by the top edge on the third. One ring on the third volley is around the hero, matching a logged centre on the hero.

**Drawn edge against 300 by 150.** Verdict: **NOT MEASURABLE**. The rings are visible (pink on Megaera, dark red on Alecto, dark green on Tisiphone) but the 960 px, CRF-compressed frames do not support a pixel radius. No `rx` or `ry`. The damage ellipse, not the art, is what contained every hit.

**Camera.** Verdict: **FAIL** as "every disc is fully inside the view", not as "the centre is off screen". Megaera rings are cut by the bottom edge (first volley) and the left edge (later volley). Tisiphone rings are cut by the bottom and the top. The Alecto enraged ring that was measured sat fully in view, centred on the hero. No logged centre was shown to lie outside the camera. The bridge still has no camera test.

**Strike retirement.** Verdict: **PASS** on the sampled Meg volley and on the log for every track. Last ages are 0.69 to 0.75 (255 tracks), 13 to 15 samples, then the row is gone. The Meg clip shows the ring through the last sample and a strike column within about 0.13 s. **NOT MEASURABLE** for a main-menu or save reload: this log never reloaded Lua after the opening hellos. Rows still retired after every later death and room load in the same process.

### Recommendation

**Not yet.** Do not move `groundWarnings` into `obs`, and do not add radii.

The log side is sound: every hit was inside a row that lasted until the fuse, publication matches launches, and the first equip of the enraged chase published. The gates that were left to the clip are still open. Lag is only bounded to about one or two 15 fps frames, not to 0.05 s. The drawn size was not measured. Discs are clipped by the screen edge, so a camera inset is unresolved. A higher-frame-rate capture of one fight per Fury would close the lag and the radius. Nothing in this session shows a dropped, stuck or misplaced row that a code change would fix.

### Open issues

- Two hits are 0.15 s after their row's last sample. Both are still inside the ellipse. Not explained beyond poll timing.
- Episodes 57, 68 and 95 never cast lightning, so they do not test the first volley.
- Ordinary Alecto chase onset was not separated from her hit flash on the one frame checked.
- Megaera's last volley in episode 108 (5 HP) is not readable under the death vignette.
- `info.shots` stores the owner's position, so simultaneous circles cannot be counted from it. Launch counts above are the diagnostics.
