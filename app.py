from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import quote
from io import BytesIO
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook
from werkzeug.utils import secure_filename


ALLOWED_EXTENSIONS = {".xlsx", ".xlsm", ".xls"}
MAX_LOG_LINES = 500
LOG_TAIL_DEFAULT = 200
STAGED_EXCEL_NAME = "active_data.xlsx"
ETL_SQLITE_NAME = "etl.sqlite"
TABLE_PREVIEW_DEFAULT = 20
TABLE_PREVIEW_MAX = 200
PLANNER_SQLITE_NAME = "planlama.sqlite"
MONTHLY_REPORT_XLSX_NAME = "aylik_uretim_fabrika_firin_hat.xlsx"
PLANNER_OUTPUT_PREFIX = "Full_ORTools_Plan"
MASTERDATA_ERRORS_SUFFIX = "Anaveri_Hatalari"
MASTERDATA_ERRORS_ETL_TABLE = "Hatalar_X"
MASTERDATA_ERRORS_COLUMNS = ("Hata_Tipi", "Malzeme", "Kalıp", "Detay")
JOB_PROGRESS_PREFIX = "JOB_PROGRESS::"
JOB_TYPES_WITH_PROGRESS_SIGNALS = {"veri_hazirlama", "optimizasyon", "dqn_egitim"}
VALID_REPORT_UNITS = {"ton", "adet"}
MIN_RUN_DAYS_DEFAULT = 3
MIN_RUN_DAYS_MIN = 1
MIN_RUN_DAYS_MAX = 30
DQN_TRAIN_EPISODES_DEFAULT = 100
DQN_TRAIN_EPISODES_MIN = 1
DQN_TRAIN_EPISODES_MAX = 5000
DQN_TRAIN_BATCH_SIZE_DEFAULT = 32
DQN_TRAIN_BATCH_SIZE_MIN = 1
DQN_TRAIN_BATCH_SIZE_MAX = 512
DQN_TRAIN_BUFFER_SIZE_DEFAULT = 4096
DQN_TRAIN_BUFFER_SIZE_MIN = 128
DQN_TRAIN_BUFFER_SIZE_MAX = 100000
DQN_MODEL_PATH = "models/dqn_policy.pt"

ETL_TABLE_CATALOG: tuple[dict[str, str], ...] = (
    {
        "table": "talepler_x_adim_ozet",
        "title": "Veri Hazirlama Adim Ozeti",
        "description": "Her adimda kayit sayisindaki artis ve azalis ozeti.",
    },
    {
        "table": "Hatalar_X",
        "title": "Kalite ve Hata Kayitlari",
        "description": "Veri hazirlama sirasinda tespit edilen tum hata tipleri ve detaylari.",
    },
    {
        "table": "loglar_x",
        "title": "Islem Gecmisi",
        "description": "Adim adim veri hazirlama operasyon kayitlari ve etki bilgisi.",
    },
    {
        "table": "talepler_x_silinme_log",
        "title": "Silinen Kayitlar Denetimi",
        "description": "Elenen kayitlarin neden silindigini izleme listesi.",
    },
    {
        "table": "talepler_x_toplulastirma_log",
        "title": "Toplulastirma Etkisi",
        "description": "Birlesen kayitlarin once-sonra etkisini gosterir.",
    },
    {
        "table": "PD_Talepler",
        "title": "Planlamaya Hazir Talepler",
        "description": "Optimizasyon icin kullanilan nihai talep dataseti.",
    },
    {
        "table": "Malzeme_Fabrika_Firin_Hat_Tarih_Uyumu",
        "title": "Uretim Rota Uyumu",
        "description": "Malzeme ve hat uyumunun tarih bazli eslesme tablosu.",
    },
    {
        "table": "Kapasiteler_x",
        "title": "Hat Kapasiteleri",
        "description": "Hat, firin ve urun bazinda kullanilabilir kapasite degerleri.",
    },
    {
        "table": "Aylik_Teorik_Kapasite_X",
        "title": "Aylik Teorik Kapasite",
        "description": "Aylik teorik kapasite gorunumu ve planlama referansi.",
    },
    {
        "table": "Hattaki_Aylik_Max_Malzeme_Sayis",
        "title": "Hattaki Aylik Max Malzeme Sayisi",
        "description": "Hat bazinda bir ay icinde izin verilen maksimum urun degisim sayisi limiti.",
    },
)
PLANNER_TABLE_CATALOG: tuple[dict[str, str], ...] = (
    {
        "suffix": "KPI_Ozet",
        "title": "Plan Performans Ozeti",
        "description": "Talep karsilama, acik talep ve is sayisi gibi ana KPI gostergeleri.",
    },
    {
        "suffix": "Istisnalar",
        "title": "Istisna ve Uyari Kayitlari",
        "description": "Planlama sirasinda kalan acik talepler ve kritik durum detaylari.",
    },
    {
        "suffix": "Talep_Stok",
        "title": "Talep ve Stok Dengesi",
        "description": "Donem bazinda talep, uretilen miktar ve kalan acik talep gorunumu.",
    },
    {
        "suffix": "Darbogaz_Analizi",
        "title": "Darbogaz Analizi",
        "description": "Kapasite yetersizligi ve rota kisitlarina dair analitik tablo.",
    },
    {
        "suffix": "Uretim_Isleri",
        "title": "Uretim Isleri",
        "description": "Planlanan islerin hat, firin ve tarih bazli ana listesi.",
    },
    {
        "suffix": "Hat_Ay_KPI",
        "title": "Hat ve Ay KPI",
        "description": "Aylik bazda hat kapasite kullanim oranlari ve bos kapasite bilgisi.",
    },
    {
        "suffix": "Paralel_Urun_Ozet_Aralik",
        "title": "Paralel Urun Ozeti",
        "description": "Ayni urunun birden fazla hatta paralel uretildigi tarih araliklari.",
    },
    {
        "suffix": "Is_Talep_Esleme",
        "title": "Is ve Talep Esleme",
        "description": "Her isin hangi talep donemine ne kadar atama yaptigini gosterir.",
    },
    {
        "suffix": MASTERDATA_ERRORS_SUFFIX,
        "title": "Anaveri Hataları",
        "description": "ETL veritabanindaki Hatalar_X kayitlarinin plan ekranindaki gorunumu.",
    },
)
MONTHLY_REPORT_SHEET_CATALOG: tuple[dict[str, str], ...] = (
    {
        "sheet": "Aylik_Uretim",
        "title": "Aylik Uretim",
        "description": "Hesap: Toplam_Uretim_Miktari x Gramaj / 1e6 (ton), Fabrika-Firin-Hat ve ay bazinda toplamlari.",
    },
    {
        "sheet": "Aylik_Uretim_Firin_Cekisi",
        "title": "Aylik Uretim Firin Cekisi",
        "description": "Hesap: Toplam_Firin_Cekisi, Fabrika-Firin-Hat ve ay bazinda toplamlari.",
    },
    {
        "sheet": "Aylik_Uretim_Oran",
        "title": "Aylik Uretim Oran",
        "description": "Hesap: Aylik_Uretim / Aylik_Uretim_Firin_Cekisi.",
    },
    {
        "sheet": "Aylik_Uretim_Degisim_Sayisi",
        "title": "Aylik Uretim Degisim Sayisi",
        "description": "Hesap: Hat bazinda ay icindeki malzeme degisim (gecis) sayisi.",
    },
    {
        "sheet": "Renk_Bazli_Fabrika_Ozet",
        "title": "Renk Bazli Hat -Fabrika Ozet",
        "description": "Renk bazinda uretim, stok ve karsilanan miktar ozetleri.",
    },
    {
        "sheet": "USS",
        "title": "ÜSS",
        "description": "Aylik bazda uretilen, karsilanan, karsilanamayan talepler ve donem sonu stok ozetleri.",
    },
    {
        "sheet": "Yuklenecek Uretim Plani",
        "title": "Yuklenecek Uretim Plani",
        "description": "Sistem yukleme formatina uygun aylik uretim plani satirlari.",
    },
)


class MonthlyReportUnitError(ValueError):
    pass


MONTHLY_REPORT_UNIT_PROFILE_BY_SHEET: dict[str, dict[str, Any]] = {
    "Aylik_Uretim": {
        "default_unit": "ton",
        "supported_units": ("ton", "adet"),
        "sheet_by_unit": {
            "ton": "Aylik_Uretim",
            "adet": "Aylik_Uretim_Adet",
        },
        "locked_note": "",
    },
    "Aylik_Uretim_Firin_Cekisi": {
        "default_unit": "ton",
        "supported_units": ("ton",),
        "sheet_by_unit": {
            "ton": "Aylik_Uretim_Firin_Cekisi",
        },
        "locked_note": "Bu raporda birim donusumu yok.",
    },
    "Aylik_Uretim_Oran": {
        "default_unit": "ton",
        "supported_units": ("ton",),
        "sheet_by_unit": {
            "ton": "Aylik_Uretim_Oran",
        },
        "locked_note": "Bu raporda birim donusumu yok.",
    },
    "Aylik_Uretim_Degisim_Sayisi": {
        "default_unit": "adet",
        "supported_units": ("adet",),
        "sheet_by_unit": {
            "adet": "Aylik_Uretim_Degisim_Sayisi",
        },
        "locked_note": "Bu rapor sayim metrigidir; birim donusumu yok.",
    },
    "Renk_Bazli_Fabrika_Ozet": {
        "default_unit": "ton",
        "supported_units": ("ton", "adet"),
        "sheet_by_unit": {
            "ton": "Renk_Bazli_Fabrika_Ozet",
            "adet": "Renk_Bazli_Fabrika_Ozet_Adet",
        },
        "locked_note": "",
    },
    "USS": {
        "default_unit": "ton",
        "supported_units": ("ton", "adet"),
        "sheet_by_unit": {
            "ton": "USS",
            "adet": "USS_Adet",
        },
        "locked_note": "",
    },
    "Yuklenecek Uretim Plani": {
        "default_unit": "adet",
        "supported_units": ("adet",),
        "sheet_by_unit": {
            "adet": "Yuklenecek Uretim Plani",
        },
        "locked_note": "Bu rapor sabit adet formatindadir.",
    },
}

PLANNER_TABLE_PAGE_SLUG_CATALOG: tuple[dict[str, str], ...] = (
    {
        "slug": "kpi-ozet",
        "suffix": "KPI_Ozet",
        "template": "optimizasyon_tablo_kpi_ozet.html",
    },
    {
        "slug": "istisnalar",
        "suffix": "Istisnalar",
        "template": "optimizasyon_tablo_istisnalar.html",
    },
    {
        "slug": "talep-stok",
        "suffix": "Talep_Stok",
        "template": "optimizasyon_tablo_talep_stok.html",
    },
    {
        "slug": "darbogaz-analizi",
        "suffix": "Darbogaz_Analizi",
        "template": "optimizasyon_tablo_darbogaz_analizi.html",
    },
    {
        "slug": "uretim-isleri",
        "suffix": "Uretim_Isleri",
        "template": "optimizasyon_tablo_uretim_isleri.html",
    },
    {
        "slug": "hat-ay-kpi",
        "suffix": "Hat_Ay_KPI",
        "template": "optimizasyon_tablo_hat_ay_kpi.html",
    },
    {
        "slug": "paralel-urun-ozet-aralik",
        "suffix": "Paralel_Urun_Ozet_Aralik",
        "template": "optimizasyon_tablo_paralel_urun_ozet_aralik.html",
    },
    {
        "slug": "is-talep-esleme",
        "suffix": "Is_Talep_Esleme",
        "template": "optimizasyon_tablo_is_talep_esleme.html",
    },
    {
        "slug": "anaveri-hatalari",
        "suffix": MASTERDATA_ERRORS_SUFFIX,
        "template": "optimizasyon_tablo_anaveri_hatalari.html",
    },
)

REPORT_TABLE_PAGE_SLUG_CATALOG: tuple[dict[str, str], ...] = (
    {
        "slug": "aylik-uretim",
        "sheet": "Aylik_Uretim",
        "template": "optimizasyon_tablo_aylik_uretim.html",
    },
    {
        "slug": "aylik-uretim-firin-cekisi",
        "sheet": "Aylik_Uretim_Firin_Cekisi",
        "template": "optimizasyon_tablo_aylik_uretim_firin_cekisi.html",
    },
    {
        "slug": "aylik-uretim-oran",
        "sheet": "Aylik_Uretim_Oran",
        "template": "optimizasyon_tablo_aylik_uretim_oran.html",
    },
    {
        "slug": "aylik-uretim-degisim-sayisi",
        "sheet": "Aylik_Uretim_Degisim_Sayisi",
        "template": "optimizasyon_tablo_aylik_uretim_degisim_sayisi.html",
    },
    {
        "slug": "renk-bazli-fabrika-ozet",
        "sheet": "Renk_Bazli_Fabrika_Ozet",
        "template": "optimizasyon_tablo_renk_bazli_fabrika_ozet.html",
    },
    {
        "slug": "uss",
        "sheet": "USS",
        "template": "optimizasyon_tablo_uss.html",
    },
    {
        "slug": "yuklenecek-uretim-plani",
        "sheet": "Yuklenecek Uretim Plani",
        "template": "optimizasyon_tablo_yuklenecek_uretim_plani.html",
    },
)


def build_monthly_report_unit_control(sheet_name: str) -> dict[str, Any]:
    profile = MONTHLY_REPORT_UNIT_PROFILE_BY_SHEET.get(sheet_name)
    if profile is None:
        return {
            "options": ["adet", "ton"],
            "default_unit": "ton",
            "supported_units": ["ton"],
            "locked": True,
            "note": "Bu raporda birim secimi desteklenmiyor.",
        }
    supported_units = [str(item) for item in profile.get("supported_units", ("ton",))]
    default_unit = str(profile.get("default_unit", supported_units[0] if supported_units else "ton"))
    return {
        "options": ["adet", "ton"],
        "default_unit": default_unit,
        "supported_units": supported_units,
        "locked": len(supported_units) < 2,
        "note": str(profile.get("locked_note", "")),
    }


def resolve_monthly_report_unit(sheet_name: str, requested_unit: str | None) -> dict[str, Any]:
    profile = MONTHLY_REPORT_UNIT_PROFILE_BY_SHEET.get(sheet_name)
    if profile is None:
        raise ValueError("Unknown monthly report sheet.")

    raw_requested = str(requested_unit or "").strip().lower()
    if not raw_requested:
        raw_requested = str(profile["default_unit"])
    if raw_requested not in VALID_REPORT_UNITS:
        raise MonthlyReportUnitError("Invalid monthly report unit.")

    supported_units = tuple(str(item) for item in profile.get("supported_units", (profile["default_unit"],)))
    default_unit = str(profile["default_unit"])
    effective_unit = raw_requested if raw_requested in supported_units else default_unit
    selector_locked = len(supported_units) < 2
    unit_locked = selector_locked or raw_requested != effective_unit

    locked_note = str(profile.get("locked_note", "")).strip()
    if selector_locked:
        unit_note = locked_note
    elif raw_requested != effective_unit:
        unit_note = "Secilen birim bu raporda desteklenmiyor."
    else:
        unit_note = ""

    sheet_by_unit = profile.get("sheet_by_unit", {})
    source_sheet = str(sheet_by_unit.get(effective_unit, sheet_name))
    return {
        "requested_unit": raw_requested,
        "effective_unit": effective_unit,
        "unit_locked": unit_locked,
        "unit_note": unit_note,
        "source_sheet": source_sheet,
    }


def build_optimizasyon_table_page_catalog() -> tuple[dict[str, Any], ...]:
    planner_meta_by_suffix = {item["suffix"]: item for item in PLANNER_TABLE_CATALOG}
    report_meta_by_sheet = {item["sheet"]: item for item in MONTHLY_REPORT_SHEET_CATALOG}
    pages: list[dict[str, Any]] = []

    for item in PLANNER_TABLE_PAGE_SLUG_CATALOG:
        suffix = item["suffix"]
        meta = planner_meta_by_suffix[suffix]
        pages.append(
            {
                "slug": item["slug"],
                "kind": "planner",
                "key": suffix,
                "title": meta["title"],
                "description": meta["description"],
                "template": item["template"],
                "preview_api": f"/api/optimizasyon/tablo/{quote(suffix, safe='')}",
                "export_api": f"/api/optimizasyon/excel/{quote(suffix, safe='')}",
                "catalog_api": "/api/optimizasyon/tablolar",
                "catalog_exists_key": "db_exists",
                "catalog_items_key": "tables",
                "catalog_item_key": "suffix",
            }
        )

    for item in REPORT_TABLE_PAGE_SLUG_CATALOG:
        sheet_name = item["sheet"]
        meta = report_meta_by_sheet[sheet_name]
        pages.append(
            {
                "slug": item["slug"],
                "kind": "report",
                "key": sheet_name,
                "title": meta["title"],
                "description": meta["description"],
                "template": item["template"],
                "preview_api": f"/api/optimizasyon/rapor/{quote(sheet_name, safe='')}",
                "export_api": f"/api/optimizasyon/rapor-excel/{quote(sheet_name, safe='')}",
                "catalog_api": "/api/optimizasyon/raporlar",
                "catalog_exists_key": "file_exists",
                "catalog_items_key": "sheets",
                "catalog_item_key": "sheet",
                "unit_control": build_monthly_report_unit_control(sheet_name),
            }
        )

    return tuple(pages)


OPTIMIZASYON_TABLE_PAGE_CATALOG: tuple[dict[str, Any], ...] = build_optimizasyon_table_page_catalog()
OPTIMIZASYON_TABLE_PAGE_BY_SLUG: dict[str, dict[str, Any]] = {
    item["slug"]: item for item in OPTIMIZASYON_TABLE_PAGE_CATALOG
}
OPTIMIZASYON_TABLE_PAGE_PLANNER: tuple[dict[str, Any], ...] = tuple(
    item for item in OPTIMIZASYON_TABLE_PAGE_CATALOG if item["kind"] == "planner"
)
OPTIMIZASYON_TABLE_PAGE_REPORT: tuple[dict[str, Any], ...] = tuple(
    item for item in OPTIMIZASYON_TABLE_PAGE_CATALOG if item["kind"] == "report"
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def has_allowed_extension(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def replace_file_atomically(source_path: Path, target_path: Path, retries: int = 6, delay_sec: float = 0.25) -> None:
    last_error: PermissionError | None = None
    for _ in range(retries):
        try:
            os.replace(source_path, target_path)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(delay_sec)
    if last_error is not None:
        raise last_error


def staged_excel_path(workspace_dir: Path) -> Path:
    return workspace_dir / ".uploads" / STAGED_EXCEL_NAME


def etl_sqlite_path(workspace_dir: Path) -> Path:
    return workspace_dir / ETL_SQLITE_NAME


def planner_sqlite_path(workspace_dir: Path) -> Path:
    return workspace_dir / PLANNER_SQLITE_NAME


def monthly_report_xlsx_path(workspace_dir: Path) -> Path:
    return workspace_dir / MONTHLY_REPORT_XLSX_NAME


def run_monthly_report_generation(workspace_dir: Path) -> None:
    plan_db_path = planner_sqlite_path(workspace_dir)
    etl_db_path = etl_sqlite_path(workspace_dir)
    if not plan_db_path.exists():
        raise FileNotFoundError("planlama.sqlite not found.")
    if not etl_db_path.exists():
        raise FileNotFoundError("etl.sqlite not found.")

    command = [
        sys.executable,
        str(workspace_dir / "aylik_fabrika_hat_raporu.py"),
        "--plan-db",
        PLANNER_SQLITE_NAME,
        "--etl-db",
        ETL_SQLITE_NAME,
        "--output",
        MONTHLY_REPORT_XLSX_NAME,
    ]
    result = subprocess.run(
        command,
        cwd=str(workspace_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        log_tail = (result.stdout or "").strip()[-1000:]
        err_tail = (result.stderr or "").strip()[-1000:]
        raise RuntimeError(
            "Failed to regenerate monthly report workbook."
            f" stdout={log_tail!r} stderr={err_tail!r}"
        )


def workbook_has_sheet(output_path: Path, sheet_name: str) -> bool:
    try:
        workbook = load_workbook(output_path, read_only=True, data_only=True)
    except Exception as exc:
        raise RuntimeError("Failed to read monthly report workbook.") from exc
    try:
        return sheet_name in workbook.sheetnames
    finally:
        workbook.close()


def ensure_monthly_report_sheet_available(workspace_dir: Path, sheet_name: str) -> None:
    output_path = monthly_report_xlsx_path(workspace_dir)
    if not output_path.exists():
        raise FileNotFoundError("Monthly report xlsx not found.")
    if workbook_has_sheet(output_path, sheet_name):
        return

    # Backward compatibility: old report files may miss new unit sheets.
    run_monthly_report_generation(workspace_dir)
    if not output_path.exists():
        raise FileNotFoundError("Monthly report xlsx not found.")
    if not workbook_has_sheet(output_path, sheet_name):
        raise LookupError("Requested sheet does not exist in report workbook.")


def quote_sql_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def normalize_excel_sheet_title(raw: str) -> str:
    forbidden = set('\\/*?:[]')
    cleaned = "".join("_" if ch in forbidden else ch for ch in raw).strip()
    if not cleaned:
        cleaned = "Sayfa"
    return cleaned[:31]


def parse_table_limit(limit_raw: str) -> int | None:
    normalized = str(limit_raw).strip().lower()
    if normalized == "all":
        return None
    limit = int(normalized)
    return max(1, min(limit, TABLE_PREVIEW_MAX))


def export_preview_to_excel_bytes(columns: list[str], rows: list[list[Any]], sheet_name: str) -> BytesIO:
    workbook = Workbook()
    ws = workbook.active
    ws.title = normalize_excel_sheet_title(sheet_name)
    if columns:
        ws.append(columns)
    for row in rows:
        ws.append(row)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    workbook.close()
    return output


def sqlite_table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def serialize_cell_value(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def is_empty_report_cell(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False


def is_empty_report_row(row: tuple[Any, ...] | list[Any]) -> bool:
    return all(is_empty_report_cell(cell) for cell in row)


def planner_suffix_uses_etl(suffix: str) -> bool:
    return suffix == MASTERDATA_ERRORS_SUFFIX


def planner_table_name_from_suffix(suffix: str) -> str:
    if planner_suffix_uses_etl(suffix):
        return MASTERDATA_ERRORS_ETL_TABLE
    return f"{PLANNER_OUTPUT_PREFIX}_{suffix}"


def planner_db_path_for_suffix(workspace_dir: Path, suffix: str) -> Path:
    if planner_suffix_uses_etl(suffix):
        return etl_sqlite_path(workspace_dir)
    return planner_sqlite_path(workspace_dir)


def planner_db_label_for_suffix(suffix: str) -> str:
    if planner_suffix_uses_etl(suffix):
        return "etl.sqlite"
    return "planlama.sqlite"


def resolve_planner_table(suffix: str) -> tuple[str, dict[str, str]]:
    meta = next((item for item in PLANNER_TABLE_CATALOG if item["suffix"] == suffix), None)
    if meta is None:
        raise ValueError("Unknown planner table suffix.")
    return planner_table_name_from_suffix(suffix), meta


def read_etl_log_rows(workspace_dir: Path, tail: int = LOG_TAIL_DEFAULT) -> list[str]:
    db_path = etl_sqlite_path(workspace_dir)
    if not db_path.exists():
        return []

    try:
        with sqlite3.connect(db_path) as conn:
            table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='loglar_x'"
            ).fetchone()
            if table is None:
                return []

            rows = conn.execute(
                """
                SELECT Zaman, Islem, Aciklama, Kayit_Sayisi
                FROM loglar_x
                ORDER BY Id DESC
                LIMIT ?
                """,
                (tail,),
            ).fetchall()
    except sqlite3.Error:
        return []

    lines: list[str] = []
    for zaman, islem, aciklama, kayit_sayisi in reversed(rows):
        parts = [str(zaman or "-"), str(islem or "-"), str(aciklama or "-")]
        if kayit_sayisi is not None:
            parts.append(f"Kayit: {kayit_sayisi}")
        lines.append(" | ".join(parts))
    return lines


def get_etl_table_catalog_snapshot(workspace_dir: Path) -> tuple[bool, list[dict[str, Any]]]:
    db_path = etl_sqlite_path(workspace_dir)
    snapshot: list[dict[str, Any]] = [
        {
            "table": item["table"],
            "title": item["title"],
            "description": item["description"],
            "available": False,
            "row_count": None,
        }
        for item in ETL_TABLE_CATALOG
    ]
    if not db_path.exists():
        return False, snapshot

    try:
        with sqlite3.connect(db_path) as conn:
            for item in snapshot:
                table_name = item["table"]
                if not sqlite_table_exists(conn, table_name):
                    continue
                row = conn.execute(
                    f"SELECT COUNT(*) FROM {quote_sql_identifier(table_name)}"
                ).fetchone()
                item["available"] = True
                item["row_count"] = int(row[0]) if row else 0
    except sqlite3.Error:
        return False, snapshot

    return True, snapshot


def get_etl_table_preview(workspace_dir: Path, table_name: str, limit: int | None) -> dict[str, Any]:
    table_meta = next((item for item in ETL_TABLE_CATALOG if item["table"] == table_name), None)
    if table_meta is None:
        raise ValueError("Unknown ETL table.")

    db_path = etl_sqlite_path(workspace_dir)
    if not db_path.exists():
        raise FileNotFoundError("etl.sqlite not found.")

    try:
        with sqlite3.connect(db_path) as conn:
            if not sqlite_table_exists(conn, table_name):
                raise LookupError("Requested table does not exist in etl.sqlite.")

            columns = [
                row[1]
                for row in conn.execute(
                    f"PRAGMA table_info({quote_sql_identifier(table_name)})"
                ).fetchall()
            ]
            row_count_row = conn.execute(
                f"SELECT COUNT(*) FROM {quote_sql_identifier(table_name)}"
            ).fetchone()
            if limit is None:
                rows = conn.execute(
                    f"SELECT * FROM {quote_sql_identifier(table_name)}"
                ).fetchall()
            else:
                rows = conn.execute(
                    f"SELECT * FROM {quote_sql_identifier(table_name)} LIMIT ?",
                    (limit,),
                ).fetchall()
    except sqlite3.Error as exc:
        raise RuntimeError("Failed to read ETL table preview.") from exc

    return {
        "table": table_name,
        "title": table_meta["title"],
        "description": table_meta["description"],
        "columns": columns,
        "rows": [[serialize_cell_value(cell) for cell in row] for row in rows],
        "row_count": int(row_count_row[0]) if row_count_row else 0,
        "limit": "all" if limit is None else limit,
    }


def get_planner_table_catalog_snapshot(workspace_dir: Path) -> tuple[bool, list[dict[str, Any]]]:
    planner_db_path = planner_sqlite_path(workspace_dir)
    etl_db_path = etl_sqlite_path(workspace_dir)
    snapshot: list[dict[str, Any]] = [
        {
            "suffix": item["suffix"],
            "table": planner_table_name_from_suffix(item["suffix"]),
            "title": item["title"],
            "description": item["description"],
            "available": False,
            "row_count": None,
        }
        for item in PLANNER_TABLE_CATALOG
    ]
    if not planner_db_path.exists() and not etl_db_path.exists():
        return False, snapshot

    planner_conn: sqlite3.Connection | None = None
    etl_conn: sqlite3.Connection | None = None
    try:
        if planner_db_path.exists():
            planner_conn = sqlite3.connect(planner_db_path)
        if etl_db_path.exists():
            etl_conn = sqlite3.connect(etl_db_path)

        for item in snapshot:
            conn = etl_conn if planner_suffix_uses_etl(str(item["suffix"])) else planner_conn
            if conn is None:
                continue
            table_name = str(item["table"])
            if not sqlite_table_exists(conn, table_name):
                continue
            row = conn.execute(
                f"SELECT COUNT(*) FROM {quote_sql_identifier(table_name)}"
            ).fetchone()
            item["available"] = True
            item["row_count"] = int(row[0]) if row else 0
    except sqlite3.Error:
        return False, snapshot
    finally:
        if planner_conn is not None:
            planner_conn.close()
        if etl_conn is not None:
            etl_conn.close()

    return True, snapshot


def get_planner_table_preview(
    workspace_dir: Path,
    suffix: str,
    limit: int | None,
) -> dict[str, Any]:
    table_name, table_meta = resolve_planner_table(suffix)
    db_path = planner_db_path_for_suffix(workspace_dir, suffix)
    if not db_path.exists():
        if planner_suffix_uses_etl(suffix):
            raise FileNotFoundError("etl.sqlite not found.")
        raise FileNotFoundError("planlama.sqlite not found.")

    try:
        with sqlite3.connect(db_path) as conn:
            if not sqlite_table_exists(conn, table_name):
                if planner_suffix_uses_etl(suffix):
                    raise LookupError("Requested table does not exist in etl.sqlite.")
                raise LookupError("Requested table does not exist in planlama.sqlite.")

            raw_columns = [
                row[1]
                for row in conn.execute(
                    f"PRAGMA table_info({quote_sql_identifier(table_name)})"
                ).fetchall()
            ]
            if planner_suffix_uses_etl(suffix):
                token_to_column: dict[str, str] = {}
                for raw_col in raw_columns:
                    token = normalize_lookup_token(raw_col)
                    if token and token not in token_to_column:
                        token_to_column[token] = raw_col
                resolved_pairs: list[tuple[str, str]] = []
                for alias in MASTERDATA_ERRORS_COLUMNS:
                    token = normalize_lookup_token(alias)
                    source_col = token_to_column.get(token)
                    if source_col is None:
                        raise LookupError("Requested columns do not exist in etl.sqlite.")
                    resolved_pairs.append((alias, source_col))
                select_expr = ", ".join(
                    f"{quote_sql_identifier(source_col)} AS {quote_sql_identifier(alias)}"
                    for alias, source_col in resolved_pairs
                )
                columns = list(MASTERDATA_ERRORS_COLUMNS)
            else:
                select_expr = "*"
                columns = raw_columns

            row_count_row = conn.execute(
                f"SELECT COUNT(*) FROM {quote_sql_identifier(table_name)}"
            ).fetchone()
            if limit is None:
                rows = conn.execute(
                    f"SELECT {select_expr} FROM {quote_sql_identifier(table_name)}"
                ).fetchall()
            else:
                rows = conn.execute(
                    f"SELECT {select_expr} FROM {quote_sql_identifier(table_name)} LIMIT ?",
                    (limit,),
                ).fetchall()
    except sqlite3.Error as exc:
        raise RuntimeError("Failed to read planner table preview.") from exc

    return {
        "suffix": suffix,
        "table": table_name,
        "title": table_meta["title"],
        "description": table_meta["description"],
        "columns": columns,
        "rows": [[serialize_cell_value(cell) for cell in row] for row in rows],
        "row_count": int(row_count_row[0]) if row_count_row else 0,
        "limit": "all" if limit is None else limit,
    }


def get_monthly_report_catalog_snapshot(workspace_dir: Path) -> tuple[bool, list[dict[str, Any]]]:
    output_path = monthly_report_xlsx_path(workspace_dir)
    snapshot: list[dict[str, Any]] = [
        {
            "sheet": item["sheet"],
            "title": item["title"],
            "description": item["description"],
            "available": False,
            "row_count": None,
        }
        for item in MONTHLY_REPORT_SHEET_CATALOG
    ]
    if not output_path.exists():
        return False, snapshot

    try:
        workbook = load_workbook(output_path, read_only=True, data_only=True)
    except Exception:
        return False, snapshot

    try:
        sheet_names = set(workbook.sheetnames)
        for item in snapshot:
            sheet_name = item["sheet"]
            if sheet_name not in sheet_names:
                continue
            ws = workbook[sheet_name]
            iterator = ws.iter_rows(values_only=True)
            header_row = next(iterator, None)
            if header_row is None:
                row_count = 0
            else:
                row_count = sum(1 for row in iterator if not is_empty_report_row(row))
            item["available"] = True
            item["row_count"] = row_count
    finally:
        workbook.close()

    return True, snapshot


def get_monthly_report_preview(
    workspace_dir: Path,
    sheet_name: str,
    limit: int | None,
    requested_unit: str | None = None,
) -> dict[str, Any]:
    sheet_meta = next((item for item in MONTHLY_REPORT_SHEET_CATALOG if item["sheet"] == sheet_name), None)
    if sheet_meta is None:
        raise ValueError("Unknown monthly report sheet.")
    unit_resolution = resolve_monthly_report_unit(sheet_name, requested_unit)
    source_sheet = str(unit_resolution["source_sheet"])

    output_path = monthly_report_xlsx_path(workspace_dir)
    if not output_path.exists():
        raise FileNotFoundError("Monthly report xlsx not found.")
    ensure_monthly_report_sheet_available(workspace_dir, source_sheet)

    try:
        workbook = load_workbook(output_path, read_only=True, data_only=True)
    except Exception as exc:
        raise RuntimeError("Failed to read monthly report workbook.") from exc

    try:
        if source_sheet not in workbook.sheetnames:
            raise LookupError("Requested sheet does not exist in report workbook.")
        ws = workbook[source_sheet]

        iterator = ws.iter_rows(values_only=True)
        header_row = next(iterator, None)
        if header_row is None:
            columns: list[str] = []
            rows: list[list[Any]] = []
            row_count = 0
        else:
            columns = [str(cell).strip() if cell is not None and str(cell).strip() else f"Kolon_{idx + 1}" for idx, cell in enumerate(header_row)]
            rows = []
            row_count = 0
            for row in iterator:
                if is_empty_report_row(row):
                    continue
                row_count += 1
                padded = list(row)
                if len(padded) < len(columns):
                    padded.extend([None] * (len(columns) - len(padded)))
                if limit is not None and len(rows) >= limit:
                    continue
                rows.append([serialize_cell_value(cell) for cell in padded[: len(columns)]])
    finally:
        workbook.close()

    return {
        "sheet": sheet_name,
        "source_sheet": source_sheet,
        "title": sheet_meta["title"],
        "description": sheet_meta["description"],
        "columns": columns,
        "rows": rows,
        "row_count": row_count,
        "limit": "all" if limit is None else limit,
        "requested_unit": unit_resolution["requested_unit"],
        "effective_unit": unit_resolution["effective_unit"],
        "unit_locked": bool(unit_resolution["unit_locked"]),
        "unit_note": unit_resolution["unit_note"],
    }


def normalize_datetime_iso(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    normalized = text.replace(" ", "T")
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        try:
            dt = datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return None
    return dt.isoformat()


def normalize_lookup_token(value: Any) -> str:
    text = str(value or "").strip().lower()
    translation = str.maketrans(
        {
            "ç": "c",
            "ğ": "g",
            "ı": "i",
            "ö": "o",
            "ş": "s",
            "ü": "u",
            "â": "a",
            "î": "i",
            "û": "u",
        }
    )
    normalized = text.translate(translation)
    return "".join(ch for ch in normalized if ch.isalnum())


def resolve_renk_plani_columns(column_names: list[str]) -> dict[str, str] | None:
    resolved: dict[str, str] = {}
    for col in column_names:
        token = normalize_lookup_token(col)
        if not token:
            continue
        if "fabrika" not in resolved and token.startswith("fabrika"):
            resolved["fabrika"] = col
            continue
        if "firin" not in resolved and token.startswith("firin"):
            resolved["firin"] = col
            continue
        if "baslangic_tarihi" not in resolved and "baslangic" in token and "tarih" in token:
            resolved["baslangic_tarihi"] = col
            continue
        if "bitis_tarihi" not in resolved and "bitis" in token and "tarih" in token:
            resolved["bitis_tarihi"] = col
            continue
        if "renk" not in resolved and token.endswith("renk"):
            resolved["renk"] = col

    required = {"fabrika", "firin", "baslangic_tarihi", "bitis_tarihi", "renk"}
    if not required.issubset(resolved.keys()):
        return None
    return resolved


def get_furnace_color_schedule_snapshot(workspace_dir: Path) -> tuple[list[dict[str, Any]], bool]:
    etl_db_path = etl_sqlite_path(workspace_dir)
    if not etl_db_path.exists():
        return [], True

    table_name = "Renk_Plani_X"
    try:
        with sqlite3.connect(etl_db_path) as conn:
            conn.row_factory = sqlite3.Row
            if not sqlite_table_exists(conn, table_name):
                return [], True

            table_info = conn.execute(
                f"PRAGMA table_info({quote_sql_identifier(table_name)})"
            ).fetchall()
            column_names = [str(item["name"] or "").strip() for item in table_info]
            columns = resolve_renk_plani_columns(column_names)
            if columns is None:
                return [], True

            rows = conn.execute(
                f"""
                SELECT
                    {quote_sql_identifier(columns["fabrika"])} AS fabrika,
                    {quote_sql_identifier(columns["firin"])} AS firin,
                    {quote_sql_identifier(columns["baslangic_tarihi"])} AS baslangic_tarihi,
                    {quote_sql_identifier(columns["bitis_tarihi"])} AS bitis_tarihi,
                    {quote_sql_identifier(columns["renk"])} AS renk
                FROM {quote_sql_identifier(table_name)}
                WHERE {quote_sql_identifier(columns["baslangic_tarihi"])} IS NOT NULL
                  AND {quote_sql_identifier(columns["fabrika"])} IS NOT NULL
                  AND {quote_sql_identifier(columns["firin"])} IS NOT NULL
                ORDER BY {quote_sql_identifier(columns["fabrika"])},
                         {quote_sql_identifier(columns["firin"])},
                         {quote_sql_identifier(columns["baslangic_tarihi"])}
                """
            ).fetchall()
    except sqlite3.Error:
        return [], True

    schedule: list[dict[str, Any]] = []
    for row in rows:
        start_iso = normalize_datetime_iso(row["baslangic_tarihi"])
        if start_iso is None:
            continue
        end_iso = normalize_datetime_iso(row["bitis_tarihi"]) or start_iso
        schedule.append(
            {
                "fabrika": str(row["fabrika"] or "").strip() or "-",
                "firin": str(row["firin"] or "").strip() or "-",
                "start_iso": start_iso,
                "end_iso": end_iso,
                "renk": str(row["renk"] or "").strip() or "BILINMEYEN",
            }
        )

    schedule.sort(
        key=lambda item: (
            item["fabrika"],
            item["firin"],
            item["start_iso"],
            item["end_iso"],
            item["renk"],
        )
    )
    return schedule, len(schedule) == 0


def get_plan_simulation_snapshot(workspace_dir: Path, limit: int = 5000) -> dict[str, Any]:
    db_path = planner_sqlite_path(workspace_dir)
    if not db_path.exists():
        raise FileNotFoundError("planlama.sqlite not found.")

    query_limit = max(1, min(limit, 20000))
    table_name = "Full_ORTools_Plan_Uretim_Isleri"
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            if not sqlite_table_exists(conn, table_name):
                raise LookupError("Plan jobs table missing.")
            rows = conn.execute(
                f"""
                SELECT
                    Is_ID,
                    Malzeme,
                    Fabrika,
                    Firin,
                    Hat,
                    Baslangic_Tarihi,
                    Bitis_Tarihi,
                    Uretim_Gun_Sayisi,
                    Toplam_Uretim_Miktari,
                    Toplam_Firin_Cekisi
                FROM {quote_sql_identifier(table_name)}
                WHERE Baslangic_Tarihi IS NOT NULL
                ORDER BY date(Baslangic_Tarihi), Is_ID
                LIMIT ?
                """,
                (query_limit,),
            ).fetchall()
    except sqlite3.Error as exc:
        raise RuntimeError("Failed to read simulation table.") from exc

    lanes_seen: dict[tuple[str, str, str], int] = {}
    lanes: list[dict[str, Any]] = []
    jobs: list[dict[str, Any]] = []
    skipped_rows = 0

    for row in rows:
        start_iso = normalize_datetime_iso(row["Baslangic_Tarihi"])
        end_iso = normalize_datetime_iso(row["Bitis_Tarihi"]) or start_iso
        if start_iso is None:
            skipped_rows += 1
            continue
        if end_iso is None:
            end_iso = start_iso

        fabr = str(row["Fabrika"] or "").strip() or "-"
        firin = str(row["Firin"] or "").strip() or "-"
        hat = str(row["Hat"] or "").strip() or "-"
        lane_key = (fabr, firin, hat)
        if lane_key not in lanes_seen:
            lane_id = f"{fabr}/{firin}/{hat}"
            lanes_seen[lane_key] = len(lanes)
            lanes.append(
                {
                    "lane_id": lane_id,
                    "fabrika": fabr,
                    "firin": firin,
                    "hat": hat,
                }
            )

        lane_id = f"{fabr}/{firin}/{hat}"
        jobs.append(
            {
                "is_id": serialize_cell_value(row["Is_ID"]),
                "malzeme": str(row["Malzeme"] or "").strip() or "-",
                "fabrika": fabr,
                "firin": firin,
                "hat": hat,
                "lane_id": lane_id,
                "start_iso": start_iso,
                "end_iso": end_iso,
                "uretim_gun_sayisi": serialize_cell_value(row["Uretim_Gun_Sayisi"]),
                "toplam_uretim_miktari": serialize_cell_value(row["Toplam_Uretim_Miktari"]),
                "toplam_firin_cekisi": serialize_cell_value(row["Toplam_Firin_Cekisi"]),
            }
        )

    furnace_color_schedule, color_source_fallback = get_furnace_color_schedule_snapshot(workspace_dir)

    return {
        "table": table_name,
        "lane_count": len(lanes),
        "job_count": len(jobs),
        "skipped_rows": skipped_rows,
        "lanes": lanes,
        "jobs": jobs,
        "furnace_color_schedule": furnace_color_schedule,
        "color_source": "Renk_Plani_X",
        "color_source_fallback": color_source_fallback,
    }


def build_home_dashboard_snapshot(workspace_dir: Path) -> dict[str, Any]:
    etl_exists, etl_tables = get_etl_table_catalog_snapshot(workspace_dir)
    planner_exists, planner_tables = get_planner_table_catalog_snapshot(workspace_dir)
    report_exists, report_sheets = get_monthly_report_catalog_snapshot(workspace_dir)

    etl_available = len([item for item in etl_tables if item["available"]])
    planner_available = len([item for item in planner_tables if item["available"]])
    report_available = len([item for item in report_sheets if item["available"]])

    if not etl_exists or etl_available == 0:
        recommendation = "Sistemde veri hazirlama ciktilari bulunamadi. Yeni veri yukleyin ve veri hazirlama adimini baslatin."
        recommendation_level = "warn"
    elif not planner_exists or planner_available == 0:
        recommendation = "Veri hazirlama ciktilari hazir. Simdi optimizasyon adimini baslatin."
        recommendation_level = "ok"
    elif not report_exists or report_available == 0:
        recommendation = "Optimizasyon ciktilari var ancak aylik rapor bulunamadi. Optimizasyonu yeniden calistirin."
        recommendation_level = "warn"
    else:
        recommendation = "Mevcut tablolar bulundu. Sayfalardan detaylari inceleyebilir veya yeni veri ile sureci tekrarlayabilirsiniz."
        recommendation_level = "ok"

    return {
        "artifacts": {
            "veri_hazirlama": {
                "exists": etl_exists,
                "available_count": etl_available,
                "total_count": len(etl_tables),
                "label": "Veri Hazirlama",
            },
            "optimizasyon": {
                "exists": planner_exists,
                "available_count": planner_available,
                "total_count": len(planner_tables),
                "label": "Optimizasyon",
            },
            "aylik_rapor": {
                "exists": report_exists,
                "available_count": report_available,
                "total_count": len(report_sheets),
                "label": "Aylik Rapor",
            },
        },
        "recommendation": recommendation,
        "recommendation_level": recommendation_level,
    }


@dataclass
class JobStep:
    label: str
    command: list[str]


@dataclass
class JobState:
    job_id: str
    job_type: str
    steps: list[JobStep]
    status: str
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    exit_code: int | None = None
    current_step: int = 0
    current_step_label: str | None = None
    step_progress_percent: int | None = None
    phase_code: str | None = None
    phase_label: str | None = None
    supports_progress_signals: bool = False
    step_progress_active: bool = False
    failed_progress_percent: int | None = None
    log_lines: deque[str] = field(default_factory=lambda: deque(maxlen=MAX_LOG_LINES))
    future: Future[Any] | None = None

    def _running_progress_percent(self) -> int:
        total_steps = len(self.steps)
        if total_steps <= 0:
            return 0

        if self.step_progress_active:
            completed_steps = max(0, min(self.current_step - 1, total_steps))
            step_progress = max(0, min(100, int(self.step_progress_percent or 0)))
            weighted = ((completed_steps + (step_progress / 100.0)) / total_steps) * 100
            return int(round(weighted))

        if self.supports_progress_signals:
            completed_steps = max(0, min(self.current_step - 1, total_steps))
            weighted = (completed_steps / total_steps) * 100
            return int(round(weighted))

        progressed = max(0, min(self.current_step, total_steps))
        return int(round((progressed / total_steps) * 100))

    def _progress_percent_for_status(self, status: str) -> int:
        total_steps = len(self.steps)
        if total_steps <= 0:
            if status == "success":
                return 100
            if status == "failed" and self.failed_progress_percent is not None:
                return self.failed_progress_percent
            return 0
        if status in {"idle", "queued"}:
            return 0
        if status == "success":
            return 100
        if status == "failed":
            if self.failed_progress_percent is not None:
                return self.failed_progress_percent
            return min(max(self._running_progress_percent(), 0), 99)
        percent = self._running_progress_percent()
        if status == "running":
            return min(max(percent, 0), 99)
        return min(max(percent, 0), 100)

    def progress_percent(self) -> int:
        percent = self._progress_percent_for_status(self.status)
        if self.status == "running":
            return min(percent, 99)
        return min(max(percent, 0), 100)

    def duration_seconds(self) -> int | None:
        if self.started_at is None:
            return None
        try:
            started = datetime.fromisoformat(self.started_at)
        except ValueError:
            return None

        end_raw = self.finished_at if self.finished_at is not None else utc_now_iso()
        try:
            ended = datetime.fromisoformat(end_raw)
        except ValueError:
            return None
        return max(0, int(round((ended - started).total_seconds())))

    def snapshot(self, tail: int = LOG_TAIL_DEFAULT) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "type": self.job_type,
            "step_count": len(self.steps),
            "current_step": self.current_step,
            "current_step_label": self.current_step_label,
            "step_progress_percent": self.step_progress_percent if self.step_progress_active else None,
            "phase_code": self.phase_code,
            "phase_label": self.phase_label,
            "progress_percent": self.progress_percent(),
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": self.duration_seconds(),
            "exit_code": self.exit_code,
            "log_tail": list(self.log_lines)[-tail:],
        }


class JobManager:
    def __init__(self, workspace_dir: Path) -> None:
        self.workspace_dir = workspace_dir
        self.lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job-worker")
        self.active_job: JobState | None = None
        self.last_job: JobState | None = None

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=True)

    def start_job(self, job_type: str, command: list[str], steps: list[JobStep] | None = None) -> JobState:
        with self.lock:
            if self.active_job and self.active_job.status in {"queued", "running"}:
                raise RuntimeError("Another job is already active.")

            resolved_steps = steps or [JobStep(label=job_type, command=command)]
            job = JobState(
                job_id=uuid.uuid4().hex,
                job_type=job_type,
                steps=resolved_steps,
                status="queued",
                created_at=utc_now_iso(),
                supports_progress_signals=job_type in JOB_TYPES_WITH_PROGRESS_SIGNALS,
                log_lines=deque(maxlen=MAX_LOG_LINES),
            )
            self.active_job = job
            job.future = self.executor.submit(self._run_job, job)
            return job

    def get_current_snapshot(self) -> dict[str, Any]:
        with self.lock:
            job = self.active_job or self.last_job
            if job is None:
                return {
                    "job_id": None,
                    "type": None,
                    "step_count": 0,
                    "current_step": 0,
                    "current_step_label": None,
                    "step_progress_percent": None,
                    "phase_code": None,
                    "phase_label": None,
                    "progress_percent": 0,
                    "status": "idle",
                    "created_at": None,
                    "started_at": None,
                    "finished_at": None,
                    "duration_seconds": None,
                    "exit_code": None,
                    "log_tail": [],
                }
            return job.snapshot()

    def _append_log(self, job: JobState, text: str) -> None:
        message = text.rstrip("\r\n")
        with self.lock:
            job.log_lines.append(message)

    def _extract_progress_signal(self, text: str) -> tuple[bool, dict[str, Any] | None]:
        message = text.strip()
        if not message.startswith(JOB_PROGRESS_PREFIX):
            return False, None

        payload_text = message[len(JOB_PROGRESS_PREFIX) :].strip()
        if not payload_text:
            return True, None
        try:
            payload = json.loads(payload_text)
        except json.JSONDecodeError:
            return True, None

        percent_raw = payload.get("percent")
        try:
            percent = int(round(float(percent_raw)))
        except (TypeError, ValueError):
            return True, None

        phase_code_raw = payload.get("phase_code")
        phase_label_raw = payload.get("phase_label")
        phase_code = str(phase_code_raw).strip() if phase_code_raw is not None else ""
        phase_label = str(phase_label_raw).strip() if phase_label_raw is not None else ""

        return True, {
            "percent": max(0, min(percent, 100)),
            "phase_code": phase_code or None,
            "phase_label": phase_label or None,
        }

    def _apply_progress_signal(self, job: JobState, signal: dict[str, Any]) -> None:
        with self.lock:
            job.step_progress_active = True
            job.step_progress_percent = int(signal["percent"])
            job.phase_code = signal.get("phase_code")
            signal_label = signal.get("phase_label")
            if signal_label:
                job.phase_label = str(signal_label)
            elif job.current_step_label:
                job.phase_label = job.current_step_label

    def _finalize(self, job: JobState, status: str, exit_code: int) -> None:
        with self.lock:
            if status == "failed":
                job.failed_progress_percent = job._progress_percent_for_status("running")
            job.status = status
            job.exit_code = exit_code
            if status == "success":
                job.current_step = len(job.steps)
                job.current_step_label = None
                job.step_progress_active = True
                job.step_progress_percent = 100
                job.phase_code = "completed"
                job.phase_label = "Tum adimlar tamamlandi"
                job.failed_progress_percent = None
            job.finished_at = utc_now_iso()
            self.last_job = job
            if self.active_job is job:
                self.active_job = None

    def _run_job(self, job: JobState) -> None:
        with self.lock:
            job.status = "running"
            job.started_at = utc_now_iso()

        step_count = len(job.steps)
        for step_idx, step in enumerate(job.steps, start=1):
            with self.lock:
                job.current_step = step_idx
                job.current_step_label = step.label
                if job.supports_progress_signals:
                    job.step_progress_percent = 0
                    job.step_progress_active = True
                else:
                    job.step_progress_percent = None
                    job.step_progress_active = False
                job.phase_code = "step_start"
                job.phase_label = step.label
            self._append_log(job, f"[adim {step_idx}/{step_count}] {step.label}")
            self._append_log(job, f"$ {' '.join(step.command)}")

            try:
                process = subprocess.Popen(
                    step.command,
                    cwd=str(self.workspace_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
            except Exception as exc:  # pragma: no cover
                self._append_log(job, f"[launcher-error] {exc}")
                self._finalize(job, "failed", -1)
                return

            if process.stdout is not None:
                for line in process.stdout:
                    is_signal, signal = self._extract_progress_signal(line)
                    if is_signal:
                        if signal is not None:
                            self._apply_progress_signal(job, signal)
                        continue
                    self._append_log(job, line)
                process.stdout.close()

            exit_code = process.wait()
            if exit_code != 0:
                self._append_log(job, f"[adim-hata] {step.label} (exit={exit_code})")
                self._finalize(job, "failed", exit_code)
                return

        self._finalize(job, "success", 0)


def create_app(workspace_dir: str | Path | None = None) -> Flask:
    app = Flask(__name__)
    app_workspace = Path(workspace_dir) if workspace_dir else Path(__file__).resolve().parent
    app_workspace.mkdir(parents=True, exist_ok=True)
    app.config["WORKSPACE_DIR"] = app_workspace
    app.config["JOB_MANAGER"] = JobManager(app_workspace)

    @app.get("/")
    def index() -> str:
        dashboard = build_home_dashboard_snapshot(app.config["WORKSPACE_DIR"])
        return render_template("index.html", dashboard=dashboard)

    @app.get("/veri-hazirlama")
    def veri_hazirlama_page() -> str:
        return render_template("veri_hazirlama.html")

    @app.get("/optimizasyon")
    def optimizasyon_page() -> str:
        return render_template("optimizasyon.html")

    @app.get("/optimizasyon/tablolar")
    def optimizasyon_tables_page() -> str:
        return render_template(
            "optimizasyon_tablolar.html",
            page_catalog=OPTIMIZASYON_TABLE_PAGE_CATALOG,
            planner_pages=OPTIMIZASYON_TABLE_PAGE_PLANNER,
            report_pages=OPTIMIZASYON_TABLE_PAGE_REPORT,
        )

    @app.get("/optimizasyon/tablolar/<slug>")
    def optimizasyon_table_detail_page(slug: str) -> str:
        page = OPTIMIZASYON_TABLE_PAGE_BY_SLUG.get(slug)
        if page is None:
            abort(404)
        return render_template(
            page["template"],
            page=page,
            page_catalog=OPTIMIZASYON_TABLE_PAGE_CATALOG,
            planner_pages=OPTIMIZASYON_TABLE_PAGE_PLANNER,
            report_pages=OPTIMIZASYON_TABLE_PAGE_REPORT,
        )

    @app.get("/algoritma-nasil-calisir")
    def algoritma_nasil_calisir_page() -> str:
        return render_template("algoritma_nasil_calisir.html")

    @app.get("/surec-akisi")
    def surec_akisi_page() -> str:
        return render_template("surec_akisi.html")

    @app.get("/optimizasyon/simulasyon")
    def optimizasyon_simulasyon_page() -> str:
        return render_template("optimizasyon_simulasyon.html")

    @app.get("/api/is/durum")
    def api_get_current_job() -> Any:
        manager: JobManager = app.config["JOB_MANAGER"]
        snapshot = manager.get_current_snapshot()
        if snapshot.get("type") == "veri_hazirlama" and snapshot.get("status") == "success":
            etl_logs = read_etl_log_rows(app.config["WORKSPACE_DIR"], LOG_TAIL_DEFAULT)
            if etl_logs:
                snapshot["log_tail"] = etl_logs
        return jsonify(snapshot)

    @app.get("/api/veri-hazirlama/tablolar")
    def api_get_veri_hazirlama_tables() -> Any:
        db_exists, tables = get_etl_table_catalog_snapshot(app.config["WORKSPACE_DIR"])
        return jsonify({"db_exists": db_exists, "tables": tables})

    @app.get("/api/veri-hazirlama/tablo/<table_name>")
    def api_get_veri_hazirlama_table(table_name: str) -> Any:
        limit_raw = request.args.get("limit", str(TABLE_PREVIEW_DEFAULT))
        try:
            limit = parse_table_limit(limit_raw)
        except ValueError:
            return jsonify({"error": "Limit sayisal olmali."}), 400

        try:
            preview = get_etl_table_preview(app.config["WORKSPACE_DIR"], table_name, limit)
        except ValueError:
            return jsonify({"error": "Bilinmeyen veri hazirlama tablosu."}), 404
        except FileNotFoundError:
            return jsonify({"error": "etl.sqlite bulunamadi. Once veri hazirlama calistirin."}), 404
        except LookupError:
            return jsonify({"error": "Istenen tablo etl.sqlite icinde yok."}), 404
        except RuntimeError:
            return jsonify({"error": "Tablo onizlemesi okunamadi."}), 500
        return jsonify(preview)

    @app.get("/api/veri-hazirlama/excel/<table_name>")
    def api_export_veri_hazirlama_table(table_name: str) -> Any:
        try:
            preview = get_etl_table_preview(app.config["WORKSPACE_DIR"], table_name, None)
        except ValueError:
            return jsonify({"error": "Bilinmeyen veri hazirlama tablosu."}), 404
        except FileNotFoundError:
            return jsonify({"error": "etl.sqlite bulunamadi. Once veri hazirlama calistirin."}), 404
        except LookupError:
            return jsonify({"error": "Istenen tablo etl.sqlite icinde yok."}), 404
        except RuntimeError:
            return jsonify({"error": "Tablo disa aktarma icin okunamadi."}), 500

        output = export_preview_to_excel_bytes(preview["columns"], preview["rows"], preview["title"])
        return send_file(
            output,
            as_attachment=True,
            download_name=f"{preview['table']}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.get("/api/optimizasyon/tablolar")
    def api_get_optimizasyon_tables() -> Any:
        db_exists, tables = get_planner_table_catalog_snapshot(app.config["WORKSPACE_DIR"])
        return jsonify({"db_exists": db_exists, "tables": tables})

    @app.get("/api/optimizasyon/tablo/<suffix>")
    def api_get_optimizasyon_table(suffix: str) -> Any:
        limit_raw = request.args.get("limit", str(TABLE_PREVIEW_DEFAULT))
        try:
            limit = parse_table_limit(limit_raw)
        except ValueError:
            return jsonify({"error": "Limit sayisal olmali."}), 400

        try:
            preview = get_planner_table_preview(app.config["WORKSPACE_DIR"], suffix, limit)
        except ValueError:
            return jsonify({"error": "Bilinmeyen optimizasyon tablo istegi."}), 404
        except FileNotFoundError:
            db_label = planner_db_label_for_suffix(suffix)
            return jsonify({"error": f"{db_label} bulunamadi. Once optimizasyon calistirin."}), 404
        except LookupError:
            db_label = planner_db_label_for_suffix(suffix)
            return jsonify({"error": f"Istenen tablo {db_label} icinde yok."}), 404
        except RuntimeError:
            return jsonify({"error": "Planlama tablo onizlemesi okunamadi."}), 500
        return jsonify(preview)

    @app.get("/api/optimizasyon/excel/<suffix>")
    def api_export_optimizasyon_table(suffix: str) -> Any:
        try:
            preview = get_planner_table_preview(app.config["WORKSPACE_DIR"], suffix, None)
        except ValueError:
            return jsonify({"error": "Bilinmeyen optimizasyon tablo istegi."}), 404
        except FileNotFoundError:
            db_label = planner_db_label_for_suffix(suffix)
            return jsonify({"error": f"{db_label} bulunamadi. Once optimizasyon calistirin."}), 404
        except LookupError:
            db_label = planner_db_label_for_suffix(suffix)
            return jsonify({"error": f"Istenen tablo {db_label} icinde yok."}), 404
        except RuntimeError:
            return jsonify({"error": "Tablo disa aktarma icin okunamadi."}), 500

        output = export_preview_to_excel_bytes(preview["columns"], preview["rows"], preview["title"])
        return send_file(
            output,
            as_attachment=True,
            download_name=f"{preview['table']}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.get("/api/optimizasyon/raporlar")
    def api_get_optimizasyon_reports() -> Any:
        file_exists, sheets = get_monthly_report_catalog_snapshot(app.config["WORKSPACE_DIR"])
        return jsonify(
            {
                "file_exists": file_exists,
                "output": MONTHLY_REPORT_XLSX_NAME,
                "sheets": sheets,
            }
        )

    @app.get("/api/optimizasyon/rapor/<sheet_name>")
    def api_get_optimizasyon_report(sheet_name: str) -> Any:
        limit_raw = request.args.get("limit", str(TABLE_PREVIEW_DEFAULT))
        unit_raw = request.args.get("unit")
        try:
            limit = parse_table_limit(limit_raw)
        except ValueError:
            return jsonify({"error": "Limit sayisal olmali."}), 400

        try:
            preview = get_monthly_report_preview(app.config["WORKSPACE_DIR"], sheet_name, limit, unit_raw)
        except MonthlyReportUnitError:
            return jsonify({"error": "Birim degeri ton veya adet olmali."}), 400
        except ValueError:
            return jsonify({"error": "Bilinmeyen rapor sayfasi."}), 404
        except FileNotFoundError:
            return jsonify({"error": "Aylik rapor dosyasi bulunamadi. Once optimizasyon calistirin."}), 404
        except LookupError:
            return jsonify({"error": "Istenen sayfa rapor dosyasinda yok."}), 404
        except RuntimeError:
            return jsonify({"error": "Rapor onizlemesi okunamadi."}), 500
        return jsonify(preview)

    @app.get("/api/optimizasyon/rapor-excel/<sheet_name>")
    def api_export_optimizasyon_report(sheet_name: str) -> Any:
        unit_raw = request.args.get("unit")
        try:
            preview = get_monthly_report_preview(app.config["WORKSPACE_DIR"], sheet_name, None, unit_raw)
        except MonthlyReportUnitError:
            return jsonify({"error": "Birim degeri ton veya adet olmali."}), 400
        except ValueError:
            return jsonify({"error": "Bilinmeyen rapor sayfasi."}), 404
        except FileNotFoundError:
            return jsonify({"error": "Aylik rapor dosyasi bulunamadi. Once optimizasyon calistirin."}), 404
        except LookupError:
            return jsonify({"error": "Istenen sayfa rapor dosyasinda yok."}), 404
        except RuntimeError:
            return jsonify({"error": "Rapor sayfasi disa aktarma icin okunamadi."}), 500

        output = export_preview_to_excel_bytes(preview["columns"], preview["rows"], preview["title"])
        return send_file(
            output,
            as_attachment=True,
            download_name=f"{preview['sheet']}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.get("/api/optimizasyon/simulasyon/plan")
    def api_get_optimizasyon_simulation_plan() -> Any:
        limit_raw = request.args.get("limit", "5000")
        try:
            limit = int(limit_raw)
        except ValueError:
            return jsonify({"error": "Limit sayisal olmali."}), 400

        try:
            payload = get_plan_simulation_snapshot(app.config["WORKSPACE_DIR"], limit)
        except FileNotFoundError:
            return jsonify({"error": "planlama.sqlite bulunamadi. Once optimizasyon calistirin."}), 404
        except LookupError:
            return jsonify({"error": "Plan uretim tablosu bulunamadi."}), 404
        except RuntimeError:
            return jsonify({"error": "Simulasyon verisi okunamadi."}), 500
        return jsonify(payload)

    @app.post("/api/dosya/yukle")
    def api_upload_file() -> Any:
        if "file" not in request.files:
            return jsonify({"error": "Dosya alani eksik."}), 400

        upload = request.files["file"]
        original_name = (upload.filename or "").strip()
        safe_name = secure_filename(original_name)
        if not safe_name:
            return jsonify({"error": "Gecersiz dosya adi."}), 400
        if not has_allowed_extension(safe_name):
            return jsonify({"error": "Sadece Excel dosyalarina izin verilir (.xlsx, .xlsm, .xls)."}), 400

        position = upload.stream.tell()
        first_byte = upload.stream.read(1)
        upload.stream.seek(position)
        if first_byte == b"":
            return jsonify({"error": "Yuklenen dosya bos."}), 400

        workspace = app.config["WORKSPACE_DIR"]
        uploads_dir = workspace / ".uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        temp_path = uploads_dir / f"{uuid.uuid4().hex}.upload"
        target_path = workspace / "data.xlsx"
        staged_path = staged_excel_path(workspace)

        try:
            upload.save(temp_path)
            try:
                replace_file_atomically(temp_path, target_path)
                staged_path.unlink(missing_ok=True)
                saved_as = "data.xlsx"
                source_mode = "primary"
                warning = None
            except PermissionError:
                os.replace(temp_path, staged_path)
                saved_as = f".uploads/{STAGED_EXCEL_NAME}"
                source_mode = "staged"
                warning = (
                    "data.xlsx kilitli; dosya gecici alana alindi ve veri hazirlama bu dosyayi kullanacak."
                )
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)

        response: dict[str, Any] = {
            "filename": safe_name,
            "saved_as": saved_as,
            "uploaded_at": utc_now_iso(),
            "source_mode": source_mode,
        }
        if warning is not None:
            response["warning"] = warning
        return jsonify(response)

    @app.post("/api/veri-hazirlama/baslat")
    def api_start_veri_hazirlama_job() -> Any:
        workspace = app.config["WORKSPACE_DIR"]
        staged_path = staged_excel_path(workspace)
        manager: JobManager = app.config["JOB_MANAGER"]
        command = [sys.executable, "etl.py"]
        if staged_path.exists():
            command.extend(["--excel", str(staged_path)])
        try:
            job = manager.start_job("veri_hazirlama", command)
        except RuntimeError:
            return jsonify({"error": "Baska bir is zaten calisiyor."}), 409
        return jsonify(job.snapshot()), 202

    @app.post("/api/optimizasyon/baslat")
    def api_start_optimize_job() -> Any:
        workspace = app.config["WORKSPACE_DIR"]
        plan_db = planner_sqlite_path(workspace)
        etl_db = etl_sqlite_path(workspace)
        if not plan_db.exists():
            return jsonify({"error": "planlama.sqlite bulunamadi. Once veri hazirlama calistirin."}), 400
        if not etl_db.exists():
            return jsonify({"error": "etl.sqlite bulunamadi. Once veri hazirlama calistirin."}), 400

        payload = request.get_json(silent=True)
        min_days = MIN_RUN_DAYS_DEFAULT
        if payload is not None:
            if not isinstance(payload, dict):
                return jsonify({"error": "Istek govdesi JSON nesnesi olmali."}), 400
            if "min_days" in payload:
                min_days_raw = payload.get("min_days")
                if isinstance(min_days_raw, bool) or not isinstance(min_days_raw, int):
                    return (
                        jsonify(
                            {
                                "error": (
                                    "min_days 1 ile 30 arasinda tamsayi olmali."
                                )
                            }
                        ),
                        400,
                    )
                if min_days_raw < MIN_RUN_DAYS_MIN or min_days_raw > MIN_RUN_DAYS_MAX:
                    return (
                        jsonify(
                            {
                                "error": (
                                    "min_days 1 ile 30 arasinda tamsayi olmali."
                                )
                            }
                        ),
                        400,
                    )
                min_days = min_days_raw

        manager: JobManager = app.config["JOB_MANAGER"]
        optimize_command = [
            sys.executable,
            "hybrid_dqn_planner.py",
            "--db",
            PLANNER_SQLITE_NAME,
            "--min-days",
            str(min_days),
        ]
        monthly_report_command = [
            sys.executable,
            "aylik_fabrika_hat_raporu.py",
            "--plan-db",
            PLANNER_SQLITE_NAME,
            "--etl-db",
            ETL_SQLITE_NAME,
            "--output",
            MONTHLY_REPORT_XLSX_NAME,
        ]
        steps = [
            JobStep(label="Optimizasyon adimi", command=optimize_command),
            JobStep(label="Aylik rapor adimi", command=monthly_report_command),
        ]
        try:
            job = manager.start_job("optimizasyon", optimize_command, steps=steps)
        except RuntimeError:
            return jsonify({"error": "Baska bir is zaten calisiyor."}), 409
        return jsonify(job.snapshot()), 202

    @app.post("/api/optimizasyon/model-egit")
    def api_start_dqn_training_job() -> Any:
        workspace = app.config["WORKSPACE_DIR"]
        plan_db = planner_sqlite_path(workspace)
        if not plan_db.exists():
            return jsonify({"error": "planlama.sqlite bulunamadi. Once veri hazirlama calistirin."}), 400

        payload = request.get_json(silent=True)
        min_days = MIN_RUN_DAYS_DEFAULT
        episodes = DQN_TRAIN_EPISODES_DEFAULT
        batch_size = DQN_TRAIN_BATCH_SIZE_DEFAULT
        buffer_size = DQN_TRAIN_BUFFER_SIZE_DEFAULT
        if payload is not None:
            if not isinstance(payload, dict):
                return jsonify({"error": "Istek govdesi JSON nesnesi olmali."}), 400

            int_fields = (
                ("min_days", MIN_RUN_DAYS_MIN, MIN_RUN_DAYS_MAX, "min_days 1 ile 30 arasinda tamsayi olmali."),
                (
                    "episodes",
                    DQN_TRAIN_EPISODES_MIN,
                    DQN_TRAIN_EPISODES_MAX,
                    f"episodes {DQN_TRAIN_EPISODES_MIN} ile {DQN_TRAIN_EPISODES_MAX} arasinda tamsayi olmali.",
                ),
                (
                    "batch_size",
                    DQN_TRAIN_BATCH_SIZE_MIN,
                    DQN_TRAIN_BATCH_SIZE_MAX,
                    f"batch_size {DQN_TRAIN_BATCH_SIZE_MIN} ile {DQN_TRAIN_BATCH_SIZE_MAX} arasinda tamsayi olmali.",
                ),
                (
                    "buffer_size",
                    DQN_TRAIN_BUFFER_SIZE_MIN,
                    DQN_TRAIN_BUFFER_SIZE_MAX,
                    f"buffer_size {DQN_TRAIN_BUFFER_SIZE_MIN} ile {DQN_TRAIN_BUFFER_SIZE_MAX} arasinda tamsayi olmali.",
                ),
            )
            resolved_values = {
                "min_days": min_days,
                "episodes": episodes,
                "batch_size": batch_size,
                "buffer_size": buffer_size,
            }
            for field_name, min_value, max_value, error_text in int_fields:
                if field_name not in payload:
                    continue
                raw_value = payload.get(field_name)
                if isinstance(raw_value, bool) or not isinstance(raw_value, int):
                    return jsonify({"error": error_text}), 400
                if raw_value < min_value or raw_value > max_value:
                    return jsonify({"error": error_text}), 400
                resolved_values[field_name] = raw_value

            min_days = resolved_values["min_days"]
            episodes = resolved_values["episodes"]
            batch_size = resolved_values["batch_size"]
            buffer_size = resolved_values["buffer_size"]

        manager: JobManager = app.config["JOB_MANAGER"]
        train_command = [
            sys.executable,
            "train_dqn.py",
            "--db",
            PLANNER_SQLITE_NAME,
            "--output",
            DQN_MODEL_PATH,
            "--episodes",
            str(episodes),
            "--batch-size",
            str(batch_size),
            "--buffer-size",
            str(buffer_size),
            "--min-days",
            str(min_days),
        ]
        try:
            job = manager.start_job(
                "dqn_egitim",
                train_command,
                steps=[JobStep(label="DQN model egitimi", command=train_command)],
            )
        except RuntimeError:
            return jsonify({"error": "Baska bir is zaten calisiyor."}), 409
        return jsonify(job.snapshot()), 202

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
