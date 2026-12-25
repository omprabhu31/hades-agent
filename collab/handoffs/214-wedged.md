# 214: out of a slot in the walls
Status: DONE (live check open)
Owner: Claude (lead)
## Goal
He never stands still under fire because the map refuses every step from where he is.
## Evidence
- live110, A_Combat08B (depth 9, an ordinary Tartarus room): he slid into a slot between a wall and the edge of a pit at (4652, 7926) and stood there for 105 s, shot by elite Witches 900 to 1,300 units away: 55 hits, 272 HP and three Death Defiances in the room. A dodge freed him in the end.
- The slot is about 32 units wide. The map's hero is 40 wide (`HERO_RADIUS` 20), so `terrain_step_clear` refuses all eight headings, also the way he came. The approach wanted down-left; the stall recovery (`_recover_movement`) replaced it by standing still, for as long as he did not move.
- 186's rule (`_observe_stuck`) could not help: every hit restarts its clock, and it only forgets the route.
- live104 and live107 to live109: no other stand of over 6 s like it in Tartarus or Elysium.
## Change
- `agent/policy/heuristic.py`: when the map refuses all eight headings and the recovery would stand still, `_leave_wedge` walks towards the last pose with clear floor (a short trail of poses). The map's walls are left out of this check, because in the game they only stop or turn a walk. Pits, traps, fuses, `check_walk` and drawn shots still veto a heading. Headings that did not move him come last, oldest first, for as long as he is in the same slot (20 units), so he tries every way and never stands idle between rounds.
- Rooms with lava are left to `_leave_ledge`, which keeps the lava margins.
- `agent/env/navigation.py`: `Navigator.adjust` turned a walk into a stand when he was on an armed trap and the map refused every heading. There the policy's own heading now counts as open, unless it crosses lava.
## Verification
- `tests/test_wedged.py` (10 tests): on the real map with walls that turn a walk he gets out, on the old code he does not; shots, pits, lava rooms, an armed axe and an armed plate. The model's hero has a radius of 8; how the game's walls turn him there is not known exactly.
- live110's A_Combat08B replayed (725 decisions): he walks at the wedge instead of standing. All 17,305 decisions of live109 in Tartarus and Asphodel are unchanged.
## Live check
No stand of over 10 s with HP lost in Tartarus or Elysium.
## Reviews
- Antigravity (Gemini Helium, `994cbf48`): merge after fixes. Found: a walk into a drawn shot, the navigator cancelling the way off an armed trap, the thinner lava margin in Asphodel, the reset of `_leave_ledge`'s clock, idle decisions between rounds of headings, and tests without navigator, shots or lava rooms. All fixed and tested. Kept: the trail can point across an obstacle, which only delays him.
- Codex (GPT-6.2 Sol, `994cbf48`): merge after fixes. Found the same shot, armed plate and lava faults independently, and that headings whose cooldown ran out were tried again before the rest. Fixed: failed headings are remembered for the slot; a closed-loop test holds him in place with the navigator and the applied actions fed back, with and without an armed plate. At the recorded spot three headings are open (the others lead towards the pit) and he goes round all three. How the game's walls turn him is still unproven until a live session.
- The fixes are the lead's, tested but not reviewed again.
