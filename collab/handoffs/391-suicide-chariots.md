# 391: The suicide Chariots' ram
Status: CLOSED, no policy change
Owner: Codex
## Goal
The small Chariots that ram and burst (`ChariotRamDeathWeapon`, `ChariotSuicide`) hit him clearly less often.
## Context
- 287 HP in 29 hits over live139 to live143; in live143 110 HP in 11 hits (C_Combat03 50, C_Combat14 50, C_Combat13 10).
- `agent/policy/heuristic.py` has guards for Chariots. Look for earlier work on them in `collab/handoffs/` (search for `Chariot`) and `collab/STATUS.md`, and don't repeat what was tried and dropped.
- Logs `runtime/logs/liveNNN.jsonl`, decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`. Parse the JSON; the field order varies.
- The game's scripts: `EnemyData.lua`, `WeaponDataEnemies.lua` and the like in the installed game (read only; quote short cited excerpts only).
## Wanted
1. The cause of each hit in live139 to live143: what was drawn (wind-up, run, the Chariot in the picture or not), what the policy knew and ordered, whether the dash was free, whether there was a safe move or a kill in time.
2. Then the smallest change that saves most of them, if there is one. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; no unseen enemy's present place. No gate for estimated shots may change.
## Scope
`agent/policy/heuristic.py`, tests, this handoff. Not the mod, the environment or other handoffs.
## Acceptance
Tests that fail without the change; a replay of recorded decisions, with the count of changes outside such fights; a what-if with its assumptions stated; live marks (base rate per ram, pass, revert).
## Report

**Decision: no policy change.** The closing-speed candidate reaches too few recorded hits to meet this handoff's goal. Many blasts happen after an earlier dash, during a higher-priority dodge, or when the hero kills a wheel in melee. Those need separate evidence and carry different trade-offs. In particular, 368 parked its close-swing veto after simulation and 369 closed its early-cast experiment at the evidence gate.

### Count and attribution

The five completed Elysium cuts contain **37 positive-HP `ChariotRamDeathWeapon` events, 366 HP**, against 29 and 287 in the brief. I could reproduce live143's 11 hits and 110 HP exactly. I counted unique (game time, attacker type, HP after) entries per visit. The two live139 events at 4483.5513 have different HP after (250 and 240). Both count. I did not find a filter that reproduces the brief's aggregate.

| Session | Blasts | HP lost | Distinct visible wheels with a running pose | Blasts per running wheel |
| --- | ---: | ---: | ---: | ---: |
| live139 | 17 | 170 | 76 | 0.224 |
| live140 | 0 | 0 | 0 | — |
| live141 | 8 | 77 | 38 | 0.211 |
| live142 | 1 | 9 | 5 | 0.200 |
| live143 | 11 | 110 | 63 | 0.175 |
| Total | 37 | 366 | 182 | 0.203 |

The denominator counts each visible wheel once per visit when its pose reached running age (0.50 s or marked late). It is a proxy for exposure per ram. Some wheels can wind up again, and the numerator includes sword and cast detonations. Avoid comparing this denominator directly with 256's wheels-gone metric. The same cuts show 242 distinct wheels seen at any pose age.

The installed `EnemyData.lua` lines 3332–3346 give the small Chariot a 0.50 s wind-up, a 6 s chase timeout and a separate self-destruct weapon. `WeaponData.lua` lines 13691–13716 identify the self-destruct callback and separate death weapon. A death-weapon hit alone cannot distinguish a ram from a kill. Damage records supply the attacker type, so I matched by type, proximity, disappearance and, where available, enemy death and outgoing damage. All selected sources were visible in at least one bridge observation within 0.084 s of the blast. Some of those observations fell between policy decisions. The policy replay received only `obs` and recorded elapsed frames. Diagnostic damage, deaths, timestamps and hit attribution stayed outside it.

### Cause table

Times are game seconds. Distances are world units from the last relevant observation or decision. Dash availability is the policy's one-charge estimate (0.85 s from the last dash order) and the replay's guard state. At least about 0.052 s is needed for a dash press to protect. A checked move below passed the policy's local clearance rules. Movement and lethality after a substituted decision are uncertain. A possible earlier cast requires visible ammunition and an open attack window plus time for root and projectile travel. No newly proposed cast was demonstrated to kill safely in these windows. An asterisk marks ambiguity in source, timing or the replay.

| Live | Room, time (HP lost) | Drawn cue, order and escape or kill evidence |
| --- | --- | --- |
| 139 | C_Combat10 1493.1663 (10) | Source visible at 215 with no charge cue. Dash ready. Stopped to swing and the sword killed it at blast range. Vetoing the swing interrupts that immediate cause. A safe finish still needs spacing. |
| 139 | C_Combat14 1561.2020 (10)* | Likely a young wind-up (0.28 s, 186 units) killed by a previously fired cast. Dash recharging after crossing another wheel. Walked right then paused. A checked walk at the kill instant or a way to cancel the cast was unverified. |
| 139 | C_Combat14 1566.9792 (10)* | Visible runner. Dashed through at −0.430 s then walked up and up-left. Source absent at the final cast order. Last visible source was 240 units away and no lethal blow was logged, so the immediate blast attribution is weak. Candidate starts that dash one decision earlier. |
| 139 | C_Combat04 1900.8256 (10) | Elite running at about 640 units/s. Dash right, walk down, second dash order during conservative recharge, then down again at 7 units with the cue gone. The checked final walk came only 0.049 s before impact. Two Rush hits failed to finish it. |
| 139 | C_Combat04 1924.1022 (10) | Wound up visibly, then sprinted from 173 to 133 as the bow crossing ordered right with dash ready. The wheel guard yielded. Could not establish a dash safe from both. Earlier sword hit was nonlethal, with no cast ammo in the final window. |
| 139 | C_Combat03 1946.4192 (10) | Visible elite wound up on the approach up. Dash ready. Last decision was 0.269 s before damage, with the source still winding up at 256. It broke into a run before the next decision. Candidate finds a checked up dash on that last decision, but the protection window leaves little margin. |
| 139 | C_Combat03 1949.7847 (10)* | Elite pursued through the gap from −0.438 to −0.156 s between decisions. Recharge ended in the gap. Policy then walked left with the source at 206. Candidate offers a checked down-right step. Neither a clean dash nor a kill before contact was shown. |
| 139 | C_Combat03 1951.1249 (10) | Long visible pursuit, 135 units at the last input. Walk escape changed heading while recharging and no decision followed in the final 0.236 s. The wheel was still present at 67 between decisions. No late kill or ready dash. |
| 139 | C_Combat04 4220.4956 (10) | Young elite wind-up became a run at the last decision, 135 units. Bow crossing held up-left. Dash had just recharged and ammunition was empty. A joint bow-and-wheel escape was unverified. |
| 139 | C_Combat01 4475.5234 (10)* | Two closing visible wheels. The rightward input at −0.236 s differs from the replay hold. Dash recharged only on the final decision, 0.017 s before impact. Candidate earlier side-step is clear locally only. No cast ammo. |
| 139 | C_Combat01 4475.5625 (10)* | Same pack. Second wheel visible 87 units away at the final up walk. Dash ready for 0.057 s with no checked dash chosen. Safe escape from both blast paths was unproven. No cast ammo. |
| 139 | C_Combat01 4479.7588 (10)* | Visible group chased through and after the up-left dash. Walk bent left then down-left while recharging. Nearest plausible source differs from the wheel the guard prioritised. A checked turn alone did not clear the group. |
| 139 | C_Combat01 4480.0049 (10)* | Same group. Spear forced down-right then down/dash at −0.016 s, too late for protection. Running source attribution is uncertain in the pack. No earlier checked action covers both threats in the replay. |
| 139 | C_Combat01 4483.5513, HP to 250 (10)* | One of two simultaneous group blasts. Running visible wheel, with the pair plausibly at 39 and 114 units between decisions. Recharge still active at the final down walk, −0.086 s. No verified finishing shot before contact. |
| 139 | C_Combat01 4483.5513, HP to 240 (10)* | Same closing pair and down walk. The two blast sources are interchangeable in the log. No dash ready at the final input. |
| 139 | C_Combat01 4483.5850 (10)* | Third blast, shortly after the pair. Guard held at −0.002 s with dash just ready and no certified exit. Another wheel still had a running pose. Too late for a new dash or kill. |
| 139 | C_Combat01 4497.7788 (10)* | Dash on one wheel, then conflicting ranged walk and wheel walks while another closed to 71 units. Recharge active. Candidate changes an earlier walk but shows no joint escape through all subsequent threats. |
| 141 | C_Combat05 1278.1864 (10) | Guard crossed runner, then source stopped at roughly 203 without pose. Attack during recharge dealt a dash-strike hit and continuing Rush damage finished it beside the hero. Suppressing the press changes the damage sequence, but Rush damage was already in play. |
| 141 | C_Combat05 1293.2900 (10) | Visible runner closed to 64 between decisions. Ranged walk took priority although dash was ready. Earlier sword damage failed to finish it. Safe replacement needs simultaneous ranged and wheel clearance. |
| 141 | C_Combat09 1458.7397 (10) | Runner visible at 44 on the last decision. After a 0.257 s decision gap, the wheel dash came only 0.024 s before the hit. No replacement in the closing-speed replay. |
| 141 | C_Combat04 1615.1809 (10) | Visible stationary elite close by. Dash ordered up for another threat at −0.293 s. Demeter Call and Rush damage coincided at −0.033 s and killed it beside the hero. A new press at that point could not cancel the Call or restore dash. |
| 141 | C_Combat09 4106.2964 (10) | Source lacked a pose and was close. Preceding down-right approach and attack during recharge. Sword killed it. Candidate earlier walk has no verified follow-through. |
| 141 | C_Combat09 4115.6875 (10) | Had a running pose but was stationary by death. Approach reversed down-right and swung with dash ready. Guard treated contact as infinite in the replay. Sword finished it in blast range. Spacing or withholding that swing changes the kill. |
| 141 | C_Combat05 4745.6997 (10) | Visible runner at 55. Three ballista walks down-left overrode the wheel guard with dash ready. A dash clear of both was unverified. |
| 141 | C_Combat05 4748.6597 (7) | Visible runner stopped during the up approach, then sword killed it at 93 units. Dash was ready. Candidate finds an earlier checked dash, but the changed path and kill timing are unknown. Vetoing the attack would remove its immediate kill trigger. |
| 142 | C_Combat03 1745.1926 (9) | Visible elite runner closed to 44 after the up-right dash. Alternated checked wheel walks, then spear escape up-left on recharge. No late dash or clear joint escape established. |
| 143 | C_Combat03 2620.8704 (10)* | Two visible runners. Approach up then ranged steps, dash ready. Wheel walk down-right at −0.035 s was late. Candidate finds an earlier checked up-right dash before the ranged steps. Survival of both runners after crossing is unverified. |
| 143 | C_Combat03 2620.9094 (10)* | Same pair. Other runner was at about 47 units between the last input and this blast. Corresponds to the same candidate dash, so this is one opportunity for two hits. No cast ammo. |
| 143 | C_Combat03 2626.9275 (10) | Visible runner survived the up-left dash and stopped without a pose. Reversed down-right then stood to dash-strike during recharge. Kill triggered the blast. Candidate only moves the earlier dash forward by one decision. |
| 143 | C_Combat03 2630.0454 (10) | First visible approach at −0.194 s. No cue at attack press, then very young wind-up. Dash ready. Thrust wave and sword killed it within about 0.07 s of the press. Skipping that attack removes the immediate trigger. |
| 143 | C_Combat03 2634.0510 (10) | Visible runner survived the left dash and closed through the up-right and up walks on recharge. The candidate moves the left dash one decision earlier. No evidence it would finish the wheel or retain protection later. |
| 143 | C_Combat14 2920.5659 (10) | Visible runner survived Rush, lost its pose, and was at 215 when the hero pressed attack during recharge. Dash-strike finished it. Spacing instead of the swing removes the immediate trigger. |
| 143 | C_Combat14 2926.7476 (10) | Winding at age 0.15 s, 196 units, dash ready. Attack fired a lethal thrust wave at close range. No cast ammo. A walk without the swing changes the immediate trigger. |
| 143 | C_Combat14 2928.4888 (10) | Winding at age 0.05 s, 185 units in the last decision. Dash ready. Stationary attack killed it before the ram; no cast ammo. Withholding the press changes the immediate trigger. |
| 143 | C_Combat14 2934.9834 (10) | Visibly winding at age 0.13 s, 227 units. Dash ready, no cast ammo. Attack killed it during the wind-up. A different kill needs more spacing. |
| 143 | C_Combat14 2970.7122 (10)* | Visible runner, 133 units at the final input. Bow crossing blocked the wheel guard with dash ready. Baseline and recorded approach headings disagree earlier. No candidate that clears both, and no cast ammo. |
| 143 | C_Combat13 5570.5723 (10)* | Visible runner closed from 218 to 45 after recharge. Recorded up/up-left then checked up-right too late. Base replay already dashes at −0.136 s and does not reproduce the recorded order. Candidate advances that dash by one decision. This is weak evidence of an improvement. |

### What-if and verification

I tried one uncommitted variant. For a visible running wheel and an idle-button walk that heads towards it, add the hero's projected 540-unit/s walking speed to the estimate of the closing speed when deciding urgency. Keep the existing crossing timing, hazard priority and dash landing checks. This assumes the intended heading would carry the hero towards the wheel at that speed, although a wall, a turn or a shorter held step can reduce the approach.

- Applied-input replay compared **45,873 decisions** in the five Elysium cuts. It supplied recorded movement and button feedback to both branches. The candidate changed **279** movement, button or aim decisions, with **zero outside wheel fights**. One in-fight heading changed after all wheel rows disappeared. The base matched the recorded movement and button in **200 of 213** distinct decision frames from the final 0.75 s before the hits. It uses current code, room geometry and logged observations, with no reconstructed shot view or asynchronous input timing. See the table for material live/replay disagreements.
- Within 0.55 s of the blast, **13 of 37 hits** had any changed order, **8** had a new earlier dash, and **2** had a new dash whose ideal protection window overlaps the original blast timestamp. One of the two also had a covering base-replay dash. Thus the frozen-time check finds **one newly covered timestamp**, live139 1946.4192. It assumes 0.052 s onset and 0.24 s protection with no root or delay. An earlier dash can change where or when a wheel detonates, including those eight cases where the recorded timestamp is a poor predictor. These are decision comparisons, so none is a demonstrated saved hit.
- In handoff 240's closed-loop sword model I ran seeds 0–11 for each combination of normal or elite, one to three wheels, and decision intervals of 0.105 and 0.15 s. With the model's forward-impact trigger the candidate improved from **56 to 28 hits per 288 wheels**. With its contact-only trigger it regressed from **181 to 195 per 288 wheels**. The largest contact-only cell regression was **22 to 26 hits per 36 wheels** (normal triples, 0.105 s). The model has simplified walls, sword blows and wheel tracking. The outcome is sensitive to the trigger, and the recordings have no exact trigger or invulnerability telemetry.
- Analysis scripts and outputs are in `runtime/analysis/391/`. Ran `cut.py LIVE` and `audit.py LIVE` for live139–143, `replay.py LIVE base|closing`, `compare.py`, `coverage.py` and `sim.py COLLISION CADENCE` through `runtime/analysis/353/run hades-391 ... </dev/null`. Cuts took 1.02–2.93 CPU s per live, replays 2.84–8.45 CPU s, and simulation cells grouped by collision and cadence took 0.30–1.09 CPU s per invocation. The first simulation wrapper failed to extract the candidate source correctly. The corrected wrapper completed all four invocations.
- The same lock ran `-m pytest -q -p no:cacheprovider tests/test_flame_wheels.py tests/test_chariot.py tests/test_elysium_traps.py` with **111 passed**, and `-m pyflakes agent/policy/heuristic.py tests/test_flame_wheels.py tests/test_chariot.py tests/test_elysium_traps.py` exited cleanly. `git diff --check` passed. No changed behaviour to regression-test. Full-suite and live checks were outside the delegated scope.

### Live marks and open points

For any subsequent candidate, use the same blast attribution and count over at least 60 distinct wheels with a visible running pose. Baseline **0.203 blasts per exposed running wheel**. Proposed pass at **0.14 or below** and revert at **0.25 or above**, or if median combat time in comparable wheel visits grows by a quarter as in 256. Keep actual HP per exposure and prior 256 accounting alongside this rate. Separate sword-triggered and contact-triggered blasts to catch a transfer between causes. Intermediate results need more exposures. These are proposed marks for future code, since this handoff has no live policy candidate.

The exact blast collision shape and event timing remain uncertain, as do the exact wheel IDs in clustered bursts. The per-ram denominator is a running-wheel proxy. The brief's aggregate remains unreconciled. A recheck of a candidate needs closed-loop evidence covering both contact assumptions and the competing bow, spear and ballista guards.

### Lead's note
The brief's 29 hits and 287 HP counted `ChariotSuicide` only and left out `ChariotSuicideElite`; the report's 37 and 366 are the right totals.
