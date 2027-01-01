"""Train or evaluate corrections to the heuristic through the regular macro runner."""

import argparse
from dataclasses import asdict
from pathlib import Path
import sys

import torch

# Importing residual initialises the teacher before the macro runner.
from agent.learn.residual import ResidualPolicy
from agent.learn.live import backup_training_save, run_agent as runner
from agent.learn.records import checkpoint_reference, require_episode_clip
from agent.learn.residual_live import BOSS_DAMAGE, DAMAGE_BUDGET, NORMAL_DAMAGE, REWARD, ResidualRun
from agent.learn.residual_ppo import ResidualTrainer, load_checkpoint, load_critic, save_checkpoint
from agent.learn.network import resolve_device, seed_training


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, allow_abbrev=False,
        epilog="The remaining options go to the macro runner. Use --runner-help to list them.",
    )
    parser.add_argument("--resume", type=Path, help="continue from this residual checkpoint")
    parser.add_argument("--critic", type=Path, help="start with the critic weights in this residual checkpoint")
    parser.add_argument("--evaluate", action="store_true", help="sample from a frozen --resume policy")
    parser.add_argument("--device", choices=("cpu", "mps", "auto"), default="cpu")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--runner-help", action="store_true")
    args, options = parser.parse_known_args(argv)
    if args.runner_help:
        return runner.main(["--help"])
    if args.resume is not None and args.critic is not None:
        parser.error("--resume already includes a critic")
    if args.evaluate and args.resume is None:
        parser.error("--evaluate requires --resume")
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
        else:
            trainer = ResidualTrainer(ResidualPolicy().to(device), seed=args.seed)
            if args.critic is not None:
                load_critic(args.critic, trainer.policy)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))

    session = ResidualRun(trainer, evaluate=args.evaluate, first_arm=args.seed)

    def prepare_run(parsed):
        backup = backup_training_save(parsed.save_slot)
        return {"slot": parsed.save_slot, "save_backup": str(backup)}

    def episode_end(record, recorder):
        require_episode_clip(record, recorder)
        session.episode_end(record, recorder)

    status = runner.main(
        ["--name", "residual-eval" if args.evaluate else "residual-ppo", "--rooms", str(sys.maxsize),
         "--seed", str(args.seed), *options],
        correction=session, reward_config=REWARD, prepare_run=prepare_run, require_clips=True,
        on_episode_end=episode_end, extra_meta={"device": str(device), "evaluate": args.evaluate, **references},
        extra_configs={"residual_ppo": asdict(trainer.config),
                       "residual_reward": {**asdict(REWARD), "enemy_health_weight": NORMAL_DAMAGE,
                                           "boss_phase_weight": BOSS_DAMAGE, "damage_budget": DAMAGE_BUDGET}},
    )
    if session.recorder is not None and status != runner.CLIP_FAILED and not args.evaluate:
        final = session.recorder.dir / "checkpoints" / "final.pt"
        save_checkpoint(final, trainer)
        print("checkpoint", final, flush=True)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
