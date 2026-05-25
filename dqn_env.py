from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from planner_runtime import DEFAULT_MIN_RUN_DAYS, EPSILON, FULL_OUTPUT_PREFIX, PlanComparisonBundle, ProductionPlanner


TOP_SHORTAGE_FEATURE_COUNT = 5
TOP_LINE_FEATURE_COUNT = 5
MAX_HYBRID_STEPS = 12
MAX_CONSECUTIVE_REJECTIONS = 3
COMPARE_EPSILON = 1e-12


def targeted_closure_once(planner: ProductionPlanner) -> None:
    planner.run_targeted_closure_passes(max_rounds=1, max_materials=40, max_windows_per_material=4)


def line_rebuild_once(planner: ProductionPlanner) -> None:
    planner.run_line_rebuild_passes(max_rounds=1, max_materials=30, max_windows_per_material=3)


def sacrifice_cluster_once(planner: ProductionPlanner) -> None:
    planner.run_sacrifice_cluster_passes(max_rounds=1, max_materials=36, cluster_size=4, max_windows_per_material=2)


def swap_once(planner: ProductionPlanner) -> None:
    planner.schedule_swap_passes(max_passes=1)


def pair_swap_once(planner: ProductionPlanner) -> None:
    planner.schedule_pair_swap_passes(max_passes=1)


def gap_close_once(planner: ProductionPlanner) -> None:
    planner.run_internal_gap_close_passes(max_passes=1)


def residual_fill_once(planner: ProductionPlanner) -> None:
    planner.run_residual_capacity_fill_passes(max_passes=1)


def cleanup_once(planner: ProductionPlanner) -> None:
    run_cleanup_bundle(planner)


ACTION_NAMES = (
    "targeted_closure_once",
    "line_rebuild_once",
    "sacrifice_cluster_once",
    "swap_once",
    "pair_swap_once",
    "gap_close_once",
    "residual_fill_once",
    "cleanup_once",
    "stop",
)

ACTION_RUNNERS: dict[str, Callable[[ProductionPlanner], None]] = {
    "targeted_closure_once": targeted_closure_once,
    "line_rebuild_once": line_rebuild_once,
    "sacrifice_cluster_once": sacrifice_cluster_once,
    "swap_once": swap_once,
    "pair_swap_once": pair_swap_once,
    "gap_close_once": gap_close_once,
    "residual_fill_once": residual_fill_once,
    "cleanup_once": cleanup_once,
}


@dataclass(frozen=True)
class HybridPlanCandidate:
    strategy: str
    bundle: PlanComparisonBundle
    state: dict[str, Any]


def compare_plan_bundles(left: PlanComparisonBundle, right: PlanComparisonBundle) -> int:
    for left_value, right_value in zip(left.comparison_key(), right.comparison_key()):
        if left_value > right_value + COMPARE_EPSILON:
            return 1
        if left_value + COMPARE_EPSILON < right_value:
            return -1
    return 0


def reward_for_bundle_delta(previous: PlanComparisonBundle, current: PlanComparisonBundle) -> float:
    return (
        1_000_000.0 * (current.fully_met_ratio - previous.fully_met_ratio)
        + 1_000.0 * (current.global_day_util - previous.global_day_util)
        + 1.0 * (current.global_ton_util - previous.global_ton_util)
    )


def run_cleanup_bundle(planner: ProductionPlanner) -> None:
    planner.schedule_recovery_passes(max_passes=1)
    planner.schedule_backfill_passes(max_passes=1)
    planner.trim_excess_job_tails(max_passes=1)
    planner.reclaim_excess_jobs(max_passes=1)


def build_feature_names() -> list[str]:
    names = [
        "global_fully_met_ratio",
        "global_open_material_ratio",
        "global_open_demand_ratio",
        "global_day_util",
        "global_ton_util",
        "global_active_job_ratio",
        "global_steps_remaining_ratio",
    ]
    for idx in range(TOP_SHORTAGE_FEATURE_COUNT):
        names.extend(
            [
                f"shortage_{idx}_share",
                f"shortage_{idx}_unmet_period_ratio",
                f"shortage_{idx}_alt_line_ratio",
            ]
        )
    for idx in range(TOP_LINE_FEATURE_COUNT):
        names.extend(
            [
                f"line_{idx}_day_util",
                f"line_{idx}_ton_util",
                f"line_{idx}_theoretical_day_share",
            ]
        )
    for action_name in ACTION_NAMES:
        names.append(f"prev_action_{action_name}")
    for action_name in ACTION_NAMES:
        names.append(f"rejected_action_{action_name}")
    return names


FEATURE_NAMES = build_feature_names()
FEATURE_SCHEMA_HASH = hashlib.sha256(json.dumps(FEATURE_NAMES).encode("utf-8")).hexdigest()


class HybridPlanningEnv:
    def __init__(
        self,
        db_path: Path,
        *,
        prefix: str = FULL_OUTPUT_PREFIX,
        min_run_days: int = DEFAULT_MIN_RUN_DAYS,
    ) -> None:
        self.db_path = Path(db_path)
        self.prefix = prefix
        self.min_run_days = min_run_days
        self.planner: ProductionPlanner | None = None
        self.baseline_candidate: HybridPlanCandidate | None = None
        self.previous_action_idx: int | None = None
        self.rejected_action_indices: set[int] = set()
        self.step_count = 0
        self.consecutive_rejections = 0

    def close(self) -> None:
        if self.planner is not None:
            self.planner.conn.close()
            self.planner = None

    def reset(self) -> list[float]:
        self.close()
        self.planner = ProductionPlanner(
            self.db_path,
            self.prefix,
            min_run_days=self.min_run_days,
        )
        self.planner.load_inputs()
        self.planner.build_plan()
        self.planner.refresh_final_exceptions()
        self.planner.validate_current_plan_or_raise()
        self.baseline_candidate = self.snapshot_current_plan("baseline")
        self.previous_action_idx = None
        self.rejected_action_indices = set()
        self.step_count = 0
        self.consecutive_rejections = 0
        return self.build_state_vector()

    def snapshot_current_plan(self, strategy: str) -> HybridPlanCandidate:
        if self.planner is None:
            raise RuntimeError("Environment has not been reset.")
        self.planner.refresh_final_exceptions()
        return HybridPlanCandidate(
            strategy=strategy,
            bundle=self.planner.compute_plan_comparison_bundle(),
            state=self.planner.capture_state(),
        )

    def restore_candidate(self, candidate: HybridPlanCandidate) -> None:
        if self.planner is None:
            raise RuntimeError("Environment has not been reset.")
        self.planner.restore_state(candidate.state)

    def build_state_vector(self) -> list[float]:
        if self.planner is None:
            raise RuntimeError("Environment has not been reset.")
        bundle = self.planner.compute_plan_comparison_bundle()
        total_materials = max(bundle.total_materials, 1)
        total_demand = sum(
            demand_row.demand
            for period_rows in self.planner.material_periods.values()
            for demand_row in period_rows
        )
        total_demand = max(total_demand, 1.0)
        open_rows = self.planner.compute_open_shortages()
        open_materials = {material for material, _, _, _ in open_rows}
        features: list[float] = [
            bundle.fully_met_ratio,
            len(open_materials) / total_materials,
            bundle.total_open_demand / total_demand,
            bundle.global_day_util,
            bundle.global_ton_util,
            len(self.planner.active_jobs()) / max(total_materials, 1),
            (MAX_HYBRID_STEPS - self.step_count) / MAX_HYBRID_STEPS,
        ]
        features.extend(self._build_shortage_features(open_rows))
        features.extend(self._build_line_features())
        features.extend(self._build_previous_action_one_hot())
        features.extend(self._build_rejected_action_mask())
        return features

    def _build_shortage_features(self, open_rows: list[tuple[str, str, int, float]]) -> list[float]:
        if self.planner is None:
            raise RuntimeError("Environment has not been reset.")
        open_totals, unmet_counts = self.planner.shortage_stats_by_material(open_rows)
        total_open = max(sum(open_totals.values()), 1.0)
        max_unmet_periods = max(unmet_counts.values(), default=1)
        ranked = sorted(
            open_totals.items(),
            key=lambda item: (-item[1], item[0]),
        )[:TOP_SHORTAGE_FEATURE_COUNT]
        features: list[float] = []
        for material, shortage in ranked:
            alt_lines = self.planner.material_alt_lines.get(material, 0)
            features.extend(
                [
                    shortage / total_open,
                    unmet_counts.get(material, 0) / max_unmet_periods,
                    min(float(alt_lines), 10.0) / 10.0,
                ]
            )
        missing = TOP_SHORTAGE_FEATURE_COUNT - len(ranked)
        features.extend([0.0] * missing * 3)
        return features

    def _build_line_features(self) -> list[float]:
        if self.planner is None:
            raise RuntimeError("Environment has not been reset.")
        if not self.planner.theoretical_line_month_rows:
            return [0.0] * TOP_LINE_FEATURE_COUNT * 3
        used_ton, used_days = self.planner.collect_used_line_month_metrics()
        total_theoretical_days = sum(
            theoretical_days
            for *_head, theoretical_days in self.planner.theoretical_line_month_rows
            if theoretical_days > EPSILON
        )
        total_theoretical_days = max(total_theoretical_days, 1.0)
        line_rows: list[tuple[float, float, float]] = []
        for ay, fabrika, firin, hat, theoretical_ton, theoretical_days in self.planner.theoretical_line_month_rows:
            key = (ay, fabrika, firin, hat)
            day_util = (
                float(used_days.get(key, 0)) / theoretical_days
                if theoretical_days > EPSILON
                else 0.0
            )
            ton_util = (
                used_ton.get(key, 0.0) / theoretical_ton
                if theoretical_ton > EPSILON
                else 0.0
            )
            line_rows.append((day_util, ton_util, theoretical_days / total_theoretical_days))
        line_rows.sort(key=lambda row: (row[0], row[1], -row[2]))
        features: list[float] = []
        for day_util, ton_util, day_share in line_rows[:TOP_LINE_FEATURE_COUNT]:
            features.extend([day_util, ton_util, day_share])
        missing = TOP_LINE_FEATURE_COUNT - len(line_rows[:TOP_LINE_FEATURE_COUNT])
        features.extend([0.0] * missing * 3)
        return features

    def _build_previous_action_one_hot(self) -> list[float]:
        output = [0.0] * len(ACTION_NAMES)
        if self.previous_action_idx is not None:
            output[self.previous_action_idx] = 1.0
        return output

    def _build_rejected_action_mask(self) -> list[float]:
        return [1.0 if idx in self.rejected_action_indices else 0.0 for idx in range(len(ACTION_NAMES))]

    def step(self, action_idx: int) -> tuple[list[float], float, bool, dict[str, Any]]:
        if self.planner is None:
            raise RuntimeError("Environment has not been reset.")
        if action_idx < 0 or action_idx >= len(ACTION_NAMES):
            raise IndexError(f"Action index {action_idx} is out of range.")

        action_name = ACTION_NAMES[action_idx]
        info: dict[str, Any] = {"action": action_name}
        self.previous_action_idx = action_idx
        self.step_count += 1

        if action_name == "stop":
            done = True
            return self.build_state_vector(), 0.0, done, info | {"accepted": True, "reason": "stop"}

        if action_idx in self.rejected_action_indices:
            self.consecutive_rejections += 1
            done = self._is_done()
            return self.build_state_vector(), -5.0, done, info | {"accepted": False, "reason": "repeat"}

        snapshot = self.planner.capture_state()
        previous_bundle = self.planner.compute_plan_comparison_bundle()
        ACTION_RUNNERS[action_name](self.planner)
        if action_name != "cleanup_once":
            run_cleanup_bundle(self.planner)

        try:
            self.planner.refresh_final_exceptions()
            self.planner.validate_current_plan_or_raise()
            current_bundle = self.planner.compute_plan_comparison_bundle()
        except RuntimeError as exc:
            self.planner.restore_state(snapshot)
            self.rejected_action_indices.add(action_idx)
            self.consecutive_rejections += 1
            done = self._is_done()
            return self.build_state_vector(), -100.0, done, info | {"accepted": False, "reason": "invalid", "error": str(exc)}

        if compare_plan_bundles(current_bundle, previous_bundle) <= 0:
            self.planner.restore_state(snapshot)
            self.rejected_action_indices.add(action_idx)
            self.consecutive_rejections += 1
            done = self._is_done()
            return self.build_state_vector(), -100.0, done, info | {"accepted": False, "reason": "reverted"}

        self.consecutive_rejections = 0
        done = self._is_done()
        reward = reward_for_bundle_delta(previous_bundle, current_bundle)
        return self.build_state_vector(), reward, done, info | {"accepted": True, "bundle": current_bundle}

    def _is_done(self) -> bool:
        return (
            self.step_count >= MAX_HYBRID_STEPS
            or self.consecutive_rejections >= MAX_CONSECUTIVE_REJECTIONS
        )
