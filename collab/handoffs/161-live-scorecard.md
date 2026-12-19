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
- 156 counts stocked shop visits where the old shop score of 38 would have chosen another lit door, split into pre-boss and ordinary, and reverts a part whose mean HP gain is under 25 over 8 such visits.
- 157 and 158 apply the written keep and revert lines that the ledgers and inputs can support. A refused protective dash, a navigator lava veto, and a comparison with unnamed baseline fights are not computable.
- live089 and live095: 150 and 152 each have one B_MiniBoss01 visit (live089); 156 has one qualifying pre-boss shop; 157 has two Hydra fights; 158 has 0 clock-only requests, as expected before the fix. Both run records lack 152, 156, 157 and 158; live089 also lacks 150. The output marks those figures as a baseline.
- Checks: `HADES_TEST_RUNTIME=... python -m pytest -q tests`: 2266 passed, 23 skipped. `python -m pyflakes scripts agent`: clean.
- Not computed from these logs: whether a slam, Roar or lava escape found no dash; navigator lava vetoes; HP and sword-fire comparisons with a comparable baseline that was not supplied.
