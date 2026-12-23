# 178: more damage: boon ranking, and casts at Bombers and Brimstones
Status: DONE, awaiting review
Owner: Claude (Opus 5.6), sub-agent

Two of the changes ranked in handoff 177, as two commits on `feat/178-more-damage`:

- **A `7c67fc2`**: boon and Pom ranking (177, 3.5).
- **B `0e08486`**: casts on the way in to Bombers and Brimstones (177, 3.1).

Everything below is an offline replay of live096 to live098. Neither change has been played live.

## A. Ranking

| Change | Before | After |
|---|---|---|
| First attack boon, attack slot seen to be empty | Poseidon 48, below several dashes | at least 57, above every dash (best is 56) except Divine Dash (100) |
| Ares' attack | 40 (60 or 78 with a duo in reach) | 78 |
| Doors that can fill an empty attack slot | six gods | all eight (Ares and Poseidon added) |
| Special boons and Poms, `use_special` off | 25 to 42 | 20, below every new cast boon (25 or more) and cast Pom (34) |
| Call boons and Poms | 25 | 20 |

`run_agent.py` copies its `use_special` to the macro, which passes it to the ranking. With it on, special boons and Poms get their old bands back.

**The Call does not follow that setting.** No action presses the Call (`agent/env/actions.py`), whatever `use_special` says, so its boons stay low. Whoever adds a Call action must change `_unused_slot`.

A hidden tray, or an exchange card showing an owned attack boon, does not count as an empty slot. Only the menu and the tray are read.

**Limit:** an exchange card still scores the difference between the two boons, so swapping one cast for another can rank below a new special boon.

### Why Ares and Poseidon had been left out
Both date from `1184ede`.

- **Ares:** a stated reason, now contradicted. `docs/knowledge/synthesis.md` says Doom does not stack or refresh for 1.1 s and the sword swings faster. That is true of the mechanism, but the policy's swings are 0.53 s apart, and in 177 Doom added about 40 damage a swing over four runs (72 a swing, against Zeus 64 and Aphrodite 69). The document now says so.
- **Poseidon:** the reason was an inference, that knockback pushes targets out of sword reach (`boons.md`, listed there as an open question). It has not been tested, so I kept his attack at 48 and only lift it when the slot is empty.

### Replay of every choice
The old rules reproduce all 120 recorded picks. The new rules change 22:

| Why | Picks |
|---|---|
| Special boon gives way (to a dash, a passive or another boon) | 13 |
| Call boon gives way | 4 |
| Special Pom gives way to a cast or dash Pom | 3 |
| Poseidon's attack over his dash, empty slot (live098 opening room) | 1 |
| Ares' attack kept instead of swapped for Dionysus' (live096, A_MiniBoss04) | 1 |

- With `use_special` on, 6 of the 22 remain: the 4 Call picks and the 2 attack picks.
- Doors: no change at the last sight of the doors in any of 298 room visits (105 with a choice). One earlier sight in A_Combat16 changes, Poseidon's door 23 to 43 against gold's 42.
- 14 menus were logged with the short tray (177's mod bug, since fixed). I rebuilt those trays from the picks: old and new choose the same as on the logged tray in all 14.

These are each judged on the recorded tray. An earlier different pick would change later menus, which a replay cannot show.

## B. Casts
A plain approach walk becomes a cast when all of these hold:

- the nearest enemy on screen is a Bomber or a Brimstone (the policy's threat classes, so also Wave-Makers, the self-destructing kind, the Doomstone and its fragments), 280 to 550 units away (440 with Crush Shot);
- a stone is in hand, and the line is clear (`los`, `attack_clear`, no fuse on it);
- no enemy on screen shows a wind-up or a beam just fired, no ranged threat zone is near, and no lob, beam estimate, lightning circle or wave lane covers him;
- no bolt in `obs.shots` reaches him within 0.62 s plus one decision;
- in Asphodel, the room is mapped, there is no lava under him or on the line, and no burning vignette.

It runs after every other check and only on a walk they all left alone. He then holds still for the 0.62 s root unless something other than a plain walk is wanted: walking keys sent while rooted look like a wall to the route planner and to Unstick, which would turn him aside. Witches and Numbskulls are still closed on without casting.

### What is different from handoff 037
037 removed these casts because he traded hits at range (live029 and live030: Brimstone beams 625 HP, elite Witch 480, elite Bomber 476, Doomstone 289). Since then:

- Witches, the worst case for standing still, stay excluded.
- 037's casts had no hold-back. These wait for wind-ups, beams, lobs, bolts and waves, several of which could not be seen then.
- He has three stones, and a lodged stone now adds 50% to sword damage on that target (Boiling Blood).
- It is one cast per root on the way in, and he keeps closing.

### Do the stones come back?
Yes, as they do elsewhere, but by walking over them, not by fetching. Nothing in the policy goes for a dropped stone in combat. A stone stays in a living enemy for up to 16 s and drops at once when it dies, and he closes to sword range of the same enemy. Median time to get one back in 177: 6.0 s in Tartarus, 9.9 s in Asphodel. The rate for these enemies in particular is not measured, since he never cast at them.

### Replay (94,165 decisions)
Old and new policy side by side, both fed the recorded inputs and the shot rows as live builds them. "With stones out" counts an added stone as gone for the medians above.

| Rooms | Minutes | Casts added per minute | With stones out |
|---|---|---|---|
| A_MiniBoss01 | 6.6 | 7.5 | 6.7 |
| A_MiniBoss04 | 8.0 | 10.0 | 8.9 |
| Other Tartarus | 73.0 | 2.6 | 2.2 |
| Other Asphodel | 43.1 | 4.5 | 3.3 |
| Bosses, Asphodel mini-bosses, Elysium | 51.0 | 0 | 0 |

- **Dodges and swings displaced: none.** All 510 casts and all held steps replace a walk with no button.
- **Other decisions changed: 32, in two room visits.** In all 32 the policy's own decision is the same; the Unstick wrapper steps to the other side, because it alternates sides and one of its earlier sidesteps no longer happens.
- **Risk of standing:** in the 0.72 s after an added cast the recording has damage in 7.3% of cases (0.36 HP a cast), against 9.6% (0.64 HP) after an ordinary walking decision. The replay cannot move him, so this shows only that the casts are not placed at worse moments. Doomstone fragments are the worst: 33% of 30 casts, against 32% of walks at the same range.

The damage gained is not measured. 177's model gave +39% in the two mini-boss rooms.

## Live check for B, with a limit for reverting
Use A_MiniBoss01 and A_MiniBoss04 together. Before: 15 visits, 0 casts, 56 damage/s, 56 HP lost a visit (standard deviation 36).

- **Working:** more than 5 casts a minute and more than 56 damage/s.
- **Revert `0e08486`** if HP lost a visit averages above 80 after 5 or more visits, or above 76 after 8 or more. If nothing had changed, that would happen by chance about 1 time in 20 (resampling the 15 visits).
- **Revert** also if damage/s is not above 56 after 8 visits.
- **Fewer than 5 casts a minute:** the gate is not firing as in the replay. Look for the cause before judging it.

A has no useful short live check: a run makes too few picks. Look at the boon log for special or Call picks where a cast, dash or passive was on offer.

## Verification
- Full suite in 4 parts with `HADES_TEST_RUNTIME` at the main checkout's runtime: 2,954 passed, 23 skipped (local recordings or geometry not present), 0 failed. Run on B's code; the later merge of main brought only README, LOG and STATUS.
- `python -m pyflakes scripts agent`: clean.
- Planted faults: A 16 of 16 caught, B 30 of 30 caught.
- Three existing tests asserted the old behaviour and were changed: Ares at 40, no cast at an elite Bomber, no cast at a Brimstone.
- Scripts are in the ignored `runtime/analysis/178/` of this worktree: `choices.py` (A), `go.sh`, `cmp.py`, `risk.py`, `base.py` (B), `mutA.py`, `mutB.py`.

## Open
- The elite Bomber's cluster mortar has a wind-up with no visible cue and fires within 300 units. Casts from 280 to 300 are exposed to it.
- An ordinary cast still sends walking keys while he is rooted, so it can set off Unstick. Not changed, to keep this small.
