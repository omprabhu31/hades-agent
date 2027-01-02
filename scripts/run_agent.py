"""Play rooms end to end on the already-running game: combat + macro.

Attaches to the single Hades instance started by scripts/run_game.py
(use --obs-every 1), so it never launches or kills the game. Loop:
  combat active      -> one HadesCombatEnv episode driven by the heuristic
  boon menu open     -> pick a card
  pickups in room    -> collect them
  lit exit door      -> walk through it
  Temple of Styx     -> log the arrival, then wings, sack, Cerberus, last door
  run won            -> log it, close the run screen, walk out to the surface
  House              -> service gifts, Mirror, Contractor and rack before the next run
Episodes go to runs/<stamp>-<name>/episodes.jsonl with config and git state.

Usage: python -m scripts.run_agent [--rooms N] [--speed S]
Speed other than 1.0 is for training only (AGENTS.md rule 6).
"""
import argparse
import gc
import json
import math
import subprocess
import time
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone

from agent.bridge import LogTailBridge, running_game_pids
from agent.env import CombatConfig, HadesCombatEnv, RewardConfig
from agent.env.observations import WEAPON_NAMES
from agent.env.combat import (
    DEATH_DEFIANCE_GRACE_S, EnemyProgress, death_defiance_pending, hero_damage, step_limit,
)
from agent.input import Action, Controller
from agent.input.controller import InputOverride, InputStopped
from agent.input.quartz import (FocusUnavailable, GameWindowNotFound, QuartzBackend, focus_game, hid_idle_seconds,
                                open_system_prompt)
from agent.input.watchdog import CombatInputWatchdog
from agent.macro import characters, fated_list, planner, styx
from agent.macro.broker import HALL, MARKET, broker_budget, buy_titan_blood
from agent.macro.contractor import buy_work_orders
from agent.macro.fishing import LOUNGE_TRIES, fish, fishing_spot, leave_lounge, lounge_way_out, turn_in_fish
from agent.macro.driver import TALK_RING_MOVED, Macro, collectable_pickups, is_ware
from agent.macro.house import DUSTER, SPEARPOINT, equip_keepsake, gift_nectar
from agent.macro.house_company import NECTAR_RESERVE, HallCompany, advance_hall_dialogue, company_due
from agent.macro.hades_bedroom import HADES_BEDROOM, enter as enter_hades_bedroom, look_at_portrait, wait_for_exit
from agent.macro.house_route import HouseVisits, HudWait, gift_done, hall_way, mirror_done, rack_done, ready_for_action
from agent.macro.mirror import spend_darkness
from agent.macro.run_gifts import STORY_GIFT_ROOMS, RunGifts
from agent.macro import codex_page
from agent.macro.sword_aspect import MAX_RANK, aspect_pedestal, buy_sword_ranks
from agent.macro.well import SEEK_SECONDS as WELL_SEEK_S, VISIT_SECONDS as WELL_VISIT_S, buy_at_well, may_visit, seek_well, well_target
from agent.macro.weapons import (
    ASPECT_SCREEN, COURTYARD, RAIL, SWORD, next_unlock, pedestal_closed, remaining_weapon_keys, restore_sword,
    restore_weapon, sword_ready, unlock_weapon, weapon_ready,
)
from agent.policy import HeuristicConfig, HeuristicPolicy, UnstickConfig, UnstickPolicy
from agent.runs import ClipError, RunRecorder
from scripts.stall_recovery import return_to_house, still_in_run


HOUSE_WALK_S = 60.0  # one try at a House door, all its waypoints together
MAX_ERRANDS = 2
HOUSE_ROUTE = {HADES_BEDROOM: HALL, HALL: "DeathAreaBedroom",
               "DeathAreaBedroom": "RoomPreRun", "RoomPreRun": "run"}


def house_waypoints(house_map, target, hx, hy, ex, ey):
    """Points to visit, in order, before the exit: only the Great Hall has furniture in the way."""
    return hall_way((hx, hy), (ex, ey)) if house_map == HALL else []


class EpisodeMetrics:
    """Damage dealt/taken, kills and game time from the bridge's hidden info
    (used for measurement only, never as policy input)."""

    def __init__(self, msg, enemy_progress=None):
        self.f0 = msg.frame
        self.frame = msg.frame
        info = msg.data.get("info") or {}
        self.ledger = info
        self.enemies = enemy_progress if enemy_progress is not None else EnemyProgress(info)
        room = (msg.data.get("obs") or {}).get("room") or {}
        self.room = room.get("name"), room.get("depth")
        self.dealt = self.taken = 0.0
        self.kills = 0

    def update(self, msg):
        if msg is None or msg.frame <= self.frame:
            return
        self.frame = msg.frame
        ledger = msg.data.get("info") or {}
        room = (msg.data.get("obs") or {}).get("room") or {}
        room_key = room.get("name"), room.get("depth")
        if all(old is None or new is None or old == new for old, new in zip(self.room, room_key)):
            damage, kills = self.enemies.update(ledger)
            self.dealt += damage
            self.kills += kills
        self.taken += hero_damage(self.ledger, ledger)[0]
        self.ledger = ledger

    def as_dict(self):
        return {"damage_dealt": round(self.dealt, 1), "damage_taken": round(self.taken, 1),
                "kills": self.kills, "game_seconds": round((self.frame - self.f0) * 0.05, 2)}


MAX_STALL_GIVE_UPS = 3
MAX_STYX_TRUNCATIONS = 6  # truncated fights in a row in one Temple room; elsewhere two end the run
MAX_FOUNTAIN_RETRIES = 3  # further presses on the sack room's fountain while its exit stays shut
PACT_START_CLICKS = 6  # per visit to the courtyard, however often the menu opens
# Hard limits per visit to a Temple or surface room, fights not counted. Unlike
# the stall watchdog nothing on the screen starts them again: a talk that opens
# for ever kept that one quiet (278 talks in 500 s, review of 236).
STYX_VISIT_S = 600.0
ROAD_END_NEAR = 60.0  # units from the last point of the surface road: he has walked it
PEACE_WAIT_S = 45.0  # no fight in Hades' room by then: look for him, as in a story room
BOAT_ROOM_S = 360.0  # per credits map, including any dialogue and transitions
MAX_DOOR_FAILURES = 6  # per room, before the run stops itself
NPC_SETTLES_S = 0.5  # a character who has moved stands so long before he is approached again
MAX_STORY_APPROACHES = 12  # character approaches per locked story or fought room before the run stops itself
CHARACTER_SEARCH_S = 90.0
CHARACTER_SEARCH_TRIES = 12  # reached viewpoints
CHARACTER_SEARCH_REFUSALS = 24  # a rejected route spends two, a cut-short leg spends one
CHARACTER_TALK_RESERVE_S = 36.0
CHARACTER_LOCK_SETTLE_S = 2.0  # let the ordinary clear animation reveal its reward first
STORY_LAST_LOOK_S = 2.0  # after the last of them, before the escape is given up
DOOR_IDLE_RETRY_S = 2.0  # fresh, stationary room observations after a door press
DOOR_EXIT_MOVE = 5.0  # world units, above small position changes while settling
DOOR_PRESS_WAIT_S = 15.0  # full wait when there is no early refusal evidence
DOOR_REFUSAL_STOP_S = MAX_DOOR_FAILURES * DOOR_PRESS_WAIT_S  # preserve the old 90 s window
REUNION_WAIT_S = 30.0  # in the Hall after the boat, for the family's dialogue to open
HALL_TALK_GRACE_S = 10.0  # no click could be sent in a dialogue of the Hall for so long: the usual clicks
HADES_OUTRO_WAIT_S = 60.0  # the narrated outro (about 33 s) and the death (about 13 s) before the House
DOOR_LOAD_WAIT_S = 60.0  # once a LoadScreen shows, wait this long for the next room before carrying on
CLIP_FAILED = 4  # exit status: a run that requires clips (evaluation, PPO) has an episode without a good one
INPUT_LOST = 5  # exit status: combat input stayed unanswered after re-sync and refocus; the game is left open
# Out of combat, a room stalls after this long without progress (live 2026-11-27:
# 13 minutes walking for one unreachable pickup in A_Combat08A).
ROOM_STALL_S = 240.0
# One door walk may use this much of that window, so a room whose door walk
# fails gets several tries with the macro's retry strategies before the stall
# guard (live070b: three full-length tries used all 240 s in A_Combat11).
DOOR_ATTEMPT_S = ROOM_STALL_S / 4
DIALOG_CLICKS_BEFORE_CHOICE = 6
DIALOG_TOP_CHOICE = (960, 813)  # 1920x1080 UI: the first option of a three-choice dialogue (live probe)
DIALOG_SECOND_CHOICE = (960, 873)  # the options are 60 apart (Narrative.lua:651-697)
PATROCLUS_ROOM = "C_Story01"
# Close a Store opened outside the Well macro, or left open after its retries.
# Live 2026-11-28 a Well stayed open for 240 s while the loop pressed interact.
# The Pool of Purging after Meg
# (SellTraitMenu) and the House Broker (Market, when outside its purchase
# handler) take Cancel the same way. Close an accidentally opened regional
# keepsake rack the same way (AwardMenuScripts.lua).
CLOSE_SCREENS = frozenset({"Store", "SellTraitMenu", "Market", "AwardMenu"})
SWORD_RECOVERY_S = 90.0  # how long to try for the sword in the courtyard before the run stops
WEAPON_CHOICE_S = 45.0  # how long to try for another chosen weapon before he takes the sword
CLOSE_SETTLE_FRAMES = 10  # 0.5 s: a frame this soon after an Esc may predate it (review: a second Esc pauses)
MAX_CLOSE_RETRIES = 10    # Esc sent to a shop that never closed, before the run stops
MAX_SHOP_REOPENINGS = 5   # reopenings allowed in one room visit; the next one ends the run


def dialog_choice(room_name: str | None, last_stands: int | None) -> tuple[int, int]:
    """Where to click when a character offers a choice.

    The first offer is right for Sisyphus (healing) and Eurydice (rarer boons).
    Patroclus's first refills Death Defiance, his second heals 30% at each of
    the next five doors (NPCData.lua:909-944): with two or more Defiances left
    the second is worth more (handoff 264)."""
    if room_name == PATROCLUS_ROOM and last_stands is not None and last_stands >= 2:
        return DIALOG_SECOND_CHOICE
    return DIALOG_TOP_CHOICE


def overlay_response(screens) -> str:
    """How the run loop answers an open overlay: 'dialog' (click the text box
    or a choice), 'close' (Esc), 'book' (the Codex, left open by an
    interruption), 'wait' or 'interact'."""
    screens = set(screens or ())
    if "Dialog" in screens:
        return "dialog"
    if screens & CLOSE_SCREENS:
        return "close"
    if "BiomePresentation" in screens:
        return "wait"
    if codex_page.SCREEN in screens:
        return "book"
    return "interact"

SWORD_ARMS = ("tap", "weave")  # handoff 218


def policy_episode(policy, *, prepare_geometry=None, sword_trial=None, correction=None):
    """Default combat episode: step the env with a policy acting on raw_obs.

    An episode function receives (env, obs, info, after_step) right after
    env.reset(), must call after_step(info) after every env.step(), and
    returns (final_info, total_return, steps). PPO training plugs in its own
    function here (it can collect transitions and update between episodes).

    `sword_trial` changes how he uses the sword from room to room (SWORD_ARMS
    in turn, from the arm of this number on), so one session holds both arms
    with the same runs and builds. Whatever starts an episode anew in the same
    room, the arm stays. `initial["sword_arm"]` and every step's info name it,
    so an interrupted episode has it too (handoff 218).
    """
    visit = place = None

    def run(env, obs, info, after_step, *, max_steps=None):
        nonlocal visit, place
        reset = getattr(policy, "retry_room", policy.reset) if info.get("retry_room") else policy.reset
        reset()
        if sword_trial is not None:
            # `retry_room` is also set by a pause before a new room's first decision.
            room = info["raw_obs"].get("room") or {}
            here = room.get("name"), room.get("depth")
            visit = sword_trial if visit is None else visit + (here != place)
            place = here
            info["sword_arm"] = arm = SWORD_ARMS[visit % len(SWORD_ARMS)]
            policy.base.nova_weave = arm == "weave"
        configure_bank_pulses = getattr(policy, "configure_bank_pulses", None)
        if configure_bank_pulses is not None:
            configure_bank_pulses(getattr(env, "bank_pulse_guard", None))
        if prepare_geometry is not None:
            prepare_geometry(info["raw_obs"])
        if correction is not None:
            correction.begin(env, info["raw_obs"], info["arm"], info.get("episode"))
        total, steps, reroutes, paused = 0.0, 0, 0, 0
        try:
            while True:
                proposed = action = policy.act(info["raw_obs"])
                env.escape_reason = getattr(policy, "escape_reason", None)
                if getattr(policy, "stuck_recovery", False):
                    # Same route reset a room retry gets from env.reset.
                    reset_navigation = getattr(env, "reset_navigation", None)
                    if reset_navigation is not None:
                        reset_navigation()
                # A dodge or hazard escape steers itself; navigation must not
                # re-route it (review). The heuristic hears what was applied.
                env.approach_pulse = bool(getattr(policy, "approach_pulse", False))
                env.short_bank_pulse = bool(getattr(policy, "short_bank_pulse", False))
                env.bank_guard_limit = getattr(policy, "bank_pulse_guard", None)
                env.navigation_paused = bool(getattr(policy, "reflex_movement", False))
                env.known_enemies = getattr(policy, "known_enemies", None)
                env.cast_aim = getattr(getattr(policy, "base", policy), "cast_aim", None)
                env.guarded_spawn_wait = bool(getattr(policy, "guarded_spawn_wait", False))
                env.wading = getattr(policy, "wading", 0)
                env.spawn_wait_ranged_clear = getattr(policy, "spawn_wait_ranged_clear", None)
                if correction is not None:
                    action, direct_walk = correction.choose(info["raw_obs"], policy, proposed)
                    if action[1] != proposed[1]:
                        env.cast_aim = None
                    if direct_walk:
                        env.navigation_paused = True
                obs, r, term, trunc, info = env.step(action)
                if correction is not None:
                    r = correction.observe(env, info, r)
                reroutes += bool(info.get("rerouted"))
                paused += env.navigation_paused
                info["navigation"] = {"rerouted_steps": reroutes, "paused_steps": paused}
                if sword_trial is not None:
                    info["sword_arm"] = arm
                applied = info.get("applied_action")
                note = getattr(policy, "note_applied_movement", None)
                if note is not None and applied is not None:
                    note(applied[0])
                note = getattr(policy, "note_applied_button", None)
                if note is not None and applied is not None and int(applied[1]) != int(proposed[1]):
                    if correction is not None and int(action[1]) != int(proposed[1]):
                        note(applied[1], learner_override=True)
                    else:
                        note(applied[1])
                after_step(info)
                total += r
                steps += 1
                if term or trunc:
                    return info, total, steps
                if steps == max_steps:
                    env.close()  # a capped rescue ends mid-room: release like a truncation
                    return {**info, "outcome": "step_limit"}, total, steps
        finally:
            # The env outlives this episode: a rescue's reflex or approach flag
            # must not steer the next learned episode's navigation (review 055).
            env.approach_pulse = False
            env.short_bank_pulse = False
            env.bank_guard_limit = None
            env.navigation_paused = False
            env.known_enemies = None
            env.cast_aim = None
            env.guarded_spawn_wait = False
            env.wading = 0
            env.spawn_wait_ranged_clear = None
    return run


def _positive_duration(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("duration must be positive and finite")
    return seconds


def add_pause_arguments(parser):
    parser.add_argument("--resume-idle-s", type=_positive_duration, default=20.0,
                        help="seconds of Mac input idleness before resuming")
    parser.add_argument("--max-pause-minutes", type=_positive_duration, default=30.0,
                        help="total interruption time allowed during the run")


def main(argv=None, *, policy=None, policy_name=None, episode_fn=None,
         extra_meta=None, extra_configs=None, on_episode_end=None, require_clips: bool = False,
         correction=None, reward_config=None, prepare_run=None) -> int:
    """Macro loop. Callers (eval, PPO) may inject a policy or a whole
    episode function, extra run metadata/configs, and a per-episode callback
    on_episode_end(record, recorder). Defaults reproduce the heuristic run."""
    p = argparse.ArgumentParser()
    p.add_argument("--rooms", type=int, default=3, help="stop after this many rooms left")
    p.add_argument("--runs", type=int, default=0, help="new runs to start from the House")
    p.add_argument("--save-slot", type=int, choices=(2, 3, 4), default=2,
                   help="training save slot already in use, reloaded after stall recovery (default: 2)")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--max-minutes", type=float, default=10.0)
    add_pause_arguments(p)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--name", default="heuristic")
    p.add_argument("--no-clips", action="store_true")
    p.add_argument("--no-fishing", action="store_true", help="skip the rod, fishing spots and the House chef")
    p.add_argument("--no-codex", action="store_true", help="do not open the Codex beside a story character")
    p.add_argument("--no-run-gifts", action="store_true", help="skip Nectar gifts during an escape attempt")
    p.add_argument("--max-episodes", type=int, default=0, help="stop after this many combat episodes (0 = no limit)")
    p.add_argument("--whiff-penalty", type=float, default=0.0,
                   help="reward cost per attack with no enemy damage within 0.5 s (0 = off)")
    p.add_argument("--revive-penalty", type=float, default=RewardConfig().revive_penalty,
                   help="reward cost per Death Defiance spent")
    p.add_argument("--last-revive-penalty", type=float, default=RewardConfig().last_revive_penalty,
                   help="additional reward cost for spending the last Death Defiance")
    p.add_argument("--trap-penalty", type=float, default=0.0,
                   help="extra reward cost per HP lost to traps and other Neutral sources (0 = off)")
    p.add_argument("--dash-penalty", type=float, default=0.0, help="reward cost per dash (0 = off)")
    p.add_argument("--sword-combo", action="store_true", help="chain safe sword attacks")
    p.add_argument("--nova-weave", action="store_true", help="the special between sword swings (handoff 218)")
    p.add_argument("--sword-trial", action="store_true",
                   help="taps and the weave from room to room in turn, to compare them (handoff 218)")
    p.add_argument("--use-special", action="store_true", help="enable sword Nova")
    p.add_argument("--weapon", choices=WEAPON_NAMES, default=SWORD,
                   help="weapon in hand for every escape; the sword if it cannot be had (default: SwordWeapon)")
    a = p.parse_args(argv)
    if prepare_run is not None:
        extra_meta = {**(extra_meta or {}), **prepare_run(a)}

    bridge = LogTailBridge()
    if bridge.policy_obs() is None:
        raise SystemExit("no observations: start scripts.run_game --obs-every 1 first")
    combat_cfg = CombatConfig(reset_timeout=5.0, game_speed=a.speed,
                              reward=reward_config or RewardConfig(whiff_penalty=a.whiff_penalty, neutral_hp_penalty=a.trap_penalty,
                                                  revive_penalty=a.revive_penalty,
                                                  last_revive_penalty=a.last_revive_penalty,
                                                  dash_penalty=a.dash_penalty))
    policy_cfg = HeuristicConfig(sword_combo=a.sword_combo, nova_weave=a.nova_weave,
                                 use_special=a.use_special, use_call=True,
                                 **({"weapon": a.weapon} if a.weapon != SWORD else {}))
    freeze_geometry = policy is None and episode_fn is None and gc.get_freeze_count() == 0
    geometry_frozen = False

    def prepare_geometry(obs):
        nonlocal geometry_frozen
        if not geometry_frozen and planner.load((obs.get("room") or {}).get("name")) is not None:
            # Keep the long-lived startup heap out of full collections while
            # normal GC continues to reclaim allocations from each decision.
            gc.collect()
            gc.freeze()
            geometry_frozen = True

    if policy is None and episode_fn is None:
        policy = UnstickPolicy(HeuristicPolicy(policy_cfg), UnstickConfig())
        policy_name = "heuristic+unstick"
        configs = {"policy": asdict(policy_cfg), "unstick": asdict(UnstickConfig())}
        rescue_fn = (policy_episode(UnstickPolicy(HeuristicPolicy(policy_cfg), UnstickConfig()))
                     if correction is not None else None)
        if correction is not None:
            policy_name = "residual-ppo"
    else:
        rescue_fn = policy_episode(UnstickPolicy(HeuristicPolicy(policy_cfg), UnstickConfig()))
        configs = {"rescue": {"policy": asdict(policy_cfg), "unstick": asdict(UnstickConfig())}}
    if episode_fn is None:
        episode_fn = policy_episode(policy, prepare_geometry=prepare_geometry if freeze_geometry else None,
                                    sword_trial=a.seed if a.sword_trial and policy_name == "heuristic+unstick" else None,
                                    correction=correction)
    configs = {"combat": asdict(combat_cfg), **configs, **(extra_configs or {})}
    rec = RunRecorder(a.name, args={**vars(a), "policy": policy_name or "custom", **(extra_meta or {})},
                      configs=configs, seed=a.seed, bridge_log=str(bridge.path), clips=not a.no_clips)
    if correction is not None:
        correction.recorder = rec
    rec.require_clips = require_clips and not a.no_clips  # evaluation and PPO, from the start (review)
    print("run dir", rec.dir, flush=True)

    walking: dict = {}
    try:
        options = {"arm_for_visit": correction.arm, "on_rescue_end": correction.rescue_end} if correction is not None else {}
        status = _loop(a, bridge, rec, combat_cfg, episode_fn, on_episode_end, walking, rescue_fn=rescue_fn, **options)
    except ClipError as e:
        # A broken room clip in a run that requires clips: stop, clean up,
        # and report it as such (review: it escaped as an exception).
        print("room clip broken:", e, flush=True)
        status = CLIP_FAILED
    except (PauseStopped, GameWindowNotFound) as e:
        print(e, flush=True)
        status = INPUT_LOST
    finally:
        if geometry_frozen:
            gc.unfreeze()
        try:
            _log_walk_latency(rec, walking.get("macro"))  # also on a stop or Ctrl-C (review)
        except Exception:  # noqa: BLE001 - evidence logging must never block the cleanup below (review)
            pass
        finally:
            # Always: stop any clip, and never leave the game sped up (rule 6),
            # even if the clip's stop is interrupted (review).
            try:
                rec.close()
            finally:
                if a.speed != 1.0 or walking.get("pause_speed_pending"):
                    try:
                        if running_game_pids():
                            bridge.command("speed", value=1.0, timeout=5.0)
                    except Exception as e:  # game may already be gone
                        print("could not restore speed 1.0:", e, flush=True)
    broken = rec.broken_episode_clips() if rec.require_clips else []
    if broken:
        # Evaluation and PPO need a clip of every episode: a run whose last
        # clip broke while finishing is not a success (review).
        print("episode clips broken:", broken, flush=True)
        return CLIP_FAILED
    return status


def _house_log(rec, runs_started, **fields) -> None:
    """Append one House action to the run record."""
    _run_log(rec, "house", runs_started=runs_started, **fields)


def _boon_menu_closed(obs: dict) -> bool:
    return (bool(obs) and obs.get("screen") != "PauseScreen" and not obs.get("boonMenu")
            and "BoonMenu" not in (obs.get("screens") or ()))


def _run_log(rec, name, **fields) -> None:
    with open(rec.dir / f"{name}.jsonl", "a") as f:
        f.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(), **fields}, default=list) + "\n")


def _log_walk_latency(rec, macro) -> None:
    """Log walk_to's press-to-first-movement delays (confirmed steps from
    rest) as evidence for its SETTLE_LATENCY bound."""
    samples = getattr(macro, "press_latency", None)
    samples = sorted(samples) if isinstance(samples, list) else []
    if not samples:
        return
    q = {f"p{int(k * 100)}": samples[min(len(samples) - 1, int(k * len(samples)))] for k in (0.5, 0.9, 0.99)}
    try:
        _run_log(rec, "walk_latency", n=len(samples), max=samples[-1], **q)
    except OSError as e:  # never let evidence logging hide the run's own exit
        print("could not log walk latency:", e, flush=True)
    print("walk press-to-motion latency", len(samples), q, "max", samples[-1], flush=True)


def _refocus(backend, env, macro, check_stop=None) -> dict:
    """The input watchdog's second recovery step: re-activate Hades, then
    point input at the window macOS now reports and update the sizes used to
    aim, in case the game recreated or resized its window. Raises
    InputStopped (the run stops cleanly) when Hades cannot be brought back."""
    options = {} if check_stop is None else {"check_stop": check_stop}
    wid, bounds = focus_game(force=True, **options)
    backend.retarget(wid)
    if env is not None:
        env.window_size = (bounds.width, bounds.height)
    if macro is not None:
        macro.bounds = bounds
    return {"window": wid, "bounds": [bounds.x, bounds.y, bounds.width, bounds.height]}


FOCUS_SETTLE_S = 0.5  # between bringing Hades to the front and sending keys
# The quiet asked for after a stall that nobody caused. The game goes on at a
# tenth of its speed meanwhile, and the hero may be standing in lava: the usual
# 20 s cost him 31 health in live114 (handoff 254).
STALL_QUIET_S = 1.0
OWN_INPUT_S = 2.0  # so long after it was sent the agent's own input may count as new: the Mac is overloaded then


class PauseStopped(InputStopped):
    """The game exited, the pause budget expired or the run speed was not confirmed."""


class HumanActivityResumed(RuntimeError):
    """HID activity resumed during an activation attempt."""


class ObservationStalled(InputOverride):
    """The stream stopped advancing, even if Hades still has focus."""

    def __init__(self, frame, age):
        self.frame = frame
        detail = "no observation received" if age is None else f"frame {frame} is {age:.2f} s old"
        super().__init__(f"Hades observation stream stalled ({detail})")


# The game cannot be paused without a key, and no key may go out under a macOS
# prompt (handoff 382). live163: 17 minutes at 0.1 cost a run all its lives.
PAUSE_SPEED = 0.005


class InterruptionPause:
    def __init__(self, args, controller, bridge, refocus, watchdog, log, cleanup):
        self.idle_s = getattr(args, "resume_idle_s", 20.0)
        self.limit_s = getattr(args, "max_pause_minutes", 30.0) * 60
        self.speed = args.speed
        self.controller = controller
        self.bridge = bridge
        self.refocus = refocus
        self.watchdog = watchdog
        self.log = log
        self.cleanup = cleanup
        self.total_s = 0.0
        self.count = 0
        # Leave room for brief delivery gaps such as the 1.124 s gap after
        # B_Combat03's revive, and release inputs before the usual 3 s timeout.
        self.observation_timeout = max(1.5, 0.2 / max(self.speed, 0.1))
        self._next_stop_check = 0.0
        self._missing_since = None
        self.active = False  # the game is slowed down and gets no input

    def check_observations(self, message, *, timeout=None):
        """Keep stale snapshots out of the live decision loop, even with focus."""
        now = time.monotonic()
        if now >= self._next_stop_check:
            self.controller.check_stop()
            self._next_stop_check = now + 0.05
        timeout = self.observation_timeout if timeout is None else timeout
        if message is None:
            if self._missing_since is None:
                self._missing_since = now
            if now - self._missing_since >= timeout:
                raise ObservationStalled(None, None)
            return
        self._missing_since = None
        if death_defiance_pending(message.data.get("obs")):
            timeout = max(timeout, DEATH_DEFIANCE_GRACE_S)
        age = time.time() - message.t
        if age >= timeout:
            raise ObservationStalled(message.frame, age)

    def wait(self, reason, **context):
        started = time.monotonic()
        deadline = started + self.limit_s - self.total_s
        self.count += 1
        self.active = True
        self.log("interrupted", reason=str(reason), **context)
        next_game_check = started
        stalled = isinstance(reason, ObservationStalled)
        # Why the full quiet is asked for: someone else has used the Mac, or covered the game.
        disturbed = None if stalled else "override"

        def remaining():
            nonlocal next_game_check
            self.controller.check_stop()
            now = time.monotonic()
            if now >= next_game_check:
                if not running_game_pids():
                    raise PauseStopped("Hades exited during an interruption")
                next_game_check = now + 0.25
            left = deadline - now
            if left <= 0:
                raise PauseStopped("Total interruption time limit reached")
            return left

        def observations_resumed():
            if not stalled:
                return True
            message = self.bridge.latest_obs
            # The speed request can succeed once the game starts responding.
            # At PAUSE_SPEED, the observation interval is about half a wall second.
            return (message is not None and message.frame != reason.frame
                    and time.time() - message.t < max(2.0, self.observation_timeout))

        def quiet_s():
            """How long the Mac must be left alone before the game goes on."""
            nonlocal disturbed
            if disturbed is None:
                # Input well after the last that the agent sent is a person's.
                # The clock is read first: a delay between the two readings then
                # never makes the agent's own input look newer than it is.
                sent = self.controller.last_input_at
                if time.monotonic() - hid_idle_seconds() > (started + 0.02 if sent is None else sent + OWN_INPUT_S):
                    disturbed = "input"
                try:
                    self.controller.ensure_safe()
                except InputOverride as error:
                    disturbed = str(error)
            return min(self.idle_s, STALL_QUIET_S) if disturbed is None else self.idle_s

        prompt = None  # the owner of a macOS prompt seen during this pause

        def prompt_open():
            """An open macOS prompt is the user's to answer: neither the focus
            nor a key goes out before it is gone (handoff 382)."""
            nonlocal prompt
            owner = open_system_prompt()
            if owner is not None and prompt is None:
                self.log("system_prompt", owner=owner, **context)
            prompt = prompt or owner
            return owner is not None

        def check_activation():
            remaining()
            if hid_idle_seconds() < quiet_s() or prompt_open():
                raise HumanActivityResumed
            if not observations_resumed():
                raise ObservationStalled(reason.frame, None)

        try:
            self.controller.release_all()
            timeout = min(5.0, remaining())
            # Even if the acknowledgement is lost, the game may have slowed.
            self.cleanup["pause_speed_pending"] = True
            try:
                self.bridge.command("speed", value=PAUSE_SPEED, timeout=timeout, check_stop=remaining)
            except TimeoutError:
                self.log("pause_speed_unacknowledged", **context)
            while True:
                remaining()
                quiet = quiet_s()
                if (time.monotonic() - started >= quiet and hid_idle_seconds() >= quiet
                        and observations_resumed() and not prompt_open()):
                    try:
                        target = self.refocus(check_activation)
                        check_activation()
                        # Frontmost is not yet key focus: after a call the
                        # Space is still sliding and keys could go elsewhere.
                        time.sleep(min(FOCUS_SETTLE_S, remaining()))
                        check_activation()
                        latest = self.bridge.latest_obs
                        obs = (latest.data.get("obs") if latest is not None else None) or {}
                        # Unknown counts as a menu: releases alone are always safe.
                        menu = (obs.get("screen") != "InGameUI" or "hero" not in obs or bool(obs.get("screens"))
                                or any(key.endswith("Menu") for key in obs))
                        self.controller.resync(press_movement=not menu)
                        self.log("input_resync", menu=menu, **context)
                    except FocusUnavailable:
                        disturbed = "focus"  # something else holds the screen
                    except (HumanActivityResumed, InputOverride):
                        pass
                    else:
                        break
                time.sleep(min(0.1, remaining()))
            self.controller.reset_cursor()
            self.watchdog.reset()
            try:
                self.bridge.command("speed", value=self.speed, timeout=min(5.0, remaining()),
                                    check_stop=remaining)
            except (TimeoutError, OSError, RuntimeError) as error:
                if isinstance(error, InputStopped):
                    raise
                raise PauseStopped(f"Could not confirm restored game speed: {error}") from error
            self.cleanup["pause_speed_pending"] = False
            remaining()
        except BaseException as error:
            self.log("pause_stopped", reason=str(error), paused_seconds=time.monotonic() - started,
                     disturbed=disturbed, **context)
            raise
        finally:
            self.active = False
            paused_s = time.monotonic() - started
            self.total_s += paused_s

        self.log("resumed", paused_seconds=paused_s, target=target, disturbed=disturbed, **context)
        return paused_s


def _rescue_room_state(obs, visit_room):
    room = obs.get("room") or {}
    if (obs.get("hero") or {}).get("dead"):
        return "dead"
    if (room.get("name"), room.get("depth")) != visit_room:
        return "room_changed"
    if room.get("combat") is False:
        return "cleared"
    return None


def _rescue_room(env, bridge, controller, recorder, rescue_fn, record, visit_room, seed,
                 limit, after_step, pause_for_override, *, retry_room=False):
    """Finish the current fight with a fresh policy and one cap across pauses."""
    steps = 0
    outcome = "stopped"
    input_error = None

    def count_step(info):
        nonlocal steps
        steps += 1
        after_step(info)

    try:
        while True:
            outcome = _rescue_room_state(bridge.policy_obs() or {}, visit_room)
            if outcome is not None:
                break
            if steps >= limit:
                outcome = "step_limit"
                break
            outcome = "stopped"
            try:
                controller.ensure_safe()
                try:
                    obs, initial = env.reset(seed=seed)
                except TimeoutError:
                    outcome = _rescue_room_state(bridge.policy_obs() or {}, visit_room) or "timeout"
                    break
                outcome = _rescue_room_state(initial["raw_obs"], visit_room)
                if outcome is not None:
                    break
                outcome = "stopped"
                initial["retry_room"] = retry_room
                retry_room = True  # a resume keeps the same room's search budget
                info, _, _ = rescue_fn(env, obs, initial, count_step, max_steps=limit - steps)
                outcome = info["outcome"]
                input_error = info.get("input_error")
                break
            except InputOverride as error:
                pause_for_override(error, episode=record["episode"], room=visit_room[0], phase="rescue")
    finally:
        controller.release_all()
        if "rescue_finished" in record:
            record["rescue_finished"] = outcome == "cleared"
        recorder.record_rescue(record, outcome)
        _run_log(recorder, "rescues", event="rescue", episode=record["episode"], room=visit_room[0],
                 depth=visit_room[1], outcome=outcome, steps=steps, input_error=input_error)
    if input_error:
        print(input_error, flush=True)
    return outcome


def _loop(a, bridge, rec, combat_cfg, episode_fn, on_episode_end, walking: dict | None = None, *,
          rescue_fn=None, arm_for_visit=None, on_rescue_end=None) -> int:
    # A macOS "Hades quit unexpectedly" report window sits above the game and
    # swallows mouse clicks aimed at it (seen in run clips 2026-11-26).
    subprocess.run(["pkill", "-x", "Problem Reporter"], capture_output=True)
    wid, bounds = focus_game()
    time.sleep(0.3)
    rooms_left = 0
    runs_started = 0
    stall_give_ups = 0
    visits = HouseVisits()  # once-per-visit gift, Mirror and rack actions (review 016)
    known_keepsakes = None  # from the last rack survey; gifting waits for one (task 013)
    hall_company = HallCompany()
    hall_talk = 0.0, 0.0  # in a dialogue of the Hall: when a click was last sent, and last seen
    mirror_survey = {}  # "swaps": whether the Mirror offers second sides (263)
    sword_rank = None  # Learned only from the drawn aspect screen.
    fishing_enabled = not getattr(a, "no_fishing", False)
    run_gifts_enabled = not getattr(a, "no_run_gifts", False)
    codex_enabled = not getattr(a, "no_codex", False)
    codex_looks = 0  # this visit
    codex_refusals = 0  # in a row
    fish_to_turn_in = False  # A catch seen in this session can guide him back to the chef.
    lounge_tries: dict[int, int] = {}  # House visit -> walks out of the lounge
    rod_confirmed = False
    broker_blood_pending = False  # Recheck the sword menu after a confirmed Blood purchase.
    weapon_key_reserve = remaining_weapon_keys({})  # Assume no unlocks until the courtyard is seen.
    bedroom_shut = False  # the door out of the Great Hall did not open (handoff 388)
    errands = 0  # to Hades' bedroom since he was last in his own
    sword_missing_since = None  # when the courtyard was first seen without the wanted weapon in hand
    chosen_weapon = getattr(a, "weapon", SWORD)
    sword_visit = None  # the courtyard visit in which the chosen weapon could not be had
    hud_wait = HudWait()  # steps to bring a hidden House HUD back
    deadline = time.monotonic() + a.max_minutes * 60
    episode = 0

    def log_input(event, **fields):
        _run_log(rec, "inputs", event=event, **fields)

    backend = QuartzBackend(wid)
    with Controller(backend) as c, closing(RunGifts(lambda **row: _run_log(rec, "gifts", **row))) as run_gifts:
        env = macro = None

        def refocus(check_stop=None):
            nonlocal wid
            result = _refocus(backend, env, macro, check_stop)
            wid = result["window"]
            return result

        watchdog = CombatInputWatchdog(c, refocus, log_input)
        if walking is None:
            walking = {}
        pause = InterruptionPause(a, c, bridge, refocus, watchdog, log_input, walking)
        macro = Macro(bridge, c, bounds, pause.check_observations)
        if run_gifts_enabled:
            macro.run_gifts = run_gifts
        macro.use_special = a.use_special
        env = HadesCombatEnv(bridge, c, window_size=(bounds.width, bounds.height),
                             config=combat_cfg, input_watchdog=watchdog, check_observations=pause.check_observations,
                             advance_boss_dialogue=lambda: macro.click_ui(1150, 850))
        walking["macro"] = macro
        boat_return = False
        boat_talk = False  # a dialogue was open in this boat ride
        stall_place, stall_since = None, time.monotonic()
        dialog_clicks = 0
        boon_pending = False
        picked_subject = None
        boon_redraw_pending = False
        last_stands = None  # Death Defiance pips as last drawn
        closed_at = None  # bridge frame of the last Esc on a shop screen
        shop_closes = 0    # shop openings closed during this room visit
        shop_open = False  # an Esc was sent and the shop has not been seen closed since
        close_retries = 0  # further Esc to the same opening
        visit_room = None  # (name, depth) of the room being visited
        well_tried = False
        well_frame = None
        visit_truncations = 0
        failed_doors = 0
        first_door_refusal = None
        tried_npcs: dict = {}
        npc_places: dict = {}  # character id -> where he stood at the first approach in this room
        npc_renewed = None  # the fought room whose approaches were given once more
        npc_again = None  # the character who had moved
        npc_still: dict = {}  # character id -> where he stands now and since when, once the approaches are spent
        npc_cap_logged = None  # the fought room whose approach cap was reported
        sightings = characters.Sightings()
        macro._character_sightings = sightings
        search_places = set()
        search_refused = {}
        search_over = None  # the places remembered when no viewpoint was left
        search_left = CHARACTER_SEARCH_S
        rec.start_capture()  # one capture for the whole run, before the House exit (review)
        budget_room = None  # the room being finished after the episode or time budget was used
        # Under the time budget a room entered before the deadline still gets
        # its fight: combat shows only after the entrance plays (up to 2.7 s
        # in Tartarus, review), so a deadline in that gap must not leave the
        # room unfought. A fight stops the run only once the room has had one.
        budget_fought = False
        visit_fought = False  # the current visit has had a combat episode
        visit_started = time.monotonic()

        temple = styx.StyxRun()
        # Every frame, not only those this loop happens to look at.
        temple.fair.attach(bridge, time.time(), lambda: pause.active)
        note_fairness = bridge.on_observation

        def note_frame(message):
            note_fairness(message)
            sightings.observe((message.data or {}).get("obs") or {})

        bridge.on_observation = note_frame
        rules_logged = None
        fountain_retries = 0
        pact_clicks = {}  # House visit -> clicks sent to the Pact menu's Start
        pact_openings = {}  # House visit -> times the menu came up at the run door

        def pact_exhausted():
            return max(pact_clicks.get(visits.visit, 0), pact_openings.get(visits.visit, 0)) >= PACT_START_CLICKS

        visit_since = time.monotonic()  # start of the visit's hard limit, moved on by fights and pauses

        def give_up_run(o, anywhere=False):
            """The ordinary recovery: give up this escape and go back to the
            House. False when the session has to stop."""
            nonlocal stall_give_ups, stall_place, stall_since, visit_since, boat_return
            room = o.get("room") or {}
            if (room.get("house") or o.get("house") or not o.get("inRun")
                    or stall_give_ups >= MAX_STALL_GIVE_UPS):
                print("stopping after room stall", flush=True)
                return False
            c.ensure_safe()
            c.release_all()
            stall_give_ups += 1
            try:
                if ((anywhere or codex_page.SCREEN in (o.get("screens") or ()))
                        and not macro.close_blocking_screens()):
                    error = "a screen that blocks the pause menu stays open"
                else:
                    error = return_to_house(c, bridge, wid, visit_room, getattr(a, "save_slot", 2),
                                            **({"anywhere": True} if anywhere else {}))
            except (InputOverride, OSError, ValueError) as exc:  # ValueError: a malformed menu scan
                error = str(exc)
            except InputStopped as exc:
                _run_log(rec, "stalls", event="stall_recovery", room=room.get("name"), depth=room.get("depth"),
                         outcome="stopped", error=str(exc))
                raise
            _run_log(rec, "stalls", event="stall_recovery", room=room.get("name"), depth=room.get("depth"),
                     outcome="failed" if error else "returned_to_house", error=error)
            if anywhere and still_in_run(error):
                # The game took the Escape elsewhere, or he died just then. The
                # escape goes on; the limit of give-ups bounds the tries.
                print(f"giving up did not work yet: {error}", flush=True)
                stall_place, stall_since, visit_since = None, time.monotonic(), time.monotonic()
                return True
            if error:
                print(f"stall recovery stopped: {error}", flush=True)
                return False
            print("gave up the stalled escape and returned to the House", flush=True)
            boat_return = False
            stall_place, stall_since = None, time.monotonic()
            return True

        def give_up_styx(name, reason):
            """In the Temple and on the surface a failure costs the escape, not
            the session (handoff 236). Elsewhere the caller stops as before."""
            if not styx.on_route(name):
                return False
            _run_log(rec, "stalls", event="styx_give_up", room=name, depth=visit_room and visit_room[1], reason=reason)
            return give_up_run(bridge.policy_obs() or {}, anywhere=True)

        def log_clear(room):
            """Note a finished run once, with what decides whether it counts."""
            if temple.cleared:
                return
            temple.cleared = True
            event = "run_cleared" if temple.defeated else "run_ended_peacefully"
            _run_log(rec, "milestones", event=event, room=room.get("name"), depth=room.get("depth"),
                     episode=episode, runs_started=runs_started, seed=a.seed,
                     **temple.fair.record(bridge.latest_obs, temple.defeated))
            print("run cleared: Hades is beaten" if temple.defeated else "out without a fight against Hades", flush=True)

        def retry_truncated_visit():
            nonlocal visit_truncations
            visit_truncations += 1
            limit = MAX_STYX_TRUNCATIONS if styx.on_route(visit_room and visit_room[0]) else 2
            if visit_truncations >= limit:
                if limit > 2:
                    print(limit, "consecutive truncations in this room visit; giving up the escape", flush=True)
                    visit_truncations = 0
                    return give_up_styx(visit_room[0], "fight")
                print("two consecutive truncations in this room visit; stopping", flush=True)
                return False
            print("episode truncated; retrying the room", flush=True)
            return True

        def count_door_failure():
            nonlocal failed_doors
            failed_doors += 1
            return (failed_doors >= MAX_DOOR_FAILURES and
                    (first_door_refusal is None or time.monotonic() - first_door_refusal >= DOOR_REFUSAL_STOP_S))

        def pause_for_override(error, **context):
            nonlocal deadline, stall_since, first_door_refusal, sword_missing_since, visit_since
            seconds = pause.wait(error, **context)
            deadline += seconds
            visit_since += seconds
            stall_since += seconds
            run_gifts.pause(seconds)
            macro.fishing_until += seconds
            macro.pause_shop_budget(seconds)
            if sword_missing_since is not None:
                sword_missing_since += seconds
            if first_door_refusal is not None:
                # A pause is not time spent on the door (Antigravity review of 74a7bae).
                first_door_refusal += seconds
            return seconds

        def exclude_gift_time(seconds):
            nonlocal stall_since
            stall_since += seconds

        while True:
            try:
                rec.poll()  # join finished room clips; raises for a broken one when clips are required
                if not running_game_pids():
                    print("Hades exited; stopping", flush=True)
                    break
                c.ensure_safe()  # honour STOP / mouse override in idle waits too
                # The frame is read first, so the screens seen are at least as new
                # as it: a shop frame is never dated later than it is (review).
                latest = bridge.latest_obs
                pause.check_observations(latest, timeout=max(3.0, pause.observation_timeout))
                if latest is None:
                    time.sleep(0.05)
                    continue
                frame = latest.frame
                if well_frame is not None and frame == well_frame:
                    # Do not walk or repeat Escape on the last frame seen by
                    # the Well macro. The observation watchdog handles a freeze.
                    time.sleep(0.05)
                    continue
                well_frame = None
                o = bridge.policy_obs() or {}
                room, hero = o.get("room") or {}, o.get("hero") or {}
                # Read with this frame, before a macro can poll newer ones.
                # The bridge callback also records the frames between loop passes.
                seen_characters = sightings.observe(o)
                name = room.get("name")
                boat = styx.on_boat(name)
                if name and (name, room.get("depth")) != visit_room:
                    if boat:
                        boat_return = True
                    elif boat_return and name == HALL and visit_room and visit_room[0] == HADES_BEDROOM:
                        boat_return = bedroom_shut = False
                    elif name not in (HALL, HADES_BEDROOM):
                        boat_return = False
                    # A new room visit starts with a fresh door budget (review: the
                    # budget keyed by name outlived the visit, so a room seen on
                    # earlier escapes could end a later one before its first try).
                    visit_room = (room.get("name"), room.get("depth"))
                    last_stands = None  # read anew from this room's pips
                    visit_truncations = 0
                    visit_started = time.monotonic()
                    visit_fought = False
                    search_places.clear()
                    search_refused.clear()
                    search_over = None
                    search_left = CHARACTER_SEARCH_S
                    failed_doors = 0
                    first_door_refusal = None
                    shop_closes = 0
                    fountain_retries = 0
                    well_tried = False
                    visit_since = time.monotonic()
                    codex_looks = 0
                    run_gifts.new_visit()
                    macro.new_visit()
                    if not (room.get("house") or o.get("house")):
                        rec.start_visit(room.get("name"))  # a clip of the whole visit
                if room.get("house") or o.get("house"):
                    rec.end_visit()  # back in the House: the last visit is over
                temple.observe(o)
                if temple.fair.rules != rules_logged:
                    # The raw God Mode value shows what the game says for "off".
                    rules_logged = temple.fair.rules
                    _run_log(rec, "rules", event="run_rules", room=room.get("name"), **rules_logged)
                # A confirmed Styx arrival is logged before any budget stop (review).
                if (room.get("name") == styx.HUB and o.get("screen") != "LoadScreen" and not hero.get("dead")
                        and not temple.hub_logged):
                    temple.hub_logged = True
                    speed = latest.data.get("speed")
                    _run_log(rec, "milestones", event="styx_hub_reached", room="D_Hub", depth=room.get("depth"),
                             episode=episode, runs_started=runs_started, speed=speed, counts_as_milestone=speed == 1.0)
                    print("reached the Styx hub", flush=True)
                # The road after Hades has no fights. It is walked to its end
                # whatever the budget, so that the run ends in the House; the
                # room watchdog still bounds it.
                # The run-clear screen in Hades' room is the start of that road.
                surface = styx.on_surface(name)
                if surface or (name == styx.BOSS and styx.RUN_CLEAR in (o.get("screens") or ())):
                    log_clear(room)
                ending = temple.cleared or boat_return
                if ((boat or (styx.on_route(name) and not room.get("combat") and not hero.get("dead")))
                        and time.monotonic() - visit_since > (BOAT_ROOM_S if boat else STYX_VISIT_S)):
                    print("too long in", room.get("name"), "; giving up the escape", flush=True)
                    if give_up_styx(room.get("name"), "visit_limit"):
                        continue
                    break
                if time.monotonic() >= deadline and budget_room is None and not ending:
                    if visit_room is None or room.get("house") or o.get("house") or visit_started >= deadline:
                        # In the House, or in a room entered after the deadline
                        # (the departing visit ended at its door, review): stop.
                        break
                    # Finish this room (reward, door) so its clip is whole, as
                    # for the episode budget (review: a fight that ended after
                    # the deadline left the room unfinished).
                    print("time budget used; finishing the room", flush=True)
                    budget_room, budget_fought = visit_room, visit_fought
                if budget_room is not None and not ending and (visit_room != budget_room or (room.get("combat") and budget_fought)
                                                or hero.get("dead")
                                                or room.get("house") or o.get("house")):
                    print("episode budget used; stopping", flush=True)
                    break
                if not set(o.get("screens") or ()) & CLOSE_SCREENS:
                    shop_open = False
                if rooms_left >= a.rooms and not ending:
                    break
                run_gifts.enabled = run_gifts_enabled and budget_room is None
                if run_gifts.poll(macro, o, exclude_time=exclude_gift_time):
                    time.sleep(0.1)
                    continue
                # Progress is a change of what is on screen: room, House area,
                # open screens, boon menu, pickups or lit doors (review: resetting
                # on every handled screen let an unchanged overlay hold forever).
                place = (room.get("name"), room.get("depth"), (o.get("house") or {}).get("map"),
                         tuple(o.get("screens") or ()), bool(o.get("boonMenu")), len(o.get("pickups") or ()),
                         sum(1 for d in o.get("doors") or () if d.get("lit")))
                if place != stall_place or room.get("combat"):
                    stall_place, stall_since = place, time.monotonic()
                elif (stall_seconds := time.monotonic() - stall_since) > (
                        BOAT_ROOM_S if boat else ROOM_STALL_S):
                    _run_log(rec, "stalls", event="stall", room=room.get("name"),
                             depth=room.get("depth"), place=place, seconds=stall_seconds)
                    print("stuck in", place, "for", int(stall_seconds), "s out of combat", flush=True)
                    if not give_up_run(o, anywhere=styx.on_route(room.get("name"))):
                        break
                    continue
                house = o.get("house") or {}
                visits.observe(house.get("map") if room.get("house") else None)
                hud_wait.observe(o, house.get("map") if room.get("house") else None)
                screens = o.get("screens") or ()
                boat_talk = boat and (boat_talk or "Dialog" in screens)
                if (boat and "Dialog" not in screens) or house.get("portraitDisplay"):
                    # The rowing and family portrait run on their own. The
                    # watchdog above still applies, including on hidden HUD frames.
                    if name == styx.FIRST_BOAT and not boat_talk and o.get("hud") is False:
                        # Her talk goes on here after the load. Should its backdrop
                        # not reach us, he still clicks the text away.
                        macro.click_ui(1150, 850)
                        time.sleep(2.0)
                    time.sleep(0.2)
                    continue
                if room.get("house"):
                    macro.reset_boon_rerolls()
                    screens = o.get("screens") or []
                    if house.get("map") == COURTYARD and "weaponKits" in house:
                        weapon_key_reserve = remaining_weapon_keys(o)

                    def do_rack():
                        nonlocal known_keepsakes
                        rack = equip_keepsake(macro, bridge)
                        print("keepsake", rack, flush=True)
                        if "owned" in rack:
                            known_keepsakes = set(rack["owned"])
                        visits.record("rack", rack_done(rack))
                        _house_log(rec, runs_started, visit=visits.visit, keepsake=rack)

                    def do_mirror():
                        purchases = spend_darkness(macro, bridge, survey=mirror_survey)
                        print("mirror purchases", purchases, flush=True)
                        visits.record("mirror", mirror_done(purchases))
                        # Darkness after the visit, from a fresh frame (review 012).
                        after = ((bridge.policy_obs() or {}).get("house") or {}).get("darkness")
                        _house_log(rec, runs_started, visit=visits.visit, mirror=purchases,
                                   darkness_before=house.get("darkness"), darkness_after=after)

                    def do_contractor():
                        nonlocal rod_confirmed
                        # Reserve before any input so STOP or a frozen stream
                        # cannot repeat a possibly committed transaction.
                        visits.record("contractor", True)
                        buy_rod = fishing_enabled and sword_rank == MAX_RANK and not rod_confirmed
                        if buy_rod:
                            result = buy_work_orders(macro, bridge, buy_rod=True, sword_rank=sword_rank)
                            rod_confirmed = bool(result.get("rod"))
                        else:
                            result = buy_work_orders(macro, bridge)
                        print("contractor", result, flush=True)
                        _house_log(rec, runs_started, visit=visits.visit, contractor=result)

                    def do_aspect():
                        nonlocal sword_rank, broker_blood_pending
                        visits.record("sword_aspect", True)
                        sword_rank = None  # An interrupted purchase may have taken effect.
                        result = buy_sword_ranks(macro, bridge)
                        sword_rank = result.get("rank")
                        broker_blood_pending = False
                        print("sword aspect", result, flush=True)
                        _house_log(rec, runs_started, visit=visits.visit, sword_aspect=result)

                    wanted_weapon = SWORD if sword_visit == visits.visit else chosen_weapon

                    def armed(seen):
                        return sword_ready(seen) if wanted_weapon == SWORD else weapon_ready(seen, wanted_weapon)

                    def do_broker():
                        visits.record("broker", True)

                        def log_trade(trade):
                            nonlocal broker_blood_pending
                            if trade["status"] != "purchase_target_changed" and trade["offer"]["buy"] == "SuperLockKeys":
                                broker_blood_pending = True
                            _house_log(rec, runs_started, visit=visits.visit, broker_trade=trade)

                        result = buy_titan_blood(macro, bridge, sword_rank=sword_rank,
                                                 reserve=weapon_key_reserve, on_trade=log_trade)
                        print("broker", result, flush=True)
                        _house_log(rec, runs_started, visit=visits.visit, broker=result)

                    # A page left open otherwise is closed below, with a limit (CLOSE_SCREENS).
                    if (house.get("map") == HALL and screens == [MARKET] and visits.pending("broker")
                            and chosen_weapon == SWORD and runs_started < a.runs
                            and broker_budget(o, sword_rank, weapon_key_reserve)):
                        do_broker()
                        continue

                    if house.get("map") == COURTYARD and screens == [ASPECT_SCREEN]:
                        if chosen_weapon == SWORD and runs_started < a.runs and visits.pending("sword_aspect"):
                            do_aspect()
                        else:
                            macro.close_screen()
                            time.sleep(0.8)
                        continue

                    if screens == ["GhostAdmin"]:
                        if house.get("map") == "DeathArea" and visits.pending("contractor"):
                            do_contractor()
                        else:
                            macro.close_screen()
                            time.sleep(0.8)
                        continue

                    # An already-open rack or Mirror goes to its own handler, which can
                    # resume from the open menu; once that visit's action is used, close it.
                    if "AwardMenu" in screens or "MetaUpgrade" in screens:
                        action = "rack" if "AwardMenu" in screens else "mirror"
                        if visits.pending(action):
                            (do_rack if action == "rack" else do_mirror)()
                        else:
                            c.tap("escape")  # both menus bind Cancel to close
                            time.sleep(0.8)
                        continue
                    if screens == [fated_list.SCREEN] and o.get("screen") in (None, "InGameUI"):
                        # Left open by an interruption, a missed close or a stray press.
                        macro.close_screen()
                        time.sleep(0.8)
                        continue
                    if styx.PACT in screens:
                        # Only the press at the run door starts an escape from it.
                        macro.close_screen()
                        time.sleep(0.8)
                        if pact_exhausted():
                            print("the Pact menu does not start an escape; stopping", flush=True)
                            break
                        continue
                    chef = house.get("chef") or {}
                    chef_due = (fishing_enabled and house.get("map") == HALL and visits.pending("chef")
                                and (fish_to_turn_in or chef.get("notice") or chef.get("promptTarget")))
                    rod_due = (fishing_enabled and house.get("map") == HALL and sword_rank == MAX_RANK
                               and (house.get("diamonds") or 0) >= 1
                               and not rod_confirmed and visits.pending("contractor"))
                    if screens:
                        pass  # dialogue in the House: handled by the overlay branch below
                    elif boat_return and name == HALL and time.monotonic() - visit_since < REUNION_WAIT_S:
                        # The boat lands within range of the automatic reunion.
                        # Wait there until its dialogue takes him to the bedroom.
                        # When none opens he goes on as usual; the walk may still
                        # start it, so `boat_return` holds until he leaves.
                        time.sleep(0.2)
                        continue
                    elif runs_started >= a.runs and not (boat_return or chef_due or rod_due):
                        print("in the House and run budget used; stopping", flush=True)
                        break
                    elif not ready_for_action(o, hud_wait.given_up):
                        # Wait for a stable frame before reserving an action. A
                        # hidden HUD in a plain House frame only means the hero is
                        # idle, so after a second a short step brings it back.
                        if not o.get("hud") and o.get("screen") in (None, "InGameUI"):
                            movement = hud_wait.step(time.monotonic())
                            if movement is not None:
                                macro.wake_hud(movement)
                                if hud_wait.given_up:
                                    # In the run log, so attempts played without a HUD can be found.
                                    _house_log(rec, runs_started, visit=visits.visit, hud="stays hidden")
                                    print("House HUD stays hidden; going on without it", flush=True)
                        time.sleep(0.2)
                        continue
                    else:
                        if house.get("map") == "RoomPreRun" and visits.pending("rack"):
                            do_rack()  # Verify current ownership before the courtyard gift.
                            continue
                        if lounge_way_out(o) and lounge_tries.get(visits.visit, 0) < LOUNGE_TRIES and not chef_due:
                            # Before any other errand: their walks don't know the lounge.
                            lounge_tries[visits.visit] = lounge_tries.get(visits.visit, 0) + 1
                            started = time.monotonic()
                            try:
                                way_out = leave_lounge(macro, bridge)
                            finally:
                                stall_since += time.monotonic() - started
                            _house_log(rec, runs_started, visit=visits.visit, lounge=way_out)
                            continue
                        if house.get("map") == HALL and errands:
                            # Back from Hades' bedroom: straight to the door. The calls here
                            # were made before the errand.
                            for call in ("contractor", "broker"):
                                visits.record(call, True)
                        if house.get("map") == COURTYARD and visits.pending("gift"):
                            gift = gift_nectar(macro, bridge, known_keepsakes=known_keepsakes,
                                               reserve=NECTAR_RESERVE)
                            print("gift", gift, flush=True)
                            if "nectar_before" in gift:
                                known_keepsakes = None  # re-survey before another gift
                            visits.record("gift", gift_done(gift))
                            _house_log(rec, runs_started, visit=visits.visit, gift=gift)
                            continue
                        if house.get("map") == "DeathArea" and visits.pending("contractor"):
                            do_contractor()
                            continue
                        if chef_due:
                            visits.record("chef", True)
                            started = time.monotonic()
                            try:
                                result = turn_in_fish(macro, bridge, deadline=deadline)
                            finally:
                                stall_since += time.monotonic() - started
                            if result["status"] == "turned_in":
                                fish_to_turn_in = False
                            _house_log(rec, runs_started, visit=visits.visit, chef=result)
                            continue
                        if (chosen_weapon == SWORD and house.get("map") == HALL
                                and house.get("broker") and visits.pending("broker")
                                and broker_budget(o, sword_rank, weapon_key_reserve)):
                            do_broker()
                            continue
                        if house.get("map") == "DeathAreaBedroom" and visits.pending("mirror"):
                            do_mirror()  # permanent upgrades before each run (docs/plan.md Stage A)
                            continue
                        if (house.get("fatedList") or {}).get("notice") and visits.pending("fated_list"):
                            visits.record("fated_list", True)
                            collected, started = [], time.monotonic()
                            try:
                                result = fated_list.collect_prophecies(macro, bridge, collected)
                            except BaseException:
                                _house_log(rec, runs_started, visit=visits.visit, fated_list={
                                    "status": "interrupted", "collected": collected,
                                    "seconds": round(time.monotonic() - started, 3)})
                                raise
                            _house_log(rec, runs_started, visit=visits.visit, fated_list=result)
                            continue
                        if house.get("map") == COURTYARD:
                            if not armed(o):
                                # Bounded by time, not tries: a talk or a blocked walk
                                # uses up a try without any press (review of 211).
                                if sword_missing_since is None:
                                    sword_missing_since = time.monotonic()
                                if wanted_weapon != SWORD:
                                    closed = pedestal_closed(o, wanted_weapon)
                                    if closed or time.monotonic() - sword_missing_since > WEAPON_CHOICE_S:
                                        reason = "pedestal locked or absent" if closed else "not confirmed in hand"
                                        print("House:", wanted_weapon, reason + "; taking the sword instead", flush=True)
                                        _house_log(rec, runs_started, visit=visits.visit,
                                                   weapons={"status": "sword_fallback", "weapon": wanted_weapon,
                                                            "reason": reason, "weapon_seen": hero.get("weapon")})
                                        sword_visit, sword_missing_since = visits.visit, None
                                        continue
                                    result = restore_weapon(macro, bridge, wanted_weapon)
                                    print("weapon choice", result, flush=True)
                                    _house_log(rec, runs_started, visit=visits.visit, weapons=result)
                                    time.sleep(1.0)
                                    continue
                                if time.monotonic() - sword_missing_since > SWORD_RECOVERY_S:
                                    print("House: sword not confirmed; stopping before the escape", flush=True)
                                    _house_log(rec, runs_started, visit=visits.visit,
                                               weapons={"status": "escape_blocked", "weapon_seen": hero.get("weapon")})
                                    break
                                result = restore_sword(macro, bridge)
                                print("sword recovery", result, flush=True)
                                _house_log(rec, runs_started, visit=visits.visit, weapons=result)
                                time.sleep(1.0)
                                continue
                            sword_missing_since = None
                            if (chosen_weapon == SWORD and visits.pending("sword_aspect")
                                    and aspect_pedestal(o, None if broker_blood_pending else sword_rank)):
                                do_aspect()
                                continue
                            if visits.pending("unlock_weapon") and next_unlock(o):
                                # One unlock press per visit, even if interrupted before confirmation.
                                visits.record("unlock_weapon", True)
                                result = unlock_weapon(macro, bridge)
                                print("weapon unlock", result, flush=True)
                                _house_log(rec, runs_started, visit=visits.visit, weapons=result)
                                continue
                        if house.get("map") == "DeathAreaBedroom":
                            bedroom_shut, errands = False, 0
                        if house.get("map") == HALL and bedroom_shut and errands < MAX_ERRANDS:
                            # A story event holds him in the Hall until he has seen the
                            # portrait in Hades' bedroom (live142, handoff 388). Counted over
                            # both rooms: every map change starts a new visit and a new stall
                            # clock. After each errand the door itself is tried first.
                            bedroom_shut, errands = False, errands + 1
                            errand = enter_hades_bedroom(macro, bridge)
                            print("Hades' bedroom", errand, flush=True)
                            _house_log(rec, runs_started, visit=visits.visit, errand=errand)
                            continue
                        if house.get("map") == HADES_BEDROOM and not boat_return and visits.pending("portrait"):
                            portrait = look_at_portrait(macro, bridge)
                            print("portrait", portrait, flush=True)
                            visits.record("portrait", portrait["status"] == "looked")
                            _house_log(rec, runs_started, visit=visits.visit, portrait=portrait)
                            continue
                        if company_due(o, visits, errand=bool(errands or bedroom_shut), ending=ending):
                            # Nyx unlocks the Mirror's second sides. Achilles gives the
                            # Codex, needed before Patroclus will take a gift (315).
                            talk_first = None
                            if not mirror_survey.get("swaps"):
                                talk_first = "NPC_Nyx_01"
                            elif known_keepsakes is not None and SPEARPOINT not in known_keepsakes:
                                talk_first = "NPC_Achilles_01"
                            elif known_keepsakes is not None and DUSTER not in known_keepsakes:
                                talk_first = "NPC_Dusa_01"  # takes Nectar only once they have met

                            def record_company(**fields):
                                print("House company", fields, flush=True)
                                _house_log(rec, runs_started, visit=visits.visit, **fields)

                            try:
                                hall_company.visit(macro, bridge, visits, known_keepsakes=known_keepsakes,
                                                   talk_first=talk_first, record=record_company, deadline=deadline)
                            finally:
                                # Once a visit and with limits of its own: no part of a
                                # stall, nor after an interruption (review).
                                stall_since = time.monotonic()
                            continue
                        # Route out of the House (DeathLoopData.lua): Great Hall ->
                        # Zagreus's bedroom -> courtyard (RoomPreRun) -> new-run door.
                        nxt = HOUSE_ROUTE.get(house.get("map"), "DeathArea")
                        want = "run" if nxt == "run" else "room"
                        exits = [e for e in house.get("exits") or []
                                 if e.get("kind") == want and (want == "run" or e.get("to") == nxt)]
                        if not exits:
                            print("House: no exit of kind", want, house, flush=True)
                            time.sleep(1.0)
                            continue
                        hx, hy = macro.hero_xy()
                        ex = min(exits, key=lambda e: (e["x"] - hx) ** 2 + (e["y"] - hy) ** 2)
                        print("House:", house.get("map"), "->", want, flush=True)
                        def left_map():
                            return ((bridge.policy_obs() or {}).get("house") or {}).get("map") != house.get("map")

                        walk_by = time.monotonic() + HOUSE_WALK_S
                        for wx, wy in house_waypoints(house.get("map"), nxt, hx, hy, ex["x"], ex["y"]):
                            reached = macro.walk_with_detours(wx, wy, radius=150, timeout=10, deadline=walk_by)
                            if left_map() or not reached:
                                break
                        arrived = not left_map() and macro.walk_with_detours(ex["x"], ex["y"], radius=110, timeout=20,
                                                                             deadline=walk_by)
                        # Doors between House rooms open by themselves 100 to 150 units away
                        # (AutoActivate), so the next room can load before the walk ends.
                        # The old door's place is beside the bed in the bedroom: the press
                        # there started a flashback, which shuts both exits (live096, live103).
                        # A walk that stalled may also have ended beside the bed, so a room
                        # door is only pressed on arrival; the watchdog bounds the retries.
                        if left_map() or (want == "room" and not arrived):
                            time.sleep(0.2)
                            continue
                        if want == "run":
                            if pact_exhausted():
                                print("the Pact menu does not start an escape; stopping", flush=True)
                                break
                            if not armed(bridge.policy_obs() or {}):
                                continue  # Recover from a fresh courtyard frame before pressing.
                            rec.cut_clip()  # the first chamber's clip starts at the House exit (review)
                            departure = bridge.policy_obs() or {}
                            if not armed(departure):  # Capture can wait for footage.
                                continue
                        macro.interact()
                        if want == "run":
                            _house_log(rec, runs_started, visit=visits.visit,
                                       escape_press={"weapon": departure["hero"]["weapon"]})
                            # Count a run only on a real non-House room, never on a
                            # loading frame (which has no room at all).
                            t0 = time.monotonic()
                            pact_at = None

                            def pact_open(seen):
                                return styx.PACT in (seen.get("screens") or ())

                            while time.monotonic() - t0 < 25:
                                o2 = bridge.policy_obs() or {}
                                if pact_open(o2) and o2.get("screen") == "AnnouncementScreen":
                                    # Once ever, the menu opens under an announcement that takes
                                    # every click (live121). Escape closes it and leaves the menu.
                                    macro.close_screen()
                                    pact_at = time.monotonic()
                                    time.sleep(0.8)
                                    continue
                                if pact_open(o2):
                                    if pact_clicks.get(visits.visit, 0) >= PACT_START_CLICKS:
                                        break
                                    # After the first win the door opens the Pact of
                                    # Punishment: start as it stands, at its Heat.
                                    if pact_at is None:
                                        pact_at = time.monotonic()
                                        pact_openings[visits.visit] = pact_openings.get(visits.visit, 0) + 1
                                    elif time.monotonic() - pact_at >= 1.5:
                                        if macro.click_ui(*styx.PACT_START, ready=pact_open):
                                            pact_clicks[visits.visit] = pact_clicks.get(visits.visit, 0) + 1
                                        pact_at = time.monotonic()
                                r2 = o2.get("room") or {}
                                if r2.get("name") and not r2.get("house") and o2.get("screen") != "LoadScreen":
                                    runs_started += 1
                                    print("new run started", runs_started, flush=True)
                                    break
                                time.sleep(0.2)
                        else:
                            # A frozen stream raises here: only live frames of the Hall
                            # for the whole wait mean that the door stayed shut.
                            if not wait_for_exit(macro, bridge, house.get("map")) and house.get("map") == HALL:
                                bedroom_shut = True
                        continue
                # The game counts the hero as dead for the whole House stay, so
                # only a frame outside it waits here (live082: a narrator line in
                # the bedroom stayed open for 240 s and ended the batch).
                if hero.get("dead") and not room.get("house"):
                    time.sleep(0.5)  # death presentation, then the House loads
                    continue
                if room.get("combat"):
                    episode += 1
                    rec.start_episode(episode)
                    arm = arm_for_visit(visit_started, room.get("name")) if arm_for_visit is not None else None
                    pause_start = pause.total_s
                    pause_count = pause.count
                    metrics = None
                    fight_started, visit_before = time.monotonic(), visit_since
                    info, total, steps = None, None, None
                    initial = {}
                    active_reset_timeout = False

                    def record_episode(aborted=None):
                        interrupted = pause.count != pause_count
                        return_value = None if interrupted or total is None else round(total, 3)
                        raw = info["raw_obs"] if info is not None else bridge.policy_obs() or {}
                        record = {"episode": episode, "room": room.get("name"), "depth": room.get("depth"),
                                  "outcome": aborted or ("interrupted" if info is None else info["outcome"]),
                                  "return": return_value, "steps": None if interrupted else steps,
                                  # Measurement only: the HUD hides when combat ends.
                                  "hp_end": metrics.ledger.get("heroHealth") if metrics is not None else None,
                                  "max_hp": ((metrics.ledger.get("heroMaxHealth") if metrics is not None else None)
                                             or (raw.get("hero") or {}).get("maxHp")),
                                  "navigation": None if interrupted or info is None else info.get("navigation"),
                                  **({"arm": arm_for_visit(visit_started, room.get("name")),
                                      "rescued": False, "rescue_finished": False}
                                     if arm is not None else {}),
                                  **({"sword_arm": initial["sword_arm"]} if "sword_arm" in initial else {}),
                                  **(metrics.as_dict() if metrics is not None else {}),
                                  "time": datetime.now(timezone.utc).isoformat()}
                        if interrupted:
                            record.update(interrupted=True, paused_seconds=round(pause.total_s - pause_start, 3))
                        if record["outcome"] == "input_lost":
                            record.update(input_lost=True, input_error=info["input_error"])
                        rec.end_episode(record)
                        return record

                    def guard_step(step):
                        if step.get("outcome") == "input_lost":
                            return
                        c.ensure_safe()
                        current = bridge.policy_obs() or {}
                        current_room = current.get("room") or {}
                        if current_room.get("combat") and (current.get("hero") or {}).get("poisoned"):
                            # Use an in-range prompt; combat still owns movement.
                            macro.use_interactable("curePool", approach=False)

                    def after_step(step):
                        metrics.update(env.metrics_message)
                        guard_step(step)

                    try:
                        while True:
                            try:
                                try:
                                    obs, initial = env.reset(seed=a.seed + episode)
                                except TimeoutError:
                                    if pause.count == pause_count:
                                        current = bridge.policy_obs() or {}
                                        current_room = current.get("room") or {}
                                        state = _rescue_room_state(current, visit_room)
                                        active_reset_timeout = state is None and bool(current_room.get("combat"))
                                        if state == "cleared":
                                            visit_truncations = 0
                                        # The episode collected no rollout.
                                        rec.abort_episode()
                                        episode -= 1
                                        if budget_room is not None:
                                            print("combat reset timed out after the budget; stopping", flush=True)
                                            break
                                        print("combat reset timed out", flush=True)
                                    break
                                if metrics is None:
                                    metrics = EpisodeMetrics(env.metrics_message, env.metrics_enemy_progress())
                                initial["retry_room"] = bool(visit_truncations or pause.count != pause_count)
                                if arm is not None:
                                    initial["arm"] = arm
                                    initial["episode"] = episode
                                info, total, steps = episode_fn(env, obs, initial, after_step)
                            except InputOverride as error:
                                pause_for_override(error, episode=episode, room=room.get("name"))
                                current = bridge.policy_obs() or {}
                                current_room = current.get("room") or {}
                                if (not current_room.get("combat") or (current.get("hero") or {}).get("dead")
                                        or (current_room.get("name"), current_room.get("depth")) != visit_room):
                                    break
                                # Keep the episode and clip open, but collect from a
                                # fresh observation. The old rollout crossed a gap.
                                continue
                            break
                    except (KeyboardInterrupt, OSError, RuntimeError) as error:
                        if arm is not None and metrics is not None:
                            c.release_all()
                            stopped = isinstance(error, (InputStopped, KeyboardInterrupt))
                            record = record_episode("stopped" if stopped else "interrupted")
                            if on_episode_end is not None:
                                on_episode_end(record, rec)
                        elif pause.count != pause_count:
                            record_episode()
                        raise
                    finally:
                        c.release_all()
                        # A fight has its own limits (and holds any pause within it).
                        visit_since = visit_before + time.monotonic() - fight_started

                    if info is None and pause.count == pause_count:
                        if budget_room is not None:
                            break
                        if active_reset_timeout and not retry_truncated_visit():
                            break
                        continue
                    record = record_episode()
                    print("episode", record, flush=True)
                    if record["outcome"] == "input_lost":
                        if arm is not None and on_episode_end is not None:
                            on_episode_end(record, rec)  # archive the failed input segment without training
                        print(info["input_error"] + "; stopping the agent run", flush=True)
                        return INPUT_LOST
                    # A pause invalidates the whole PPO episode, including any
                    # fresh segment collected after resuming.
                    if on_episode_end is not None and arm is None and not record.get("interrupted"):
                        on_episode_end(record, rec)
                    if a.max_episodes and episode >= a.max_episodes:
                        # Finish this room (reward, door) so its clip is whole,
                        # and stop before any further fight (review).
                        print("episode budget used; finishing the room", flush=True)
                        budget_room = visit_room
                    visit_fought = True
                    if budget_room is not None and visit_room == budget_room:
                        budget_fought = True  # this room has had its fight: a further one stops the run
                    outcome = record["outcome"]
                    if arm is not None and on_episode_end is not None:
                        on_episode_end(record, rec)  # before a rescue: it may die, or never return
                    limited = rescue_fn is not None and outcome == "step_limit"
                    try:
                        if limited:
                            outcome = _rescue_room_state(bridge.policy_obs() or {}, visit_room)
                            if outcome is None:
                                outcome = _rescue_room(env, bridge, c, rec, rescue_fn, record, visit_room,
                                                       a.seed + episode, step_limit(combat_cfg, room),
                                                       guard_step, pause_for_override, retry_room=bool(visit_truncations))
                            if outcome == "input_lost":
                                return INPUT_LOST
                    finally:
                        if limited and arm is not None and on_rescue_end is not None:
                            # `metrics` stops with the scored fight.
                            ledger = (env.metrics_message.data.get("info") or {}) if env.metrics_message else {}
                            # A copy: `record` is a row of episodes.jsonl. Without a
                            # rescue the room was over at the limit, or a stop came.
                            on_rescue_end({"rescue_outcome": outcome, **record,
                                           "room_hp_end": ledger.get("heroHealth"),
                                           "room_max_hp_end": ledger.get("heroMaxHealth")}, rec)
                    if outcome in ("step_limit", "timeout"):
                        if not retry_truncated_visit():
                            break
                    elif outcome in ("cleared", "dead", "interrupted", "room_changed"):
                        visit_truncations = 0
                    else:
                        print("episode truncated; stopping so the scene can be checked", flush=True)
                        break
                    stall_since = time.monotonic()  # the watchdog times the room after the fight (review)
                    continue
                if boon_pending and _boon_menu_closed(o):
                    macro.boon_menu_closed()
                    boon_pending = False
                    run_gifts.picked_boon(picked_subject)
                    picked_subject = None
                    boon_redraw_pending = False
                if o.get("boonMenu"):
                    boon_pending = True
                    menu_started = time.monotonic()
                    print("boon menu", o["boonMenu"], flush=True)
                    time.sleep(0.8)  # the menu ignores input for its first 0.5 s
                    reroll = {}
                    picked = None
                    pick_returned = False
                    try:
                        picked = macro.pick_boon(reroll_log=reroll)
                        pick_returned = True
                    finally:
                        if pick_returned or reroll:
                            _run_log(rec, "boons", room=room.get("name"), depth=room.get("depth"),
                                     subject=o["boonMenu"].get("subject"), choice=picked,
                                     **({"reroll": reroll} if reroll else {}))
                    print("picked", picked, flush=True)
                    if picked is None:
                        current = (bridge.policy_obs() or {}).get("boonMenu") or {}
                        boon_redraw_pending = boon_redraw_pending or bool(reroll)
                        if boon_redraw_pending or not current.get("options"):
                            macro.pause_shop_budget(time.monotonic() - menu_started)
                            continue
                        print("no eligible boon card;",
                              "giving up the escape" if styx.on_route(room.get("name")) else "stopping", flush=True)
                        if give_up_styx(room.get("name"), "boon_menu"):
                            continue
                        break
                    boon_redraw_pending = False
                    picked_subject = o["boonMenu"].get("subject")
                    # The menu takes a moment to close after a pick; only click
                    # again if it is still open after that (seen as double picks).
                    t0 = time.monotonic()
                    while time.monotonic() - t0 < 4.0:
                        try:
                            # A frozen game would keep showing the old menu.
                            pause.check_observations(bridge.latest_obs)
                            if _boon_menu_closed(bridge.policy_obs() or {}):
                                break
                        except ObservationStalled as error:
                            seconds = pause_for_override(error, room=room.get("name"))
                            t0 += seconds
                            menu_started += seconds
                            continue
                        time.sleep(0.2)
                    if _boon_menu_closed(bridge.policy_obs() or {}):
                        macro.boon_menu_closed()
                        boon_pending = False
                        run_gifts.picked_boon(picked_subject)
                        picked_subject = None
                    macro.pause_shop_budget(time.monotonic() - menu_started)
                    continue
                if (o.get("hero") or {}).get("lastStands") is not None:
                    last_stands = o["hero"]["lastStands"]  # the pips; a dialogue can hide them
                if "Dialog" not in (o.get("screens") or ()):
                    dialog_clicks = 0
                if o.get("screens"):
                    # Dialogue advances with a left click (verified live); other
                    # overlays are logged so they can be handled explicitly later.
                    print("screen open", o["screens"], flush=True)
                    if styx.RUN_CLEAR in o["screens"] and "Dialog" not in o["screens"]:
                        # Its close button answers Cancel; the click is for the
                        # case that the boon list beside it takes the key. The
                        # room watchdog bounds the tries.
                        if temple.end_presses % 2:
                            clicks = styx.RUN_CLEAR_CLICKS
                            macro.click_ui(*clicks[temple.end_presses // 2 % len(clicks)],
                                           ready=lambda seen: styx.RUN_CLEAR in (seen.get("screens") or ()))
                        else:
                            macro.close_screen()
                        temple.end_presses += 1
                        time.sleep(1.5)
                        continue
                    response = overlay_response(o["screens"])
                    if response == "dialog":
                        if name == HALL and visits.used("company"):
                            # Finish any native scene still open after the optional stop.
                            now = time.monotonic()
                            if advance_hall_dialogue(macro, o) or now - hall_talk[1] > 2 * HALL_TALK_GRACE_S:
                                hall_talk = now, now
                            hall_talk = hall_talk[0], now
                            if now - hall_talk[0] < HALL_TALK_GRACE_S:
                                time.sleep(0.2)
                                continue
                            # A choice whose buttons are not reported: the usual
                            # clicks, or the House watchdog would end the session.
                        next_click = dialog_clicks + 1
                        if (not (surface or boat_return) and next_click > DIALOG_CLICKS_BEFORE_CHOICE
                                and next_click % 2 == 0):
                            # Still open after several text-box clicks: a choice
                            # is waiting (Sisyphus: Healing / Darkness / Obol).
                            # The bridge does not export the choices yet; their
                            # order is fixed (live 2026-11-28: 74 clicks on the box).
                            choice = dialog_choice(room.get("name"), last_stands)
                            print("dialogue choice", choice, "Defiances left", last_stands, flush=True)
                            macro.click_ui(*choice)
                        else:
                            macro.click_ui(1150, 850)  # on the text box, away from choices
                        dialog_clicks = next_click
                    elif response == "close":
                        if closed_at is not None and frame is not None and frame <= closed_at + CLOSE_SETTLE_FRAMES:
                            time.sleep(0.2)  # may be a frame from before the Esc took effect
                            continue
                        if shop_open:
                            # The same opening on a fresh frame: the Esc was missed.
                            # Retried, not charged as a reopening (review), but
                            # bounded on its own; the bound is checked before the
                            # next Esc, so a last retry that works is seen (review).
                            if close_retries >= MAX_CLOSE_RETRIES:
                                print("a shop does not close in", room.get("name"), "; stopping", flush=True)
                                close_retries = 0
                                if give_up_styx(room.get("name"), "shop"):
                                    continue
                                break
                            macro.close_screen()
                            close_retries += 1
                            closed_at = frame
                            continue
                        macro.close_screen()
                        closed_at = frame
                        shop_open, close_retries = True, 0
                        shop_closes += 1
                        # Reopened in the same visit (a pickup or door approach next
                        # to the shop presses interact again): counted on its own,
                        # not against the door budget (review: a shop close plus
                        # door misses ended a room that would have left), and the
                        # run stops when the same visit keeps reopening it. No step
                        # back: the hero is frozen while the screen fades, and a
                        # blind step can land on a plate or lava (review).
                        if shop_closes - 1 > MAX_SHOP_REOPENINGS:
                            print("a shop keeps opening in", room.get("name"), "; stopping", flush=True)
                            if give_up_styx(room.get("name"), "shop"):
                                continue
                            break
                    elif response == "book":
                        macro.close_blocking_screens()  # the room watchdog bounds the tries
                    elif response == "interact":
                        macro.interact()
                    time.sleep(0.8)
                    continue
                if (o.get("hero") or {}).get("lava") and not room.get("combat"):
                    # Whether or not that works, the pass goes on (handoff 300).
                    print("left standing in lava;", "walked out" if macro.leave_lava() else "still in it", flush=True)
                if macro.use_interactable("curePool"):
                    time.sleep(0.8)
                    continue
                pickups = collectable_pickups(o)
                if pickups:
                    shopping = any(is_ware(p, o) for p in pickups)
                    started = time.monotonic()
                    collected = macro.collect_pickups()
                    # Only the ware part of the pass has its own allowance; walks
                    # to ordinary pickups still count for the room watchdog
                    # (Claude review of 57d93a0).
                    shop_seconds = time.monotonic() - started - (macro.nonware_pickup_seconds() or 0.0)
                    ware_pressed = shopping and macro.last_pass_pressed_ware()
                    if collected > 0:
                        print("collected", collected, flush=True)
                    if collected > 0 or ware_pressed:
                        settle = time.monotonic()
                        time.sleep(0.5)
                        if ware_pressed:
                            # A boon menu may already be open during this wait; it
                            # is not shopping time (Codex review of 57d93a0). Only
                            # after a ware press (Codex review of 5affe9f).
                            macro.pause_shop_budget(time.monotonic() - settle)
                            shop_seconds += time.monotonic() - settle
                    if shopping:
                        stall_since += max(0.0, shop_seconds)
                    # A pickup can open a menu without disappearing at once,
                    # and a press can open another screen; handle it before
                    # fountains and doors (Claude review of 1567bb8,
                    # Antigravity re-review of 1fc3f94).
                    after = macro.obs() or {}
                    if (run_gifts.active or collected > 0 or ware_pressed or macro.last_pass_pressed()
                            or after.get("boonMenu") or after.get("screens")):
                        continue
                if macro.use_interactable("fountain"):
                    time.sleep(0.8)
                    continue
                if surface:
                    # The first room's way out opens as he walks up to it and is
                    # no door; in the second Persephone's talk ends the run.
                    npc = styx.persephone(o) if room.get("name") == styx.SURFACE_STORY else None
                    road = styx.ROADS.get(room.get("name"))
                    hx, hy = macro.hero_xy()
                    # For the ending she stands about 690 units beyond the road's
                    # end (live143): from there he walks up to her.
                    if npc and None not in (hx, hy) and (
                            npc.get("usePrompt") or math.hypot(npc["x"] - hx, npc["y"] - hy) < 400
                            or road and math.hypot(road[-1][0] - hx, road[-1][1] - hy) < ROAD_END_NEAR):
                        macro.talk_to(npc.get("id"), npc["x"], npc["y"], timeout=12)
                    elif road and macro.walk_road(road, until=lambda seen: bool(
                            (styx.persephone(seen) or {}).get("usePrompt"))):
                        macro.interact()
                    time.sleep(0.2)
                    continue
                macro.wanted_door = heart = temple.heart_wing(o)
                temple.seek_heart(heart)
                if heart is not None:
                    print("Styx hub: badly hurt, a Heart wing before Cerberus", flush=True)
                elif temple.wants_cerberus(o):
                    print("Styx hub: taking the sack to Cerberus", flush=True)
                    talked = macro.feed_cerberus()
                    temple.cerberus_tried(talked)
                    _run_log(rec, "styx", event="cerberus", depth=room.get("depth"), talked=talked, tries=temple.tries)
                    continue
                doors = o.get("doors") or []
                if (room.get("name") == styx.SACK_ROOM and fountain_retries < MAX_FOUNTAIN_RETRIES
                        and doors and not any(d.get("lit") for d in doors)
                        and any(i.get("kind") == "fountain" and i.get("ready") for i in o.get("interactables") or ())):
                    # This exit waits on the fountain too: a press that missed is made again.
                    fountain_retries += 1
                    macro.allow_fountain_again()
                    time.sleep(0.5)
                    continue
                # Once peace is made Hades only talks in his room, and opens the way.
                tracked_characters = characters.tracked_room(o)
                npcs = seen_characters if tracked_characters else characters.policy_rows(o)
                drawn_npcs = characters.visible(o)
                story = ("Story" in (room.get("name") or "")
                         or room.get("name") == styx.BOSS and not visit_fought
                         and (bool(npcs) or time.monotonic() - visit_started > PEACE_WAIT_S))
                if (doors and not room.get("combat") and room.get("exitsUnlocked") is False
                        and not any(d.get("lit") for d in doors) and not collectable_pickups(o)
                        and not o.get("interactables")
                        and (story or (visit_fought and (npcs or tracked_characters and sightings.seen)))):
                    # A story room's exit waits on its character. So does a
                    # fought room's when a character stays after the fight:
                    # Thanatos's kill contest (live087, C_Combat05) leaves him
                    # usable and the exits locked until the hero talks to him
                    # (HandleThanatosEncounterReward, Interactables.lua:663;
                    # ThanatosExit unlocks them, RoomPresentation.lua:4983).
                    hx, hy = macro.hero_xy()
                    label = "story room" if story else "locked room"
                    key = (room.get("name"), room.get("depth"), runs_started)
                    if key not in tried_npcs:
                        tried_npcs.clear()
                        npc_places.clear()
                        npc_still.clear()
                    tried = tried_npcs.setdefault(key, {})
                    sought_id = npc_again if npc_renewed == key else None
                    if sought_id is not None:
                        npcs = [n for n in npcs if n["id"] == sought_id]
                        drawn_npcs = [n for n in drawn_npcs if n["id"] == sought_id]
                    if tracked_characters and not drawn_npcs:
                        npc_still.clear()
                        now = time.monotonic()
                        end = min(now + search_left, stall_since + ROOM_STALL_S - CHARACTER_TALK_RESERVE_S)
                        waiting_for_reward = (not story and not tried
                                              and now - stall_since < CHARACTER_LOCK_SETTLE_S)
                        if (not waiting_for_reward and now < end and len(search_places) < CHARACTER_SEARCH_TRIES
                                and sum(search_refused.values()) < CHARACTER_SEARCH_REFUSALS
                                and sightings.places != search_over
                                and o.get("pickupsComplete") is not False):
                            places = [(n["x"], n["y"]) for n in npcs]
                            goal = macro.search_character(search_places, search_refused, end, npc_id=sought_id,
                                                          remembered=places)
                            spent = time.monotonic() - now
                            search_left -= spent
                            if goal is False:  # until he is seen somewhere else
                                search_over = dict(sightings.places)
                            if goal:
                                _run_log(rec, "stalls", event="character_search", room=room.get("name"),
                                         depth=room.get("depth"), goal=goal, seconds=spent)
                                continue
                        time.sleep(0.2)
                        continue
                    if tracked_characters:
                        npcs = drawn_npcs
                    if npcs:
                        # The mod's in-run character rows: one with a drawn prompt
                        # first, then ones not yet tried in this room, nearest
                        # first (review: Bouldy can be nearer than Sisyphus).
                        def rank(n):
                            # Fewest approaches first, so characters take turns
                            # (reviews of eb1a2a5: a nearer failed Bouldy kept
                            # winning over Sisyphus's unfinished ring search, and
                            # Bouldy's dialogue opens every time without unlocking
                            # the exit); a drawn prompt, then distance, break ties.
                            return (tried.get(n.get("id"), 0), not n.get("usePrompt"),
                                    math.hypot(n["x"] - (hx or 0), n["y"] - (hy or 0)))
                        if sum(tried.values()) >= MAX_STORY_APPROACHES:
                            # Each dialogue counts as progress for the watchdog,
                            # so alternating characters could loop for ever
                            # (Claude review of 481d6b9).
                            if story:
                                print(label + ": exit still locked after", sum(tried.values()),
                                      "approaches; giving up the escape", flush=True)
                                if give_up_styx(room.get("name"), "talk"):
                                    continue
                                # Elsewhere too it costs the escape and not the
                                # session (live129 ended after 28 minutes here).
                                if not styx.on_route(room.get("name")):
                                    # The last talk may open the door just now
                                    # (Codex's review): look again first.
                                    time.sleep(STORY_LAST_LOOK_S)
                                    last = bridge.policy_obs() or {}
                                    if ((last.get("room") or {}).get("exitsUnlocked") is not False
                                            or (last.get("room") or {}).get("name") != room.get("name")
                                            or last.get("screens")
                                            or any(d.get("lit") for d in last.get("doors") or ())):
                                        continue
                                    _run_log(rec, "stalls", event="talk_give_up", room=room.get("name"),
                                             depth=room.get("depth"))
                                    if give_up_run(o):
                                        continue
                                break
                            # Thanatos teleports about 5 s after his contest: all
                            # twelve were spent where no way led to him, and the
                            # hero stood until the watchdog (live137, handoff 374).
                            # Given again once only, so not while he still walks.
                            clock = time.monotonic()
                            for missing in npc_still.keys() - {n["id"] for n in drawn_npcs}:
                                del npc_still[missing]
                            for n in drawn_npcs:
                                at = n["x"], n["y"]
                                if npc_still.get(n.get("id"), (None,))[0] != at:
                                    npc_still[n.get("id")] = at, clock
                            # Only one drawn where he now stands: nobody sees more.
                            moved = next((n for n in drawn_npcs if n.get("id") in npc_places
                                          and math.dist(npc_places[n["id"]], (n["x"], n["y"])) > TALK_RING_MOVED
                                          and clock - npc_still[n["id"]][1] >= NPC_SETTLES_S), None)
                            if npc_renewed != key and moved:
                                print(label + ": the character has moved; approaching again", flush=True)
                                _run_log(rec, "stalls", event="talk_renewed", room=room.get("name"),
                                         depth=room.get("depth"), approaches=sum(tried.values()),
                                         before=npc_places[moved["id"]], after=(moved["x"], moved["y"]))
                                npc_renewed, npc_cap_logged = key, None
                                npc_again = moved["id"]
                                tried.clear()
                                continue
                            # A fought room: stop approaching and leave the stop
                            # to the room watchdog, which can give up the run and
                            # keep the batch going (lead review of a8c75b5, task 142).
                            if npc_cap_logged != key:
                                print(label + ": exit still locked after", sum(tried.values()),
                                      "approaches; waiting for the room watchdog", flush=True)
                                npc_cap_logged = key
                            time.sleep(0.2)
                            continue
                        npc = min(npcs, key=rank)
                        npc_places.setdefault(npc.get("id"), (npc["x"], npc["y"]))
                        print(label + ": approaching character", npc.get("id"), flush=True)
                        gift = (run_gifts.enabled and name in STORY_GIFT_ROOMS
                                and (name != PATROCLUS_ROOM or known_keepsakes is not None
                                     and (SPEARPOINT in known_keepsakes or not run_gifts.spearpoint_attempted)))
                        if gift:
                            macro.talk_to(npc.get("id"), npc["x"], npc["y"], timeout=12, gift=True)
                        else:
                            macro.talk_to(npc.get("id"), npc["x"], npc["y"], timeout=12)
                        if not run_gifts.active:
                            tried[npc.get("id")] = tried.get(npc.get("id"), 0) + 1  # success too
                    else:
                        exit_door = min(doors, key=lambda d: math.hypot(d["x"] - (hx or 0), d["y"] - (hy or 0)))
                        print("story room: seeking the character", flush=True)
                        macro.seek_conversation(exit_door["x"], exit_door["y"])
                    continue
                if any(d.get("lit") for d in o.get("doors") or []):
                    if (codex_enabled and codex_looks < 2 and name in STORY_GIFT_ROOMS
                            and (name, room.get("depth"), runs_started) in tried_npcs and codex_page.may_open(o)):
                        # The talk is over and he still stands beside them: read their
                        # page, on which later talks and gifts can wait (409).
                        status = codex_page.read_page(macro, visit_room)
                        print("Codex page beside the character:", status, flush=True)
                        _run_log(rec, "codex", room=name, depth=room.get("depth"), status=status)
                        # Nothing was pressed after "not_now": one more look.
                        codex_looks += 1 if status == "not_now" else 2
                        codex_refusals = codex_refusals + 1 if status == "not_opened" else 0
                        if codex_refusals >= 2 or status == "not_closed":
                            codex_enabled = False  # no Codex, or it will not go: not again this session
                        continue
                    if (fishing_enabled and (o.get("fishing") or {}).get("phase") in ("casting", "reeling")
                            and time.monotonic() < macro.fishing_until):
                        # An interrupted cast can still be on screen when the run resumes.
                        started = time.monotonic()
                        time.sleep(0.05)
                        stall_since += time.monotonic() - started
                        continue
                    after_boss = "PostBoss" in (room.get("name") or "")
                    if (not well_tried and (o.get("well") or after_boss) and ROOM_STALL_S
                            - (time.monotonic() - stall_since) >= WELL_SEEK_S + WELL_VISIT_S + DOOR_ATTEMPT_S):
                        current = macro.obs()
                        if macro._geometry_visit(current) == visit_room:
                            missed = macro._door_walk_failures.get(visit_room)
                            door = macro._door_by_misses(current, missed)
                            target = well_target(current, door)
                            if target is None and after_boss and may_visit(current, door):
                                well_tried = True  # it is sought once
                                started = time.monotonic()
                                target = seek_well(macro, door)
                                if target is None:  # else a failed search would leave no trace
                                    at = (macro.obs().get("hero") or {})
                                    _run_log(rec, "wells", room=room.get("name"), depth=room.get("depth"),
                                             seconds=time.monotonic() - started, sought=True,
                                             x=at.get("x"), y=at.get("y"))
                            if target is not None:
                                well_tried = True
                                started = time.monotonic()
                                result = buy_at_well(macro, target, special=bool(
                                    a.use_special or getattr(a, "nova_weave", False)
                                    or getattr(a, "sword_trial", False)
                                    or (current.get("hero") or {}).get("weapon") == RAIL))
                                _run_log(rec, "wells", room=room.get("name"), depth=room.get("depth"),
                                         seconds=time.monotonic() - started, **result)
                                after_well = bridge.latest_obs
                                well_frame = after_well.frame if after_well is not None else frame
                                if result["store_remaining"]:
                                    # Its Escape may still be taking effect.
                                    closed_at, shop_open, close_retries = well_frame, True, 0
                                # Recheck rewards and overlays before the door, including a
                                # purchase that placed a consumable under the hero.
                                continue
                    if (fishing_enabled and budget_room is None and (spot := fishing_spot(o))
                            and not macro.fishing_tried):
                        started = time.monotonic()

                        def log_fishing(event, **fields):
                            nonlocal fish_to_turn_in
                            if fields.get("shown_result") in ("good", "perfect"):
                                fish_to_turn_in = True
                            _run_log(rec, "fishing", event=event, room=room.get("name"),
                                     depth=room.get("depth"), **fields)

                        try:
                            fish(macro, spot, log_fishing)
                        finally:
                            stall_since += time.monotonic() - started
                        continue  # Refresh the frame before choosing the door.
                    start = room.get("name")
                    # The clip boundary is marked just before the press, once the
                    # capture has footage, so the press and the transition are on
                    # the next clip (review: marked after the press, a restarted
                    # capture could miss them unnoticed).
                    last_frame = None

                    def before_door_press():
                        nonlocal last_frame
                        rec.cut_clip()
                        pre_press = bridge.latest_obs
                        last_frame = pre_press.frame if pre_press is not None else None

                    door = macro.take_door(budget=min(DOOR_ATTEMPT_S, max(
                                               0.0, ROOM_STALL_S - (time.monotonic() - stall_since))),
                                           before_press=before_door_press)
                    print("door", door and (door.get("reward") or "without an icon"), flush=True)
                    if door is None:
                        # Could not reach the exit. Give up rather than loop for
                        # minutes (live 2026-11-26: 26 attempts in one room).
                        if heart is None and count_door_failure():  # the Heart's walks have their own limit
                            print("cannot reach a door in", start,
                                  "; giving up the escape" if styx.on_route(start) else "; stopping", flush=True)
                            if give_up_styx(start, "door"):
                                continue
                            break
                        continue
                    t0 = time.monotonic()
                    loading = False  # a LoadScreen was seen: the press worked
                    outcome = "refused"
                    idle_pose = idle_since = None
                    exit_started = False
                    press_wait = DOOR_PRESS_WAIT_S
                    while (now := time.monotonic()) - t0 < (DOOR_LOAD_WAIT_S if loading else press_wait):
                        c.check_stop()
                        latest = bridge.latest_obs
                        arrived = bridge.policy_obs() or {}
                        # The post-boss map plays automatically before LoadScreen.
                        # Keep the accepted press in this wait so the room is counted.
                        loading = (loading or arrived.get("screen") == "LoadScreen"
                                   or "BiomePresentation" in (arrived.get("screens") or ()))
                        if not loading:
                            try:
                                pause.check_observations(latest)
                            except ObservationStalled as error:
                                # A press was already sent. Keep waiting for its
                                # result, and measure any refusal on new frames.
                                t0 += pause_for_override(error, room=start)
                                idle_pose = idle_since = None
                                continue
                        arrived_room = (arrived.get("room") or {}).get("name")
                        if (arrived.get("screen") != "LoadScreen"
                                and arrived_room not in (None, start)):
                            rooms_left += 1
                            outcome = "left"
                            break
                        if not loading and (arrived.get("screens") or arrived.get("boonMenu")):
                            # The press opened a screen (shop, Pool, dialogue, boon
                            # menu): the main loop handles it, and shops have their
                            # own budget; not a refused door (Antigravity review of 0662ad2).
                            outcome = "screen"
                            break
                        if start == styx.BOSS and arrived_room == start and arrived.get("hud") is False:
                            # After the ending, this door can play the narrated
                            # surface death here before the House loads.
                            press_wait = HADES_OUTRO_WAIT_S
                        if not loading and not exit_started:
                            # An accepted press can hide the HUD or start an exit
                            # walk before LoadScreen (live070d, A_Combat03).
                            if arrived.get("hud") is False or arrived.get("screen") not in (None, "InGameUI"):
                                exit_started = True
                            elif latest is None or time.time() - latest.t >= pause.observation_timeout:
                                idle_pose = idle_since = None
                            elif latest.frame is not None and (last_frame is None or latest.frame > last_frame):
                                last_frame = latest.frame
                                observed = latest.data.get("obs") or {}
                                hero_after = observed.get("hero") or {}
                                pose = hero_after.get("x"), hero_after.get("y")
                                if (observed.get("room") or {}).get("name") != start or None in pose:
                                    idle_pose = idle_since = None
                                elif idle_pose is None:
                                    idle_pose, idle_since = pose, now
                                elif math.dist(idle_pose, pose) > DOOR_EXIT_MOVE:
                                    exit_started = True
                                elif now - idle_since >= DOOR_IDLE_RETRY_S:
                                    break
                        time.sleep(0.2)
                    if outcome == "refused" and not loading:
                        # The press changed nothing (live032: A_Combat09 refused
                        # presses from 213 units for minutes): a failed attempt
                        # too (Antigravity review of 64b1545). A slow load is not.
                        print("door press refused in", start, flush=True)
                        macro.record_door_refusal()
                        if first_door_refusal is None:
                            first_door_refusal = t0
                        if count_door_failure():
                            print("cannot use a door in", start,
                                  "; giving up the escape" if styx.on_route(start) else "; stopping", flush=True)
                            if give_up_styx(start, "door"):
                                continue
                            break
                    continue
                c.apply(Action())
                time.sleep(0.2)
            except InputOverride as error:
                # Re-plan from the next observation instead of replaying a
                # macro input that may now target a different menu or room.
                pause_for_override(error, room=visit_room[0] if visit_room else None)

        c.release_all()  # Neutral input without a fresh focus or cursor check on exit.
    print("done; rooms left", rooms_left, "episodes", episode, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
