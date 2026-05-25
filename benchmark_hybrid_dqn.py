from __future__ import annotations

import argparse
import sqlite3
import shutil
import tempfile
from pathlib import Path

from dqn_env import compare_plan_bundles
from hybrid_dqn_planner import DEFAULT_MODEL_PATH, run_hybrid_planner
from planner_runtime import DEFAULT_DB_PATH, DEFAULT_MIN_RUN_DAYS, FULL_OUTPUT_PREFIX


def read_existing_full_ratio(db_path: Path) -> float | None:
    try:
        with sqlite3.connect(db_path) as conn:
            table_name = f"{FULL_OUTPUT_PREFIX}_KPI_Ozet"
            table_exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
                (table_name,),
            ).fetchone()
            if table_exists is None:
                return None
            row = conn.execute(
                f'SELECT Deger FROM "{table_name}" WHERE KPI = ? LIMIT 1',
                ("Tamamen_Karsilanan_Malzeme_Orani",),
            ).fetchone()
            if row is None or row[0] is None:
                return None
            return float(row[0])
    except (sqlite3.Error, ValueError, TypeError):
        return None


def resolve_dynamic_min_ratio(
    db_path: Path,
    *,
    baseline_ratio: float,
    explicit_min_ratio: float | None,
) -> float:
    if explicit_min_ratio is not None:
        return explicit_min_ratio
    existing_ratio = read_existing_full_ratio(db_path)
    if existing_ratio is not None:
        return existing_ratio
    return baseline_ratio


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark the hybrid DQN planner on a copied SQLite database.")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database path to benchmark")
    parser.add_argument("--model", default=str(DEFAULT_MODEL_PATH), help="Path to the DQN policy (.pt)")
    parser.add_argument("--min-days", type=int, default=DEFAULT_MIN_RUN_DAYS, help="Minimum uninterrupted run days")
    parser.add_argument(
        "--min-ratio",
        type=float,
        default=None,
        help="Optional minimum accepted Tamamen_Karsilanan_Malzeme_Orani; if omitted it is resolved dynamically",
    )
    args = parser.parse_args()

    db_path = Path(args.db).resolve()
    model_path = Path(args.model).resolve()
    with tempfile.TemporaryDirectory(prefix="hybrid-dqn-benchmark-") as temp_dir:
        temp_db = Path(temp_dir) / db_path.name
        shutil.copy2(db_path, temp_db)
        selected, baseline, hybrid = run_hybrid_planner(
            temp_db,
            min_run_days=args.min_days,
            model_path=model_path,
        )
    resolved_min_ratio = resolve_dynamic_min_ratio(
        db_path,
        baseline_ratio=baseline.bundle.fully_met_ratio,
        explicit_min_ratio=args.min_ratio,
    )

    print("Baseline bundle:", baseline.bundle)
    print("Hybrid bundle:", hybrid.bundle if hybrid is not None else None)
    print("Selected bundle:", selected.bundle)
    print("Resolved min ratio:", resolved_min_ratio)

    if selected.bundle.fully_met_ratio + 1e-12 < resolved_min_ratio:
        raise SystemExit(
            f"Selected ratio {selected.bundle.fully_met_ratio:.12f} is below benchmark floor {resolved_min_ratio:.12f}."
        )
    if compare_plan_bundles(selected.bundle, baseline.bundle) < 0:
        raise SystemExit("Selected result is worse than the freshly computed baseline.")


if __name__ == "__main__":
    main()
