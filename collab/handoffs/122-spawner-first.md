# 122: Reach the spawner instead of farming what it spawns
Status: DONE (merged; live check in live082)
Owner: Codex
## Goal
When a visible spawner keeps producing enemies, the hero crosses to it and kills it, instead of fighting its spawns from the wrong bank until the step limit.
## Context
- live080 (seed 84), B_Combat02 at depth 18, log `runtime/logs/live080.jsonl` in the main checkout, frames about 65826 to 78900 (`"k": "obs"`, observation is a JSON string in `d.obs`). Inputs: `runs/20261217T143429Z-heuristic-live080/inputs.jsonl`. Read the log in a streaming way; it is over 650 MB and a game is running on this machine (use `nice -n 19`).
- The elite spawner (`LightSpawnerElite`) stood at (3692, 6571). From about frame 66800 the hero hovered at x 3400-3900, y 7350-7800 for about 11 minutes, killing over 100 `SwarmerElite`, with the spawner never hurt. Health went from 46 to 1, and at least one Death Defiance was used (count them from the log). Episode 63 ended in a step limit; episode 64 was the retry.
- At frame 78708 a dash "up_left" from (3492, 7447) landed at about (3256, 7188). From there the hero walked (3511, 7060), (3140, 7110), (3283, 6994), (3144, 6839), (3444, 6690) and killed the spawner within about 130 frames. So a route existed the whole time.
- Earlier work on this room and on banks: handoffs 094, 106, 108, 112. Brief 121 (standing still) is in progress on another branch and covers a hero that does not move; here the hero moves but never advances on the spawner.
## Scope
May edit: `agent/policy/`, new tests in `tests/`, this handoff's Report. Must not touch: `agent/env/`, `mod/`, `scripts/`, AGENTS.md, STATUS, LOG. Policy input is the visible observation only, never `info`. Do not touch the running game, `runtime/` or the main checkout's branch.
## Acceptance criteria
- State the cause with evidence: target choice, route search (budget, remembered failures, reset by each kill), dash gate, or a mix.
- A fix that is general (any spawner, any room), not keyed to this room or these coordinates.
- A regression test built from a small excerpt of the recorded geometry that fails before and passes after.
- Replay of other live080 rooms with the old and new policy: report how many decisions change and where.
- `python -m pytest -q` on the policy and navigation tests, pyflakes on `agent scripts`, through `/opt/miniconda3/bin/conda run -n hades`, at `nice -n 19`. Not the full suite while the game runs.
- Commit on `fix/122-spawner` only. No pushing. Live behaviour is untested unless a live run shows it: say so.
## Report
- Live080 recorded 110 distinct SwarmerElite deaths in the handoff window and one Death Defiance, first logged at frame 72680. The spawner appeared at 66698 with the hero at 46 HP. Its armour stayed full until 78770, after the up-left dash at 78708. It still had 3% HP at 78932 and was absent at 78934. The brief's roughly 130-frame estimate describes the approach and first swings. Episode 63 hit 1,800 steps and episode 64 cleared with 1 HP.
- The spawner already outranked Swarmers in the base kill order. Across lava, the reachable-target selector preferred attackable enemies even when the spawner had a route under search. Adjacent attack and punish rules could also switch targets. In an instrumented replay up to the dash, the integration baseline requested 1,091 Swarmer approaches and 586 spawner approaches. Of 473 island requests for the spawner, 40 reported no route and none returned a planned dash. Ordinary target switching did not reset the visit-wide budget. Damage to Swarmers reset the island progress counters and restored the full pulse check, so those counters could miss a stalled crossing.
- The policy now retains a visible spawner selected across mapped lava through the crossing and ensuing approach. Dry-bank recovery stays centred on it, and damage to summons does not count as progress towards it. The existing hazard reflexes and route safety checks still run. The selection uses visible archetype and geometry without a room-name or coordinate rule.
- The frame 74800 regression uses a small observation excerpt and the locally generated room grid. The integration baseline failed both new tests. The revised policy passed both, including reaching safe melee range and issuing a swing with the recorded bank geometry. With fuller static snapshots and a 400-decision limit, it reached from frame 74800 in 342 decisions after the baseline failed. Both policies reached from the late dash pose in 21 decisions. Three other starting poses, frames 71200, 72400 and 78000, still failed within the limit with either policy.
- Paired replay of live080 against integration covered 24,374 decisions in 64 episodes. Only B_Combat02 at depth 18 changed, with 916 of 1,800 decisions in episode 63 and 195 of 780 in episode 64. Across the other 62 episodes, 0 of 21,794 decisions changed.
- Targeted pytest for the heuristic, navigator, Unstick, combat approach, narrow bank and spawner tests returned 430 passed and 2 skipped. Pyflakes on `agent scripts` and `git diff --check` passed. Commands used `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q` with the selected test paths and `python -m pyflakes agent scripts` through the same environment. The recorded-geometry tests used `HADES_TEST_RUNTIME` to read the main checkout's runtime grid.
- No live validation. The static simulation checks route and swing selection. The recorded-frame replay compares policy decisions and feeds the same recorded applied movement and buttons to both policies.

### Round 2

- Merged integration through handoff 121. The policy can swing at a nearby visible summon with a wind-up or recent release while keeping the spawner as its route target. A swing shares the planned movement when the headings agree. Otherwise, it takes one stationary decision. Existing dodge and hazard checks take precedence, and defensive swings are spaced by at least 12 decisions during pursuit. The 8-decision variant gave 50 attacks in the recorded close-range replay but needed 1,490 decisions to cross from 71200 with the repeated bite cue. The 12-decision variant gave 38 attacks and crossed in 1,066 decisions under the same cue. Summon damage does not advance the crossing timer.
- Release a spawner when its approach reports no route after ordinary and escalated search allowances are spent, or after 640 decisions without progress. New ground along the route or a new best approach distance can extend the attempt. At 72400, repeated approaches over the same ground reported 105 units of progress every few decisions while the best distance stayed flat. The new timeout discards this repeated credit. Each released target has a 48-decision cooldown. Another visible spawner may be selected, or normal targeting resumes.
- Open-loop live080 replay covered frames 65820–78940 inclusive, with 2,436 exact frame matches between the action records and B_Combat02 observations. The 497 decisions with a SwarmerElite within 200 units gave 89 attacks, 42 dashes and 0 casts on integration with 121, 2 attacks, 42 dashes and 0 casts on round 1, and 38 attacks, 42 dashes and 0 casts on round 2. This exact-frame join produced a smaller sample than the review's 534. Both policies received the same recorded applied inputs. Round 2 changed 51 decisions versus round 1 across the full window, 29 in episode 63 and 22 in episode 64.
- Closed-loop results below stop at the first aimed, unobstructed sword swing within range of the spawner, or at 1,800 decisions. Parentheses give all attacks through that point, including the spawner swing. Enemies were frozen at recorded positions. The repeated bite variant added a synthetic nearby Swarmer with a fresh bite-release cue at each decision. There was no damage or enemy response simulation. There were zero dashes and zero wet landings in these eight comparisons.

| Frame and added bite cue | Integration with 121 | Round 1 | Round 2 |
| --- | --- | --- | --- |
| 71200 without | 607 (1) | 599 (1) | 599 (1) |
| 72400 without | Timed out (360) | Timed out (0) | Timed out (26) |
| 74800 without | 424 (1) | 342 (1) | 342 (1) |
| 78000 without | Timed out (0) | Timed out (0) | Timed out (0) |
| 71200 with | Timed out (360) | 599 (1) | 1,066 (90) |
| 72400 with | Timed out (360) | Timed out (0) | Timed out (159) |
| 74800 with | Timed out (360) | 342 (1) | 454 (39) |
| 78000 with | Timed out (360) | Timed out (0) | Timed out (159) |

- Round 2 deferred the spawner twice from each of 72400 and 78000, with and without the added bite cue. It still failed to cross from those poses within 1,800 decisions. At 72400 without the added cue, the closest distance improved from 913 to 724 units versus round 1. The frozen poses compare behaviour only and cannot establish survival or clear rates. The game was left alone.
- Tests cover the bite response and route resumption, cooldown after search exhaustion, a second spawner, repeated progress at the same pose, and same-bank combat. Targeted pytest for the heuristic, navigator, Unstick, combat approach, narrow bank, still-stall and spawner tests returned 452 passed and 2 skipped. Pyflakes on `agent scripts` and `git diff --check` passed. Python checks ran through `nice -n 19 /opt/miniconda3/bin/conda run -n hades`.

### Lead follow-up after the Claude review of 3229100
- Stall limit 640 -> 400 decisions. The reviewer found both simulated crossings still finish (599 and 342 decisions in total; longest gap without progress 364), and the live080 trace then releases. The pause after a timeout is 150 decisions (48 after a spent search); 150 is a judgement, not measured.
- The defensive swing now answers any enemy in reach that is winding up or has just fired, not only Swarmers. Test added with a bomber.
- The same fault showed up live in a second room: live081, B_Combat07, depth 17, from frame about 12893. The hero paced the south bank for about 35 s, reached the spawner by frame 13877, took its armour to 52%, was pushed back across the lava and had not returned by frame 15188; HP went from 97 to 8, then one Death Defiance.
- Replay of that fight to frame 15150 (522 joined decisions, recorded movement fed back, so it compares decisions and not outcomes): main never holds the spawner as its goal; this branch holds it on all 522. Attacks 22 on main, 12 here; dashes 20 and casts 6 on both; idle 30 and 43.
- Targeted tests: 353 passed, 2 skipped; pyflakes clean. Not yet re-reviewed, not run live.

### Lead follow-up after the Grok review of 3229100 (request changes, both findings taken)
- Pacing new ground still counted as progress. Pursuit now also ends after 800 decisions without getting 105 units nearer. On the recorded hover it releases at frame 75658, through the 400-decision limit (3229100 never released there); the 800 limit is covered by a test only.
- After giving up, the hero still walked at the same spawner, because the normal kill order ranks it first, and the narrow-bank counter and pulse were wiped. A spawner on its pause is now left out of target choice unless it is the only enemy, and the bank state is kept. Both tested.
- Simulated crossings unchanged by this (same times as in handoff 123). 521 targeted tests passed, 13 skipped. Not re-reviewed.
