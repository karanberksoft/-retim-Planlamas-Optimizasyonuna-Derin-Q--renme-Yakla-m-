from __future__ import annotations

import runpy
import sqlite3
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).resolve().parents[1] / "codex-ortools_planner.py"
MODULE = runpy.run_path(str(MODULE_PATH))
ProductionPlanner = MODULE["ProductionPlanner"]


def create_jobs_table(conn: sqlite3.Connection, prefix: str) -> None:
    conn.execute(
        f"""
        CREATE TABLE [{prefix}_Uretim_Isleri] (
            Is_ID INTEGER PRIMARY KEY,
            Malzeme TEXT,
            Fabrika TEXT,
            Firin TEXT,
            Hat TEXT,
            Baslangic_Tarihi TEXT,
            Bitis_Tarihi TEXT,
            Uretim_Gun_Sayisi INTEGER,
            Ilk_Gun_Uretim_Miktari REAL,
            Diger_Gunler_Gunluk_Uretim_Miktari REAL,
            Toplam_Uretim_Miktari REAL,
            Toplam_Firin_Cekisi REAL,
            Notlar TEXT
        )
        """
    )


def seed_jobs(conn: sqlite3.Connection, prefix: str, rows: list[tuple[object, ...]]) -> None:
    conn.executemany(
        f"""
        INSERT INTO [{prefix}_Uretim_Isleri] (
            Is_ID,
            Malzeme,
            Fabrika,
            Firin,
            Hat,
            Baslangic_Tarihi,
            Bitis_Tarihi,
            Uretim_Gun_Sayisi,
            Ilk_Gun_Uretim_Miktari,
            Diger_Gunler_Gunluk_Uretim_Miktari,
            Toplam_Uretim_Miktari,
            Toplam_Firin_Cekisi,
            Notlar
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def seed_line_month_limits(conn: sqlite3.Connection, rows: list[tuple[object, ...]]) -> None:
    conn.execute(
        """
        CREATE TABLE Hattaki_Aylik_Max_Malzeme_Sayis (
            Fabrika TEXT,
            Firin TEXT,
            Hatlar TEXT,
            Hattaki_Aylik_Max_Malzeme_Sayisi INTEGER
        )
        """
    )
    conn.executemany(
        """
        INSERT INTO Hattaki_Aylik_Max_Malzeme_Sayis (
            Fabrika, Firin, Hatlar, Hattaki_Aylik_Max_Malzeme_Sayisi
        ) VALUES (?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def seed_closure_rows(conn: sqlite3.Connection, rows: list[tuple[object, ...]]) -> None:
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
    conn.executemany(
        """
        INSERT INTO Renk_Plani_X (
            Fabrika, Firin, "Baslangic Tarihi", "Bitis Tarihi", Renk
        ) VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def build_planner(tmp_path: Path, rows: list[tuple[object, ...]], prefix: str = "TEST") -> object:
    db_path = tmp_path / "validation.sqlite"
    planner = ProductionPlanner(db_path, prefix)
    create_jobs_table(planner.conn, prefix)
    seed_jobs(planner.conn, prefix, rows)
    return planner


def fetch_parallel_rows(conn: sqlite3.Connection, prefix: str) -> list[tuple[object, ...]]:
    return conn.execute(
        f"""
        SELECT Baslangic_Tarihi, Bitis_Tarihi, Malzeme, Ayni_Gun_Aktif_Hat_Sayisi, Hat_Listesi
        FROM [{prefix}_Paralel_Urun_Ozet_Aralik]
        ORDER BY Baslangic_Tarihi, Bitis_Tarihi, Malzeme
        """
    ).fetchall()


def test_validation_accepts_valid_output(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "ok"),
        (2, "100", "10", "20", "B", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "ok"),
        (3, "200", "10", "20", "A", "2026-01-04", "2026-01-06", 3, 100, 80, 260, 3.0, "ok"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_fails_when_output_table_is_missing(tmp_path: Path) -> None:
    planner = ProductionPlanner(tmp_path / "missing-table.sqlite", "TEST")
    try:
        with pytest.raises(RuntimeError, match="does not exist"):
            planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_fails_for_invalid_date_format(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026/01/01", "2026-01-03", 3, 100, 80, 260, 3.0, "bad-date"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "INVALID_DATE" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_fails_for_invalid_date_range(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-05", "2026-01-03", 3, 100, 80, 260, 3.0, "bad-range"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "INVALID_RANGE" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_fails_for_min_days_rule(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-02", 2, 100, 80, 180, 2.0, "too-short"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "MIN_DAYS" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_uses_configured_min_run_days_when_higher(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-04", 4, 100, 80, 340, 4.0, "too-short-for-5"),
    ]
    db_path = tmp_path / "validation-min-days-high.sqlite"
    planner = ProductionPlanner(db_path, "TEST", min_run_days=5)
    try:
        create_jobs_table(planner.conn, "TEST")
        seed_jobs(planner.conn, "TEST", rows)
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        text = str(exc_info.value)
        assert "MIN_DAYS" in text
        assert "minimum is 5" in text
    finally:
        planner.conn.close()


def test_validation_uses_configured_min_run_days_when_lower(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-02", 2, 100, 80, 180, 2.0, "valid-for-2"),
    ]
    db_path = tmp_path / "validation-min-days-low.sqlite"
    planner = ProductionPlanner(db_path, "TEST", min_run_days=2)
    try:
        create_jobs_table(planner.conn, "TEST")
        seed_jobs(planner.conn, "TEST", rows)
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_error_message_has_expected_contract_fields(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-02", 2, 100, 80, 180, 2.0, "too-short"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        lines = str(exc_info.value).splitlines()
        assert lines[0] == "Output validation failed for [TEST_Uretim_Isleri] with 1 violation(s)."
        assert lines[1].startswith("Breakdown: ")
        assert "MIN_DAYS=1" in lines[1]
        assert lines[2] == "Sample (first 1):"
        assert lines[3].startswith("[MIN_DAYS] job=1 ")
    finally:
        planner.conn.close()


def test_validation_fails_for_line_overlap_rule(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-03", "2026-01-05", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "LINE_OVERLAP" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_fails_for_material_parallel_limit_rule(tmp_path: Path) -> None:
    rows = [
        (1, "300", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "300", "10", "20", "B", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-2"),
        (3, "300", "10", "20", "C", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-3"),
        (4, "300", "10", "20", "D", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-4"),
        (5, "300", "10", "20", "E", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-5"),
        (6, "300", "10", "20", "F", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-6"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "MATERIAL_PARALLEL_LIMIT" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_accepts_material_parallel_limit_at_boundary(tmp_path: Path) -> None:
    rows = [
        (1, "300", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "300", "10", "20", "B", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-2"),
        (3, "300", "10", "20", "C", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-3"),
        (4, "300", "10", "20", "D", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-4"),
        (5, "300", "10", "20", "E", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-5"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_fails_for_line_month_change_limit_rule(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-04", "2026-01-06", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        seed_line_month_limits(planner.conn, [("10", "20", "A", 1)])
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "LINE_MONTH_CHANGE_LIMIT" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_accepts_output_when_line_month_change_limit_is_satisfied(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-04", "2026-01-06", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        seed_line_month_limits(planner.conn, [("10", "20", "A", 2)])
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_ignores_dirty_line_month_change_limit_values(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-04", "2026-01-06", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        seed_line_month_limits(
            planner.conn,
            [
                ("10", "20", "A", 0),
                ("10", "20", "A", -1),
                ("10", "20", "A", "abc"),
                ("10", "20", "A", None),
            ],
        )
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_ignores_line_month_change_limit_when_line_missing(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-04", "2026-01-06", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        seed_line_month_limits(planner.conn, [("99", "99", "Z", 1)])
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_fails_for_open_gap_when_gap_is_partially_closed(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-06", "2026-01-08", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        seed_closure_rows(
            planner.conn,
            [
                ("10", "20", "2026-01-04", "2026-01-04", "HAT KAPALI CALISILMAZ"),
            ],
        )
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "OPEN_GAP" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_fails_for_open_gap_between_jobs_on_same_line(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-05", "2026-01-07", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "OPEN_GAP" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_accepts_gap_when_all_gap_days_are_closed(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-05", "2026-01-07", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        seed_closure_rows(
            planner.conn,
            [
                ("10", "20", "2026-01-04", "2026-01-04", "HAT KAPALI CALISILMAZ"),
            ],
        )
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_fails_for_closed_day_production(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        seed_closure_rows(
            planner.conn,
            [
                ("10", "20", "2026-01-02", "2026-01-02", "HAT KAPALI CALISILMAZ"),
            ],
        )
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "CLOSED_DAY_PRODUCTION" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_fails_for_open_gap_across_month_boundary(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-29", "2026-01-31", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-02-02", "2026-02-04", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            planner.validate_output_jobs_or_raise("TEST")
        assert "OPEN_GAP" in str(exc_info.value)
    finally:
        planner.conn.close()


def test_validation_accepts_adjacent_jobs_without_gap(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-04", "2026-01-06", 3, 100, 80, 260, 3.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        planner.validate_output_jobs_or_raise("TEST")
    finally:
        planner.conn.close()


def test_validation_does_not_report_open_gap_for_overlapping_ranges(tmp_path: Path) -> None:
    rows = [
        (1, "100", "10", "20", "A", "2026-01-01", "2026-01-05", 5, 100, 80, 420, 5.0, "job-1"),
        (2, "200", "10", "20", "A", "2026-01-04", "2026-01-08", 5, 100, 80, 420, 5.0, "job-2"),
    ]
    planner = build_planner(tmp_path, rows)
    try:
        _sample, counts = planner.collect_output_validation_issues("TEST", max_samples=100)
        assert counts.get("LINE_OVERLAP", 0) > 0
        assert counts.get("OPEN_GAP", 0) == 0
    finally:
        planner.conn.close()


def test_parallel_report_excludes_single_line_runs(tmp_path: Path) -> None:
    planner = ProductionPlanner(tmp_path / "single-line.sqlite", "TEST")
    try:
        planner.ensure_output_tables()
        rows = [
            (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "single-line"),
        ]
        seed_jobs(planner.conn, "TEST", rows)
        planner.write_parallel_product_range_summary()
        assert fetch_parallel_rows(planner.conn, "TEST") == []
    finally:
        planner.conn.close()


def test_parallel_report_compresses_two_line_parallel_to_single_range(tmp_path: Path) -> None:
    planner = ProductionPlanner(tmp_path / "two-lines.sqlite", "TEST")
    try:
        planner.ensure_output_tables()
        rows = [
            (1, "100", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "line-a"),
            (2, "100", "10", "20", "B", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "line-b"),
        ]
        seed_jobs(planner.conn, "TEST", rows)
        planner.write_parallel_product_range_summary()
        parallel_rows = fetch_parallel_rows(planner.conn, "TEST")
        assert len(parallel_rows) == 1
        assert parallel_rows[0][0] == "2026-01-01"
        assert parallel_rows[0][1] == "2026-01-03"
        assert parallel_rows[0][2] == "100"
        assert parallel_rows[0][3] == 2
        assert parallel_rows[0][4] == "10/20/A;10/20/B"
    finally:
        planner.conn.close()


def test_parallel_report_compresses_six_line_parallel_to_single_range(tmp_path: Path) -> None:
    planner = ProductionPlanner(tmp_path / "six-lines.sqlite", "TEST")
    try:
        planner.ensure_output_tables()
        rows = [
            (1, "300", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-1"),
            (2, "300", "10", "20", "B", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-2"),
            (3, "300", "10", "20", "C", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-3"),
            (4, "300", "10", "20", "D", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-4"),
            (5, "300", "10", "20", "E", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-5"),
            (6, "300", "10", "20", "F", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "job-6"),
        ]
        seed_jobs(planner.conn, "TEST", rows)
        planner.write_parallel_product_range_summary()
        parallel_rows = fetch_parallel_rows(planner.conn, "TEST")
        assert len(parallel_rows) == 1
        assert parallel_rows[0][0] == "2026-01-01"
        assert parallel_rows[0][1] == "2026-01-03"
        assert parallel_rows[0][3] == 6
        assert "10/20/F" in parallel_rows[0][4]
    finally:
        planner.conn.close()


def test_parallel_report_splits_ranges_when_line_set_changes(tmp_path: Path) -> None:
    planner = ProductionPlanner(tmp_path / "set-change.sqlite", "TEST")
    try:
        planner.ensure_output_tables()
        rows = [
            (1, "900", "10", "20", "A", "2026-01-01", "2026-01-06", 6, 100, 80, 500, 6.0, "line-a"),
            (2, "900", "10", "20", "B", "2026-01-01", "2026-01-04", 4, 100, 80, 340, 4.0, "line-b"),
            (3, "900", "10", "20", "C", "2026-01-05", "2026-01-06", 2, 100, 80, 180, 2.0, "line-c"),
        ]
        seed_jobs(planner.conn, "TEST", rows)
        planner.write_parallel_product_range_summary()
        parallel_rows = fetch_parallel_rows(planner.conn, "TEST")
        assert len(parallel_rows) == 2
        assert tuple(parallel_rows[0]) == ("2026-01-01", "2026-01-04", "900", 2, "10/20/A;10/20/B")
        assert tuple(parallel_rows[1]) == ("2026-01-05", "2026-01-06", "900", 2, "10/20/A;10/20/C")
    finally:
        planner.conn.close()


@pytest.mark.parametrize("prefix", ["ORTools_Plan", "Full_ORTools_Plan"])
def test_parallel_report_table_exists_and_writes_for_main_prefixes(tmp_path: Path, prefix: str) -> None:
    planner = ProductionPlanner(tmp_path / f"{prefix}.sqlite", prefix)
    try:
        planner.ensure_output_tables()
        exists = planner.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?",
            (f"{prefix}_Paralel_Urun_Ozet_Aralik",),
        ).fetchone()
        assert exists is not None

        rows = [
            (1, "500", "10", "20", "A", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "line-a"),
            (2, "500", "10", "20", "B", "2026-01-01", "2026-01-03", 3, 100, 80, 260, 3.0, "line-b"),
        ]
        seed_jobs(planner.conn, prefix, rows)
        planner.write_parallel_product_range_summary()
        rows = fetch_parallel_rows(planner.conn, prefix)
        assert len(rows) == 1
        assert rows[0][0] == "2026-01-01"
        assert rows[0][1] == "2026-01-03"
        assert rows[0][3] == 2
    finally:
        planner.conn.close()


def test_load_demands_raises_clear_error_when_no_period_columns(tmp_path: Path) -> None:
    planner = ProductionPlanner(tmp_path / "no-periods.sqlite", "TEST")
    try:
        planner.conn.execute(
            """
            CREATE TABLE PD_Talepler (
                Malzeme TEXT,
                "Başlangıç Stoku" REAL
            )
            """
        )
        planner.conn.execute(
            'INSERT INTO PD_Talepler (Malzeme, "Başlangıç Stoku") VALUES (?, ?)',
            ("100", 5.0),
        )
        planner.conn.commit()

        with pytest.raises(RuntimeError, match="DD.MM.YYYY"):
            planner.load_demands()
    finally:
        planner.conn.close()


def test_load_lines_and_calendar_accepts_standard_turkish_closure_columns(tmp_path: Path) -> None:
    planner = ProductionPlanner(tmp_path / "closure-columns.sqlite", "TEST")
    try:
        planner.conn.execute(
            """
            CREATE TABLE PD_Talepler (
                Malzeme TEXT,
                "31.01.2026" REAL,
                "Başlangıç Stoku" REAL
            )
            """
        )
        planner.conn.execute(
            'INSERT INTO PD_Talepler (Malzeme, "31.01.2026", "Başlangıç Stoku") VALUES (?, ?, ?)',
            ("100", 10.0, 0.0),
        )
        planner.conn.execute(
            """
            CREATE TABLE Playground_x (
                Fabrika TEXT,
                Firin TEXT,
                Hatlar TEXT
            )
            """
        )
        planner.conn.execute(
            "INSERT INTO Playground_x (Fabrika, Firin, Hatlar) VALUES (?, ?, ?)",
            ("10", "20", "A"),
        )
        planner.conn.execute(
            """
            CREATE TABLE Renk_Plani_X (
                Fabrika TEXT,
                Firin TEXT,
                "Başlangıç Tarihi" TEXT,
                "Bitiş Tarihi" TEXT,
                Renk TEXT
            )
            """
        )
        planner.conn.execute(
            """
            INSERT INTO Renk_Plani_X (
                Fabrika, Firin, "Başlangıç Tarihi", "Bitiş Tarihi", Renk
            ) VALUES (?, ?, ?, ?, ?)
            """,
            ("10", "20", "2026-01-01", "2026-01-05", "HAT KAPALI ÇALIŞILMAZ"),
        )
        planner.conn.commit()

        planner.load_demands()
        planner.load_lines_and_calendar()

        line_key = ("10", "20", "A")
        assert planner.base_open[line_key][0] is False
        assert planner.base_open[line_key][4] is False
    finally:
        planner.conn.close()
