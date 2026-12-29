# 330: the long stand against elite Spreaders in B_Combat10
Status: DONE, merged (reviewed by Antigravity and Claude); live check open
Owner: Codex (implementer)
## Goal
He does not stand for a minute in the volleys of Spreaders he could reach or leave. live128, B_Combat10 (depth 18): 190 HP to `SpreadShotWeapon` of elites (38 hits, 13 volleys), 203 HP in all, in about 75 s.
## Context
- The room is cut: `runtime/analysis/322/live128_B_Combat10.jsonl` (14 MB). `runtime/analysis/330/room.py CUT live128 3136 3216 2.5` shows it in steps: about half of all decisions are neither a walk nor a press, one dash in 75 s, one to four attacks in 2.5 s, one to four Spreaders 200 to 600 units off with a line of sight.
- The other such visit: live113, B_Combat05, 299 HP in 307 s (handoffs 238 and 239 looked at that room). All other visits since live112 cost 65 HP or less (`runtime/analysis/307/hits/LIVE.jsonl`).
- Tried before; read these first: 151, 186, 188, 192, 212, 239 and 321 (dropped). Above all 191 and 192: a dodge that keeps him away from the shooters makes fights longer and costs more than it saves.
## Questions
1. Why does he stand? Replay the policy on the cut and find the rule behind each decision without a move or press (waiting for a gap, for a dash, for the cast, no way over the lava, a target that cannot be reached, a hold). Count them by rule.
2. What would a person do there: which Spreader could he walk or dash to, and what keeps the planner from it?
3. Was the dash ready when the 13 volleys came, and did the 188 dodge ask for it?
## Scope
`agent/policy/`, `agent/macro/planner.py`, `tests/`, this file. Not the mod, `agent/env/`, STATUS, LOG or README.
## Acceptance criteria
- Causes with counts before any change. No change if none is worth it: say so with the figures.
- The largest cause fixed; shown on this visit and on at least two ordinary Spreader visits that must not get worse (time and HP in the whole-fight model of 192 or a better one, fresh seeds).
- No longer fights, no more lava entries. Hard rule 5. Tests that fail without the change; pyflakes clean; p99 of a decision in Asphodel not up.
- A live check with base, pass and revert bars.
## Report

### Recorded behaviour and replay

The live128 cut contains 75.93 combat seconds, 203 HP lost and 601 recorded decision frames. Elite Spreaders did 190 HP in 38 hits. Pairing each hit to its projectile death and grouping consecutive launches by shooter gives 81 individual fans in 27 three-fan bursts, with hits from 38 fans across 14 bursts. The count of 13 in the brief differs from this event-based grouping.

Replay used the recorded decision frames, the input journal for movement/button feedback and the production ShotView gates. The policy received visible observations, elapsed frames and the gated rows. Its movement and button matched in 546 of 601 decisions before the change. It reproduced 228 of 254 recorded holds.

| Cause of recorded hold | Decisions |
| --- | ---: |
| Ranged guard rejects the chosen step and both adjacent headings while outside the predicted lanes | 136 |
| Ordinary combat hold within sword range | 58 |
| Waiting for spawns | 19 |
| Release between button presses | 6 |
| A reflex move has no acceptable substitute | 5 |
| Timed pellet dodge picks a stop | 4 |
| Replay picked a move or a press | 26 |

The baseline policy ends at the ranged guard's final hold on 139 replay decisions. CombatApproach offered a routed walk on 128 of those. The preferred heading passed the non-pellet checks and was blocked by a pellet lane on 117. Another guarded walk was open on 134, closed ground towards a visible elite on 49, and left a straight dry line to that elite on 15. A guarded dash closed ground on 34 and kept its full landing span within sword reach on 10, split evenly between the third and sixth elite Spreaders. Most available sideways walks offered no approach to a visible shooter.

The dash was ready at the decision preceding all 81 launches, including the starts of all 14 bursts that landed a hit. The timed rule ran at 20 launch decisions, including at least one fan in nine of those 14 bursts. Its options are walks and a stop. The separate release and geometric dash checks asked for no dash at the launch decisions that led to hits. At impact, the latest journal entry was a hold for 11 hits and a walk for 27. Ten of the 11 holds replayed as the ranged guard's route veto. Impact counts use the last decision's observation time, which can precede the delivered keypress.

The visible boon tray carried Slow Projectile throughout the cut, so ShotView supplied zero rows. The visible-charge extrapolation still assumed 450 units/s. From 38 linked launch and death pairs, muzzle-to-death distance divided by elapsed time gave a median of 227.5 units/s, spanning 226.2 to 229.4. That is an offline estimate from the logging ledger. It explains why a predicted lane can already have passed while pellets still reach the hero. Applying a slower estimate alone increased holds in replay and extended the modelled fight, so the timing calculation and the ShotView gate stay as they were.

### Change and verification

After the preferred walk and its adjacent alternatives fail in an ordinary Asphodel combat room, the sword policy can dash to a visible, vulnerable Spreader if the competing zones are pellet lanes, the dash is ready and there is nobody already in reach. Every possible landing must be dry, within sword range and have a clear line to the shooter. The existing dash score still checks the other landing hazards and rejects failed headings. Existing reflexes choose first. The new rule uses the same visible targets and zones already in the policy.

On the recorded path the rule selects a dash on eight held decisions across three clusters. Multiple choices in a cluster are retries against the recorded stationary pose. Overall replay holds fall from 231 to 223. Untraced decision CPU p99 on the same 601 observations was 4.59 to 4.40 ms.

The whole-fight model from 192 ran one fresh paired seed per layout. The live128 fixture preserves the six elite Spreader placements and the two spawn groups, with physical pellet speed halved for the visible boon. Damage and second counts below are model outputs. The model omits the spawner and swarmers, and overstates both time and pellet damage in live128. Its figures compare the two policies under the same assumptions.

| Layout | Seed | Clear time (s) | Pellet HP | Lava entries | Decision CPU p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| live128 B_Combat10 | 3300 | 150.6 to 128.8 | 650 to 505 | 1 to 0 | 6.48 to 4.82 |
| live097 B_Combat06 | 3301 | 94.8 to 85.0 | 10 to 5 | 0 to 0 | 27.63 to 14.76 |
| live104 B_Combat06 | 3302 | 35.6 to 35.6 | 10 to 10 | 0 to 0 | 81.28 to 62.47 |

Against the live128 model baseline of 130 pellet hits and 150.6 s, taking a different lane-clear walk with a straight dry route gave 137 hits in 154.3 s. Halving the policy's inferred pellet speed gave 86 hits in 175.3 s. Halving it and admitting the original heading when the timed model predicted a clear walk gave 97 in 187.8 s. The close dash was the trial that reduced both hits and time.

Commands used the Hades interpreter and shared lock. The analysis directory contains the scripts, the original policy snapshot, traces and model outputs.

- `diagnose.py live128 B_Combat10 --variant reproduced`, `diagnose.py live128 B_Combat10 --variant shipped` and `summarise.py reproduced`. The timing runs used `--timing`.
- `whole_fight.py "$PWD" TAG SEED_RANGE ROOM` with `PWR=1.8` and `VARIANT` set to the arm. For live128, `LIVE128_SWING=20 LIVE128_CAST=55` uses the logged median sword and cast damage. Outputs are one pair per layout.
- `pytest -q` on `test_spreader_closing_dash.py`, `test_pellet_timing.py`, `test_bc05_hazards.py`, `test_bc05_combat_approach.py`, `test_ranged_stall_memory.py` and `test_shot_view.py`: 294 passed. Restoring only the original ranged method makes the new closing-dash regression fail with a hold, with five controls passing.
- `pyflakes scripts agent tests/test_spreader_closing_dash.py` and `git diff --check` passed.

### Live check for the lead

The game was running throughout this work. The full suite, broader fresh-seed model checks and live trial are pending. For the trial, use `runtime/analysis/330/codex/live_check.py CUT INPUTS` with cuts of comparable rooms, and report clearance, total and Spreader HP, fight time, lava contacts and decision CPU. The high-cost reference visit is 190 Spreader HP, 203 total, 75.93 s, one lava vignette onset and 14 ms logged CPU p99. An onset is a screen signal, so inspect the clip for the takeoff and landing when a dash could cause it.

Pass if matched elite-room visits lose less Spreader HP, with no higher total HP, clearance time, lava entry count or decision p99, and matched ordinary visits meet the same time and safety bars. Revert on a confirmed new lava landing from this rule or a repeatable worsening in the matched measures. With unmatched rooms, collect comparable visits before judging. Use HP and time per room, since a fight can take longer even while hits per volley fall.

## Added by the lead (2026-12-29)
The boon that slowed the pellets in this visit is the duo Slow Projectile (Athena and Dionysus), offered for the first time in the logged sessions and taken twice in live128 for its rarity. It switches off the rows of drawn shots (gate 5) and makes every timing for full speed wrong. HP a room with and without it (live116 to live128, without live122 and live124; episodes): Asphodel 106.7 (6 rooms) and 52.9 (155), Tartarus 20.6 (5) and 19.9 (323), Elysium 87.9 (13) and 99.0 (124). A small sample; it now ranks with the boons he takes only when nothing else is on offer (`rules._LAST_BOONS`).

## Review by Antigravity (2026-12-29): merge after fixes
- Fixed by the lead, each with a test: no closing dash while a Wave-Maker's wave is about (it also kept the wave's own dodge from running); none before the bridge has sent a picture; none to a landing with anybody but another Spreader within sword reach; weak cards beside a duo of `_LAST_BOONS` are rerolled.
- Open, for the seed runs: with Slow Projectile the pellets are slower than the lanes say, so a landing can count as clear too early. All eight changed decisions of the replay were in that state.

## Paired runs (lead, 2026-12-29)
Seeds 700 to 709, 13 layouts, 130 pairs, old and new (difference, SE): 104.4 s, -3.7 (1.7); 13.7 hits, -3.3 (1.4); seconds in lava unchanged. **The gain is the layout with slowed pellets** (`128_Combat10`: 149.5 s, -33.3 (11.3); 136.7 hits, -46.7 (9.8)). Without it, 120 pairs: -1.2 s (1.4), +0.3 hits (0.6): no gain shown at the pellets' normal speed. In the same room at normal speed (`128_Combat10n`): -7.6 s (4.8), +7.3 hits (5.7), 10 lava entries against 5, none of them at a landing of this dash.

## Second review, by a fresh Claude session (2026-12-29): merge
- Since the same change makes Slow Projectile a last choice, the state in which the dash pays will be rare.
- With slowed pellets a landing can be called clear too early: one of three recorded clusters lands 16 to 17 units from a pellet at the measured 227.5 units/s. Left as it is, because the runs with slowed pellets gain all the same.
- Replays: 7,944 recorded decisions without an error, 8 changed (all in live128's visit). Decision p99 not up.
- Tests for four of the guards added by the lead. Not covered: a wall between landing and target, a non-pellet threat, the previous dash, the cast, crossing and spawn holds.
- In the live check look also at lava entries and the Spreaders' HP at normal pellet speed.
