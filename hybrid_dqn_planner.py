from __future__ import annotations

import argparse
from pathlib import Path

from dqn_agent import PolicyLoadError, load_policy_bundle, select_greedy_action
from dqn_env import ACTION_NAMES, FEATURE_SCHEMA_HASH, HybridPlanCandidate, HybridPlanningEnv, compare_plan_bundles
from planner_runtime import (
    DEFAULT_DB_PATH,
    DEFAULT_MIN_RUN_DAYS,
    FULL_OUTPUT_PREFIX,
    MIN_RUN_DAYS_MAX,
    MIN_RUN_DAYS_MIN,
    drop_all_planner_tables,
    emit_progress,
    vacuum_sqlite_database,
)


DEFAULT_MODEL_PATH = Path(__file__).resolve().parent / "models" / "dqn_policy.pt"


def choose_winner(
    baseline: HybridPlanCandidate,
    hybrid: HybridPlanCandidate | None,
) -> HybridPlanCandidate:
    if hybrid is None:
        return baseline
    return hybrid if compare_plan_bundles(hybrid.bundle, baseline.bundle) > 0 else baseline


def add_audit_kpis(
    planner: object,
    *,
    selected: HybridPlanCandidate,
    baseline: HybridPlanCandidate,
    hybrid: HybridPlanCandidate | None,
) -> None:
    planner.additional_kpi_rows = [
        ("Secilen_Plan_Stratejisi", selected.strategy),
        ("Baseline_Tamamen_Karsilanan_Malzeme_Orani", baseline.bundle.fully_met_ratio),
        (
            "Hybrid_Tamamen_Karsilanan_Malzeme_Orani",
            hybrid.bundle.fully_met_ratio if hybrid is not None else None,
        ),
        ("Secilen_Gun_Kullanim_Orani", selected.bundle.global_day_util),
        ("Secilen_Ton_Kapasite_Kullanim_Orani", selected.bundle.global_ton_util),
    ]


def run_hybrid_planner(
    db_path: Path,
    *,
    min_run_days: int,
    model_path: Path,
) -> tuple[HybridPlanCandidate, HybridPlanCandidate, HybridPlanCandidate | None]:
    env = HybridPlanningEnv(
        db_path,
        prefix=FULL_OUTPUT_PREFIX,
        min_run_days=min_run_days,
    )
    try:
        emit_progress(5, "planner_init", "Hibrit planlayici baslatiliyor")
        state = env.reset()
        baseline = env.baseline_candidate
        if baseline is None:
            raise RuntimeError("Baseline candidate was not initialized.")

        hybrid: HybridPlanCandidate | None = None
        try:
            policy = load_policy_bundle(
                model_path,
                expected_actions=list(ACTION_NAMES),
                expected_feature_hash=FEATURE_SCHEMA_HASH,
            )
        except (PolicyLoadError, RuntimeError) as exc:
            print(f"Hybrid DQN fallback: {exc}", flush=True)
        else:
            emit_progress(45, "hybrid_policy", "DQN politika adimlari uygulanıyor")
            done = False
            while not done:
                action_idx = select_greedy_action(policy, state)
                state, _reward, done, info = env.step(action_idx)
                if info.get("reason") == "stop":
                    break
            hybrid = env.snapshot_current_plan("hybrid_dqn")

        selected = choose_winner(baseline, hybrid)
        env.restore_candidate(selected)
        add_audit_kpis(
            env.planner,
            selected=selected,
            baseline=baseline,
            hybrid=hybrid,
        )
        env.planner.persist_outputs()
        env.planner.print_summary()
        return selected, baseline, hybrid
    finally:
        env.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a production plan with baseline guardrail and optional DQN improvements.")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database path")
    parser.add_argument(
        "--min-days",
        type=int,
        default=DEFAULT_MIN_RUN_DAYS,
        help=f"Minimum uninterrupted run days for new jobs ({MIN_RUN_DAYS_MIN}-{MIN_RUN_DAYS_MAX})",
    )
    parser.add_argument(
        "--model",
        default=str(DEFAULT_MODEL_PATH),
        help="Path to the trained DQN policy (.pt). Matching JSON metadata is loaded from the same stem.",
    )
    args = parser.parse_args()
    if args.min_days < MIN_RUN_DAYS_MIN or args.min_days > MIN_RUN_DAYS_MAX:
        parser.error(f"--min-days must be between {MIN_RUN_DAYS_MIN} and {MIN_RUN_DAYS_MAX}")

    db_path = Path(args.db)
    model_path = Path(args.model)

    emit_progress(1, "startup", "Optimizasyon ortami hazirlaniyor")
    drop_all_planner_tables(db_path)
    emit_progress(3, "cleanup", "Eski plan tablolari temizleniyor")
    vacuum_sqlite_database(db_path)

    run_hybrid_planner(
        db_path,
        min_run_days=args.min_days,
        model_path=model_path,
    )
    emit_progress(100, "completed", "Planlama adimi tamamlandi")


if __name__ == "__main__":
    main()
