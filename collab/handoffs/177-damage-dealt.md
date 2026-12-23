# 177: What would make the agent deal more damage
Status: DONE (research, no change to `agent/`)
Owner: Claude (sub-agent)
Branch: `research/177-damage-dealt`

## Answer

Five changes, ranked by modelled gain in damage per combat second. Sizes come from counterfactual sums on live096 to live098 (15 runs, 11,142 s of combat, 668,000 damage). **None has been played.** They overlap, so do not add them up.

| # | Change | Modelled gain | Cost and risk |
| --- | --- | --- | --- |
| 1 | Cast at Bombers, Witches and Brimstones from 280 to 550 units instead of only walking at them | **+8% overall** (95% 7 to 10); +39% in Tartarus mini-boss rooms, +14% in ordinary Asphodel rooms | Small policy change. Each cast roots him for about 0.6 s, and 037 removed these casts on purpose |
| 2 | Fire the special when it beats the swing, not under today's `--use-special` rule | **+6% overall** (4 to 9); the flag as it stands gives about +1% and loses at the Hydra | Medium. 0.4 s hold and a 0.23 s lock |
| 3 | `--sword-combo` | **+3 to 5%** | Already built. Needs a live trace first |
| 4 | Dash-strike on purpose when he owns Double Edge | about **+10% in those runs** (4 of 15), +2 to 3% overall, at 8 more a minute. The rate is my assumption | Medium. Spends dashes he also needs to dodge |
| 5 | Stop spending boons and Poms on buttons he never presses; fix the boon tray export | about **+1 to 2%** for the attack boon; the rest not sized | Small. The tray fix changes the mod |

Even together this is well short of the +50% tried in 176. Whether it saves HP is open: in Asphodel the rooms with a higher damage rate cost less than half the HP, in ordinary Tartarus rooms they did not (section 2).

**Bug found, not fixed:** after a boon is replaced or upgraded, `hero.traits` loses most of the tray for the rest of the run (section 6).

## How it was measured

- Hits, fires and hits taken from `info`, each counted once. Combat time is the game clock while `room.combat` is true.
- Runs are the unit for every interval (bootstrap over 15 runs). Per-build tables have 1 to 5 runs each.
- The modelled intervals cover run-to-run spread only, not the error of the model.

## 1. Damage by source (measured)

| | Tartarus | T. mini-boss | Furies | Asphodel | A. mini-boss | Hydra | Elysium |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Visits | 148 | 15 | 15 | 39 | 7 | 4 | 5 |
| Combat seconds | 4,485 | 878 | 1,842 | 2,681 | 379 | 618 | 259 |
| Damage a second | 57 | 56 | 48 | 64 | 87 | 78 | 88 |
| HP lost a minute | 37 | 58 | 68 | 59 | 120 | 63 | 144 |
| Sword hit 1, with Doom and Hangover | 55% | 79% | 45% | 52% | 50% | 58% | 49% |
| Cast | 26% | **0%** | 25% | 21% | 17% | 18% | 22% |
| Chain lightning | 6% | 9% | 6% | 3% | 3% | 6% | 0% |
| Dash-strike | 2% | 5% | 5% | 5% | 13% | 1% | 1% |
| Dash boons | 4% | 2% | 6% | 4% | 3% | 2% | 2% |
| Sword hit 2 | 1% | 2% | 1% | 1% | 0% | 0% | 0% |
| Special, Call | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- **The chain never gets past hit 1.** 9,988 hits from the first swing, 179 from the second, a handful from the third.
- **Swings are spaced 0.53 s** (median, with a target in reach throughout; quartiles 0.52 and 0.55). That is `attack_cooldown_steps = 5`. Faster taps would not help: a press inside the 0.425 s window asks for hit 2, which a 0.1 s tap cannot charge.
- 86 to 99% of swings land, on 1.0 to 1.6 enemies each. Accuracy is not the problem.
- The special and the Call were never fired.

## 2. Where combat time goes (measured)

Share of combat time. Each moment has one label, in this order.

| | Tartarus | T. mini-boss | Furies | Asphodel | A. mini-boss | Hydra | Elysium |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 s after a swing | 32% | 61% | 22% | 27% | 37% | 41% | 35% |
| 0.4 s after a cast | 6% | 0% | 6% | 4% | 6% | 5% | 6% |
| 0.4 s after a dash | 4% | 4% | 13% | 4% | 6% | 6% | 3% |
| Nothing to hit | 8% | 3% | 0% | 5% | 4% | 0% | 10% |
| Enemy in reach, no swing | 13% | 13% | 9% | 8% | 12% | 7% | 11% |
| Out of reach, moving | 32% | 12% | 35% | 32% | 17% | 28% | 24% |
| Out of reach, slow or standing | 6% | 7% | 16% | **19%** | 19% | 14% | 11% |

- The largest block is time out of reach: 38% in Tartarus, 51% in Asphodel. I did not split it into chasing, dodging and lining up over lava, so the 19% in Asphodel is only consistent with the line-ups that 136 worked on.
- **Part of that time could carry a cast.** In 37% of combat time in Tartarus and 42% in Asphodel he was out of reach with a stone in hand. In 25% and 21% the nearest enemy was one the policy will not cast at.
- Faster killing went with less HP lost in Asphodel, not in Tartarus. Asphodel rooms, slower against faster half (19 each): 43 against 93 damage a second, 68 against 45 HP a minute, 95 against 43 HP a visit. Tartarus (72 each): 38 against 77 damage a second, 31 against 43 HP a minute, 17 against 22 HP a visit. Rooms and builds differ, so this is an association.

## 3. The five changes

### 3.1 Cast at the targets he refuses today

`_CLOSE_THREATS = {"witch", "bomber", "numbskull", "brimstone"}` (`agent/policy/heuristic.py:58`) blocks every cast at them, and `cast_min = 280` blocks the rest in reach. So all 15 Tartarus mini-boss visits had **no cast at all** with three stones in hand.

A lodged stone also raises his sword damage. The Mirror row he has maxed says `StoredAmmoMultiplier = 1.1` a rank (`MetaUpgradeData.lua:311`), +50% at rank 5. In the logs the commonest first-swing hit is 20 without a stone and 30 with one. At the Furies 75% of sword hits had one lodged; in Tartarus mini-boss rooms 0%, in ordinary Asphodel rooms 16%.

Model: cast when the nearest visible enemy is one of these (not a Swarmer), 280 to 550 away, with a stone in hand and no wind-up drawn. A stone is gone for 19 s. Each cast earns that run's own damage per cast plus 10 for each sword hit he really landed on that enemy in the next 16 s, less 0.62 s of average damage.

| | Extra casts a minute | Net gain |
| --- | ---: | ---: |
| Tartarus | 3.9 | +5.5% |
| Tartarus mini-boss | 8.5 | +39% |
| Asphodel | 3.4 | +14% |
| Bosses, Asphodel mini-boss, Elysium | 0 to 0.2 | 0% |

- It does nothing at the bosses. Fetching stones faster would not help there either: a stone comes back after a median 17.6 s at the Furies, and 16 s of that is the time it stays lodged. The Hydra (24.4 s) has some room.
- Risk: 037 stopped these casts to close in sooner, and Witches punish standing still. Start with Bombers and Brimstones.
- **Live check:** casts a minute in `A_MiniBoss01` and `A_MiniBoss04` above 5 (now 0), damage a second there above 56, HP lost a visit not above 56 (842 over 15 visits).

### 3.2 The special

He held a special boon for 61% of combat time and never pressed the button. Nova does 50 in a wide area. Poseidon's boon is `BaseValue = 1.7`, Aphrodite's `1.8`.

`--use-special` fires on two or more enemies in the blast, or one with armour, whatever the build. Compared with the 1.4 swings a Nova replaces:

| | Flag as built | Only when it beats the swing by 15% |
| --- | ---: | ---: |
| Tartarus | +2.7% | +7.3% |
| Tartarus mini-boss | +2.1% | +15.0% |
| Furies | +0.7% | +5.1% |
| Asphodel | +1.8% | +3.6% |
| Asphodel mini-boss | +2.4% | +7.7% |
| Hydra | **-6.7%** | +1.8% |
| Elysium | -0.9% | +0.3% |
| All | about +1.3% | +6.0% (3.6 to 8.8) |

- A swing with a good attack boon beats a plain Nova. The rule should compare the two from the visible tray.
- Assumes every enemy in the blast is hit and boons are Common. Ares' Doom on the special is left out.
- **Live check:** `SwordParry` appears in `heroFires`, damage per Nova above 1.4 times that run's damage per swing, and HP lost within 1 s of a Nova no higher than after a swing.

### 3.3 `--sword-combo`

120 modelled +25% while a chain runs. On today's policy 25% of swings start in a position its rule accepts and that stays so for 0.45 s: 35% in Asphodel, 12% in Tartarus mini-boss rooms. A drawn wind-up or a shot in the last 0.3 s is the usual reason to refuse. Direct sword damage is about 43% of the total, so the gain is about +3 to 5%.

It competes with 3.1, 3.2 and 3.4 for the same moments. **Live check:** `SwordWeapon2` fires at least 0.2 per first swing (now 0.02), with HP lost a minute no higher.

### 3.4 Dash-strike with Double Edge

Double Edge makes the dash-strike hit twice at +20%. He took it in 4 of 15 runs, then dash-struck 1.6 times a minute.

| Direct sword damage per press | Dash-strike | Other swings | Difference (95%) |
| --- | ---: | ---: | --- |
| With Double Edge (79 dash-strikes) | 80 | 30 | +50 (44 to 56) |
| Without it (244) | 56 | 44 | +12 (7 to 17) |

- Doom and Hangover are left out. The log credits them to whichever swing set them off, so they are not extra damage from the dash.
- Eight more a minute, each replacing a swing, is about +400 damage a minute on 3,800, so about +10% in those runs.
- Without Double Edge the gain is too small to spend a dash on.
- The alternative is to rank Double Edge (band 70) below Shadow Slash (60).
- **Live check:** in runs with the hammer, `SwordWeaponDash` fires above 6 a minute, direct damage per fire still above 70, and no rise in hits taken with no dash ready.

### 3.5 Boons and Poms

71 god boons: 16 attack, 14 cast, 13 special, 11 dash, 4 Call, 13 other. **17 of 71 went to buttons he never presses.** So did 3 of the 24 Poms: the special ranks above the cast in `_POM_SLOT_BANDS` (42 against 34), although the cast is about a quarter of his damage.

| Attack boon | Runs | Damage per swing, no bosses (95%) |
| --- | ---: | --- |
| None yet | 9 | 37 (34 to 39) |
| Ares | 4 | 72 (62 to 82) |
| Aphrodite | 3 | 69 (59 to 96) |
| Dionysus | 2 | 66 |
| Zeus | 5 | 64 (54 to 79) |
| Athena, Artemis | 1 each | 69, 55 |

- Includes Doom, Hangover, chain lightning and Piercing Wave. **Heavily confounded** by depth, Poms, hammer and enemies per swing. Within the 9 runs that started without one, damage per swing rose every time once he had it.
- **Any attack boon matters more than which one.** He fought 2,032 s, 18% of combat, without one.
- **Ares is ranked too low** (40, against 80 for Aphrodite, Dionysus and Zeus) because "a mashing sword wastes it". Measured, Doom added 40 damage per swing on top of 34 direct. There is no sign it is worse.
- Ares and Poseidon are also missing from `_ATTACK_GODS`, so their doors get no bonus while he has no attack boon. No such door was declined in these runs.
- Twice he took a dash boon over an Epic attack boon while he had none (Athena, live097; Poseidon, live098), then made 239 and 273 swings without one. At 25 more a swing that is about 2% of all damage. Divine Dash may be worth it for defence; Poseidon's dash (56) over his attack (48) is not supported.
- **Change:** with the attack slot empty, rank any attack boon above every dash except Divine Dash; raise Ares to about 78; while the special and Call are unused, put them and their Poms below the cast.
- **Live check:** boons on unused buttons near zero, and seconds fought without an attack boon below 18%.

## 4. Permanent and per-run power

| | State in the logs | Worth it for damage? |
| --- | --- | --- |
| Darkness | 4,113 to 5,288 idle, nothing bought | Privileged Status is the only useful row left: 550 for +40% on enemies with two curses. Close to nothing today, since few builds put two on; more once the special fires. Cheap, so buy it |
| Mirror swaps (First Strike and others) | No swap control in the export | Not available yet, as far as the log shows |
| Shadow Presence | Rank 5 | In use: 16 to 45% of sword hits came from behind (estimated from the enemy's facing) |
| Nectar | 113 to 116 idle; 2 keepsakes owned | Cannot size it. Handoff 115 is built and parked |
| Hammers | Piercing Wave added 23 damage a second (2 runs), all of Breaching Slash's armour hits came to 11 (3 runs, 6 without a hammer), Shadow Slash about 4 (4 runs) | Current order looks right |
| Obols | 48 to 290 left at the end of a run | Little to spend |
| Call | 4 boons; pips ready for 612 s; never used | Needs a new action. Few charges: 43 to 575 gauge points a run, at 20 or 25 a pip |

## 5. Not determined

- Whether any of the five works in play, or what each does to HP lost.
- Weapon aspects, other weapons, Titan Blood and keys: not in the export, and I did not open the save.
- How much out-of-reach time is avoidable.
- Whether one attack god is better than another: 1 to 5 runs each.

## 6. Bug: the boon tray is cut short after a replacement

`mod/AgentBridge.lua:475` reads the tray with `ipairs(hero.Traits)`. The game removes a trait with `tableArg[key] = nil` (`RemoveValue`, `UtilityScripts.lua:472`), which leaves a hole, and `ipairs` stops at the first hole.

| Run | Trigger | Tray afterwards |
| --- | --- | --- |
| live096, 1st | Eurydice's room (`B_Story01`) | 7 rows to 1 |
| live096, 4th | Dionysus' attack replaced Ares' | 4 rows to 1 |
| live098, 4th | Eurydice's room | 6 rows to 1 |

- 1,249 of 11,142 combat seconds (11%) were played with a short tray.
- That Eurydice's room triggers it by removing and re-adding traits is my inference; the replacement case follows from the code.
- Effect: the policy thinks slots are empty. Boon, Pom and door choices are wrong, Divine Dash loses its protection from being replaced, and any rule that reads the tray (3.2, 3.4, the combo's hammer check) would be wrong too. **Fix it before 3.2 to 3.4.**
- Likely fix: iterate with `pairs` over numeric keys in order. The tray is drawn on screen, so this stays visible information.

## Suggested order

1. The tray fix and the ranking changes (3.5).
2. Casts at Bombers and Brimstones (3.1), alone in one session so it can be judged.
3. The special with a comparison rule (3.2), then the combo, then Double Edge.

## Verification

- Extracts and scripts are in the ignored `runtime/analysis/177/` (`extract.py`, `ex2.py`, `a1.py` to `a18.py`). Main tables: `a1` damage, `a2` time, `a6` and `a14` builds, `a9` combo, `a13` pace, `a15` special, `a16` casts, `a17` runs and tray, `a18` Double Edge.
- The 19 s stone cycle, the 0.62 s cast and the 1.4 swings per Nova come from `PlayerWeapons.sjson` and `docs/knowledge/weapons_combat.md`, not from a live trace.
- No tests run: only this file changed. live099's log, the save folder and the game were not touched.
