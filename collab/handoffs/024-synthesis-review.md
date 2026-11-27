# 024: Review of the digest synthesis
Status: DONE
Owner: reviewers Codex (GPT-6.2 Sol, high), Grok (Grok 4.7, high), Antigravity (Gemini 4 Hydrogen, high), Cursor (Composer 2.5); as many rounds as needed (user instruction, 2026-11-27)
## Goal
Independent check of `docs/knowledge/synthesis.md` (Claude, lead) before it drives implementation: are the settled facts right, does every proposed export obey the visible-information rule, and is the work order sensible.
## Context
- The synthesis combines 15 digests: Grok `docs/knowledge/*.md`, Codex `docs/knowledge/codex/*.md`, Antigravity `docs/knowledge/antigravity/*.md`. Lead checks are logged in `collab/LOG.md` (entries dated 2026-11-27).
- Game scripts: "~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/Scripts/*.lua" and the sibling `Game/` folder (sjson). Repo code: `mod/AgentBridge.lua`, `agent/env/observations.py`, `agent/env/combat.py`, `agent/policy/heuristic.py`, `agent/macro/*.py`, `agent/input/controller.py`.
- Hard rules that matter: (5) the policy may receive only what a human sees on screen (positions, bars as drawn fractions, drawn telegraphs, door icons, menu contents, HUD resources); never hidden values (RNG, unrevealed rewards, AI timers or intentions not telegraphed, undisplayed stats); hidden values are for reward and logging only. (4) The mod must be read-only and must not change gameplay, damage, drops, RNG or difficulty. (6) Milestone evaluations run at game speed 1.0. (2) The agent may use only what a human player can.
## Scope
READ-ONLY. No edits, commits or pushes. Do not launch or touch the game; no network. Throwaway files only under /private/tmp, deleted afterwards. Ignore other uncommitted files in the tree.
## What to check
1. Each row of section 1 ("settled"): is the answer right against the cited script or code line? Flag any citation that does not support the claim.
2. Section 3A: does each proposed export carry only drawn information? In particular the `AttackOnce` wrapper (A2), `fusing` (A1), `poisoned` (A4), boon card numbers and the Chaos blessing (A5), the mirror key count (A6). Is a function wrapper in the mod compatible with rule 4 (read-only)?
3. Section 2 judgement calls (weapon, hammer order, Ares band, ranges 180-240 and attack at 240 or less, cast above 280): any script fact that contradicts them?
4. Section 3D: can any shaping term be farmed or reward the wrong thing?
5. Section 3E: is anything ordered before something it depends on? Is anything high-value missing that two or more digests ranked in their top three?
## Report
First line `VERDICT: SIGN OFF` or `VERDICT: CHANGES NEEDED`. Then findings ranked blocker / should-fix / nit, each with `file:line`, the problem and a concrete fix. Concise, no praise.

## Round 1 (both CHANGES NEEDED) and what the lead did
Codex and Grok reports are in their task threads; all findings were checked against the scripts before acting.
- Accepted and changed in `docs/knowledge/synthesis.md`:
  - door strings: the four `*RunProgress` names, `RoomRewardHealDrop` as a low-HP fallback, `Shop` as a game string, SuperMetaProgress wording (Grok blocker, Codex);
  - fuse export gated on the drawn flash/decal, not `FuseActivated` (both);
  - telegraph hook records at draw and marker calls, clears on teardown/fire/cancel, wrapper constraints for rule 4, fire and cancel tests (both);
  - mirror key count gated on `SubTitleKeys`, cost on the drawn button (Codex);
  - status flags only from drawn icons/fx; the poison vignette kept (both);
  - sword combo window: the plan now waits longer than 0.425 s between presses, spacing provisional until measured (Codex);
  - citations: the sword charge lines, the run gates, Hermes conditions, wells, mines, Ambrosia table, the three racks and the `PostBossGiftRack` cosmetic, controller and heuristic lines, encoder lines (both);
  - Nova on a short press moved to open questions (Grok);
  - Doom: Dire Misfortune, the exchange caveat, the base-cast-only backstab claim; Merciful End offered by an attack or special, deflect only once owned (both);
  - Fiery Presence reason corrected: swaps keep ranks (Codex);
  - walker: swing only at an obstructing pot, aim at it, veto through a fuse hazard, fixture first (both);
  - shaping: no positive cure bonus, exposure by game time, penalties from ledger and revive events, a whiff-attribution fix as D3 (both);
  - order: A5, A2 and the minimum dodge, B6, B7 now scheduled; the old-log BC is a named tap-only baseline and the real cycle uses fresh demonstrations (both);
  - safe dash endpoints, separate lunge and whirl responses, the Styx route; the Wringer added to the Tartarus order (both).
- Declined: gating `hero.onLava` on a separate presentation cue (Codex blocker 3, first half). `LavaSlowApply` sets the flag when Zagreus takes a lava-tile or puddle hit (`Scripts/Powers.lua:438-467`). That happens only while he stands on the drawn tile or puddle, which a player sees, so the flag is a coarse reading of a drawn state. Kept as an open live check in section 4 instead. The second half of that finding (exclude undrawn lava controllers from hazard rows) was accepted in A1.

## Round 2: Grok SIGN OFF; Codex, Cursor (first review) and Antigravity (first review) CHANGES NEEDED
All findings checked against the scripts and code. Accepted and changed:
- Lava (Codex): the decline is withdrawn. `hero.onLava` outlasts contact by the 0.5 s `LavaSlow` and can precede the vignette (`Scripts/Powers.lua:438-467`, `EnemyProjectiles.sjson:8761`). The policy gets the drawn lava vignette (`ScreenAnchors.LavaVignette`, `Scripts/CombatPresentation.lua:2973-2978`); the raw flag moves to `info`.
- Mirror panels (Codex, Antigravity): a new save marks default rows unlocked (`Scripts/RunManager.lua:175`), so the key subtitle can be absent while a panel is locked. A6 now exports each drawn unlock button's position, cost and drawn affordability; B4 uses that. Citations fixed (`MetaUpgrades.lua:232`, `:1672-1674`, Pact `:637`).
- Dash endpoints (Codex): no terrain export exists, so C2 uses a conservative perpendicular dash away from the nearest hazard, with a blocked-dash fallback; terrain is A10, later.
- Whiff attribution (Codex, Cursor, Antigravity blocker): the mod's `OnWeaponFired` skips the hero (`mod/AgentBridge.lua:748-752`). New A8 records hero swings and hits by weapon in `info`; D3 moved to step 2 after A8.
- Stun (Antigravity): the hit-stun icon has no Lua hook; dropped. Petrify kept via `UnitFrozenFx` (`Scripts/EventPresentation.lua:1082-1101`).
- Encoder (Antigravity): `poisoned`, `petrified`, pools and fountains, `storedAmmo` (drawn pips, `Scripts/Combat.lua:2005`) and the lava vignette all enter the encoder in step 2, which fixes the observation layout before fresh demonstrations.
- House and Styx (Antigravity): B7 narrowed to what the House export covers (Achilles, then Skelly); Contractor, regional racks, in-run gifts and the Satyr Sack are A9 in step 6. Training runs stop at `D_Hub` until the Styx route exists.
- Wells need 1 completed run and depth (Antigravity, `RoomDataTartarus.lua:40-44`).
- Code wording (Cursor): C1 and B4 described as replacements of current code; encoder citations (`observations.py:13-16`, `:110-120`); A1 asserts the `DartTrapEmitter` move in a test.
- Optional items taken: the combo window starts at fire and a cancelled hit 2 does not swap, so the pause is 0.5 s on the step grid and dropped with Flurry Slash (Grok, Antigravity); Chaos refusal by trait id, Stabbing added (Grok); Parting Shot still roots (Grok); Merciful End also via Athena's cast and Holy Shield (Grok); idle poses and cancel resets excluded from telegraphs, global draw-call wrapping with an allowlist covering `RamAILoop` (Grok, Antigravity); a smaller penalty per Death Defiance spent (Antigravity); Duo flag on cards (Antigravity); lava live check (Grok).
- Not taken (optional): moving `obs.enemies[].los` to `info` (Cursor). Line of sight follows walls that are drawn on screen, so it is a coarse visible fact; it stays, and is re-checked if a live log shows it true through a drawn wall.

## Round 3: Cursor SIGN OFF, Antigravity SIGN OFF; Codex and Grok CHANGES NEEDED (one blocker each)
- Codex blocker (accepted): weapon name and time cannot attribute hits when a Piercing Wave overlaps the next swing. A8 records the projectile id where available and links each `SwordThrustWave` to its parent swing; D3 counts a wave with its parent, skips ambiguous swings rather than charging them, and needs an overlapping-wave fixture before the penalty is enabled.
- Grok blocker (accepted): Flurry Slash keeps hit 1's swap to hit 2 and hit 2's 0.425 s window with cancel-on-release (`Scripts/TraitData.lua:21470-21600`, `PlayerWeapons.sjson:1847-1851`), so dropping the pause with Flurry (taken from an Antigravity optional item in round 2) would bring the cancelled-hit-2 whiffs back. The pause now stays for taps and is dropped only once holds exist.
- Optional items taken: lava dash on vignette onset, the vignette lingers 0.8 s (Codex); subtitle engine-id check (Codex); well gates are random-spawn gates, forced wells skip them (Codex); Addled (`ChaosCurseCastAttackTrait`) replaces Stabbing, which is not in the live pool (Grok, Antigravity); the Styx Sack spawn and the Cerberus hand-off cited separately (Grok, Antigravity); Duo flag from the drawn frame (Grok); stored-ammo pip creation lines (Grok); `RunManager.lua:175-184` (Grok); Skelly is `TrainingMelee` in the courtyard (Grok, Antigravity); Chaos refusal works on today's card `name` (Cursor); house.py gifts only Cerberus (Cursor).

## Round 4 (final): Codex, Grok, Antigravity and Cursor all SIGN OFF
Optional items folded in afterwards (no change to any reviewed decision):
- the parent link for each wave is required and an instance id optional, citing the wave source and the hit arguments; the fixture covers a late wave hit; skipping ambiguous swings undercounts (Grok, Codex, Cursor);
- Chaos refusal only on a Chaos menu (Cursor); a five-step attack cooldown (Cursor); the Mirror key count read from its text box value, stale after a purchase (Codex); lava re-entry during the fade (Codex, Grok); `CerberusKey` named (Antigravity);
- Skelly correction (Grok, checked): `TrainingMelee` sets `Groups` twice and the later `{ "NPCs" }` wins (`Scripts/EnemyData.lua:7484`, `:7518`), so the House export already lists him as `NPC_Skelly_01`. Antigravity's round-2 reading (filter skips him) was wrong; B7 now says the gift step only needs to run in `RoomPreRun`.
Status: DONE.
