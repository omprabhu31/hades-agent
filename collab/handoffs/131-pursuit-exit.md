# 131: Spawner pursuit exits and blocked approaches

Status: DONE (implementation and offline checks)
Owner: Codex

## Goal

Keep the lava crossings from handoffs 122 and 125 viable and let the hero
fight through a blocker once it reaches the spawner's island.

## Findings and changes

Reproduced against integration at `92c154f`.

1. The exhausted-search trap did not reproduce. On a synthetic 500-unit
   lava strip with the spawner at (1050, 200) and a nearby SwarmerElite, the
   existing policy cleared the pursuit and swung within 30 decisions with
   both search allowances spent. The probe initialised the visit before
   setting those allowances so visit initialisation did not reset them.
   Handoff 122 already provides the spent-search release and deferral, plus
   separate progress timeouts. This finding required no policy change.
2. With the hero held 250 units from the spawner on its bank and a SwarmerElite
   70 units away, the baseline detected a movement stall and gave zero
   attacks in 15 decisions. Pursuit defence now allows an in-range swing at
   a blocker when the hero is stalled and the path to the spawner has no
   mapped lava. It uses the existing attack cadence and safety checks and
   retains the pursuit. The synthetic regression also holds the hero for 15
   decisions by an idle summon on the near bank, where it still gives zero
   attacks.
3. The baseline committed across lava even with a nearer same-bank spawner.
   Before committing, the policy now prefers the spawner with a dry approach.
   Once committed, the policy keeps its target through the crossing.
4. Alecto's released lunge and Tisiphone's lunge beams each let still recovery
   fire after the wind-up vanished. Both now pause its clock while their
   retained threat state is active. The regression drives the observed
   wind-ups through `act()` and checks that recovery resumes after expiry.

## Report

- Baseline pytest selector `-k 'stalled_pursuit or prefers_the_spawner or released_boss_pattern'`
  produced four expected failures, one for each spawner scenario and one
  for each boss. The separate spent-budget probe passed. An initial fixture
  attempt omitted the synthetic grid's empty blocking and gap polygon arrays,
  and an initial budget probe set the counters before visit initialisation.
  Both setup issues were corrected before assessing the findings.
- The policy reads visible observations and mapped geometry. The game and
  its runtime were left alone. The existing spawner and combat tests read
  prepared fixtures from the main checkout.
- Open verification is live behaviour. Offline checks exercise route and
  action selection with synthetic and recorded geometry.

### Verification commands

Python checks ran under `nice -n 19` and the project `conda run -n hades`
environment. `HADES_TEST_RUNTIME` pointed to the main checkout's runtime for
read-only test fixtures.

```sh
python -m pytest -q -rs tests/test_spawner_approach.py tests/test_narrow_bank.py \
  tests/test_still_stall.py tests/test_combat_approach.py \
  tests/test_bc03_combat_approach.py tests/test_bc05_combat_approach.py \
  tests/test_policy_heuristic.py tests/test_witch_press.py tests/test_hydra.py \
  tests/test_tisiphone_side_beams.py tests/test_alecto.py
python -m pyflakes scripts agent tests/test_spawner_approach.py tests/test_still_stall.py
git diff --check
```

Pytest reported 540 passed and 2 skipped. Both skips require the local live032
observations and prepared A_Combat11 geometry. Pyflakes and the diff check
passed.
