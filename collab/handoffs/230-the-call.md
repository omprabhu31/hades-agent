# 230: The Call
Status: OPEN
Owner: Codex (implementation); lead: Claude
## Goal
The agent uses a god's Call as a player does: it takes a Call boon when a good one is offered and spends the gauge well, above all in boss fights.
## Context
No action presses the Call today (`agent/env/actions.py`), so `agent/macro/rules.py` ranks Call boons last (`_unused`). C_Boss01 has been lost four times out of four with too little damage and too many hits. From the game's scripts (`ShoutScripts.lua`, `Combat.lua:1940`, `HeroData.lua:11`, `TraitData.lua`):
- The gauge holds 100. A pip costs 25 (Artemis 20). Damage dealt fills it by 1% (over 60 a hit only the square root of the rest counts), damage taken by 60 for a whole health bar. It does not fill while a Call runs. Leaving a room empties it (`RoomManager.lua:4995`) and it drains once a fight is over, so nothing carries over.
- A press spends one pip; at a full gauge it spends all of it, for the greater effect. That lasts 6 times as long (Ares 5, Demeter 2) for 4 times the price.

| God | One pip | Full gauge |
|---|---|---|
| Aphrodite | charms one foe for 5 s (check bosses) | 2,500 damage, seeks |
| Athena | 1.5 s shielded, deflects | 9 s |
| Poseidon | 1.2 s surge, unharmed, rams | 7.2 s |
| Ares | 1.2 s Blade Rift, unharmed | 6 s |
| Zeus | 1.5 s of bolts within 400, 50 each, about 4 a second | 9 s |
| Dionysus | 1.5 s of fog within 600 | 9 s |
| Artemis | 1 seeking arrow | 10 arrows |
| Demeter | 5 s of winter around him | 10 s |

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
