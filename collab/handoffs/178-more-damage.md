# 178: more damage: boon ranking, and casts at Bombers and Brimstones
Status: DONE, merged (review round 1 by Antigravity and Claude; fixes rechecked by Antigravity, no blocking finding)
Owner: Claude (Opus 5.6), sub-agent

Two of the changes ranked in handoff 177, as two commits on `feat/178-more-damage`:

- **A `7c67fc2`, fixes `f8164f0`**: boon and Pom ranking (177, 3.5). It does not need B.
- **B `0e08486`, fixes `c5f4c79`**: casts on the way in to Bombers and Brimstones (177, 3.1).

Everything below is an offline replay of live096 to live098. Neither change has been played live.

## A. Ranking

| Change | Before | After |
|---|---|---|
| First attack boon, attack slot seen to be empty | Poseidon 48, below several dashes | at least 57, above every dash (best is 56) except Divine Dash (100) |
| Ares' attack | 40 (60 or 78 with a duo in reach) | 75, level with Artemis, Athena and Demeter |
| Doors that can fill an empty attack slot | six gods | all eight (Ares and Poseidon added) |
| Special boons and Poms, `use_special` off | 25 to 42 | 20, below every new cast boon (25 or more) and cast Pom (34) |
| Call boons and Poms, and the five passives that only help the Call | 25 | 20 |

`run_agent.py` copies its `use_special` to the macro, which passes it to the ranking. With it on, special boons and Poms get their old bands back.

**The Call does not follow that setting.** No action presses the Call (`agent/env/actions.py`), whatever `use_special` says, so its boons stay low. Whoever adds a Call action must change `_unused`.

A hidden tray, or an exchange card showing an owned attack boon, does not count as an empty slot. Only the menu and the tray are read.

An exchange between two unused boons scores both as unused (-12, was -34).

**Limit:** an exchange card scores the difference between the two boons, so swapping one cast for another can rank below a new special boon.

### Why Ares and Poseidon had been left out
Both date from `1184ede`.

- **Ares:** a stated reason, now contradicted. `docs/knowledge/synthesis.md` says Doom does not stack or refresh for 1.1 s and the sword swings faster. That is true of the mechanism, but the policy's swings are 0.53 s apart, and in 177 Doom clearly added damage. 177's 72 a swing included Poms; review 2 puts him at 54 and 57 without them, against Artemis 55 and Athena 51, so he ranks level with those two. I could not check the split by Poms: the logged tray has no boon level.
- **Poseidon:** the reason was an inference, that knockback pushes targets out of sword reach (`boons.md`, listed there as an open question). It has not been tested, so his attack stays at 48. Ranking it above the dashes when the slot is empty is a bet, not a measurement.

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
- the walk leads to within 45 degrees of it, and it has had no opening cast in this room visit for 16 s;
- a stone is in hand, and the line is clear (`los`, `attack_clear`, no fuse on it);
- no enemy on screen shows a wind-up or a beam just fired, no ranged threat zone is near, and no lob, beam estimate, lightning circle or wave lane covers him;
- he is outside every armed plate, axe sweep and trap lane by 30 units (one walking frame), and outside the blast of every bomb, lit or not;
- no bolt in `obs.shots` reaches him within 0.62 s plus one decision;
- no lava, temporary lava or recent lava contact is under him or on the line, no burning vignette, and in Asphodel the room is mapped.

It runs after every other check and only on a walk they all left alone. He then holds still for the 0.62 s root, because walking keys sent while rooted look like a wall to the route planner and to Unstick, which would turn him aside. The hold starts only if the cast is really sent, and ends at once on a dash or when any threat in the list appears. Witches and Numbskulls are still closed on without casting.

### What is different from handoff 037
037 removed these casts because he traded hits at range (live029 and live030: Brimstone beams 625 HP, elite Witch 480, elite Bomber 476, Doomstone 289). Since then:

- Witches, the worst case for standing still, stay excluded.
- 037's casts had no hold-back. These wait for wind-ups, beams, lobs, bolts and waves, several of which could not be seen then.
- He has three stones, and a lodged stone now adds 50% to sword damage on that target (Boiling Blood).
- It is one cast per enemy, and then he keeps closing.

### Do the stones come back?
Yes, as they do elsewhere, but by walking over them, not by fetching. Nothing in the policy goes for a dropped stone in combat. A stone stays in a living enemy for up to 16 s and drops at once when it dies, and he closes to sword range of the same enemy. Median time to get one back in 177: 6.0 s in Tartarus, 9.9 s in Asphodel. The rate for these enemies in particular is not measured, since he never cast at them.

### Replay (94,165 decisions)
Old and new policy side by side, both fed the recorded inputs and the shot rows as live builds them. "With stones out" counts an added stone as gone until its enemy is dead or 16 s have passed, and he then walks within 120 units of it.

| Rooms | Minutes | Casts added per minute | With stones out |
|---|---|---|---|
| A_MiniBoss01 | 6.6 | 3.8 | 3.8 |
| A_MiniBoss04 | 8.0 | 4.8 | 4.0 |
| Other Tartarus | 73.0 | 1.7 | 1.6 |
| Other Asphodel | 43.1 | 1.7 | 1.6 |
| Bosses, Asphodel mini-bosses, Elysium | 51.0 | 0 | 0 |

The first version of this handoff said 7.5 and 10.0: that gate threw every stone from one spot, and its stone model gave them back too soon.

- **Dodges and swings displaced: none.** All 259 casts and all held steps replace a walk with no button.
- **Other decisions changed: 4**, all walks in one visit to B_Combat05, about 15 s after a cast there. I have not traced the cause.
- **With each policy fed only its own actions**, on every second frame (105,366 decisions, the reviewer's sample): 57 other decisions change, in 5 visits. In 49 the policy's own decision is the same and only the Unstick wrapper's sidestep differs, mostly to the opposite side. Of the other 8, two drop an ordinary cast; none touches a swing or a dash.
- **The reviewer's 270 against my 32** for the first version: on their sample, with each policy fed its own actions, I get 119. So the feedback explains part of the gap. I could not reproduce the rest without their script.
- **Risk of standing:** the recording has HP lost within 1.0 s in 24 of the 259 cases (9.3%). Within 0.72 s it is 8.1%, against 9.6% after an ordinary walking decision. The replay cannot move him, so this shows only that the casts are not placed at worse moments.

### Closed loop
`tests/test_opening_cast.py` has a small simulated fight: he walks 540 units a second and a cast roots him for 0.62 s.

- From 300 to 700 units, against a still or a moving Bomber or Brimstone: always one cast, at most 6 held decisions, no sidestep, then a swing. The same when the cast never fires.
- A plate, a bomb (lit or not), a mortar or any wind-up appearing during the root: he moves on the next decision, and dashes from the lit bomb.

The damage gained is not measured. 177's model gave +39% in the two mini-boss rooms, but not for this gate, which casts less often, so expect less.

## Live check for B, with a limit for reverting
Run `python -m scripts.opening_cast_check LOG [LOG...]` on the session's log.

- **Revert `c5f4c79` and `0e08486`** if too many casts at Bombers and Brimstones, in all rooms, are followed by HP lost within 1.0 s of the press. The limit is 9 or more in 40 casts, or 14 or more in 80. The base rate is the 9.3% above, and chance alone would reach these limits in 1.0% and 1.5% of samples. A true rate of 20% would be caught 41% of the time with 40 casts and 75% with 80, so pool sessions.
- **Is it firing:** at least 2.5 casts a minute in A_MiniBoss01 and A_MiniBoss04 (the replay gives about 4). Below that, look for the cause before judging it.
- **Second check, over sessions:** HP lost a visit in those two rooms, 56 before (15 visits, standard deviation 36). It is too noisy to decide on alone.

A log does not say which rule sent a cast. The script finds 22 ordinary casts of this kind in live096 to live098, none of them in the two mini-boss rooms, so a few will be mixed in.

A has no useful short live check: a run makes too few picks. Look at the boon log for special or Call picks where a cast, dash or passive was on offer.

## Verification
- Full suite in 4 parts with `HADES_TEST_RUNTIME` at the main checkout's runtime: 3,097 passed, 23 skipped (local recordings or geometry not present), 0 failed.
- `python -m pyflakes scripts agent`: clean.
- Planted faults: A 18 of 18 caught, B 52 of 52 caught.
- Three existing tests asserted the old behaviour and were changed: Ares at 40, no cast at an elite Bomber, no cast at a Brimstone.
- Scripts are in the ignored `runtime/analysis/178/` of this worktree: `choices.py` (A), `go.sh`, `cmp.py`, `risk.py`, `replayq.py`, `cmpq.py` (B), `mutA.py`, `mutB.py`.

## Open
- The elite Bomber's cluster mortar has a wind-up with no visible cue and fires within 300 units. Casts from 280 to 300 are exposed to it.
- An ordinary cast still sends walking keys while he is rooted, so it can set off Unstick. Not changed, to keep this small.
