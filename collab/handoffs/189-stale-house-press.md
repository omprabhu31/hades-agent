# 189: A press beside the bed starts a flashback
Status: MERGED
Owner: Claude (lead)
Branch: `fix/189-stale-house-press`

## Goal
The walk through the House never ends a batch in Zagreus's bedroom.

## Context
live103 ended after five minutes without a room, exactly as live096 had: a dialogue in the bedroom, the HUD gone for good, then no exit worked. The clip shows a sepia bedroom, which is one of the game's flashbacks.

- Doors between House rooms open by themselves 100 to 150 units away (`AutoActivate`, `DeathLoopData.lua`; the hall's bedroom door at 140). The agent's walk to a door ends at 110. Now and then the next room loads first.
- The walk then went on in the bedroom to the old door's coordinates, which are beside the bed, and `interact` used the bed. Once the save allows a flashback, that starts it, and it switches off both exits (420896, 420897).
- 2 of the 26 bedroom visits of live096 to live103. The game does not save during a flashback, so the next session starts in a normal bedroom.
- 167 blamed a leftover "Speech" reason for the hidden HUD. That was an inference and it was wrong: the flashback hides the HUD. 167's limit on waiting for the HUD stays; it does no harm.

## Change
`scripts/run_agent.py`: after each walk, no press if the House map has changed (a loading frame counts as changed). A door between House rooms is pressed only if the walk arrived.

## Reviews (of f7f506c)
A fresh Claude session: approve. Antigravity: approve with changes. Taken: no press after a stalled walk, a loading frame in the test, the comment on distances. Not taken: stopping the walk itself when the map changes (it costs a few seconds), and the moment between a stale frame and the press (from reading the scripts, input is blocked while a room changes). The later changes were tested, not reviewed again.

## Verification
- The test fails on the old code in both early-door cases; ignoring loading frames or pressing after a stalled walk is caught too.
- Full suite: 3,367 passed, 10 skipped, 1 xfailed; pyflakes clean.
- live104 ran on f7f506c: every bedroom visit went through. No door opened early that we know of, so this does not prove the fix.

## Open
The agent does not play the flashbacks. They are optional; a player starts them from the bed.
