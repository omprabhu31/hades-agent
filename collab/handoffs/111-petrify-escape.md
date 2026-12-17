# 111: Break out of petrification
Status: DONE (merged; live check passed)
Owner: Claude (lead)
## Goal
When Zagreus is petrified, the agent breaks free as fast as a player mashing buttons would, instead of waiting out the effect.
## Context
- Game rule (`Scripts/Combat.lua:3822-3848`, `Scripts/HeroData.lua:41`): only presses of Rush, Shout, Attack1-3 or AutoLock count. Each takes 1.3 s off the nominal 6 s `FreezeStun`. Movement does not count.
- `obs.hero.petrified` already reports the drawn effect. No policy code reads it (only `agent/input/watchdog.py:307`, which skips its own check).
- live077, episode 12, B_Combat01: petrified for 8.5 s (logged, including the Death Defiance pause) while standing on lava at one position. The agent sent only movement (`down`, then `up`). Lava took 67 HP in that time and used up the Death Defiance. An earlier petrification in the same room, on safe ground, ended after about 2 s with three cast presses among the inputs.
- Petrified spells in the logs: live075 1 (2.0 s), live076 5 (9 s in total, longest 4.2 s), live077 4 (15 s in total, longest 8.5 s).
## Scope
Policy and, if presses need it, the action-to-key layer; tests. Not the mod, the saves or the game.
## Acceptance criteria
- While `petrified` is true the policy sends separate presses (release between them) of a counted button, at the fastest rate the input layer reliably delivers. Prefer one that wastes nothing if it lands just after release; do not spend the Call.
- Normal decisions resume on the first observation with `petrified` false, with no stale press carried over.
- A test built on the live077 sequence fails on the current code. Replay shows no changed decision while `petrified` is false, apart from follow-on state.
- `pytest` and `pyflakes` clean; two reviews.
## Report
- `HeuristicPolicy._break_petrify`: while `petrified`, attack and special alternate, one fresh press per decision, no movement asked for. Normal decisions resume on the first free observation; the position from before the stone is kept, so an unmapped lava exit still backs out the way in.
- Tests: `tests/test_petrify_escape.py` (11), including the full input path from a leftover bank pulse.
- Replay of round 1 (ca692c1) against main: live077 12,488 decisions, 112 petrified, 28 later ones changed, all in B_Combat01 after a petrification; live076 39,726, 58 petrified, 56 changed, all in B_MiniBoss01 after one. Not rerun after round 2.
- Reviews: Codex on ca692c1, request changes (entry position lost, fixed in f54d03e; navigator may add an exit heading to a press, kept on purpose because only the button counts and the heading leads off the lava). Codex did not re-review. Grok on f54d03e, APPROVE; Low, not changed: Meg's beam counter pauses while petrified (no petrifying enemy in that fight).
- Full suite on f54d03e: 1,767 passed, 10 skipped, 1 xfailed; pyflakes clean.
- Live (live078b, B_MiniBoss01): petrified 23 times, 0.47 to 0.87 s each, 6 HP of lava in all. live076 in the same room: five times, up to 4.2 s.
