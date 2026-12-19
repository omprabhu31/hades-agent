# 158: Dash recharge outside the Hydra room

Status: DONE offline, live check open
Owner: Codex

## Goal

Make protective dashes available once the clip has recharged, including during slow routed walks. Measure the opportunity to spend the second charge and check whether the policy can spend it safely.

## Context

- Base `2dd6806` on `origin/main`. Handoff [157](157-hydra-dash.md) applied a 0.85 s game-clock bound in `B_Boss01`.
- Handoff 157 records the Greater Reflex purchase on 27 November. The installed `Game/Weapons/PlayerWeapons.sjson` (`RushWeapon`, lines 7–29) has one base charge, a 0.74 s recharge interval, full-clip regeneration and a 0.05 s weapon cooldown. `Scripts/MetaUpgradeData.lua` (`StaminaMetaUpgrade`, lines 215–237) adds one charge to hero rush weapons.

## Scope

`agent/policy/heuristic.py`, Stadium and Hydra tests, and this handoff. Analysis scripts and tables are under the ignored `runtime/analysis/158/` in the main checkout.

## Acceptance criteria

- Use recorded inputs and fire and damage ledgers to test recharge timing within each run, attempt and unpaused room segment.
- Replay both policies on recorded observations with the room geometry loaded, and compare dash, swing and lava outcomes.
- Cover the slow-decision boundary through `policy.act`, run the repository test and lint commands, and commit on `fix/158-two-dashes`.

## Report

### Clip timing

Across live084 to live095, 4,364 `RushWeapon` firings included 39 pairs within a single 0.74 s clip window. Seven third firings came 0.831–0.857 s after the first dash and 0.622–0.640 s after the second. None fired a third time inside 0.74 s of the inferred first dash. This agrees with a full refill on the timer started by the first dash. It rules out a recharge timer restarted by the second dash for these sequences. No four-fire sequence independently distinguishes full refill from separate per-charge timers in these logs. The installed full-refill setting supplies that distinction. The fire ledger does not pinpoint the engine boundary.

The inputs had 19 post-pair requests with no matching fire inside the first 0.74 s window. These requests were sampled 0.395–0.625 s after the first dash and 0.191–0.412 s after the second. This brackets observed empty-clip failures and does not isolate other reasons a press may fail after refill. An input is matched only to a fire within its request window, up to 0.30 s or the next fresh dash request, whichever comes first. The analysis uses the game clock from the sampled decision frame as the request time, with some delivery latency.

| Ledger | Dash fires | Pairs | Third fire before second + 0.74 s | Unfired in first + 0.74 s |
| --- | ---: | ---: | ---: | ---: |
| live084 | 591 | 9 | 1 | 3 |
| live085b | 306 | 7 | 1 | 4 |
| live086 | 318 | 4 | 1 | 2 |
| live087 | 389 | 5 | 2 | 6 |
| live088 | 204 | 2 | 0 | 0 |
| live089 | 877 | 5 | 1 | 2 |
| live090 | 396 | 0 | 0 | 0 |
| live091 | 3 | 0 | 0 | 0 |
| live092 | 191 | 1 | 0 | 0 |
| live093 | 583 | 6 | 1 | 2 |
| live094 | 195 | 0 | 0 | 0 |
| live095 | 311 | 0 | 0 | 0 |

Attempts were split when combat depth restarted or the bridge reset. The analysis also splits at menus, room changes and game-clock discontinuities above 0.5 s. Pairs and press matches were calculated within those segments. live085 had no input log and was excluded. Near-boundary pairs are sensitive to the assumed 0.74 s window.

### Replay method

- Match action frames to bridge observations and build the combat policy view, including visible intermediate magma landings. Load the main checkout's ignored geometry explicitly. Ledger fires and damage are used for scoring the replay.
- For the refusal audit, feed back recorded movement and buttons. On a decision with a positive wait, a released dash key and an estimated charge, clone the current replay state and run `policy.act` with only the wait cleared. A refusal requires a final dash in the clone and a different button from the baseline. Active route searches that hold a live generator cannot be cloned, so those probes are skipped. “Clock” means at least 0.85 s since the last logged fire, “reserve” means the initial clip can still supply its second charge, and “margin” means a refill inferred before 0.85 s since the last fire.
- For action comparisons, each policy tracks its own proposed buttons on the recorded trajectory, with the same recorded movement feedback. The navigator's counterfactual button replacements are unavailable. A dash is paired by visit and pass within 0.35 s after pairing identical-frame decisions. This is a timing comparison and can pair two cues from the same pass. The lava classification uses the intended path and landing envelope. It does not measure where the hero landed.
- Damage is matched in the next 0.5 s within the same segment. Compatibility is by pass and weapon family, so different threats in the same family can match. Broad passes with ambiguous weapons are kept in the all-damage count. Logged `hpLost` is summed once per hit within each table row. The result measures damage associated in time and type with the refusal.
- Open-loop replay holds the recorded path fixed. The counterfactuals show presses. They do not measure damage avoided, terrain crossed, attack fires or reserve availability after a different trajectory.

### Refusal cost

| Inferred availability | Decisions refused | Decisions before any HP loss | Decisions before compatible HP loss | Unique compatible hits | Compatible HP |
| --- | ---: | ---: | ---: | ---: | ---: |
| At least 0.85 s since the last fire | 156 | 58 | 35 | 24 | 173 |
| Refill inferred inside the 0.85 s margin | 127 | 33 | 19 | 27 | 111 |
| Second charge from the current clip | 2,882 | 541 | 306 | 179 | 776 |

The clock audit uses time since the last **fire**. The policy has only time since its last **press**. Splitting the 156 clock refusals by whether the most recent recorded press had a matching fire gives the following counts.

| Most recent press | Refusals | Decisions before any HP loss | Decisions before compatible loss | Unique compatible hits | Compatible HP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fired | 64 | 22 | 5 | 4 | 25 |
| No logged fire | 92 | 36 | 30 | 20 | 148 |

The 20 hits in the second row followed an unfired press 0.2–0.8 s earlier. The independent review found 65 of 4,373 fresh presses with no logged fire, including 43 within 0.3 s after a hit. That timing is consistent with hit reaction blocking many presses. With its own presses fed back, the shipped clock rule requested a new dash before three hits totalling 22 HP. This is the direct replay result. The 173 HP describes compatible recorded damage around refusals and cannot be used to estimate savings.

At 0.24 s, the nominal uncancelled protection window, the compatible observed losses are 149 HP after clock refusals, 85 HP in the margin and 575 HP after reserve refusals. A refusal can recur across several decisions before one hit, and either a late press or an early swing may leave the hero exposed.

| Pass | Clock refusals | Clock HP | Reserve refusals | Reserve HP |
| --- | ---: | ---: | ---: | ---: |
| Combat selection, including close-hit retreat and routed approach | 74 | 133 | 135 | 13 |
| Ranged evasion, including approaches governed by active lanes | 52 | 28 | 1,285 | 136 |
| Enemy windup reflex | 11 | 0 | 1,273 | 538 |
| Hydra dart dash | 9 | 0 | 113 | 63 |
| Touchdown reflex | 4 | 12 | 13 | 12 |
| Petrify dodge | 1 | 0 | 16 | 24 |
| Other passes | 5 | 0 | 47 | 0 |

The clock-linked compatible losses by room were `A_Boss02` 28 HP, `B_Combat01` 21 HP, `B_Combat03` 6 HP, `B_Combat04` 40 HP, `B_Combat07` 42 HP, `B_Combat08` 14 HP and `C_Boss01` 22 HP. The room/pass cross-tab, including rooms without compatible losses, is in `refusal-cost.md`. The Hydra can still show clock refusals in this audit because camera time since the logged fire and policy time since its press can differ and the clone removes the entire wait. No clock refusal in that room matched damage.

### Change

Apply the 0.85 s game-clock bound to protective dash passes in every room. It measures from the most recent requested dash with the same calibrated frame clock, and still permits the decision counter to expire sooner. Using the last press is conservative when the navigator spent a second charge. Existing input feedback supplies that press. The change needs no save-specific config or hidden state.

The initial broad clock change raised dash requests from 4,503 to 4,525 and kept the swing count at 14,656. Eight previous dash requests had no same-pass match within 0.35 s. In live095 at 1843.862, the broad change allowed a routed approach dash 0.218 s before the baseline asked for a ranged dodge. I traced the earlier decision to route dispatch in `_choose_combat`. The shipped rule keeps the decision cooldown for those routed moves and for closing on a Doomstone from outside its lane.

The movement recovery readers, sword combo gate, terrain checks, encoder and navigator feedback keep their established inputs. Tisiphone’s long-charge estimate intentionally still counts decisions to reserve the dash for combo2. In `B_Boss01`, handoff 157 clears the decision counter before dispatch, so routed approaches there still use the clock.

Touchdown and whirl now check that the previous dash key has been released before marking a new cue spent. With a held key, each pass walks and can retry the same cue on release. The beam and directional wind-up passes already check key release before marking a new cue.

Earlier protective presses can still change later actions, including swings. The live check should time each new dash and its next swing because an early swing can end protection.

I kept the second charge in reserve. The one-step probe measures what could be pressed in isolation. It gives no priority comparison against the next threat, and its reserve openings include approach and repeated cues. Spending that charge needs a separate priority check and a source for the equipped charge count such as a visible Mirror selection or runner configuration.

### Before and after

The independent Claude review replayed all 12 available runs on `9e1b9ac` using room geometry and each policy's own dash presses. The full data and runner are in `runtime/analysis/158/review-claude/`. It reproduced the totals below. Four swing decisions differed, with two lost and two gained. Geometry was present for all 54,794 Asphodel decisions in the refusal audit, which skipped 644 decisions with active route searches.

| Room | Dash before → after | New at frame | Earlier | Delayed | Unmatched | Swings before → after | Over before → after | Into before → after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A_Combat06 | 12 → 12 | 1 | 1 | 0 | 0 | 106 → 106 | 0 → 0 | 0 → 0 |
| A_Combat15 | 72 → 73 | 2 | 1 | 0 | 0 | 296 → 296 | 0 → 0 | 0 → 0 |
| B_Combat01 | 84 → 86 | 6 | 4 | 0 | 0 | 160 → 160 | 2 → 2 | 0 → 0 |
| B_Combat02 | 36 → 37 | 1 | 0 | 0 | 0 | 163 → 163 | 3 → 2 | 0 → 0 |
| B_Combat03 | 141 → 147 | 9 | 2 | 0 | 1 | 493 → 493 | 3 → 3 | 0 → 0 |
| B_Combat04 | 104 → 105 | 3 | 2 | 0 | 0 | 301 → 301 | 1 → 1 | 0 → 0 |
| B_Combat05 | 67 → 71 | 7 | 1 | 0 | 2 | 238 → 238 | 11 → 14 | 0 → 0 |
| B_Combat07 | 82 → 83 | 1 | 0 | 0 | 0 | 183 → 183 | 4 → 4 | 0 → 0 |
| B_Combat08 | 76 → 76 | 2 | 2 | 0 | 0 | 232 → 232 | 3 → 3 | 0 → 0 |
| B_Combat09 | 45 → 45 | 1 | 1 | 0 | 0 | 183 → 183 | 27 → 27 | 0 → 0 |
| B_Combat21 | 86 → 86 | 1 | 1 | 0 | 0 | 405 → 405 | 1 → 1 | 0 → 0 |
| B_Combat22 | 35 → 35 | 1 | 0 | 0 | 1 | 97 → 97 | 0 → 0 | 0 → 0 |
| B_MiniBoss01 | 109 → 114 | 9 | 4 | 0 | 0 | 478 → 478 | 1 → 1 | 0 → 0 |
| B_MiniBoss02 | 40 → 41 | 1 | 0 | 0 | 0 | 184 → 184 | 31 → 31 | 0 → 0 |
| all | 4503 → 4525 | 45 | 19 | 0 | 4 | 14656 → 14656 | 99 → 101 | 0 → 0 |

| Pass | Dash before → after | New at frame | Earlier | Delayed | Unmatched | Over before → after | Into before → after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `_choose` | 269 → 272 | 8 | 2 | 0 | 3 | 17 → 18 | 0 → 0 |
| `_choose_combat` | 588 → 594 | 12 | 5 | 0 | 1 | 70 → 72 | 0 → 0 |
| `_dodge_petrify` | 58 → 62 | 5 | 1 | 0 | 0 | 0 → 0 | 0 → 0 |
| `_evade_ranged` | 1962 → 1966 | 7 | 3 | 0 | 0 | 7 → 7 | 0 → 0 |
| `_leave_unmapped_lava` | 16 → 17 | 1 | 0 | 0 | 0 | 0 → 0 | 0 → 0 |
| `_touchdown_reflex` | 74 → 76 | 5 | 3 | 0 | 0 | 0 → 0 | 0 → 0 |
| `_windup_reflex_rows` | 1403 → 1405 | 7 | 5 | 0 | 0 | 3 → 2 | 0 → 0 |

New at frame counts a press without a baseline dash from the same pass on that frame, including moved presses. Earlier, delayed and unmatched count baseline presses after matching within 0.35 s. The four unmatched baseline presses were three from `_choose` and one from `_choose_combat`. One of the three was a wave-fist dodge in live089 `B_Combat05`. The candidate requested a same-pass dash 0.413 s earlier and the logged 7 HP hit arrived 0.008 s after the baseline request. That earlier request is outside nominal dash immunity on the recorded path. The other three unmatched requests had no damage logged within 0.5 s after the baseline press. In the live095 `B_Combat09` case, the routed crossing stayed on cooldown and the ranged dodge was requested 0.108 s earlier than baseline. No new requested landing envelope intersected lava.

Full room/pass tables and reproduction scripts are in `runtime/analysis/158/`: `refusal-cost.md`, `refusal-damage-sources.md`, `broad-compare.md`, `protective-compare.md`, `extract.py`, `ledger.py`, `replay.py`, `narrow.py` and `report.py`. The raw ledgers, replay scripts and derived outputs are local artefacts.

### Proposed live gate

- Keep provisionally after at least three comparable Asphodel traversals with 20 delivered clock-only requests. Record navigator lava vetoes separately from delivered presses with no logged fire. Check for at least 95% delivered presses firing, raw HP lost per combat minute at or below the comparable baseline, and sword fires per combat minute within 5%. Compare room and enemy variants and track damage by threat type.
- Count late or displaced protection even if the earlier dash fired. Revert if two clock-only dashes land in lava or leave a later slam, ring, petrify or lava escape uncovered. Revert if more than 5% of delivered clock-only presses have no fire after 20 requests. Inspect sword fires in the 0.24 s post-dash window beside hits.
- With zero misses in 20 delivered presses, the one-sided 95% upper bound on the miss rate is still about 14%. Treat the gate as provisional.

### Verification

- The held-key guard can change replay state only when a previous press is still held and a dash is ready. The full review replay contained four such policy-driven decisions and one recorded-input decision across three segments in live085b and live087. Rerunning all 3,215 decisions in those segments with the fix yielded identical actions and traced state. The synthetic touchdown and whirl fixtures both exercise a cue arriving in that gap and now dash on the first decision after release.
- One-at-a-time mutation caught nine of the 17 clock readers: beam, touchdown, petrify, whirl, directional wind-up, ranged escape, mapped lava, unmapped lava and close-damage escape. The other eight survived the focused mutation run. Removing either held-key guard or the Doomstone approach guard failed its regression. Allowing routed approaches to use the clock everywhere, or removing the Hydra counter clear, also failed their regressions. Scripts and exact results are in `followup_mut.py` and `followup_mut.out`.
- `followup_press_audit.py` reproduces the split by prior press and `followup_replay.py` reruns the three eligible segments.

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` reported 2,253 passed and 23 skipped after the review fixes. The initial Stadium fixture sampled the first spear release, where the lane still chose to walk. The corrected fixture samples the following decision and checks both sides of the 0.85 s boundary.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` passed. `git diff --check` passed.
- The corrected slow spear test failed on the original policy at 0.85 s and passed on the shipped policy. The approach regression failed against the broad clock prototype and passed against the shipped policy.

### Open

Live effectiveness, unfired-press handling and clip-aware reserve prioritisation are open. The independent Codex and Claude reviews both approved with changes. The replay cannot tell whether a new press would have fired, preserved its full protection or prevented a hit. Between-decision and post-dash swing timing need live confirmation.
