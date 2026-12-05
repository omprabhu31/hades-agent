# 058: Survive the Fury fights, Alecto first
Status: DONE (merged; Grok and Antigravity signed off after one Codex fix round and a lead rule-5 fix; lightning step-off dormant; live check pending)
Owner: Codex

## Goal
Raise the win rate in the end-of-Tartarus Fury fights, above all Alecto (A_Boss02), using visible information only. Find from the logs what actually kills the agent there, and change the heuristic's boss behaviour so those hits are avoided.

## Evidence (runs 2026-12-03 to 2026-12-05, all policies)
Boss-room outcomes (`runs/2026120[3-5]*/episodes.jsonl`):
- A_Boss01 (Megaera): 6 cleared, 9 dead.
- A_Boss02 (Alecto): 1 cleared, 7 dead. Deaths come fast (18 to 44 game seconds; damage taken 44 to 260).
- A_Boss03 (Tisiphone): 4 cleared, 4 dead.
- Mini-bosses are mostly fine (A_MiniBoss01 22/23, A_MiniBoss04 23/28 with 3 step limits; B_MiniBoss01 0/2).
Heuristic-only Alecto fights: heuristic-live052g (room_0045), heuristic-live053 (room_0037), both deaths with 240 to 260 damage taken in about 42 s. Learned-policy Alecto fights: ppo-v12b-c2 (rooms 0003, 0089, 0117), ppo-v12b-c3 (0007, the one win), ppo-v12b-c3b (0033), eval-ppo-v12b-c3b (0048).

Raw bridge observations (every frame: hero, enemies with names/positions/angles/health fraction as displayed, projectiles, drawn telegraph cues, traps) are in the main checkout's git-ignored `runtime/logs/*.jsonl` (live052*, live053, session055, session056, session056b; each line is a log prefix then JSON with `k` and `d.obs`). Episode `time` fields and clip names in `runs/*/episodes.jsonl` and `runs/*/clips.jsonl` locate each fight; clips are in `runs/<run>/clips/`. The lead gives the main checkout's absolute path in your task message.

## Context
- `agent/policy/heuristic.py` already has Megaera-specific dodges (FuryBeamCharge beam, FuryLungeCharge lunge, whip whirl) and per-cue danger radii (`Fury2LungeCharge`, `Fury3LungeCharge` appear in the radius table). Alecto and Tisiphone mostly fall through to the generic logic.
- Task 041 (`collab/handoffs/041-meg.md`) was the Meg work; read it for what was learned.
- The learned policies are trained from this heuristic (behaviour cloning relabels logs with the current HeuristicPolicy as teacher), so heuristic improvements feed the next BC/PPO cycle. Do not change `agent/learn/`.

## Hard rules (repeat)
- Visible information only (AGENTS.md rule 5): positions, drawn telegraphs and projectiles, displayed health bars. Never hidden values such as AI timers, rage meters the UI does not show, or unrevealed state. Game scripts may be read to learn what a visible cue means and its timing, quoted only as short cited excerpts.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input.
- No absolute home paths in committed files.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/env/` (observation encoding only if a visible cue is already exported but unused; say so), tests under `tests/`.
Must not touch: `mod/`, `agent/learn/`, `agent/macro/`, `scripts/run_agent.py`, saves, the game.

## Task
1. For every Alecto fight above (and the Megaera deaths if time allows), reconstruct from the observations what preceded each large health drop: which enemy, which drawn cue or projectile, where the hero was, what it was doing. Summarise the top causes with counts and frame evidence.
2. Implement targeted, visible-information responses for the top causes (for example a dodge or spacing rule for a specific telegraph), following the existing Meg patterns.
3. Offline tests built from recorded frames that show the new behaviour reacts to each cue as intended and that Meg and generic behaviour are unchanged where they should be.
4. State honestly what cannot be verified offline.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (skips expected without runtime/; run any runtime-backed tests with the main checkout's runtime too and report).
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Commit on branch `fix/058-fury-fights` only. Fill in the Report below, including the cause table.

## Report
I streamed the seven bridge logs by room and matched the eight Alecto visits to episode end times. I counted each distinct `heroDamage` row once, grouping the new rows by weapon and the first frame that reported them. The totals below are raw logged damage, including overkill. Episode totals measure decreases in HP between their own samples.

| Cause | Fights hit | Frames with new damage | Raw damage | Frame evidence |
| --- | ---: | ---: | ---: | --- |
| Alecto rage blast | 8 | 58 | 473 | `live052c:128010–128011`, hero at (5256, 4579.2), 51 units from Harpy2 and stationary. `AlectoRageBuild_Start` was visible for a sampled frame just before ten 4-damage rows. At `live053:82829`, ten more landed from 31 units during stationary sword use with no immediately preceding rage pose in the export. |
| Alecto chase lightning, both versions | 7 | 41 | 324 | `live052c:128568–128579`, drawn decal centred at the stationary hero (5362.4, 4645.1). The sword continued to fire, and the third consecutive 9-damage strike landed at 128579. A warning was present in one of the four most recent samples for 38 of the 41 damage frames, including the damage frame. |
| Alecto homing saw, both versions | 5 | 29 | 205 | `live052c:128645–128653`, the hero stood about 208 units away on the bearing of `AlectoWhipShotCharge`, then took 7 and 14 damage after launch. `live053:83325–83348` contains seven further 7-damage hits while the hero moved round the west side, after the matching launch had aged out of the shot ledger. |
| Spike plates | 5 | 30 | 150 | The five affected visits used PPO. For example, `session055:106113–106978` accounts for 45 spike damage. The heuristic escape reuses the existing spike and terrain checks. |
| Alecto lunge | 5 | 10 | 126 | `session055:2467–2469` shows `Fury2LungeCharge` at age 0.69, with the hero moving east along the attack lane and swinging just before a 13-damage hit. |
| Alecto whip arc | 7 | 18 | 118 | `live052c:128205–128206`, hero stationary about 59 units from Harpy2 with the `Fury2BeamCharge` pose at age 0.48. The launched attack was `HarpyWhipArc`, which dealt 7. |
| Lout and Alecto rage follow-up beams | 4 | 7 | 41 | Lout melee did 24 in the two heuristic fights. Alecto's lunge and whip follow-up beams did 17 across the c3 win and c3b death. |

All individual samples with at least 12 new raw damage are below. Distances are rounded world units from the preceding visible Alecto position to the current hero position. Motion uses successive observed positions. Sword, Cast and Dash refer to recent hero weapon fires in the previous 0.5 game seconds. A recent fire describes what happened on screen, without identifying a held key.

| Fight | Frame evidence for each large damage sample and repeated attacks |
| --- | --- |
| live052g, room 0045, `live052c:127682–128794` | 128011 rage blast 40 at 51 units, stationary, recent sword, rage start at 128010. 128653 and 128689 saw 14 each at 235 and 234 units, moving after the charges at 128645 and 128680. 128751 rage blast 40 at 42 units, stationary, recent sword, following an earlier whip-arc pose. |
| live053, room 0037, `live053:82349–83348` | Rage blast 12 at 82624, closing with a recent sword press at 52 units. Rage blast 40 at 82829 and 28 at 82873, stationary at 31 and 50 units with recent sword. Closest recorded poses were whip arc at 82600 and 82806. The saw hit seven times over the moving final sequence at 83325–83348. |
| c2, room 0003, `session055:1969–2617` | 2469 lunge 13 following the pose at 2467, moving with recent sword. 2591 rage blast 12 at 42 units, stationary with recent sword, after the rage start at 2578. |
| c2, room 0089, `session055:106113–106978` | Lunge 13 at each of 106639, 106901 and 106978, moving after visible charges at 106637, 106900 and 106976. Recent sword for the first, dash and dash-strike for the last. 106756 rage blast 16 and lightning 9 at 52 units, stationary with recent sword. Rage start at 106705. |
| c2, room 0117, `session055:135449–136335` | Five separate 9-damage lightning hits. At 135920 the hero stood at (5768.3, 4856.9). The final strike at 136335 hit while moving south at (6738.3, 4714.5). |
| c3, room 0007, `session056:3795–4981`, cleared | No individual sample reached 12. Seven 6-damage chase strikes at 4414–4558 and six more enraged strikes at 4833–4981. The hero was stationary in the frames before 4461 and 4833, and moving during 4480 and 4850. |
| c3b, room 0033, `session056b:34447–35522` | 34782 lunge 13 after 34780, moving with recent sword. 35224 lunge 13 and rage beam 4 after 35223, moving with no hero fire in the previous half second. 35405 rage blast 12 from 57 units, almost stationary with recent sword, after the rage start at 35404. 35515 lunge 13 after 35512, moving with recent dash and sword. |
| eval c3b, room 0048, `session056b:156281–157299` | 156492 and 156603 lunge 13 each, moving after poses at 156488 and 156601, with recent cast and sword respectively. 157060 rage blast 40 at 41 units, moving with recent dash and sword, following an earlier whip-arc pose. |

For the nine Megaera deaths, the same raw ledger totals 335 for whip whirl, 321 for lightning, 286 for lunge and 196 for beam, with 102 from adds and spikes.

The heuristic keeps space from Alecto at point-blank range, widens that spacing after the brief rage-start pose, and guards the whip arc, the saw departure lane and the lunge through release. The new avoidance uses the existing joint hazard guard, including trap and terrain checks. The lightning step-off was prototyped offline. Commit `6938420` removed the policy's access to the bridge warning ledger, so the step-off is dormant pending live verification of the export under rule 5. Reference geometry and timing come from `WeaponData.lua` (HarpyLungeAlecto, HarpyWhipArc, HarpyWhipShot, HarpyBuildRage), `EnemyWeapons.sjson` (HarpyBuildRageBlast) and `EnemyProjectiles.sjson` (HarpyLungeAlecto, HarpyWhipArc, HarpyWhipShot, HarpyLightningAlecto).

The initial implementation's six-frame offline probe used the local room map and included two lightning frames with the prototype warning input. Those two decisions apply only to the prototype. Both versions requested a dash on the sampled lunge frame, with different headings.

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,042 tests and 19 fixture-related skips in an empty worktree runtime.
- The same suite with read-only main-checkout fixtures and the five required Asphodel frames extracted locally passed with 1,084 tests and one expected failure for B_Wrapping01 boat connectivity.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. An additional lint run over the two test files reported the pre-existing unused `stop` assignment in `test_env_combat.py:582`.

Live damage, dash timing, win rate and the trade-off between spacing and time to kill need gameplay validation. The first rage volley can start between decisions and the bridge provides no in-flight saw positions to the policy, so the saw response ends after departure. The current BC log reader uses the recorded observation payload and does not forward the separate drawn decals. The pose and spacing changes apply to its existing inputs. Independent review remains with the lead.

### Antigravity review follow-up

- P1-1 and P1-2. The 120-unit zone now activates only while the hero is inside it. The wider zone still covers the visible rage pose and its brief hold. A full-frame replay with the room map restored main's turns at `live052c:128013`, `128067` and `128133`, and its southward spike detour at `128175`. The previous revision stood still on each frame.
- P2. Harpy2's 0.65 multiplier in `EnemyData.lua` and its application in `EnemyAI.lua` establish the earliest plausible charge release. The heuristic uses that timing for every visible Alecto attack pose and keeps coverage through the normal release tail. At `session056b:35223`, the visible lunge charge was 0.43 seconds old. The previous revision walked and the fix requests a dash on the same heading. The recorded hit landed on frame 35224.
- P3. A replacement pose clears the old lane. A missing pose clears it before the earliest release, with a bounded tail afterwards because the attack could already have fired. Regression tests cover disappearance during charge and rage replacement on either side of the possible release. The lightning step-off remains dormant.

Seven new cases failed on `6938420` before the changes. The final targeted tests also cover rage replacing a charge after it could have fired. Against main (`ec1e29a`), a separate replay matched the action and reflex flag on all 500 Megaera and all 500 non-boss Tartarus combat observations tested.

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,049 tests and 19 fixture-related skips in the empty worktree runtime. With read-only main-checkout fixtures and a local five-frame Asphodel extract, the suite had 1,091 passes and one expected failure.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

The offline replay verifies requested actions. Live damage, survival and win-rate effects remain unverified.

## Live check (lead, session 058, 2026-12-05)
heuristic-live058b, speed 1.0: Megaera 1 of 3 (cleared episode 94 in 92.6 s), Alecto 0 of 3 (58.7, 59.5 and 67.2 s; longer than any earlier Alecto fight, which ended within 18-44 s), Tisiphone 0 of 2 (19.8 and 41.6 s). Alecto survival time improved but no wins; small sample. The lightning step-off stays dormant.
