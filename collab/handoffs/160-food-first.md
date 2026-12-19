# 160: Check for a meal before buying a Heart or mystery bag
Status: DONE offline, live check open
Owner: Codex

## Goal

A hurt hero in Charon's shop preserves the opportunity to buy an affordable meal when a nearby Heart or mystery bag would otherwise spend the meal money.

## Context

Handoff [156](156-shop-doors.md) increases the value of shop doors for a hurt hero with Obols. The shop buyer could still purchase a nearer Centaur Heart before reading the price of a meal. At 20/200 HP and 125 Obols, the shop fake reproduced this in both Tartarus shop rooms. Buying the Heart left the hero with 45/225 HP and zero Obols.

## Scope

The change covers the shop buyer, its ware rules and offline shop tests. The in-game change targets Centaur Hearts and pre-boss mystery bags in the modern buyer outside Styx. The buyer uses the drawn ware labels, active target prompt and visible HUD. Historical stock diagnostics are used only in the log audit.

## Acceptance criteria

- Buy the meal first in both Tartarus reproductions.
- Buy the Heart when there is no qualifying meal, the nearby candidate is unreachable, HP is hidden or there is too little time to check. Preserve healthy purchase order and buy both when the purse and budget permit.
- Allow a ready meal press before the deadline and suppress any press that reaches the controller at or after it.
- Run the full offline suite and pyflakes.

## Report

### Log audit

Scanned 32 JSONL logs from live069 through live095, including five letter-suffixed runs. Grouped Tartarus, Asphodel and Elysium shop observations by room and depth, splitting on frame resets or gaps of over 50 frames. Counted visits with stock IDs and visible entry HP, max HP and Obols. Attributed an Obol drop to the most recent matching labelled purchase prompt within 50 frames. Grouped all readable labels by stock ID across the visit. The hurt threshold was the buyer's 20% max-HP deficit.

- 147 stocked visits had a readable entry HUD, of which 118 met the hurt threshold. In 41 of those, the first recorded purchase was something other than food.
- In 14 of the 41, a meal was seen at an affordable entry price. Six later bought food. In the other eight, the first purchase alone took the balance below the drawn food price, and the hero left without buying food.
- Six of the eight started with a Heart, all at A_PreBoss01. They were live075 frame 77542, live077 frame 8222, live078 frame 22759, live078b frames 46346 and 75329, and live080 frame 104437. The other two started with a mystery bag (live070c frame 15188) or Pom (live075 frame 291340).
- One additional nonfood-first visit had an unclassified ware that could have been a meal, live070c frame 43511 at B_Shop01. The purse fell from 193 to 43 Obols on the first purchase.

A stock ID can remain unclassified for the whole visit, and the logs cannot establish its kind, price or whether the hero could reach its prompt in time. Prompt and balance changes identify likely purchases. This is an observed count from the archived policy and does not measure the effect of the newer shop-door scoring.

### Implementation

A Heart or pre-boss mystery bag that would spend the visible meal price, or leave less than the 50-Obol allowance for an unread consumable, can wait while the buyer checks candidates within 600 units. The buyer shares up to three seconds among those checks. It reserves the longest candidate return at 250 units per second (540 in the reviewed version) plus 0.5 seconds for planning and alignment, and keeps the existing 0.9-second press allowance for the deferred purchase. The drawn meal price decides whether to buy. A readable nonfood label ends its inspection immediately.

If no meal qualifies, the deferred ware gets first priority on return, with another approach if the return is blocked or the target prompt is missing. Retries use the existing attempt cap and visit deadline. An interrupted meal check restores the deferred ware's try count. A rejected snapshot or a tap suppressed by the deadline gate leaves the press count and pass flags unchanged. Confirmation after a sent tap may finish after the deadline without sending input.

This covers the purchase types in seven of the eight confirmed price-out visits (six Hearts and one bag). The Pom retains its existing order. An unread meal with a nonstandard price outside the allowance, a candidate outside the local search radius, or a return that stays blocked or exceeds the remaining budget may still be missed. Live routing and purchase timing remain open.

### Verification

- Nine selected regressions failed on the pre-review commit `f2ee781`. They covered both failed-return cases, interruption at the detour and at the tap, both unsent tap paths, the shorter search allowance, the mystery bag, and early rejection of readable nonfood.
- On the origin/main source at `4f41d0f`, both Tartarus reproductions failed and bought the Heart. The meal with 0.5 seconds remaining was also skipped.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` completed with 2,279 passed and 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` passed.
- `git diff --check` passed.

### Final review and lead changes

Reviews of `c1a83bc`: Claude approves with one change, Grok rejects until the return reserve is safe at slower walks. The lead took these on the merge:

- The return is sized at the slow shop pace (250 units/s), and a check that could not reach the nearest candidate at that pace does not start (Grok). Recorded wares stand up to 350 units apart, so a visit with about 6.2 s left still gets its full three seconds.
- A failed scan no longer drops the deferred Heart (both reviewers).
- A meal is bought at its prompt even if the purse covers both (Claude).

Claude's randomised comparison with main, 66,000 fake visits: 5,950 gained a meal (5,992 before these changes), 89 lost a purchase (150 before), 1 of them in the slow-walk group (17 before). No healthy hero changed and no pass was endless. Most remaining losses need blocked returns or several injected faults at once. The fake replaces the route planner. Full suite after the changes: 2,335 passed, 10 skipped, 1 xfailed; pyflakes clean.
