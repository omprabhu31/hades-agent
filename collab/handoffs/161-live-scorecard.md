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
- Command: `python scripts/live_scorecard.py LOG...` with `--runs` and `--geometry` when those directories are not beside the log.
- 150 reports shadows, touchdown hits and HP, with no verdict.
- 152 calls `megagorgon_metrics.fights` and `verdict`.
- 156 counts a visit towards the limit only when the new rule chooses the shop, the old rule chooses another lit door, and the hero entered a stocked shop. Other stocked visits are listed as not caused by 156, outside the mean. `take_door` scores the current observation and does not restore a hidden HUD; interact is not in the input log, so each exit is scored from its last lit-door frame with a readable HUD. An exit with a lit shop and no readable HUD is undecided.
- 157 prints the main-head variant and how many fights had any main-head launches. The written limit still asks for three fights and 100 launches.
- 157 and 158 apply the written keep and revert lines that the ledgers and inputs can support. A refused protective dash, a navigator lava veto, and a comparison with unnamed baseline fights are not computable.
- live089 frame 82693 entered the shop with 39 Obols because both rules already chose the shop: StackUpgrade scored 29 without a melee trait, shop 38. That visit is not caused by 156.
- live087 frame 10681 is a counted visit: 72/175 HP and 234 Obols, new Shop (96) against old Boon (68); the hero bought Poseidon for 150 and left on 75 HP.
- live077 and live078 hurt shop visits are listed as not caused by 156. live089's second Hydra fight is `HydraHeadImmortalLavamaker` with 0 main-head launches.
- Checks: `HADES_TEST_RUNTIME=... python -m pytest -q tests`: 2271 passed, 23 skipped. `python -m pyflakes scripts agent`: clean.
- Not computed from these logs: whether a slam, Roar or lava escape found no dash; navigator lava vetoes; HP and sword-fire comparisons with a comparable baseline that was not supplied.
