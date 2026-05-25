from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Any

from dqn_agent import (
    DQNPolicyNetwork,
    PolicyLoadError,
    ReplayBuffer,
    load_policy_bundle,
    metadata_path_for_model,
    require_torch,
    save_policy_artifacts,
)
from dqn_env import ACTION_NAMES, FEATURE_NAMES, FEATURE_SCHEMA_HASH, HybridPlanningEnv
from planner_runtime import emit_progress


def epsilon_for_episode(episode_idx: int, total_episodes: int) -> float:
    if total_episodes <= 1:
        return 0.05
    progress = episode_idx / (total_episodes - 1)
    return max(0.05, 1.0 - 0.9 * progress)


def optimize_double_dqn(
    torch_module: Any,
    policy_net: Any,
    target_net: Any,
    optimizer: Any,
    batch: list[tuple[list[float], int, float, list[float], bool]],
    *,
    gamma: float,
) -> float:
    states = torch_module.tensor([item[0] for item in batch], dtype=torch_module.float32)
    actions = torch_module.tensor([item[1] for item in batch], dtype=torch_module.int64).unsqueeze(1)
    rewards = torch_module.tensor([item[2] for item in batch], dtype=torch_module.float32)
    next_states = torch_module.tensor([item[3] for item in batch], dtype=torch_module.float32)
    dones = torch_module.tensor([item[4] for item in batch], dtype=torch_module.float32)

    current_q_values = policy_net(states).gather(1, actions).squeeze(1)
    next_policy_actions = policy_net(next_states).argmax(dim=1, keepdim=True)
    next_q_values = target_net(next_states).gather(1, next_policy_actions).squeeze(1)
    targets = rewards + gamma * next_q_values * (1.0 - dones)

    loss = torch_module.nn.functional.mse_loss(current_q_values, targets.detach())
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    return float(loss.item())


def evaluate_policy(
    model: Any,
    db_path: Path,
    *,
    min_run_days: int,
) -> dict[str, Any]:
    torch_module = require_torch()
    env = HybridPlanningEnv(db_path, min_run_days=min_run_days)
    try:
        state = env.reset()
        baseline = env.baseline_candidate
        if baseline is None:
            raise RuntimeError("Baseline candidate was not initialized.")
        done = False
        episode_reward = 0.0
        while not done:
            with torch_module.no_grad():
                state_tensor = torch_module.tensor(state, dtype=torch_module.float32).unsqueeze(0)
                action_idx = int(model(state_tensor).argmax(dim=1).item())
            state, reward, done, _info = env.step(action_idx)
            episode_reward += reward
        hybrid = env.snapshot_current_plan("hybrid_dqn")
        return {
            "episode_reward": episode_reward,
            "baseline": {
                "fully_met_ratio": baseline.bundle.fully_met_ratio,
                "global_day_util": baseline.bundle.global_day_util,
                "global_ton_util": baseline.bundle.global_ton_util,
            },
            "hybrid": {
                "fully_met_ratio": hybrid.bundle.fully_met_ratio,
                "global_day_util": hybrid.bundle.global_day_util,
                "global_ton_util": hybrid.bundle.global_ton_util,
            },
        }
    finally:
        env.close()


def initialize_policy_networks(
    *,
    input_dim: int,
    output_dim: int,
    model_path: Path,
) -> tuple[Any, Any, bool, dict[str, Any]]:
    previous_metadata: dict[str, Any] = {}
    resumed = False
    metadata_path = metadata_path_for_model(model_path)
    if model_path.exists() or metadata_path.exists():
        if not model_path.exists() or not metadata_path.exists():
            raise RuntimeError(
                f"Existing model artifacts are incomplete. Expected both {model_path} and {metadata_path}."
            )
        loaded_policy = load_policy_bundle(
            model_path,
            expected_actions=list(ACTION_NAMES),
            expected_feature_hash=FEATURE_SCHEMA_HASH,
        )
        policy_net = loaded_policy.model
        previous_metadata = dict(loaded_policy.metadata)
        resumed = True
        print(f"Resuming DQN training from existing model: {model_path}")
    else:
        policy_net = DQNPolicyNetwork(input_dim, output_dim)
        print(f"Starting DQN training from scratch: {model_path}")

    target_net = DQNPolicyNetwork(input_dim, output_dim)
    target_net.load_state_dict(policy_net.state_dict())
    target_net.eval()
    return policy_net, target_net, resumed, previous_metadata


def main() -> None:
    torch_module = require_torch()
    parser = argparse.ArgumentParser(description="Train an offline DQN policy for hybrid planner actions.")
    parser.add_argument("--db", required=True, help="SQLite database path used for offline training episodes")
    parser.add_argument("--output", required=True, help="Target .pt path for the trained DQN policy")
    parser.add_argument("--episodes", type=int, default=40, help="Number of offline training episodes")
    parser.add_argument("--batch-size", type=int, default=32, help="Replay batch size")
    parser.add_argument("--buffer-size", type=int, default=2048, help="Replay buffer capacity")
    parser.add_argument("--gamma", type=float, default=0.99, help="Discount factor")
    parser.add_argument("--learning-rate", type=float, default=1e-3, help="Adam learning rate")
    parser.add_argument("--target-update", type=int, default=5, help="Episode interval for target net refresh")
    parser.add_argument("--min-days", type=int, default=3, help="Minimum uninterrupted run days")
    parser.add_argument("--seed", type=int, default=7, help="Random seed")
    args = parser.parse_args()
    if args.episodes < 1:
        parser.error("--episodes must be at least 1")
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    if args.buffer_size < 1:
        parser.error("--buffer-size must be at least 1")
    if args.target_update < 1:
        parser.error("--target-update must be at least 1")

    random.seed(args.seed)
    torch_module.manual_seed(args.seed)
    emit_progress(1, "startup", "DQN egitim ortami hazirlaniyor")

    env = HybridPlanningEnv(Path(args.db), min_run_days=args.min_days)
    try:
        initial_state = env.reset()
        input_dim = len(initial_state)
        output_dim = len(ACTION_NAMES)
        model_path = Path(args.output)

        try:
            policy_net, target_net, resumed, previous_metadata = initialize_policy_networks(
                input_dim=input_dim,
                output_dim=output_dim,
                model_path=model_path,
            )
        except PolicyLoadError as exc:
            raise RuntimeError(f"Existing DQN model could not be resumed: {exc}") from exc

        emit_progress(5, "resume_check", "Mevcut model kontrol edildi")

        optimizer = torch_module.optim.Adam(policy_net.parameters(), lr=args.learning_rate)
        replay_buffer = ReplayBuffer(args.buffer_size)
        best_reward = float("-inf")

        for episode_idx in range(args.episodes):
            state = env.reset()
            epsilon = epsilon_for_episode(episode_idx, args.episodes)
            done = False
            episode_reward = 0.0
            while not done:
                if random.random() < epsilon:
                    action_idx = random.randrange(output_dim)
                else:
                    with torch_module.no_grad():
                        state_tensor = torch_module.tensor(state, dtype=torch_module.float32).unsqueeze(0)
                        action_idx = int(policy_net(state_tensor).argmax(dim=1).item())
                next_state, reward, done, _info = env.step(action_idx)
                replay_buffer.append(state, action_idx, reward, next_state, done)
                state = next_state
                episode_reward += reward
                if len(replay_buffer) >= args.batch_size:
                    optimize_double_dqn(
                        torch_module,
                        policy_net,
                        target_net,
                        optimizer,
                        replay_buffer.sample(args.batch_size),
                        gamma=args.gamma,
                    )
            best_reward = max(best_reward, episode_reward)
            if (episode_idx + 1) % max(args.target_update, 1) == 0:
                target_net.load_state_dict(policy_net.state_dict())
            progress = 5 + int(round(((episode_idx + 1) / args.episodes) * 85))
            emit_progress(
                progress,
                "training",
                f"DQN egitimi episod {episode_idx + 1}/{args.episodes}",
            )

        emit_progress(93, "benchmark", "Egitilen model benchmark ile kontrol ediliyor")
        benchmark_metrics = evaluate_policy(
            policy_net,
            Path(args.db),
            min_run_days=args.min_days,
        )
        previous_total_episodes = int(
            previous_metadata.get("total_episodes_trained")
            or previous_metadata.get("episodes")
            or 0
        )
        previous_training_runs = int(previous_metadata.get("training_runs") or 0)
        best_reward = max(
            best_reward,
            float(previous_metadata.get("best_episode_reward", float("-inf"))),
        )
        metadata = {
            "action_names": list(ACTION_NAMES),
            "feature_names": list(FEATURE_NAMES),
            "feature_schema_hash": FEATURE_SCHEMA_HASH,
            "input_dim": input_dim,
            "output_dim": output_dim,
            "episodes": args.episodes,
            "last_run_episodes": args.episodes,
            "total_episodes_trained": previous_total_episodes + args.episodes,
            "training_runs": previous_training_runs + 1,
            "resumed_from_existing": resumed,
            "batch_size": args.batch_size,
            "buffer_size": args.buffer_size,
            "gamma": args.gamma,
            "learning_rate": args.learning_rate,
            "seed": args.seed,
            "best_episode_reward": best_reward,
            "benchmark_metrics": benchmark_metrics,
        }
        emit_progress(97, "saving", "Egitilen model kaydediliyor")
        model_path, metadata_path = save_policy_artifacts(
            policy_net,
            model_path,
            metadata=metadata,
        )
        print(f"Saved DQN policy to {model_path}")
        print(f"Saved DQN metadata to {metadata_path}")
        emit_progress(100, "completed", "DQN model egitimi tamamlandi")
    finally:
        env.close()


if __name__ == "__main__":
    main()
