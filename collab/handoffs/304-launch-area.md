# 304: the area in which an enemy's launch counts as seen
Status: DONE (reviewed twice, not yet live)
Owner: Codex
## Goal
The policy is told of the launches a player sees, also near the edge of the picture. First kind: Elysium's Splitters (`SplitShotUnit`, `SplitShotUnitElite`), of whose launches 49 of 79 in live115 and 42 of 64 in live116 never reached the policy (266).
## Context
- User decision (2026-12-27, `AGENTS.md`): the area may be widened up to near the picture's edge and never outside it, for each kind of enemy only after a check against recorded launches. Gate 1 of 163 (the box for the shots' own places) is another thing and stays.
- The mod notices a launch only if `cueOnScreen` holds (`mod/AgentBridge.lua`, `PictureHalfWidth, PictureHalfHeight = 800, 400`; traps, ground and Brimstones use the same function). `agent/policy/elysium_splitter.py` has the same 800 by 400 for the last part of the wind-up.
- `agent/env/lightning.py` `cue_box` is how the policy already decides where a pose counts as seen in rooms with a wide picture: the picture's own sides and bottom less margins (screen furniture on the left and at the bottom), and at the top at most 450 above the centre, because a body stands above its ground point and is cropped there. `docs/knowledge/camera_view.md` and handoffs 166 and 171 have the measured errors of the picture's centre (up to 85 units).
- Earlier counts: `runtime/analysis/266/`, among them `why.py`. The bridge logs hold `obs.view` (centre and half sizes) and the launches (`info.probe163`, logging only).
## Scope
May edit: `mod/AgentBridge.lua`, `agent/policy/elysium_splitter.py`, their tests, this file. Not: `agent/env/shot_view.py`, `agent/policy/heuristic.py` (others work there), STATUS, LOG, AGENTS, README.
Only the Splitters' launches (and their wind-up in `elysium_splitter.py`) get the wider area; traps, Brimstones and every other kind keep the old one. Make the kinds that have it a short table, so that others can follow after their own check.
## Hard rules that matter here
The policy gets only what is on the screen. When the picture is not known (the camera moves), keep the old, stricter rule. The mod is read-only: no change to gameplay, random numbers or difficulty, and any new global table goes into SaveIgnores.
## Acceptance criteria
1. A check against the recorded launches of live115 to live121 and live123, with a script in `runtime/analysis/304/`: how many Splitter launches the old and the new area let through, and that every one let through by the new area had its caster in the picture with room for the known error, also with the picture of up to 0.1 s before and after. Give the smallest distance to each edge.
2. A check on pictures: for at least ten launches that only the new area lets through, spread over sides and sessions, a frame from the clip (`runs/*LIVE/clips/room_NNNN.mp4`, `clips.jsonl` has the times) that shows the caster. Say for each whether the caster and its orb are visible. Look at the frames yourself; never copy frames out of `runtime/`.
3. What the policy does with it: a replay of the Splitters' rooms of three sessions, how many bursts and orb hits he would have been told of in time.
4. Tests, the full suite (`python -m pytest -q tests`, 0 failures) and pyflakes clean.
## Report
### Bridge and policy

Settled camera views use the HUD insets from 171 for normal and elite Splitter launches and their late wind-ups. The launch must pass at fire time and again at publication. The top extends at most 450 units above the centre. Left and right clear at least 100 units, and top and bottom at least 115, even at high zoom. The bridge keeps its existing inset when the view is unknown, and applies the existing rule to pops, traps, Brimstones and all other cues. Gate 1 for projectile positions is untouched.

### Recorded launches

The audit deduplicates SplitShotWeapon launches by probe sequence, with the nearest bridge observation for the drawn caster, camera, combat and screen checks. The old columns show the reconstructed gate and the actual notices, which can differ when the nearest observation straddles the launch or no eligible snapshot publishes the event. These are probe launch counts. Handoff 266 counted the generic firedAgo cue, so its denominators are different.

| Session | Probe launches | Old gate | Recorded notices | Wider gate | Added |
| --- | ---: | ---: | ---: | ---: | ---: |
| live115 | 75 | 30 | 30 | 44 | 14 |
| live116 | 60 | 23 | 22 | 30 | 7 |
| live117 | 34 | 18 | 18 | 23 | 5 |
| live118 | 27 | 6 | 6 | 14 | 8 |
| live119 | 7 | 2 | 2 | 3 | 1 |
| live120 | 17 | 10 | 10 | 14 | 4 |
| live121 | 10 | 5 | 5 | 8 | 3 |
| live123 | 9 | 2 | 1 | 4 | 2 |
| Total | 239 | 96 | 94 | 140 | 44 |

Across all 140 admitted launches, the smallest distances to the estimated picture edges, using the caster's launch point and every available view within 0.10 game seconds, were 201.0 left, 96.3 right, 212.6 top and 109.4 bottom. The same minima hold for the 44 additions. All measured distances cleared the 85-unit camera error used in the brief. For live117 launch 1393, the preceding observation at −0.051 s had no `obs.view`. The launch and following observation had a view. The clip shows the caster before release at 8.60 and 8.67 s and the orb at 8.80 s, so the missing preceding rectangle is a numeric verification gap for that launch. Handoff 166 reports 85 units at the 90th percentile of the clip with the largest measured error.

### Clip inspection

I inspected the contact sheets and individual stills below. Times are approximate clip media times. The clips begin at segment boundaries, so I used neighbouring frames to locate the cast. “Unclear” means I could see the caster but could not identify its specific orb in the selected still.

| Session | Probe sequence | Clip | Media (s) | Side | Caster | Orb |
| --- | ---: | --- | ---: | --- | --- | --- |
| live115 | 1030 | room_0027 | 12.51 | Top | Visible | Unclear |
| live115 | 1033 | room_0027 | 18.33 | Bottom | Visible | Unclear |
| live115 | 1036 | room_0027 | 30.34 | Right | Visible | Visible |
| live115 | 1366 | room_0032 | 33.23 | Top | Visible | Visible |
| live116 | 3815 | room_0061 | 15.01 | Left | Visible | Visible |
| live116 | 3829 | room_0061 | 28.26 | Left | Visible | Unclear |
| live116 | 4000 | room_0065 | 29.84 | Bottom | Visible | Visible |
| live117 | 1393 | room_0028 | 8.67–8.80 | Top | Visible | Visible on release |
| live118 | 4127 | room_0072 | 13.63 | Right | Visible | Unclear |
| live118 | 4128 | room_0072 | 18.01 | Right | Partly visible against the white bank | Visible |
| live120 | 1319 | room_0027 | 14.51 | Bottom | Visible | Visible |
| live120 | 1320 | room_0027 | 16.40 | Left | Visible | Visible |
| live121 | 1185 | room_0029 | 27.74 | Bottom | Visible | Visible |
| live123 | 3124 | room_0064 | 38.12 | Right | Visible | Visible |

Small figures of a desktop program lay over the lower right of the user's screen in some recordings. They partly cover two of the 44 added launches (live118 sequence 4158, live115 sequence 4887). The game itself draws both casters there, so the gate stays.

### Open-loop threat replay

The Splitter threat model runs at recorded combat action frames with the old recorded notices and old wind-up box, then with the added notices and the wider wind-up box. Probe deaths and damage label the outcomes. A burst counts within 110 units in the model's ellipse, with a matching pop or predicted impact and a warning 0.05 to 0.24 s before the shards arrive. A damaging orb hit counts as warned when an estimated orb reaches the recorded impact location within 64 units and the forecast is available 0.05 to 0.30 s before it. This tracks warning coverage on the recorded path. Actual evasions and HP saved require a live session: the gain here is three orb hits, which is few.

| Session | Splitter room visits | Decisions | Near bursts warned, old → new | Orb hits warned, old → new |
| --- | ---: | ---: | ---: | ---: |
| live115 | 5 | 2,892 | 9 → 9 of 10 | 0 → 1 of 3 |
| live116 | 4 | 2,201 | 5 → 5 of 6 | 0 → 2 of 2 |
| live118 | 2 | 1,427 | 4 → 4 of 4 | 2 → 2 of 3 |
| Total | 11 | 6,520 | 18 → 18 of 20 | 2 → 5 of 8 |

### Reproduction and verification

The extracts of live117, 119, 120, 121 and 123 were made before the last version of `collect.py`. They serve `audit.py`; collect them again before running `replay.py` on them.

From the implementation checkout, the private `runtime/analysis/304/py` wrapper sets `PYTHONPATH=.` and uses the project Python, with the requested lock and nice priority if Hades is running.

```zsh
for n in 115 116 117 118 119 120 121 123; do
  /usr/bin/grep -F '"biome": "Elysium"' runtime/logs/live$n.jsonl |
    runtime/analysis/304/py runtime/analysis/304/collect.py > runtime/analysis/304/live$n.jsonl
done
runtime/analysis/304/py runtime/analysis/304/audit.py live{115,116,117,118,119,120,121,123}
runtime/analysis/304/py runtime/analysis/304/frames.py live115:{1030,1033,1036,1366} live116:{3815,3829,4000} live117:1393 live118:{4127,4128} live120:{1319,1320} live121:1185 live123:3124
runtime/analysis/304/py runtime/analysis/304/stills.py
zsh runtime/analysis/304/transition.zsh
runtime/analysis/304/py runtime/analysis/304/replay.py live115 live116 live118
runtime/analysis/304/py -m pytest -q tests
runtime/analysis/304/py -m pyflakes scripts agent
```

Full suite: 5,597 passed, 10 skipped, 1 xfailed; pyflakes clean. Codex's run ended before its last check (model at capacity); the lead ran the suite, repeated the audit with the same figures, looked at three of the stills and committed.

The work was offline. The acceptance check used nearby camera observations and clip samples because the bridge logs do not capture the exact rendered centre at every launch. The live bridge and any change in damage taken remain unverified.
## Live check
`runtime/analysis/304/audit.py LIVE` on the first session with it: the notices recorded are those the wider gate lets through (all but one or two), and none has its caster less than 85 units from an edge. Then orb hits he was warned of (`replay.py`; 2 of 8 before, 5 of 8 in the replay). Revert if a notice comes from outside the picture.
## Reviews
- Claude: merge after fixes, no fault in the code. Asked for tests that the other cues keep the old area in a wide picture and that the least clearances hold when zoomed in, and for the notes above on the desktop figures, the older extracts, the small gain and live120 sequence 1319.
- Antigravity: merge, no fault in the code; the same tests, and one for a launch during a pan. Repeated the audit and the replay with the same figures, looked at the 13 clips of the table and six more. On live115, 116 and 118, 27 of 6,520 decisions got a new price for a step, none of them needless as far as it could tell. Pops keep the old area, so an orb launched near the edge may be forecast a little longer than it flies: watch for it live.
- The lead added the tests (each of seven deliberate faults in the area code is now caught) and the notes; these were not reviewed again.
