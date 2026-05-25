from __future__ import annotations

import runpy
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "codex-ortools_planner.py"
MODULE = runpy.run_path(str(MODULE_PATH))
ProductionPlanner = MODULE["ProductionPlanner"]
Job = MODULE["Job"]
RouteOption = MODULE["RouteOption"]
PeriodDemand = MODULE["PeriodDemand"]
Candidate = MODULE["Candidate"]


def build_runtime_planner(tmp_path: Path, days: int = 12) -> tuple[object, tuple[str, str, str]]:
    planner = ProductionPlanner(tmp_path / "gap-fill.sqlite", "TEST")
    line_key = ("10", "20", "A")
    start_day = date(2026, 1, 1)
    planner.dates = [start_day + timedelta(days=offset) for offset in range(days)]
    planner.date_to_idx = {day: idx for idx, day in enumerate(planner.dates)}
    planner.lines = {line_key}
    planner.base_open = {line_key: [True] * days}
    planner.occupancy = {line_key: [None] * days}
    planner.jobs = []
    planner.jobs_by_id = {}
    planner.material_periods = defaultdict(list)
    planner.material_daily_units = {}
    planner.material_daily_lots = {}
    planner.routes_by_material = defaultdict(list)
    planner.routes_by_line = defaultdict(list)
    planner.line_month_change_limits = {}
    planner.theoretical_line_month_rows = []
    planner.theoretical_ton_by_line_month = {}
    planner._invalidate_all_caches()
    return planner, line_key


def ensure_material_runtime_buffers(planner: object, material: str) -> None:
    if material not in planner.material_periods:
        planner.material_periods[material] = []
    if material not in planner.material_daily_units:
        planner.material_daily_units[material] = [0.0] * len(planner.dates)
    if material not in planner.material_daily_lots:
        planner.material_daily_lots[material] = [[] for _ in planner.dates]


def add_route(
    planner: object,
    material: str,
    line_key: tuple[str, str, str],
    start_idx: int,
    end_idx: int,
    first_qty: float = 10.0,
    other_qty: float = 10.0,
    daily_ton: float = 1.0,
) -> None:
    ensure_material_runtime_buffers(planner, material)
    planner.routes_by_material[material].append(
        RouteOption(
            material=material,
            line_key=line_key,
            start_idx=start_idx,
            end_idx=end_idx,
            first_qty=first_qty,
            other_qty=other_qty,
            daily_ton=daily_ton,
        )
    )
    planner.routes_by_line[line_key].append(planner.routes_by_material[material][-1])


def add_period_demand(planner: object, material: str, demand: float) -> None:
    ensure_material_runtime_buffers(planner, material)
    planner.material_periods[material].append(
        PeriodDemand(
            material=material,
            period="2026-01",
            deadline=planner.dates[-1],
            deadline_idx=len(planner.dates) - 1,
            demand=demand,
        )
    )


def set_line_month_capacity(
    planner: object,
    line_key: tuple[str, str, str],
    theoretical_ton: float,
    theoretical_days: float | None = None,
) -> None:
    month = planner.dates[0].strftime("%Y-%m")
    if theoretical_days is None:
        theoretical_days = float(len(planner.dates))
    planner.theoretical_line_month_rows = [
        (month, line_key[0], line_key[1], line_key[2], theoretical_ton, theoretical_days)
    ]
    planner.theoretical_ton_by_line_month = {
        (month, line_key[0], line_key[1], line_key[2]): theoretical_ton
    }


def add_seed_job(
    planner: object,
    job_id: int,
    material: str,
    line_key: tuple[str, str, str],
    start_idx: int,
    end_idx: int,
    first_qty: float = 10.0,
    other_qty: float = 10.0,
    daily_ton: float = 1.0,
    note: str = "seed",
) -> None:
    ensure_material_runtime_buffers(planner, material)
    days = end_idx - start_idx + 1
    total_qty = first_qty + max(0, days - 1) * other_qty
    job = Job(
        job_id=job_id,
        material=material,
        fabrika=line_key[0],
        firin=line_key[1],
        hat=line_key[2],
        start_idx=start_idx,
        end_idx=end_idx,
        first_qty=first_qty,
        other_qty=other_qty,
        daily_ton=daily_ton,
        total_qty=total_qty,
        total_ton=days * daily_ton,
        note=note,
    )
    planner.jobs.append(job)
    planner.jobs_by_id[job_id] = job
    for day_idx in range(start_idx, end_idx + 1):
        planner.occupancy[line_key][day_idx] = job_id
        qty = first_qty if day_idx == start_idx else other_qty
        planner._adjust_material_daily_unit(material, day_idx, qty)
        planner.material_daily_lots[material][day_idx].append((job_id, qty))


def write_jobs_and_collect_validation_counts(planner: object) -> dict[str, int]:
    planner.ensure_output_tables()
    planner.clear_output_tables()
    planner.write_jobs()
    _sample, counts = planner.collect_output_validation_issues("TEST", max_samples=200)
    return counts


def seed_closure_day(conn: sqlite3.Connection, start_day: str, end_day: str) -> None:
    conn.execute(
        """
        CREATE TABLE Renk_Plani_X (
            Fabrika TEXT,
            Firin TEXT,
            "Baslangic Tarihi" TEXT,
            "Bitis Tarihi" TEXT,
            Renk TEXT
        )
        """
    )
    conn.execute(
        """
        INSERT INTO Renk_Plani_X (
            Fabrika, Firin, "Baslangic Tarihi", "Bitis Tarihi", Renk
        ) VALUES (?, ?, ?, ?, ?)
        """,
        ("10", "20", start_day, end_day, "HAT KAPALI CALISILMAZ"),
    )
    conn.commit()


def test_find_internal_open_gaps_returns_only_between_jobs(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=10)
    try:
        add_seed_job(planner, 1, "M1", line_key, 2, 3)
        add_seed_job(planner, 2, "M2", line_key, 6, 7)

        assert planner.find_internal_open_gaps() == [(line_key, 4, 5)]
    finally:
        planner.conn.close()


def test_internal_gap_close_passes_close_short_gap_with_neighbor_extension(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=9)
    try:
        add_route(planner, "M1", line_key, 0, 4)
        add_route(planner, "M2", line_key, 3, 8)
        add_seed_job(planner, 1, "M1", line_key, 0, 2)
        add_seed_job(planner, 2, "M2", line_key, 5, 7)

        _filled_short, _filled_long, remaining = planner.run_internal_gap_close_passes(max_passes=4)

        assert remaining == 0
        assert planner.find_internal_open_gaps() == []
        counts = write_jobs_and_collect_validation_counts(planner)
        assert counts.get("OPEN_GAP", 0) == 0
    finally:
        planner.conn.close()


def test_internal_gap_close_passes_fill_long_gap_with_new_gap_fill_job(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=12)
    try:
        add_route(planner, "M1", line_key, 0, 2)
        add_route(planner, "M2", line_key, 8, 10)
        add_route(planner, "M3", line_key, 3, 7)
        add_period_demand(planner, "M1", 10.0)
        add_period_demand(planner, "M2", 10.0)
        add_period_demand(planner, "M3", 100.0)
        add_seed_job(planner, 1, "M1", line_key, 0, 2)
        add_seed_job(planner, 2, "M2", line_key, 8, 10)

        _filled_short, _filled_long, remaining = planner.run_internal_gap_close_passes(max_passes=4)

        assert remaining == 0
        assert planner.find_internal_open_gaps() == []
        assert any(
            job.active and job.material == "M3" and job.note.startswith("gap-fill:")
            for job in planner.active_jobs()
        )
        counts = write_jobs_and_collect_validation_counts(planner)
        assert counts.get("OPEN_GAP", 0) == 0
    finally:
        planner.conn.close()


def test_internal_gap_close_respects_closed_day_and_avoids_closed_day_production(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=9)
    try:
        # Day index 3 is closed, day 4 is open.
        planner.base_open[line_key][3] = False
        seed_closure_day(
            planner.conn,
            planner.dates[3].isoformat(),
            planner.dates[3].isoformat(),
        )
        add_route(planner, "M1", line_key, 0, 2)
        add_route(planner, "M2", line_key, 4, 8)
        add_seed_job(planner, 1, "M1", line_key, 0, 2)
        add_seed_job(planner, 2, "M2", line_key, 5, 7)

        _filled_short, _filled_long, remaining = planner.run_internal_gap_close_passes(max_passes=4)

        assert planner.occupancy[line_key][3] is None
        assert remaining == 0
        counts = write_jobs_and_collect_validation_counts(planner)
        assert counts.get("OPEN_GAP", 0) == 0
        assert counts.get("CLOSED_DAY_PRODUCTION", 0) == 0
    finally:
        planner.conn.close()


def test_pick_single_line_candidate_prefers_multi_day_block_when_min_days_one_and_future_need_exists(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=6)
    try:
        planner.min_run_days = 1
        add_route(
            planner,
            "M1",
            line_key,
            0,
            5,
            first_qty=10.0,
            other_qty=100.0,
            daily_ton=1.0,
        )
        planner.material_cumulative_net["M1"] = [300.0]
        planner.material_periods["M1"] = [
            PeriodDemand(
                material="M1",
                period="2026-01",
                deadline=planner.dates[-1],
                deadline_idx=len(planner.dates) - 1,
                demand=300.0,
            )
        ]

        candidates = planner.build_candidates("M1", len(planner.dates) - 1)
        choice = planner.pick_single_line_candidate(candidates, shortage=5.0)

        assert choice is not None
        _candidate, days = choice
        assert days >= 2
    finally:
        planner.conn.close()


def test_pick_single_line_candidate_can_stay_one_day_when_no_future_need(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=6)
    try:
        planner.min_run_days = 1
        add_route(
            planner,
            "M1",
            line_key,
            0,
            5,
            first_qty=10.0,
            other_qty=100.0,
            daily_ton=1.0,
        )
        planner.material_cumulative_net["M1"] = [5.0]
        planner.material_periods["M1"] = [
            PeriodDemand(
                material="M1",
                period="2026-01",
                deadline=planner.dates[-1],
                deadline_idx=len(planner.dates) - 1,
                demand=5.0,
            )
        ]
        candidate = Candidate(
            route=planner.routes_by_material["M1"][0],
            start_idx=0,
            end_idx=5,
            length=6,
            min_run_days=1,
            continuation_job_id=None,
        )

        target = planner.desired_qty_for_candidate("M1", 5.0, candidate)
        days = planner.min_days_for_target(candidate, target)

        assert target == 5.0
        assert days == 1
    finally:
        planner.conn.close()


def test_residual_fill_passes_fill_line_tail_with_high_total_demand_material(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=8)
    try:
        add_route(planner, "M1", line_key, 0, 7)
        add_period_demand(planner, "M1", 30.0)
        planner.material_cumulative_net["M1"] = [30.0]
        add_seed_job(planner, 1, "M1", line_key, 0, 2)

        filled_jobs, filled_days = planner.run_residual_capacity_fill_passes(max_passes=4)

        assert filled_jobs == 1
        assert filled_days == 5
        assert all(job_id is not None for job_id in planner.occupancy[line_key])
        assert any(
            job.active and job.material == "M1" and job.note.startswith("residual-fill:")
            for job in planner.active_jobs()
        )
    finally:
        planner.conn.close()


def test_residual_fill_prefers_higher_total_demand_material(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=6)
    try:
        planner.min_run_days = 1
        add_route(planner, "M1", line_key, 0, 5, daily_ton=1.0)
        add_route(planner, "M2", line_key, 0, 5, daily_ton=1.0)
        add_period_demand(planner, "M1", 200.0)
        add_period_demand(planner, "M2", 100.0)
        planner.material_cumulative_net["M1"] = [200.0]
        planner.material_cumulative_net["M2"] = [100.0]

        planner.run_residual_capacity_fill_passes(max_passes=2)

        active_jobs = planner.active_jobs()
        assert len(active_jobs) == 1
        assert active_jobs[0].material == "M1"
        assert active_jobs[0].note.startswith("residual-fill:")
    finally:
        planner.conn.close()


def test_residual_fill_uses_daily_ton_as_tiebreak_for_equal_total_demand(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=6)
    try:
        planner.min_run_days = 1
        add_route(planner, "M1", line_key, 0, 5, daily_ton=1.0)
        add_route(planner, "M2", line_key, 0, 5, daily_ton=2.0)
        add_period_demand(planner, "M1", 120.0)
        add_period_demand(planner, "M2", 120.0)
        planner.material_cumulative_net["M1"] = [120.0]
        planner.material_cumulative_net["M2"] = [120.0]

        planner.run_residual_capacity_fill_passes(max_passes=2)

        active_jobs = planner.active_jobs()
        assert len(active_jobs) == 1
        assert active_jobs[0].material == "M2"
    finally:
        planner.conn.close()


def test_residual_fill_does_not_worsen_demand_score_when_top_demand_material_would_overproduce(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=6)
    try:
        planner.min_run_days = 1
        add_route(planner, "M1", line_key, 0, 5, first_qty=10.0, other_qty=10.0, daily_ton=1.0)
        add_route(planner, "M2", line_key, 0, 5, first_qty=10.0, other_qty=10.0, daily_ton=1.0)
        planner.material_initial_stock["M1"] = 195.0
        add_period_demand(planner, "M1", 200.0)
        add_period_demand(planner, "M2", 100.0)
        planner.material_cumulative_net["M1"] = [5.0]
        planner.material_cumulative_net["M2"] = [100.0]

        before = planner.plan_score()[:3]
        planner.run_residual_capacity_fill_passes(max_passes=2)
        after = planner.plan_score()[:3]

        active_jobs = planner.active_jobs()
        assert len(active_jobs) == 1
        assert active_jobs[0].material == "M2"
        assert after >= before
    finally:
        planner.conn.close()


def test_residual_fill_respects_line_month_change_limit(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=8)
    try:
        add_route(planner, "M1", line_key, 0, 2)
        add_route(planner, "M2", line_key, 3, 7)
        add_period_demand(planner, "M1", 30.0)
        add_period_demand(planner, "M2", 100.0)
        planner.material_cumulative_net["M1"] = [30.0]
        planner.material_cumulative_net["M2"] = [100.0]
        planner.line_month_change_limits[line_key] = 1
        add_seed_job(planner, 1, "M1", line_key, 0, 2)

        filled_jobs, filled_days = planner.run_residual_capacity_fill_passes(max_passes=4)

        assert filled_jobs == 0
        assert filled_days == 0
        assert all(planner.occupancy[line_key][idx] is None for idx in range(3, 8))
    finally:
        planner.conn.close()


def test_residual_fill_respects_parallel_line_limit(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=4)
    try:
        planner.min_run_days = 1
        add_route(planner, "M1", line_key, 0, 3, daily_ton=1.0)
        add_route(planner, "M2", line_key, 0, 3, daily_ton=1.0)
        add_period_demand(planner, "M1", 500.0)
        add_period_demand(planner, "M2", 100.0)
        planner.material_cumulative_net["M1"] = [500.0]
        planner.material_cumulative_net["M2"] = [100.0]

        extra_lines = [("10", "20", f"L{idx}") for idx in range(1, 6)]
        for extra_line in extra_lines:
            planner.lines.add(extra_line)
            planner.base_open[extra_line] = [True] * len(planner.dates)
            planner.occupancy[extra_line] = [None] * len(planner.dates)
            add_route(planner, "M1", extra_line, 0, 3, daily_ton=1.0)
            add_seed_job(
                planner,
                100 + len(planner.jobs),
                "M1",
                extra_line,
                0,
                3,
                first_qty=10.0,
                other_qty=10.0,
                daily_ton=1.0,
            )

        planner.run_residual_capacity_fill_passes(max_passes=2)

        active_jobs = [job for job in planner.active_jobs() if (job.fabrika, job.firin, job.hat) == line_key]
        assert len(active_jobs) == 1
        assert active_jobs[0].material == "M2"
    finally:
        planner.conn.close()


def test_plan_score_prefers_higher_capacity_utilization_when_demand_metrics_tie(tmp_path: Path) -> None:
    planner, line_key = build_runtime_planner(tmp_path, days=6)
    try:
        planner.min_run_days = 1
        set_line_month_capacity(planner, line_key, theoretical_ton=10.0, theoretical_days=6.0)
        add_period_demand(planner, "M1", 20.0)
        planner.material_cumulative_net["M1"] = [20.0]
        add_seed_job(planner, 1, "M1", line_key, 0, 1, daily_ton=1.0)
        before = planner.plan_score()

        add_seed_job(planner, 2, "M1", line_key, 2, 3, daily_ton=1.0)
        after = planner.plan_score()

        assert before[:3] == after[:3]
        assert after[3] > before[3]
    finally:
        planner.conn.close()
