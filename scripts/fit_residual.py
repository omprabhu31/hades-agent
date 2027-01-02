"""Fit a frozen residual scorer on archived randomised room decisions."""

import argparse
from pathlib import Path

import torch

from agent.learn.pooled import DEFAULT_LAMBDA, fit_pool, load_pool
from agent.learn.residual import ResidualPolicy
from agent.learn.residual_ppo import ResidualTrainer, load_critic, save_checkpoint


def _format_result(result, scale):
    estimate, low, high = (result[key] for key in ("estimate", "low", "high"))
    if estimate is None:
        return "unavailable"
    interval = "CI unavailable" if low is None else f"[{low * scale:+.4f}, {high * scale:+.4f}]"
    return f"{estimate * scale:+.4f} {interval}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rollouts", metavar="ROLLOUTS", type=Path, nargs="+",
                        help="visit .npz files or run folders containing rollouts/")
    parser.add_argument("--critic", type=Path, required=True,
                        help="residual checkpoint pretrained on independent data")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--gae-lambda", type=float, default=DEFAULT_LAMBDA,
                        help="fixed before fitting the live data; calibrate in simulation")
    args = parser.parse_args(argv)
    if not 0 <= args.seed < 2**32:
        parser.error("Use a 32-bit unsigned seed")
    if args.critic.resolve() == args.out.resolve():
        parser.error("The output and input critic must use different paths")
    torch.set_num_threads(1)
    torch.manual_seed(args.seed)
    policy = ResidualPolicy()
    paths = []
    for path in args.rollouts:
        if path.is_dir():
            folder = path / "rollouts" if (path / "rollouts").is_dir() else path
            visits = sorted(folder.glob("room_*.npz"))
            if not visits:
                parser.error(f"No room archives in {folder}")
            paths.extend(visits)
        else:
            paths.append(path)
    if args.out.resolve() in {path.resolve() for path in paths}:
        parser.error("The output must use a different path from the rollouts")
    try:
        load_critic(args.critic, policy)
        rows = load_pool(paths, policy.critic)
        result = fit_pool(rows, seed=args.seed, lam=args.gae_lambda)
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print("Option | Stratum | Choices | Option/teacher draws | Attempts | Reward (95% CI) | % max HP-equivalent (95% CI)")
    for (option, label), effect in result["effects"].items():
        print(f"{option} | {label} | {effect['choices']} | {effect['trials']}/{effect['teacher_trials']} | "
              f"{effect['groups']} | {_format_result(effect, 1)} | {_format_result(effect, 10)}")
    print(f"GAE lambda {args.gae_lambda} | fold ridge penalties {result['penalties']}")
    print(f"Rescue deaths charged at step-limit handoff: {rows.rescue_death.sum()}")
    for unit in ("choice", "room"):
        value = result[f"{unit}_value"]
        print(f"Held-attempt gain per {unit} ({value['groups']} attempts), "
              f"reward {_format_result(value, 1)}, % max HP-equivalent {_format_result(value, 10)}")
    print("Room estimates sum single-choice gains under logged continuation. Reward includes more than HP.")
    if result["scorer"] is None:
        print("No positive lower bound for both estimates. Keep the prior and collect more data. Output left untouched.")
        return 0
    policy.pooled = result["scorer"]
    save_checkpoint(args.out, ResidualTrainer(policy, seed=args.seed))
    print(f"Saved exact pooled scorer to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
