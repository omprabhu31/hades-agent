# 384: Elite Bow Shades' rapid fire
Status: DONE, reviewed by a fresh Claude and a fresh Codex session (merge after fixes); the rework rechecked by the Claude session (merge); live check passed in live154
Owner: Codex
## Goal
The rapid fire of elite Bow Shades (`ShadeBowRangedRapidFire`, `ShadeBowUnitElite`) hits him clearly less often.
## Context
- Damage by session (`hittop.py`): live131 50 HP in 5 hits, live132 166 in 17, live136 60 in 6, live138 37 in 4, live139 138 in 15, live140 120 in 12, none of note in live133, 134 and 135. Most of it in C_MiniBoss02, the Soul Catcher's room, where he lost 375 HP in live139 and 432 in live140.
- `agent/policy/heuristic.py`: `_BOW_POSE`, `_BOW_SHADES` (pose length, shots); `collab/handoffs/220-bow-shades.md` made the present dodge.
- Logs `runtime/logs/liveNNN.jsonl` (bridge, 1 to 2 GB each), decisions `runs/*liveNNN/inputs.jsonl` (joined by `frame`). Field order inside a log line varies from session to session: parse the JSON, don't rely on patterns.
## Wanted
First the cause of each hit: which shot of the volley, what was drawn (pose, aim line, the Shade in the picture or not), what the policy knew and ordered, was the dash free, was there a safe move. Then the smallest change that saves most of them, if there is one. A report that no good change exists is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`. An unseen Shade's present place must not be used. Estimated shots stay behind their gates; no gate may change.
## Scope
`agent/policy/heuristic.py` and tests. Not the mod, the environment, or other handoffs.
## Acceptance
Unit tests that fail without the change; a replay of the recorded decisions (which change, how many outside these fights); a what-if with its assumptions stated; live marks (base rate per volley, pass, revert).
## Report

### Cause

- In the two C_MiniBoss02 recordings, live139 lost 138 HP in 15 hits from 54 arrows in 18 volleys. Live140 lost 120 HP in 12 hits from 45 arrows in 15 volleys. Each hit matches its projectile death by timestamp and its launch by owner and volley number. Consecutive launches by the same Shade identify the arrow within the burst. The hit at 2712.874 belongs to a different Shade from the preceding hit at 2712.865.
- At release, 15 of the 27 shooters were inside the policy's cue box and 12 were in the wider picture beyond that box, using the recorded camera as a proxy for the picture. The detailed table at `runtime/analysis/384/evidence.md` records the last draw in the picture, the hero's visible target marker, the input sent, the guard that took precedence and dash availability around every hit. A marker can belong to a different Shade. The line evidence comes from the observed bow facing and the recorded flight. The logs do not separately identify any aim-line graphic. The audit's base dash options pass the ordinary dash checks at that look and still need the ranged and orb checks when applicable. Where the decision join is missing or the baseline replay disagrees with sent input, the table marks it.
- The melee exception allowed a swing or cast near an armoured Shade. Several shots at sword range arrived before the next effective input. At longer range, the generic ranged guard often chose to hold or walk along the line, and the bow guard yielded even when another walk met the same clearance. Some crossings stalled or reversed. A visible shot could still hit with a dash ready because the bow guard only walked.
- The per-hit findings below use the detailed table's recorded inputs and the baseline guard audit. Times are game seconds.

| Session | Hit time | Arrow | What led to the hit |
| --- | ---: | ---: | --- |
| live139 | 1713.996 | 2 | The crossing reversed after release. A checked dash was available. |
| live139 | 1716.566 | 2 | The policy held for an earlier crossing reflex. The dash was still recharging in the usable input window. |
| live139 | 1720.651 | 1 | The chosen diagonal stalled. A base dash heading was open, but the release was beyond the cue box and the bow rule worked from an estimate. |
| live139 | 1721.536 | 3 | The ranged guard held through the flight. The dash was recharging. The replay found a walk that preserves its clearance. |
| live139 | 1729.256 | 1 | A swing rooted him near an armoured Shade, then the ranged guard took the movement. The dash was ready before the arrow was seen leaving. |
| live139 | 1730.331 | 3 | The ranged guard changed the direction of the walk during flight. A base dash heading cleared at the later look, when the new guard's clearance and timing requirements still did not select it. |
| live139 | 1741.104 | 2 | He cast within sword range while the earlier dash was recharging. The bow guard had no active line at that look. |
| live139 | 1741.572 | 3 | The Shade was within the close exception. The ranged walk made almost no movement before the hit. |
| live139 | 1756.430 | 1 | He had already started a swing near an armoured Shade. The walk began too late to move far before impact. |
| live139 | 1757.408 | 3 | He walked close to a boundary and made little lateral progress. A dash heading appeared late. |
| live139 | 1782.019 | 2 | The ranged guard sent him along the line first. The revised guard finds an equally clear crossing step. |
| live139 | 1787.214 | 1 | The unknown-direction marker crossing reversed after release. A base dash heading was available late, with no seen launch to time it. |
| live139 | 1792.154 | 1 | An earlier reflex held the diagonal. The sent dash did not produce measurable displacement in the trace. Replay disagrees with that sent input. |
| live139 | 1792.592 | 2 | The ranged guard alternated a hold and an upward step without displacement. The dash was still spent. |
| live139 | 1812.203 | 2 | The walk turned across the line too late. A checked dash was available. |
| live140 | 2702.779 | 1 | The recorded walk reversed during flight. The baseline replay takes a different heading in this window, so its causal account is uncertain. |
| live140 | 2711.945 | 1 | The previous ranged dash was still recharging. The ranged walk slowed near the boundary. |
| live140 | 2712.406 | 2 | The ranged guard held. The dash was still recharging at the last usable look. |
| live140 | 2712.865 | 3 | The ranged guard was still holding. The revised guard found a checked dash before the hit. |
| live140 | 2712.874 | 1 | A second Shade's edge-of-picture arrow arrived during the same hold. The same proposed dash covers both impacts in the model. |
| live140 | 2722.697 | 1 | The launch and hit join, but the input trace has no joined decision in the usable window. |
| live140 | 2727.496 | 1 | The marker crossing changed direction and the dash was recharging. The baseline replay disagrees with the sent walk. |
| live140 | 2737.934 | 1 | An earlier ranged dash left him recharging. He turned across the line partway through the flight. |
| live140 | 2738.451 | 2 | The up-left reflex mostly followed the shot's axis. A base dash heading opened at the later look, but the revised policy did not find a qualifying escape. |
| live140 | 2738.898 | 3 | The ranged guard held. An up-right dash passed the checks when the arrow was due. |
| live140 | 2753.211 | 1 | The close exception allowed a cast before a shot from an armoured Shade. The next effective input had too little time to clear. |
| live140 | 2779.022 | 1 | The crossing turned into a weaker heading before impact. A checked dash was available. |

### Change

- An elite Shade with visible armour can still demand a crossing at sword range. Against the Soul Catcher, a crossing can replace a ranged guard's hold or walk if the same guard scores the new step at least as clear.
- In C_MiniBoss02, an elite arrow whose release and facing passed the existing sight filter can trigger a dash when the current step will be too slow. The dash must clear the line and pass the ordinary dash checks, the ranged guard's clearance where it is replacing that guard's action, and the Splitter orb landing check. Earlier emergencies and active dashes take priority. Shot timing comes from the existing visible bow cue and its stored facing at release. The measured hit offsets reached 57.1 units, and contact preceded the old estimate for reaching the hero's centre by a median of 0.042 s. The projectile export and its gates are untouched.

### Verification

- Under `runtime/analysis/353/run hades-384` with stdin closed, `runtime/analysis/384/cut.py live139` and the same command for `live140` cut the room once per log. `bash runtime/analysis/384/replays.sh </dev/null` reran both policies on the room cuts and the other Elysium rooms, feeding back the sent actions. `whatif.py` compared the plans. `runtime/analysis/384/decisions.tsv` lists the changed outputs and sent inputs by frame. In the Soul Catcher fights, 35 of 1,287 decisions changed for live139 and 30 of 970 for live140. No decision changed among 14,547 other Elysium decisions. Reviewers counted only two elites with more than one arrow left and 11 looks at a seen shot in that comparison, so it gives little evidence about the armour exception. The baseline matched sent movement and button in 1,211 of 1,287 and 817 of 970 decisions respectively.
- The what-if freezes the recorded enemies, re-aiming, impact times and competing hazards. It applies only post-release changes to the recorded hero's lateral position, using the policy's walking speed and 0.05 s input lag, or credits the proposed dash if its protection covers the recorded impact time. It puts two hits outside the arrow band by walking and covers six with the dash, including the two nearly simultaneous hits by one dash. That is 8 of 27 hits and 80 of 258 HP in these recordings. A previously ordered swing may delay a move or dash. Changed poses can affect collision, new danger and subsequent aim. Feeding back the sent actions preserves the recorded dash recharge, so the comparison cannot measure the cost of spending an extra dash. This is in-sample evidence for a partial improvement. The other 19 hits are unresolved in this model.
- Targeted pytest run of `tests/test_bow_shades.py`, `tests/test_longspears.py`, `tests/test_elysium_splitter.py`, `tests/test_spear_gap.py`, `tests/test_theseus_spear.py` and `tests/test_flame_wheels.py` passed all 219 tests. The armoured-close, equal-clearance and visible-elite-dash regressions each failed against the unchanged policy. `-m pyflakes agent/policy/heuristic.py tests/test_bow_shades.py` and `git diff --check` passed. Live efficacy and the full suite are pending.

### Live marks

Record launches and cluster by owner into volleys in comparable C_MiniBoss02 fights. The baseline is 27 damaging arrows per 33 volleys, or 0.82 hits per volley. After at least 33 new volleys, pass at or below the modelled rate of 19 hits per 33 volleys. Revert at or above the measured baseline of 27 hits per 33 volleys. Between those rates, collect more comparable volleys. Also record damage from other weapons and time to clear the room to show whether the extra dash use displaced another defence or prolonged the fight. Record time to clear in the other Elysium rooms as well, because the armour exception applies there.

### Reviews

Both reviews of `777b33d7` requested fixes before merge. The bow dash now runs after the other hazard guards have picked a move and only in the Soul Catcher room. It compares ranged clearance even for an ordinary step or hold. It checks other seen arrows over the full landing range and vetoes an uncertain arrow that might arrive there after protection. Splitter orbs are checked across the landing span and at each nominal stop. An imminent spear or visible wheel or chariot can veto the dash. A crossing that has made progress gets the full remaining flight time to walk clear. Dash protection is marked per decision for the final dash.

The eight new regression cases cover the next-room dash, the ranged veto in both rooms, a second arrow, spear and shard priority, the kept walk and the short orb landing. All eight failed against `777b33d7`. The rerun removed four changed decisions from live140. The model still covers eight hits and 80 HP, while requiring seven bow dashes in the two room cuts. The earlier replay and the revised one both feed back the sent actions, so the live cost of those dashes remains open. Live marks above apply to the revised branch.
