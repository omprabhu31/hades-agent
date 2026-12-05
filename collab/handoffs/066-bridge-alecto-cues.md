# 066: Bridge: log Alecto's enraged chase lightning and keep her rage animation visible
Status: DONE (merged; Grok and Antigravity signed off 5bf7a7e after one fix round; live check pending: GetAnimationName/GetBaseDataValue reads (info.windupDiagnostics), enraged chase rows in info.groundWarnings, rage pose duration)
Owner: Codex

## Goal
Two gaps in the read-only mod keep the agent blind to Alecto's two biggest damage sources (task 064 audit: rage blast 372 raw, chase lightning 315 and the final hit in all five post-058 fights):
1. `HarpyLightningChaseRage` never reaches the log-only `info.groundWarnings`. Its first return takes the `unexpectedVolleyAfter` path (`mod/AgentBridge.lua` around 1566-1581, the fire-wrapper return for ground warnings), the source becomes `suppressedAfterRejection`, and every later launch is `noMatchingRequest`: `published` stays 0 in all five fights, while ordinary `HarpyLightningChase` publishes every request (Grok and Antigravity reviews of 064). The enraged swap is `EnragedWeaponSwap` (`WeaponData.lua` ~6358) fired via `FireWeaponFromUnit{..., AutoEquip = true}` (`EnemyAI.lua` ~2408).
2. The rage build's on-screen animation is exported as a wind-up only on its first sample: `AlectoRageBuild_Start` is a `PreAttackAnimation` and so in `WindupNames`, but it chains to `AlectoRageBuild_Loop`, which is not, so `obs` loses the pose after one bridge sample. The policy saw it on a decision frame in only 2 of 5 fights, so 064's 3.4 s rage spacing armed in only those two.

## Evidence
- `runtime/logs/session058.jsonl`, `session059.jsonl` (main checkout, git-ignored): `info.groundWarningDiagnostics` per source (e.g. `510595:HarpyLightningChaseRage`: `unexpectedVolleyAfter: 1`, `suppressedAfterRejection: N-1`, `noMatchingRequest: N`), `heroDamage` rows, enemy `windup` fields. Fights: live058b episodes 35, 58, 82; live059 episodes 75, 87 (`runs/*/episodes.jsonl`).
- `collab/handoffs/064-alecto-round2.md` Report; `collab/handoffs/050-*.md` (the ground-warning design, its reviews and live checks); `docs/knowledge/lightning_warnings.md`.
The lead gives the absolute path of the main checkout in the task message.

## Hard rules (repeat)
- AGENTS.md rule 4: the mod stays read-only (no gameplay, damage, drop, RNG or difficulty change; no waits in hooks; errors isolated with pcall; original return values and errors preserved). Everything must stay removable by `mod/uninstall.sh`. Any new global table goes in `SaveIgnores`.
- Rule 5: export only what is drawn on screen. The rage loop animation is drawn on Alecto, so exporting it as part of her visible pose is in scope. Ground-warning rows stay log-only `info` (not `obs`) until the lead's live check; do not move them into `obs`.
- Do not install the mod, launch Hades or send input. Do not touch saves. No absolute home paths in committed files.

## Scope
May edit: `mod/AgentBridge.lua`, `tests/test_bridge_mod.py` (and other bridge tests), `docs/knowledge/lightning_warnings.md`, `docs/knowledge/enemies_bosses.md` (Alecto notes). Must not touch: `agent/` (064/065 own the policy), `scripts/`, `mod/install.sh` / `uninstall.sh` unless required (say why), saves, the game, `runtime/` and `runs/` (read only).

## Task
1. Establish from the game scripts why the enraged chase's first return looks like an unexpected volley (AutoEquip swap, volley counter, weapon name change) and fix the matching so enraged strikes publish exactly once per drawn decal, without re-opening the misattribution cases 050's reviews closed (rejected observer results, overlapping strikes, death before confirmation: see the late 050 review finding 3 in `collab/LOG.md` 2026-12-05 and fix it too if it is in the same path).
2. Keep a wind-up visible while the rage animation is on screen: treat the animation chained from a `PreAttackAnimation` (here `AlectoRageBuild_Loop`) as the same pose, with `ago` measured from the Start, ending when the game swaps the animation away. Do it generally (from the animation data's chain, not an Alecto special case) if the data allows; otherwise explain.
3. Tests in the existing Lua-fixture style (`tests/test_bridge_mod.py`) for both, plus a regression that ordinary `HarpyLightningChase` and Meg's lightning still publish as before.
4. A live-check plan the lead can run: what to look for in the bridge log to confirm enraged rows and the loop pose.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests mod` passes (also with `HADES_TEST_RUNTIME` set to the main checkout's runtime); `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` clean.
- Commit on branch `fix/066-bridge-alecto-cues` only. Fill in the Report below.

## Report

### Cause and fix

- The game substitutes `HarpyLightningChaseRage` before requesting fire
  with `AutoEquip`. It is a separate gun. The macOS build looks up the
  requested name and equips it if absent. The gun can come from the
  weapon pool, where initialisation leaves the volley field intact.
  `GunWeapon::Fire` advances that field and `Weapon::PostFire` includes it
  in the launch event. The old return check assumed a missing pre-equip
  counter was zero, so it could reject the inherited baseline.
  Sessions 058 and 059 contain the rejection and room-long suppression
  pattern. The raw counters were absent from those historical logs.
- An isolated first AutoEquip request now confirms the launch against the
  named gun's live counter and the counter read on return. Later requests
  retain the sequential check. Callback duplicates, ambiguous overlaps
  and rejected requests remain guarded. A same-centre projectile death
  uses the native weapon and projectile volley to identify its strike.
  Death before deferred confirmation marks the pending strike as dead
  while leaving the FIFO aligned.
- The rage wind-up follows the animation data's `ChainTo` sequence and
  checks the current unit graphic. It keeps `AlectoRageBuild_Start` and
  measures age from its original draw while the loop is visible. An
  animation change or cancellation clears the cue. The observer also
  handles the `Id` used by the game's rage-ending `SetAnimation` calls.

### Verification

- `python -m pytest -q tests mod` in the `hades` environment passed with
  1,114 passed and 42 skipped. Using the main checkout's runtime fixtures,
  1,140 passed and 16 skipped.
- `python -m pyflakes scripts agent` in the same environment and
  `git diff --check` passed.
- Lua fixtures cover the native animation chain and cancellation,
  first-equip counters for both chase variants and Megaera, duplicate
  callbacks, counter jumps, overlaps, and a deferred launch whose
  projectile dies at the same centre as a tracked strike.

### Live check for the lead

- In a fresh normal-speed game session, align an Alecto room clip and the
  bridge JSONL at the first enrage. For each chase variant, compare
  `launchEvent`, `popped` and `published` with the visible decals. Check
  the first enraged request for `autoEquipBaseline` and inspect any
  `unexpectedVolleyAfter`, `desync`, or `deathBeforeLaunch`. Check
  retirement at detonation and compare the callback time to decal onset.
- During a rage build, check consecutive samples for the start cue name
  and increasing `windup.ago` across the loop. Verify the cue disappears
  on the first sample after the end graphic or a visible interruption.
  Repeat with Megaera to check ordinary warning publication. The live
  comparison also needs to establish camera visibility and callback lag
  before any policy consumes warning rows.

### Fix round 1

- Session 058 frame 109299 shows the rage start cue at age 0.01 s. At
  frame 109300 the cue is gone and the new `HarpyBeamAlecto` shot and
  `firedAgo` both read 0.05 s. `AttackOnce` launches the attack's
  `DumbFireWeapons` before invoking the rage build function. The earlier
  fire hook cleared the cue at the auxiliary launch.
- The bridge now follows only the immediate looping successor of a
  uniquely owned scripted wind-up with `SkipFireWeapon` and auxiliary
  weapons. Animation names used for idle, release or recovery are
  excluded. The owning attack's listed auxiliary fire can preserve the
  cue. Own-weapon fire and unrelated fire clear it. Confirmed the Hydra
  pre-attack → fire → post-attack chain and the Longspear pre-attack →
  fire chain against the installed animation data. Both retain ordinary
  release behaviour in the fixtures.
- Missing, mistyped or failed native reads preserve the hook-based cue
  lifecycle. Compare `loopResolved`, `loopObserved` and `graphicChanged`
  in `info.windupDiagnostics` against the clip around the first blast,
  ongoing rage loop and pose replacement or interruption. The same
  log field counts chain, loop and graphic read failures. Native reads
  still need in-game verification.
- The first-equip fixture now asserts that the native counter advances
  before a deferred callback and that no row publishes before delivery.
  Seven new release and fire regression cases fail on `6c89e71` and
  pass in this round.
- `python -m pytest -q tests mod` in the `hades` environment passed with
  1,127 passed and 42 skipped. With the main checkout's runtime fixtures,
  1,153 passed and 16 skipped. `python -m pyflakes scripts agent` and
  `git diff --check` passed. Live validation is pending.
