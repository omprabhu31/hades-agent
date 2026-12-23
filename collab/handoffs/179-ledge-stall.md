# 179: Get off a closed ledge
Status: DONE (reviewed by Antigravity and a fresh Claude session; lead changes below)
Owner: Claude (sub-agent)
Branch: `fix/179-ledge-stall`

## Goal

In live099 the hero was stuck around (6317, 7778) in B_Combat01 (depth 17) from
frame 53,659 until the batch ended, with enemies alive and no damage either way. He
should leave such a spot within seconds, without touching lava.

## Cause

- **He dodged on to it.** At frame 53,652 an up-right dash took him from
  (6012, 7931) in a straight line over `AsphodelBrazier01` (centre inside its
  mapped outline at frame 53,656) to (6317, 7778).
- **The ledge is closed to walking.** Lava, a brick wall and the brazier shut in
  about 130 by 70 units. No chain of short taps leads off it, and no dash is
  certified from it, because the usual dash check refuses any wall in the way.
  So bank pulses and the planner cannot help, and `_guard_lava` is right to
  refuse every step.
- "The nearest cell with full-length freedom" would not work: 5 of the 13
  poses that guarded taps reach have a full step, but only to another part of the
  ledge. From
  some of them he paces for ever instead of standing.

## Dashes over obstacles

1,356 dashes in Asphodel, eight runs from live089 to live099 (no live091, live092
or live094), against the room maps:

- 12 crossed an obstacle with a clear landing strip (225 to 420 units). **11 got
  across** and one stopped at 79 units.
- The thickest one cleared was 125 units along the line.
- With a wall in the landing strip the result varies: 0 to 486 units.

## Change

`LavaView.ledge_exit` and `hop_obstacle` (`agent/env/navigation.py`),
`HeuristicPolicy._leave_ledge` (`agent/policy/heuristic.py`).

1. **When:** an Asphodel fight with a hittable enemy, no button pressed and nothing
   dangerous drawn, after 3 s without a step or 6 s within 150 units.
2. **Only on a closed ledge:** a search over short taps, each with the 30-unit
   guard from handoff 112, must run out of ground. If taps lead off it, nothing
   happens and 112 applies as before.
3. **Way off:** a normally certified dash if there is one, else a hop over an
   obstacle, preferring few taps and a thin obstacle. A hop needs:
   - the whole path at least 10 units from lava, since a blocked dash stops short;
   - the usual 20-unit lava and wall clearance over the landing strip;
   - no pit, trap or blast on the way, at most 125 units of obstacle, and a full
     step free at the landing.
4. **Bounded:** 5 s a try and 3 tries a room visit. A dash that did not work is not
   pressed again within 30 units. A hurt enemy ends the try. **When the tries run
   out he stands as before**, until the step limit; a retry of the room gets
   three new ones.

No lava margin changes for ordinary play. The inputs are the map and what is on
screen.

**Should the dodge have avoided it?** Left alone. Of about 21,000 places he stood
in live096 to live099, this ledge and one spot in live097's B_Combat05 count as
closed. A new veto on dodges would cost more than it saves.

## Evidence

**Closed loop on the room map (a model: enemies do not react or do damage).**

| From the stall | Old | New |
| --- | --- | --- |
| Leaves, static enemies | never in 60 s | 3.3 s, 4 of 4 |
| Leaves, recorded enemies | never in 60 s | 3.3 s, 4 of 4 |
| Sword reach, recorded enemies | 10.6 s (it came to him), never | 3.4 to 7.2 s |
| Lava contacts | 0 | 0 |

(Old: two runs each.)

| 28 starts over the whole ledge | Left | Median, longest | Lava contacts |
| --- | ---: | --- | ---: |
| Hop works | 28 | 3.4 s, 7.6 s | 0 |
| First hop blocked by the wall | 28 | 6.9 s, 11.1 s | 0 |
| Every hop blocked | 3 | | 0 |

In the last row the other 25 stop after three tries. The three that left had a line
that crosses no outline.

**Replay of 57 Asphodel visits, live096 to live099, 32,338 decisions.** 50 changed,
all in the live099 stall. The rule never fired in live096 to live098. In the stall
it asks for the dash back at frame 53,716, 3 s after he stopped.

**Decision time:** 99th percentile 15 to 19 ms against 12 ms in the old code, on a
machine that was busy with other runs.

## Verification

- `tests/test_ledge_exit.py`: 14 tests on the real map. 19 planted faults, all
  caught; the unchanged copy passes.
- Full suite in 4 parallel parts with the real room maps: 2,834 passed, 23 skipped.
- `pyflakes scripts agent`: clean.
- The first version also walked off open narrow ground. That got in the way of 112
  and failed five of its tests, so it was removed.

## Open

- **Not tried live.** The hop rests on 11 of 12 recorded crossings, and on him
  having come over this brazier the other way.
- The map check needs an aligned map. Without one the rule does nothing.
- Asphodel only.

## Live check

- Look for a dash 3 to 11 s after he stops in a `B_` fight, and compare the
  position before and after. Expect no `LavaSplash` or `LavaTile` hit within 1 s.
- **Revert** if such a dash costs lava damage twice, or if the rule fires where he
  was not stuck.

## Review and lead changes (2026-12-23)

Antigravity and a fresh Claude session both cleared it for a live session. Taken:

- A pause in a try (a threat, a hold, the dash recharge) and turning to stone give the
  full tap guard back. A long stall that narrowed the guard itself keeps it.
- An exit that worked costs no try and its dash may be used again, for 8 exits a room.
  Before, the hero stood for good on his fourth time on the same ledge.
- A dodge into the wall no longer restarts the two waits; one that carries him off does.
- 14 more tests: these three, the gap check, the open step at the landing, the
  recharge, the reflex flag, the zones handed to the search and the Asphodel gate.

Not taken, for later:

- Some spots still hold him although a dry hop exists, because a long chain of taps
  nominally leads off (7 of 11 sampled landings in B_Combat04, 08 and 21 in the
  reviewer's simulation, e.g. (2465, 6097) in B_Combat04). Allowing the hop after a long
  stand freed all 11 but broke two cases of `test_narrow_bank.py`.
- A dash the game drops counts as a failed one.

In the live session, look also for a fourth landing in one room and for dashes into a
wall that do not move him.

Checks of the lead's changes: 11 planted faults, all caught (5 on the first changes, 6 on
the tries and waits). Replay of the same 32,338 Asphodel decisions: 44 changed, all in
the live099 stall.
