# 046: Inferno-Bomber lobs and kill speed
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium)

## Goal

The hero takes clearly fewer hits from Inferno-Bomber lobs (ordinary `BloodlessGrenadier` and the elite mini-boss in A_MiniBoss01), and kills Bombers sooner, using only what a player sees. The bridge also logs the drawn bomb reticles so a later task can give them to the policy once a live check confirms them.

## Context

- Read `AGENTS.md` (rules 4, 5, 8; the heuristic is the BC teacher), `collab/handoffs/040-ranged-killers.md` (all rounds; the lob and cluster work, the replay method and its known limits), `docs/knowledge/enemies_bosses.md` (Inferno-Bomber, Bother, "Bomb reticle", the elite Bomber notes) and `docs/knowledge/lightning_warnings.md` (the 050 pattern for log-only ground warnings).
- 040 (merged) cut cluster exposure 431 -> 44 but left ordinary lobs level with main: on live032, 20 of 41 matched lob hits still land in the projection (`tests/offline_ranged_replay.py`). The lob sidestep keys on the drawn `Enemy_BloodlessGrenadierAttack_Charge` pose (reach 1400). A lob is aimed where the hero stood when it was thrown.
- 041 (merged) changed `agent/policy/heuristic.py` heavily (Meg, elapsed-frame clock, pose-age calibration of seconds per frame); build on it, do not regress its tests or `tests/offline_meg_*`.
- 050 (merged) exports Fury lightning as `info.groundWarnings` rows `{kind, x, y, age}` with no radii, log-only until a live check confirms the rows are on screen, not lagged, and the drawn size. The bridge does not export `BlastWarningDecal` reticles today.
- Obs layout v4 must not change.

## Rule 5 (visible information only)

Policy input: drawn poses and their ages, positions, facings, health bars, bridge frame counts. A reticle is drawn on the floor, but until the live check it is log-only, as 050's rows are: export reticles into `info.groundWarnings` (new `kind`, no radius unless the drawn size is established), never into `obs`, and the policy must not read them. Hidden values (AI timers, target choice, RNG, landing points not yet drawn) may be used only for evaluation labels.

## Scope

May edit: `agent/policy/heuristic.py`, `tests/test_policy_heuristic.py`, `tests/offline_ranged_replay.py` (or a new offline script), `mod/AgentBridge.lua` and `tests/test_bridge_mod.py` (reticle export only), `docs/knowledge/enemies_bosses.md`, `docs/knowledge/lightning_warnings.md` (or a new reticle note), this handoff's Report section.
Must not touch: obs layout v4 (`agent/env/observations.py`), `agent/macro/*`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, saves, the game, the installed mod. Do not launch the game.

## Acceptance criteria

- Bridge: reticle rows (Inferno-Bomber lob and cluster, Bother) in `info.groundWarnings`, following 050's patterns (hooks observe only, original called once with args, returns and errors preserved, state under `AgentBridge`, sections under `pcall`); Lua fixture tests; rules 4, 5 and 8 argued in the report; a live check plan in the docs (on screen, lag, drawn size).
- Policy: lob hits and Bomber kill time measured offline on the live032 logs against main with the 040 replay method (state its limits), reported for ordinary Bombers and the elite separately, with Witch, Doomstone, cluster and Meg numbers showing no regression. Report negative results honestly.
- New behaviour tests fail on main. `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` both clean.
- No home paths, secrets or personal details in committed files; short cited script excerpts only. British English, no em-dashes. Commit on the branch only, staged by path.

## Report

Implemented on `046-bomber-lobs` from main `edfc2bf`. The heuristic keeps an
estimate of each ordinary or elite lob's danger zone from the drawn charge,
generic fire age and the hero's recent positions. At sword range it can
swing during the charge and dodge at release. While escaping it looks for
guarded landings and walks that preserve or regain sword range. The 315-unit
X clearance and 1.25 s hold are replay-tuned estimates. When the same
Bomber has a fresh cluster cue, that cue takes precedence and can trigger a
terrain-checked dash.

The Bother's single grenade now has a log-only `info.groundWarnings` row
after a confirmed native projectile launch. The existing observer passes
the same arguments to one original call, preserves nil-bearing returns and
rethrows the original error object. The observer and event handlers protect
their reads with `pcall` and maintain only `AgentBridge` state covered by
`SaveIgnores` (rules 4 and 8). This candidate uses the requested destination.
The live check must compare that position and timing to the floor decal.
Rows contain no radii and stay outside obs v4 and policy inputs (rule 5).
The installed scripts define a projectile-attached `GrenadierShadow` for
Inferno-Bomber lobs and clusters, with no `BlastWarningDecal`. The Bother
mini-boss weapon fans six actual reticles out from one target selection.
Export for those attacks remains open until a read-only source for each
drawn position is established. See [the live check plan](../../docs/knowledge/lightning_warnings.md).
No game launch, mod installation or save operation took place.

### live032 replay

Both policies used the same room geometries, walk graphs and door routes
from the main checkout's runtime. Each cell compares main to this branch.

| Attack | Windows | Exposed decisions | Exposed at matched hit times | Sword presses |
|---|---:|---:|---:|---:|
| Ordinary Bomber lob | 7 | 45 → 19 | 0 → 0 of 0 | 10 → 8 |
| Elite Bomber lob | 366 | 2706 → 868 | 25 → 2 of 42 | 608 → 385 |
| Elite Bomber cluster | 83 | 86 → 41 | 0 → 0 of 56 | 53 → 56 |
| Elite Witch, released lanes | 424 | 37 → 37 | 0 → 0 of 66 | 152 → 152 |
| Doomstone | 90 | 279 → 279 | 20 → 20 of 278 | 266 → 266 |

Meg was level on 21 beam windows (64 projected hits, 107 presses and
59 dashes each) and 149 lunge windows (zero exposed decisions, 111 presses
and 152 dashes each). The beam replay supplied a charge pose for three
windows with a missing pose. The remaining 18 accounted for 56 hits each.

Kill-speed proxy results were negative. Sword presses aimed at the volley
owner within configured sword range fell from 6 to 5 for ordinary lobs
(4 of 7 windows with a press for both policies) and from 383 to 219 for elite
lobs (219 to 133 of 366 windows with a press). Mean time to the first such
press, counting a missed window at its full 1.6 s, rose from 1.197 s to
1.313 s and from 0.987 s to 1.301 s respectively.

The 040 replay fixes enemy behaviour and recorded release locations, uses
nominal discrete movement and scores estimated footprints. It does not
simulate collision resolution, retargeting, hit stun, attack recovery,
weapon damage or enemy deaths. The shot and damage ledgers are used
only for scoring. No observed ordinary lob damage was recorded, and a
counterfactual kill time cannot be calculated from these logs. The same
live032 log was used to tune and measure the proxy. Live damage and faster
kills remain unverified.

### Verification

- `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python tests/offline_ranged_replay.py /tmp/hades046-main.py /tmp/hades046-main.py runtime/logs/live032.jsonl`.
  Both reference arguments were the exported `edfc2bf` heuristic.
- `/opt/miniconda3/bin/conda run -n hades python tests/offline_meg_replay.py /tmp/hades046-main.py runtime/logs/live032.jsonl`.
- The five new behaviour cases failed as expected when copied over the
  main snapshot and run with
  `python -m pytest -q tests/test_policy_heuristic.py tests/test_bridge_mod.py -k 'bomber_charge_can_be_punished or lob_guard_survives or tracks_one_confirmed_bother_lob'`
  in the `hades` environment. The branch fixtures also check that the
  bridge omits guesses for Bomber warnings and the Bother spread.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`
  reported 957 passed, 10 skipped and 1 expected failure with room data
  linked. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  exited cleanly. `git diff --check` passed.

Independent review remains with the lead.
