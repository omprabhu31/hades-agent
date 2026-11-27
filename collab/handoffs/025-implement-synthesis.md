# 025: Implement the synthesis plan (steps 1 and 2 of section 3E)
Status: IN PROGRESS
Owner: Claude (lead); three Codex children (GPT-6.2 Sol, high), one per part, each in its own worktree and branch

## Goal
Implement `docs/knowledge/synthesis.md` section 3, steps E1 and E2, offline, with tests, so that one live session (E4) can verify everything and training (E5) can start on the final observation layout. The plan was reviewed and signed off by four providers (`collab/handoffs/024-synthesis-review.md`). Read section 3 of the plan for each item's details; item ids below (A1, B2, ...) refer to it.

## Hard rules (repeated from AGENTS.md)
- Rule 5, visible information only. The policy observation (`obs`) may carry only what is drawn on screen. Hidden values go in `info`, for reward and logging only. Every new `obs` field is gated on the drawn cue, cleared when the cue ends, the unit dies or the room changes. No timers or countdowns in `obs`.
- Rule 4: the mod is read-only. A wrapper forwards the original call once with identical arguments, return values and errors; writes only to mod-owned tables (`AB.*`); never calls `wait` or `Random`; never writes game or enemy fields. Any new global table goes in `SaveIgnores`.
- Do not launch or touch the game. No network. Do not open save files. The repo is public: no absolute home paths in committed files.
- Verification before you report: `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, both clean.

## Shared observation schema (all three parts code against this)
New or changed fields. "obs" fields reach the policy; "info" fields never do.

obs.hero:
- `lava` (bool): `ScreenAnchors.LavaVignette ~= nil`. Replaces `onLava` in obs.
- `poisoned` (bool): `ScreenAnchors.PoisonVignette ~= nil`.
- `petrified` (bool): `UnitFrozenFx` currently drawn on the hero.
- `targeted` (bool): an enemy target marker (`CreateTargetMarker`, e.g. `ShadeBowTargetMarker`, `TheseusSpearTargetMarker`) currently drawn on the hero.

obs.enemies[i] (existing rows) gain:
- `windup`: nil, or `{ kind = "pose"|"fx"|"warning", name = <animation name>, ago = <seconds since first drawn, 2 decimals> }`. Only for allowlisted wind-up names, set at the draw call, cleared on teardown (`StopAnimation` of that name, `SetAnimation` of a non-allowlisted name on that unit, which is the cancel reset), on that unit's `OnWeaponFired`, on death or on room change.
- `storedAmmo` (int, omitted when 0): number of lodged-bloodstone pips drawn on the enemy (pips created at `Scripts/Combat.lua:2912-2923`, `Scripts/CombatPresentation.lua:451-464`); 0 while the enemy is invisible.

obs.traps[i]: unchanged fields; `DartTrapEmitter` rows move here from `obs.enemies`.

obs.breakables[i]: `{ id, x, y, name }` plus `fusing = true` only while that unit's fuse flash or warning decal is drawn and the unit is in `ActiveEnemies`. Units that are not drawn (lava controllers etc.) are excluded.

obs.interactables (new list): `{ id, kind = "fountain"|"curePool", name, x, y, ready (bool), usePrompt (bool) }`. Fountain `ready` = not the spent animation; cure pool `ready` = full animation (`PoisonCureFountainFull` vs `...Empty`).

obs.boonMenu.options[i] gain: `duo` (bool, the drawn Duo frame), `replaces` (`{ name, rarity }` when the card is an exchange), `blessing` (Chaos card's blessing trait name, the drawn half of the title). `obs.boonMenu.reroll`: `{ cost, usable }` when the reroll button is drawn. `name` stays the card's trait name (the curse id on a Chaos card).

obs.mirror gains: `unlockButtons` = list of `{ x, y, cost, affordable }` for each drawn panel button; `keys` (int) only while `SubTitleKeys` exists with a live engine id, taken from the value given to its text box.

info (reward and logging only):
- `info.hero.onLava` (bool, raw `CurrentRun.Hero.OnLava`).
- `info.heroFires`: recent hero `OnWeaponFired` records `{ t, weapon, id, parent }` (`id` a mod-assigned sequence number; `parent` = the id of the swing that spawned it, for `SwordThrustWave` and other on-fire weapons from `CheckPlayerOnFirePowers`, `Scripts/Powers.lua:38-49`).
- `info.heroHits`: recent hits dealt by the hero `{ t, weapon, projectile, victim, amount, fire }` (`fire` = matching `heroFires` id when it can be determined, else nil).
- `info.heroDamage`: recent hits taken `{ t, attacker, weapon, effect, neutral (bool), amount, hpAfter, pipsAfter }`.
- `info.heroHeals`: `{ t, source, amount }`; `info.revives`: `{ t, pipsAfter }`.
- Recent = the same 2 s memory as `info.shots`, with `t` from `_worldTime`.

## Parts

### Part M (mod): `mod/AgentBridge.lua`, `tests/test_bridge_mod.py`, `docs/game_state_reference.md`
A1, A2, mod half of A3 (lava vignette, `onLava` to info), A4, A5, A6, A8, D1. Tests with the existing lupa harness: at least DartTrapEmitter reclassification, fusing only after the drawn cue, windup set on an allowlisted pose and cleared on cancel and on fire, idle poses ignored, invisible enemies excluded (fix 04dcb99), Trial door gods from `room.Encounter` (fix 3da0098), mirror keys absent when the subtitle is gone, hero fire/hit/damage records in info only.

### Part P (macro): `agent/macro/rules.py`, `agent/macro/mirror.py`, `agent/macro/house.py`, `agent/macro/driver.py`, `scripts/run_agent.py`, their tests
B1 (walker swing only at an obstructing named pot, veto through a fuse hazard), B2 (boon bands, tray-aware, Pom, Chaos refusal on Chaos menus only, log chosen band vs rarity-first pick), B3 (hammer order), B4 (mirror order, press drawn affordable unlock buttons), B5 (door table with every reward string), B6 (use fountains; cure pools only while poisoned and ready), B7 (gift Achilles, then Skelly `NPC_Skelly_01` also in `RoomPreRun`), and run_agent stopping a run at `D_Hub` as a milestone.

### Part L (learning side): `agent/policy/heuristic.py`, `agent/env/observations.py`, `agent/env/combat.py`, `agent/learn/*.py` if the layout change needs it, their tests
C1 (spacing 180-240, attack at 240 or less, attack before cast, cast only above 280, five-step attack cooldown), C2 (minimum dodge on a `windup`, lunge vs whirl, perpendicular away from nearest hazard, blocked-dash fallback), C3 (hazard reflexes on `lava`, plates, axes, `fusing`), C4 (kill order by name), A3/A4 encoder for every new obs field (hazard class, windup bit and age, targeted, lava, poisoned, petrified, facing relative to hero, weapon id, threat class, storedAmmo, nearest ready interactable), D2 shaping terms in `RewardConfig` (all off by default), D3 whiff attribution from `info.heroFires`/`heroHits` with the overlapping-wave fixture (penalty stays off by default). Keep BC/PPO working on the new layout; old logs must still load (missing fields read as absent).

## Acceptance criteria
- Each part on its own branch, committed, tests and pyflakes clean in its worktree.
- The lead merges the three branches, runs the full suite, then sends the merged diff to cross-provider review (E3).

## Report
(each child reports in its final message; the lead summarises here)
