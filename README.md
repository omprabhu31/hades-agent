# hades-agent

An agent that learns to play [Hades](https://www.supergiantgames.com/games/hades/) (Supergiant Games) on macOS. The aim is to beat the final boss at Heat 0, without God Mode, playing through the keyboard and mouse with only the information a human player can see on screen.

This is a hobby project. It is not affiliated with or endorsed by Supergiant Games, and it needs your own copy of the game.

## Status (4 December 2026)

**The agent now clears Tartarus regularly and has beaten Megaera, the first boss, several times. It has reached the Asphodel mini-boss, but has not yet beaten the other two Furies or got past Asphodel.** It plays full escape attempts on its own: it fights, picks boons and hammers, clicks through dialogue, collects rewards, buys from Charon's shop, chooses doors, and between attempts walks through the House of Hades to buy Mirror of Night upgrades, give gifts and equip keepsakes.

Megaera was first beaten on 29 November 2026 (Heat 0, normal speed, no God Mode).

| Milestone | State |
|---|---|
| Read the game state (visible information only) | Done |
| Drive the game with synthetic keyboard and mouse | Done |
| Play rooms, boons, doors, dialogue, the House, unattended | Done |
| Permanent upgrades: Mirror of Night, Nectar gifts, keepsakes | Done |
| Buy from Charon's shop | Done (verified in the game) |
| Record every run (parameters, metrics, clips) | Done |
| Clear Tartarus, beat Megaera | Done (5 of 8 attempts in the latest session) |
| Beat Alecto and Tisiphone (the other Furies) | Not yet |
| Clear Asphodel, Elysium and the Styx | Not yet (deepest: the Asphodel mini-boss, depth 20) |
| Learning pipeline (behaviour cloning, then PPO) | Running; matches the hand-written policy, no reliable gain yet |
| Beat Hades at Heat 0 | Not yet |

### Latest results (live session, 4 December 2026)

Hand-written policy, normal game speed, Heat 0, no God Mode, over several batches while fixes were merged. Combat chambers only; the easy opening chamber is excluded.

| Batch | Chambers | Cleared | Deaths | Cut off by the time limit | Fury fights won | Deepest |
|---|---|---|---|---|---|---|
| Whole session | 140 | 126 (90%) | 11 | 3 | 5 of 10 | depth 20 (Asphodel mini-boss) |
| Final batch, all fixes merged | 44 | 40 (91%) | 4 | 0 | 2 of 4 (Megaera 2 of 2) | depth 20 |

In the final batch the agent beat Megaera in both runs that reached her and bought goods from Charon at both shop visits. It lost once each to Alecto and Tisiphone; the Tisiphone attempt started on 12 HP.

Fixes made during this session: longer time limits in boss and mini-boss rooms (one mini-boss fight was being cut off), walking up to each shop item until its own "use" prompt shows, handling the Tartarus crushers and Asphodel lava, walking right up to doors, and passing Megaera's drawn lightning warnings to the agent.

Earlier comparison of policies (28 November 2026, 32 chambers each): hand-written 91% cleared, behaviour cloning 88%, PPO started from the cloned policy 91%. These are within noise of each other.

### What is being worked on next

1. **Retrain the learned policies** on games from the improved hand-written policy, then compare them live over at least 30 chambers each.
2. **Alecto and Tisiphone**, the other two Furies at the end of Tartarus.
3. **Asphodel**: its enemies, lava and mini-bosses.
4. Smaller items: making the clean-quit script confirm that the pause menu opened, and a detour fallback for narrow corridors.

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
