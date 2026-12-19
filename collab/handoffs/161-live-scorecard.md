# 161: Live scorecard for the fixes waiting on a session
Status: DONE
Owner: Grok (implementation sub-agent)

## Goal
After a live session, one command scores the fixes waiting for a live check, so that each gets keep, revert or not enough data from its own written limits.

## Context
- A pre-live review found that only 152 could be scored (`scripts/megagorgon_metrics.py`).
- Limits: 150 has none (report only); 156, 157 and 158 are in those handoffs; 152 is reused from `megagorgon_metrics`.
- Logs are `runtime/logs/liveNNN.jsonl`. Run records sit beside them under `runs/`. Room geometry is git-ignored under `runtime/geometry`.

## Scope
`scripts/live_scorecard.py`, `tests/test_live_scorecard.py`, this file. `scripts/megagorgon_metrics.py` is imported, not copied. Do not edit `agent/`, `STATUS.md`, `LOG.md` or `README.md`.

## Acceptance criteria
- One section per fix: sample, figures, limit, verdict.
- Limits as written. Anything the logs cannot support is printed as not computable, with the reason.
- Stream the logs. Missing geometry is reported, never treated as an empty lava map.
- Unit tests on synthetic logs, including too little data and missing geometry.
- Run on live089 and live095. Those logs mostly predate the fixes, so the output must say the figures are a baseline.

## Report
- Command: `python scripts/live_scorecard.py LOG...` with `--runs` when the run records are not beside the log. Lava verdicts use `hero.lava` and lava damage, not room geometry.
- 150 reports shadows, touchdown hits and HP, with no verdict.
- 152 calls `megagorgon_metrics.fights` and `verdict`.
- 156 counts a visit towards the limit only when the new rule chooses the shop, the old rule chooses another lit door, and the hero entered a stocked shop. Other stocked visits are listed as not caused by 156, outside the mean. `take_door` scores the current observation and does not restore a hidden HUD; interact is not in the input log, so each exit is scored from its last lit-door frame with a readable HUD. An exit with a lit shop and no readable HUD is undecided.
- 157 counts `HydraDart` launches and hits only, not `HydraDartVolley`. It prints the main-head variant, hits by phase, and how many fights had any main-head launches. The written limit still asks for three fights and 100 launches.
- 157 and 158 never print `keep`. Allowed verdicts are `not enough data`, `revert` when a written revert limit is met by observed presses or lava, and `numeric limits met, lead to check` with the checks that could not be computed. Clock-only rows are candidates: the detector sees delivered inputs, not the policy's reason.
- 158 rates and presses come from Asphodel combat rooms. Lead decision, 2026-12-19: print entries with a fight and completed traversals that reached B_PostBoss01 or B_Boss01; the minimum of 3 uses entries with at least 3 combat rooms.
- Lead decision, 2026-12-19: the 157 unfired revert applies from 20 decided presses and at least 2 unfired. Below that the figure is printed only. 157 gives no minimum.
- Provenance is read from every run whose `meta.json` `bridge_log` is the scored log, including a continuation such as live083b. A baseline, unknown or mixed sample prints figures only, with no verdict. Verdicts are held apart from the figures.
- 157 and 158 apply the written keep and revert lines that the ledgers and inputs can support. A refused protective dash, a navigator lava veto, and a comparison with unnamed baseline fights are not computable.
- live089 frame 82693 entered the shop with 39 Obols because both rules already chose the shop: StackUpgrade scored 29 without a melee trait, shop 38. That visit is not caused by 156.
- live087 frame 10681 is a counted visit: 72/175 HP and 234 Obols, new Shop (96) against old Boon (68); the hero bought Poseidon for 150 and left on 75 HP.
- live077 and live078 hurt shop visits are listed as not caused by 156. live089's second Hydra fight is `HydraHeadImmortalLavamaker` with 0 main-head launches.
- live087 and live089: 33 and 40 HydraDart launches, 10 and 13 hits; Lavamaker fight 0. Codex review fixes are in the second commit on this branch.
- Checks: `HADES_TEST_RUNTIME=... python -m pytest -q tests`: 2287 passed, 23 skipped. `python -m pyflakes scripts agent`: clean.
- Not computed from these logs: whether a slam, Roar or lava escape found no dash; navigator lava vetoes; HP and sword-fire comparisons with a comparable baseline that was not supplied.
