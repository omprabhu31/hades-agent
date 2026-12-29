# 342: The marks of Theseus' god

Status: DONE, for review (not merged)

## Goal

Record the ground marks of Theseus' passive god strikes in `C_Boss01`, establish what the player can see, and prepare a walk-first response. All eight kinds are logging-only pending a live comparison of the bridge target, the drawn mark and the actual strike.

The baseline from 341 was 85 passive hits costing 611 HP over 14 fights in live121–131, or 44 HP per fight rounded. The dash was ready for 72 of the 85 hits. This comparison is for passive marks alone.

## Game data

`EnemyAI.lua:3972–3994` starts the passive weapon after Wrath on its own thread. `EnemyAI.lua:2462–2534,2568–2630` describes the slot and fire paths. A slot creates a temporary target at its requested point, fires, then destroys the target. Zeus has seven ticks at 0.15 s (`WeaponData.lua:10741`), Poseidon has eight slots around the target (`10814`), Athena has 17 fixed slots (`10990`), and Artemis defines 42 fixed slots (`11088`). The intervals and fuses vary.

The passive weapon mapping is in `EnemyWeapons.sjson:2518–2632`. The projectiles are stationary instantaneous types with a delayed detonation. Their launch graphic is attached where the projectile spawns. For unscattered types the requested ground point is the candidate centre for the live check. Zeus and Dionysus have native spawn radii of 700 and 650 respectively, so the request does not resolve their centres.

| God | Projectile definition in `EnemyProjectiles.sjson` | Fuse | Damage radius | Vertical scale |
| --- | --- | ---: | ---: | ---: |
| Zeus | `TheseusLightningBolt`, 4453 | 0.75 s | 250 | 0.5 |
| Poseidon | `TheseusPoseidonBoltPassive`, 4580, inherits 4527 | 0.75 s | 325 | 0.6 |
| Aphrodite | `TheseusAphroditeBoltPassive`, 4736, inherits 4683 | 0.75 s | 450 | 0.6 |
| Athena | `TheseusAthenaBolt`, 4825 | 0.75 s | 250 | 0.6 |
| Artemis | `TheseusArtemisBolt`, 4904 | 1.00 s | 150 | 0.6 |
| Ares | `TheseusAresBoltPassive`, 5033, inherits 4980 | 1.00 s | 450 | 0.6 |
| Dionysus | `TheseusDionysusBolt`, 5065 | 1.50 s | 150 | 0.6 |
| Demeter | `TheseusDemeterBolt`, 5164 | 1.50 s | 325 | 0.6 |

The shared decal artwork is owner-bound, holds its frame and uses a nominal scale radius of 175, start scale 0.9 and vertical scale 0.5 (`Fx.sjson:64258–64382`). Its turn and fade do not indicate movement of the ground centre. The animation radius is an artwork parameter. Athena uses a separate glow and rings, with a base scale radius of 100, vertical scale 0.5, zero start alpha and a 0.10–0.12 s visual FX interval (`Fx.sjson:75987–76004,76281–76335`). Its exact age at clear visibility and the on-screen radius remain open.

## Recorded frames

Inspected strips of individual frames from the four boss clips, using the HP change on the HUD to identify the logged passive hit. Clip times below are approximate to the frame sampling and seek. The clip offsets from the room cut vary, so each hit was matched locally.

| God | Visit clip | Frames inspected | Observation |
| --- | --- | --- | --- |
| Athena | live124, room_0036 | c. 165.8–166.4 s | Dark rings appear by the door before the gold impacts near 166.3 s and the HUD falls from 50 to 40. The spear and overlapping marks prevent assigning an exact onset to the strike that hit. |
| Artemis | live125, room_0036 | c. 178.5–179.4 s | Green rings appear beside the pillar and stay on their floor spots while the camera moves. The first strikes land within those rings near the 129-to-125 HP change. |
| Poseidon | live130, room_0086 | c. 178.55–179.25 s | The leading cyan ring sits under the hero's earlier position near the right wall. The matching burst lands within it as the HUD drops from 163 to 156. |
| Zeus | live126, room_0095 | c. 206.85–207.8 s | Pale yellow rings remain on the same floor patches until the lightning bursts, including around the 24-to-14 and 14-to-4 HP changes. They give no readable native spawn coordinates. |

The clips show the forecast artwork before each sampled strike and give candidate intervals for the live check. A reliable `VISIBLE_AGE` needs the launch of each specific mark. The historical `info.shots` stores the shooter's origin and uses projectile names that sometimes overlap Wrath (`AgentBridge.lua`, `AB.RecentShots` and the firing handler). `info.heroDamage` provides the strike's weapon, time and HP change. Neither supplies an individual mark's world centre or the native request target. (Corrected after review: `info.probe163` in the old logs does hold each passive launch's time and each strike's place and time, see "First review".) `OnWeaponFired` exposes no projectile ID. The firing callback may give a zero target vector, and the death callback supplies the actual end (`docs/game_state_reference.md`, section 3). This evidence keeps all eight kinds out of `VISIBLE_AGE`.

## Change

- `mod/AgentBridge.lua` stages passive requests and validates matching projectile launches through the existing warning FIFO. Fuse and projectile name are per weapon. The passive queue holds up to 48 pending requests to cover Artemis' 42 slots. Overlaps can be paired only when the event target confirms the queued request. The usual ambiguous and failed requests remain fail-closed.
- `info.groundWarnings` logs kind, owner, volley, launch time and requested ground point. Candidate centres use `x` and `y` for the six unscattered kinds. Scattered types carry only `targetX` and `targetY`. `info.groundWarningImpacts` retains a short, bounded list of passive death-event positions and times for matching against the recording. The death event never names a volley (-1 in every recording), so a scattered row cannot be paired with its strike and simply runs to the end of its fuse. All state is bridge-owned under `AB`.
- `agent/env/lightning.py` uses the existing draw-age and camera-box gates. Adding a confirmed kind to `VISIBLE_AGE` enables both the view and the policy in one line. The observer must first provide a verified `x` and `y` for that kind.
- `agent/policy/god_marks.py` supplies stationary strike ellipses to the existing `_out_of_marks` planner. It checks the proposed action first, prefers a safe step and spends a dash when it saves a strike the walk cannot. It yields to existing dodges, urgent stadium attacks, Wrath and an active Call. The planner considers other marks when picking a dash out of the first.

## Offline verification

The focused pytest run covered `test_bridge_mod.py`, `test_theseus_marks.py`, `test_fury_lightning.py`, `test_theseus_spin.py`, `test_theseus_wrath.py` and `test_pest_bombs.py` (420 passed). All 12 new cases failed against the base revision. `python -m pyflakes agent scripts` and `git diff --check` passed. The full suite belongs to the lead.

The local replay in `runtime/analysis/342/replay.py` used cuts for live121, 123–128, 130 and 131 from 322 and 337. It paired a passive HP loss with a projectile launch near the matching fuse. Strike centres in this test are proxies at the hero's recorded position around impact. The 0.30 s visibility threshold was injected by the replay for all kinds. Replayed windows used recorded observations, then a second pass integrated a flat-ground walk and dash model around each hit. The model leaves enemies on their recorded paths and approximates attack roots and dash protection.

Across 79 reconstructed windows and 909 decisions, 190 decisions changed and 57 newly chose dash. The recorded-observation pass replaced 4.837 s of attack, special or cast choices and gained 0.219 s, for a net loss of 4.618 s. The movement model counted 37 hits before and 15 after. Windows can overlap. These counts test response to constructed, hit-centred marks. They do not predict a live saving, prove a native centre or justify enabling a kind.

## Live gate

Start with the calibrated build in a fresh Lua state and leave the passive kinds logging-only. For each sampled god, use the clip HUD to align the log locally, then enumerate every strike including whiffs and off-screen strikes from `groundWarningImpacts`. Drop the groups of strikes that end at the same instant well before their fuse (the game clears all bolts at once, e.g. 11 at t = 1801.28 in live124): they are not strikes. Pair each strike left on screen with its launch by order within owner and kind (the death event has no volley), compare its candidate centre to the clip and to the impact, and inspect the first clearly drawn frame. Record every gap or ambiguous pairing. Use launch diagnostics to distinguish suppressed requests and missing callbacks, and leave a kind closed until those gaps are settled. The first live session must account for every strike it records. Additional sessions are needed for gods absent from that session.

Pass a kind when every matched in-view mark is clearly drawn by the proposed age, its centre is within 25 world units of the recorded impact, and launch-to-impact delay matches its fuse within 0.08 s at normal speed. Round the policy age up beyond the latest visible frame age and alignment uncertainty. Zeus and Dionysus require an independently resolved centre at launch before this gate can pass. Keep their candidates logging-only until such a source exists.

After enabling verified kinds, compare comparable phase-two fights and report each god's exposure. The proposed performance pass is at most 35 passive HP per fight against the 44 HP baseline, with no rise in spear, spin, Wrath or Asterius damage per fight. Revert the affected kind to logging-only on a wrong or unseen mark, a reproducible priority regression, or passive damage at or above 44 HP per fight on the comparable cohort. Treat intermediate results and insufficient samples as inconclusive.

## First review (Claude, 29 December): merge as logging only

- Fixed by the lead: the death event's volley is always -1 (about 1,950 passive deaths in six cuts), so the pairing rule above and the mod's scattered branch were wrong; the tests now use -1; Athena has 17 slots. Before Zeus or Dionysus is ever opened, a cancelled strike's row needs retiring by order.
- From the old logs (`runtime/analysis/342/review-claude/`): launches and deaths are equal in number for every god in eight cuts, with median delays of 0.75, 0.99 and 1.49 s. Athena's 17 and Artemis' 42 slots strike the same places in every salvo (spread 0.0); Poseidon's first slot lies 0 to 13.5 units from the hero at the launch.
- Artemis' rows depend on a prompt launch callback (all lost as `desync` at 30 ms in the reviewer's simulation, none at 8 ms): compare `published` with `request` in `groundWarningDiagnostics` after a session.
- Before opening Artemis, measure the planner: 5 to 8 ms a decision with 42 marks beside a running game.

## Second review (Antigravity, 29 December): fix first; done by the lead

- A salvo whose launch callbacks come only after several requests publishes nothing for any god if the event's target is zero, as documented for `FireWeaponFromUnit`. It fails closed and `info.probe163` still holds the launches and strikes, so it does not stop the logging. `groundWarningDiagnostics` now counts `eventTarget`; after the session read `request`, `published`, `desync` and `eventTarget`. If salvos are lost, pair by volley or use the fixed slots before opening a god.
- A state table left by an older bridge in the same room no longer breaks the snapshot. `GodMarks` skips a kind that is not a string.
- **Condition for opening any god:** the dodge's dash is checked against walls, traps and shots, but `check_walk` vets only a short walk. The reviewer's cases dashed across a spear lane at 250 units and through Asterius 240 units away (`runtime/analysis/342/review-antigravity/check_harm.py`). The landing and the way of a dash need a check against the spear, the bull, the spin and both bodies first, with tests in which both stand near.

## Visible ages from old clips (342b, Codex, 29 December)

`runtime/analysis/342/age/report.md`: 87 of 123 examined marks could be timed; the rest lay at the edge, behind a wall or prop, or under other rings. No mark on clear floor failed to appear. The candidate is the latest clear frame plus the alignment allowance (0.12 s; Ares 0.24 s), rounded up.

| God | Timed / examined | First clear age, median / max (s) | Candidate age (s) | Left before the strike (s) |
| --- | ---: | ---: | ---: | ---: |
| Athena | 14 / 25 | 0.339 / 0.405 | 0.55 | 0.20 |
| Artemis | 16 / 20 | 0.161 / 0.307 | 0.45 | 0.55 |
| Demeter | 10 / 11 | 0.109 / 0.184 | 0.35 | 1.15 |
| Poseidon | 9 / 15 | 0.085 / 0.178 | 0.30 | 0.45 |
| Aphrodite | 10 / 16 | 0.130 / 0.211 | 0.35 | 0.40 |
| Ares | 9 / 10 | 0.043 / 0.138 | 0.40 | 0.60 |
| Zeus | 8 / 11 | 0.064 / 0.109 | 0.25, but no centre | |
| Dionysus | 11 / 15 | 0.138 / 0.239 | 0.40, but no centre | |

The drawn rings and the strikes share the same floor patch, 6 to 56 units apart as measured through the camera model, which cannot settle the 25-unit criterion. The live session settles it exactly: `groundWarnings` gives the requested centre and `groundWarningImpacts` the strike. Zeus and Dionysus have no place that is known before the ring is drawn, so they stay closed. Poseidon had 13 delays of 0.84 to 0.90 s in live130, past the 0.75 s fuse, still unexplained.
