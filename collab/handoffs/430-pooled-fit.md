# 430: learning the corrections from pooled sessions
Status: DONE (merged 2 January 2027; the first fit waits for the fourth collecting session)
Owner: Codex (implementation), Claude (lead)
## Goal
From the rooms that 428's `--collect` sessions save, a policy that overrides the hand-written teacher only where that helps, with an honest estimate of how much on rooms it was not fitted on. It then plays in `train_residual.py --resume ... --evaluate` against the teacher, and later sessions collect under it.
## Context
- `collab/handoffs/428-residual-ppo.md` (Revision 3), `agent/learn/residual*.py`, `runtime/analysis/429/{extract,fit,power}.py`.
- A session gives some 2,700 choice states, 160 tries an option at `keep` 0.6. The advantage there has a standard deviation of about 0.43 (10 = the whole health bar), so 2 standard errors are 0.07 after one session and 0.034 after four. 585 features are far too many for that: the danger is a policy fitted to noise.
- The options were drawn at random with known probabilities, the masks are stored. So effects can be estimated without bias; no model of the teacher is needed.
## Design (the lead's; object with evidence)
1. `agent/learn/pooled.py` and `scripts/fit_residual.py ROLLOUTS... --critic PATH --out PATH --seed N`. All files of one escape attempt are one group (attempts end at a death or a won run; from visit, depth and run folder); groups are the unit for folds and for the bootstrap, as rooms of an attempt share a build.
2. Advantages: semi-Markov GAE with the critic, refitted on all rooms (teacher's and learner's) outside the fold; the lambda that gives the least error of the estimated effects on simulated data, between 0.9 and 0.98.
3. Effects: for each option against the teacher at the choice states where it was available, by region, by kind of threat and overall: the inverse-probability weighted difference with its group-bootstrap interval. Printed as a table in any case, also in HP (10 = the hero's maximum).
4. Policy: the effect of each option as a function of a few dozen chosen features (distance and bearing of the threat, its kind and age, the teacher's button, heading clearances, HP, number and nearness of enemies, region), strongly regularised towards the option's mean effect and that towards 0; the penalty chosen by cross-fitting. Overrides where the lower bound (one standard error, to be set) is above 0. It is delivered as an ordinary residual checkpoint (the network distilled from it, agreement reported), or as a small scorer beside the network if that is simpler and as fast.
5. Judgement: cross-fitted doubly robust value of the fitted policy against "always the teacher", a choice state and a room, with the group bootstrap. If its interval holds 0, the script says so and keeps the prior: more data first.
6. For the next collection: a behaviour policy that keeps exploring where the effect is uncertain (at least 0.1 in all at every choice state, at most 0.5) and follows the estimate where it is clear. Rows collected under different behaviour policies pool through their own probabilities.
## Scope
New files above and `tests/test_pooled.py`; small additions to `agent/learn/residual*.py` if needed, compatible with the saved files. Not the heuristics, the mod, the runner, `collab/STATUS.md`. 428 is still in its last review; changes there are merged later.
## Acceptance criteria
- A simulator that writes files in 428's format from the real feature rows of `runtime/analysis/429/d*.npz` (choice states with their masks; rebuild the rows if the features differ now) with planted effects: none at all; one option +0.1 everywhere; an effect of +0.3 near and -0.3 far. With 1, 4 and 8 sessions and 5 seeds each: how often the right options are found, false overrides with no effect (at most 1 run in 10), coverage of the 95% intervals, the value gained against the best possible. Long sweeps wait for a break between games (the lead runs them; write the script so that it takes at most about a minute with 4 processes).
- Tests for the weights, the groups, held walks, rows not sent (kept: intention to treat), fallbacks left out.
- pyflakes clean, earlier residual tests pass.
## Report

Implemented in `agent/learn/pooled.py`, `agent/learn/residual_score.py`, `scripts/fit_residual.py` and `tests/test_pooled.py`, with residual checkpoint and live decision hooks. Integrated 428's `e04bcf9d`. The fitter requires schema 2, feature version 4 rollouts and an independently pretrained feature version 4 critic. The checkpoint carries the exact scorer for `train_residual.py --resume ... --evaluate` or `--collect`. The latter samples with 10–50% total override probability and logs the actual chosen probability. Frozen checkpoints do not support PPO updates.

- Attempt groups come from the run folder, visit order, death or a run-depth reset. Fallback and unusable visits are omitted, including watchdog and interruption traces. Unsent decisions remain in their assigned arms. Continued walks contribute reward and elapsed discount to their original draws. Greedy and teacher rooms can train the critic but cannot identify effects. The fitted policy uses only saved feature vectors. Region is available for reporting from visit metadata. Threat strata use the saved visible shot, beam and remaining cue proxies, since the vector does not label which cue supplied the nearest-threat bearing.
- A rescue death closes the attempt and incurs the normal death cost at the step-limit boundary. Other final step limits retain the 428 penalty and use the held-fold critic prediction on the saved final features when available. Rescue actions and detailed rescue rewards stay out. Earlier retry segments lack their own final features and end at handoff. The supplied critic is frozen and a small ridge correction is refitted on both room arms outside each outer or inner fold. Lambda .95 is provisional until calibration.
- Effect tables use inverse-probability contrasts. Value is the doubly robust single-choice gain with future play under the logged behaviour, summed over the observed choice states per learner room for the room estimate. Survival and repeated deployment need a live teacher comparison. Percentile intervals resample attempt contributions to the cross-fitted estimates. At least five contributing attempts and positive lower bounds per choice and per room are required to save a checkpoint. The intervals condition on cross-fitted predictions and their coverage needs empirical calibration. Inference is for archived usable visits and can be affected by action-dependent visit exclusion. Reward is also shown as percentage points of maximum HP equivalent, since ten reward units equal one maximum health bar in the damage term.

### Simulation

The simulator and source refresher live in `runtime/analysis/430/`. It uses real masks and choice contexts with synthetic rewards and assignment. The following single-seed tests used 429's original feature version 3 rows, before the 428 merge. The four-session cases each had 12 attempts and 8,082 choices. The deployed-gain column measures the gated cross-fitted decisions, in reward units per choice.

| Plant | Sessions | Released | Beneficial choices taken / available | Overrides with no gain | Deployed gain / oracle | Overall effect intervals covering truth |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| +0.1 everywhere | 1 | No, 3 attempts | 0 / 1,344 | 0 | 0 / .0735 | No intervals |
| Zero | 4 | No | 0 / 0 | 0 | 0 / 0 | 5 / 5 |
| +0.1 everywhere | 4 | Yes | 3,217 / 5,574 | 652 | .0398 / .0690 | 5 / 5 |
| +0.3 near, −0.3 far | 4 | Yes | 3,751 / 3,896 | 576 | .1392 / .1446 | 5 / 5 |

The first case round-tripped 1,828 choices through the then-current archive format. These results do not establish a false release rate or interval coverage. The simulator now requires refreshed feature version 4 data.

Between games, refresh the twelve historical sessions into `runtime/analysis/430/features/`, then run the sweep. The sweep calibrates lambda on separate synthetic draws and uses five new seeds per scenario and session count. It reports coverage, false releases, recovery and oracle gains. Sweep runtime and calibration remain unverified.

```sh
cd "$HOME/projects/hades-430"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
analysis="$HOME/projects/hades-agent/runtime/analysis"
for session in $(seq 150 161); do
  bash "$analysis/353/run" hades-430 "$analysis/430/refresh_source.py" "$session" </dev/null || break
done
bash "$analysis/353/run" hades-430 "$analysis/430/simulate.py" --workers 4 </dev/null
```

Use the sweep's selected lambda with the fitter's `--gae-lambda`. The older 429 critic also needs refitting with the current encoder and a source independent of the live fit.

After the merge, `refresh_source.py 150 --seconds 7` extracted 3,542 decisions from 13 complete historical fights, with 195 choice states. `simulate.py --smoke --day-data runtime/analysis/430/features-smoke --write runtime/analysis/430/smoke-v4` round-tripped 121 randomised choices in one attempt as schema 2. The positive case did not release a checkpoint, with no interval at that attempt count.

### Verification

- Locked `-m pytest -q -p no:cacheprovider tests/test_pooled.py tests/test_residual_ppo.py tests/test_step_limit_rescue.py` passed all 85 tests. The tests cover mixed-propensity estimates, grouping, unsent inputs, held walks, rescue deaths, version rejection, a positive release and exact checkpoint choices.
- The pre-merge CLI smoke on the old archive format printed the contrast table and withheld the checkpoint. The final tests exercised current-format archive and checkpoint loading. Live play and the calibration sweep were deferred during the live session.
- Locked `-m pyflakes scripts agent tests/test_pooled.py runtime/analysis/430/simulate.py runtime/analysis/430/refresh_source.py` and `git diff --check` passed. The first lint pass identified one unused simulator import, which was removed before the final check.

## Revision 2

The first review found 30 false candidates in 177 null fits with five attempts and 10 in 82 with twelve. The new screen uses one learner-room outcome. It requires a positive lower endpoint of a 95% Student interval across at least eight contributing attempts, a positive point estimate using lambda 1 and a scheduled look at 4, 8 or 12 session folders. The lambda 1 target uses observed discounted rewards with the archived continuation at censoring and a frozen pre-action baseline. The configured lambda uses refitted continuation values where final observations exist. The tests use a fixed five split seeds. Changing the CLI seed does not change the fit or its decision.

Each outer training set builds the same refit-and-fold-majority rule used by the saved candidate. The held scores average the resulting single-choice gains over five partitions. The saved scorer overrides only when the all-data refit agrees with its strict fold majority and the option has support in every member. Logs show the action shares of the refit, majority and candidate. The outer estimates concern this training procedure, whose training sets are smaller than the final candidate's. Only the live randomised teacher comparison can establish improvement. The checkpoint records the inputs, critic, seed, lambda, contributing attempts, scheduled look and compact-layout version. Older pooled checkpoints lack that layout version and must be refitted.

The treatment contrasts now weight choice contexts by `p_teacher * p_option / (p_teacher + p_option)` and normalise by total overlap weight. That targets contexts with stronger joint assignment support. Room value still uses the logged assignment probabilities without overlap weights. The effect ridge uses a fixed slope penalty of 96 to avoid an additional tuning loop inside each repeated candidate fit. The intercept penalty scales with sample size and the dash intercepts shrink towards a shared effect which itself receives zero-centred shrinkage.

Schema 3 stores the full behaviour distribution. Schema 2 prior collections remain readable through the mask and keep. Historical schema 2 PPO archives cannot reconstruct the unseen options' probabilities and are rejected for pooling. Fitted collection gives each available override at least 5% probability with total override probability at most 50%. Live compact features use the same float16 round-trip as the saved features. Fitted collection logs its mode without a fixed teacher keep.

The loader reports originally unusable visits by assigned arm and last option at the first labelled interruption. It retains the prefix before the flagged watchdog step and uses the visible state before that step, with the step-limit penalty. Pause and STOP use no penalty. Learner faults stay excluded. Every retry segment carries its own saved terminal value, including the critic's training returns. Schema 2 tails without their own terminal features retain their archived values. Rescue deaths still close the attempt and incur the death cost. Deaths recorded in completed episode logs can reveal an attempt boundary between archives. Depth resets remain the fallback for other boundaries, with a warning for late starting depth. Older archives without marks for an interruption or watchdog cannot reliably locate that prefix and remain excluded unless their outcome identifies the cutoff.

### Revision 2 report

The schema 3 smoke round-tripped 195 choices from one refreshed historical attempt and correctly withheld a candidate. One eight-attempt null smoke resampled that source with independent synthetic attempt effects, delayed effects and a misspecified critic. It had 1,268 choices and did not pass the room screen. The estimated learner-room gain was +0.360, with 95% interval [−0.003, +0.722]. All five overall contrast intervals covered their planted sample targets. The realised held room gain was outside its interval on this draw. These smokes establish neither coverage nor the false-candidate rate.

The command above now calibrates lambda on separate draws, then tests 100 population-null runs and ten runs of each planted case at 8, 12 and 30 attempts. The population-null cases have zero mean option effect across attempts and allow random attempt-by-option deviations. The fitter deliberately uses a misspecified frozen critic in the simulator, including the runs used for calibration. Full sweep duration and the 10% false-candidate target remain unverified. Keep the existing lambda 1 direction check until calibration and the larger sweep can compare candidate rates. The intervals condition on the fitted scores and do not adjust for the three scheduled looks.

Verification used the shared lock with single-threaded numerical libraries and closed stdin. The focused command `-m pytest -q -p no:cacheprovider tests/test_pooled.py tests/test_residual_ppo.py tests/test_step_limit_rescue.py` passed all 92 tests, including a scheduled four-session CLI candidate with provenance, schema 2 reconstruction, and a simulated watchdog cutoff through the live archive writer. The three warnings exercise late-start attempt diagnostics. The first passes exposed test fixtures that still returned three decision fields and an assertion that was tighter than float32 precision. Both were corrected. `-m pyflakes agent scripts tests/test_pooled.py tests/test_residual_ppo.py runtime/analysis/430/simulate.py` and `git diff --check` passed.

## Revision 3

Begun by Codex, finished by Claude after Codex ran out of usage. It follows the lead's decisions in `runtime/analysis/430/revision3_brief.md` and replaces what revision 2 says on the same points.

1. **Faults (intention to treat).** Every draw of a visit keeps its rewards to the visit's end. After a recovery by the watchdog the teacher plays the rest of the visit. Those steps are archived with their features, marked `environment`, with no draw. After a fault of the learner the teacher also plays on, but nothing can be said of the state: these steps carry only rewards, the critic neither learns from nor judges them, and the draw before them gets what was really earned, whatever lambda is. If the critic fails after an option was drawn, the draw stays. A lost input or a stalled step is charged like a step limit (`fault`). Only a pause, a lost session or STOP cuts a visit without a charge. A visit with a draw but no row is listed with arm, option and reason.
2. **Schema 2.** Its visits with a watchdog recovery hold every row, so they are kept whole. An unmarked pause in mid-fight is valued at the next segment's first state. After a fault of the learner the schema recorded nothing more. Such a learner visit is kept up to the fault and its rest is set against overriding: -20 (a whole bar lost and a death) if the last draw was an override, +11.75 (the full damage budget and the clear) if it was the teacher. Spent Death Defiances could be worse than -20, so this is a harsh assumption, not a strict bound. A teacher visit with such a fault is left out, as no draw is at stake. The fitter prints the rates by arm.
3. **Pauses.** `begin()` closes an open segment with `pause` before anything is reset. The end of the episode then gets its own reason.
4. **Evaluation.** `--seed` is required. Each visit draws its arm independently with probability 1/2. The archive holds the seed, the probability, the assigned arm and the critic's value of the first state, taken before any draw. Shared seeds are refused, both by the fitter and by the comparison.
5. **`scripts/compare_arms.py RUNS... --sessions N`**, written before any such session. All visits count by assigned arm. The endpoint is the visit's observed discounted return with a rescue's death charged, adjusted for the first state's value, the starting share of HP and the region, with errors clustered by attempt (at least 8). The first call writes `comparison_<checkpoint>.json` beside the run folders. Another N, more sessions than N, or leaving out a session already shown is refused, and there is no verdict before N. It checks each arm against the seed and counts visits without an archive by arm. Deaths and net HP lost are secondary. The output says that the claim is per room only.
6. **Three looks.** The room interval is now 98% at each look, with overrides in at least 8 attempts. Codex's draft had 99.8%, backed by a simulation with a symmetric null that did not reproduce the reviews' finding. `runtime/analysis/430/revision3/looks.py` uses the second review's generator (skewed by inverse probabilities, one death in 30 rooms, attempts of 5 to 25 rooms, nested looks), with 4,000 runs a case:

   | Share of overrides | 95%: any of three looks | 98% | 99.8% |
   | --- | ---: | ---: | ---: |
   | 2% | .064 to .106 | .017 to .032 | .000 to .001 |
   | 5% | .090 to .146 | .027 to .064 | .000 to .005 |
   | 30% | .063 to .091 | .017 to .036 | .001 to .004 |
   | 90% | .043 to .068 | .013 to .024 | .001 to .002 |

   The ranges cover lambda .95 and 1 and looks at 8, 16, 24 or 8, 12, 30 attempts. With a true gain of .1 an override, a rule that overrides at 30% of the choices passes in 23 to 41% of runs at 98%, and in 5 to 16% at 99.8%. This tests the interval with a fixed rule, not the whole fit.
7. **Looks are counted** by session folders with randomised learner choices. Each completed fit goes to `pooled_fits.jsonl` beside the output. A second fit at the same look with other settings is refused and logged, unless it has `--exploratory`, which never saves a candidate.
8. **Lambda** is fixed at .95. The lambda 1 check stays. `simulate.py` has a planted effect 5 to 20 inputs later (`delayed`) and `--rare-deaths`. Its calibration is printed for information only.
9. **Loading** refuses non-finite coefficients and covariances. The fitter prints the share of choices where the saved scorer differs from the held-out vote.
10. **Visible ground (feature version 5).** A reach, walk or dash that ends outside the picture is not clear, and before the first picture nothing is. While the bridge sends no picture, the encoder's narrower box of what surely shows is used. Rollouts and critics of version 4 can be read for fitting. A checkpoint that plays must be version 5, and a pooled one names the versions it was fitted on in `source_features`.

### Revision 3 report

From Codex: the watchdog change, the pause in `begin()`, the independent assignment, the fit log, the non-finite check, the held-out disagreement, the picture checks, the first draft of the comparison and the simulator's new options. From Claude: the rewards after a learner fault, the treatment of schema 2 (Codex left these visits out and blocked every release while one was in the pool), the charge for lost inputs, the value of the first state, the fixed list of sessions and the check of arms against the seed, the level for the looks, the use of the narrower box without a picture, and most of the new tests.

Verification, through the lock: `tests/test_pooled.py` and `tests/test_residual_ppo.py` 74 passed, `tests/test_step_limit_rescue.py` 35 passed, `tests/test_learn_cli.py` 14 passed (two of its assertions described revision 2 and were updated). pyflakes on `scripts agent`, the two test files, `simulate.py` and `looks.py` clean. Simulator smokes ran for all four scenarios. Not run: the full test suite, the sweep, a live session, and any live163 or live164 archive, so the schema 2 reading is tested only on synthetic files.

The lead's sweep (390 fits of one look each, all with rare deaths):

```sh
cd "$HOME/projects/hades-430"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
analysis="$HOME/projects/hades-agent/runtime/analysis"
bash "$analysis/353/run" hades-430 "$analysis/430/simulate.py" --workers 4 --rare-deaths </dev/null
```

Single fits took 1.5 to 1.9 s of processor time at 8 attempts, 2.3 s at 12 and 5.2 s at 30, so about 20 minutes of processor time, or 5 to 6 minutes with four free cores. It will take longer beside a game.

## Revision 4

Fixes for the third review's findings (`runtime/analysis/430/review3-claude/`), by Claude. They replace what revision 3 says on the same points.

1. **Schema 2 faults.** The last draw is now the last row with more than one option, not the last row, which is often a forced step of the teacher. Every draw of the visit shares the unrecorded rest, so a pool with such visits is fitted twice, with -20 and with +11.75 in all of them, and a candidate must pass both times. The fitter prints both and reports the less favourable fit. Two limits: the two fits do not cover every mix of values when there are several such visits, and spent Death Defiances could be worse than -20. A visit in which nothing was drawn is left out.
2. **Evidence.** The screen asks for 8 attempts in which the held-out override was also the action played. `looks.py` now has a fitted gain that is wrong by a fixed amount (0 to .6), at the 98% level and with 4,000 runs a case. Chance that a null rule passes any of three looks, over all wrong gains and both sets of looks:

   | Overrides an attempt | Old rule (voted for) | New rule (played) |
   | ---: | ---: | ---: |
   | 1 | .001 to .104 | .000 |
   | 2 | .010 to .103 | .000 to .002 |
   | 5 | .033 to .091 | .008 to .035 |
   | 20 | .051 to .080 | .044 to .062 |

   The price: with exactly 8 attempts, each must have played one. In `power.py`, 2 of the 3 planted fits at 8 attempts with a positive interval had only 7 such attempts; all 4 at 12 attempts were released. Such candidates wait for the next look.
3. **Fit log.** `pooled_fits.jsonl` lies beside the run folders, which must share one parent. An official fit must contain every visit file of the earlier official fits. One that follows exploratory fits at the same look is marked in the log, the output and the checkpoint (`after_exploratory`).
4. **Endpoint v2 of `compare_arms.py`.** The undiscounted return of the visit, less the rescue's HP loss (10 a bar, net of healing), a rescue's death and 3 for each step limit or lost input. The critic's value stays a covariate. The learner is not called better if its share of visits with a death or a failed rescue is above the teacher's, and the output gives both shares.
5. **Complete sessions.** The script takes run folders only. It reads the settings of every folder beside them and refuses if an evaluation of the same checkpoint is missing from the call. A session that never reached a fight is ignored. Visits without an archive count, also those that `episodes.jsonl` shows after the last archive. Their arm follows from the seed. A verdict stands only if it also holds with these visits at their worst for the arm it favours and at their best for the other: -20 and +11.75, or the most extreme visit seen if that is further out. They count as deaths of the learner when the deaths are compared.
6. **Smaller.** `source_features` names the versions of the rollouts and of the critic. Archives list draws cut off by a pause or STOP (`cut_draws`), and the fitter prints them. They also hold `rescue_loss` and `last_episode`, so evaluation archives written before this revision cannot be compared.

Verification, through the lock: `tests/test_pooled.py` and `tests/test_residual_ppo.py` 81 passed, `tests/test_learn_cli.py` and `tests/test_step_limit_rescue.py` 49 passed, pyflakes clean. Not run: the full suite, the sweep, a live session. The lead's sweep command is the one in revision 3.

### Revision 5 (after Codex's second and the handoff's fourth review; by the lead)
Codex: merge after fixes, all four findings taken.
1. `compare_arms.py`: the number of sessions is fixed by `--plan CANDIDATE --folder RUNS --sessions N` before the first one; sessions that started before the plan are refused. The learner writes `residual_end.json` (the number of visits) when a session is over. Every archive is checked against `episodes.jsonl`: a visit without a step, with another outcome than the log's, without the end of its rescue, or with a later fight in the same room counts as lost, as does one more visit after a session that broke off. Lost visits are set against the result, as before.
2. A pool with visits that schema 2 cut at a fault of the learner releases no candidate. The two uniform bounds are gone. Sessions collected from this revision on record such visits to their end.
3. The gate of eight attempts counts only overrides whose first input reached the game as chosen (`Rows.sent`). A choice whose input was lost keeps its row, marked as not sent, and the fault is charged to it, no longer to the row before.
4. The fit log holds SHA-256 digests of the critic and of every rollout. Changed contents at a look already used are refused, and so are changed visits of an earlier look.
5. The level of the screen is 97% in place of 98%; see the measurement below.

Tests: 85 passed in `test_pooled.py` and `test_residual_ppo.py`, pyflakes clean.

**Codex's check of revision 5** found two things, both taken: a session without `residual_end.json` may still be running, so there is no verdict until every session has one (`--close RUN` writes it for a session that broke off, with one visit more than is known); and an override does not count as sent when the learner failed after the draw and the teacher's action went out, nor when the input was lost or its watchdog was at work. At a lost input the state already encoded for the choice closes the trace. 86 tests passed, pyflakes clean. These last fixes were not reviewed again.

**The level, measured with whole fits** (`runtime/analysis/430/nested.py`: simulated sessions of three attempts with rare deaths, one simulation read at 12, 24 and 36 attempts; runs that pass at any of the three looks; one seed each):

| Effect | Runs | 95% | 96% | 97% | 98% |
| --- | ---: | ---: | ---: | ---: | ---: |
| none | 101 | 11 | 9 | 8 | 6 |
| small (+0.1) | 20 | 14 | 14 | 14 | 11 |
| delayed | 20 | 10 | 9 | 9 | 7 |

So 97% stays: 8 of 101 useless rules pass, under the limit of 10%.
