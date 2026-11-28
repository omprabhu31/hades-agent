"""Evaluate a saved combat policy through the regular recorded macro runner."""

import argparse
from dataclasses import asdict

import numpy as np
import torch

from agent.learn.live import add_live_arguments, run_live, validate_live_arguments
from agent.learn.network import load_checkpoint, resolve_device, seed_training
from agent.learn.records import checkpoint_reference, require_episode_clip
from agent.policy import UnstickConfig, UnstickPolicy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_live_arguments(parser, name="learned-eval")
    parser.add_argument("--greedy", action="store_true", help="take each head's argmax instead of seeded sampling")
    parser.add_argument("--no-unstick", action="store_true",
                        help="evaluate the bare network; by default it gets the same UnstickPolicy wrapper as the heuristic")
    args = parser.parse_args(argv)
    try:
        validate_live_arguments(args)
        device = resolve_device(args.device)
        reference = checkpoint_reference(args.checkpoint)
        seed_training(args.seed)
        policy, _ = load_checkpoint(args.checkpoint, device)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    generator = torch.Generator().manual_seed(args.seed)

    class _Network:
        """Adapter so UnstickPolicy can wrap the network like the heuristic."""
        reflex_movement = False

        def __init__(self) -> None:
            self.observation = None

        def reset(self) -> None:
            pass

        def act(self, _raw_obs):
            action, _, _ = policy.decide(self.observation, deterministic=args.greedy, generator=generator)
            return np.asarray(action, dtype=np.int64)

    def evaluate_episode(env, observation, info, after_step):
        # Live 2026-11-27 the bare network pressed into a wall for a whole room;
        # the heuristic baseline runs with the same wrapper, so both are compared
        # with the same scaffold.
        network = _Network()
        chooser = network if args.no_unstick else UnstickPolicy(network, UnstickConfig())
        total, steps = 0.0, 0
        try:
            while True:
                network.observation = observation
                action = chooser.act(info.get("raw_obs") or {})
                observation, reward, terminated, truncated, info = env.step(action)
                after_step(info)
                total += reward
                steps += 1
                if terminated or truncated:
                    return info, total, steps
        finally:
            env.close()

    return run_live(args, episode_fn=evaluate_episode, on_episode_end=require_episode_clip, policy_name="actor-critic",
                    require_clips=True,
                    extra_meta={**reference, "device": str(device), "greedy": args.greedy, "unstick": not args.no_unstick},
                    extra_configs={"policy": asdict(policy.config)})


if __name__ == "__main__":
    raise SystemExit(main())
