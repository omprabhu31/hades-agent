# 428: PPO that learns corrections to the hand-written policy
Status: DONE
Owner: Codex (implementation), Claude (lead)
## Goal
A reinforcement learning agent that plays through the hand-written policy (the teacher) and learns when to do something else, from live play. It starts as good as the teacher and has to end measurably better. This restarts training; the user's goal is a trained RL agent (user instruction, 2027-01-01).
## Context
- Read: `agent/learn/{network,ppo,live,records}.py`, `scripts/train_ppo.py`, `scripts/eval_policy.py`, `scripts/run_agent.py` (`policy_episode`, `main`, the sword trial's arms), `agent/env/combat.py` (reward, `step`), `agent/env/observations.py` (`HistoryEncoder`), `agent/policy/unstick.py`, and their tests.
- The old PPO learned every action from a clone that was worse than the teacher, some 60 to 100 rooms a cycle, and gave no reliable gain. A session gives about 85 rooms and 60,000 decisions at most, so the learner must start from the teacher and explore little, where it matters.
- The old reward pays raw damage (1 per 100 HP) against 2 for a death. In the late regions that is tens to hundreds of units a fight: it would teach trading the hero for damage.
## Design (the lead's; say so with evidence if something does not hold)
1. **Action**: one categorical choice a decision, `OPTIONS`: 0 follow the teacher; 1 to 8 dash that way; 9 to 16 walk that way without a button, held for 3 decisions; 17 attack, 18 special, 19 cast, each with the teacher's movement and aim. A held walk ends early when the teacher reports a reflex, stuck recovery or wading, or the episode ends.
2. **Mask**: an option is unavailable when it cannot be done or would undo what the teacher alone may decide: anything but 0 during stuck recovery, wading, approach or bank pulses, guarded spawn waits and the teacher's Call; dash during its recharge; cast without ammo; a dash or walk into lava, a pit or a wall by the room map, with the teacher's own landing checks; no room map, no movement option. Masked options have probability 0 in sampling and in the update (store the mask).
3. **Network**: input is `HistoryEncoder`'s vector plus a new block: the teacher's proposed action (one-hot, Call included), its flags, the nearest four shot rows the policy may see (only what `raw_obs` holds, AGENTS.md rule 5), free distance in the eight directions from the room map. Separate actor and critic bodies (128, 128). The actor's last layer starts at zero, and a fixed prior is added to its logits so that at the start option 0 has probability 0.95 under threat (a visible wind-up, a shot row or a hit within the last second, within 700 units where that applies) and 0.995 otherwise, the rest spread evenly over the available options.
4. **Reward** (`RewardConfig` of this trainer only, the env's default stays): share of max HP lost x 10; a Death Defiance 3; death 10; clear 2; enemy health as a share of each enemy's own maximum x 0.25, a boss's x 2 per phase; time 0.002 a decision. No single fight may pay more for damage than a death costs: test it with Hades' numbers.
5. **PPO**: semi-Markov: a held walk is one transition with its discounted reward and gamma^k. gamma 0.995, lambda 0.95. Collect over several rooms and update once at least 2,048 decisions are in (between rooms, inputs released), target KL 0.01 with early stop, entropy 0, a KL penalty towards the prior (coefficient 0.01) so it departs from the teacher only where that pays, learning rate 1e-4. Losses over non-trivial states only if that is sound; otherwise all.
6. **Resume**: a checkpoint holds the policy, optimiser, update count, generators and config, so training continues over sessions. `--critic PATH` loads a critic pretrained offline (429, later): define the format with `save_checkpoint` and a function that takes (features, returns).
7. **Arms**: every other room visit is played by the teacher alone (`arm` "teacher" or "learner", as the sword trial's arms, kept over retries and logged with each episode), so every session measures itself under the same builds. Only learner rooms are trained on. Evaluation freezes the policy and keeps the arms.
8. **Runs**: through `scripts/train_residual.py` with the runner's normal options (pauses, STOP file, clips, rescue, House visits unchanged). A failure to update or a non-finite loss must leave the teacher playing on and be logged, not end the session.
9. **Log** per decision: option, probability, value, mask size, threat flag (`decisions.jsonl` or the existing step log), and per update the usual PPO metrics plus the share of overrides by option.
## Scope
May edit: `agent/learn/` (new `residual.py`; the old classes stay), new `scripts/train_residual.py`, `scripts/run_agent.py` only for the hooks needed, tests. The teacher's behaviour must not change: with option 0 forced, actions and env flags equal `policy_episode`'s exactly (test it). Not the mod, the heuristics, the env's default reward, `collab/STATUS.md`.
## Acceptance criteria
- Tests: the identity with option 0; masks; prior probabilities at the start; held walk and semi-Markov returns against hand-computed numbers; the reward bound; resume gives the same next update as an unbroken run; a fake env with a known better option is learned within a bounded number of updates; features hold nothing from `info` or off-screen cues; arms alternate and survive a retry.
- Time of one decision (features, network, mask) over the teacher's own: measured, under 3 ms on CPU.
- `tests/test_*learn*`, `test_ppo*`, `test_run_agent*` and the new file pass; pyflakes clean.
## Report

Implemented on `fix/428-residual-ppo`. `agent/learn/residual.py` builds the visible-state history, teacher proposal, masked options and actor/critic. `residual_ppo.py` collects semi-Markov returns, updates across rooms and saves the pending rollout, optimiser, configuration and both generators. It also exports `fit_critic` and `load_critic` for 429. `residual_live.py` handles room arms, reward, held walks and the teacher fallback. `scripts/train_residual.py` accepts `--resume`, `--critic` and frozen `--evaluate`, and uses the regular macro runner for saves, pauses, clips, rescue and House visits. Step records go to `decisions.jsonl`. Training metrics and fallback errors go to `train.jsonl`.

- The learner uses a second HistoryEncoder. The existing encoder strips off-screen attack cues but retains off-screen unit rows, including facing and position. The learner filters those rows before encoding and keeps map alignment separate from the teacher. Forcing option 0 preserves the teacher's actions and env flags in the regression test.
- The ledger has current enemy HP but no enemy maximum. Reward therefore uses visible HP-bar fractions with ledger phase and death confirmation, ignoring armour. Units without a sampled HP bar receive no damage credit. Two 17,000 HP Hades bars pay 4 reward in the test. The 9.75 room cap also covers arbitrarily many summons.
- GAE uses gamma and lambda per decision across a held walk. Forced decisions train the critic and carry rewards back to earlier choices. A step-limit boundary ends the trace because rescue takes control. Optimisation waits for a clear or death once the learner has collected 2,048 decisions. Watchdog-contaminated episodes are excluded from updates.
- The arbitration can reduce coverage when geometry is unaligned, a dash-range boon is present, or a walk cannot be certified for three decisions. Walks are rechecked before continuation. Duplicate weapon options are masked when the teacher already selected the same button.

Verification used the locked Python wrapper, stdin closed, with `OMP_NUM_THREADS=1` for pytest. All checks were offline.

- `-m pytest -q -p no:cacheprovider tests/test_learn_bc.py tests/test_learn_cli.py tests/test_learn_network.py tests/test_learn_ppo.py tests/test_residual_ppo.py` passed all 48 tests. This includes the fake combat objective, exact next-update resume, frozen evaluation through the fake macro, and update failure recovery. Earlier runs found two fixture errors, both corrected before the final pass.
- `-m pytest -q -p no:cacheprovider tests/test_boon_reroll.py tests/test_courtyard_loop.py tests/test_free_aim.py tests/test_interruption_pause.py tests/test_macro_stall_guards.py tests/test_stall_recovery.py tests/test_step_limit_rescue.py tests/test_styx_route.py tests/test_sword_combo.py` passed all 480 tests.
- `-m pyflakes scripts agent` and `git diff --check` passed.
- `runtime/analysis/428/decision_time.py` measured 332 recorded decisions from live149 and live152 on one CPU thread. It timed the visible features, masks, network and sampling after the teacher's decision, with four synthetic shot rows added to exercise that path. Wall time was 0.692 ms mean, 0.454 ms median, 1.865 ms p95 and 2.512 ms maximum. The maximum measured CPU time was 2.506 ms.

The live training and held-out improvement over the teacher remain to be measured. No game, mod or save changes were made during implementation.

## Revision 2 (lead, after the reviews of 31a73897 by Codex and Claude, both "merge after fixes")
The reviews' scripts are in `runtime/analysis/428/review-codex/` and `review-claude/`. Where this section differs from the design above, it holds.

**A. Fewer choices, only where they matter.** 19 rare alternatives would have taught it only to follow (Claude's bandit). New `OPTIONS`: 0 teacher; 1 dash away from the threat; 2 and 3 dash across it, left and right; 4 walk away from it, held for 3 decisions; 5 hold the attack back (the teacher's movement and aim, no button), only where the teacher proposes ATTACK. Choices exist only under threat and never during a teacher's reflex, its own dash, Call, cast or special, or the flags of point 2; everywhere else the decision is forced (probability 1, mask of one). The threat is the nearest visible wind-up, shot or active beam within 700 units (a beam counts where its drawn line is, not its source); with only a recent hit and nothing visible there is no choice. Directions snap to the eight headings; of those within 45 degrees of the wanted one take the clearest that passes the landing and lava checks.
**B. Exploration that does not die.** Prior under threat: teacher 0.95, the rest spread over what is available. The network's correction to the logits of the alternatives is bounded to [-1.5, 6] with a smooth function that is 0 at 0. Learning rate 5e-4, the KL limit decides.
**C. KL limit.** Measured after each step over the choice states of the rollout; above 1.5 times the target the last step is undone and the update ends. Log the final value.
**D. The teacher's state follows what was sent.** `agent/policy/heuristic.py` may be edited for this, in `note_applied_button` and what it needs: its own dash not sent restores `_dash_wait` and `_dash_at`; a dash it did not propose starts them; its swing not sent undoes the swing's timers and chain. Nothing changes where the sent button is the proposed one: the heuristics' tests stay as they are. Tests with the real teacher, on the decision after each override.
**E. What was sent is what counts.** History and the recharge take the applied action. If the applied button is not the chosen one, the transition carries its reward but is left out of the policy loss. A movement changed by navigation: the same, if the option was a dash or a walk.
**F. Visible anchors.** Align the room map for features and masks only by doors and breakables that have been in the picture on this visit (remember them). Unaligned: no dash or walk, clearances 0.
**G. Step limit.** Bootstrap from the critic's value of the last state, less 3 for the handover.
**H. Nothing in learning may end a session.** Any `Exception` in features, choice, reward or update: fall back to the teacher for the rest of the session, logged once; such rooms have arm "fallback" and count for neither side.
**I. Save after every update** and in a `finally`. On a broken clip keep the last checkpoint from before it.
**J. Keep the data.** Each learner room's transitions (features, mask, threat, option, log-probability, value, reward, steps, sent or not) go to `rollouts/room_NNNN.npz` in the run's folder, so later training can use all sessions.
**K. Arms.** Drawn at random from the session's seed in blocks: training 3 learner rooms to 1 teacher room, `--evaluate` 1 to 1, boss and mini-boss rooms in blocks of their own by region. The episode row says the arm and whether a rescue finished the room. Retries keep the arm.
**L. Critic.** `runtime/analysis/429/extract.py` calls `Features.encode(view, teacher, proposal)` and `RoomReward`; keep these usable, or say what changed.

Acceptance, besides the above: a bandit like Claude's `toy2.py` (30% threat states, 5 alternatives, one of them 0.5 better there, the rest worse, noise 1, 1,500 choice states an update) raises the good option's probability at least fivefold within 22 updates on each of three seeds; with no better option the share of overrides does not rise. Tests for each finding. Everything else from the criteria above.

## Revision 2 report

- A and F. Reduced the action space to six choices. Corrections require a nearby drawn wind-up, a gated shot or the visible part of an active beam. They preserve the teacher's protected actions and reflexes. Dash and walk headings are chosen from the checked headings within 45 degrees. The room map aligns only on anchors seen in the current visit, including those remembered across retries.
- B and C. The learning rate is 5e-4. The teacher logit is anchored, alternative corrections have a smooth bound from -1.5 to 6, and the initial teacher probability is 0.95 at a choice state. PPO measures exact KL over the rollout's choice states after each minibatch and undoes both weights and Adam state if it exceeds 0.015.
- D and E. An unsent teacher dash gives back its charge, an applied override dash spends it, and a withheld attack clears its pending chain and firing state. Applied actions feed the history and the dash guard. Replaced buttons and rerouted residual movement keep their reward in the critic trace and receive no actor credit.
- G and H. A step limit bootstraps from the last frame's critic value less 3. The forward pass uses the last teacher proposal so it can score the new frame without advancing the teacher. Feature, choice, reward and update exceptions trigger a logged fallback for the rest of the session.
- I and J. Saved a checkpoint after every update and finalised checkpoints in the CLI cleanup. A broken clip invalidates checkpoints that follow it. Learner decisions and their delivery flags are archived as per-episode NPZ files, including separate segments of a paused episode. Interrupted data is marked unusable for PPO.
- K. Seeded training blocks draw three learner rooms and one teacher room. Frozen evaluation draws one each. Bosses and mini-bosses share a separate block sequence per region. Retries keep the original arm. The episode records distinguish a rescue attempt from a rescue clear.
- L. The extractor can still call `Features.encode(view, teacher, proposal)` and `RoomReward`. Features now contain 585 floats, including three for threat bearing and distance. Regenerate 429 arrays and use residual checkpoint format 2.

### Bandit

`runtime/analysis/428/revision2_bandit.py SEED GAIN` used 30% threat states, 1,500 choice states per update, unit reward noise and 22 updates. The initial probability of the good choice was 1%, and total overrides started at 5%. The positive condition used +0.5 for the good choice and -0.5 for the other overrides. Every action had the same true reward in the control.

| Seed | Good option at update 22 | Equal-reward overrides at update 22 |
| --- | ---: | ---: |
| 0 | 72.13% | 1.81% |
| 1 | 55.01% | 2.20% |
| 2 | 77.37% | 4.06% |

The bounded logits and KL checks alone let equal-reward overrides reach 13.75% on seed 0. One pooled standard error of conservatism still let seed 2 reach 7.43%. The final trainer subtracts 1.28 estimated standard errors from the normalised advantages of overrides using observed option and teacher counts. This is an additional actor-loss choice relative to the brief. The bandit demonstrates behaviour on these synthetic seeds, with live improvement still unmeasured.

### Verification

All Python ran through the shared lock with stdin closed. Pytest used `OMP_NUM_THREADS=1`, `-m pytest -q -p no:cacheprovider` and named files.

- 73 passed across the four learning suites, the residual suite and Rail. 480 passed in the runner regression batch. A final focused run after the input-loss archiving change passed 151 tests across the learning CLI, step-limit rescue, interruption and residual suites. Pyflakes and `git diff --check` passed.
- The heuristic feedback batches produced 968 passed, 10 skipped and one xfailed with two failures, then 721 passed and two skipped with three failures, then 367 passed. Re-running all five failures with the parent heuristic from `f266395f` reproduced the same failures. They are two `test_puddles.py` cases whose fake floor lacks `lava_ids`, and three existing navigation assertions in `test_bc03_combat_approach.py`. The first broad batch took 32.68 s wall time, exceeding the intended per-command budget. Its processor time was not captured. Later batches were split.
- `runtime/analysis/428/decision_time.py` measured 332 decisions on archived observations with four synthetic shot rows added. Added wall time was 0.549 ms mean, 0.346 ms median, 1.750 ms p95 and 2.800 ms maximum. Maximum CPU time was 2.710 ms.

Live play and held-out improvement over the teacher still need to be measured. No game, saves or mod were used for validation.

## Revision 3 (lead, after the second reviews of d8edcd01 by Codex and Claude, both "merge after fixes")
Scripts: `runtime/analysis/428/review2-codex/`, `review2-claude/`. Measured since, on the teacher's play of live150 to live161 (`runtime/analysis/429/`): some 2,700 choice states a session (7% of decisions); standard deviation of the advantage there 0.43 with the pretrained critic (lambda 0.95). With 3 in 4 rooms and the teacher kept at 0.95 that is 20 tries an option and session, at 0.6 some 160: two standard errors of 0.07 after one session, 0.034 after four. So exploration goes up, the data of whole sessions is pooled, and nothing is learnt inside a session at first.

**M. `--collect`.** The policy is frozen at the prior with `--keep` (default 0.6 in this mode) for the teacher, the rest spread over the available options; no updates; rollouts saved; the critic still gives values. The mode, `keep` and the checkpoint used are in the run's config. `--evaluate` takes the most probable option instead of sampling. Online updates stay possible, but are triggered by choice states (`rollout_steps` becomes `rollout_choices`, default 1,500), and the prior's `keep` belongs to the config and the checkpoint.
**N. Visibility.** `Features` has its own `CueView`: applied to the whole `raw` with the elapsed time, then the rows off the picture go, and the threat is taken from that (Claude 1). Lava and every other trap or breakable row used for the learner's geometry only if in the picture now or seen before on this visit (Codex 2); the guard at input time stays as it is.
**O. The teacher alone plays exactly as before 428.** The new rollbacks in `note_applied_button` apply only when the caller says that a learner replaced the button; for the navigator's substitutions the old code path holds to the letter (Codex 3, Claude 5). Test against a copy of the old behaviour: same actions, flags and timers over a sequence with such substitutions.
**P. No choice** during any Unstick escape actually sent, the last pulse included (Codex 4), nor while a cast holds him (walks and dashes).
**Q. Nothing ends a session.** Decision logging behind the same boundary, buffered, written between rooms (Codex 1). A room's rollout is saved before the clip check; a missing or broken clip is logged and the session goes on (Claude 4; residual sessions then run with `require_clips` off, and the checkpoint rule for broken clips falls away). On a fallback the transitions so far are saved, marked unusable for PPO (Codex 5). Atomic writes. A STOP or an interruption in mid-room saves what there is, with its outcome.
**R. The data for an off-policy fit.** One `.npz` a room, compressed, teacher rooms too (arm "teacher", every decision forced): per decision (not per transition) the features (float16), mask, threat, headings of the options, option, whether it continues a hold, log-probability, value, proposed and applied action, reward, `sent`; per room: outcome, whether a rescue followed, room name, depth, region, visit, retry, arm, hero's HP and maximum at the start and end, final features for a bootstrap, and a version of the schema and of the features, gamma, `keep`, checkpoint and update number. A loader `load_rollouts(paths)` that gives transitions back.
**S. Small things.** `B_Wrapping01` counts as a mini-boss room. `--seed` is required for collecting and training.

Acceptance: a test for each point; the earlier tests adapted where a default changed; `--collect` through the fake macro end to end, then the loader on its files; the two reviewers' probes no longer fail. The share of choice states on a stretch of live158 reported again.

## Revision 3 report

- M. `--collect` samples only the frozen prior and logs critic values. The default collection keep is 0.6. `--evaluate` uses argmax. Online PPO uses 1,500 delivered choice transitions, with a held walk counting once. The prior is part of the checkpoint configuration. Existing format 2 checkpoints still load, with the old step threshold replaced by the new default.
- N. The learner runs CueView over the full observation before filtering off-screen rows and extracting threats. Geometry uses remembered drawn doors, traps, breakables and lava tiles. Magma footprints enter the learner's memory only when their landing is drawn. The input-time guard still uses the existing runner path.
- O and P. The learner override flag is explicit. Navigator-only button substitutions use the pre-428 feedback, and Unstick escape pulses, including the last pulse, forbid learner corrections. A cast root masks all four movement options.
- Q. Decision journals and room archives are written atomically between combat episodes. The archive precedes clip diagnostics. A broken clip is logged and does not withdraw data or weights. STOP and interruptions preserve completed decisions. A learner error preserves the preceding decisions, marks the room unusable for PPO and falls back to the teacher.
- R. Each visit has a compressed NPZ, including teacher visits and multiple retry segments. The archive contains float16 features, masks, option headings, proposed, selected and applied actions, probabilities, values, per-decision rewards and the room outcome and provenance. A held walk's continuation records reference its original sampled probability. The loader in `agent.learn.residual_data` reconstructs discounted transitions and can restrict loading to usable rooms. Archive schema 1 records feature version 3. The input width is still 585.
- S. `B_Wrapping01` uses the Asphodel boss block. Collection and training require an explicit seed.

### Verification

All Python commands used the shared lock wrapper with closed stdin. Pytest ran with `OMP_NUM_THREADS=1`, `-m pytest -q -p no:cacheprovider --tb=short`, and named files.

- `tests/test_learn_bc.py tests/test_learn_cli.py tests/test_learn_network.py tests/test_learn_ppo.py tests/test_residual_ppo.py tests/test_unstick.py` passed all 74 tests, including the fake collection session and archive loader, journal failure, broken clips and mid-room STOP. Earlier targeted runs exposed test assumptions about the old step threshold, trace format, STOP propagation and off-screen velocity. The final batch passed after updating those expectations and handling STOP in the residual CLI.
- The named runner batch covering boon rerolls, courtyard, free aim, interruption, stall guards and recovery, step-limit rescue, Styx routing and sword combos passed all 480 tests. The five previously failing puddle and Asphodel tests passed on the integrated branch.
- `runtime/analysis/428/revision3_probes.py` reproduced the Codex probe inputs with the new assertions. `runtime/analysis/428/revision3_teacher.py` compared the actual pre-428 teacher against this branch and matched 24 decisions, flags and timers over 13 navigator substitutions. The Claude `leak.py` probe showed the wind-up starting at age 0 on first sight and the off-screen launch remaining absent.
- `runtime/analysis/428/review2-claude/shares2.py runtime/logs/live158.jsonl` found 351 choice states in 7,979 sampled decisions (4.40%). Two choice states occurred during a cast root, where only withholding an attack was available. This sample used the reviewer’s bounded windows rather than a complete session.
- `runtime/analysis/428/decision_time.py` measured 332 archived decisions. The additional wall time was 0.535 ms mean, 1.731 ms p95 and 2.480 ms maximum. `-m pyflakes scripts agent` and `git diff --check` passed.

Live collection, pooling across sessions and a subsequent off-policy fit remain unverified.

## Third reviews of 9259cd69 and the lead's fixes (2 January 2027)
Claude: "merge". Codex: "merge after fixes". Scripts: `runtime/analysis/428/review3-codex/`, `review3-claude/`. All taken by the lead, with tests, not reviewed again:

1. **Before the first picture of a visit nothing counts as seen** (Codex 1). The learner's features, threat and mask use no world row until the bridge has sent a picture; a pose already running then starts at age 0 when it first shows. The teacher's path is unchanged.
2. **The archive is written before a rescue and completed after it** (Codex 2, Claude 2): `episode_end` scores and saves the learner's part, `rescue_end` adds `rescue_outcome`, `rescue_hp_end` and `rescue_max_hp_end`. The HP is read from the live message; the earlier code read the HP of before the rescue. An online update waits until the rescue is over.
3. **The step limit's bootstrap is stored for the teacher's rooms too** (Codex 3, Claude 1).
4. **The best option under `--evaluate` is logged with probability 1**, and the loader's sequences carry `arm` and `mode` (Codex 4).
5. **Checkpoints hold the feature version**, so a critic fitted on other features is refused (Claude 3). Feature version 4, archive schema 2. `load_rollouts` leaves out unusable rooms unless asked.
6. The age of a magma pool whose landing was not seen is no longer used (Codex's probe): it may last its full time from first sight.
