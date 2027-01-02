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
(owner)
