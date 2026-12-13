# hades-agent

An agent that learns to play [Hades](https://www.supergiantgames.com/games/hades/) (Supergiant Games) on macOS. The aim is to beat the final boss at Heat 0, without God Mode, playing through the keyboard and mouse with only the information a human player can see on screen.

This is a hobby project. It is not affiliated with or endorsed by Supergiant Games, and it needs your own copy of the game.

## Status (13 December 2026)

**The agent clears Tartarus regularly and has now beaten all three Furies (Megaera, Alecto and Tisiphone). It has reached the Asphodel mini-boss, but has not yet got past Asphodel.** It plays full escape attempts on its own: it fights, picks boons and hammers, clicks through dialogue, collects rewards, buys from Charon's shop, chooses doors, and between attempts walks through the House of Hades to buy Mirror of Night upgrades, give gifts and equip keepsakes.

Megaera was first beaten on 29 November 2026; Alecto and Tisiphone on 7 December 2026 (all at Heat 0, normal speed, no God Mode).

| Milestone | State |
|---|---|
| Read the game state (visible information only) | Done |
| Drive the game with synthetic keyboard and mouse | Done |
| Play rooms, boons, doors, dialogue, the House, unattended | Done |
| Permanent upgrades: Mirror of Night, Nectar gifts, keepsakes | Done |
| Buy from Charon's shop | Done (verified in the game) |
| Record every run (parameters, metrics, clips) | Done |
| Clear Tartarus, beat Megaera | Done (2 of 2 in the latest session) |
| Beat Alecto and Tisiphone (the other Furies) | Done (latest session: Alecto 1 of 2, Tisiphone 2 of 3) |
| Clear Asphodel, Elysium and the Styx | Not yet (deepest: the Asphodel mini-boss, depth 20) |
| Learning pipeline (behaviour cloning, then PPO) | Built; matched the hand-written policy, no reliable gain yet |
| Beat Hades at Heat 0 | Not yet |

### Latest results (live session, 12 December 2026)

Hand-written policy, normal game speed, Heat 0, no God Mode, one batch of about two hours. Counts are rooms as the batch logs them.

| Rooms | Cleared | Deaths | Fury fights won | Deepest |
|---|---|---|---|---|
| 116 | 106 (91%) | 10 | 5 of 7 (Megaera 2 of 2, Alecto 1 of 2, Tisiphone 2 of 3) | depth 19 |

The lost Tisiphone fight ended with her 19 HP from death, after a slow fight with a weak boon build in which she fired many rings of slow orbs.

Recent fixes, each checked offline against recorded fights and reviewed by two other agents:

- **Tisiphone's whip**: the agent steps off the line of her drawn whip charge. Whip damage in her fights fell from about 120-130 per fight (7 December) to 8 in the one fight on 12 December.
- **Fury lightning**: the agent walks or dashes out of drawn lightning circles. Lightning damage across the Fury fights fell from 825 to 24 between the 7 and 12 December sessions.
- **Stuck at an edge**: when the agent cannot match the hero's position to the room map, it no longer keeps pressing into a wall it has already failed to move through. Edge-stall damage in Tisiphone fights fell from 20 to 10 or less.
- **Tisiphone's ring of orbs**: the agent's model of the orbs now turns the way the game data says, which cuts recorded ring hits the model called safe from 51 to 32 of 66. Not yet tested in the game.

### What is being worked on next

1. **Tisiphone's ring**: a live check of the new orb model, then the remaining gaps (orbs that arrive later than modelled, and safe-looking gaps between orbs far from her), and attacking more while a ring is in flight.
2. **Fury whip follow-ups**: dodging the second whip lash when its pose is on screen only briefly.
3. **Asphodel**: its enemies, lava and mini-bosses.
4. **Retrain the learned policies** on games from the improved hand-written policy, then compare them live.

## Scope

The first goal is to beat the game end to end. That includes the permanent boosts a player builds up between runs, such as Mirror of Night upgrades, because they make escapes far more winnable. Eventually the agent should do everything a player can do: talk to characters and give gifts, complete side quests (the Fated List), unlock every weapon and aspect, fish, fill the Codex, raise the Heat, and see the story through. `docs/plan.md` has the staged roadmap.

## How it works

```
Hades (macOS build, one instance)
  │  mod/AgentBridge.lua: read-only Lua mod, ~20 observations per second of game time
  │     game → Python: JSON lines on the game's stdout
  │     Python → game: a small command file the mod polls (only "speed", "interval" and "ping")
  ▼
agent/bridge   parse the stream, attach to the running game, send commands
agent/input    Quartz keyboard and mouse events, with safety stops (STOP file, human mouse movement)
agent/env      Gymnasium environment: one episode is one combat chamber
agent/policy   hand-written baseline (+ an "unstick" wrapper for walls and pots)
agent/macro    everything outside combat: boons, dialogue, pickups, doors, the House route
agent/learn    behaviour cloning and PPO (PyTorch, Apple Silicon MPS)
agent/runs.py  per-run records: parameters, code snapshot, metrics, screen-recorded clips
```

**Visible information only.** The mod passes the policy only what a human can see:

- positions;
- health bars as fractions;
- the HUD numbers, and only while the HUD is shown;
- door reward icons, and only once the doors are lit;
- the boon cards on screen;
- shop items, their prices and the "use" prompt, as drawn;
- attack warnings that are drawn on the floor, such as Megaera's lightning.

Exact enemy health, unrevealed rewards and similar hidden values are used only to compute rewards and metrics, never as policy input. This is tested.

**Game speed.** Training runs use a faster game speed: 3.0 gives about 2.3x real time. Evaluations always run at 1.0.

## Running it

Requirements: macOS on Apple Silicon with Rosetta 2, your own copy of Hades (Steam), conda, ffmpeg, and Accessibility and Screen Recording permission for the terminal. The agent takes over the keyboard and mouse while it plays.

```bash
conda env create -f environment.yml          # env "hades"
mod/install.sh                                # install the bridge (reversible: mod/uninstall.sh)
python -m scripts.run_game --session s1 --obs-every 1 &   # launch the single game instance
# load a spare save slot in the game, then:
python -m scripts.run_agent --runs 3 --rooms 80 --max-minutes 20 --name my-run
python -m scripts.make_report                 # runs/report.html: comparison table and clips
python -m scripts.quit_game                   # always quit through the game menus
```

Learned policies: `scripts/train_bc.py`, `scripts/train_ppo.py` and `scripts/eval_policy.py`. Checks: `python -m pytest -q tests` (over 1,000 tests) and `python -m pyflakes scripts agent`.

Use a spare save slot. The mod never changes gameplay, and `mod/uninstall.sh` restores the original game script.

## Notes

- `docs/plan.md` has the plan and known gaps. `collab/STATUS.md` has the detailed status and how to resume.
- `docs/game_state_reference.md` documents where each piece of on-screen state lives in the game's Lua scripts. It quotes short excerpts for reference. The game and its scripts are © Supergiant Games.
- Built with several AI coding agents working together: Claude Code leads; Codex, Grok and Antigravity implement and review, and every fix is reviewed and signed off by two agents other than its author. Briefs and reviews are in `collab/`.
