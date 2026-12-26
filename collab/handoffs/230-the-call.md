# 230: The Call
Status: DONE (merged; live check open)
Owner: Codex began it, a Claude sub-agent finished it; lead: Claude
## Goal
The agent uses a god's Call as a player does: it takes a Call boon when a good one is offered and spends the gauge well, above all in boss fights.
## Context
No action presses the Call today (`agent/env/actions.py`), so `agent/macro/rules.py` ranks Call boons last (`_unused`). C_Boss01 has been lost four times out of four with too little damage and too many hits. From the game's scripts (`ShoutScripts.lua`, `Combat.lua:1940`, `HeroData.lua:11`, `TraitData.lua`):
- The gauge holds 100. A pip costs 25 (Artemis 20). Damage dealt fills it by 1% (over 60 a hit only the square root of the rest counts), damage taken by 60 for a whole health bar. It does not fill while a Call runs. Leaving a room empties it (`RoomManager.lua:4995`) and it drains once a fight is over, so nothing carries over.
- A press spends one pip; at a full gauge it spends all of it, for the greater effect. Poseidon's, Athena's, Zeus' and Dionysus' last 6 times as long for 4 times the price, Ares' 5, Demeter's 2. Aphrodite's and Artemis' are one burst.

Corrected against the game's data (base damage at Common; `T` = `TraitData.lua`, `S` = `ShoutScripts.lua`, `W` = `PlayerWeapons.sjson`, `P` = `PlayerProjectiles.sjson`):

| God | One pip | Full gauge | Source |
|---|---|---|---|
| Aphrodite | 1 damage and Charm on one foe for 5 s; seeks, 1,500 | the same with 2,500 damage. **Bosses are not immune** | T:9018, P:5117, P:5183 |
| Athena | 1.5 s (longer if rarer): deflects, **no damage from anything, melee too**; stuns and knockback still get through | 9 s | T:3099, W:5393 |
| Poseidon | 1.2 s surge at 1,200, unhurt, 250 a touch within 180, one foe at most every 0.7 s; no attacks | 7.2 s | T:4699, W:3751, P:6996 |
| Ares | 1.2 s, unhurt, 1.5 times his speed, 30 damage every 0.1 s within 150; no attacks | 6 s | T:10466, W:3807, P:5190 |
| Zeus | 1.5 s, a bolt of 50 every 0.25 s on the nearest foe within 400 (blast 200) | 9 s | T:1793, S `ZeusShout`, P:7471 |
| Dionysus | 1.5 s, a cloud of 360 every 0.32 s on the nearest foe within 600; Hangover of 15 a stack, 5 stacks at most | 9 s | T:13143, S `DionysusShout`, P:7634 |
| Artemis (20 a pip) | 1 seeking arrow of 100, 35% critical | 10 arrows | T:6719, W:4567 |
| Demeter | 5 s, 10 damage and Chill every 0.25 s; stays where it is cast, 750 across to each side, half as much up and down | 10 s, 1,500 | T:14507, P:5994 |

- **Charm:** the only units with `ImmuneToCharm` are traps, Meg's helpers and the room's own weapons (`Enemies.sjson`:3118, 3201, 3223). Bosses have `CharmBreakModifier` instead (3; Hades 5): it wears off sooner. They even have lines for it.
- **Athena:** her weapon applies an `INVULNERABLE` effect besides the deflection. Enemy effects marked `CanAffectInvulnerable` (hit stuns of 0.2 to 0.5 s, the petrifying trap) still work.
- **Full Call:** the HUD is hidden and he is held, unhurt, for 1.15 s of *screen* time before the gauge starts to drain (`CombatPresentation.lua`:3419). The game runs at a tenth of its speed meanwhile (`ShoutSlowParameters`, `HeroData.lua`:107), so that is only about 0.13 s of game time. The gauge then drains evenly over the effect.
- **Every press**, of any god and also for one pip, makes him invulnerable for about 0.4 s of screen time (`RevulnerablePlayerAfterShout`, `CombatPresentation.lua`:3615). Not used by the rules.
- The game refuses a press outside an encounter and while an enemy is `InTransition` (a boss between phases).
- **Smouldering Air** (Zeus and Aphrodite, `RegeneratingCappedSuperTrait`) caps the gauge at 25, so it is never full.

Check each row in the game's data before you rely on it, and correct this table.
- What exists: the key (`agent/input/controller.py`, "call"), the watchdog's checks for it (`agent/input/watchdog.py`: a press without a pip is dropped), and the drawn gauge in the observation (`callPips`, `callPipPartial`; find where, and whether they are missing without a Call boon).
## The work
1. **Action.** A sixth button index `CALL` that the heuristic may return and `decode_action` turns into the key. The learned policy's action sizes (`agent/learn/network.py`, the env's `action_space`) stay as they are, so old models load. Look at everything that reads the button on its way: `agent/env/combat.py`, `agent/env/navigation.py`, `agent/policy/unstick.py`, `agent/env/observations.py`, the logging of inputs, `scripts/run_agent.py`.
2. **When to press** (heuristic, at the end of `act`, so that a dodge, a dash and a held special always go first):
   - boss rooms (`*_Boss*`) and mini-boss rooms: at a full gauge, with a foe that can be hurt and is in reach of that Call;
   - other combat rooms: at one pip or more, with at least two foes, or one Elite, near; not when the last foe is nearly dead;
   - with a shielding Call (Athena, Poseidon, Ares) also at any pip when his health is below a quarter and a blow is about to land;
   - never without a pip, twice for one gauge, or while a Call runs; tolerate a press that did not take.
3. **While a shielding Call runs** he should attack rather than dodge: enemy attacks can not hurt him. Keep walls, pits and lava checks. End this 0.4 s before the effect ends. Take the running time from the press and the drawn gauge going down, never from hidden values.
4. **Boon choice.** `_unused` no longer covers the Call and its passives. With no Call yet, rank Call boons under a first attack boon and Divine Dash, and level with or above the cast boons; order the gods by worth in a boss fight for a sword policy, with reasons. The Call passives count only once he owns a Call. Two Calls exclude each other: exchanges follow the existing rule.
5. **A report script** `scripts/call_report.py LOG...`: presses, pips spent, what the gauge did, foes near, and boss health lost during each Call. For the live check.
## Scope
May edit: `agent/env/actions.py`, `agent/env/combat.py`, `agent/env/navigation.py`, `agent/env/observations.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/macro/rules.py`, `agent/input/watchdog.py`, `scripts/call_report.py`, `scripts/run_agent.py`, `tests/`, this file (table and Report). Not the mod: if something needed is not exported, say so. Not AGENTS.md, STATUS.md, LOG.md, README.md.
## Hard rules that matter here
- Hard rule 5: the policy may use only what the screen shows. The gauge's pips are drawn; the raw points (`info.superMeter`) are not. Nothing from `info` may reach the policy.
- The mod and the game are not changed. No game assets or long script excerpts in the repo; no home paths, names or other personal details.
## Acceptance criteria
- New tests cover each rule in "When to press" and "While a shielding Call runs", the boon ranks, and that the learned policy's sizes did not change. They fail without the change.
- With no Call boon, behaviour is the same as before (a test).
- The whole suite and `python -m pyflakes scripts agent` pass.
- One commit or more on `fix/230-call`, not pushed.
## Report
Branch `fix/230-call-finish`, from Codex's unfinished draft (7c7fe7c9). Not pushed. **Never tried in the game.**

**Changes**
- `agent/env/actions.py`, `agent/env/combat.py`, `agent/env/observations.py`, `scripts/run_agent.py`: as in the draft. `CALL` is a sixth index only the heuristic returns; the action space and the network keep (9, 5, 8). The env drops the press if no pip is drawn any more. `HeuristicConfig.use_call` is off by default and on in live runs. `agent/env/navigation.py` and `agent/policy/unstick.py` needed no change: the press sets `reflex_movement`, so Unstick leaves its movement alone and the navigator is paused.
- `agent/input/watchdog.py`: as in the draft. A re-sync does not press the Call again; the policy looks at the gauge first.
- `agent/policy/heuristic.py`: the press, following the Call by its gauge, and the shield. Mostly rewritten, see below.
- `agent/macro/rules.py`: ranks. `scripts/call_report.py`: the draft's, with two unset variables fixed.
- `tests/test_call.py` (new), `tests/test_macro_rules.py`.

**Wrong in the draft, now fixed**
- Beside a boss he would never have pressed it with the live settings: the sword combo and the special in turn leave no decision free. He also never pressed while walking to an enemy along a route.
- Behind the shield the clocks of Theseus' spear, the bow Shades and the Splitters stood still, so they were wrong when it ended. They now run on, and dodges remembered from before the shield are forgotten.
- While the full Call is presented (HUD hidden) he went on pressing keys that do not count. He now waits.
- The time of a full Call was counted from the press, not from the first drain. (The first version of this report said that cost 1.2 s of the shield; in game time it is about 0.13 s.)
- Poseidon's surge was told to stand still at the boss, but it carries him on. It now always gets a heading clear of walls, pits and lava.
- With Smouldering Air he would have waited for a full gauge that can not come.

**The press rule** (as reworked)
- Whom it must reach: a foe that can be hurt, in view and within the Call's reach. Aphrodite 1,500, Artemis 1,000, Demeter 1,500 across (750 for one pip), Dionysus 600, Zeus and Poseidon 400, Athena and Ares 300. A wall in between rules out all but the first three. **Where there is a boss only the boss counts**, also while he is out of view.
- Boss and mini-boss rooms: at a full gauge.
- Boss fights, single pips by a forecast from the drawn pips and bars. G is what the gauge gained in this fight, L the share of the bosses' bars gone since he first saw them (equal weight a bar; Hades has two, and the refill of the first is how he knows the second began). From L = 0.15 on: gauge + 0.8 * G / L * share left. 0.15 and 0.8 are guesses.
  - It reaches a full gauge, or L is still below 0.15: he waits.
  - It falls short: Zeus, Dionysus, Artemis and Demeter press a pip. Athena, Ares and Poseidon keep theirs for a blow he can neither dash nor walk clear of, at any health. Aphrodite keeps hers.
  - 10% or less of all bars left, or his health below a quarter: any god, by the same reach.
- Other combat rooms: from one pip, with two such foes within 600 (or the Call's reach if that is less), or one Elite, unless it is the last foe in view and below 15% health. A bar that is not exported counts as full.
- Rescue (Athena, Poseidon, Ares; one pip; any room): below a quarter of his health, with a blow coming, when he has no dash ready or his walk does not leave the drawn attack within 0.3 s (one decision if it lands now). This replaces a walking dodge and breaks a combo. It never replaces a dash.
- Otherwise it comes last: dodges, dashes, a held special, a running combo, a cast and lava go first. A swing or special that would only start now gives way. Flurry Slash gives way at any moment. Never within 0.21 s of a dash's start, nor while a special roots him.
- One press per gauge. If it does not drain, he tries again after 0.6 s. If the env sent something else, the press is forgotten at once.
- The shield counts from the first drain seen until 0.4 s before its end, by the clock and by the gauge, whichever is earlier. Until then he attacks; during a surge, which allows no attack, he is steered into the boss. Lava is still left at once.
- Poseidon's surge needs a heading clear of walls, pits and lava, and takes the nearest one. Ares' has no speed of its own, so he may start it standing.
- **Exception, Smouldering Air:** the gauge never holds more than one pip and refills in about 5 s, so every god's pip is spent as soon as the boss is in reach, and there is no forecast. No other Call needs one: all have a pip version.

**Boon ranks** (a first attack boon goes above any Call on the menu, Divine Dash is 100, casts 56 at most)

| Band | Call | Why |
|---|---|---|
| 63 | Athena | 9 s unhurt with the sword going on |
| 62 | Aphrodite | 2,500 at once, seeks, bosses can be charmed |
| 61 | Ares | 6 s unhurt and up to 1,800, without the sword |
| 60 | Artemis | 1,000 before criticals, from far |
| 59 | Zeus | up to 1,800 beside the sword, only within 400 |
| 58 | Poseidon | 7.2 s unhurt, 250 a touch, hard to steer |
| 57 | Demeter | about 400 and Chill, for whoever stays in it |
| 56 | Dionysus | Hangover alone, 5 stacks at most |

The damage is a ceiling worked out from the data, not measured. Passives count only with one of these Calls: 55 the gauge that fills by itself (Smouldering Air too), 54 the one that starts part full, 53 faster charge, 52 Poseidon's longer surge (only with his own Call), 49 to 43 the rest. A Pom on the Call is 32, just under the cast's 34. Exchanges follow the existing rule.

**Checks** (after the rework)
- `python -m pytest -q tests`: 3953 passed, 210 skipped (they need recorded runs, which this worktree does not have). `python -m pyflakes scripts agent`: clean.
- 64 single faults put into the press, the forecast, the shield and the ranks, one at a time: each fails at least one test. In the first pass 14 of 66 did not. For 12 the tests were extended; the other two showed code that did nothing, which was removed.
- Real `_choose`, made-up scenes, one foe winding up beside him, a fifth of his health, Athena, one pip: with no dash ready he pressed in 1,000 of 1,000 threatened decisions, with a dash ready in 52 (948 dashes). These scenes were made to threaten him, so this is not a rate to expect in play.
- Without a Call boon: 600 made-up decisions are the same with `use_call` on and off, with the combo and the weave on. No recorded run was replayed.
- First version, without the change (504e46ad, with stubs): 83 tests fail. Not repeated after the rework.

**Only a live run can show**
- That the key works, and that the HUD hides and the gauge drains as the scripts say.
- How the surges steer; whether 95 is near enough for Ares.
- What the shield is worth. `scripts/call_report.py RUN` lists presses, pips, foes near and each boss's bar.

**To decide or noticed, not changed**
- A full gauge is slow: 1% of damage dealt is 100 dealt for one point, so about 10,000 damage, less by 60 points for each whole health bar lost. Leaving a room empties it. Meg has 4,400 health, Theseus and Asterius 23,000 together. Hence the forecast.
- A Call also breaks the stone he is petrified in (`ShoutScripts.lua`:114). Not used.
- The Call of the Hades keepsake is not known to the policy, so it is never pressed.
- The mod exports all that was needed.

## Review
Two reviews (Antigravity, a second Claude session): both "merge after fixes". Reworked on the same branch, with main (227 to 229) merged first.

**Taken**
- Only the boss counts where there is one.
- The rescue may replace a walking dodge, a combo and the pause between swings.
- `reflex_movement` with every press, so that neither wrapper turns or replaces it.
- A press that was not sent is forgotten at once.
- The full Call's wait in game time; one retry time of 0.6 s.
- No press within 0.21 s of a dash's start.
- Ares may start standing; Poseidon takes the nearest clear heading instead of giving up.
- The forecast for single pips, as the lead decided.
- Athena first; Smouldering Air ranks as a passive; Poseidon's longer surge only with his Call.
- A missing health bar counts as full; the swing's pause is restored when a starting special gives way.
- Tests for each gap the reviewer named.

**Not taken**
- Calls below Poseidon's dash boon: it shares band 56 with the casts, so no band lies below it and above them.
- Bosses weighted by their full health: the repo has no such table, so each bar counts the same. Theseus (9,000) and Asterius (14,000) are not equal, so the forecast is off by some while only one of them has been hurt.

**Open**
- 0.15, 0.8 and the 0.3 s of a walk are guesses. The walk rule does not know how far a wind-up has come, so he may press a little early.
- A boss who vanishes from the middle of the picture beside another one counts as dead until he is drawn again.
- The rescue waits for a special that is held. Whether the game would take the Call during the charge is not known.
- Nothing was tried in the game.

**Second reviews** of the rework, with main (231 to 233) merged in (Antigravity and a separate Claude session): both "merge after fixes"; neither found a state that sticks. Taken by the lead, each with a test, tested and not re-reviewed:
- Behind Athena's shield he swung at the front of Theseus' own shield for the whole Call (both). He now goes round it (231) as without the Call.
- A blow taken between the press and the first drain fills the gauge, so the shield was counted up to 0.3 s too long, or the Call pressed twice (both). The gauge is now followed up to its peak.
- At a full gauge he did not press against a blow he can not escape. He now does.
- Poseidon's checked way was thrown away when a timed step was due; a surge followed a boss out of the picture; the place of an unseen boss was kept up to date.
- Tests for the end of the wait while the Call is presented, for the shield's end by the clock, for a gauge that rises again, and the right name of Theseus' pose.
Without a Call boon: no difference in 124,698 decisions (the Claude reviewer, over the tests' observations and made-up scenes).

## Live check
`scripts/call_report.py RUN`. First session with a Call boon taken: every press drains the gauge. Then over 10 presses: pass if at least 9 take effect, none is pressed twice for one gauge, and he loses no HP while the policy counts on the shield; put the ranks back to last if fewer than 6 take, or if he loses HP behind the shield in 3 of them. Judge the worth by the bosses' bars lost during each Call.
