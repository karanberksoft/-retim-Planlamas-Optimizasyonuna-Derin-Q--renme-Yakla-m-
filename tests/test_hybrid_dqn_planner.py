from __future__ import annotations

import sqlite3
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dqn_env import ACTION_NAMES, ACTION_RUNNERS, HybridPlanningEnv, compare_plan_bundles
from benchmark_hybrid_dqn import resolve_dynamic_min_ratio
from hybrid_dqn_planner import run_hybrid_planner
from planner_runtime import OUTPUT_TABLE_SUFFIXES, PlanComparisonBundle


def seed_minimal_planner_inputs(db_path: Path) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE PD_Talepler (
                Malzeme TEXT,
                "31.01.2026" REAL,
                "Baslangic Stoku" REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO PD_Talepler (Malzeme, "31.01.2026", "Baslangic Stoku")
            VALUES (?, ?, ?)
            """,
            ("100", 300.0, 0.0),
        )

        conn.execute(
            """
            CREATE TABLE Playground_x (
                Fabrika TEXT,
                Firin TEXT,
                Hatlar TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO Playground_x (Fabrika, Firin, Hatlar) VALUES (?, ?, ?)",
            ("10", "20", "A"),
        )

        conn.execute(
            """
            CREATE TABLE Malzeme_Fabrika_Firin_Hat_Tarih_Uyumu (
                Malzeme TEXT,
                Baslangic_Tarihi TEXT,
                Bitis_Tarihi TEXT,
                Fabrika TEXT,
                Firin TEXT,
                Hat TEXT,
                Birinci_Gun_Uretim_Adedi REAL,
                Birinci_Gunden_Sonraki_Gunlerdeki_Uretim_Adedi REAL,
                Gunluk_Cekis_Ton REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO Malzeme_Fabrika_Firin_Hat_Tarih_Uyumu (
                Malzeme,
                Baslangic_Tarihi,
                Bitis_Tarihi,
                Fabrika,
                Firin,
                Hat,
                Birinci_Gun_Uretim_Adedi,
                Birinci_Gunden_Sonraki_Gunlerdeki_Uretim_Adedi,
                Gunluk_Cekis_Ton
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("100", "2026-01-01", "2026-01-31", "10", "20", "A", 100.0, 100.0, 1.0),
        )

        conn.execute(
            """
            CREATE TABLE Aylik_Teorik_Kapasite_X (
                Ay TEXT,
                Fabrika TEXT,
                Firin TEXT,
                Hat TEXT,
                Teorik_Max_Ton REAL,
                Uretim_Gunu REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO Aylik_Teorik_Kapasite_X (
                Ay, Fabrika, Firin, Hat, Teorik_Max_Ton, Uretim_Gunu
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("2026-01", "10", "20", "A", 1000.0, 31.0),
        )
        conn.commit()


def snapshot_output_tables(db_path: Path) -> dict[str, tuple[tuple[str, ...], tuple[tuple[object, ...], ...]]]:
    snapshots: dict[str, tuple[tuple[str, ...], tuple[tuple[object, ...], ...]]] = {}
    with sqlite3.connect(db_path) as conn:
        for suffix in OUTPUT_TABLE_SUFFIXES:
            table_name = f"Full_ORTools_Plan_{suffix}"
            columns = tuple(
                row[1]
                for row in conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
            )
            rows = tuple(
                sorted(
                    (tuple(row) for row in conn.execute(f'SELECT * FROM "{table_name}"').fetchall()),
                    key=repr,
                )
            )
            snapshots[table_name] = (columns, rows)
    return snapshots


def make_bundle(*, ratio: float, day_util: float, ton_util: float) -> PlanComparisonBundle:
    return PlanComparisonBundle(
        fully_met_ratio=ratio,
        global_day_util=day_util,
        global_ton_util=ton_util,
        fully_met_count=0,
        total_materials=1,
        total_open_demand=0.0,
    )


def test_compare_plan_bundles_prefers_higher_ratio() -> None:
    better = make_bundle(ratio=0.71, day_util=0.1, ton_util=0.1)
    worse = make_bundle(ratio=0.70, day_util=0.9, ton_util=0.9)
    assert compare_plan_bundles(better, worse) > 0


def test_compare_plan_bundles_uses_day_util_when_ratio_is_equal() -> None:
    better = make_bundle(ratio=0.70, day_util=0.61, ton_util=0.2)
    worse = make_bundle(ratio=0.70, day_util=0.60, ton_util=0.9)
    assert compare_plan_bundles(better, worse) > 0


def test_compare_plan_bundles_uses_ton_util_after_day_util() -> None:
    better = make_bundle(ratio=0.70, day_util=0.60, ton_util=0.31)
    worse = make_bundle(ratio=0.70, day_util=0.60, ton_util=0.30)
    assert compare_plan_bundles(better, worse) > 0


def test_resolve_dynamic_min_ratio_prefers_existing_db_ratio(tmp_path: Path) -> None:
    db_path = tmp_path / "existing-ratio.sqlite"
    with sqlite3.connect(db_path) as conn:
        conn.execute('CREATE TABLE "Full_ORTools_Plan_KPI_Ozet" (KPI TEXT, Deger REAL)')
        conn.execute(
            'INSERT INTO "Full_ORTools_Plan_KPI_Ozet" (KPI, Deger) VALUES (?, ?)',
            ("Tamamen_Karsilanan_Malzeme_Orani", 0.77),
        )
        conn.commit()

    resolved = resolve_dynamic_min_ratio(
        db_path,
        baseline_ratio=0.55,
        explicit_min_ratio=None,
    )
    assert resolved == 0.77


def test_resolve_dynamic_min_ratio_falls_back_to_baseline_ratio(tmp_path: Path) -> None:
    db_path = tmp_path / "missing-ratio.sqlite"
    resolved = resolve_dynamic_min_ratio(
        db_path,
        baseline_ratio=0.66,
        explicit_min_ratio=None,
    )
    assert resolved == 0.66


def test_hybrid_env_rejects_invalid_action_and_restores_state(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "hybrid-env.sqlite"
    seed_minimal_planner_inputs(db_path)
    env = HybridPlanningEnv(db_path, min_run_days=3)
    original_action = ACTION_RUNNERS["cleanup_once"]

    def make_job_invalid(planner) -> None:
        job = planner.active_jobs()[0]
        job.end_idx = job.start_idx

    monkeypatch.setitem(ACTION_RUNNERS, "cleanup_once", make_job_invalid)
    try:
        env.reset()
        before_bundle = env.snapshot_current_plan("before").bundle
        before_ranges = [
            (job.job_id, job.start_idx, job.end_idx)
            for job in env.planner.active_jobs()
        ]
        _state, reward, _done, info = env.step(ACTION_NAMES.index("cleanup_once"))
        after_bundle = env.snapshot_current_plan("after").bundle
        after_ranges = [
            (job.job_id, job.start_idx, job.end_idx)
            for job in env.planner.active_jobs()
        ]
        assert reward == -100.0
        assert info["accepted"] is False
        assert info["reason"] == "invalid"
        assert compare_plan_bundles(after_bundle, before_bundle) == 0
        assert after_ranges == before_ranges
    finally:
        ACTION_RUNNERS["cleanup_once"] = original_action
        env.close()


def test_hybrid_wrapper_falls_back_to_baseline_when_model_is_missing(tmp_path: Path) -> None:
    db_path = tmp_path / "hybrid-run.sqlite"
    seed_minimal_planner_inputs(db_path)

    selected, baseline, hybrid = run_hybrid_planner(
        db_path,
        min_run_days=3,
        model_path=tmp_path / "missing-policy.pt",
    )

    assert hybrid is None
    assert selected.strategy == "baseline"
    assert compare_plan_bundles(selected.bundle, baseline.bundle) == 0

    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        for suffix in OUTPUT_TABLE_SUFFIXES:
            assert f"Full_ORTools_Plan_{suffix}" in tables
        kpis = dict(
            conn.execute(
                'SELECT KPI, Deger FROM "Full_ORTools_Plan_KPI_Ozet" WHERE KPI IN (?, ?, ?, ?, ?)',
                (
                    "Secilen_Plan_Stratejisi",
                    "Baseline_Tamamen_Karsilanan_Malzeme_Orani",
                    "Hybrid_Tamamen_Karsilanan_Malzeme_Orani",
                    "Secilen_Gun_Kullanim_Orani",
                    "Secilen_Ton_Kapasite_Kullanim_Orani",
                ),
            ).fetchall()
        )
    assert kpis["Secilen_Plan_Stratejisi"] == "baseline"
    assert float(kpis["Baseline_Tamamen_Karsilanan_Malzeme_Orani"]) == baseline.bundle.fully_met_ratio
    assert kpis["Hybrid_Tamamen_Karsilanan_Malzeme_Orani"] is None
    assert float(kpis["Secilen_Gun_Kullanim_Orani"]) == baseline.bundle.global_day_util
    assert float(kpis["Secilen_Ton_Kapasite_Kullanim_Orani"]) == baseline.bundle.global_ton_util


def test_hybrid_wrapper_is_deterministic_without_model(tmp_path: Path) -> None:
    db_path = tmp_path / "hybrid-deterministic.sqlite"
    seed_minimal_planner_inputs(db_path)

    run_hybrid_planner(
        db_path,
        min_run_days=3,
        model_path=tmp_path / "missing-policy.pt",
    )
    first_snapshot = snapshot_output_tables(db_path)

    run_hybrid_planner(
        db_path,
        min_run_days=3,
        model_path=tmp_path / "missing-policy.pt",
    )
    second_snapshot = snapshot_output_tables(db_path)

    assert second_snapshot == first_snapshot
