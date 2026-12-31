# 386: the sword Shades' strike out of the stun
Status: DONE (no policy change)
Owner: Codex (implementation); reviews: a fresh Codex session and a Claude session
## Goal
Fewer hits by the second swing (`ShadeSwordWeapon2`) of Elysium's sword Shades that come with no wind-up drawn, without fights with them getting noticeably longer. This swing cost 722 HP in 79 hits in live134 to live141 (among the 25 costliest weapons of each session).
## Context
- Measured in `runtime/analysis/386/` (live134, 136, 139, 141: `why.py`, outputs `why_LIVE.txt`): in most hits no `ShadeSword_PreAttack` was drawn in the 1.6 s before, and he had ordered his own swing 0.60 to 0.66 s before. His blow stuns the Shade for 0.5 s (`OnHitStun`); it strikes as the stun ends, just before his next swing lands.
- `_blade_zones` (232, 260) starts only from a drawn wind-up, and rests against three or more Shades after the first swing. It stays as it is for drawn wind-ups.
- Only about 1 blow in 10 is answered so (`answer.py`, `tab.py`): dodging after each swing costs far too much. **What tells them apart is the Shade's rhythm** (`cycles.py`, `ctab.py`, 1,427 launches): while he keeps striking it, the next pair starts 2.20 s after a second swing, and 2.55 s after a first swing or an overhead blow (2.55 = 0.35 + 2.20). Under a stun the blow waits for the stun's end. Game's files: `WeaponData.lua`, `ShadeSwordWeapon2`: `FireDuration` 1.0, `PostAttackDuration` 0.2, `PostAttackCooldown` 1.0.
- Under a stun `firedAgo` starts anew about every 0.1 s (0.52, 0.42, 0.30, 0.20, 0.10 s before one hit): the bridge logs the order to fire, which the stun holds back and nothing draws. **The policy must not use such a held-back order as a sign** (hard rule 5: visible information only). The rhythm counts from an attack he saw: a drawn wind-up followed by its swing, or a launch while the Shade was not stunned. Elites with armour are not stunned.
## Scope
May edit: `agent/policy/heuristic.py`, one new test file, `tests/test_sword_shades.py`, this handoff, `runtime/analysis/386/`. Not: the mod, `AGENTS.md`, STATUS, LOG, README, other checkouts.
## Wanted
1. From the logs: when exactly the blow comes, given the last attack seen and his own last blow (the end of the stun, the first or the second swing or both, how far the Shade steps, reach); in how many such cycles he was hit; how sharp the prediction is on sessions not used to fit it (fit on some, check on the others).
2. A rule that, when such a strike is due, has him out of it: a dash whose protection (0.06 to 0.23 s after its order) covers the blow, or a step out, or his own next swing held back, whichever costs least. One dodge per cycle at the most; after it he goes straight back to striking. The dash goes through the shared safety checks (`_safe_dash` and the zones of the others), and more urgent dodges keep priority. Nothing if the last attack was not seen, if he has not been striking it, or after a doubt (lost from view, a new wind-up drawn, dead).
3. Slow decisions (about 0.106 s each, sometimes 0.2) and a Chill of his that slows the Shade are thought of.
4. Say plainly if the gain is not worth the time it costs: expected HP saved and swings lost in a session, from the logs.
## Acceptance criteria
- Tests of the rule: due and dodged; not due; last attack unseen; a held-back order is not a sign; pose drawn (old rule only); lost from view; three Shades.
- Replay over recorded hits: in how many he would now be protected or out of reach at the blow, and how many dodges a session it orders in all.
- `tests/test_sword_shades.py` and the related Elysium tests pass; pyflakes clean on changed files.
## Report

**Decision.** Leave the sword policy as it is. The visible attack rhythm did not save any HP in either held-out session, even when the replay granted every requested dash a safe heading and a charge. There is no new runtime rule or rule-specific test file to merge.

### Fit and replay

- Fit on live134 and live136. Kept live139 and live141 apart until the timing and gates were set. `extract_386.py` cut the four logs once to decision observations and combat telemetry, under the shared lock. `measure_386.py` used the policy's `CueView`, a continuously visible Shade and a fresh launch after a seen pose. A fall in the drawn health bar near the launch disqualified it as an anchor. The candidate never renewed its anchor from a fire order during the ensuing stuns. Hero damage and the exact damage timestamps were used only to score and diagnose.
- The candidate allowed one dash per cycle, after at least two nearby-in-time health-bar drops, with a drop within 0.50 s before the next nominal attack. It rested with three or more sword Shades, an armoured target, a Demeter boon, lost sight or a new pose. The nominal attack was anchored at 2.20 s from a recognised second swing or 2.55 s from the first swing or overhead. The fitted second-swing hit was 0.46 s after that nominal time. The first decision placing the predicted hit 0.06 to 0.23 s ahead could request a dash within 340 units.
- Of 24 recorded second-swing hits in the fitting sessions, six could be matched to a preceding anchor by launch, time and attacker type. Five of those six were 0.422 to 0.498 s after the nominal attack. The other fell at 0.226 s. The two anchored hits out of 28 on holdout came at 0.291 s and 0.523 s, respectively 0.169 s earlier and 0.063 s later than predicted. The recorded replay could attribute no first-swing hit to a preceding anchor. It logged one first-swing hit over the four sessions.
- Among the anchored fitting hits with a logged prior hero damage event on that Shade, the gap to the latest event more than 0.04 s before the hit ranged from 0.042 to 0.514 s. The two anchored holdout gaps were 0.559 and 0.469 s. The latest hit alone did not give a reliable 0.5 s clock. Damage effects can land during or after the Shade's strike. The exact time at which the game ended the stun, and whether both swings were executed after it, could not be observed reliably on misses.
- For 46 second-swing hits with a uniquely matched nearby Shade in the bracketing observations, its median displacement varied from 34 to 44 units by session and the largest bracketed displacement was 115 units. These are frame-to-frame distances, with bracket spans up to 0.124 s, and include any motion in the interval. At the observation after the hit, the hero was 36 to 289 units from the matched Shade. These samples cannot establish the edge of the swing's reach or isolate its full step.
- Median decision spacing by session was 0.105 to 0.109 s. Sampled decision gaps within continuous segments reached 0.270 s, enough to miss the whole protection window. The candidate rested when the HUD showed a Demeter boon, so it provides no timing result for chilled Shades.

| Session | Split | Recorded second-swing hits and HP | Anchored hits | Dash requests | Hits and HP covered by dash timing | Attack orders in 0.47 s after a request |
|---|---|---|---:|---:|---|---:|
| live134 | Fit | 14 hits, 128 HP | 0 | 2 | 0 hits, 0 HP | 2 |
| live136 | Fit | 10 hits, 100 HP | 6 | 7 | 3 hits, 30 HP | 5 |
| live139 | Holdout | 11 hits, 77 HP | 1 | 1 | 0 hits, 0 HP | 1 |
| live141 | Holdout | 17 hits, 161 HP | 1 | 3 | 0 hits, 0 HP | 3 |

The replay counts any recorded second-swing hit in the assumed protection window of a new dash in the same visit. Giving the candidate the exact hit time under its other gates covered at most four of the fitting hits, all in live136, and zero on holdout. Across the four sessions three requests directly replaced recorded attack orders, two on holdout. The last column counts attack orders that could be displaced over a recorded median dash rest from handoff 260. The policy might delay some of those attacks and still land them. Actual swings lost, safety-checked landing positions, hits avoided by movement and changes in fight length require a movement replay or a live trial. With no timing benefit on holdout and no usable timing opportunity even with the true hit time, there was no basis to add a speculative dash, step or hold.

### Verification

- Shared-wrapper runs of `extract_386.py LIVE` for live134, live136, live139 and live141 finished in 1.06 to 1.40 CPU seconds each. Ran `measure_386.py live134 live136`, `measure_386.py live139 live141` and `crosscheck_386.py live134 live136 live139 live141` through the same wrapper. Outputs are in `runtime/analysis/386/rhythm-{fit,holdout,crosscheck}.txt`.
- Shared-wrapper `-m pytest -q` on 15 focused files covering sword and bow Shades, shield spins, Elysium rooms, traps, Splitters, Chariots, Asterius, the stadium, Theseus and ranged stall memory. **723 passed**. Pyflakes flagged an unused analysis import on the first pass. Removed it and reran pyflakes on the policy, sword Shade tests and four analysis scripts with no findings. `git diff --check` passed. The live-session budget excluded a full-suite run.

### The lead's check (`series.py`)

The candidate's clock started only from a launch after a drawn wind-up, which matched 8 of the 52 hits. With the last hit on him as the clock, 20 of 88 second-swing hits (live134 to live136, live138 to live141) follow another within 1.9 to 3.2 s, and in 12 of these 20 the next one comes within 0.05 s of the first end of a stun after 2.20 s. The rhythm is real, but at about 10 HP a hit this would save some 15 HP a session at best, and cost a swing or so in each of the other cycles. Not built.
