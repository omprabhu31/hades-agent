# What helps Zagreus and what hurts him: combined plan

Lead synthesis (Claude, 2026-11-27) of the three independent wiki-and-script digests:

- First pass: Grok, `docs/knowledge/*.md`.
- Second pass: Codex, `docs/knowledge/codex/*.md`.
- Third pass: Antigravity, `docs/knowledge/antigravity/*.md`.

Each pass covers five topics: boons, weapons and combat, enemies and bosses, hazards and survival, and meta progression.

Where the passes disagree, the game scripts settle it; the line is cited. Where a question is about judgement rather than script fact, the choice and its reason are given. Revised after two review rounds by Codex, Grok, Antigravity and Cursor (`collab/handoffs/024-synthesis-review.md`).

Hard rule 5 applies throughout: the policy sees only what is drawn on screen. Hidden values feed rewards and metrics only.

Script paths are relative to the game's `Content/` folder (`Scripts/...`, `Game/...`).

## 1. Facts the passes disagreed on, settled

| Question | Settled answer | Evidence |
| --- | --- | --- |
| Does "completed runs" mean clears? | No. `GetCompletedRuns()` counts every finished attempt, deaths included. Clears are `GetNumRunsCleared()`. With 20+ attempts the save passes every run-count gate up to 20, though other conditions still apply. Zeus, Aphrodite and Poseidon need 1 attempt. Hammers, the Hermes door and Devotion need 3; the Hermes door also needs depth 13, and Hermes himself needs the seven Olympian first-pickup lines. Random well spawns need 1 completed run, and in Tartarus and Asphodel a biome depth; the wells forced after a boss skip these gates (`Scripts/RoomManager.lua:5857`). | `Scripts/RunManager.lua:1836`, `:1864`; `Scripts/LootData.lua:39`, `:5899`, `:11295`, `:15384`, `:20929`, `:20949`, `:20963`; `Scripts/RoomDataTartarus.lua:40-44` and the matching blocks in the other biomes |
| Can the agent hold a button? | Yes. `Controller.apply` keeps a repeated button held. Only the heuristic inserts a release, so the heuristic (and BC copying it) presses for one 0.1 s step, which is 2 frames of 0.05 s. | `agent/input/controller.py:145`, `agent/policy/heuristic.py:46-50`, `agent/env/combat.py:57` |
| Which sword moves fire on a 0.1 s press? | These fire: hit 1 (4 frames, `CancelChargeOnRelease` false) and the dash-strike (0 frames). Hit 2 (10 frames) and the thrust (0.3 s) cancel on release. The fist opener completes after release. The 60 Hz frame clock is inferred. Nova (0.3 s, `MinChargeToFire` 1, `ReloadOnRelease`) stays open. | `Game/Weapons/PlayerWeapons.sjson:1641-1646`, `:1748-1753`, `:1847-1851`, `:1971-1974`, `:2088-2096`, `:2250-2255` |
| Does a release reset the sword combo? | No. When hit 1 fires (about 4 frames after the press) the attack swaps to hit 2 for a 0.425 s control window. A cancelled hit 2 does not swap on, so every further press inside that window is another cancelled hit 2. Each one is a whiff. On the 0.1 s step grid the first press that is surely hit 1 again is 0.5 s after the hit-1 press. Flurry Slash keeps the swap and the window (it changes damage, charge time and recovery), so it does not remove the pause for a tap. | `Game/Weapons/PlayerWeapons.sjson:1641-1645`, `:1847-1851`; `Scripts/TraitData.lua:21470-21600` |
| What does the encoder drop? | The mod already exports hero `onLava`, `weapon`, enemy `angle` and enemy `name`. The encoder drops all four. It keeps `firedAgo` for enemies and traps. `hero.onLava` is not a pure screen reading: it stays set for the 0.5 s `LavaSlow` effect after Zagreus leaves the lava, and a zero-damage tick can set it before the lava vignette is drawn. | `mod/AgentBridge.lua:131-132`, `:189`; `agent/env/observations.py:13-16`, `:110-120`, `:140-148`; `Scripts/Powers.lua:438-467`; `Game/Projectiles/EnemyProjectiles.sjson:8761-8768` |
| Which door reward strings exist? | From the reward stores: Boon, Devotion, HermesUpgrade, RoomRewardMaxHealthDrop, RoomRewardMoneyDrop, StackUpgrade, WeaponUpgrade, GemDrop, GiftDrop, LockKeyDrop, RoomRewardMetaPointDrop and TrialUpgrade. Once the House Contractor upgrades are owned, these replace the four resource rewards: RoomRewardMetaPointDropRunProgress, GemDropRunProgress, LockKeyDropRunProgress and GiftDropRunProgress. Also the SuperMetaProgress drops (SuperGemDrop, SuperLockKeyDrop, SuperGiftDrop). The game also sets `Shop`. The mod adds Story, Hidden and BiomeExit. A missing name scores 0 today, below BiomeExit at 1. | `Scripts/LootData.lua:20567`, `:20730`, `:20778`, `:20812`, `:20846`; `Scripts/RoomManager.lua:4984`; `mod/AgentBridge.lua:239-243`; `agent/macro/rules.py:39`, `:70` |
| Can healing food be a door reward? | Only as the final fallback after the reward store has been refilled twice. Score it as a rare low-HP case, not a strategy. | `Scripts/RunManager.lua:1610` |
| Are Concentrated Strike and Massive Thrust offered? | No. They are not in the sword's hammer list. | `Scripts/LootData.lua:20030-20060` |
| Hydra slam damage | 16. The slam's touchdown fires `HydraTouchdown`. | `Game/Units/Enemies.sjson:2706`; `Game/Projectiles/EnemyProjectiles.sjson:1376-1384` |
| Does Sure Footing cover all mines? | No. `BloodMine` sets `DamageType = "Enemy"`. `ImpulseMine` and the barrels inherit Neutral through `BaseTrap` and `IsNeutral`. The boon applies only to Neutral damage. | `Scripts/EnemyData.lua:4-6`, `:26229`, `:26576`, `:26684`, `:26717`; `Scripts/Combat.lua:455` |
| Companion upgrade cost | 10 Ambrosia from rank 1 to rank 5: `Costs[1]` to `Costs[4]` while the level is below 5. | `Scripts/GiftData.lua:78`; `Scripts/AwardMenuScripts.lua:777-801` |
| Where is the regional keepsake rack? | A `GiftRack` in the post-boss rooms of Tartarus, Asphodel and Elysium. There is none in Styx. It needs the 10-gem `PostBossGiftRack` cosmetic. The Acorn for Hades goes on after Theseus. | `Scripts/RoomDataTartarus.lua:646-651`; `Scripts/RoomDataAsphodel.lua:551`; `Scripts/RoomDataElysium.lua:776`; `Scripts/ConditionalItemData.lua:434-439` |
| Does `FuseActivated` match the drawn fuse? | No. It is set one bridge frame (0.05 s) before the flash and decal are drawn. | `Scripts/Combat.lua:3681`; `Scripts/CombatPresentation.lua:3632-3644` |
| Is an enemy wind-up hook visible information? | Only if it records at the calls that draw the pose, fx, warning or marker, and clears at their teardown or on cancel. Recording on entry to `AttackOnce` is not enough. The function can wait for movement, switch attacks or return before drawing anything. Some configured poses are ordinary idle (for example `EnemyHydraIdle`), and the cancel path resets the graphic. Never export `PreAttackDuration`, which is sometimes random. | `Scripts/EnemyAI.lua:1360`, `:1402`, `:1428-1454`, `:1498`, `:1518`, `:1541`, `:1682-1688`; `Scripts/WeaponData.lua:7403` |
| Is the Mirror key count always drawn while the Mirror is open? | No. The key subtitle is created only when a selected row is still locked, and can be destroyed while the menu stays open. A new save marks every default row unlocked, so the subtitle can be absent while the first key panel is still locked. Each panel button draws its own key cost. The Pact screen has its own key subtitle. | `Scripts/MetaUpgrades.lua:216-232`, `:328-340`, `:637`, `:1672-1674`; `Scripts/RunManager.lua:175-184` |
| Does a hero stun draw a cue the mod can read? | Petrify does: `UnitFrozenFx` is created and stopped in Lua. The ordinary hit-stun's icon comes from sjson in the engine, with no Lua hook. | `Scripts/EventPresentation.lua:1082`, `:1101`; `Game/Projectiles/EnemyProjectiles.sjson:830` |
| Does the mod see Zagreus's own swings? | No. The `OnWeaponFired` hook returns early for the hero. | `mod/AgentBridge.lua:748-752` |

The digests also found two mod bugs, both fixed and still needing a live check:

- Trial door gods were read from `room` instead of `room.Encounter` (3da0098).
- Invisible enemies, such as Hades while faded, were exported to the policy (04dcb99).

## 2. Judgement calls

- **Weapon: stay on the Stygian Blade for the next training cycle.**
  - All logged data, the heuristic and BC v6 are sword-specific.
  - The shield (3 keys) is the strongest alternative: bash and throw fire on one press, and the block needs a hold. Run it later as its own experiment with its own policy, once holds work.
  - Keys go to the Mirror panels first (5 then 10 keys).
- **Sword hammer order for a tapping agent:**
  1. Piercing Wave. A separate 30-damage wave on every swing that fires, reaching past the blade (`Scripts/TraitData.lua:21225`).
  2. Breaching Slash: ×4 against armour.
  3. Flurry Slash: hit 1 becomes 25; recovery becomes uncancelable.
  4. Double Edge, once dash-strikes are deliberate.
  5. Shadow Slash, once backstabs are deliberate.

  Never take Cursed Slash. Defer World Splitter, Cruel Thrust and the special hammers until holds exist.
- **Ares attack boon (Doom): band about 40, unless the duo is in reach.** Raised to 75, level with Artemis and Athena, on 2026-12-23: without Poms he measured 54 and 57 damage a swing, against 55 and 51 (handoffs 177 and 178). The reasoning below is the earlier one.
  - Base Doom does not stack or refresh during its 1.1 s, and the sword swings faster. Dire Misfortune makes it stack, so re-score when that boon is on the tray (`Scripts/TraitData.lua:10774`).
  - Merciful End is offered once an Ares attack or special and an Athena attack or special are on the tray (`Scripts/LootData.lua:1930-1936`). Score it on the tray after the pick: an Ares attack that replaces an Athena attack removes the half it was meant to pair with.
  - Once Merciful End is owned, Athena's deflects (Divine Dash, her cast, Holy Shield) also trigger it (`Scripts/TraitData.lua:34774-34807`).
- **Combat spacing.**
  - Hit 1 reaches 260 from its projectile; hit 2 has a 170-unit barrel and a shorter polygon.
  - The Thug triggers at 200 and lunges to about 320, so the current 90 to 180 standoff is inside most melee triggers.
  - Target band: 180 to 240, attack at 240 or less. Leave at least 0.5 s between attack presses (five steps), so that every press is hit 1. Keep the pause with Flurry Slash too; drop it only once holds (C5) can fire hit 2 on purpose.
  - Treat both numbers as provisional. Measure hit rate and press-to-hit timing live before freezing them.
- **Cast: only beyond sword reach (above 280), and checked after the attack.** The base cast roots Zagreus and cannot backstab. Parting Shot lets it backstab (`Scripts/TraitData.lua:8846`) but it still roots him. Its 13-frame charge may not finish on one press (verify live).
- **Fiery Presence: not now.** Swapping a Mirror row keeps each side's ranks (`Scripts/MetaUpgrades.lua:1704`), so nothing is lost by waiting. It needs Nyx's respec talk first. Darkness is better spent on the survival rows in B4.

## 3. Plan

Effort is S, M or L. "Live" means the item needs a game session to verify. Order within a group is priority order.

### A. Perception: mod and encoder

General rule for every new export: gate it on the drawn cue, not on the underlying game state. Clear it when the cue ends, the unit dies or the room changes. Export no timers.

1. **Hazard rows (S, live).**
   - Breakable rows gain `name`; today they are `{id, x, y}` (`mod/AgentBridge.lua:180`).
   - Barrels, eggs and mines gain `fusing`, set only while the fuse flash or warning decal is drawn and the unit is still in `ActiveEnemies`.
   - `DartTrapEmitter` moves from enemies to traps, with a test that asserts the move.
   - Per enemy, `storedAmmo`: a lodged bloodstone, only while its drawn pip exists and the enemy is visible (pips created at `Scripts/Combat.lua:2912-2923` and `Scripts/CombatPresentation.lua:451-464`). Boiling Blood (B4) pays off against these.
   - Units that are not drawn, such as lava controllers, are excluded from the policy rows.
   - The encoder gets a hazard class (pot, fuse, plate, lane, lava) for the nearest few.
2. **Telegraphs (M, live).**
   - Wrap the global drawing calls (`SetAnimation`, `CreateAnimation`, `StopAnimation`) and the marker calls (`CreateTargetMarker`, `FinishTargetMarker`). Record only for an enemy unit and only for names on an allowlist of real wind-up poses, fx and warnings; this also covers `RamAILoop` (`Scripts/EnemyAI.lua:2154-2168`).
   - Per enemy, record the drawn pose, fx and warning names and the first frame they were drawn. Clear on teardown, on fire and on cancel.
   - Rule 4 requires the wrapper to:
     - forward the original call once, with identical arguments, return values and errors;
     - write only to a mod-owned table;
     - never `wait`, never call `Random`, never write enemy fields.
   - Test both the fire path and the cancel path.
   - Trap AI that never calls `AttackOnce` is not covered; the trap's own `firedAgo` covers it.
   - The encoder gets a telegraph bit and its age per enemy slot, plus a hero flag for a target marker on Zagreus.
3. **Encode fields the mod already exports (S, encoder only):**
   - `lava`: true while the lava vignette is drawn (`ScreenAnchors.LavaVignette`), exported by the mod. The raw `hero.onLava` moves to `info` for rewards and metrics only;
   - enemy facing relative to the hero;
   - `hero.weapon`;
   - an enemy threat class from `name`.
4. **Status and interactables (S, live).**
   - `poisoned`: true while `ScreenAnchors.PoisonVignette` exists (`Scripts/CombatPresentation.lua:2935-2964`).
   - `petrified`: true while `UnitFrozenFx` is drawn on Zagreus (`Scripts/EventPresentation.lua:1082-1101`). No flag for the ordinary hit-stun, which has no Lua-readable cue. Never the effect table or a control-lock bit.
   - Cure pools and health fountains as interactables: position, ready or spent from the full or empty animation (`Scripts/Interactables.lua:912`), and whether the use prompt is up.
   - The encoder gets `poisoned`, `petrified` and the nearest ready pool or unused fountain.
5. **Boon card details (M, live).** Read only what the card draws: the formatted number fields, the exchange's trait and rarity, the Chaos blessing (the second half of the drawn title), whether the card is a Duo (the drawn Duo frame, `Frame = "Duo"` at `Scripts/TraitData.lua:86` and `BoonEntranceDuo` at `Scripts/UpgradeChoice.lua:192-194`; Duos and Legendaries both carry `Rarity = "Legendary"`), and the displayed reroll cost (`Scripts/UpgradeChoice.lua:238`, `:310`, `:444`, `:516`).
6. **Mirror key panel (S, live).**
   - Each unlock button while it is drawn: position, `Cost`, and whether it is drawn as affordable. This is what B4 uses.
   - The key count, only while `SubTitleKeys` exists and its engine id is still live (the game destroys it but keeps the Lua entry); it can be absent on a fresh save. Take the number from the value given to its text box, and treat it as stale after a panel purchase, which spends keys without refreshing the subtitle.
   - Test the last unlock and a read-only Mirror.
7. **Door elite skull and shop rows (M).**
   - The elite flag from the lit skull decoration (`Scripts/RoomPresentation.lua:1660`).
   - Shop wares from the rendered rows. Do this with the shop buyer.
8. **Hero swings and outgoing hits, reward-only (S, live).** Record Zagreus's own `OnWeaponFired` events and each enemy hit in `info`, never in `obs`. D3 needs them. Each record carries the weapon name and the time. Linking each Piercing Wave (`SwordThrustWave`) to the swing that fired it is required. The wave is fired from that swing by `CheckPlayerOnFirePowers` (`Scripts/Powers.lua:38-49`, `Scripts/TraitData.lua:21225-21231`). A projectile instance id is optional: hit arguments name the source projectile but not its instance (`Scripts/Combat.lua:744`; `docs/game_state_reference.md:387-395`).

### B. Macro rules

1. **Walker swings only at a pot that blocks it (S).**
   - Swing only when the blocker is a named `Breakable*` that obstructs the route. Aim at the pot.
   - Veto the swing if the arc or a Piercing Wave line crosses a visible fuse hazard.
   - Otherwise, or when hazard rows are missing, sidestep.
   - Accept this on a fixture first; current recordings lack `name` and `fusing` until A1 ships.
2. **Boon chooser on exact names (M).**
   - Replace rarity-first sorting and the substring `NAME_HINTS` with bands per trait id. The starting table is in `docs/knowledge/antigravity/boons.md`, adjusted by section 2.
   - Rarity is a tie-break within a band.
   - Pass the visible tray, so the chooser knows which slots are empty.
   - Pom chooser: Pom the attack, never the Divine Dash deflect.
   - Chaos: on a Chaos menu only (`subject == "TrialUpgrade"`), refuse a card by its curse trait id, which today's exported card `name` already carries (A5 adds the blessing later): `ChaosCursePrimaryAttackTrait` (Maimed), `ChaosCurseSecondaryAttackTrait` (Flayed), `ChaosCurseCastAttackTrait` (Addled), `ChaosCurseHealthTrait` (Atrophic), `ChaosCurseTrapDamageTrait` (Abyssal), `ChaosCurseMoveSpeedTrait` (Slothful), `ChaosCurseDashRangeTrait` (Halting), `ChaosCurseDamageTrait` (Excruciating), `ChaosCurseSpawnTrait` (Roiling), `ChaosCurseHiddenRoomReward` (Enshrouded).
   - Exchange-aware scoring and printed numbers wait for A5.
   - Log the band chosen next to the rarity-first pick.
3. **Hammer chooser (S).** The order in section 2.
4. **Mirror order and key panels (S/M).** This replaces `_PRIORITY` and `choose_mirror_upgrade` in `agent/macro/mirror.py`, which today rank Death Defiance first and never press a panel.
   1. Press the 5-key, then the 10-key panel when its button is drawn as affordable (needs A6).
   2. Greater Reflex.
   3. Thick Skin to rank 5.
   4. Infernal Soul, then Boiling Blood.
   5. Death Defiance rank 2 only after Greater Reflex and Thick Skin rank 5.
5. **Door table (S).**
   - Score every string in section 1. Each `*RunProgress` name scores like its base reward.
   - `RoomRewardHealDrop` scores as food, rated highly only at low HP.
   - Apply HP- and money-dependent adjustments. The starting table is in `docs/knowledge/codex/meta_progression.md`.
   - Keys, Nectar and gems must outrank the biome exit.
6. **Fountains and cure pools (S, live, needs A4).**
   - A health fountain is used once, and the exit stays locked until it is.
   - A cure pool is used only while poisoned and ready; it can be reused.
7. **Gifts and keepsakes in the House (S).**
   - Extend the gift list to characters the House export already covers. Gifting today happens only in the `DeathArea` (`scripts/run_agent.py:226`) and `agent/macro/house.py` gifts only Cerberus. Order: Achilles, then Skelly. In the courtyard Skelly is the unit `TrainingMelee`, but its table sets `Groups` twice and the later `{ "NPCs" }` wins, so the House export already lists him as `NPC_Skelly_01` (`Scripts/EnemyData.lua:7463`, `:7484`, `:7518`). Gifting him only needs the gift step to run in `RoomPreRun` as well.
   - Keep the collar equipped.
   - Later, with A9: the Contractor (free Tartarus fountain, then the 10-gem `PostBossGiftRack`), Athena and Eurydice gifts during runs, and the Acorn at the post-Theseus rack.

### C. Heuristic (the BC teacher)

1. **Spacing and order (S).** These are changes to `HeuristicPolicy._choose` and its tests, which today cast before attacking and stand at 90 to 180.
   - The band, combo pause and cast rule from section 2. The pause is a per-policy attack cooldown of five steps after each attack press.
   - Check the attack before the cast.
2. **Minimum dodge (M, needs A2).**
   - Dash sideways on a drawn melee wind-up. Use separate responses for a lunge (sidestep) and an area whirl (leave the radius).
   - Then punish inside the enemy's recovery window, read from `firedAgo`.
   - Walls and the extent of dry floor are not exported. The first dodge therefore dashes perpendicular to the attacker, to the side away from the nearest hazard row. If a dash moves the hero less than half its usual distance, try the other side next time. Full landing-point choice (dry land in Asphodel) waits for a terrain export (A10).
3. **Hazard reflexes (S, needs A1 and A3).**
   - Dash off lava when the vignette first appears. Repeat only on fresh evidence: the vignette stays drawn for 0.8 s after it starts to end (`Scripts/CombatPresentation.lua:2983-2989`), and stepping back on during that time does not start a new vignette (`:2973-2974`).
   - Step out from an armed plate within 120, or an axe within 160.
   - Leave a fusing blast area.
   - Never attack a fuse hazard unless a foe is inside its radius and the hero is outside it.
4. **Kill order (S).** By enemy name:
   - Tartarus: Brimstone, Witch, then a Wringer within grab range (1.1 s stun), Lout, Thug.
   - Asphodel: Gorgon, then the bombers.
   - Elysium: the shield crystal, then Flame Wheels.
   - Styx: Satyr, then Snakestone.
5. **Holds (M).** A move may span N steps without a forced release: Nova (0.3 s), later the shield block. Do this after press-to-fire timing has been measured.

### D. Rewards and metrics (hidden values allowed here only)

1. **Per-hit damage and heal ledger (M, live).**
   - One `info` row per hero hit:
     - attacker name;
     - source weapon;
     - effect name;
     - Neutral flag;
     - amount;
     - HP and pips after.
   - Separate rows for heals and Death Defiance revives.
   - Sum per room and per run. Sampling HP once per step misses a hit followed by a heal or a revive.
2. **Shaping (S).** All terms are costs, off by default, each in its own PPO cycle. There are no positive bonuses for cures or pool use: poison can be re-applied on purpose, and pools work while unpoisoned.
   - A penalty for HP lost to Neutral sources, taken from ledger events.
   - A penalty for each Death Defiance spent, from the revive event, and a much larger one for the last.
   - A small penalty per second of game time on lava (from the raw `onLava` in `info`; it and the vignette run on different clocks, see section 1) or poisoned, without double-charging a lava tick that is already counted as damage.
3. **Fix the whiff penalty before it is used (S, needs A8).**
   - Today `_whiff_cost` (`agent/env/combat.py:304-315`) counts attack-button steps, one unrelated damage event clears every pending whiff, and a held input can count several whiffs.
   - Attribute each hero swing from A8 to its own hits, by projectile id where available. A wave counts with its parent swing, never as a separate whiff. A swing whose hits cannot be told apart from a neighbour's is skipped, not charged.
   - Write the matching logic against fixtures first. Include an overlapping-wave case: a wave flies about 1.1 s (`Game/Projectiles/PlayerProjectiles.sjson:1417-1418`), so with the 0.5 s pause the previous wave is still live on the next swing, and its hit can land after the old 0.5 s cutoff. Without an instance id the fixture should expect such swings to be skipped. Enable the penalty only after that test passes.
   - Skipping ambiguous swings undercounts whiffs when waves overlap often. Watch hit rate against whiffs when the penalty is turned on.
4. **Metrics (S).**
   - Hit rate per attack press.
   - Damage taken by source.
   - Time spent poisoned.
   - Boon band chosen.
   - Rooms reached.
   - Boss reached.
   - Mirror panels opened.

### E. Order of work

1. **Offline code with fixture tests:**
   - B2, B3, B5 and B7;
   - C1 and C4;
   - the encoder half of A3 for the fields that exist.
2. **First mod batch, offline, tested where possible:**
   - A1, A2, the mod half of A3 (lava vignette), A4, A5, A6 and A8;
   - the D1 ledger, then D3 on fixtures;
   - the encoder for every new field, which fixes the observation layout for training;
   - then B1, B4 panels and B6 on fixtures;
   - C2 (minimum dodge) and C3 (hazard reflexes) on the new fields.
3. **Cross-provider review** of steps 1 and 2 (task 021 widens to cover them).
4. **One live session** (needs the user's go-ahead):
   - confirm the two mod fixes, every new row and its visibility gating;
   - confirm the 60 Hz charge reading, press-to-hit timing and dash distance;
   - run the new heuristic baseline for at least 30 rooms at speed 1.0.
5. **Training:**
   - A tap-only baseline is BC on the relabelled old logs, which lack the new cues. Keep it as a named baseline only.
   - The real cycle uses fresh demonstrations recorded after step 4, on the final observation layout, then PPO from BC, with and without the D2 terms (task 019).
   - Training runs stop at the Styx hub (`D_Hub`) and count it as a milestone until the Styx route exists. The agent dies around depth 6-7 today, so this is far off.
6. **Then:**
   - holds (C5);
   - A9, House and run exports: Contractor (`GhostAdmin`, gems), the post-boss keepsake racks, in-run gift prompts, consumable names (the Satyr Sack);
   - A10, terrain for dash landing points;
   - the Styx route (cure-pool routing, the Satyr Sack (`CerberusKey`) spawned in `D_Reprieve01` at `Scripts/RoomDataStyx.lua:616-625`, handed to Cerberus in `D_Hub` by `CerberusBossDoorUnlock01` at `Scripts/NPCData.lua:6257-6286`);
   - shops and wells (A7);
   - the shield experiment.

## 4. Open questions that need the game

- The frame clock behind `ChargeTimeFrames` (60 Hz inferred). Does sword hit 1 always fire on one 0.1 s press?
- Does Nova fire on a short press or need a hold?
- Press-to-fire and fire-to-hit time for each move. Hit 1 reach measured from the hero.
- Dash distance: 300 or 400.
- Do foe projectiles light barrels? No script check prevents it.
- Does the cast finish on one press?
- Does Hades's phase-1 position leave `obs.enemies` while he is faded, and return when he reappears?
- Does the Trial door export two gods?
- How long does the lava vignette lag the first contact, and how long does `hero.onLava` outlast it? Step off a tile and wait.
- Hero-fire events (A8): one row per blade swing, and a separate row per wave? Do the fire `Volley` and hit `ProjectileVolley` fields identify a wave instance?
- Lava re-entry during the vignette fade: is the new contact visible at all?
- How often does a food fallback door appear? Expect almost never.
