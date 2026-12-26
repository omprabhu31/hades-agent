# 237: the fights in the Temple of Styx, and Hades
Status: IN PROGRESS
Owner: Claude sub-agent; lead: Claude
## Goal
A first sound way to fight in the Styx: its enemies, the poison and its cure pools, its mini-bosses, and Hades in both phases, so that an attempt that beats Theseus has a real chance.
## Context
- He has never been there: no recordings. Facts come from the game's scripts and data (`EnemyData.lua`, `WeaponData.lua`, `EnemyAI.lua`, `EncounterData.lua`, `RoomDataStyx.lua`, and the `.sjson` files for projectiles and units), read only, in the game's `Content`. Cite file and line for each fact. Quote only short excerpts (public repo).
- What exists: `agent/policy/heuristic.py` (the whole combat policy; Elysium's rules are the newest examples: 217, 219, 220, 227, 228, 231, 232 and their handoffs), `agent/env/observations.py` (what is known of an enemy: place, facing, `windup` poses, `firedAgo`, `hpFrac`, `boss`), `agent/env/camera_view.py` (nothing of what is out of the picture), `agent/env/shot_view.py` (gated rows of shots; not to be widened), `mod/AgentBridge.lua` (which poses are exported as `windup`).
- Hard rule 5: only what a human sees: drawn wind-ups, not AI timers. A reaction later than a person's is fine, foresight is not.
- 236 does the route (hub, wings, sack, Cerberus) at the same time.
## Wanted
1. A table here: each enemy of the Styx (rats, satyrs, snakestones, thugs of the Temple, the mini-bosses, Hades' two phases and what he calls up): its attacks, reach, damage, the drawn wind-up and its length, the safe answer. State which poses the bridge already exports.
2. **Poison:** when and how it hurts, how it is shown; go to a cure pool in time during a fight if one is near and the way is safe, and when it is over.
3. **Hades:** his spins, thrusts, skulls, the beam with its cover, going unseen, the second health bar and what is new in it. A dodge for each attack that has a drawn wind-up, an approach that hits him in the pauses, and no standing still. Build on the existing machinery for bosses. Where the present general rules already do the right thing, say so and leave them.
4. The enemies that would cost most by your table first; the rest may keep the general rules.
5. A small closed-loop simulation of Hades' fight from the scripts' numbers, old policy against new, for the measure of what helps. It is a model; say what it lacks.
## Scope
`agent/policy/*`, `agent/env/observations.py` and `mod/AgentBridge.lua` only for further exported poses (a drawn pose each; add them in one block, 236 edits the mod too), tests, this file. **Not** `agent/macro/*`, `scripts/run_agent.py`, AGENTS.md, STATUS.md, LOG.md, README.md.
## Acceptance criteria
- Tests for each new rule, that fail without it. Rooms outside the Styx (`D_`): no change in behaviour, shown by a comparison of old and new over made-up fights.
- A decision stays well under 50 ms.
- `python -m pytest -q tests` in three or four parts and `python -m pyflakes scripts agent` pass.
- Honest numbers only; what only a live run can show is listed as such.
## Report
