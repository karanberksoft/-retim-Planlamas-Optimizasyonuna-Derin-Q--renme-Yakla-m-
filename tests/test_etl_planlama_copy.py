from __future__ import annotations

import random
import runpy
import sqlite3
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).resolve().parents[1] / "etl.py"
MODULE = runpy.run_path(str(MODULE_PATH))
PLANLAMA_TABLOLARI = MODULE["PLANLAMA_TABLOLARI"]
PLANLAMA_OPSIYONEL_TABLOLARI = MODULE["PLANLAMA_OPSIYONEL_TABLOLARI"]
planlama_sqlite_olustur = MODULE["planlama_sqlite_olustur"]
pd_talepler_olustur = MODULE["pd_talepler_olustur"]
kalip_bilgisi_kontrol_et = MODULE["kalip_bilgisi_kontrol_et"]
gramaj_kolonu_ekle = MODULE["gramaj_kolonu_ekle"]
rotasi_eksik_malzemeleri_tespit_et = MODULE["rotasi_eksik_malzemeleri_tespit_et"]
sifir_talepleri_sil = MODULE["sifir_talepleri_sil"]
talepler_x_ham_snapshot_olustur = MODULE["talepler_x_ham_snapshot_olustur"]
talepler_x_ham_talebi_stoklu_hatali_malzemeler_icin_geri_yukle = MODULE[
    "talepler_x_ham_talebi_stoklu_hatali_malzemeler_icin_geri_yukle"
]
hatalar_x_stok_tam_karsilayanlari_temizle = MODULE[
    "hatalar_x_stok_tam_karsilayanlari_temizle"
]
hatalar_x_sifir_talep_silinenleri_temizle = MODULE[
    "hatalar_x_sifir_talep_silinenleri_temizle"
]
talepler_x_silinme_logu_olustur = MODULE["talepler_x_silinme_logu_olustur"]
HAM_TALEP_SNAPSHOT_TABLOSU = MODULE["HAM_TALEP_SNAPSHOT_TABLOSU"]
HEDEF_TABLO = MODULE["HEDEF_TABLO"]
PD_TALEPLER_TABLOSU = MODULE["PD_TALEPLER_TABLOSU"]
normalize_lookup_token = MODULE["normalize_lookup_token"]


def create_log_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE loglar_x (
            Id INTEGER PRIMARY KEY AUTOINCREMENT,
            Zaman TEXT,
            Islem TEXT,
            Aciklama TEXT,
            Kayit_Sayisi INTEGER
        )
        """
    )


def create_simple_table(conn: sqlite3.Connection, table_name: str, marker: str) -> None:
    conn.execute(f'CREATE TABLE "{table_name}" (id INTEGER, marker TEXT)')
    conn.execute(f'INSERT INTO "{table_name}" (id, marker) VALUES (?, ?)', (1, marker))


def test_planlama_sqlite_copies_optional_limit_table_when_present(tmp_path: Path) -> None:
    optional_table = PLANLAMA_OPSIYONEL_TABLOLARI[0]
    output_db = tmp_path / "planlama.sqlite"
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        for idx, table_name in enumerate(PLANLAMA_TABLOLARI, start=1):
            create_simple_table(conn, table_name, f"required-{idx}")
        create_simple_table(conn, optional_table, "optional")

        _deleted_files, copied_counts = planlama_sqlite_olustur(conn, output_db)

    assert optional_table in copied_counts
    assert copied_counts[optional_table] == 1
    with sqlite3.connect(output_db) as out_conn:
        exists = out_conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (optional_table,),
        ).fetchone()
        assert exists is not None


def test_planlama_sqlite_skips_optional_limit_table_when_missing(tmp_path: Path) -> None:
    optional_table = PLANLAMA_OPSIYONEL_TABLOLARI[0]
    output_db = tmp_path / "planlama.sqlite"
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        for idx, table_name in enumerate(PLANLAMA_TABLOLARI, start=1):
            create_simple_table(conn, table_name, f"required-{idx}")

        _deleted_files, copied_counts = planlama_sqlite_olustur(conn, output_db)

    assert optional_table not in copied_counts
    with sqlite3.connect(output_db) as out_conn:
        exists = out_conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (optional_table,),
        ).fetchone()
        assert exists is None


def test_pd_talepler_uses_dynamic_date_columns_and_copies_values() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "31.01.2027" REAL,
                "28.02.2027" REAL,
                "Toplam_Talep" REAL,
                "Başlangıç Stoku" REAL,
                "FH" TEXT
            )
            """
        )
        conn.execute(
            f'INSERT INTO "{HEDEF_TABLO}" '
            '("Malzeme", "31.01.2027", "28.02.2027", "Toplam_Talep", "Başlangıç Stoku", "FH") '
            'VALUES (?, ?, ?, ?, ?, ?)',
            ("100", 10.0, 20.0, 30.0, 5.0, "10-20"),
        )
        conn.commit()

        pd_talepler_olustur(conn)

        cols = [
            row[1]
            for row in conn.execute(
                f'PRAGMA table_info("{PD_TALEPLER_TABLOSU}")'
            ).fetchall()
        ]
        assert "31.01.2027" in cols
        assert "28.02.2027" in cols
        assert '"31.03.2026"' not in cols

        row = conn.execute(
            f'SELECT "Malzeme", "31.01.2027", "28.02.2027", "Toplam_Talep", "FH" FROM "{PD_TALEPLER_TABLOSU}"'
        ).fetchone()
        assert row == ("100", 10.0, 20.0, 30.0, "10-20")


def test_pd_talepler_raises_when_no_date_columns() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "Toplam_Talep" REAL,
                "Başlangıç Stoku" REAL,
                "FH" TEXT
            )
            """
        )
        conn.execute(
            f'INSERT INTO "{HEDEF_TABLO}" ("Malzeme", "Toplam_Talep", "Başlangıç Stoku", "FH") '
            "VALUES (?, ?, ?, ?)",
            ("100", 30.0, 5.0, "10-20"),
        )
        conn.commit()

        with pytest.raises(ValueError, match="DD.MM.YYYY"):
            pd_talepler_olustur(conn)


@pytest.mark.parametrize(
    ("missing_column", "expected_label"),
    [
        ("Malzeme", "Malzeme"),
        ("Toplam_Talep", "Toplam_Talep"),
        ("Başlangıç Stoku", "Baslangic Stoku"),
        ("FH", "FH"),
    ],
)
def test_pd_talepler_raises_when_required_column_is_missing(
    missing_column: str,
    expected_label: str,
) -> None:
    column_defs = {
        "Malzeme": '"Malzeme" TEXT',
        "31.01.2027": '"31.01.2027" REAL',
        "Toplam_Talep": '"Toplam_Talep" REAL',
        "Başlangıç Stoku": '"Başlangıç Stoku" REAL',
        "FH": '"FH" TEXT',
    }
    insert_values = {
        "Malzeme": "100",
        "31.01.2027": 10.0,
        "Toplam_Talep": 10.0,
        "Başlangıç Stoku": 5.0,
        "FH": "10-20",
    }

    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        selected_columns = [name for name in column_defs if name != missing_column]
        create_columns_sql = ", ".join(column_defs[name] for name in selected_columns)
        insert_columns_sql = ", ".join(f'"{name}"' for name in selected_columns)
        value_placeholders = ", ".join("?" for _ in selected_columns)
        conn.execute(
            f'CREATE TABLE "{HEDEF_TABLO}" ({create_columns_sql})'
        )
        conn.execute(
            f'INSERT INTO "{HEDEF_TABLO}" ({insert_columns_sql}) VALUES ({value_placeholders})',
            tuple(insert_values[name] for name in selected_columns),
        )
        conn.commit()

        with pytest.raises(ValueError, match=expected_label):
            pd_talepler_olustur(conn)


def test_pd_talepler_orders_date_columns_chronologically() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "31.12.2026" REAL,
                "31.01.2026" REAL,
                "28.02.2026" REAL,
                "Toplam_Talep" REAL,
                "Başlangıç Stoku" REAL,
                "FH" TEXT
            )
            """
        )
        conn.execute(
            f'INSERT INTO "{HEDEF_TABLO}" '
            '("Malzeme", "31.12.2026", "31.01.2026", "28.02.2026", "Toplam_Talep", "Başlangıç Stoku", "FH") '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            ("100", 30.0, 10.0, 20.0, 60.0, 5.0, "10-20"),
        )
        conn.commit()

        pd_talepler_olustur(conn)

        columns = [
            row[1]
            for row in conn.execute(f'PRAGMA table_info("{PD_TALEPLER_TABLOSU}")').fetchall()
        ]
        assert columns == [
            "Malzeme",
            "31.01.2026",
            "28.02.2026",
            "31.12.2026",
            "Toplam_Talep",
            "Başlangıç Stoku",
            "FH",
        ]


def test_pd_talepler_stock_column_resolution_fuzz_variants() -> None:
    def quote_identifier(name: str) -> str:
        return '"' + name.replace('"', '""') + '"'

    rng = random.Random(20260322)
    head_choices = ("Baslangic", "BASLANGIC", "baslangic", "Batlangic", "BATLANGIC", "Ba", "ba")
    sep_choices = (" ", "  ", "_", "__", "-", " - ", "_ _")
    tail_choices = ("Stok", "Stoku", "STOK", "STOKU", "stok", "stoku")
    prefix_choices = ("", " ", "_", "  ")
    suffix_choices = ("", " ", "  ", "_")

    stock_variants: set[str] = set()
    while len(stock_variants) < 40:
        variant = (
            f"{rng.choice(prefix_choices)}"
            f"{rng.choice(head_choices)}"
            f"{rng.choice(sep_choices)}"
            f"{rng.choice(tail_choices)}"
            f"{rng.choice(suffix_choices)}"
        )
        token = normalize_lookup_token(variant)
        if "stok" not in token:
            continue
        if "baslang" in token or "batlang" in token:
            stock_variants.add(variant)
            continue
        if token.startswith("ba") and token.endswith(("stok", "stoku")):
            stock_variants.add(variant)

    for stock_column in stock_variants:
        quoted_stock_column = quote_identifier(stock_column)
        with sqlite3.connect(":memory:") as conn:
            create_log_table(conn)
            conn.execute(
                f"""
                CREATE TABLE "{HEDEF_TABLO}" (
                    "Malzeme" TEXT,
                    "31.01.2027" REAL,
                    "Toplam_Talep" REAL,
                    {quoted_stock_column} REAL,
                    "FH" TEXT
                )
                """
            )
            conn.execute(
                f'INSERT INTO "{HEDEF_TABLO}" '
                f'("Malzeme", "31.01.2027", "Toplam_Talep", {quoted_stock_column}, "FH") '
                "VALUES (?, ?, ?, ?, ?)",
                ("100", 10.0, 10.0, 5.0, "10-20"),
            )
            conn.commit()

            pd_talepler_olustur(conn)

            cols = [
                row[1]
                for row in conn.execute(
                    f'PRAGMA table_info("{PD_TALEPLER_TABLOSU}")'
                ).fetchall()
            ]
            assert stock_column in cols
            copied_value = conn.execute(
                f'SELECT {quoted_stock_column} FROM "{PD_TALEPLER_TABLOSU}"'
            ).fetchone()
            assert copied_value == (5.0,)


def test_sifir_talepleri_sil_keeps_rows_with_positive_snapshot_demand() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        talepler_x_silinme_logu_olustur(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "31.01.2027" REAL,
                "Toplam_Talep" REAL,
                "BaÅŸlangÄ±Ã§ Stoku" REAL
            )
            """
        )
        conn.executemany(
            f'INSERT INTO "{HEDEF_TABLO}" ("Malzeme", "31.01.2027", "Toplam_Talep", "BaÅŸlangÄ±Ã§ Stoku") VALUES (?, ?, ?, ?)',
            [
                ("100", 0.0, 0.0, 0.0),
                ("200", 0.0, 0.0, 0.0),
            ],
        )
        conn.execute(
            f"""
            CREATE TABLE "{HAM_TALEP_SNAPSHOT_TABLOSU}" (
                "Malzeme" TEXT,
                "31.01.2027" REAL,
                "Toplam_Talep" REAL,
                "BaÅŸlangÄ±Ã§ Stoku" REAL
            )
            """
        )
        conn.executemany(
            f'INSERT INTO "{HAM_TALEP_SNAPSHOT_TABLOSU}" ("Malzeme", "31.01.2027", "Toplam_Talep", "BaÅŸlangÄ±Ã§ Stoku") VALUES (?, ?, ?, ?)',
            [
                ("100", 100.0, 100.0, 50.0),
                ("200", 0.0, 0.0, 0.0),
            ],
        )
        conn.commit()

        silinen = sifir_talepleri_sil(conn)
        kalanlar = [
            row[0]
            for row in conn.execute(
                f'SELECT "Malzeme" FROM "{HEDEF_TABLO}" ORDER BY "Malzeme"'
            ).fetchall()
        ]
        assert silinen == 1
        assert kalanlar == ["100"]


def test_kalip_bilgisi_kontrol_et_keeps_stocked_missing_molds() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        talepler_x_silinme_logu_olustur(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "Kalıp Numarası" TEXT,
                "Renk Tanımı" TEXT,
                "BaÅŸlangÄ±Ã§ Stoku" REAL,
                "Toplam_Talep" REAL
            )
            """
        )
        conn.executemany(
            f'INSERT INTO "{HEDEF_TABLO}" ("Malzeme", "Kalıp Numarası", "Renk Tanımı", "BaÅŸlangÄ±Ã§ Stoku", "Toplam_Talep") VALUES (?, ?, ?, ?, ?)',
            [
                ("100", "9001", "RENK", 25.0, 100.0),
                ("200", "9002", "RENK", 0.0, 80.0),
            ],
        )
        conn.execute(
            """
            CREATE TABLE "Kalıp_Bilgisi" (
                "Kalıp Kodu" TEXT
            )
            """
        )
        conn.execute('INSERT INTO "Kalıp_Bilgisi" ("Kalıp Kodu") VALUES (?)', ("1111",))
        conn.commit()

        _toplam, _eslesen, _eksik_kalip, eksik_kayit = kalip_bilgisi_kontrol_et(conn)

        assert eksik_kayit == 2
        kalanlar = [
            row[0]
            for row in conn.execute(
                f'SELECT "Malzeme" FROM "{HEDEF_TABLO}" ORDER BY "Malzeme"'
            ).fetchall()
        ]
        assert kalanlar == ["100"]
        eksik_tablo = conn.execute(
            'SELECT COUNT(*) FROM "Kalıp_Bilgisi_Eksik_X"'
        ).fetchone()[0]
        assert eksik_tablo == 2


def test_gramaj_kolonu_ekle_keeps_stocked_missing_gramaj() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        talepler_x_silinme_logu_olustur(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "Kalıp Numarası" TEXT,
                "Renk Tanımı" TEXT,
                "BaÅŸlangÄ±Ã§ Stoku" REAL,
                "Toplam_Talep" REAL
            )
            """
        )
        conn.executemany(
            f'INSERT INTO "{HEDEF_TABLO}" ("Malzeme", "Kalıp Numarası", "Renk Tanımı", "BaÅŸlangÄ±Ã§ Stoku", "Toplam_Talep") VALUES (?, ?, ?, ?, ?)',
            [
                ("100", "9001", "RENK", 10.0, 100.0),
                ("200", "9002", "RENK", 0.0, 90.0),
            ],
        )
        conn.execute(
            """
            CREATE TABLE "Parametre" (
                "Kalıp" TEXT,
                "Fiili Gramaj" REAL
            )
            """
        )
        conn.execute(
            'INSERT INTO "Parametre" ("Kalıp", "Fiili Gramaj") VALUES (?, ?)',
            ("9999", 1.25),
        )
        conn.commit()

        _doldurulan, eksik = gramaj_kolonu_ekle(conn)
        assert eksik == 2

        kalanlar = [
            row[0]
            for row in conn.execute(
                f'SELECT "Malzeme" FROM "{HEDEF_TABLO}" ORDER BY "Malzeme"'
            ).fetchall()
        ]
        assert kalanlar == ["100"]
        eksik_tablo = conn.execute(
            'SELECT COUNT(*) FROM "Parametre_Bilgisi_Eksik_X"'
        ).fetchone()[0]
        assert eksik_tablo == 2


def test_rotasi_eksik_keeps_snapshot_stocked_materials() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        talepler_x_silinme_logu_olustur(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "Kalıp Numarası" TEXT,
                "Renk" TEXT,
                "BaÅŸlangÄ±Ã§ Stoku" REAL,
                "Toplam_Talep" REAL
            )
            """
        )
        conn.executemany(
            f'INSERT INTO "{HEDEF_TABLO}" ("Malzeme", "Kalıp Numarası", "Renk", "BaÅŸlangÄ±Ã§ Stoku", "Toplam_Talep") VALUES (?, ?, ?, ?, ?)',
            [
                ("100", "9001", "RENK", 0.0, 0.0),
                ("200", "9002", "RENK", 0.0, 0.0),
            ],
        )
        conn.execute(
            """
            CREATE TABLE "Hatalar_X" (
                Hata_Tipi TEXT,
                Hata_Aciklamasi TEXT,
                Excel_Duzeltme TEXT,
                Malzeme TEXT,
                Kalıp TEXT,
                Detay TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE "Malzeme_Fabrika_Firin_Hat_Tarih_Uyumu" (
                Malzeme TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE "Ayarlar_X" (
                Kalıp TEXT,
                Fabrika TEXT,
                Firin TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE "Renk_Plani_X" (
                Renk TEXT,
                Fabrika TEXT,
                Firin TEXT
            )
            """
        )
        conn.execute(
            f"""
            CREATE TABLE "{HAM_TALEP_SNAPSHOT_TABLOSU}" (
                "Malzeme" TEXT,
                "BaÅŸlangÄ±Ã§ Stoku" REAL,
                "Toplam_Talep" REAL
            )
            """
        )
        conn.executemany(
            f'INSERT INTO "{HAM_TALEP_SNAPSHOT_TABLOSU}" ("Malzeme", "BaÅŸlangÄ±Ã§ Stoku", "Toplam_Talep") VALUES (?, ?, ?)',
            [
                ("100", 50.0, 100.0),
                ("200", 0.0, 100.0),
            ],
        )
        conn.commit()

        silinen = rotasi_eksik_malzemeleri_tespit_et(conn)
        assert silinen == 1

        kalanlar = [
            row[0]
            for row in conn.execute(
                f'SELECT "Malzeme" FROM "{HEDEF_TABLO}" ORDER BY "Malzeme"'
            ).fetchall()
        ]
        assert kalanlar == ["100"]
        hata_sayisi = conn.execute('SELECT COUNT(*) FROM "Hatalar_X"').fetchone()[0]
        assert hata_sayisi == 2


def test_restore_ham_snapshot_for_stocked_errors_reflects_into_pd_talepler() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "31.01.2027" REAL,
                "Toplam_Talep" REAL,
                "BaÅŸlangÄ±Ã§ Stoku" REAL,
                "FH" TEXT
            )
            """
        )
        conn.execute(
            f'INSERT INTO "{HEDEF_TABLO}" ("Malzeme", "31.01.2027", "Toplam_Talep", "BaÅŸlangÄ±Ã§ Stoku", "FH") VALUES (?, ?, ?, ?, ?)',
            ("300", 0.0, 0.0, 0.0, "10-20"),
        )
        conn.execute(
            """
            CREATE TABLE "Hatalar_X" (
                Hata_Tipi TEXT,
                Hata_Aciklamasi TEXT,
                Excel_Duzeltme TEXT,
                Malzeme TEXT,
                Kalıp TEXT,
                Detay TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO "Hatalar_X" (
                Hata_Tipi, Hata_Aciklamasi, Excel_Duzeltme, Malzeme, Kalıp, Detay
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("Kalip_Bilgisi_Eksik", "", "", "300", "0", ""),
        )
        conn.execute(
            f"""
            CREATE TABLE "{HAM_TALEP_SNAPSHOT_TABLOSU}" (
                "Malzeme" TEXT,
                "31.01.2027" REAL,
                "Toplam_Talep" REAL,
                "BaÅŸlangÄ±Ã§ Stoku" REAL
            )
            """
        )
        conn.execute(
            f'INSERT INTO "{HAM_TALEP_SNAPSHOT_TABLOSU}" ("Malzeme", "31.01.2027", "Toplam_Talep", "BaÅŸlangÄ±Ã§ Stoku") VALUES (?, ?, ?, ?)',
            ("300", 120.0, 120.0, 50.0),
        )
        conn.commit()

        guncellenen = talepler_x_ham_talebi_stoklu_hatali_malzemeler_icin_geri_yukle(conn)
        assert guncellenen == 1

        pd_talepler_olustur(conn)
        row = conn.execute(
            f'SELECT "31.01.2027", "Toplam_Talep", "BaÅŸlangÄ±Ã§ Stoku" FROM "{PD_TALEPLER_TABLOSU}" WHERE "Malzeme" = ?',
            ("300",),
        ).fetchone()
        assert row == (120.0, 120.0, 50.0)


def test_hatalar_x_removes_materials_when_stock_fully_covers_total_demand() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        conn.execute(
            """
            CREATE TABLE "Hatalar_X" (
                Hata_Tipi TEXT,
                Hata_Aciklamasi TEXT,
                Excel_Duzeltme TEXT,
                Malzeme TEXT,
                Kalýp TEXT,
                Detay TEXT
            )
            """
        )
        conn.executemany(
            """
            INSERT INTO "Hatalar_X" (
                Hata_Tipi, Hata_Aciklamasi, Excel_Duzeltme, Malzeme, Kalýp, Detay
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("Kalip_Bilgisi_Eksik", "", "", "FULL", "0", ""),
                ("Rota_Eksik", "", "", "FULL", "0", ""),
                ("Parametre_Bilgisi_Eksik", "", "", "PART", "0", ""),
                ("Hatali_Kol_Sayisi", "", "", None, "9001", ""),
            ],
        )
        conn.execute(
            f"""
            CREATE TABLE "{HAM_TALEP_SNAPSHOT_TABLOSU}" (
                "Malzeme" TEXT,
                "Toplam_Talep" REAL,
                "Baslangic Stoku" REAL
            )
            """
        )
        conn.executemany(
            f'INSERT INTO "{HAM_TALEP_SNAPSHOT_TABLOSU}" ("Malzeme", "Toplam_Talep", "Baslangic Stoku") VALUES (?, ?, ?)',
            [
                ("FULL", 100.0, 120.0),
                ("PART", 100.0, 60.0),
            ],
        )
        conn.commit()

        temizlenen = hatalar_x_stok_tam_karsilayanlari_temizle(conn)
        assert temizlenen == 2

        kalanlar = conn.execute(
            """
            SELECT Hata_Tipi, Malzeme
            FROM "Hatalar_X"
            ORDER BY Hata_Tipi, COALESCE(Malzeme, '')
            """
        ).fetchall()
        assert kalanlar == [
            ("Hatali_Kol_Sayisi", None),
            ("Parametre_Bilgisi_Eksik", "PART"),
        ]


def test_hatalar_x_excludes_materials_deleted_by_sifir_talep_sil() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        talepler_x_silinme_logu_olustur(conn)
        conn.execute(
            """
            CREATE TABLE "Hatalar_X" (
                Hata_Tipi TEXT,
                Hata_Aciklamasi TEXT,
                Excel_Duzeltme TEXT,
                Malzeme TEXT,
                Kalip TEXT,
                Detay TEXT
            )
            """
        )
        conn.executemany(
            """
            INSERT INTO "Hatalar_X" (
                Hata_Tipi, Hata_Aciklamasi, Excel_Duzeltme, Malzeme, Kalip, Detay
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("Kalip_Bilgisi_Eksik", "", "", "100", "1", ""),
                ("Rota_Eksik", "", "", "100", "1", ""),
                ("Parametre_Bilgisi_Eksik", "", "", "200", "2", ""),
                ("Hatali_Kol_Sayisi", "", "", None, "9001", ""),
            ],
        )
        conn.executemany(
            'INSERT INTO "talepler_x_silinme_log" ("Log_Zamani", "Silme_Adimi", "Silme_Nedeni", "Malzeme", "Silinen_Kayit_Sayisi") VALUES (?, ?, ?, ?, ?)',
            [
                ("2026-03-23 10:00:00", "SIFIR_TALEP_SIL", "test", "100", 1),
                ("2026-03-23 10:00:01", "KALIP_BILGISI_SIL", "test", "200", 1),
            ],
        )
        conn.commit()

        temizlenen = hatalar_x_sifir_talep_silinenleri_temizle(conn)
        assert temizlenen == 2

        kalanlar = conn.execute(
            """
            SELECT Hata_Tipi, Malzeme
            FROM "Hatalar_X"
            ORDER BY Hata_Tipi, COALESCE(Malzeme, '')
            """
        ).fetchall()
        assert kalanlar == [
            ("Hatali_Kol_Sayisi", None),
            ("Parametre_Bilgisi_Eksik", "200"),
        ]


def test_ham_snapshot_builder_creates_snapshot_table_with_rows() -> None:
    with sqlite3.connect(":memory:") as conn:
        create_log_table(conn)
        conn.execute(
            f"""
            CREATE TABLE "{HEDEF_TABLO}" (
                "Malzeme" TEXT,
                "31.01.2027" REAL,
                "Toplam_Talep" REAL,
                "BaÅŸlangÄ±Ã§ Stoku" REAL,
                "FH" TEXT
            )
            """
        )
        conn.execute(
            f'INSERT INTO "{HEDEF_TABLO}" ("Malzeme", "31.01.2027", "Toplam_Talep", "BaÅŸlangÄ±Ã§ Stoku", "FH") VALUES (?, ?, ?, ?, ?)',
            ("400", 10.0, 10.0, 2.0, "10-20"),
        )
        conn.commit()

        kayit_sayisi = talepler_x_ham_snapshot_olustur(conn)
        assert kayit_sayisi == 1
        row = conn.execute(
            f'SELECT "Malzeme", "31.01.2027", "Toplam_Talep", "BaÅŸlangÄ±Ã§ Stoku" FROM "{HAM_TALEP_SNAPSHOT_TABLOSU}"'
        ).fetchone()
        assert row == ("400", 10.0, 10.0, 2.0)
