# 326: Theseus' spin, the second strike
Status: DONE, merged (reviewed by Claude and Antigravity); live check open
Owner: Claude (taken over from Codex, which ran out of usage)

## Goal
Fewer hits by Theseus' spin (`TheseusSpearSpin` and its forms with a god): in live127 16 of 43 spins hit, 236 of the 444 HP that his and Asterius' fight cost.

## Context
- `runtime/analysis/326/spins.py CUTFILE..` lists every spin with place, dash and hits; `score.py CUTFILE` (PYTHONPATH=checkout) what `dash_score` gave each heading. Cut files: `runtime/analysis/322/liveNNN_C_Boss01.jsonl` (made by `322/cut.sh LIVE C_Boss01`; live118 to live127).
- Launch 0.45 s after the wind-up is first seen; strikes 0.2 and 0.4 s after it. 15 of the 16 hits are the second strike. At that time everything within 445 units across (up and down counted as 1/0.64) was hit, everything from 447 on was not: the model's reach (470) is right.
- He dashes about 0.1 s after the launch, so the dash's protection covers the first strike and is over by the second. Dashes straight up or down (sectors 3 and 7): 1 hit in 24; the others 15 in 19.
- Two causes: (1) `dash_score` in `_evade_ranged` ranks by the worst clearance over both strikes, though the dash protects him from the first (2122.93 s: heading 1 with (0.67, 0.69) before heading 3 with (0.61, 1.0)). (2) In most of the hit spins the headings up and down were blocked by a wall: he walks away from Theseus during the wind-up, often up to a wall, and then has nowhere to go.
- Code: `_spin_zones`, `_stadium_threats`, `_SPIN_*` in `agent/policy/heuristic.py`; 229, 269, 311 in `collab/handoffs/`.

## Ideas (yours to judge)
- Rank a dash that is timed for the first strike by the second strike's zone alone.
- During the wind-up choose the walk by where the dash from its end can take him: for each walk until the launch, the best dash after it, against Theseus' place after his lunge towards him.
- A dash that a wall cuts short is allowed if it still ends outside the second strike (316 did that against Hades).

## Scope
`agent/policy/heuristic.py`, a new small module if it helps, tests, this file. Not Asterius' or Theseus' other attacks.

## Acceptance criteria
- On the recorded spins of live118 to live127: how many second strikes the new choice would leave him in, against the old one, by a simple forward model checked against what really happened; hits by Asterius, the thrown spear and the Wrath no more likely.
- Only what is on screen (hard rule 5): his place and wind-up while he is in view.
- Tests that fail without the change; p99 of a decision not above 1 ms more; pyflakes clean.

## Live check (proposal)
`spins.py` over at least 60 spins (two to four sessions). Base over nine sessions: 53 of 205 (0.26); live127 alone 16 of 43. Pass at 10 hits of 60 or fewer (0.17), revert at 16 or more (0.27); between them, go on to 120 with the same rates. At the old rate it passes by chance in 6% of cases; at 0.12 (the model gives 0.07 to 0.09, taken with a margin) it passes in 90% and is reverted in 0.2%. With 30 spins the two rates can not be told apart well enough. Look also at the hits by Asterius, the spear and the Wrath, which the model does not play.

## Report
In a closed-loop model of the recorded spins the hits fall by more than half, also in the five sessions that were not used for tuning. Not yet seen live.

### What was found
- **The second strike is decided by where he is, not by when he dashes.** Of 59 spins with him within 445 units at the second strike, 50 hit. No dash ordered before 0.155 s after the launch was seen to cover both strikes reliably. A later one (0.155 to 0.19 s) might, but there are 3 such spins, and decisions are 0.1 s apart. Not used.
- **He flies through the hero, but not always.** From 54 and 91 units away he still went 398; of 8 lunges from under 280 units, 4 ended short (live118 to live121). A first version that counted on the full lunge gave 4 hits of 78 if he passes and 22 if he stops at the hero (old policy: 17 and 18). The plan now needs a dash that is good in both cases.
- The heading of the dash alone gains little: Codex's draft (17 of 78 against 18) was replaced. The gain comes from the walk in the wind-up.

### Change
- `agent/policy/theseus_spin.py` (new): how far a step gets before a wall, and for a walk in the wind-up the clearance at the second strike of the best dash after it.
- `heuristic.py`, `_evade_ranged`: `spin_walk` takes another walk than the usual one only if it leaves clearly more room; `spin_dash` takes the heading that ends farthest outside the second strike, also one a wall cuts short. The zones of the spin carry the time left (`_SpinWindup`, `_SpinStrike`).
- Both only in `C_Boss01` on a known floor, and not while Asterius' swing or charge is due, a shot lane or lightning is drawn, or the Wrath runs. Neither goes into another threat's zone.
- Hard rule 5: his place, facing and wind-up while in view, and the room's map. Nothing new is read.

### Checks (`runtime/analysis/326/claude/`: `sim.py`, `grid.sh`, `cover.py`)
The model: from the first look at the wind-up the hero goes where the policy sends him, with walls; Theseus lunges at him from his recorded place; all else is as recorded. Spins with a hit:

| | spins | real | old, passes / stops | new, passes / stops |
|---|---|---|---|---|
| live118 to live121 (tuned on) | 78 | 15 | 17 / 18 | 4 / 5 |
| live123 to live127 (check) | 127 | 38 | 30 / 32 | 11 / 14 |

- "Passes" and "stops": whether the lunge goes on through the hero.
- Against what happened: the old policy in the model hits about as often as the record (47 to 50 against 53), but not always in the same spins (24 or 25 in both), as many are decided by a few units. Take the size as rough.
- By session (check, passes): live123 4 to 1, live124 **4 to 6**, live125 6 to 1, live126 3 to 2, live127 13 to 1. Much of the gain is live127. In the check set 24 spins are saved and 5 or 6 newly hit.
- First strikes: 4 before, 5 now.
- Other threats: decisions inside another zone of the arena 5 to 4 (tuned on) and 16 to 15 (check). Asterius and the spear do not react to the new way in the model, so this shows only that he does not walk into what was there.
- Time of a decision during a spin, p99: 0.83 to 0.97 ms (tuned on), 0.66 to 0.74 ms (check).
- Tests: seven new cases (`tests/test_theseus_spin.py`), three of which fail with the old policy; the others guard what must not change. `pytest` over the spin, bull, swing, spear and Wrath tests: 263 passed. `pyflakes agent scripts`: clean. The full suite was not run.
- The check sessions were run three times: with the design as frozen, with the Wrath excluded, and after a fault that a new test had found (dashes with a wall 300 to 390 units away were refused). No number was tuned on them.

### Open
- How often a lunge stops at the hero is known from 8 spins only.
- live124 is no better in the model; the cause was not looked into.
- A live game ran during the timings.

### Review by a fresh Claude session of `04b6d48d` (29 December): merge after fixes
Fixes by the lead, in the commit after it:
1. **The walk could lead through Asterius** (three spins of 205; live he would be held up within reach of his swing). Refused now: a walk that comes within 220 units of him, seen, before the launch, unless it leads away from him.
2. **A walk that did nothing about another attack on him was accepted** (once in 210). The wind-up's walk now stands back while he is in any other zone.
3. **The planned lunge ignored walls.** It now ends at them, to a sixth of its length. This was part of live124's 4 to 6. `spin_dash` still plans with the full lunge.
4. **Tests** for the walk past Asterius, another attack on him, no dash into another attack, lightning, the wall behind him and the lunge that stops at the hero; each fails with its part undone. Without a test: the 0.22 s limit of the dash's cover, and his last seen place in the choice of the dash.

After the fixes, the reviewer's run of the model over all nine sessions: 14 of 205 spins hit (old policy 47, before the fixes 15); live124 4 (old 4).

The reviewer varied the model: the gain holds each time, but depends on the delay from an order to its effect: at 0.08 s instead of 0.04 s 77 hits against 103. Expect less live than the model shows. The replay of two whole fights (4,074 decisions) differs in 138, all during a spin.

### Second review, by Antigravity of `94b53ada` (29 December): merge after fixes
Its own model on all 205 recorded spins, with the delay from order to effect and whether the lunge stops at the hero varied: second strikes down by 65 to 78% in all six cases; hits in all 47 to 14 at 0.04 s, 63 to 33 at 0.06 s, 103 to 76 at 0.08 s. What is left at the longer delays are first strikes, where nothing changes. Mirrored rooms and all eight headings are right. Fixes by the lead, tested, not reviewed again:
1. While he is in another attack's zone too, the ordinary dash decides (as with the walk); a dash cut short by a wall could have left him in it.
2. Of two dashes that get as far, the open one goes before the one into a wall, and one that gets clear before one that nearly does.
3. The walk past Asterius is looked at until the dash, not only until the launch.

After them: 14 of 205 in the first reviewer's model. Left: `spin_dash` plans with the full lunge where a wall would stop Theseus; the tests do not cover every guard (shots, floor unknown, the 0.22 s limit); before the first picture a spin's row is read (older than this, from 229).
