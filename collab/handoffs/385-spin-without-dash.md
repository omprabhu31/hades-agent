# 385: The elite Shield Shade's spin when the dash is spent
Status: DONE, reviewed by a fresh Claude session (merge) and a fresh Codex session (merge after fixes, taken); live check open
Owner: Codex
## Goal
The spin that follows an elite Shield Shade's punch (`ShadeShieldSpin`, `ShadeShieldUnitElite`) hits him clearly less often.
## Context
- 258 and 284 made the present dodge (`_ShieldSpin`, `_ShieldSpinZone`, `_shield_spin_zones` in `agent/policy/heuristic.py`; both handoffs hold timings and models).
- `runtime/analysis/258/spins.py LIVE`: 31 of 166 spins hit in live120 to live139, 13 of 39 in live140 (280 HP, 198 of it in C_Combat11, where that attempt was as good as lost).
- `runtime/analysis/383/shield140.txt` (from `383/shield.py`): his place, the Shade's pose and launches, and each order around the 13 spins. A first look, not a finding: in several the dash went on the punch, so none was left for the blows 0.35 and 0.45 s after it; in others he walked back towards the Shade between punch and blow; twice two Shades struck at once; some Shades lunged about 450 units instead of 265.
## Wanted
First the cause of each hit (what he saw, what he ordered, dash free or not, was there a safe move). Then the smallest change that saves most of them, for example keeping the dash for the spin when a walk avoids the punch, or not walking back into the circle. A report that no good change exists is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`.
## Scope
`agent/policy/heuristic.py` and tests. Not the mod, the environment, or other handoffs.
## Acceptance
Unit tests that fail without the change; a replay of the recorded decisions (which change); a what-if with its assumptions stated (`runtime/analysis/258/sim_258.py` may be reused) that also counts the punch's hits; live marks (base, pass, revert).
## Report

### Diagnosis

Extracted the two live140 rooms once with the shared lock. The cuts contain 2,305 observations in C_Combat11 and 2,401 in C_MiniBoss02. The damage ledger contains 18 distinct spin blows for 192 HP in C_Combat11 and 6 for 59 HP in C_MiniBoss02. The 258 tally assigns some overlapping blows to both Shades and misses the delayed follow-up at 2768.72. Use its historical 13 of 39 as a matching-rate baseline, and use the distinct damage events for HP and blow totals.

The times below are estimated punch launches from recorded `obs`. The damage ledger and clock are used for attribution only. `clearance.py` checks the recorded last decision before each blow, using the measured strike centre, eight headings, 540 units/s, zero input delay, and open floor. It found a walk that could leave the ellipse in only one actionable case, the second blow after 2744.97. This is a local bound on each recorded path. A different earlier decision can change the position, and the bound does not establish that a walk or dash can clear actual terrain.

| Punch time | Spin blows | What happened and what was available |
|---|---:|---|
| 2709.58 | 1 | The punch hit despite the retreat. The policy ordered a dash that crossed into the circle at punch +0.18 s and was still inside for the second blow. Holding the dash one decision can line up both blows on the recorded clock. This approach failed the ordinary-lunge model below. |
| 2722.29 | 2 | The bridge saw the charge, punch and spin. The input cut has no policy decision between the punch and either blow, so dash availability and an actionable escape could not be established. |
| 2744.97 | 2 | The bridge saw the long pose between decisions. After the punch hit, the policy ordered a swing, then a walk when the short pose appeared with the preceding launch still visible. The dash was free. The branch selects it on that pose. |
| 2768.72 | 1 | The visible follow-up launch was about 0.75 s after the punch. The policy had ended its prediction, and walked back in with the dash free. At the last decision there was 0.008 s until impact. An earlier response to such a late follow-up remains unverified. |
| 2821.69 | 2 | A late close punch took the dash. He walked down after it, but both blows landed before recharge and before his walk cleared. No replacement punch dodge was verified. |
| 2827.66 | 2 | He retreated during the pose, then walked up-left and left as the Shade closed and the guard steered him. The dash was free. The recorded decision just before the first blow was already inside the policy's dash startup window. Neither replay selected an earlier dash. A guarded escape covering both blows remains unverified. |
| 2831.56 | 1 | The policy swung just before the punch launch and dashed right at +0.21 s. The Shade lunged 457 units. The first blow missed and the second hit before recharge or physical clearance. |
| 2847.19 and 2847.34 | 4 | The first Shade's punch took the dash. The second charged and lunged during that escape. Up then down improved one side of the overlap but left the hero inside both strike ellipses. None of the last-decision walks cleared them. Overlap makes attribution to each Shade timing-based. |
| 2857.89 | 1 | The policy dashed right towards the Shade from the edge, on the prediction. The second blow hit even though the order-to-hit time is within the policy's nominal protection window. The log does not establish why protection ended or failed. |
| 2865.56 | 2 | He walked up during the unusually long pose, turned back from over 600 units away, then stepped in as the Shade lunged. The replay had no tracked chain at launch. The dash was free and he turned up only after the Shade closed. |
| 2892.20 | 2 | He stopped retreating just before the launch, after the pose left the cue filter. The Shade closed 445 units. The short pose arrived without a usable preceding launch in policy, and he walked, then held, with a free dash. |
| 2901.54 and 2902.53 | 4 | The hero stood between the two Shades and took both punches. The input cut has no policy decisions in the two punch-to-blow windows. A policy response at those times could not be tested. |

### Change and replay

Recover a punch-to-spin chain when the same visible elite shows a fresh short pose at the expected follow-up interval from its visible recent launch, even if the original winding pose was missed. The existing spin guard handles it from there. A pose whose onset was not seen, or one without a visible preceding launch, keeps the old handling. No changes to punch dash thresholds or to the cue filter.

`replay.py C_Combat11 C_MiniBoss02` ran base and branch on recorded observations, feeding both the recorded input decisions. Replayed 994 decisions in C_Combat11 with no changes, and 970 in C_MiniBoss02 with four changes. All four belong to the 2744.97 chain and its aftermath. At frame 51633 the base walked up and the branch dashed down-left. The next two decisions retreat up instead of down-left. At frame 51645 the branch walks down-left where the base would dash up-right. This replay holds the original trajectory and only estimates the policy's actions.

`what_if.py` checks the changed dash against the recorded hits with a fixed enemy trajectory, assuming the order is executed and protection lasts from 0.06 to 0.23 s after the order. The punch had already landed 0.2329 s before the dash order. The two spin blows follow the order by 0.1143 s and 0.2158 s. In this timing model, punch hits stay at one and spin blows go from two to zero. Actual terrain, input timing, and live invulnerability can change that result.

`model.py 2 .105 270` and `model.py 2 .105 450` use the 258 open-floor model with 16 paired seeds per configuration, two Shades, 0.105 s decisions and 0.05 s input delay. The model uses a simplified punch lane, fixed lunge lengths, and no walls or other enemies. Base and branch were identical in each configuration. The ordinary lunge gave 0.062 punch hits, 0.938 spin blows and 6.604 s per fight. The long lunge gave 0.500 punch hits, 1.188 spin blows and 5.705 s. All fights ended with zero survivors. The original wind-up is sampled in this model, so these runs check for collateral effects.

Broader changes did not earn their place. Delaying certain first-blow dashes to try to protect both blows increased ordinary-lunge spin blows from 0.938 to 1.312 per fight. Preferring a physical exit from a predicted spin also increased the ordinary-lunge count, from 0.938 to 1.188 in the variant with the ordinary lunge projection. The retained change addresses one recorded chain. The spent punch dash, double attacks, long lunges and intervals without policy decisions still account for most of the damage.

### Verification and live marks

Commands ran under `runtime/analysis/353/run hades-385` with stdin closed. `-m pytest -q -p no:cacheprovider tests/test_shield_spin.py tests/test_ranged_stall_memory.py tests/test_camera_view.py tests/test_unstick.py` passed all 86 tests. Against the base module, the new recovery test failed and the no-visible-launch control passed. `-m pyflakes agent/policy/heuristic.py tests/test_shield_spin.py` and `git diff --check` passed. Offline scripts and outputs are in `runtime/analysis/385/`.

For the live check, use 258's existing near-spin marks, base 13 of 39 in live140 and 31 of 166 in live120 to live139. At 20 near spins the existing pass mark is at most 3 hit and the revert mark is at least 8 hit, or fight time increasing by a quarter. Record distinct punch and spin damage alongside the matching rate, and tag cases where the short pose recovered a missed punch. For those cases, verify that the selected dash protects the follow-up when it executes, and inspect any dash spent on a mistaken recovery. Full-suite verification, independent review and live verification are pending.

### Reviews and what the lead changed
Both reviews built the same case: another launch of the same Shade, then an ordinary punch wind-up 0.19 to 0.26 s later. The dash went on a spin that never came, and the punch was then ignored. It occurred in none of the 38 such pairs in the two rooms. Now a pose still drawn after 0.08 s turns the guess back into an ordinary punch; the dash already spent stays spent. Lead's change, tested, not reviewed again.

Limits named by the reviews: with a Shade slowed 1.25 times the dash covers only the first of the two blows, and at 1.5 times the recovery does not start. "Two spin blows to zero" is an upper bound: he had ordered a swing one decision before the dash. The model figures of the retained change are in `recovery-270.txt` and `recovery-450.txt`; `model-270.txt` and `model-450.txt` belong to a rejected variant.
