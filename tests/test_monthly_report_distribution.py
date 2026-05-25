from __future__ import annotations

import runpy
import sqlite3
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).resolve().parents[1] / "aylik_fabrika_hat_raporu.py"
MODULE = runpy.run_path(str(MODULE_PATH))
collect_monthly_tons_by_firin_cekisi = MODULE["collect_monthly_tons_by_firin_cekisi"]
collect_monthly_tons_by_gramaj = MODULE["collect_monthly_tons_by_gramaj"]
collect_color_factory_month_metrics = MODULE["collect_color_factory_month_metrics"]
collect_uss_month_metrics = MODULE["collect_uss_month_metrics"]
collect_unmet_factory_color_month_metrics = MODULE["collect_unmet_factory_color_month_metrics"]
collect_upload_production_plan_rows = MODULE["collect_upload_production_plan_rows"]


def create_plan_table(db_path: Path, table_name: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            f"""
            CREATE TABLE "{table_name}" (
                Is_ID INTEGER,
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
                Toplam_Firin_Cekisi REAL
            )
            """
        )
        conn.commit()


def seed_long_job(db_path: Path, table_name: str) -> None:
    # 2026-05-22..2026-12-31 = 224 days
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            f"""
            INSERT INTO "{table_name}" (
                Is_ID, Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi,
                Uretim_Gun_Sayisi, Ilk_Gun_Uretim_Miktari, Diger_Gunler_Gunluk_Uretim_Miktari,
                Toplam_Uretim_Miktari, Toplam_Firin_Cekisi
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                "12017",
                "5001",
                "10",
                "11",
                "2026-05-22",
                "2026-12-31",
                224,
                100.0,
                80.0,
                17940.0,
                15407.0112,
            ),
        )
        conn.commit()


def create_color_support_tables(plan_db_path: Path) -> None:
    with sqlite3.connect(plan_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Is_Talep_Esleme (
                Is_ID INTEGER,
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Atanan_Miktar REAL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Talep_Stok (
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Kalan_Acik_Talep REAL
            )
            """
        )
        for month in ("2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"):
            conn.execute(
                "INSERT INTO Full_ORTools_Plan_Talep_Stok (Malzeme, Talep_Donemi, Kalan_Acik_Talep) VALUES (?, ?, ?)",
                ("12017", month, 0.0),
            )
        conn.commit()


def create_minimal_etl_for_color(etl_db_path: Path) -> None:
    with sqlite3.connect(etl_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE talepler_x (
                Malzeme TEXT,
                Gramaj REAL,
                Renk TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE "Talep_Renk Map" (
                Talepteki_Renk TEXT,
                Firindaki_Renk TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO talepler_x (Malzeme, Gramaj, Renk) VALUES (?, ?, ?)",
            ("12017", 1000.0, "RENKSIZ"),
        )
        conn.commit()


def test_firin_cekisi_distribution_spreads_long_job_across_months(tmp_path: Path) -> None:
    db_path = tmp_path / "plan.sqlite"
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(db_path, table_name)
    seed_long_job(db_path, table_name)

    tons, months = collect_monthly_tons_by_firin_cekisi(db_path, table_name)

    assert "2026-05" in months
    assert "2026-12" in months
    assert len(months) == 8

    assert tons[("5001", "10", "11", "2026-05")] == pytest.approx(687.813, abs=1e-6)
    assert tons[("5001", "10", "11", "2026-06")] == pytest.approx(2063.439, abs=1e-6)
    assert tons[("5001", "10", "11", "2026-12")] == pytest.approx(2132.2203, abs=1e-6)
    assert sum(tons.values()) == pytest.approx(15407.0112, abs=1e-6)


def test_gramaj_distribution_spreads_long_job_across_months(tmp_path: Path) -> None:
    db_path = tmp_path / "plan.sqlite"
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(db_path, table_name)
    seed_long_job(db_path, table_name)

    gramaj_map = {"12017": 1000.0}
    tons, months, missing = collect_monthly_tons_by_gramaj(db_path, table_name, gramaj_map)

    assert "2026-05" in months
    assert "2026-12" in months
    assert len(months) == 8
    assert missing == {}

    assert tons[("5001", "10", "11", "2026-05")] == pytest.approx(0.82, abs=1e-9)
    assert tons[("5001", "10", "11", "2026-06")] == pytest.approx(2.4, abs=1e-9)
    assert tons[("5001", "10", "11", "2026-12")] == pytest.approx(2.48, abs=1e-9)
    assert sum(tons.values()) == pytest.approx(17.94, abs=1e-9)


def test_color_summary_production_matches_monthly_gramaj_distribution(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    etl_db_path = tmp_path / "etl.sqlite"
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(plan_db_path, table_name)
    seed_long_job(plan_db_path, table_name)
    create_color_support_tables(plan_db_path)
    create_minimal_etl_for_color(etl_db_path)

    gramaj_map = {"12017": 1000.0}
    tons, months, missing = collect_monthly_tons_by_gramaj(plan_db_path, table_name, gramaj_map)
    assert missing == {}
    assert months == ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]

    (
        months_color,
        _color_rows,
        prod_by_factory_color_month,
        _stock_by_factory_color_month,
        _served_by_factory_color_month,
        _diagnostics,
    ) = collect_color_factory_month_metrics(plan_db_path, etl_db_path, table_name)

    assert months_color == months
    for month in months:
        expected = tons[("5001", "10", "11", month)]
        actual = prod_by_factory_color_month[("5001", "RENKSIZ", month)]
        assert actual == pytest.approx(expected, abs=1e-9)


def test_color_summary_reads_stock_columns_by_name_when_order_differs(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    etl_db_path = tmp_path / "etl.sqlite"
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(plan_db_path, table_name)
    create_color_support_tables(plan_db_path)
    create_minimal_etl_for_color(etl_db_path)

    with sqlite3.connect(etl_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE Stok (
                "Toplam Stok Adet" REAL,
                "Depo Yeri" TEXT,
                "Malzeme" TEXT,
                "Üretim Yeri" TEXT
            )
            """
        )
        conn.execute(
            'INSERT INTO Stok ("Toplam Stok Adet", "Depo Yeri", "Malzeme", "Üretim Yeri") VALUES (?, ?, ?, ?)',
            (120.0, "D1", "12017", "5001"),
        )
        conn.commit()

    (
        months_color,
        _color_rows,
        _prod_by_factory_color_month,
        stock_by_factory_color_month,
        _served_by_factory_color_month,
        _diagnostics,
    ) = collect_color_factory_month_metrics(plan_db_path, etl_db_path, table_name, unit="adet")

    assert "2026-05" in months_color
    assert stock_by_factory_color_month[("5001", "RENKSIZ", "2026-05")] == pytest.approx(120.0, abs=1e-9)


def test_color_summary_ignores_unresolvable_stock_columns_without_crashing(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    etl_db_path = tmp_path / "etl.sqlite"
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(plan_db_path, table_name)
    seed_long_job(plan_db_path, table_name)
    create_color_support_tables(plan_db_path)
    create_minimal_etl_for_color(etl_db_path)

    baseline = collect_color_factory_month_metrics(plan_db_path, etl_db_path, table_name, unit="adet")
    (
        baseline_months,
        baseline_colors,
        baseline_prod,
        baseline_stock,
        baseline_served,
        baseline_diag,
    ) = baseline

    with sqlite3.connect(etl_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE Stok (
                "X1" REAL,
                "X2" TEXT,
                "X3" TEXT,
                "X4" TEXT
            )
            """
        )
        conn.execute(
            'INSERT INTO Stok ("X1", "X2", "X3", "X4") VALUES (?, ?, ?, ?)',
            (999999.0, "5001", "12017", "dummy"),
        )
        conn.commit()

    after = collect_color_factory_month_metrics(plan_db_path, etl_db_path, table_name, unit="adet")
    (
        after_months,
        after_colors,
        after_prod,
        after_stock,
        after_served,
        after_diag,
    ) = after

    assert after_months == baseline_months
    assert after_colors == baseline_colors
    assert dict(after_prod) == dict(baseline_prod)
    assert dict(after_stock) == dict(baseline_stock)
    assert dict(after_served) == dict(baseline_served)
    assert dict(after_diag) == dict(baseline_diag)


def test_upload_plan_rows_split_long_job_by_month(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(plan_db_path, table_name)
    seed_long_job(plan_db_path, table_name)

    rows = collect_upload_production_plan_rows(plan_db_path, table_name)
    filtered = [row for row in rows if row[0] == "12017" and row[1] == "5001"]
    by_period = {row[2]: row[4] for row in filtered}

    assert by_period == {
        "1.05.2026": 820,
        "1.06.2026": 2400,
        "1.07.2026": 2480,
        "1.08.2026": 2480,
        "1.09.2026": 2400,
        "1.10.2026": 2480,
        "1.11.2026": 2400,
        "1.12.2026": 2480,
    }


def test_unmet_color_summary_is_reported_under_belirsiz_factory(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    etl_db_path = tmp_path / "etl.sqlite"
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(plan_db_path, table_name)
    seed_long_job(plan_db_path, table_name)
    create_color_support_tables(plan_db_path)
    create_minimal_etl_for_color(etl_db_path)

    with sqlite3.connect(plan_db_path) as conn:
        conn.execute(
            """
            UPDATE Full_ORTools_Plan_Talep_Stok
            SET Kalan_Acik_Talep = 150.0
            WHERE Talep_Donemi = '2026-06'
            """
        )
        conn.commit()

    unmet_ton = collect_unmet_factory_color_month_metrics(plan_db_path, etl_db_path, unit="ton")
    unmet_adet = collect_unmet_factory_color_month_metrics(plan_db_path, etl_db_path, unit="adet")

    assert unmet_ton[("BELIRSIZ", "RENKSIZ", "2026-06")] == pytest.approx(0.15, abs=1e-9)
    assert unmet_adet[("BELIRSIZ", "RENKSIZ", "2026-06")] == pytest.approx(150.0, abs=1e-9)


def test_uss_metrics_provide_monthly_produced_served_unmet_and_stock_for_ton_and_adet(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    etl_db_path = tmp_path / "etl.sqlite"
    production_table = "Full_ORTools_Plan_Uretim_Isleri"
    create_plan_table(plan_db_path, production_table)

    with sqlite3.connect(plan_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Talep_Stok (
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Donem_Talebi REAL,
                Bu_Donemde_Uretilen REAL,
                Karsilanan_Talep_Miktari REAL,
                Kalan_Acik_Talep REAL,
                Donem_Sonu_Stok REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Talep_Stok (
                Malzeme, Talep_Donemi, Donem_Talebi, Bu_Donemde_Uretilen, Karsilanan_Talep_Miktari, Kalan_Acik_Talep, Donem_Sonu_Stok
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("12017", "2026-06", 180.0, 100.0, 130.0, 50.0, 240.0),
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Talep_Stok (
                Malzeme, Talep_Donemi, Donem_Talebi, Bu_Donemde_Uretilen, Karsilanan_Talep_Miktari, Kalan_Acik_Talep, Donem_Sonu_Stok
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("12017", "2026-06", 75.0, 50.0, 40.0, 35.0, 110.0),
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Talep_Stok (
                Malzeme, Talep_Donemi, Donem_Talebi, Bu_Donemde_Uretilen, Karsilanan_Talep_Miktari, Kalan_Acik_Talep, Donem_Sonu_Stok
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("12017", "2026-07", 130.0, 80.0, 60.0, 20.0, 180.0),
        )
        conn.execute(
            f"""
            INSERT INTO "{production_table}" (
                Is_ID, Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi,
                Uretim_Gun_Sayisi, Ilk_Gun_Uretim_Miktari, Diger_Gunler_Gunluk_Uretim_Miktari,
                Toplam_Uretim_Miktari, Toplam_Firin_Cekisi
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (1, "12017", "5001", "10", "11", "2026-06-01", "2026-06-02", 2, 100.0, 100.0, 200.0, 0.0),
        )
        conn.execute(
            f"""
            INSERT INTO "{production_table}" (
                Is_ID, Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi,
                Uretim_Gun_Sayisi, Ilk_Gun_Uretim_Miktari, Diger_Gunler_Gunluk_Uretim_Miktari,
                Toplam_Uretim_Miktari, Toplam_Firin_Cekisi
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (2, "12017", "5001", "10", "11", "2026-07-01", "2026-07-01", 1, 80.0, 0.0, 80.0, 0.0),
        )
        conn.commit()

    with sqlite3.connect(etl_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE talepler_x (
                Malzeme TEXT,
                Gramaj REAL,
                Renk TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO talepler_x (Malzeme, Gramaj, Renk) VALUES (?, ?, ?)",
            ("12017", 1000.0, "RENKSIZ"),
        )
        conn.execute(
            """
            CREATE TABLE "Talepler" (
                "Malzeme" TEXT,
                "Net ağırlığı" REAL,
                "06.2026 ADT" TEXT,
                "07.2026 ADT" TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO "Talepler" (
                "Malzeme",
                "Net ağırlığı",
                "06.2026 ADT",
                "07.2026 ADT"
            ) VALUES (?, ?, ?, ?)
            """,
            ("12017", 1000.0, "300", "140"),
        )
        conn.commit()

    months_ton, metric_ton = collect_uss_month_metrics(plan_db_path, etl_db_path, unit="ton")
    months_adet, metric_adet = collect_uss_month_metrics(plan_db_path, etl_db_path, unit="adet")

    assert months_ton == ["2026-06", "2026-07"]
    assert months_adet == ["2026-06", "2026-07"]

    assert metric_adet["Toplam_Talep"]["2026-06"] == pytest.approx(300000.0, abs=1e-9)
    assert metric_adet["Toplam_Talep"]["2026-07"] == pytest.approx(140000.0, abs=1e-9)
    assert metric_adet["Uretilen"]["2026-06"] == pytest.approx(200.0, abs=1e-9)
    assert metric_adet["Karsilanan"]["2026-06"] == pytest.approx(170.0, abs=1e-9)
    assert metric_adet["Stoktan_Karsilanan"]["2026-06"] == pytest.approx(20.0, abs=1e-9)
    assert metric_adet["Karsilanamayan"]["2026-06"] == pytest.approx(85.0, abs=1e-9)
    assert metric_adet["Stok"]["2026-06"] == pytest.approx(350.0, abs=1e-9)

    assert metric_ton["Toplam_Talep"]["2026-06"] == pytest.approx(300.0, abs=1e-9)
    assert metric_ton["Toplam_Talep"]["2026-07"] == pytest.approx(140.0, abs=1e-9)
    assert metric_ton["Uretilen"]["2026-06"] == pytest.approx(0.2, abs=1e-9)
    assert metric_ton["Karsilanan"]["2026-06"] == pytest.approx(0.17, abs=1e-9)
    assert metric_ton["Stoktan_Karsilanan"]["2026-06"] == pytest.approx(0.02, abs=1e-9)
    assert metric_ton["Karsilanamayan"]["2026-06"] == pytest.approx(0.085, abs=1e-9)
    assert metric_ton["Stok"]["2026-06"] == pytest.approx(0.35, abs=1e-9)


def test_uss_summary_toplam_talep_falls_back_when_talepler_missing(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    etl_db_path = tmp_path / "etl.sqlite"
    production_table = "Full_ORTools_Plan_Uretim_Isleri"

    create_plan_table(plan_db_path, production_table)
    with sqlite3.connect(plan_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Talep_Stok (
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Donem_Talebi REAL,
                Bu_Donemde_Uretilen REAL,
                Karsilanan_Talep_Miktari REAL,
                Kalan_Acik_Talep REAL,
                Donem_Sonu_Stok REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Talep_Stok (
                Malzeme, Talep_Donemi, Donem_Talebi, Bu_Donemde_Uretilen, Karsilanan_Talep_Miktari, Kalan_Acik_Talep, Donem_Sonu_Stok
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("12017", "2026-06", 90.0, 50.0, 60.0, 30.0, 10.0),
        )
        conn.commit()

    with sqlite3.connect(etl_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE talepler_x (
                Malzeme TEXT,
                Gramaj REAL,
                Renk TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO talepler_x (Malzeme, Gramaj, Renk) VALUES (?, ?, ?)",
            ("12017", 1000.0, "RENKSIZ"),
        )
        conn.commit()

    months_ton, metric_ton = collect_uss_month_metrics(plan_db_path, etl_db_path, unit="ton")
    months_adet, metric_adet = collect_uss_month_metrics(plan_db_path, etl_db_path, unit="adet")

    assert months_ton == ["2026-06"]
    assert months_adet == ["2026-06"]
    assert metric_adet["Toplam_Talep"]["2026-06"] == pytest.approx(90.0, abs=1e-9)
    assert metric_ton["Toplam_Talep"]["2026-06"] == pytest.approx(0.09, abs=1e-9)


def test_uss_stock_served_uses_allocation_rows_when_production_exceeds_served(tmp_path: Path) -> None:
    plan_db_path = tmp_path / "plan.sqlite"
    etl_db_path = tmp_path / "etl.sqlite"
    production_table = "Full_ORTools_Plan_Uretim_Isleri"

    create_plan_table(plan_db_path, production_table)

    with sqlite3.connect(plan_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Talep_Stok (
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Donem_Talebi REAL,
                Bu_Donemde_Uretilen REAL,
                Karsilanan_Talep_Miktari REAL,
                Kalan_Acik_Talep REAL,
                Donem_Sonu_Stok REAL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Is_Talep_Esleme (
                Is_ID INTEGER,
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Atanan_Miktar REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Talep_Stok (
                Malzeme, Talep_Donemi, Donem_Talebi, Bu_Donemde_Uretilen, Karsilanan_Talep_Miktari, Kalan_Acik_Talep, Donem_Sonu_Stok
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("12017", "2026-09", 100.0, 200.0, 80.0, 20.0, 150.0),
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Is_Talep_Esleme (
                Is_ID, Malzeme, Talep_Donemi, Atanan_Miktar
            ) VALUES (?, ?, ?, ?)
            """,
            (None, "12017", "2026-09", 25.0),
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Is_Talep_Esleme (
                Is_ID, Malzeme, Talep_Donemi, Atanan_Miktar
            ) VALUES (?, ?, ?, ?)
            """,
            (1, "12017", "2026-09", 55.0),
        )
        conn.execute(
            f"""
            INSERT INTO "{production_table}" (
                Is_ID, Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi,
                Uretim_Gun_Sayisi, Ilk_Gun_Uretim_Miktari, Diger_Gunler_Gunluk_Uretim_Miktari,
                Toplam_Uretim_Miktari, Toplam_Firin_Cekisi
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (1, "12017", "5001", "10", "11", "2026-09-01", "2026-09-02", 2, 100.0, 100.0, 200.0, 0.0),
        )
        conn.commit()

    with sqlite3.connect(etl_db_path) as conn:
        conn.execute(
            """
            CREATE TABLE talepler_x (
                Malzeme TEXT,
                Gramaj REAL,
                Renk TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO talepler_x (Malzeme, Gramaj, Renk) VALUES (?, ?, ?)",
            ("12017", 1000.0, "RENKSIZ"),
        )
        conn.commit()

    months_ton, metric_ton = collect_uss_month_metrics(plan_db_path, etl_db_path, unit="ton")
    months_adet, metric_adet = collect_uss_month_metrics(plan_db_path, etl_db_path, unit="adet")

    assert months_ton == ["2026-09"]
    assert months_adet == ["2026-09"]
    assert metric_adet["Uretilen"]["2026-09"] == pytest.approx(55.0, abs=1e-9)
    assert metric_adet["Stoktan_Karsilanan"]["2026-09"] == pytest.approx(25.0, abs=1e-9)
    assert metric_ton["Uretilen"]["2026-09"] == pytest.approx(0.055, abs=1e-9)
    assert metric_ton["Stoktan_Karsilanan"]["2026-09"] == pytest.approx(0.025, abs=1e-9)
