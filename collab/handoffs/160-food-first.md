# 160: Check for a meal before buying a Heart
Status: DONE offline, live check open
Owner: Codex

## Goal

A hurt hero in Charon's shop preserves the opportunity to buy an affordable meal when a nearby Heart would otherwise spend the meal money.

## Context

Handoff [156](156-shop-doors.md) increases the value of shop doors for a hurt hero with Obols. The shop buyer could still purchase a nearer Centaur Heart before reading the price of a meal. At 20/200 HP and 125 Obols, the shop fake reproduced this in both Tartarus shop rooms. Buying the Heart left the hero with 45/225 HP and zero Obols.

## Scope

The change covers the shop buyer, its ware rules and offline shop tests. The in-game change targets Centaur Heart purchases in the modern buyer outside Styx. The buyer uses the drawn ware labels, active target prompt and visible HUD. Historical stock diagnostics are used only in the log audit.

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

A Heart that would spend the visible meal price, or leave less than the 50-Obol allowance for an unread consumable, can wait while the buyer checks candidates within 600 units of the Heart. The buyer shares up to three seconds among those checks and reserves a full local walk and the normal press allowance for returning to the Heart. The drawn meal price determines whether the Heart really would make the meal unaffordable. The food press uses the controller deadline gate. Confirmation after a timely press may finish after the deadline without sending input.

An unread meal with a nonstandard price outside the allowance, a candidate outside the local search radius, or a return route that needs longer than the reserved local walk may still be missed. The mystery bag and upgrade purchases retain their existing order. Live routing and purchase timing remain open.

### Verification

- On the origin/main source at `4f41d0f`, both Tartarus reproductions failed and bought the Heart. The meal with 0.5 seconds remaining was also skipped.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` completed with 2,266 passed and 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` passed.
- `git diff --check` passed.
