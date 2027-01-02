"""Train or evaluate corrections to the heuristic through the regular macro runner."""

import argparse
from dataclasses import asdict
from pathlib import Path
import sys

import torch

# Importing residual initialises the teacher before the macro runner.
from agent.learn.residual import ResidualPolicy
from agent.learn.live import backup_training_save, run_agent as runner
from agent.input.controller import InputStopped
from agent.learn.records import checkpoint_reference
from agent.learn.residual_live import BOSS_DAMAGE, DAMAGE_BUDGET, NORMAL_DAMAGE, REWARD, ResidualRun
from agent.learn.residual_ppo import ResidualConfig, ResidualTrainer, load_checkpoint, load_critic
from agent.learn.network import resolve_device, seed_training


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, allow_abbrev=False,
        epilog="The remaining options go to the macro runner. Use --runner-help to list them.",
    )
    parser.add_argument("--resume", type=Path, help="continue from this residual checkpoint")
    parser.add_argument("--critic", type=Path, help="start with the critic weights in this residual checkpoint")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--evaluate", action="store_true", help="choose the most probable option from --resume")
    mode.add_argument("--collect", action="store_true", help="record decisions from the frozen exploration prior")
    parser.add_argument("--keep", type=float, help="prior probability of following the teacher at a choice")
    parser.add_argument("--device", choices=("cpu", "mps", "auto"), default="cpu")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--runner-help", action="store_true")
    args, options = parser.parse_known_args(argv)
    if args.runner_help:
        return runner.main(["--help"])
    if args.resume is not None and args.critic is not None:
        parser.error("--resume already includes a critic")
    if args.evaluate and args.resume is None:
        parser.error("--evaluate requires --resume")
    if args.seed is None:
        if not args.evaluate:
            parser.error("--seed is required for collecting and training")
        args.seed = 0
    if args.keep is not None and not 0 < args.keep < 1:
        parser.error("--keep must be strictly between zero and one")
    if not 0 <= args.seed < 2**32:
        parser.error("Use a 32-bit unsigned seed")
    if "--sword-trial" in options:
        parser.error("The sword trial cannot be combined with residual room arms")
    if "--no-clips" in options:
        parser.error("Residual sessions require room clips")
    try:
        device = resolve_device(args.device)
        seed_training(args.seed)
        torch.set_num_threads(1)
        references = {}
        for key, path in (("resume", args.resume), ("critic", args.critic)):
            if path is not None:
                references[key] = checkpoint_reference(path)
        if args.resume is not None:
            trainer = load_checkpoint(args.resume, device)
            if args.collect:
                trainer.sampling.manual_seed(args.seed)
            if not (args.collect or args.evaluate) and args.keep not in (None, trainer.config.keep):
                parser.error("Resuming PPO must use the checkpoint prior")
        else:
            trainer = ResidualTrainer(ResidualPolicy().to(device),
                                      ResidualConfig(keep=.95 if args.keep is None else args.keep), seed=args.seed)
            if args.critic is not None:
                load_critic(args.critic, trainer.policy)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))

    mode = "collect" if args.collect else "evaluate" if args.evaluate else "train"
    keep = args.keep if args.keep is not None else .6 if args.collect else trainer.config.keep
    checkpoint = next(iter(references.values()), {}).get("checkpoint_sha256", "")
    session = ResidualRun(trainer, evaluate=args.evaluate, collect=args.collect, keep=keep,
                          seed=args.seed, checkpoint=checkpoint)

    def prepare_run(parsed):
        backup = backup_training_save(parsed.save_slot)
        return {"slot": parsed.save_slot, "save_backup": str(backup)}

    def episode_end(record, recorder):
        session.episode_end(record, recorder)
        if not record.get("clip"):
            session._report({"kind": "clip_unavailable", "episode": record["episode"]})

    try:
        return runner.main(
            ["--name", f"residual-{mode}", "--rooms", str(sys.maxsize),
             "--seed", str(args.seed), *options],
            correction=session, reward_config=REWARD, prepare_run=prepare_run, require_clips=False,
            on_episode_end=episode_end, extra_meta={"device": str(device), "mode": mode, **references},
            extra_configs={"residual_ppo": {**asdict(trainer.config), "keep": None if trainer.policy.pooled else keep},
                           "residual_collection": {"mode": mode, "keep": None if trainer.policy.pooled else keep,
                                                   "pooled": trainer.policy.pooled is not None, "checkpoint": checkpoint},
                           "residual_reward": {**asdict(REWARD), "enemy_health_weight": NORMAL_DAMAGE,
                                               "boss_phase_weight": BOSS_DAMAGE, "damage_budget": DAMAGE_BUDGET}},
        )
    except InputStopped as error:
        print(error, flush=True)
        return 0
    finally:
        session.finish()


if __name__ == "__main__":
    raise SystemExit(main())
