# 394: The assassin mini-boss of Tartarus
Status: DONE, reviewed by two fresh Claude sessions (merge after fixes, taken); live check open
Owner: Codex
## Goal
The assassin mini-boss (`WretchAssassinMiniboss`, room `A_MiniBoss03`) costs him clearly less health, without a slower or lost fight.
## Context
- 18 visits in the sessions from live120 to live144, all won, 16 to 125 HP lost each (mean about 63 of 150 to 200). In live144 three visits cost 52, 52 and 92 HP: 124 HP by 31 darts (`WretchAssassinRanged`, 4 HP each) and 72 by 9 stabs (`WretchAssassinStab`, 8 each).
- The agent has no rule for this enemy: no file under `agent/` names it. Look at how the policy treats it now (chasing, swinging, dashing).
- From the game's scripts (`EnemyData.lua:466-535`, `WeaponData.lua:13953-14054`, `EnemyWeapons.sjson:197-250`, `EnemyProjectiles.sjson:293-410`, `CharacterAnim_Enemies_WretchAssassin.sjson`): he fades out (0.45 s) and comes back at another spot. Darts: he teleports to a spawn point 400 to 1,000 units from the hero, wind-up 0.2 s and at least 0.2 s more (`EnemyWretchAssassinRange_Start`), then three darts 0.2 s apart, each starting 0.1 s after its shot, speed 3,000, half-width 24, he keeps facing the hero while firing, 0.6 s afterwards. Stab: he appears behind the hero (100 units), wind-up 0.1 and at least 0.1 s more, then a blade reaching 200 units for 0.18 s, 1.75 s afterwards standing still. At least two other attacks lie between two stabs. Check these readings.
- He walks 540 units/s; the policy decides about every 0.106 s; a dash protects from about 0.05 s after the press for roughly 0.3 s. See how other rules work with these (for example `agent/policy/theseus_spin.py`, `agent/policy/bull_sweep.py` and their handoffs 326 and 353).
- Logs `runtime/logs/liveNNN.jsonl` (parse the JSON; field order varies), older ones as `.jsonl.zst`; decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`.
## Wanted
1. What happened at each dart volley and stab in live139 to live144: what `obs` showed and from when (pose, place, facing), whether he was in the picture, what the policy ordered, whether the dash was free, hit or missed and why. Hits per volley and per stab, by what he did (stood, walked across, walked along, dashed).
2. How well his long pause after a stab is used, and how long the fights are.
3. Then the smallest rule that saves most of it, if there is one: for example a walk or dash across the line on the visible wind-up, a dash timed on the stab, more swings in the pause. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; while he is faded out his place is not known, and no unseen enemy's present place may be used. No gate for estimated shots may change. Precision or foresight well beyond a person's is not allowed.
## Scope
`agent/policy/` (a new file if it helps, and `heuristic.py`), tests, this handoff. Not the mod, the environment or other handoffs. Analysis scripts and cuts in `runtime/analysis/394/`.
## Acceptance
Tests that fail without the change; a replay of recorded decisions with the count of changed decisions inside such fights and outside them (must be none outside); a what-if with its assumptions stated; live marks (base rate per volley and per stab, fight time, pass, revert).
## Report

### Recorded fights

| Fight | Combat to clear (s) | Dart HP | Stab HP |
|---|---:|---:|---:|
| live139.1 | 17.81 | 24 | 24 |
| live140.1 | 19.95 | 32 | 16 |
| live140.2 | 37.85 | 93 | 32 |
| live141.1 | 22.05 | 32 | 16 |
| live143.1 | 12.82 | 0 | 16 |
| live144.1 | 18.03 | 28 | 24 |
| live144.2 | 22.24 | 28 | 24 |
| live144.3 | 23.87 | 68 | 24 |

All eight cleared. Median combat time was 21.00 s, mean 21.83 s. The live142 bridge log had no visit to this room. Damage is from the deduplicated damage ledger. One dart total includes a 1 HP hit, so multiplying the number of hits by four gives a slightly different total.

The private `runtime/analysis/394/attack_audit.md` has a row for every launch, each available projectile terminal callback, each damage event and the joined decisions with visible boss positions, angles, pose/launch ages and sent inputs. `events.txt` is its compact index. These can be regenerated from the room cuts with `detail.py` and `events.py`. The availability column estimates the policy's recharge from sent inputs, since native acceptance and charge are unavailable. Launches and damage in the audit use the logging probes for attribution only.

**Darts.** 77 damage events and 305 HP over 50 volleys. There were 21 clean volleys, three with one hit, four with two and 22 with three. That is 1.54 hits per volley and 77 hits in 149 observed dart terminal callbacks. The last volley of live143 had only two terminal callbacks in the fight capture. The bridge showed a wind-up on four snapshots of one volley, and the source was in the recorded picture near launch for 49 of 50. The off-picture volley in live144.2 still landed once. At the first damage event, or estimated first arrival for a clean volley, the order was to move along the lane for 36 volleys (58 hits), obliquely for eight (11 hits), across it for three (five hits), or hold for three (three hits). These are commanded headings. Casts, stuns and obstacles can prevent the commanded motion. The policy picked its ordinary close, cast and approach actions, without an assassin-specific reflex. In live144.1's opening volley it began walking back up the firing line, took the first dart and barely shifted before the next two. 48 adjacent hit pairs were within 0.215 s, consistent with the game's 0.2 s dart stun carrying into the following dart. All 49 complete volleys had terminal headings within one degree of their first dart's. This gives a reason to test a visible-fire sidestep later. At present the data do not establish which direction stays clear of the room's blockers or still lets the agent close on the boss on time. The audit leaves individual misses unresolved when the terminal callback lacks a reliable cause.

**Stabs.** 22 hits in 23 attempts and 176 HP. The first-contact orders were hold for 17 attempts (17 hits), along the blade for three (three hits), across for one (one hit), or oblique for two (one hit). An attack was ordered between 0.32 s before release and first contact in 22 of 23 attempts. No dash was ordered before first contact in that interval for either attack, and the order-based recharge estimate was ready at all launches. Several stabs were followed by a damage reflex dash only after the hit. The only clean stab, live144.3's first, was preceded by movement away and was still at risk on the recorded inputs. Its miss is evidence that moving can work under favourable geometry. The observed stab reappearance was 0.276–0.312 s before the launch, and first loss was usually 0.076 s after the launch (median). Live141.1's first stab was visible in the raw snapshots but the policy's sampled looks did not establish an abrupt reappearance. No stab pose was exported. In the nominal recovery window (0.40–2.15 s after launch, truncated at the next launch or clear), the agent recorded 70 sword fires and at least one in 22 of 23 windows. It already uses this opening. The first stab in live139 was the recovery with no swing.

**Game data check.** `EnemyData.lua:466` and `WeaponData.lua:13953` describe a fade, a close behind-target stab and a distant spawn-point volley. Both wind-ups track the hero. `EnemyWeapons.sjson:197` gives three darts 0.2 s apart and supplies forward motion for the stab. `EnemyProjectiles.sjson:293` gives the stab a 0.08 s start delay, 0.18 s fuse and a blade extending 200 units forward and 120 sideways at the tip. The darts have a 0.1 s delay, 3,000 units/s speed, and 24 units of lateral projectile extent. Treat active blade reach as moving with the attacker. The game gives the stab 0.4 s of firing and 1.75 s of recovery. Its weapon data requests two intervening attacks before reuse. Some pairs of recorded stabs have only one intervening completed volley, so that setting is no basis for predicting when the next stab will come. The animation definitions and the bridge's invisibility handling explain why a wind-up started during the fade can fail to reach obs.

### Change and offline checks

`agent/policy/assassin.py` recognises a close visible reappearance after a short disappearance or an abrupt jump between looks. `agent/policy/heuristic.py` releases the sword and takes a clear step away, then attempts one guarded dash on the next look. It favours a flank that clears the blade while keeping the boss within reach for the recovery. When the dash is unavailable, it continues with a guarded step if one is open. An absent or offscreen boss supplies no current position. Existing immediate hazard evasions run ahead of this rule. The rule uses visible position history only and activates solely in `A_MiniBoss03`. `tests/test_assassin.py` covers the normal policy entry point, visible jump, unavailable landing, and negative sight/room cases.

- Locked bridge and input cuts were made a source file at a time. `replay.py` fed the same recorded looks and applied-input feedback to the current policy with and without the new answer. The baseline matched 1,606 of 1,635 historical movement/button orders. The answer changed 97 of 1,635 decisions in the eight fights and 0 of 81 in a cached live139 Hades fight control. Of the 97, 13 were later movement-only differences in live144.3 outside the stab windows, after the recorded feedback interacted with the changed approach state. Replay removes 21 swing decisions before original stab contact. It showed no later sword-button changes outside those windows. The new cue fired at 22 of 23 stabs, including the original miss, with zero triggers attributed to darts.
- `what_if.py` held the boss's recorded path and hero position at the dash decision fixed, ignoring benefits from the preparation walk. It compared the original damage instant through nominal blade expiry with a straight dash and a 270-unit clearance radius around the attacker. It assumed the game accepted the dash, no new obstacle or input interrupted it, and no re-aiming changed that path. 19 extra dashes were ordered before original first contact, including one on the original miss. At the nominal 300-unit dash with protection 0.05–0.29 s after the order, 18 of 22 original hits were covered or clear over the full window (144 HP originally lost). At 225 units with protection 0.08–0.24 s, only four met that full-window criterion (32 HP originally lost), though 13 original first impacts fell in the dash window. The model does not score the walk-only cases or price the dash's recovery, later volley exposure, or lost damage from cancelled swings. It supports a live trial. It does not establish live HP savings or clear time.
- Under the shared lock, `-m pytest -q tests/test_assassin.py tests/test_theseus_spin.py` passed 102 tests. Disabling the new answer with the private `mutation.py` made three new tests fail on the old behaviour, with two negative tests still passing. `-m pyflakes scripts agent tests/test_assassin.py` and `git diff --check` were clean. The brief limited verification to focused tests while live145 was running.

### Proposed live decision

Review the first 12 stabs with the boss in the picture at launch and at least eight visits at normal speed, matched for weapon and major damage upgrades where the sample permits. Pass if at most five of the first 12 stabs hit, all visits clear, the matched median fight time stays at or below baseline, and total HP lost per matched visit falls. Compare dart hits per volley against 1.54 and flag any sustained increase alongside total HP and recovery swings. Revert if fights are lost because of the response, if the clear-time or HP gate fails on the matched sample, or if six or more of the first 12 on-picture stabs hit. Log the reappearance, chosen and applied button, actual dash fire, original heading, first hit/expiry and subsequent recovery swings so a timing failure can be separated from an unavailable dash or obstructed landing. No live validation was performed in this task.

### Dart follow-up

`runtime/analysis/394/darts_study.txt` records the reappearance, first raw and policy-visible fire indication, reported facing, terminal dart heading and first arrival for each of the 50 volleys. Where the first dart did no recorded damage or lacked a hero impact, the arrival column uses 0.1 s plus launch distance less the 55-unit barrel divided by 3,000 units/s. The closest measured first impact was after 0.118 s. The policy's sampled looks gave 48 distant reappearances in the audit, 0.439–0.737 s before first arrival (median 0.603 s). All 50 had a subsequent raw `firedAgo` sample, but the ordinary camera/cue filter passed a matching fire indication for only 46, with 0.024–0.336 s to arrival (median 0.184 s). The raw visible facing differed from the logged dart heading by a median 3.0 degrees, with an extreme of 26.6 degrees. The visible distant reappearance gives more preparation time than waiting for fire and avoids requiring an exact dart angle.

In the local geometry check, the boss re-aims at the hero at launch. Only walking **after** launch earns separation. We allowed one 0.106 s decision of delay plus 0.05 s for the walk to start, projected the walk across the logged dart heading, and used 44 units of clearance (24 for the dart and 20 as the planner's provisional hero radius). The original damage contacts fix the time for each dart. These figures count how many of the **77 original hits** were retained. The ideal walk assumes open floor and no cast root or hit stun.

| Ideal walk cue | Hits retained at 540 units/s | Hits retained at 290 units/s |
|---|---:|---:|
| Distant reappearance | 4 | 7 |
| Fire, after the ordinary cue filter | 29 | 34 |

The extra rule stays in `A_MiniBoss03` and starts on a distant, abrupt reappearance in the picture. The first look releases the cast and can still close straight in. The next walks in and across on the open flank, and keeps that side through the volley. Once the hero has crossed far enough after seeing fire, the ordinary approach or a swing resumes if it stays clear of that side. Existing hazard reflexes run first, and the rule stops answering when the boss leaves the picture. It adds no dart dash and uses no estimated shot data. The walk accounts for most of the modelled improvement and leaves the dash for the stab.

The guarded replay answered 46 of 50 volleys. Its movement splice, with the same reaction and input delays and original dart headings, retained 11 hits at 540 units/s and 20 at 290 units/s. With a 0.62 s cast root and adjacent impacts within 0.215 s retained when a hit could keep the hero stunned, the figures were 27 hits (108 HP) and 49 hits (193 HP). This fixes the original enemy path and launch instants, applies the replayed headings at observed decision times, and gives no credit for pre-launch displacement. It has no closed-loop re-aim, terrain response or new collision simulation. Misses can become hits in practice, and the onset/join for the unseen volley remains uncertain.

The dart rule added 492 changed decisions over the stab-only policy, for 569 combined changes in 1,635 target-room decisions. The 81 other-room control decisions had zero changes in either comparison. There were 513 decisions answered by the dart rule. Most of the later differences in the same fights came from changed approach and input state. In the 46 answered windows, with motion projected towards the recorded launch point, mean forward travel was 457 units for the stab-only policy and 318 for the combined policy with uninterrupted walking. Accounting for cast roots gave 321 and 279 units, respectively, before considering dart stuns. The replay issued 138 versus 147 sword commands (65 each in nominal stab recoveries) and 94 versus 48 casts. There is a measurable approach and cast cost. Fight time and net damage output remain live checks.

Locked `-m pytest -q tests/test_assassin.py tests/test_theseus_spin.py` passed 105 tests. Disabling the dart answer made its three new tests fail, with the five stab tests passing. Locked `-m pyflakes scripts agent tests/test_assassin.py` and `git diff --check` were clean. No live tests were run. `replay_darts.py` and `darts_check.py` reproduce the decision and approach comparisons from the private cuts.

Extend the earlier live gate with the first 25 dart volleys, counting all damage events attributed to their darts. Pass the dart criterion at 25 or fewer hits (at most 1.00 per volley, against 1.54 before). Use the earlier matched fight-time, clear, total HP and stab gates as well. If the dart criterion, total HP or fight-time gate fails, check the side choice, stalls, casts and roots in the recording. Revert the dart follow-up if the loss or lack of improvement is attributable to it. The stab gate still applies independently.

### After the first review (lead)

The first review (a Claude session) said merge after fixes. Taken:

- **Later answer to the stab.** The boss's row returns as his fade-in begins (0.2 s long), and the first version let go of the sword on that very look. Now the first 0.08 s get no answer, and the dash comes 0.18 to 0.32 s after the return, not 0.08 to 0.22. That is nearer to what a person can do, and it covers the blade better. Of the 22 recorded stab hits 18 had a dash before contact in both versions:

| Protection after the press | First contact inside, before and now | Blade's whole time inside, before and now |
|---|---|---|
| 0.05 to 0.29 s | 18, 16 | 0, 7 |
| 0.08 to 0.24 s | 13, 15 | 0, 0 |

  This counts protection only, not the way he gains.
- **A return needs a move** of more than 100 units; one look without his row while he stands is none.
- **His own lunge is no second return:** no new close cue within 1 s of the last.
- Four new tests (these two, a stall, the end of a volley); 12 in all.

**The dart figures above are too kind.** The review ran the same model on the old decisions of live140 and live144, where it should give back their 62 hits:

| Model | Old decisions | New decisions |
|---|---:|---:|
| 540 units/s, no roots | 41 | 5 |
| 540 units/s, roots and stun | 54 | 15 |
| 290 units/s, no roots | 54 | 13 |
| 290 units/s, roots and stun | 59 | 37 |

Only the last row comes near the past. Over all eight fights it leaves 49 of 77 hits, 0.98 a volley, not 11 or 27; with the fixes above it is still 49. The dart answers hold back casts: 94 to 53 in the replay, swings 159 to 161, with the fixes below.

**Live marks for the darts, in place of the ones above:** 40 volleys: pass at 44 hits or fewer (1.1 a volley), revert at 60 or more (1.5; base 1.54), between them go on to 80. Fight time: base median 21.0 s; revert if eight fights take a quarter longer.

### After the second review (lead)

The second reviewer was a Claude session, as Codex had run out of usage. It said merge after fixes. Taken:

- **The dart walk ends when the last dart is past him** (0.58 s after the first shot plus the way at 3,000 units a second, 0.88 s at most). Before, 25 of 45 swings it held back came after that. Replay over the eight fights: 458 answered decisions (513 before), 539 of 1,635 changed (569 in the first version), none of 81 outside the room; the same hits left in every form of the model; mean way forward 286 units with cast roots (279 before).
- **The dash does not land in a drawn zone** he is not in yet.
- Two more tests, 14 in all.

It also ran the dart model on the unchanged policy over all eight fights: 62 (540 units/s) and 70 (290) of the 77 hits. So with roots the change leaves 27 of 62 and 49 of 70; and 2 (540) or 13 (290) of the darts that missed would hit on the new way. Known and left: a stall of more than 0.2 s hides a return (4 of 1,627 gaps); a boon that throws the boss far in one look counts as a return.

### A third review, late (Codex, of the first version a02c5292, read on 31 December after the merge)
Its replay gave the report's numbers again. Its findings against the merged code:
- *One missing look counts as a return*: mended before the merge (he must have moved more than 100 units). A knock of more than 100 units between two looks would still count; not seen in the records.
- *The shot's age can come from a launch between two looks*: the general rule of `camera_view.py` (in the picture at the looks before and after); no change.
- Open, to be looked at in the live check first: a dash that a later guard takes back leaves `dashed` set, so he stands until the blade has passed; and before the first dart he does not change to the other flank when the chosen one closes. If either shows in a live hit, mend it: set `dashed` from the button really sent, and allow one change of side before the launch.
- `replay.py` compares the stab rule alone only with the darts switched off in both arms.
