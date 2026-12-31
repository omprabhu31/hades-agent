# 410: Tiny Vermin's ram and burrow
Status: IN PROGRESS
Owner: Codex (implementation), lead (analysis)

## Goal
The giant rat of the Temple of Styx (`CrawlerMiniBoss`, room `D_MiniBoss03`) costs the agent far less health, with no change in any other fight.

## Context
live151 met it for the first time on record: 260 HP in 97 s (175 by nine rams, 82 by eight burrow shockwaves), and the next fight with Hades was lost. `runtime/analysis/410/live151.jsonl` holds the visit's raw rows (its `live148.jsonl` is another mini-boss in the same room), `tl.py live151 FROM TO` prints a timeline, `rams.py` every ram.

- **Ram** (`CrawlerRushMiniBoss`, WeaponData.lua: PreAttackDuration 1.5, tracks him while it charges). The cue is `windup.name == "CastDustBullRushLeft"`, an effect drawn on screen; it is gone from the row after about 1.2 s. The ram starts 1.51 to 1.64 s after the cue (one at 1.84) and hits 0.09 to 0.39 s later: nine hits in 14. `_LUNGE_REACH` in `heuristic.py` (reach 500) makes him dash at the cue's first look and again as often as he can, so the dash is spent when the ram comes.
- **Burrow** (`CrawlerReburrow`): it goes under for 1.5 s, its place jumps (584 units in one look at 23.25 s), and a shockwave (`CrawlerReburrowShockwave`) follows 0.8 s or so after the jump: 14.22, 24.08, 31.92, 41.72, 44.82, 47.70, 74.30, 105.77 s. He walks up to it and swings in that time. Measure the times and the shockwave's reach yourself, hits and misses.
- A dash protects him 0.05 to 0.29 s after its order and recharges in 0.85 s; decisions come about every 0.106 s. He walks 540 units/s.
- The same idea for Asterius' charge: `_bull_rush`, `_bull_dash` in `heuristic.py` (handoff 310).

## Scope
A small module of its own in `agent/policy/` with its hooks in `heuristic.py`, tests in `tests/test_tiny_vermin.py`, and this file's Report. Gated by the enemy's name, so every other fight stays exactly as it is. The policy reads `obs` only: visible information, no hidden timers. Timing from the moment a cue or a jump became visible is fine.

## Acceptance criteria
- Ram: no dash for it early in the wind-up; one is kept back and ordered so that its protection covers the moment it reaches him; no swing or cast that would still hold him then. He may fight on earlier in the wind-up.
- Burrow: after the visible jump he is out of the shockwave's reach, or dashes through it, when it comes.
- Walls, poison pools, rats and other shots keep the checks other dodges have (`check_reflex` or the like).
- Tests that fail without the change, among them one with recorded rows' numbers; a test that another enemy with the same cue is untouched.
- A replay of the 14 rams and all burrows with the new code: when each dash is ordered, and what share would be covered. Say plainly what a replay cannot show.
- `tests/test_heuristic*.py` files that touch wind-ups pass; pyflakes clean.

## Report
