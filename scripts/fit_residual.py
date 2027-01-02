"""Screen a frozen candidate for live randomised evaluation against the teacher."""

import argparse
import json
from pathlib import Path

import torch

from agent.learn.pooled import DEFAULT_LAMBDA, SCREEN_LEVEL, fit_pool, load_pool, rollout_run
from agent.learn.residual import FEATURE_VERSION, OPTIONS, ResidualPolicy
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
    parser.add_argument("--gae-lambda", type=float, default=DEFAULT_LAMBDA, choices=(DEFAULT_LAMBDA,))
    parser.add_argument("--exploratory", action="store_true", help="log a diagnostic fit without saving a candidate")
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
        critic_version = load_critic(args.critic, policy)
        rows = load_pool(paths, policy.critic)
        look = len(rows.sessions)
        folders = {rollout_run(path).parent for path in paths}
        if len(folders) != 1:
            parser.error("The run folders must lie side by side: their looks share one log")
        log = folders.pop() / "pooled_fits.jsonl"
        settings = {"sessions": [str(run) for run in rows.sessions],
                    "inputs": sorted({str(path.resolve()) for path in paths}),
                    "seed": args.seed, "lambda": args.gae_lambda, "critic": str(args.critic.resolve())}
        previous = []
        if log.exists():
            with log.open() as stream:
                previous = [json.loads(line) for line in stream if line.strip()]
        official = [item for item in previous if not item["exploratory"] and item["result"] != "refused"]
        explored = sum(item["exploratory"] and item["look"] == look for item in previous)
        entry = {"look": look, "exploratory": args.exploratory, "after_exploratory": explored, "settings": settings}

        def record(**outcome):
            with log.open("a") as stream:
                print(json.dumps({**entry, **outcome}), file=stream)

        if not args.exploratory:
            refusal = ""
            if any(item["look"] == look and item["settings"] != settings for item in official):
                refusal = "Different settings already used at this look; use --exploratory"
            elif left_out := sorted({str(rollout_run(path)) for item in official
                                     for path in set(item["settings"]["inputs"]) - set(settings["inputs"])}):
                refusal = f"Visits of an earlier look are left out, from {', '.join(left_out)}"
            if refusal:
                record(result="refused", reason=refusal)
                parser.error(refusal)
        result = fit_pool(rows, seed=args.seed, lam=args.gae_lambda, look=look)
        record(result="passed" if result["scorer"] is not None else "withheld",
               room=result["room_value"], lambda_one=result["observed_value"])
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print("Contrasts target the overlap population, weighted by the harmonic assignment information "
          "of teacher and option. Intervals use attempt totals.")
    print("Option | Stratum | Choices | Option/teacher draws | Attempts | Reward (95% CI) | % max HP-equivalent (95% CI)")
    for (option, label), effect in result["effects"].items():
        print(f"{option} | {label} | {effect['choices']} | {effect['trials']}/{effect['teacher_trials']} | "
              f"{effect['groups']} | {_format_result(effect, 1)} | {_format_result(effect, 10)}")
    print(f"GAE lambda {args.gae_lambda} | session count {look} | scheduled looks 4, 8, 12")
    print(f"Rescue deaths charged at step-limit handoff: {rows.rescue_death.sum()}")
    for title, key in (("GAE", "room_value"), ("lambda 1", "observed_value")):
        value = result[key]
        print(f"Held-attempt gain per learner room, {title} ({value['groups']} attempts), "
              f"reward {_format_result(value, 1)}, % max HP-equivalent {_format_result(value, 10)}")
    for (arm, option), (bad, count) in sorted(rows.diagnostics.items(), key=str):
        label = "all options" if option is None else OPTIONS[option] if option >= 0 else "no draw"
        print(f"Visits with a fault, pause or stop | {arm} | {label} | {bad}/{count} ({bad/count:.1%})")
    for arm, path, option, reason in rows.missing_visits:
        print(f"Draw without a row | {arm} | {OPTIONS[option]} | {reason} | {path}")
    for arm, (left_out, total) in sorted(rows.excluded.items()):
        print(f"Visits left out | {arm} | {left_out}/{total} ({left_out/total:.1%})")
    if rows.bounded:
        print(f"Schema 2 visits cut by a fault of the learner: {rows.bounded}. A candidate must pass with either "
              "value for all their unrecorded rests. The figures here are those of the less favourable one.")
        for bound, (value, passed) in result["bounds"].items():
            print(f"Rest worth {bound:+.2f} | room gain {_format_result(value, 1)} | {'passed' if passed else 'withheld'}")
    if explored:
        print(f"{explored} exploratory fits were made at this look before this one. Read its intervals with that in mind.")
    print(f"Room screen level {SCREEN_LEVEL:.1%} | attempts that played a held-out override {result['override_attempts']}")
    if result["agreement"] is not None:
        print("Refit shares:", dict(zip(OPTIONS, result["refit_shares"], strict=True)))
        print("Fold majority shares:", dict(zip(OPTIONS, result["majority_shares"], strict=True)))
        print("Candidate shares:", dict(zip(OPTIONS, result["consensus_shares"], strict=True)))
        print(f"Refit and fold majority action agreement: {result['agreement']:.1%}")
        print(f"Saved rule differs from held-out vote on {result['held_disagreement']:.1%} of choices.")
    print("Room estimates sum single-choice gains under logged continuation. Reward includes more than HP.")
    if result["scorer"] is not None and args.exploratory:
        print("An exploratory fit saves no candidate. Output left untouched.")
        return 0
    if result["scorer"] is None:
        print("Offline candidate screen did not pass at a scheduled look. Output left untouched.")
        return 0
    policy.pooled = result["scorer"]
    policy.pooled.provenance["inputs"] = sorted({str(path.resolve()) for path in paths})
    policy.pooled.provenance["source_features"]["critic"] = critic_version
    policy.pooled.provenance["after_exploratory"] = explored
    policy.pooled.provenance["critic"] = str(args.critic.resolve())
    save_checkpoint(args.out, ResidualTrainer(policy, seed=args.seed))
    if {*rows.feature_versions, critic_version} != {FEATURE_VERSION}:
        print(f"Fitted on feature versions {rows.feature_versions} with a version {critic_version} critic, played with version {FEATURE_VERSION} "
              "(marked as source_features in the checkpoint).")
    print(f"Saved candidate to {args.out}. Only live randomised evaluation against the teacher can show improvement.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
