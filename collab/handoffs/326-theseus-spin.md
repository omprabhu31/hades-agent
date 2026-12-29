# 326: Theseus' spin, the second strike
Status: OPEN
Owner: Codex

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
`spins.py` over 30 spins: base 16 of 43; pass at 0.15 hits a spin or fewer, revert at 0.40 or more.

## Report
