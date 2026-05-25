from __future__ import annotations

import runpy
import sqlite3
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "codex-ortools_planner.py"
MODULE = runpy.run_path(str(MODULE_PATH))
ProductionPlanner = MODULE["ProductionPlanner"]
OUTPUT_TABLE_SUFFIXES = MODULE["OUTPUT_TABLE_SUFFIXES"]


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


def run_planner(db_path: Path, prefix: str = "TEST") -> None:
    planner = ProductionPlanner(db_path, prefix)
    try:
        planner.run()
    finally:
        planner.conn.close()


def snapshot_output_tables(db_path: Path, prefix: str = "TEST") -> dict[str, tuple[tuple[str, ...], tuple[tuple[object, ...], ...]]]:
    snapshots: dict[str, tuple[tuple[str, ...], tuple[tuple[object, ...], ...]]] = {}
    with sqlite3.connect(db_path) as conn:
        for suffix in OUTPUT_TABLE_SUFFIXES:
            table_name = f"{prefix}_{suffix}"
            columns = tuple(
                row[1]
                for row in conn.execute(
                    f'PRAGMA table_info("{table_name}")'
                ).fetchall()
            )
            rows = tuple(
                sorted(
                    (tuple(row) for row in conn.execute(f'SELECT * FROM "{table_name}"').fetchall()),
                    key=repr,
                )
            )
            snapshots[table_name] = (columns, rows)
    return snapshots


def test_planner_run_end_to_end_minimal_pipeline(tmp_path: Path) -> None:
    db_path = tmp_path / "planner-e2e.sqlite"
    seed_minimal_planner_inputs(db_path)

    run_planner(db_path, prefix="TEST")

    with sqlite3.connect(db_path) as conn:
        existing_tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        for suffix in OUTPUT_TABLE_SUFFIXES:
            assert f"TEST_{suffix}" in existing_tables

        job_count = conn.execute('SELECT COUNT(*) FROM "TEST_Uretim_Isleri"').fetchone()[0]
        demand_stock_count = conn.execute('SELECT COUNT(*) FROM "TEST_Talep_Stok"').fetchone()[0]
        total_open_demand = conn.execute(
            'SELECT Deger FROM "TEST_KPI_Ozet" WHERE KPI = ?',
            ("Toplam_Acik_Talep",),
        ).fetchone()[0]

        assert job_count > 0
        assert demand_stock_count == 1
        assert float(total_open_demand) <= 1e-9


def test_planner_run_is_deterministic_for_same_input(tmp_path: Path) -> None:
    db_path = tmp_path / "planner-deterministic.sqlite"
    seed_minimal_planner_inputs(db_path)

    run_planner(db_path, prefix="TEST")
    first_snapshot = snapshot_output_tables(db_path, prefix="TEST")

    run_planner(db_path, prefix="TEST")
    second_snapshot = snapshot_output_tables(db_path, prefix="TEST")

    assert second_snapshot == first_snapshot


def test_planner_run_has_no_open_gap_violations_in_output_validation(tmp_path: Path) -> None:
    db_path = tmp_path / "planner-open-gap.sqlite"
    seed_minimal_planner_inputs(db_path)

    run_planner(db_path, prefix="TEST")

    planner = ProductionPlanner(db_path, "TEST")
    try:
        _sample, counts = planner.collect_output_validation_issues("TEST", max_samples=200)
        assert counts.get("OPEN_GAP", 0) == 0
    finally:
        planner.conn.close()


def test_planner_talep_stok_includes_stock_only_materials_for_full_and_partial_coverage(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "planner-stocked-errors.sqlite"
    seed_minimal_planner_inputs(db_path)

    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO PD_Talepler (Malzeme, "31.01.2026", "Baslangic Stoku")
            VALUES (?, ?, ?)
            """,
            [
                ("ERR_FULL", 100.0, 120.0),
                ("ERR_PART", 200.0, 80.0),
            ],
        )
        conn.commit()

    run_planner(db_path, prefix="TEST")

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT Malzeme, Donem_Talebi, Donem_Basi_Stok, Karsilanan_Talep_Miktari, Kalan_Acik_Talep
            FROM "TEST_Talep_Stok"
            WHERE Malzeme IN ('ERR_FULL', 'ERR_PART')
            ORDER BY Malzeme
            """
        ).fetchall()

    assert len(rows) == 2
    by_material = {row["Malzeme"]: row for row in rows}

    full_row = by_material["ERR_FULL"]
    assert float(full_row["Donem_Basi_Stok"]) == 120.0
    assert float(full_row["Donem_Talebi"]) == 100.0
    assert float(full_row["Karsilanan_Talep_Miktari"]) == 100.0
    assert float(full_row["Kalan_Acik_Talep"]) == 0.0

    partial_row = by_material["ERR_PART"]
    assert float(partial_row["Donem_Basi_Stok"]) == 80.0
    assert float(partial_row["Donem_Talebi"]) == 200.0
    assert float(partial_row["Karsilanan_Talep_Miktari"]) == 80.0
    assert float(partial_row["Kalan_Acik_Talep"]) == 120.0
