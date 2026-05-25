#!/usr/bin/env python3
import argparse
import re
import sqlite3
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)
HEADER_BORDER = Border(
    left=Side(style="medium", color="1F4E78"),
    right=Side(style="medium", color="1F4E78"),
    top=Side(style="medium", color="1F4E78"),
    bottom=Side(style="medium", color="1F4E78"),
)
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)
ALT_FILL = PatternFill("solid", fgColor="F6F9FC")


def replace_ortools_text(value):
    if not isinstance(value, str):
        return value

    text = re.sub(r"(?i)full[\s_]*ortools", "SK", value)
    text = re.sub(r"(?i)ortools", "NC", text)
    return text


def clean_x_suffix(name):
    if not isinstance(name, str):
        return name
    return re.sub(r"(?i)_x\b", "", name)


def sheet_name_from_table(table_name):
    name = table_name
    name = re.sub(r"(?i)^full_?ortools_", "SK_", name)
    name = re.sub(r"(?i)^ortools_", "NC_", name)
    name = replace_ortools_text(name)
    name = clean_x_suffix(name)
    return name


def normalize_table_key(table_name):
    key = table_name
    key = re.sub(r"(?i)^full_?ortools_", "", key)
    key = re.sub(r"(?i)^ortools_", "", key)
    return key.lower()


def business_description(source_db, table_name, sheet_name):
    key = normalize_table_key(table_name)

    scenario = "Genel veri"
    if sheet_name.startswith("SK_"):
        scenario = "SK senaryosu (siki calisma)"
    elif sheet_name.startswith("NC_"):
        scenario = "NC senaryosu (normal calisma)"
    elif source_db == "etl.sqlite":
        scenario = "ETL kalite kontrolu"

    descriptions = {
        "plan_uretim_isleri": (
            "Planlanan uretim islerinin hat, tarih ve miktar detayini gosterir.",
            "Hangi iste ne zaman uretim yapilacagini operasyon tarafinda takip etmek icin kullanilir.",
            "codex-ortools_planner.py / write_jobs: aktif isler icin baslangic-bitis, gun ve miktar alanlari yazilir.",
        ),
        "plan_talep_stok": (
            "Her donemde talep, donem basi stok, uretilen miktar ve donem sonu acik talebi gosterir.",
            "Talebin ne kadarinin karsilandigini ve hangi donemde acik kaldigini izlemek icin kullanilir.",
            "codex-ortools_planner.py / write_demand_stock: rolling stok + donem icinde uretilen miktar ile hesaplanir.",
        ),
        "plan_is_talep_esleme": (
            "Uretim islerinden gelen miktarin talep donemlerine nasil dagitildigini gosterir.",
            "Bir talebin hangi islerden beslendigini izlemek icin kullanilir.",
            "codex-ortools_planner.py / write_allocations: stok ve gunluk lotlar talebe sira ile atanir.",
        ),
        "plan_kpi_ozet": (
            "Planin ana gostergelerini tek listede verir (karsilanan malzeme, acik talep, is ve istisna sayisi).",
            "Plan sonucunu tek ekranda kisa ozetle degerlendirmek icin kullanilir.",
            "codex-ortools_planner.py / write_kpis: Talep_Stok ve istisna listesi uzerinden toplu KPI uretilir.",
        ),
        "plan_hat_ay_kpi": (
            "Hat bazinda aylik teorik kapasite ile kullanilan kapasiteyi karsilastirir.",
            "Hangi hatta bosluk veya yuklenme oldugunu gormek icin kullanilir.",
            "codex-ortools_planner.py / write_line_month_kpis: Aylik_Teorik_Kapasite_X ve plan doluluk verisi birlestirilir.",
        ),
        "plan_istisnalar": (
            "Planlama sirasinda olusan istisna ve eksik rota durumlarini listeler.",
            "Mudahale gerektiren kayitlari ayiklayip hizli aksiyon almak icin kullanilir.",
            "codex-ortools_planner.py / write_exceptions: exception listesi ve missing line kayitlari yazilir.",
        ),
        "plan_darbogaz_analizi": (
            "Acilmayan talep icin serbest blok, rota ve kapasite bilgisini gosterir.",
            "Acil talebin neden acik kaldigini darbogaz seviyesinde okumak icin kullanilir.",
            "codex-ortools_planner.py / write_bottleneck_analysis: open shortage, aday blok ve serbest kapasite hesaplanir.",
        ),
        "playground_x": (
            "Hat_Bilgisi tablosundaki tekil Fabrika-Firin-Hat kombinasyonlarini gosterir.",
            "Planlama tarafinda kullanilacak hat listesini standartlastirmak icin kullanilir.",
            "etl.py / playground_x_olustur: Hat_Bilgisi icinden DISTINCT kayitlar yazilir.",
        ),
        "aylik_teorik_kapasite_x": (
            "Aylik bazda hatlarin teorik uretim gunu ve teorik max ton degerini gosterir.",
            "Plan kapasitesini degerlendirmede referans kapasite tablosu olarak kullanilir.",
            "etl.py / aylik_teorik_kapasite_x_olustur: Renk_Plani_X, Hat_Bilgisi ve Kapasiteler_x ile ay segmentleri hesaplanir.",
        ),
        "malzeme_fabrika_firin_hat_tarih_uyumu": (
            "Malzeme icin uygun fabrika-firin-hat ve tarih araliginda hesaplanan gunluk uretim parametrelerini gosterir.",
            "Planlamaya girecek uygulanabilir rota ve kapasite kaydini olusturmak icin kullanilir.",
            "etl.py / malzeme_fabrika_firin_hat_tarih_uyumu_olustur: talepler_x + Ayarlar_X + Renk_Plani_X birlestirilir, kapasite ve damla kontrolleri yapilir.",
        ),
        "pd_talepler": (
            "Malzeme bazli donemsel talep, toplam talep ve baslangic stogu ozetini gosterir.",
            "Planlama ekibinin donem bazli talep gorunumu icin kullanilir.",
            "etl.py / pd_talepler_olustur: talepler_x (HEDEF_TABLO) icinden secili donem kolonlari yeniden yazilir.",
        ),
        "renk_plani_x": (
            "Renk plani kayitlarinin planlamada kullanilan son duzenlenmis halini gosterir.",
            "Hat ve tarih araliklarinin planlama verisiyle ayni formatta okunmasi icin kullanilir.",
            "etl.py / renk_plani_tablosunu_duzenle: kolon adlari/icerigi duzenlenir ve Renk_Plani_X olusturulur.",
        ),
        "hatalar_x": (
            "Veri hazirlama asamasinda yakalanan tum hata kayitlarini tek listede toplar.",
            "Duzeltilecek veri sorunlarini tek yerden takip etmek icin kullanilir.",
            "etl.py / hatalar_x_olustur ve malzeme uyum adimlari: birden fazla hata kaynagi bu tabloda birlestirilir.",
        ),
    }

    summary, purpose, _method = descriptions.get(
        key,
        (
            "Bu sayfa ilgili tablonun kayitlarini oldugu gibi gosterir.",
            "Operasyon ekibinin veriyi tek yerden okuyup takip etmesi icin kullanilir.",
            "Kodda ozel bir donusum bulunamadi; tablo dogrudan aktarildi.",
        ),
    )
    return scenario, summary, purpose


def unique_sheet_name(base_name, used_names):
    invalid = set(r"[]:*?/\\")
    clean = "".join(ch for ch in base_name if ch not in invalid).strip()
    if not clean:
        clean = "Sheet"

    clean = clean[:31]
    candidate = clean
    counter = 1
    while candidate in used_names:
        suffix = f"_{counter}"
        candidate = f"{clean[: 31 - len(suffix)]}{suffix}"
        counter += 1

    used_names.add(candidate)
    return candidate


def fetch_table_names(conn):
    query = """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """
    return [row[0] for row in conn.execute(query)]


def filter_rows_for_export(table_name, columns, rows):
    key = normalize_table_key(table_name)
    if key != "plan_kpi_ozet":
        return rows

    hidden_kpis = {"Toplam_Acik_Talep", "Toplam_Uretim_Isi", "Toplam_Istisna"}
    if "KPI" not in columns:
        return rows

    kpi_idx = columns.index("KPI")
    return [row for row in rows if str(row[kpi_idx]) not in hidden_kpis]


def write_table_to_sheet(ws, columns, rows, transform_text=True):
    ws.append(columns)
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = HEADER_BORDER

    for idx, row in enumerate(rows, start=2):
        if transform_text:
            processed = [replace_ortools_text(v) for v in row]
        else:
            processed = list(row)
        ws.append(processed)

        for col_idx, _ in enumerate(processed, start=1):
            cell = ws.cell(row=idx, column=col_idx)
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if idx % 2 == 0:
                cell.fill = ALT_FILL

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    for col_idx in range(1, len(columns) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = len(str(columns[col_idx - 1]))
        for row_idx in range(2, ws.max_row + 1):
            value = ws.cell(row=row_idx, column=col_idx).value
            if value is None:
                continue
            text = str(value)
            line_max = max(len(line) for line in text.splitlines()) if text else 0
            max_len = max(max_len, line_max)
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, 10), 100)

    ws.row_dimensions[1].height = 24


def export(planlama_db, etl_db, output_xlsx):
    wb = Workbook()
    wb.remove(wb.active)
    used_sheet_names = set()
    summary_rows = []

    with sqlite3.connect(planlama_db) as plan_conn:
        table_names = fetch_table_names(plan_conn)
        for table_name in table_names:
            cur = plan_conn.execute(f'SELECT * FROM "{table_name}"')
            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            rows = filter_rows_for_export(table_name, columns, rows)

            sheet_base = sheet_name_from_table(table_name)
            sheet_name = unique_sheet_name(sheet_base, used_sheet_names)
            ws = wb.create_sheet(title=sheet_name)
            write_table_to_sheet(ws, columns, rows)

            summary_rows.append(
                (
                    sheet_name,
                    *business_description("planlama.sqlite", table_name, sheet_name),
                )
            )

    with sqlite3.connect(etl_db) as etl_conn:
        cur = etl_conn.execute('SELECT * FROM "Hatalar_X"')
        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        sheet_name = unique_sheet_name(clean_x_suffix("ETL_Hatalar_X"), used_sheet_names)
        ws = wb.create_sheet(title=sheet_name)
        write_table_to_sheet(ws, columns, rows)

        summary_rows.append(
            (
                sheet_name,
                *business_description("etl.sqlite", "Hatalar_X", sheet_name),
            )
        )

    summary_ws = wb.create_sheet(title=unique_sheet_name("Ozet", used_sheet_names), index=0)
    write_table_to_sheet(
        summary_ws,
        [
            "Excel Sayfasi",
            "Senaryo",
            "Bu Sayfa Ne Gosterir?",
            "Bu Sayfa Ne Icin Kullanilir?",
        ],
        summary_rows,
        transform_text=False,
    )

    output_xlsx.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(output_xlsx)
    except PermissionError:
        import time
        last_error = None
        for _ in range(6):
            time.sleep(0.25)
            try:
                wb.save(output_xlsx)
                last_error = None
                break
            except PermissionError as exc:
                last_error = exc
        if last_error is not None:
            fallback_dir = Path(".uploads")
            fallback_dir.mkdir(parents=True, exist_ok=True)
            fallback_path = fallback_dir / f"staged_{output_xlsx.name}"
            wb.save(fallback_path)
            print(f"UYARI: {output_xlsx.name} kilitli oldugu icin {fallback_path} olarak kaydedildi.")


def main():
    parser = argparse.ArgumentParser(
        description="planlama.sqlite tablolari ve etl.sqlite/Hatalar_X tablosunu formatli Excel'e aktarir."
    )
    parser.add_argument("--planlama-db", default="planlama.sqlite", help="Planlama SQLite dosyasi")
    parser.add_argument("--etl-db", default="etl.sqlite", help="ETL SQLite dosyasi")
    parser.add_argument("--output", default="planlama_rapor.xlsx", help="Cikti Excel dosyasi")
    args = parser.parse_args()

    planlama_db = Path(args.planlama_db)
    etl_db = Path(args.etl_db)
    output_xlsx = Path(args.output)

    if not planlama_db.exists():
        raise FileNotFoundError(f"Planlama DB bulunamadi: {planlama_db}")
    if not etl_db.exists():
        raise FileNotFoundError(f"ETL DB bulunamadi: {etl_db}")

    export(planlama_db, etl_db, output_xlsx)
    print(f"Excel dosyasi olusturuldu: {output_xlsx.resolve()}")


if __name__ == "__main__":
    main()
