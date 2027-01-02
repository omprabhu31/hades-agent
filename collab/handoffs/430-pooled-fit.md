# 430: learning the corrections from pooled sessions
Status: OPEN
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
