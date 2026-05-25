from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import sqlite3
import unicodedata
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


DATE_COL_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
DEMAND_TABLE = "PD_Talepler"
ROUTE_TABLE = "Malzeme_Fabrika_Firin_Hat_Tarih_Uyumu"
PLAYGROUND_TABLE = "Playground_x"
CLOSURE_TABLE = "Renk_Plani_X"
THEORY_TABLE = "Aylik_Teorik_Kapasite_X"
LINE_MONTH_CHANGE_LIMIT_TABLE = "Hattaki_Aylik_Max_Malzeme_Sayis"
LINE_MONTH_CHANGE_LIMIT_COLUMN = "Hattaki_Aylik_Max_Malzeme_Sayisi"
OUTPUT_PREFIX = "ORTools_Plan"
FULL_OUTPUT_PREFIX = f"Full_{OUTPUT_PREFIX}"
OUTPUT_TABLE_SUFFIXES = (
    "Uretim_Isleri",
    "Paralel_Urun_Ozet_Aralik",
    "Talep_Stok",
    "Is_Talep_Esleme",
    "KPI_Ozet",
    "Hat_Ay_KPI",
    "Darbogaz_Analizi",
    "Istisnalar",
)
CLOSURE_TEXT = "HAT KAPALI ÇALIŞILMAZ"
EPSILON = 1e-9
MAX_PARALLEL_LINES_PER_MATERIAL = 5
JOB_PROGRESS_PREFIX = "JOB_PROGRESS::"
DEFAULT_MIN_RUN_DAYS = 3
MIN_RUN_DAYS_MIN = 1
MIN_RUN_DAYS_MAX = 30


@dataclass(frozen=True)
class PeriodDemand:
    material: str
    period: str
    deadline: date
    deadline_idx: int
    demand: float


@dataclass(frozen=True)
class RouteOption:
    material: str
    line_key: tuple[str, str, str]
    start_idx: int
    end_idx: int
    first_qty: float
    other_qty: float
    daily_ton: float


@dataclass(frozen=True)
class Candidate:
    route: RouteOption
    start_idx: int
    end_idx: int
    length: int
    min_run_days: int
    continuation_job_id: int | None

    @property
    def min_days(self) -> int:
        return 1 if self.continuation_job_id is not None else self.min_run_days

    def output_for_days(self, days: int) -> float:
        if days <= 0:
            return 0.0
        if self.continuation_job_id is not None:
            return days * self.route.other_qty
        return self.route.first_qty + max(0, days - 1) * self.route.other_qty

    @property
    def max_qty(self) -> float:
        return self.output_for_days(self.length)


@dataclass
class Job:
    job_id: int
    material: str
    fabrika: str
    firin: str
    hat: str
    start_idx: int
    end_idx: int
    first_qty: float
    other_qty: float
    daily_ton: float
    total_qty: float
    total_ton: float
    note: str
    active: bool = True


@dataclass
class ExceptionRow:
    exception_type: str
    material: str
    period: str
    deadline: str
    open_qty: float
    detail: str


@dataclass(frozen=True)
class OutputValidationIssue:
    code: str
    job_id: int | None
    detail: str


@dataclass(frozen=True)
class ReoptWindow:
    material: str
    period: str
    deadline_idx: int
    shortage: float
    line_key: tuple[str, str, str]
    window_start: int
    window_end: int
    score_hint: tuple[float, ...]


@dataclass(frozen=True)
class PlanComparisonBundle:
    fully_met_ratio: float
    global_day_util: float
    global_ton_util: float
    fully_met_count: int
    total_materials: int
    total_open_demand: float

    def comparison_key(self) -> tuple[float, float, float]:
        return (self.fully_met_ratio, self.global_day_util, self.global_ton_util)


def parse_iso_date(value: Any) -> date:
    text = str(value).strip()
    if " " in text:
        text = text.split(" ", 1)[0]
    return datetime.strptime(text, "%Y-%m-%d").date()


def quote_sql_identifier(identifier: str) -> str:
    return '"' + str(identifier).replace('"', '""') + '"'


def normalize_lookup_token(value: Any) -> str:
    text = str(value or "").strip().lower().replace("\u0131", "i")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.translate(
        str.maketrans(
            {
                "\u00ff": "s",
                "\u00fe": "s",
                "\u00f0": "g",
                "\u0153": "u",
                "\u00e5": "a",
                "\u00e4": "a",
                "\u00e3": "a",
                "\u00b1": "i",
                "\u00a7": "c",
            }
        )
    )
    return "".join(ch for ch in text if ch.isalnum())


def is_closed_color_label(value: Any) -> bool:
    token = normalize_lookup_token(value)
    if not token or "hatkapali" not in token:
        return False
    return any(marker in token for marker in ("calisilmaz", "calitilmaz", "caliilmaz"))


def resolve_column_name(column_names: list[str], *, role: str) -> str | None:
    for column_name in column_names:
        token = normalize_lookup_token(column_name)
        if not token:
            continue
        if role == "stock":
            if "stok" in token and (
                "baslang" in token
                or "batlang" in token
                or (token.startswith("ba") and token.endswith(("stok", "stoku")))
            ):
                return column_name
        elif role == "fabrika":
            if token.startswith("fabrika"):
                return column_name
        elif role == "firin":
            if token.startswith("firin"):
                return column_name
        elif role == "start_date":
            if "tarih" in token and (
                "baslang" in token or "batlang" in token or token.startswith("ba")
            ):
                return column_name
        elif role == "end_date":
            if "tarih" in token and ("bitis" in token or "bitit" in token or token.startswith("bi")):
                return column_name
        elif role == "color":
            if token == "renk" or token.endswith("renk") or "renk" in token:
                return column_name
    return None


def parse_tr_date(value: str) -> date:
    return datetime.strptime(value, "%d.%m.%Y").date()


def first_day_of_month(day: date) -> date:
    return day.replace(day=1)


def month_key(day: date) -> str:
    return day.strftime("%Y-%m")


def normalize_material(value: Any) -> str:
    text = str(value).strip()
    if not text:
        return text
    try:
        return str(int(float(text)))
    except ValueError:
        return text.lstrip("0") or "0"


def safe_float(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    return float(value)


def parse_positive_int(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = int(float(text))
    except (TypeError, ValueError):
        return None
    if parsed <= 0:
        return None
    return parsed


def emit_progress(percent: int, phase_code: str, phase_label: str) -> None:
    payload = {
        "percent": max(0, min(100, int(round(percent)))),
        "phase_code": str(phase_code).strip(),
        "phase_label": str(phase_label).strip(),
    }
    print(f"{JOB_PROGRESS_PREFIX}{json.dumps(payload, ensure_ascii=True)}", flush=True)


def vacuum_sqlite_database(db_path: Path) -> None:
    with sqlite3.connect(str(db_path), isolation_level=None) as conn:
        conn.execute("VACUUM")


def drop_legacy_output_tables(db_path: Path) -> list[str]:
    legacy_tables: list[str] = []
    suffix_pattern = "|".join(re.escape(suffix) for suffix in OUTPUT_TABLE_SUFFIXES)
    legacy_pattern = re.compile(rf"^{re.escape(OUTPUT_PREFIX)}_.+_({suffix_pattern})$")
    with sqlite3.connect(str(db_path)) as conn:
        cur = conn.cursor()
        for row in cur.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            table_name = str(row[0])
            if legacy_pattern.match(table_name):
                legacy_tables.append(table_name)
        for table_name in legacy_tables:
            cur.execute(f"DROP TABLE IF EXISTS [{table_name}]")
        conn.commit()
    return sorted(legacy_tables)


class ProductionPlanner:
    def __init__(
        self,
        db_path: Path,
        prefix: str,
        min_run_days: int = DEFAULT_MIN_RUN_DAYS,
    ) -> None:
        if min_run_days < MIN_RUN_DAYS_MIN or min_run_days > MIN_RUN_DAYS_MAX:
            raise ValueError(
                f"min_run_days must be between {MIN_RUN_DAYS_MIN} and {MIN_RUN_DAYS_MAX}"
            )
        self.db_path = db_path
        self.prefix = prefix
        self.min_run_days = min_run_days
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row

        self.date_columns: list[str] = []
        self.periods: list[tuple[str, date]] = []
        self.horizon_start: date | None = None
        self.horizon_end: date | None = None
        self.dates: list[date] = []
        self.date_to_idx: dict[date, int] = {}

        self.material_periods: dict[str, list[PeriodDemand]] = defaultdict(list)
        self.material_initial_stock: dict[str, float] = {}
        self.material_cumulative_net: dict[str, list[float]] = {}
        self.material_alt_lines: dict[str, int] = defaultdict(int)
        self.material_route_count: dict[str, int] = defaultdict(int)
        self.routes_by_material: dict[str, list[RouteOption]] = defaultdict(list)
        self.routes_by_line: dict[tuple[str, str, str], list[RouteOption]] = defaultdict(list)
        self.theoretical_line_month_rows: list[tuple[str, str, str, str, float, float]] = []
        self.theoretical_ton_by_line_month: dict[tuple[str, str, str, str], float] = {}

        self.lines: set[tuple[str, str, str]] = set()
        self.base_open: dict[tuple[str, str, str], list[bool]] = {}
        self.occupancy: dict[tuple[str, str, str], list[int | None]] = {}

        self.jobs: list[Job] = []
        self.jobs_by_id: dict[int, Job] = {}
        self.db_job_id_map: dict[int | None, int | None] = {}
        self.material_daily_units: dict[str, list[float]] = {}
        self.material_daily_lots: dict[str, list[list[tuple[int | None, float]]]] = {}
        self.exceptions: list[ExceptionRow] = []
        self.additional_kpi_rows: list[tuple[str, Any]] = []
        self.missing_route_lines: set[tuple[str, str, str]] = set()
        self.line_month_change_limits: dict[tuple[str, str, str], int] = {}
        self._material_prefix_sums: dict[str, list[float]] = {}
        self._prefix_dirty_materials: set[str] = set()
        self._open_shortages_cache: tuple[tuple[str, str, int, float], ...] | None = None
        self._period_start_idx_cache: dict[int, int] = {}

    def run(self) -> None:
        self.load_inputs()
        self.build_plan()
        self.persist_outputs()
        self.print_summary()

    def build_plan(self) -> None:
        self.schedule_all()
        self.schedule_recovery_passes(max_passes=3)
        self.schedule_backfill_passes(max_passes=2)
        self.schedule_swap_passes(max_passes=2)
        self.schedule_pair_swap_passes(max_passes=2)
        self.trim_excess_job_tails(max_passes=5)
        self.reclaim_excess_jobs(max_passes=3)
        self.run_destructive_reoptimizer(max_rounds=8, max_materials=48, max_windows_per_material=5)
        self.run_targeted_closure_passes(max_rounds=8, max_materials=40, max_windows_per_material=4)
        self.run_line_rebuild_passes(max_rounds=6, max_materials=30, max_windows_per_material=3)
        self.run_sacrifice_cluster_passes(max_rounds=8, max_materials=36, cluster_size=4, max_windows_per_material=2)
        self.run_internal_gap_close_passes(max_passes=6)
        self.run_residual_capacity_fill_passes(max_passes=3)
        self.refresh_final_exceptions()

    def load_inputs(self) -> None:
        self.load_demands()
        self.load_lines_and_calendar()
        self.load_line_month_change_limits()
        self.load_routes()
        self.load_theoretical_capacity()
        self.init_runtime_buffers()

    def load_demands(self) -> None:
        cur = self.conn.cursor()
        self._period_start_idx_cache.clear()
        cols = [str(row["name"]) for row in cur.execute(f"PRAGMA table_info('{DEMAND_TABLE}')").fetchall()]
        self.date_columns = sorted([col for col in cols if DATE_COL_RE.match(col)], key=parse_tr_date)
        if not self.date_columns:
            raise RuntimeError(
                f"{DEMAND_TABLE} tablosunda DD.MM.YYYY formatinda en az bir talep kolonu bulunamadi."
            )
        self.periods = [(month_key(parse_tr_date(col)), parse_tr_date(col)) for col in self.date_columns]
        self.horizon_start = first_day_of_month(self.periods[0][1])
        self.horizon_end = self.periods[-1][1]
        self.dates = []
        self.date_to_idx = {}
        self.material_periods = defaultdict(list)
        self.material_initial_stock = {}
        self.material_cumulative_net = {}
        cursor_day = self.horizon_start
        while cursor_day <= self.horizon_end:
            self.date_to_idx[cursor_day] = len(self.dates)
            self.dates.append(cursor_day)
            cursor_day += timedelta(days=1)

        select_cols = ", ".join(f"[{col}]" for col in cols)
        rows = cur.execute(f"SELECT {select_cols} FROM [{DEMAND_TABLE}]").fetchall()
        stock_column = resolve_column_name(cols, role="stock")
        if stock_column is None:
            raise RuntimeError(f"{DEMAND_TABLE} tablosunda Baslangic Stoku kolonu bulunamadi.")
        for row in rows:
            material = normalize_material(row["Malzeme"])
            initial_stock = safe_float(row[stock_column])
            self.material_initial_stock[material] = initial_stock
            remaining_stock = initial_stock
            cumulative = 0.0
            cumulative_net: list[float] = []
            for col, (period_label, deadline) in zip(self.date_columns, self.periods):
                demand = safe_float(row[col])
                deadline_idx = self.date_to_idx[deadline]
                self.material_periods[material].append(
                    PeriodDemand(
                        material=material,
                        period=period_label,
                        deadline=deadline,
                        deadline_idx=deadline_idx,
                        demand=demand,
                    )
                )
                net_demand = max(0.0, demand - remaining_stock)
                remaining_stock = max(0.0, remaining_stock - demand)
                cumulative += net_demand
                cumulative_net.append(cumulative)
            self.material_cumulative_net[material] = cumulative_net

    def load_lines_and_calendar(self) -> None:
        assert self.horizon_start is not None
        assert self.horizon_end is not None
        cur = self.conn.cursor()
        for row in cur.execute(
            f"SELECT Fabrika, Firin, Hatlar FROM [{PLAYGROUND_TABLE}]"
        ).fetchall():
            line_key = (str(row["Fabrika"]).strip(), str(row["Firin"]).strip(), str(row["Hatlar"]).strip())
            self.lines.add(line_key)
        horizon_days = len(self.dates)
        for line_key in self.lines:
            self.base_open[line_key] = [True] * horizon_days
            self.occupancy[line_key] = [None] * horizon_days

        table_exists = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
            (CLOSURE_TABLE,),
        ).fetchone()
        if table_exists is None:
            return

        closure_columns = [
            str(row["name"])
            for row in cur.execute(
                f"PRAGMA table_info({quote_sql_identifier(CLOSURE_TABLE)})"
            ).fetchall()
        ]
        if not closure_columns:
            return

        fabrika_col = resolve_column_name(closure_columns, role="fabrika")
        firin_col = resolve_column_name(closure_columns, role="firin")
        start_col = resolve_column_name(closure_columns, role="start_date")
        end_col = resolve_column_name(closure_columns, role="end_date")
        renk_col = resolve_column_name(closure_columns, role="color")
        if None in {fabrika_col, firin_col, start_col, end_col, renk_col}:
            raise RuntimeError(
                f"{CLOSURE_TABLE} tablosunda gerekli kolonlar bulunamadi (Fabrika/Firin/Baslangic Tarihi/Bitis Tarihi/Renk)."
            )

        closure_rows = cur.execute(
            f"""
            SELECT
                {quote_sql_identifier(str(fabrika_col))} AS fabrika,
                {quote_sql_identifier(str(firin_col))} AS firin,
                {quote_sql_identifier(str(start_col))} AS start_date,
                {quote_sql_identifier(str(end_col))} AS end_date,
                {quote_sql_identifier(str(renk_col))} AS renk
            FROM {quote_sql_identifier(CLOSURE_TABLE)}
            WHERE {quote_sql_identifier(str(start_col))} IS NOT NULL
              AND {quote_sql_identifier(str(end_col))} IS NOT NULL
            """
        ).fetchall()
        for row in closure_rows:
            if not is_closed_color_label(row["renk"]):
                continue
            fabrika = str(row["fabrika"]).strip()
            firin = str(row["firin"]).strip()
            try:
                start_date = max(parse_iso_date(row["start_date"]), self.horizon_start)
                end_date = min(parse_iso_date(row["end_date"]), self.horizon_end)
            except ValueError:
                continue
            if end_date < start_date:
                continue
            impacted_lines = [key for key in self.lines if key[0] == fabrika and key[1] == firin]
            for line_key in impacted_lines:
                for idx in range(self.date_to_idx[start_date], self.date_to_idx[end_date] + 1):
                    self.base_open[line_key][idx] = False

    def load_routes(self) -> None:
        assert self.horizon_start is not None
        assert self.horizon_end is not None
        cur = self.conn.cursor()
        rows = cur.execute(
            f"SELECT Malzeme, Baslangic_Tarihi, Bitis_Tarihi, Fabrika, Firin, Hat, "
            f"Birinci_Gun_Uretim_Adedi, Birinci_Gunden_Sonraki_Gunlerdeki_Uretim_Adedi, Gunluk_Cekis_Ton "
            f"FROM [{ROUTE_TABLE}]"
        ).fetchall()
        lines_by_material: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
        for row in rows:
            material = normalize_material(row["Malzeme"])
            line_key = (str(row["Fabrika"]).strip(), str(row["Firin"]).strip(), str(row["Hat"]).strip())
            if line_key not in self.lines:
                self.missing_route_lines.add(line_key)
                continue
            start_date = max(parse_iso_date(row["Baslangic_Tarihi"]), self.horizon_start)
            end_date = min(parse_iso_date(row["Bitis_Tarihi"]), self.horizon_end)
            if end_date < start_date:
                continue
            route = RouteOption(
                material=material,
                line_key=line_key,
                start_idx=self.date_to_idx[start_date],
                end_idx=self.date_to_idx[end_date],
                first_qty=safe_float(row["Birinci_Gun_Uretim_Adedi"]),
                other_qty=safe_float(row["Birinci_Gunden_Sonraki_Gunlerdeki_Uretim_Adedi"]),
                daily_ton=safe_float(row["Gunluk_Cekis_Ton"]),
            )
            self.routes_by_material[material].append(route)
            self.routes_by_line[line_key].append(route)
            self.material_route_count[material] += 1
            lines_by_material[material].add(line_key)
        for material, line_keys in lines_by_material.items():
            self.material_alt_lines[material] = len(line_keys)
        for route_list in self.routes_by_material.values():
            route_list.sort(key=lambda route: (route.start_idx, route.end_idx, route.line_key))
        for route_list in self.routes_by_line.values():
            route_list.sort(key=lambda route: (route.start_idx, route.end_idx, route.material))

    def load_theoretical_capacity(self) -> None:
        self.theoretical_line_month_rows = []
        self.theoretical_ton_by_line_month = {}
        if not self.periods:
            return
        cur = self.conn.cursor()
        table_exists = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
            (THEORY_TABLE,),
        ).fetchone()
        if table_exists is None:
            return
        try:
            rows = cur.execute(
                f"""
                SELECT Ay, Fabrika, Firin, Hat, Teorik_Max_Ton, Uretim_Gunu
                FROM [{THEORY_TABLE}]
                WHERE Ay >= ? AND Ay <= ?
                """,
                (self.periods[0][0], self.periods[-1][0]),
            ).fetchall()
        except sqlite3.OperationalError:
            return
        for row in rows:
            ay = str(row["Ay"]).strip()
            fabrika = str(row["Fabrika"]).strip()
            firin = str(row["Firin"]).strip()
            hat = str(row["Hat"]).strip()
            theoretical_ton = safe_float(row["Teorik_Max_Ton"])
            theoretical_days = safe_float(row["Uretim_Gunu"])
            key = (ay, fabrika, firin, hat)
            self.theoretical_line_month_rows.append(
                (ay, fabrika, firin, hat, theoretical_ton, theoretical_days)
            )
            self.theoretical_ton_by_line_month[key] = theoretical_ton

    def read_line_month_change_limits(
        self,
        restrict_to_known_lines: bool,
    ) -> dict[tuple[str, str, str], int]:
        limits: dict[tuple[str, str, str], int] = {}
        cur = self.conn.cursor()
        table_exists = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
            (LINE_MONTH_CHANGE_LIMIT_TABLE,),
        ).fetchone()
        if table_exists is None:
            return limits
        try:
            rows = cur.execute(
                f"""
                SELECT Fabrika, Firin, Hatlar, [{LINE_MONTH_CHANGE_LIMIT_COLUMN}] AS max_change
                FROM [{LINE_MONTH_CHANGE_LIMIT_TABLE}]
                """
            ).fetchall()
        except sqlite3.OperationalError:
            return limits
        for row in rows:
            line_key = (
                str(row["Fabrika"]).strip(),
                str(row["Firin"]).strip(),
                str(row["Hatlar"]).strip(),
            )
            if restrict_to_known_lines and line_key not in self.lines:
                continue
            limit_value = parse_positive_int(row["max_change"])
            if limit_value is None:
                continue
            existing = limits.get(line_key)
            if existing is None or limit_value < existing:
                limits[line_key] = limit_value
        return limits

    def load_line_month_change_limits(self) -> None:
        self.line_month_change_limits = self.read_line_month_change_limits(
            restrict_to_known_lines=True
        )

    def init_runtime_buffers(self) -> None:
        for material in self.material_periods:
            self.material_daily_units[material] = [0.0] * len(self.dates)
            self.material_daily_lots[material] = [[] for _ in self.dates]
        self._invalidate_all_caches()

    def _invalidate_open_shortages_cache(self) -> None:
        self._open_shortages_cache = None

    def _mark_material_dirty(self, material: str) -> None:
        self._prefix_dirty_materials.add(material)
        self._invalidate_open_shortages_cache()

    def _invalidate_all_caches(self) -> None:
        self._material_prefix_sums.clear()
        self._prefix_dirty_materials = set(self.material_daily_units)
        self._invalidate_open_shortages_cache()

    def _material_prefix_sum(self, material: str) -> list[float]:
        if material in self._prefix_dirty_materials or material not in self._material_prefix_sums:
            running = 0.0
            prefix = [0.0]
            for qty in self.material_daily_units[material]:
                running += qty
                prefix.append(running)
            self._material_prefix_sums[material] = prefix
            self._prefix_dirty_materials.discard(material)
        return self._material_prefix_sums[material]

    def _period_start_idx(self, deadline: date) -> int:
        deadline_idx = self.date_to_idx[deadline]
        cached = self._period_start_idx_cache.get(deadline_idx)
        if cached is not None:
            return cached
        start_idx = self.date_to_idx[first_day_of_month(deadline)]
        self._period_start_idx_cache[deadline_idx] = start_idx
        return start_idx

    def produced_between(self, material: str, start_idx: int, end_idx: int) -> float:
        if end_idx < start_idx:
            return 0.0
        prefix = self._material_prefix_sum(material)
        lo = max(0, start_idx)
        hi = min(end_idx + 1, len(prefix) - 1)
        if hi <= lo:
            return 0.0
        return prefix[hi] - prefix[lo]

    def _adjust_material_daily_unit(self, material: str, day_idx: int, delta: float) -> None:
        self.material_daily_units[material][day_idx] += delta
        self._mark_material_dirty(material)

    def produced_until(self, material: str, idx: int) -> float:
        if idx < 0:
            return 0.0
        return self.produced_between(material, 0, idx)

    def produced_total(self, material: str) -> float:
        return self._material_prefix_sum(material)[-1]

    def remaining_total_need(self, material: str) -> float:
        total_need = self.material_cumulative_net[material][-1]
        return max(0.0, total_need - self.produced_total(material))

    def active_jobs(self) -> list[Job]:
        return [job for job in self.jobs if job.active]

    def line_month_change_limit(self, line_key: tuple[str, str, str]) -> int | None:
        return self.line_month_change_limits.get(line_key)

    def active_start_count_for_line_month(
        self,
        line_key: tuple[str, str, str],
        month: str,
        exclude_job_id: int | None = None,
    ) -> int:
        count = 0
        for job in self.active_jobs():
            if (job.fabrika, job.firin, job.hat) != line_key:
                continue
            if exclude_job_id is not None and job.job_id == exclude_job_id:
                continue
            if month_key(self.dates[job.start_idx]) == month:
                count += 1
        return count

    def can_add_start_in_month(
        self,
        line_key: tuple[str, str, str],
        start_idx: int,
        exclude_job_id: int | None = None,
    ) -> bool:
        limit_value = self.line_month_change_limit(line_key)
        if limit_value is None:
            return True
        month = month_key(self.dates[start_idx])
        current = self.active_start_count_for_line_month(
            line_key,
            month,
            exclude_job_id=exclude_job_id,
        )
        return current + 1 <= limit_value

    def collect_line_month_change_limit_violations_from_records(
        self,
        job_records: list[tuple[tuple[str, str, str], date, date, int | None, str]],
        limits: dict[tuple[str, str, str], int],
    ) -> list[tuple[tuple[str, str, str], str, int, int, int | None]]:
        if not limits or not job_records:
            return []

        starts_by_line_month: defaultdict[
            tuple[tuple[str, str, str], str], list[tuple[date, int, str]]
        ] = defaultdict(list)
        ranges_by_line: defaultdict[tuple[str, str, str], list[tuple[date, date]]] = defaultdict(list)
        for line_key, start_day, end_day, job_id, material in job_records:
            month = month_key(start_day)
            starts_by_line_month[(line_key, month)].append(
                (start_day, -1 if job_id is None else int(job_id), material)
            )
            ranges_by_line[line_key].append((start_day, end_day))

        violations: list[tuple[tuple[str, str, str], str, int, int, int | None]] = []
        for (line_key, month), starts in starts_by_line_month.items():
            limit_value = limits.get(line_key)
            if limit_value is None:
                continue
            starts.sort(key=lambda item: (item[0], item[1]))
            month_start = parse_iso_date(f"{month}-01")
            carryover = any(
                start_day < month_start <= end_day
                for start_day, end_day in ranges_by_line.get(line_key, [])
            )

            change_count = 0
            prev_material: str | None = None
            for _start_day, _job_id, material in starts:
                if prev_material is None:
                    prev_material = material
                    continue
                if material != prev_material:
                    change_count += 1
                prev_material = material
            if starts[0][0].day == 1 and not carryover:
                change_count += 1

            if change_count > limit_value:
                sample_job_id = starts[0][1]
                violations.append(
                    (
                        line_key,
                        month,
                        change_count,
                        limit_value,
                        None if sample_job_id < 0 else sample_job_id,
                    )
                )
        violations.sort(key=lambda item: (item[0][0], item[0][1], item[0][2], item[1]))
        return violations

    def collect_line_month_change_limit_violations_from_jobs(
        self,
        jobs: list[Job],
    ) -> list[tuple[tuple[str, str, str], str, int, int, int | None]]:
        limits = self.line_month_change_limits
        if not limits:
            return []
        job_records: list[tuple[tuple[str, str, str], date, date, int | None, str]] = []
        for job in jobs:
            if not job.active:
                continue
            line_key = (job.fabrika, job.firin, job.hat)
            start_day = self.dates[job.start_idx]
            end_day = self.dates[job.end_idx]
            job_records.append((line_key, start_day, end_day, job.job_id, job.material))
        return self.collect_line_month_change_limit_violations_from_records(job_records, limits)

    def shortage_stats_by_material(
        self, shortages: list[tuple[str, str, int, float]] | None = None
    ) -> tuple[dict[str, float], dict[str, int]]:
        rows = self.compute_open_shortages() if shortages is None else shortages
        totals: defaultdict[str, float] = defaultdict(float)
        counts: defaultdict[str, int] = defaultdict(int)
        for material, _, _, shortage in rows:
            totals[material] += shortage
            counts[material] += 1
        return dict(totals), dict(counts)

    def open_totals_by_material(self, shortages: list[tuple[str, str, int, float]] | None = None) -> dict[str, float]:
        totals, _ = self.shortage_stats_by_material(shortages=shortages)
        return totals

    def unmet_period_count_by_material(
        self, shortages: list[tuple[str, str, int, float]] | None = None
    ) -> dict[str, int]:
        _, counts = self.shortage_stats_by_material(shortages=shortages)
        return counts

    def closure_priority(
        self,
        material: str,
        shortage: float,
        open_totals: dict[str, float] | None = None,
        unmet_counts: dict[str, int] | None = None,
    ) -> tuple[float, int, int, int, float, str]:
        if open_totals is None:
            open_totals = self.open_totals_by_material()
        if unmet_counts is None:
            unmet_counts = self.unmet_period_count_by_material()
        total_open = open_totals.get(material, shortage)
        unmet_periods = unmet_counts.get(material, 1)
        return (
            total_open,
            unmet_periods,
            self.material_alt_lines.get(material, 10**9),
            self.material_route_count.get(material, 10**9),
            shortage,
            material,
        )

    def schedule_all(self) -> None:
        materials = sorted(self.material_periods)
        for period_idx, (period_label, deadline) in enumerate(self.periods):
            deadline_idx = self.date_to_idx[deadline]
            priorities: list[tuple[int, int, float, float, str]] = []
            open_totals, unmet_counts = self.shortage_stats_by_material()
            for material in materials:
                required = self.material_cumulative_net[material][period_idx]
                already_planned = self.produced_until(material, deadline_idx)
                shortage = required - already_planned
                if shortage > EPSILON:
                    priorities.append(
                        self.closure_priority(material, shortage, open_totals, unmet_counts)
                    )
            priorities.sort()
            for _, _, _, _, _, material in priorities:
                required = self.material_cumulative_net[material][period_idx]
                already_planned = self.produced_until(material, deadline_idx)
                shortage = required - already_planned
                if shortage <= EPSILON:
                    continue
                self.schedule_material_shortage(material, period_label, deadline_idx, shortage)

            for material in materials:
                required = self.material_cumulative_net[material][period_idx]
                produced = self.produced_until(material, deadline_idx)
                shortage = required - produced
                if shortage > EPSILON:
                    self.exceptions.append(
                        ExceptionRow(
                            exception_type="UNMET_DEMAND",
                            material=material,
                            period=period_label,
                            deadline=self.dates[deadline_idx].isoformat(),
                            open_qty=shortage,
                            detail="Mevcut rota ve takvim uygunluklarıyla talep son tarihine kadar tamamen kapatılamadı.",
                        )
                    )

    def compute_open_shortages(self) -> list[tuple[str, str, int, float]]:
        if self._open_shortages_cache is not None:
            return list(self._open_shortages_cache)
        shortages: list[tuple[str, str, int, float]] = []
        for material, period_demands in self.material_periods.items():
            stock = self.material_initial_stock.get(material, 0.0)
            for demand_row in period_demands:
                start_idx = self._period_start_idx(demand_row.deadline)
                produced = self.produced_between(material, start_idx, demand_row.deadline_idx)
                available = stock + produced
                satisfied = min(available, demand_row.demand)
                stock = available - satisfied
                shortage = demand_row.demand - satisfied
                if shortage > EPSILON:
                    shortages.append((material, demand_row.period, demand_row.deadline_idx, shortage))
        self._open_shortages_cache = tuple(shortages)
        return list(self._open_shortages_cache)

    def schedule_recovery_passes(self, max_passes: int = 3) -> None:
        for pass_no in range(1, max_passes + 1):
            open_rows = self.compute_open_shortages()
            if not open_rows:
                return
            before_total = sum(row[3] for row in open_rows)
            open_totals, unmet_counts = self.shortage_stats_by_material(open_rows)
            open_rows.sort(
                key=lambda row: self.closure_priority(row[0], row[3], open_totals, unmet_counts) + (row[2],)
            )
            progress = 0.0
            for material, period_label, deadline_idx, shortage in open_rows:
                before = self.produced_until(material, deadline_idx)
                self.schedule_material_shortage(
                    material,
                    f"{period_label}:recovery{pass_no}",
                    deadline_idx,
                    shortage,
                    record_failures=False,
                )
                after = self.produced_until(material, deadline_idx)
                progress += max(0.0, after - before)
            after_total = sum(row[3] for row in self.compute_open_shortages())
            if progress <= EPSILON or after_total >= before_total - EPSILON:
                return

    def schedule_backfill_passes(self, max_passes: int = 2) -> None:
        for pass_no in range(1, max_passes + 1):
            open_rows = self.compute_open_shortages()
            if not open_rows:
                return
            before_total = sum(row[3] for row in open_rows)
            open_totals, unmet_counts = self.shortage_stats_by_material(open_rows)
            open_rows.sort(
                key=lambda row: self.closure_priority(row[0], row[3], open_totals, unmet_counts) + (row[2],)
            )

            progress = 0.0
            for material, period_label, deadline_idx, shortage in open_rows:
                before = self.produced_until(material, deadline_idx)
                self.schedule_material_shortage(
                    material,
                    f"{period_label}:backfill{pass_no}",
                    deadline_idx,
                    shortage,
                    record_failures=False,
                )
                after = self.produced_until(material, deadline_idx)
                progress += max(0.0, after - before)

            after_total = sum(row[3] for row in self.compute_open_shortages())
            if progress <= EPSILON or after_total >= before_total - EPSILON:
                return

    def schedule_swap_passes(self, max_passes: int = 2) -> None:
        for _ in range(max_passes):
            if not self.run_single_swap_pass():
                return

    def schedule_pair_swap_passes(self, max_passes: int = 2) -> None:
        for _ in range(max_passes):
            if not self.run_single_pair_swap_pass():
                return

    def reclaim_excess_jobs(self, max_passes: int = 3) -> None:
        for _ in range(max_passes):
            removed = self.run_single_reclaim_pass()
            if not removed:
                return
            self.schedule_recovery_passes(max_passes=1)
            self.schedule_backfill_passes(max_passes=1)

    def trim_excess_job_tails(self, max_passes: int = 5) -> None:
        for _ in range(max_passes):
            trimmed = self.run_single_trim_pass()
            if not trimmed:
                return
            self.schedule_recovery_passes(max_passes=1)
            self.schedule_backfill_passes(max_passes=1)

    def run_destructive_reoptimizer(
        self,
        max_rounds: int = 4,
        max_materials: int = 24,
        max_windows_per_material: int = 3,
    ) -> None:
        baseline = self.plan_score()
        for _ in range(max_rounds):
            progress = False
            for window in self.build_reoptimization_windows(
                max_materials=max_materials,
                max_windows_per_material=max_windows_per_material,
            ):
                snapshot = self.capture_state()
                removed_jobs = self.remove_jobs_in_window(
                    window.line_key,
                    window.window_start,
                    window.window_end,
                )
                if not removed_jobs:
                    continue

                self.schedule_material_shortage(
                    window.material,
                    f"{window.period}:reopt",
                    window.deadline_idx,
                    window.shortage,
                    record_failures=False,
                )
                self.schedule_recovery_passes(max_passes=1)
                self.schedule_backfill_passes(max_passes=1)
                self.trim_excess_job_tails(max_passes=1)
                self.reclaim_excess_jobs(max_passes=1)

                trial_score = self.plan_score()
                if trial_score > baseline:
                    baseline = trial_score
                    progress = True
                    break
                self.restore_state(snapshot)
            if not progress:
                return

    def run_targeted_closure_passes(
        self,
        max_rounds: int = 8,
        max_materials: int = 40,
        max_windows_per_material: int = 4,
    ) -> None:
        baseline = self.plan_score()
        for _ in range(max_rounds):
            progress = False
            targets = self.closure_target_materials(max_materials=max_materials)
            if not targets:
                return
            for material in targets:
                snapshot = self.capture_state()
                windows = self.build_material_reoptimization_windows(
                    material,
                    max_windows=max_windows_per_material,
                )
                if not windows:
                    continue

                removed_jobs = 0
                seen_line_windows: set[tuple[tuple[str, str, str], int, int]] = set()
                for window in windows:
                    key = (window.line_key, window.window_start, window.window_end)
                    if key in seen_line_windows:
                        continue
                    seen_line_windows.add(key)
                    removed_jobs += len(
                        self.remove_jobs_in_window(
                            window.line_key,
                            window.window_start,
                            window.window_end,
                        )
                    )
                if removed_jobs == 0:
                    self.restore_state(snapshot)
                    continue

                self.schedule_all_open_rows_for_material(material, note_suffix="targeted")
                self.schedule_recovery_passes(max_passes=2)
                self.schedule_backfill_passes(max_passes=2)
                self.schedule_swap_passes(max_passes=1)
                self.schedule_pair_swap_passes(max_passes=1)
                self.trim_excess_job_tails(max_passes=1)
                self.reclaim_excess_jobs(max_passes=1)

                trial_score = self.plan_score()
                if trial_score > baseline:
                    baseline = trial_score
                    progress = True
                    break
                self.restore_state(snapshot)
            if not progress:
                return

    def run_line_rebuild_passes(
        self,
        max_rounds: int = 6,
        max_materials: int = 30,
        max_windows_per_material: int = 3,
    ) -> None:
        baseline = self.plan_score()
        for _ in range(max_rounds):
            progress = False
            for material in self.closure_target_materials(max_materials=max_materials):
                windows = self.build_material_reoptimization_windows(
                    material,
                    max_windows=max_windows_per_material,
                )
                for window in windows:
                    snapshot = self.capture_state()
                    removed_jobs = self.remove_jobs_in_window(
                        window.line_key,
                        window.window_start,
                        window.window_end,
                    )
                    if not removed_jobs:
                        continue

                    self.rebuild_line_window(
                        window.line_key,
                        window.window_start,
                        window.window_end,
                        focus_material=material,
                    )
                    self.schedule_recovery_passes(max_passes=1)
                    self.schedule_backfill_passes(max_passes=1)
                    self.trim_excess_job_tails(max_passes=1)
                    self.reclaim_excess_jobs(max_passes=1)

                    trial_score = self.plan_score()
                    if trial_score > baseline:
                        baseline = trial_score
                        progress = True
                        break
                    self.restore_state(snapshot)
                if progress:
                    break
            if not progress:
                return

    def run_sacrifice_cluster_passes(
        self,
        max_rounds: int = 8,
        max_materials: int = 36,
        cluster_size: int = 4,
        max_windows_per_material: int = 2,
    ) -> None:
        baseline = self.plan_score()
        for _ in range(max_rounds):
            progress = False
            for cluster in self.build_closure_clusters(
                max_materials=max_materials,
                cluster_size=cluster_size,
            ):
                snapshot = self.capture_state()
                windows = self.build_cluster_windows(
                    cluster,
                    max_windows_per_material=max_windows_per_material,
                )
                if not windows:
                    continue

                removed_jobs = 0
                for line_key, window_start, window_end in windows:
                    removed_jobs += len(
                        self.remove_jobs_in_window(
                            line_key,
                            window_start,
                            window_end,
                        )
                    )
                if removed_jobs == 0:
                    self.restore_state(snapshot)
                    continue

                self.rebuild_cluster_windows(cluster, windows)
                self.trim_excess_job_tails(max_passes=1)
                self.reclaim_excess_jobs(max_passes=1)

                trial_score = self.plan_score()
                if trial_score > baseline:
                    baseline = trial_score
                    progress = True
                    break
                self.restore_state(snapshot)
            if not progress:
                return

    def build_closure_clusters(
        self,
        max_materials: int = 36,
        cluster_size: int = 4,
    ) -> list[tuple[str, ...]]:
        targets = self.closure_target_materials(max_materials=max_materials)
        clusters: list[tuple[str, ...]] = []
        for size in range(min(cluster_size, len(targets)), 1, -1):
            for start in range(0, len(targets) - size + 1):
                cluster = tuple(targets[start : start + size])
                clusters.append(cluster)
        return clusters

    def build_cluster_windows(
        self,
        cluster: tuple[str, ...],
        max_windows_per_material: int = 2,
    ) -> list[tuple[tuple[str, str, str], int, int]]:
        scored: list[tuple[tuple[float, ...], tuple[str, str, str], int, int]] = []
        seen: set[tuple[tuple[str, str, str], int, int]] = set()
        for material in cluster:
            for window in self.build_material_reoptimization_windows(
                material,
                max_windows=max_windows_per_material,
            ):
                key = (window.line_key, window.window_start, window.window_end)
                if key in seen:
                    continue
                seen.add(key)
                scored.append((window.score_hint, window.line_key, window.window_start, window.window_end))
        scored.sort(reverse=True)
        return [(line_key, window_start, window_end) for _, line_key, window_start, window_end in scored]

    def rebuild_cluster_windows(
        self,
        cluster: tuple[str, ...],
        windows: list[tuple[tuple[str, str, str], int, int]],
    ) -> None:
        allowed_lines = {line_key for line_key, _, _ in windows}
        window_start = min(start for _, start, _ in windows)
        window_end = max(end for _, _, end in windows)
        cluster_set = set(cluster)
        for _ in range(10):
            open_rows = [row for row in self.compute_open_shortages() if row[0] in cluster_set]
            if not open_rows:
                return
            open_totals, unmet_counts = self.shortage_stats_by_material(open_rows)
            open_rows.sort(
                key=lambda row: self.closure_priority(row[0], row[3], open_totals, unmet_counts) + (row[2],)
            )

            progress = False
            for material, period_label, deadline_idx, shortage in open_rows:
                before = self.produced_until(material, deadline_idx)
                self.schedule_material_shortage_limited(
                    material,
                    f"{period_label}:cluster",
                    deadline_idx,
                    shortage,
                    allowed_lines=allowed_lines,
                    window_start=window_start,
                    window_end=window_end,
                    record_failures=False,
                )
                after = self.produced_until(material, deadline_idx)
                if after > before + EPSILON:
                    progress = True
            if not progress:
                return

    def rebuild_line_window(
        self,
        line_key: tuple[str, str, str],
        window_start: int,
        window_end: int,
        focus_material: str,
    ) -> None:
        eligible_materials = {
            route.material
            for materials in [self.routes_by_material.values()]
            for route_list in materials
            for route in route_list
            if route.line_key == line_key and route.end_idx >= window_start and route.start_idx <= window_end
        }
        if not eligible_materials:
            return

        allowed_lines = {line_key}
        for _ in range(8):
            open_rows = [
                row for row in self.compute_open_shortages()
                if row[0] in eligible_materials and row[2] >= window_start
            ]
            if not open_rows:
                return

            open_totals, unmet_counts = self.shortage_stats_by_material(open_rows)
            open_rows.sort(
                key=lambda row: (
                    0 if row[0] == focus_material else 1,
                    self.closure_priority(row[0], row[3], open_totals, unmet_counts),
                    row[2],
                )
            )

            progress = False
            for material, period_label, deadline_idx, shortage in open_rows:
                before = self.produced_until(material, deadline_idx)
                self.schedule_material_shortage_limited(
                    material,
                    f"{period_label}:line-rebuild",
                    deadline_idx,
                    shortage,
                    allowed_lines=allowed_lines,
                    window_start=window_start,
                    window_end=window_end,
                    record_failures=False,
                )
                after = self.produced_until(material, deadline_idx)
                if after > before + EPSILON:
                    progress = True
            if not progress:
                return

    def closure_target_materials(self, max_materials: int = 40) -> list[str]:
        open_totals, unmet_counts = self.shortage_stats_by_material()
        materials = sorted(
            open_totals,
            key=lambda material: (
                open_totals[material],
                unmet_counts.get(material, 1),
                self.material_alt_lines.get(material, 10**9),
                self.material_route_count.get(material, 10**9),
                material,
            ),
        )
        return materials[:max_materials]

    def schedule_all_open_rows_for_material(self, material: str, note_suffix: str = "focus") -> None:
        while True:
            open_rows = [row for row in self.compute_open_shortages() if row[0] == material]
            if not open_rows:
                return
            progress = False
            for _, period_label, deadline_idx, shortage in open_rows:
                before = self.produced_until(material, deadline_idx)
                self.schedule_material_shortage(
                    material,
                    f"{period_label}:{note_suffix}",
                    deadline_idx,
                    shortage,
                    record_failures=False,
                )
                after = self.produced_until(material, deadline_idx)
                if after > before + EPSILON:
                    progress = True
            if not progress:
                return

    def build_material_reoptimization_windows(
        self,
        material: str,
        max_windows: int = 4,
    ) -> list[ReoptWindow]:
        open_rows = [row for row in self.compute_open_shortages() if row[0] == material]
        if not open_rows:
            return []
        open_rows.sort(key=lambda row: row[2])
        total_shortage = sum(row[3] for row in open_rows)
        open_totals = self.open_totals_by_material()
        final_stock = self.final_stock_map()

        anchor_deadlines: list[int] = []
        for idx in (0, 1, len(open_rows) - 1):
            if 0 <= idx < len(open_rows):
                deadline_idx = open_rows[idx][2]
                if deadline_idx not in anchor_deadlines:
                    anchor_deadlines.append(deadline_idx)

        jobs_by_line: defaultdict[tuple[str, str, str], list[Job]] = defaultdict(list)
        for job in self.active_jobs():
            jobs_by_line[(job.fabrika, job.firin, job.hat)].append(job)
        for line_jobs in jobs_by_line.values():
            line_jobs.sort(key=lambda job: (job.start_idx, job.end_idx, job.job_id))

        windows: list[ReoptWindow] = []
        seen: set[tuple[tuple[str, str, str], int, int, int]] = set()
        for target_deadline_idx in anchor_deadlines:
            for route in self.routes_by_material.get(material, []):
                line_jobs = jobs_by_line.get(route.line_key, [])
                if not line_jobs:
                    continue
                window_start = max(route.start_idx, target_deadline_idx - 120)
                window_end = min(route.end_idx, target_deadline_idx + 120)
                if window_end < window_start:
                    continue
                overlapping = [
                    job
                    for job in line_jobs
                    if job.end_idx >= window_start and job.start_idx <= window_end
                ]
                if not overlapping:
                    continue
                expanded_start = max(route.start_idx, min(job.start_idx for job in overlapping))
                expanded_end = min(route.end_idx, max(job.end_idx for job in overlapping))
                key = (route.line_key, expanded_start, expanded_end, target_deadline_idx)
                if expanded_end < expanded_start or key in seen:
                    continue
                seen.add(key)
                donor_qty = 0.0
                safe_donor_qty = 0.0
                for job in overlapping:
                    if job.material == material:
                        continue
                    donor_qty += job.total_qty
                    if open_totals.get(job.material, 0.0) <= EPSILON or final_stock.get(job.material, 0.0) > EPSILON:
                        safe_donor_qty += job.total_qty
                late_same_qty = sum(
                    job.total_qty for job in overlapping if job.material == material and job.start_idx > target_deadline_idx
                )
                early_capacity_days = max(0, min(target_deadline_idx, expanded_end) - expanded_start + 1)
                early_capacity = 0.0
                if early_capacity_days >= self.min_run_days:
                    early_capacity = route.first_qty + max(0, early_capacity_days - 1) * route.other_qty
                score_hint = (
                    min(total_shortage, early_capacity + late_same_qty + safe_donor_qty),
                    safe_donor_qty,
                    early_capacity,
                    donor_qty,
                    late_same_qty,
                    -expanded_start,
                )
                windows.append(
                    ReoptWindow(
                        material=material,
                        period=open_rows[0][1],
                        deadline_idx=target_deadline_idx,
                        shortage=total_shortage,
                        line_key=route.line_key,
                        window_start=expanded_start,
                        window_end=expanded_end,
                        score_hint=score_hint,
                    )
                )
        windows.sort(key=lambda window: window.score_hint, reverse=True)
        return windows[:max_windows]

    def build_reoptimization_windows(
        self,
        max_materials: int = 24,
        max_windows_per_material: int = 3,
    ) -> list[ReoptWindow]:
        open_rows = self.compute_open_shortages()
        open_totals, unmet_counts = self.shortage_stats_by_material(open_rows)
        open_rows.sort(
            key=lambda row: (
                self.closure_priority(row[0], row[3], open_totals, unmet_counts),
                row[2],
            )
        )

        selected_materials: list[str] = []
        seen_materials: set[str] = set()
        for material, _, _, _ in open_rows:
            if material in seen_materials:
                continue
            seen_materials.add(material)
            selected_materials.append(material)
            if len(selected_materials) >= max_materials:
                break

        open_by_material: dict[str, tuple[str, int, float]] = {}
        for material, period_label, deadline_idx, shortage in open_rows:
            if material not in selected_materials or material in open_by_material:
                continue
            open_by_material[material] = (period_label, deadline_idx, shortage)

        jobs_by_line: defaultdict[tuple[str, str, str], list[Job]] = defaultdict(list)
        for job in self.active_jobs():
            jobs_by_line[(job.fabrika, job.firin, job.hat)].append(job)
        for line_jobs in jobs_by_line.values():
            line_jobs.sort(key=lambda job: (job.start_idx, job.end_idx, job.job_id))

        windows: list[ReoptWindow] = []
        seen_windows: set[tuple[str, tuple[str, str, str], int, int]] = set()
        for material in selected_materials:
            if material not in open_by_material:
                continue
            period_label, deadline_idx, shortage = open_by_material[material]
            line_candidates: list[ReoptWindow] = []
            for route in self.routes_by_material.get(material, []):
                if route.start_idx > deadline_idx:
                    continue
                line_jobs = jobs_by_line.get(route.line_key, [])
                if not line_jobs:
                    continue

                window_start = max(route.start_idx, deadline_idx - 45)
                window_end = min(route.end_idx, deadline_idx + 60)
                overlapping = [
                    job
                    for job in line_jobs
                    if job.end_idx >= window_start and job.start_idx <= window_end
                ]
                if not overlapping:
                    continue

                expanded_start = max(route.start_idx, min(job.start_idx for job in overlapping))
                expanded_end = min(route.end_idx, max(job.end_idx for job in overlapping))
                if expanded_end < expanded_start:
                    continue

                donor_qty = sum(job.total_qty for job in overlapping if job.material != material)
                late_same_qty = sum(job.total_qty for job in overlapping if job.material == material and job.start_idx > deadline_idx)
                early_capacity_days = max(0, min(deadline_idx, expanded_end) - expanded_start + 1)
                early_capacity = 0.0
                if early_capacity_days >= self.min_run_days:
                    early_capacity = route.first_qty + max(0, early_capacity_days - 1) * route.other_qty
                score_hint = (
                    -open_totals.get(material, shortage),
                    -unmet_counts.get(material, 1),
                    min(shortage, early_capacity + late_same_qty),
                    donor_qty,
                    -expanded_start,
                )
                line_candidates.append(
                    ReoptWindow(
                        material=material,
                        period=period_label,
                        deadline_idx=deadline_idx,
                        shortage=shortage,
                        line_key=route.line_key,
                        window_start=expanded_start,
                        window_end=expanded_end,
                        score_hint=score_hint,
                    )
                )

            line_candidates.sort(key=lambda window: window.score_hint, reverse=True)
            accepted = 0
            for window in line_candidates:
                key = (window.material, window.line_key, window.window_start, window.window_end)
                if key in seen_windows:
                    continue
                seen_windows.add(key)
                windows.append(window)
                accepted += 1
                if accepted >= max_windows_per_material:
                    break
        return windows

    def capture_state(self) -> dict[str, Any]:
        jobs = copy.deepcopy(self.jobs)
        return {
            "jobs": jobs,
            "occupancy": copy.deepcopy(self.occupancy),
            "material_daily_units": copy.deepcopy(self.material_daily_units),
            "material_daily_lots": copy.deepcopy(self.material_daily_lots),
            "exceptions": copy.deepcopy(self.exceptions),
        }

    def restore_state(self, state: dict[str, Any]) -> None:
        self.jobs = copy.deepcopy(state["jobs"])
        self.jobs_by_id = {job.job_id: job for job in self.jobs}
        self.occupancy = copy.deepcopy(state["occupancy"])
        self.material_daily_units = copy.deepcopy(state["material_daily_units"])
        self.material_daily_lots = copy.deepcopy(state["material_daily_lots"])
        self.exceptions = copy.deepcopy(state.get("exceptions", []))
        self.db_job_id_map = {None: None}
        self._invalidate_all_caches()

    def remove_jobs_in_window(
        self,
        line_key: tuple[str, str, str],
        window_start: int,
        window_end: int,
    ) -> list[Job]:
        jobs = [
            job
            for job in self.active_jobs()
            if (job.fabrika, job.firin, job.hat) == line_key
            and job.end_idx >= window_start
            and job.start_idx <= window_end
        ]
        jobs.sort(key=lambda job: (job.start_idx, job.end_idx, job.job_id))
        for job in jobs:
            self.remove_job(job)
        return jobs

    def plan_score(self) -> tuple[int, float, float, float]:
        open_rows = self.compute_open_shortages()
        open_materials = {material for material, _, _, _ in open_rows}
        fully_met = len(self.material_periods) - len(open_materials)
        total_open = sum(shortage for _, _, _, shortage in open_rows)

        shortage_by_material: defaultdict[str, float] = defaultdict(float)
        for material, _, _, shortage in open_rows:
            shortage_by_material[material] += shortage

        misplaced_stock = 0.0
        final_stock = self.final_stock_map()
        for material, shortage in shortage_by_material.items():
            misplaced_stock += min(shortage, final_stock.get(material, 0.0))

        utilization_score = self.capacity_utilization_score()
        return (fully_met, -total_open, -misplaced_stock, utilization_score)

    def collect_global_line_utilization(self) -> tuple[float, float]:
        if not self.theoretical_line_month_rows:
            return 0.0, 0.0
        used_ton, used_days = self.collect_used_line_month_metrics()
        total_theoretical_ton = 0.0
        total_used_ton = 0.0
        total_theoretical_days = 0.0
        total_used_days = 0.0
        for ay, fabrika, firin, hat, theoretical_ton, theoretical_days in self.theoretical_line_month_rows:
            key = (ay, fabrika, firin, hat)
            if theoretical_ton > EPSILON:
                total_theoretical_ton += theoretical_ton
                total_used_ton += used_ton.get(key, 0.0)
            if theoretical_days > EPSILON:
                total_theoretical_days += theoretical_days
                total_used_days += float(used_days.get(key, 0))
        day_util = total_used_days / total_theoretical_days if total_theoretical_days > EPSILON else 0.0
        ton_util = total_used_ton / total_theoretical_ton if total_theoretical_ton > EPSILON else 0.0
        return day_util, ton_util

    def compute_plan_comparison_bundle(self) -> PlanComparisonBundle:
        open_rows = self.compute_open_shortages()
        open_materials = {material for material, _, _, _ in open_rows}
        total_materials = len(self.material_periods)
        fully_met_count = total_materials - len(open_materials)
        total_open = sum(shortage for _, _, _, shortage in open_rows)
        global_day_util, global_ton_util = self.collect_global_line_utilization()
        return PlanComparisonBundle(
            fully_met_ratio=fully_met_count / total_materials if total_materials else 0.0,
            global_day_util=global_day_util,
            global_ton_util=global_ton_util,
            fully_met_count=fully_met_count,
            total_materials=total_materials,
            total_open_demand=total_open,
        )

    def run_single_reclaim_pass(self) -> bool:
        open_totals = self.open_totals_by_material()
        final_stock = self.final_stock_map()
        candidates = [
            job
            for job in self.jobs
            if job.active
            and open_totals.get(job.material, 0.0) <= EPSILON
            and final_stock.get(job.material, 0.0) > EPSILON
        ]
        candidates.sort(key=lambda job: (job.end_idx, job.start_idx, job.total_qty), reverse=True)
        for job in candidates:
            if self.can_remove_job_without_breaking(job):
                self.remove_job(job)
                return True
        return False

    def run_single_trim_pass(self) -> bool:
        open_totals = self.open_totals_by_material()
        final_stock = self.final_stock_map()
        candidates = [
            job
            for job in self.active_jobs()
            if open_totals.get(job.material, 0.0) <= EPSILON
            and final_stock.get(job.material, 0.0) > EPSILON
            and (job.end_idx - job.start_idx + 1) > self.min_run_days
        ]
        candidates.sort(key=lambda job: (job.end_idx, job.total_qty), reverse=True)
        for job in candidates:
            max_trim_days = (job.end_idx - job.start_idx + 1) - self.min_run_days
            for trim_days in range(max_trim_days, 0, -1):
                if self.can_trim_job_tail(job, trim_days):
                    self.trim_job_tail(job, trim_days)
                    return True
        return False

    def run_single_swap_pass(self) -> bool:
        open_rows = self.compute_open_shortages()
        if not open_rows:
            return False
        open_totals, unmet_counts = self.shortage_stats_by_material(open_rows)
        open_rows.sort(
            key=lambda row: self.closure_priority(row[0], row[3], open_totals, unmet_counts) + (row[2],)
        )
        for material, period_label, deadline_idx, shortage in open_rows:
            if self.try_swap_for_shortage(material, period_label, deadline_idx, shortage):
                return True
        return False

    def run_single_pair_swap_pass(self) -> bool:
        open_rows = self.compute_open_shortages()
        if not open_rows:
            return False
        open_totals, unmet_counts = self.shortage_stats_by_material(open_rows)
        end_stock_map = self.final_stock_map()
        open_rows = [row for row in open_rows if end_stock_map.get(row[0], 0.0) > EPSILON]
        open_rows.sort(
            key=lambda row: self.closure_priority(row[0], row[3], open_totals, unmet_counts) + (row[2],)
        )
        for material, period_label, deadline_idx, shortage in open_rows:
            if self.try_pair_swap_for_shortage(material, period_label, deadline_idx, shortage):
                return True
        return False

    def try_swap_for_shortage(
        self, material: str, period_label: str, deadline_idx: int, shortage: float
    ) -> bool:
        routes = self.routes_by_material.get(material, [])
        if not routes:
            return False
        jobs_by_line: defaultdict[tuple[str, str, str], list[Job]] = defaultdict(list)
        for job in self.active_jobs():
            jobs_by_line[(job.fabrika, job.firin, job.hat)].append(job)
        for job_list in jobs_by_line.values():
            job_list.sort(key=lambda job: job.start_idx)

        candidates: list[tuple[float, int, int, int, Job, RouteOption]] = []
        for route in routes:
            for job in jobs_by_line.get(route.line_key, []):
                if job.start_idx < route.start_idx or job.end_idx > min(route.end_idx, deadline_idx):
                    continue
                if job.material == material:
                    continue
                recipient_qty = route.first_qty + max(0, job.end_idx - job.start_idx) * route.other_qty
                if recipient_qty <= EPSILON:
                    continue
                if not self.can_remove_job_without_breaking(job):
                    continue
                candidates.append(
                    (
                        -min(shortage, recipient_qty),
                        self.material_alt_lines.get(job.material, 10**9),
                        job.start_idx,
                        job.job_id,
                        job,
                        route,
                    )
                )
        candidates.sort()
        for _, _, _, _, donor_job, route in candidates:
            if self.swap_job_to_material(donor_job, route, period_label):
                return True
        return False

    def try_pair_swap_for_shortage(
        self, material: str, period_label: str, deadline_idx: int, shortage: float
    ) -> bool:
        late_jobs = [
            job
            for job in self.active_jobs()
            if job.material == material and job.start_idx > deadline_idx
        ]
        if not late_jobs:
            return False

        jobs_by_line: defaultdict[tuple[str, str, str], list[Job]] = defaultdict(list)
        for job in self.active_jobs():
            jobs_by_line[(job.fabrika, job.firin, job.hat)].append(job)
        for job_list in jobs_by_line.values():
            job_list.sort(key=lambda job: job.start_idx)

        for late_job in sorted(late_jobs, key=lambda job: job.start_idx):
            late_line = (late_job.fabrika, late_job.firin, late_job.hat)
            for donor_jobs in jobs_by_line.values():
                for donor_job in donor_jobs:
                    if donor_job.end_idx > deadline_idx:
                        continue
                    if donor_job.material == material:
                        continue
                    donor_line = (donor_job.fabrika, donor_job.firin, donor_job.hat)
                    route_for_target = self.find_route_covering_slot(
                        material, donor_line, donor_job.start_idx, donor_job.end_idx
                    )
                    if route_for_target is None:
                        continue
                    route_for_donor = self.find_route_covering_slot(
                        donor_job.material, late_line, late_job.start_idx, late_job.end_idx
                    )
                    if route_for_donor is None:
                        continue
                    if self.can_pair_swap_jobs(donor_job, late_job, route_for_target, route_for_donor):
                        self.apply_pair_swap(
                            donor_job,
                            late_job,
                            route_for_target,
                            route_for_donor,
                            f"{period_label}:pair-swap",
                        )
                        return True
        return False

    def can_remove_job_without_breaking(self, job: Job) -> bool:
        if not job.active:
            return False
        daily_quantities = self.job_daily_quantities(job)
        period_demands = self.material_periods[job.material]
        for period_idx, demand_row in enumerate(period_demands):
            if demand_row.deadline_idx < job.start_idx:
                continue
            overlap_end = min(job.end_idx, demand_row.deadline_idx)
            removed_by_deadline = 0.0
            if overlap_end >= job.start_idx:
                removed_by_deadline = sum(daily_quantities[: overlap_end - job.start_idx + 1])
            produced = self.produced_until(job.material, demand_row.deadline_idx)
            required = self.material_cumulative_net[job.material][period_idx]
            if produced - removed_by_deadline < required - EPSILON:
                return False
        return True

    def remove_job(self, job: Job) -> None:
        if not job.active:
            return
        line_key = (job.fabrika, job.firin, job.hat)
        occupancy = self.occupancy[line_key]
        daily_quantities = self.job_daily_quantities(job)
        for offset, day_idx in enumerate(range(job.start_idx, job.end_idx + 1)):
            qty = daily_quantities[offset]
            if occupancy[day_idx] == job.job_id:
                occupancy[day_idx] = None
            self._adjust_material_daily_unit(job.material, day_idx, -qty)
            self.material_daily_lots[job.material][day_idx] = [
                (job_id, lot_qty)
                for job_id, lot_qty in self.material_daily_lots[job.material][day_idx]
                if job_id != job.job_id
            ]
        job.active = False

    def can_trim_job_tail(self, job: Job, trim_days: int) -> bool:
        if not job.active or trim_days <= 0:
            return False
        current_days = job.end_idx - job.start_idx + 1
        if current_days - trim_days < self.min_run_days:
            return False
        trim_start_idx = job.end_idx - trim_days + 1
        daily_quantities = self.job_daily_quantities(job)
        period_demands = self.material_periods[job.material]
        for period_idx, demand_row in enumerate(period_demands):
            if demand_row.deadline_idx < trim_start_idx:
                continue
            overlap_start = trim_start_idx
            overlap_end = min(job.end_idx, demand_row.deadline_idx)
            removed_by_deadline = 0.0
            if overlap_end >= overlap_start:
                start_offset = overlap_start - job.start_idx
                end_offset = overlap_end - job.start_idx
                removed_by_deadline = sum(daily_quantities[start_offset : end_offset + 1])
            produced = self.produced_until(job.material, demand_row.deadline_idx)
            required = self.material_cumulative_net[job.material][period_idx]
            if produced - removed_by_deadline < required - EPSILON:
                return False
        return True

    def trim_job_tail(self, job: Job, trim_days: int) -> None:
        trim_start_idx = job.end_idx - trim_days + 1
        line_key = (job.fabrika, job.firin, job.hat)
        occupancy = self.occupancy[line_key]
        for day_idx in range(trim_start_idx, job.end_idx + 1):
            if occupancy[day_idx] == job.job_id:
                occupancy[day_idx] = None
            self._adjust_material_daily_unit(job.material, day_idx, -job.other_qty)
            self.material_daily_lots[job.material][day_idx] = [
                (job_id, lot_qty)
                for job_id, lot_qty in self.material_daily_lots[job.material][day_idx]
                if job_id != job.job_id
            ]
        job.end_idx = trim_start_idx - 1
        kept_days = job.end_idx - job.start_idx + 1
        job.total_qty = job.first_qty + max(0, kept_days - 1) * job.other_qty
        job.total_ton = kept_days * job.daily_ton

    def final_stock_map(self) -> dict[str, float]:
        result: dict[str, float] = {}
        shortages = self.compute_open_shortages()
        shortage_by_material: defaultdict[str, float] = defaultdict(float)
        for material, _, _, shortage in shortages:
            shortage_by_material[material] += shortage
        for material in self.material_periods:
            total_need = self.material_cumulative_net[material][-1]
            produced = self.produced_total(material)
            final_stock = max(0.0, produced - total_need)
            if final_stock > EPSILON or shortage_by_material.get(material, 0.0) > EPSILON:
                result[material] = final_stock
        return result

    def find_route_covering_slot(
        self, material: str, line_key: tuple[str, str, str], start_idx: int, end_idx: int
    ) -> RouteOption | None:
        for route in self.routes_by_material.get(material, []):
            if route.line_key != line_key:
                continue
            if route.start_idx <= start_idx and route.end_idx >= end_idx:
                return route
        return None

    def material_feasible_with_deltas(
        self, material: str, deltas: dict[int, float]
    ) -> bool:
        running_delta = 0.0
        delta_by_idx = defaultdict(float, deltas)
        period_idx = 0
        for day_idx in range(len(self.dates)):
            running_delta += delta_by_idx.get(day_idx, 0.0)
            if period_idx >= len(self.material_periods[material]):
                continue
            deadline_idx = self.material_periods[material][period_idx].deadline_idx
            if day_idx == deadline_idx:
                produced = self.produced_until(material, deadline_idx) + running_delta
                required = self.material_cumulative_net[material][period_idx]
                if produced < required - EPSILON:
                    return False
                period_idx += 1
        return True

    def can_pair_swap_jobs(
        self,
        donor_job: Job,
        late_job: Job,
        route_for_target: RouteOption,
        route_for_donor: RouteOption,
    ) -> bool:
        donor_old = self.job_daily_quantities(donor_job)
        target_old = self.job_daily_quantities(late_job)
        donor_new = [route_for_target.first_qty] + [route_for_target.other_qty] * (len(donor_old) - 1)
        target_new = [route_for_donor.first_qty] + [route_for_donor.other_qty] * (len(target_old) - 1)

        deltas: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
        for offset, day_idx in enumerate(range(donor_job.start_idx, donor_job.end_idx + 1)):
            deltas[donor_job.material][day_idx] -= donor_old[offset]
            deltas[late_job.material][day_idx] += donor_new[offset]
        for offset, day_idx in enumerate(range(late_job.start_idx, late_job.end_idx + 1)):
            deltas[late_job.material][day_idx] -= target_old[offset]
            deltas[donor_job.material][day_idx] += target_new[offset]

        affected = {donor_job.material, late_job.material}
        return all(self.material_feasible_with_deltas(material, deltas[material]) for material in affected)

    def rewrite_job_material(
        self, job: Job, new_material: str, route: RouteOption, note: str
    ) -> None:
        old_material = job.material
        old_daily = self.job_daily_quantities(job)
        new_daily = [route.first_qty] + [route.other_qty] * (len(old_daily) - 1)

        for offset, day_idx in enumerate(range(job.start_idx, job.end_idx + 1)):
            old_qty = old_daily[offset]
            self._adjust_material_daily_unit(old_material, day_idx, -old_qty)
            self.material_daily_lots[old_material][day_idx] = [
                (job_id, qty)
                for job_id, qty in self.material_daily_lots[old_material][day_idx]
                if job_id != job.job_id
            ]

        for offset, day_idx in enumerate(range(job.start_idx, job.end_idx + 1)):
            qty = new_daily[offset]
            self._adjust_material_daily_unit(new_material, day_idx, qty)
            self.material_daily_lots[new_material][day_idx].append((job.job_id, qty))

        job.material = new_material
        job.first_qty = route.first_qty
        job.other_qty = route.other_qty
        job.daily_ton = route.daily_ton
        job.total_qty = sum(new_daily)
        job.total_ton = len(new_daily) * route.daily_ton
        job.note = note

    def apply_pair_swap(
        self,
        donor_job: Job,
        late_job: Job,
        route_for_target: RouteOption,
        route_for_donor: RouteOption,
        note: str,
    ) -> None:
        donor_material = donor_job.material
        target_material = late_job.material
        self.rewrite_job_material(donor_job, target_material, route_for_target, note)
        self.rewrite_job_material(late_job, donor_material, route_for_donor, note)

    def job_daily_quantities(self, job: Job) -> list[float]:
        quantities = [job.first_qty]
        for _ in range(job.start_idx + 1, job.end_idx + 1):
            quantities.append(job.other_qty)
        return quantities

    def swap_job_to_material(self, donor_job: Job, route: RouteOption, period_label: str) -> bool:
        line_key = (donor_job.fabrika, donor_job.firin, donor_job.hat)
        if line_key != route.line_key:
            return False
        donor_daily = self.job_daily_quantities(donor_job)
        recipient_daily = [route.first_qty]
        for _ in range(donor_job.start_idx + 1, donor_job.end_idx + 1):
            recipient_daily.append(route.other_qty)
        if len(donor_daily) != len(recipient_daily):
            return False

        for offset, day_idx in enumerate(range(donor_job.start_idx, donor_job.end_idx + 1)):
            donor_qty = donor_daily[offset]
            self._adjust_material_daily_unit(donor_job.material, day_idx, -donor_qty)
            self.material_daily_lots[donor_job.material][day_idx] = [
                (job_id, qty)
                for job_id, qty in self.material_daily_lots[donor_job.material][day_idx]
                if job_id != donor_job.job_id
            ]

        new_material = route.material
        for offset, day_idx in enumerate(range(donor_job.start_idx, donor_job.end_idx + 1)):
            qty = recipient_daily[offset]
            self._adjust_material_daily_unit(new_material, day_idx, qty)
            self.material_daily_lots[new_material][day_idx].append((donor_job.job_id, qty))

        donor_job.material = new_material
        donor_job.first_qty = route.first_qty
        donor_job.other_qty = route.other_qty
        donor_job.daily_ton = route.daily_ton
        donor_job.total_qty = sum(recipient_daily)
        donor_job.total_ton = len(recipient_daily) * route.daily_ton
        donor_job.note = f"{period_label}:swap"
        return True

    def refresh_final_exceptions(self) -> None:
        self.exceptions = []
        for material, period_label, deadline_idx, shortage in self.compute_open_shortages():
            self.exceptions.append(
                ExceptionRow(
                    exception_type="UNMET_DEMAND",
                    material=material,
                    period=period_label,
                    deadline=self.dates[deadline_idx].isoformat(),
                    open_qty=shortage,
                    detail="Planlama ve iyileştirme adımlarından sonra da talebin bir kısmı açık kaldı.",
                )
            )
            if not self.build_candidates(material, deadline_idx):
                self.exceptions.append(
                    ExceptionRow(
                        exception_type="NO_CANDIDATE",
                        material=material,
                        period=period_label,
                        deadline=self.dates[deadline_idx].isoformat(),
                        open_qty=shortage,
                        detail="Nihai planda son tarihten önce uygun, kesintisiz ve boş bir rota aralığı bulunamadı.",
                    )
                )

    def schedule_material_shortage(
        self,
        material: str,
        period_label: str,
        deadline_idx: int,
        shortage: float,
        record_failures: bool = True,
    ) -> None:
        self.schedule_material_shortage_limited(
            material,
            period_label,
            deadline_idx,
            shortage,
            record_failures=record_failures,
        )

    def schedule_material_shortage_limited(
        self,
        material: str,
        period_label: str,
        deadline_idx: int,
        shortage: float,
        allowed_lines: set[tuple[str, str, str]] | None = None,
        window_start: int | None = None,
        window_end: int | None = None,
        record_failures: bool = True,
    ) -> None:
        attempts = 0
        while shortage > EPSILON:
            attempts += 1
            if attempts > 200:
                if record_failures:
                    self.exceptions.append(
                        ExceptionRow(
                            exception_type="SCHEDULER_GUARD",
                            material=material,
                            period=period_label,
                            deadline=self.dates[deadline_idx].isoformat(),
                            open_qty=shortage,
                            detail="Kalan miktar planlanmaya çalışılırken güvenlik sınırına ulaşıldı; sonsuz döngü riski nedeniyle işlem durduruldu.",
                        )
                    )
                return

            candidates = self.build_candidates(
                material,
                deadline_idx,
                allowed_lines=allowed_lines,
                window_start=window_start,
                window_end=window_end,
            )
            if not candidates:
                if record_failures:
                    self.exceptions.append(
                        ExceptionRow(
                            exception_type="NO_CANDIDATE",
                            material=material,
                            period=period_label,
                            deadline=self.dates[deadline_idx].isoformat(),
                            open_qty=shortage,
                            detail="Son tarihten önce uygun, kesintisiz ve boş bir rota aralığı bulunamadı.",
                        )
                    )
                return

            single = self.pick_single_line_candidate(candidates, shortage)
            if single is not None:
                candidate, days = single
                produced = self.apply_candidate(candidate, days, period_label)
                shortage -= produced
                continue

            produced = self.apply_parallel_batch(candidates, shortage, period_label)
            if produced <= EPSILON:
                if record_failures:
                    self.exceptions.append(
                        ExceptionRow(
                            exception_type="NO_PROGRESS",
                            material=material,
                            period=period_label,
                            deadline=self.dates[deadline_idx].isoformat(),
                            open_qty=shortage,
                            detail="Uygun adaylar bulundu ancak kuralları sağlayan geçerli bir üretim bloğu yerleştirilemedi.",
                        )
                    )
                return
            shortage -= produced

    def build_candidates(
        self,
        material: str,
        deadline_idx: int,
        allowed_lines: set[tuple[str, str, str]] | None = None,
        window_start: int | None = None,
        window_end: int | None = None,
    ) -> list[Candidate]:
        output: list[Candidate] = []
        routes = self.routes_by_material.get(material, [])
        for route in routes:
            if allowed_lines is not None and route.line_key not in allowed_lines:
                continue
            scan_start = route.start_idx
            scan_end = min(route.end_idx, deadline_idx)
            if window_start is not None:
                scan_start = max(scan_start, window_start)
            if window_end is not None:
                scan_end = min(scan_end, window_end)
            if scan_end < scan_start:
                continue
            base_open = self.base_open[route.line_key]
            occupancy = self.occupancy[route.line_key]
            current_start: int | None = None
            for idx in range(scan_start, scan_end + 1):
                if base_open[idx] and occupancy[idx] is None:
                    if current_start is None:
                        current_start = idx
                else:
                    self.flush_candidate_segment(output, route, current_start, idx - 1)
                    current_start = None
            self.flush_candidate_segment(output, route, current_start, scan_end)
        return output

    def flush_candidate_segment(
        self,
        output: list[Candidate],
        route: RouteOption,
        start_idx: int | None,
        end_idx: int,
    ) -> None:
        if start_idx is None or end_idx < start_idx:
            return
        length = end_idx - start_idx + 1
        continuation_job_id: int | None = None
        line_occ = self.occupancy[route.line_key]
        if start_idx > 0:
            prev_job_id = line_occ[start_idx - 1]
            if prev_job_id is not None:
                prev_job = self.jobs_by_id[prev_job_id]
                if (
                    prev_job.material == route.material
                    and prev_job.fabrika == route.line_key[0]
                    and prev_job.firin == route.line_key[1]
                    and prev_job.hat == route.line_key[2]
                    and math.isclose(prev_job.other_qty, route.other_qty, rel_tol=0.0, abs_tol=EPSILON)
                    and math.isclose(prev_job.daily_ton, route.daily_ton, rel_tol=0.0, abs_tol=EPSILON)
                    and prev_job.end_idx == start_idx - 1
                ):
                    continuation_job_id = prev_job_id
        candidate = Candidate(
            route=route,
            start_idx=start_idx,
            end_idx=end_idx,
            length=length,
            min_run_days=self.min_run_days,
            continuation_job_id=continuation_job_id,
        )
        if candidate.length >= candidate.min_days:
            output.append(candidate)

    def pick_single_line_candidate(
        self, candidates: list[Candidate], shortage: float
    ) -> tuple[Candidate, int] | None:
        best_rank: tuple[int, int, int, float, float, str, str, str] | None = None
        best_choice: tuple[Candidate, int] | None = None
        for candidate in candidates:
            if candidate.continuation_job_id is None and not self.can_add_start_in_month(
                candidate.route.line_key,
                candidate.start_idx,
            ):
                continue
            safe_days_total = self.max_parallel_safe_days(candidate)
            if safe_days_total < candidate.min_days:
                continue
            safe_max_qty = candidate.output_for_days(safe_days_total)
            if safe_max_qty + EPSILON < shortage:
                continue
            target_qty = self.desired_qty_for_candidate(candidate.route.material, shortage, candidate)
            days = self.min_days_for_target(candidate, target_qty)
            if days is None or days > safe_days_total:
                days = self.min_days_for_target(candidate, shortage)
                if days is None or days > safe_days_total:
                    continue
            days = self.max_parallel_safe_days(candidate, days)
            if days < candidate.min_days:
                continue
            produced = candidate.output_for_days(days)
            ranking = (
                -int(candidate.continuation_job_id is not None),
                candidate.start_idx,
                days,
                abs(produced - target_qty),
                -(candidate.route.other_qty if candidate.continuation_job_id is not None else candidate.route.first_qty),
                candidate.route.line_key[0],
                candidate.route.line_key[1],
                candidate.route.line_key[2],
            )
            if best_rank is None or ranking < best_rank:
                best_rank = ranking
                best_choice = (candidate, days)
        return best_choice

    def plan_score_scalar(self) -> float:
        fully_met, neg_total_open, neg_misplaced_stock, utilization_score = self.plan_score()
        return (
            fully_met * 1_000_000.0
            + neg_total_open
            + neg_misplaced_stock * 0.5
            + utilization_score * 0.01
        )

    def min_days_for_target(self, candidate: Candidate, target: float) -> int | None:
        if target <= EPSILON:
            return candidate.min_days
        other = candidate.route.other_qty
        if candidate.continuation_job_id is not None:
            if other <= EPSILON:
                return None
            return max(candidate.min_days, math.ceil(target / other - EPSILON))
        if other <= EPSILON:
            if candidate.route.first_qty + EPSILON >= target:
                return candidate.min_days
            return None
        if target <= candidate.output_for_days(candidate.min_days) + EPSILON:
            return candidate.min_days
        days = math.ceil((target - candidate.route.first_qty) / other + 1 - EPSILON)
        return max(candidate.min_days, days)

    def max_days_for_qty_cap(self, candidate: Candidate, qty_cap: float) -> int:
        if qty_cap <= EPSILON:
            return 0
        if candidate.continuation_job_id is not None:
            other = candidate.route.other_qty
            if other <= EPSILON:
                return 0
            return min(candidate.length, max(0, int(math.floor(qty_cap / other + EPSILON))))
        first = candidate.route.first_qty
        other = candidate.route.other_qty
        if first > qty_cap + EPSILON:
            return 0
        if other <= EPSILON:
            return min(candidate.length, 1)
        max_days = 1 + int(math.floor((qty_cap - first) / other + EPSILON))
        return min(candidate.length, max(1, max_days))

    def desired_qty_for_candidate(self, material: str, shortage: float, candidate: Candidate) -> float:
        remaining_need = self.remaining_total_need(material)
        if remaining_need <= EPSILON:
            return shortage

        if candidate.continuation_job_id is not None:
            extra_buffer = candidate.route.other_qty
            target = min(candidate.max_qty, remaining_need, shortage + extra_buffer)
            return max(shortage, target)
        extra_buffer = 0.0
        if (
            self.min_run_days <= 1
            and candidate.route.other_qty > candidate.route.first_qty + EPSILON
        ):
            # When min run is 1 day, repeatedly starting new jobs can overuse low-output first days.
            # If future need exists, prefer a slightly larger block to reduce fragmentation.
            extra_buffer = candidate.route.other_qty - candidate.route.first_qty
        target = min(candidate.max_qty, remaining_need, shortage + extra_buffer)
        return max(shortage, target)

    def active_material_lines_on_day(self, material: str, day_idx: int) -> set[tuple[str, str, str]]:
        line_keys: set[tuple[str, str, str]] = set()
        for job_id, _ in self.material_daily_lots[material][day_idx]:
            if job_id is None:
                continue
            job = self.jobs_by_id.get(job_id)
            if job is None or not job.active:
                continue
            line_keys.add((job.fabrika, job.firin, job.hat))
        return line_keys

    def max_parallel_safe_days(self, candidate: Candidate, day_cap: int | None = None) -> int:
        max_days = candidate.length if day_cap is None else min(candidate.length, day_cap)
        if max_days <= 0:
            return 0
        material = candidate.route.material
        line_key = candidate.route.line_key
        safe_days = 0
        for day_idx in range(candidate.start_idx, candidate.start_idx + max_days):
            if not self.base_open[line_key][day_idx]:
                break
            active_lines = self.active_material_lines_on_day(material, day_idx)
            if line_key not in active_lines and len(active_lines) >= MAX_PARALLEL_LINES_PER_MATERIAL:
                break
            safe_days += 1
        return safe_days

    def apply_parallel_batch(
        self, candidates: list[Candidate], shortage: float, period_label: str
    ) -> float:
        best_by_line: dict[tuple[str, str, str], Candidate] = {}
        for candidate in candidates:
            existing = best_by_line.get(candidate.route.line_key)
            if existing is None or self.parallel_candidate_rank(candidate) < self.parallel_candidate_rank(existing):
                best_by_line[candidate.route.line_key] = candidate
        line_candidates = sorted(best_by_line.values(), key=self.parallel_candidate_rank)
        if not line_candidates:
            return 0.0

        selected: list[Candidate] = []
        capacity = 0.0
        for candidate in line_candidates:
            if candidate.continuation_job_id is None and not self.can_add_start_in_month(
                candidate.route.line_key,
                candidate.start_idx,
            ):
                continue
            safe_days = self.max_parallel_safe_days(candidate)
            if safe_days < candidate.min_days:
                continue
            safe_max_qty = candidate.output_for_days(safe_days)
            selected.append(candidate)
            capacity += safe_max_qty
            if capacity + EPSILON >= shortage or len(selected) >= MAX_PARALLEL_LINES_PER_MATERIAL:
                break

        produced_batch = 0.0
        maxes = [candidate.output_for_days(self.max_parallel_safe_days(candidate)) for candidate in selected]
        for idx, candidate in enumerate(selected):
            remaining = shortage - produced_batch
            if remaining <= EPSILON:
                break
            tail_capacity = sum(maxes[idx + 1 :])
            target = remaining if idx == len(selected) - 1 else max(0.0, remaining - tail_capacity)
            if target <= EPSILON:
                continue
            target = max(target, self.desired_qty_for_candidate(candidate.route.material, target, candidate))
            target = min(target, candidate.max_qty)
            days = self.min_days_for_target(candidate, target)
            if days is None or days > candidate.length:
                days = candidate.length
            days = self.max_parallel_safe_days(candidate, days)
            if days < candidate.min_days:
                continue
            if candidate.continuation_job_id is None and not self.can_add_start_in_month(
                candidate.route.line_key,
                candidate.start_idx,
            ):
                continue
            produced_batch += self.apply_candidate(candidate, days, f"{period_label}:parallel")
        return produced_batch

    def parallel_candidate_rank(self, candidate: Candidate) -> tuple[float, int, int]:
        return (-candidate.max_qty, candidate.start_idx, candidate.length)

    def apply_candidate(self, candidate: Candidate, days: int, note: str) -> float:
        line_key = candidate.route.line_key
        occupancy = self.occupancy[line_key]
        produced = candidate.output_for_days(days)
        if candidate.continuation_job_id is not None:
            job = self.jobs_by_id[candidate.continuation_job_id]
            append_start = job.end_idx + 1
            append_end = append_start + days - 1
            if append_start != candidate.start_idx:
                raise RuntimeError("Continuation segment does not start immediately after the previous job.")
            for idx in range(append_start, append_end + 1):
                if not self.base_open[line_key][idx]:
                    raise RuntimeError("Attempted to assign a job to a closed line day.")
                active_lines = self.active_material_lines_on_day(job.material, idx)
                if line_key not in active_lines and len(active_lines) >= MAX_PARALLEL_LINES_PER_MATERIAL:
                    raise RuntimeError(
                        "Attempted to exceed max parallel lines for the same material on a day."
                    )
                occupancy[idx] = job.job_id
                self._adjust_material_daily_unit(job.material, idx, candidate.route.other_qty)
                self.material_daily_lots[job.material][idx].append((job.job_id, candidate.route.other_qty))
            job.end_idx = append_end
            job.total_qty += produced
            job.total_ton += days * candidate.route.daily_ton
            job.note = note
            return produced

        start_idx = candidate.start_idx
        end_idx = start_idx + days - 1
        if not self.can_add_start_in_month(line_key, start_idx):
            return 0.0
        job_id = len(self.jobs) + 1
        for idx in range(start_idx, end_idx + 1):
            if not self.base_open[line_key][idx]:
                raise RuntimeError("Attempted to assign a job to a closed line day.")
            active_lines = self.active_material_lines_on_day(candidate.route.material, idx)
            if line_key not in active_lines and len(active_lines) >= MAX_PARALLEL_LINES_PER_MATERIAL:
                raise RuntimeError("Attempted to exceed max parallel lines for the same material on a day.")
            if occupancy[idx] is not None:
                raise RuntimeError("Attempted to assign a job to an occupied line day.")
            occupancy[idx] = job_id
            daily_qty = candidate.route.first_qty if idx == start_idx else candidate.route.other_qty
            self._adjust_material_daily_unit(candidate.route.material, idx, daily_qty)
            self.material_daily_lots[candidate.route.material][idx].append((job_id, daily_qty))
        job = Job(
            job_id=job_id,
            material=candidate.route.material,
            fabrika=line_key[0],
            firin=line_key[1],
            hat=line_key[2],
            start_idx=start_idx,
            end_idx=end_idx,
            first_qty=candidate.route.first_qty,
            other_qty=candidate.route.other_qty,
            daily_ton=candidate.route.daily_ton,
            total_qty=produced,
            total_ton=days * candidate.route.daily_ton,
            note=note,
        )
        self.jobs.append(job)
        self.jobs_by_id[job_id] = job
        return produced

    def material_total_demands(self) -> dict[str, float]:
        return {
            material: sum(period.demand for period in periods)
            for material, periods in self.material_periods.items()
        }

    def collect_used_line_month_metrics(
        self,
    ) -> tuple[dict[tuple[str, str, str, str], float], dict[tuple[str, str, str, str], int]]:
        used_ton: defaultdict[tuple[str, str, str, str], float] = defaultdict(float)
        used_days: defaultdict[tuple[str, str, str, str], int] = defaultdict(int)
        for line_key, daily_jobs in self.occupancy.items():
            seen_by_month: defaultdict[str, set[int]] = defaultdict(set)
            for idx, job_id in enumerate(daily_jobs):
                if job_id is None:
                    continue
                key = (month_key(self.dates[idx]), line_key[0], line_key[1], line_key[2])
                seen_by_month[key[0]].add(idx)
                job = self.jobs_by_id[job_id]
                used_ton[key] += job.daily_ton
            for ay, idxs in seen_by_month.items():
                key = (ay, line_key[0], line_key[1], line_key[2])
                used_days[key] = len(idxs)
        return dict(used_ton), dict(used_days)

    def capacity_utilization_score(self) -> float:
        if not self.theoretical_line_month_rows:
            return sum(job.total_ton for job in self.active_jobs())
        used_ton, _used_days = self.collect_used_line_month_metrics()
        score = 0.0
        for ay, fabrika, firin, hat, theoretical_ton, _theoretical_days in self.theoretical_line_month_rows:
            if theoretical_ton <= EPSILON:
                continue
            score += used_ton.get((ay, fabrika, firin, hat), 0.0) / theoretical_ton
        return score

    def find_open_gaps(self) -> list[tuple[tuple[str, str, str], int, int]]:
        gaps: list[tuple[tuple[str, str, str], int, int]] = []
        for line_key in sorted(self.lines):
            occ = self.occupancy[line_key]
            open_days = self.base_open[line_key]
            idx = 0
            while idx < len(self.dates):
                if not open_days[idx] or occ[idx] is not None:
                    idx += 1
                    continue
                start_idx = idx
                while idx < len(self.dates) and open_days[idx] and occ[idx] is None:
                    idx += 1
                gaps.append((line_key, start_idx, idx - 1))
        return gaps

    def find_internal_open_gaps(self) -> list[tuple[tuple[str, str, str], int, int]]:
        gaps: list[tuple[tuple[str, str, str], int, int]] = []
        jobs_by_line: defaultdict[tuple[str, str, str], list[tuple[int, int, int]]] = defaultdict(list)
        for job in self.active_jobs():
            line_key = (job.fabrika, job.firin, job.hat)
            jobs_by_line[line_key].append((job.start_idx, job.end_idx, job.job_id))

        for line_key in sorted(self.lines):
            ranges = jobs_by_line.get(line_key, [])
            if len(ranges) < 2:
                continue
            ranges.sort(key=lambda item: (item[0], item[1], item[2]))
            _, current_end, _ = ranges[0]
            for next_start, next_end, _next_job_id in ranges[1:]:
                if next_start <= current_end + 1:
                    if next_end > current_end:
                        current_end = next_end
                    continue
                gap_start = current_end + 1
                gap_end = next_start - 1
                if self.has_open_unoccupied_day(line_key, gap_start, gap_end):
                    gaps.append((line_key, gap_start, gap_end))
                current_end = next_end
        return gaps

    def has_open_unoccupied_day(
        self,
        line_key: tuple[str, str, str],
        start_idx: int,
        end_idx: int,
    ) -> bool:
        if end_idx < start_idx:
            return False
        open_days = self.base_open[line_key]
        occ = self.occupancy[line_key]
        for day_idx in range(start_idx, end_idx + 1):
            if open_days[day_idx] and occ[day_idx] is None:
                return True
        return False

    def iter_open_unoccupied_segments(
        self,
        line_key: tuple[str, str, str],
        start_idx: int,
        end_idx: int,
    ) -> list[tuple[int, int]]:
        if end_idx < start_idx:
            return []
        open_days = self.base_open[line_key]
        occ = self.occupancy[line_key]
        segments: list[tuple[int, int]] = []
        day_idx = start_idx
        while day_idx <= end_idx:
            if not open_days[day_idx] or occ[day_idx] is not None:
                day_idx += 1
                continue
            segment_start = day_idx
            while day_idx <= end_idx and open_days[day_idx] and occ[day_idx] is None:
                day_idx += 1
            segments.append((segment_start, day_idx - 1))
        return segments

    def reflow_job_window(self, job: Job, new_start_idx: int, new_end_idx: int, note: str) -> bool:
        if not job.active or new_end_idx < new_start_idx:
            return False
        line_key = (job.fabrika, job.firin, job.hat)
        route = self.find_route_covering_slot(job.material, line_key, new_start_idx, new_end_idx)
        if route is None:
            return False
        old_start_month = month_key(self.dates[job.start_idx])
        new_start_month = month_key(self.dates[new_start_idx])
        if old_start_month != new_start_month and not self.can_add_start_in_month(
            line_key,
            new_start_idx,
            exclude_job_id=job.job_id,
        ):
            return False

        # Validate destination first so the move is atomic and cannot partially erase a job.
        old_day_set = set(range(job.start_idx, job.end_idx + 1))
        for day_idx in range(new_start_idx, new_end_idx + 1):
            if not self.base_open[line_key][day_idx]:
                return False
            occ_id = self.occupancy[line_key][day_idx]
            if occ_id is not None and occ_id != job.job_id:
                return False
            active_lines = self.active_material_lines_on_day(job.material, day_idx)
            active_count_without_job = len(active_lines)
            if day_idx in old_day_set and line_key in active_lines:
                active_count_without_job -= 1
            if active_count_without_job + 1 > MAX_PARALLEL_LINES_PER_MATERIAL:
                return False

        old_days = range(job.start_idx, job.end_idx + 1)
        for offset, day_idx in enumerate(old_days):
            qty = job.first_qty if offset == 0 else job.other_qty
            self._adjust_material_daily_unit(job.material, day_idx, -qty)
            self.material_daily_lots[job.material][day_idx] = [
                (job_id, lot_qty)
                for job_id, lot_qty in self.material_daily_lots[job.material][day_idx]
                if job_id != job.job_id
            ]
            if self.occupancy[line_key][day_idx] == job.job_id:
                self.occupancy[line_key][day_idx] = None

        for day_idx in range(new_start_idx, new_end_idx + 1):
            self.occupancy[line_key][day_idx] = job.job_id
            qty = route.first_qty if day_idx == new_start_idx else route.other_qty
            self._adjust_material_daily_unit(job.material, day_idx, qty)
            self.material_daily_lots[job.material][day_idx].append((job.job_id, qty))

        job.start_idx = new_start_idx
        job.end_idx = new_end_idx
        job.first_qty = route.first_qty
        job.other_qty = route.other_qty
        job.daily_ton = route.daily_ton
        days = new_end_idx - new_start_idx + 1
        job.total_qty = route.first_qty + max(0, days - 1) * route.other_qty
        job.total_ton = days * route.daily_ton
        job.note = note
        return True

    def extend_adjacent_for_short_gap(
        self,
        line_key: tuple[str, str, str],
        gap_start: int,
        gap_end: int,
        demand_totals: dict[str, float],
    ) -> bool:
        occ = self.occupancy[line_key]
        candidates: list[tuple[float, int, Job, int, int]] = []
        prev_id = occ[gap_start - 1] if gap_start > 0 else None
        next_id = occ[gap_end + 1] if gap_end + 1 < len(self.dates) else None

        if prev_id is not None and prev_id in self.jobs_by_id:
            prev_job = self.jobs_by_id[prev_id]
            if prev_job.active and prev_job.end_idx == gap_start - 1:
                candidates.append((demand_totals.get(prev_job.material, 0.0), prev_job.job_id, prev_job, prev_job.start_idx, gap_end))
        if next_id is not None and next_id in self.jobs_by_id:
            next_job = self.jobs_by_id[next_id]
            if next_job.active and next_job.start_idx == gap_end + 1:
                candidates.append((demand_totals.get(next_job.material, 0.0), next_job.job_id, next_job, gap_start, next_job.end_idx))

        candidates.sort(key=lambda item: (item[0], -item[1]), reverse=True)
        for _, _, job, new_start, new_end in candidates:
            if self.reflow_job_window(job, new_start, new_end, "gap-fill:short-gap-extend"):
                return True
        return False

    def fill_line_gap_with_high_demand(
        self,
        line_key: tuple[str, str, str],
        gap_start: int,
        gap_end: int,
        ranked_materials: list[str],
    ) -> bool:
        gap_len = gap_end - gap_start + 1
        if gap_len < self.min_run_days:
            return False
        for material in ranked_materials:
            route = self.find_route_covering_slot(material, line_key, gap_start, gap_end)
            if route is None:
                continue
            if self.extend_existing_neighbor_if_same_material(line_key, gap_start, gap_end, material):
                return True
            continuation_job_id: int | None = None
            if gap_start > 0:
                prev_id = self.occupancy[line_key][gap_start - 1]
                if prev_id is not None and prev_id in self.jobs_by_id:
                    prev_job = self.jobs_by_id[prev_id]
                    if (
                        prev_job.active
                        and prev_job.material == material
                        and prev_job.end_idx == gap_start - 1
                        and math.isclose(prev_job.other_qty, route.other_qty, rel_tol=0.0, abs_tol=EPSILON)
                        and math.isclose(prev_job.daily_ton, route.daily_ton, rel_tol=0.0, abs_tol=EPSILON)
                    ):
                        continuation_job_id = prev_id

            candidate = Candidate(
                route=route,
                start_idx=gap_start,
                end_idx=gap_end,
                length=gap_len,
                min_run_days=self.min_run_days,
                continuation_job_id=continuation_job_id,
            )
            safe_days = self.max_parallel_safe_days(candidate, gap_len)
            if safe_days < candidate.min_days:
                continue
            produced = self.apply_candidate(candidate, safe_days, "gap-fill:high-demand-fill")
            if produced > EPSILON:
                return True
        return False

    def extend_existing_neighbor_if_same_material(
        self,
        line_key: tuple[str, str, str],
        gap_start: int,
        gap_end: int,
        material: str,
    ) -> bool:
        occ = self.occupancy[line_key]
        prev_job: Job | None = None
        next_job: Job | None = None

        if gap_start > 0:
            prev_id = occ[gap_start - 1]
            if prev_id is not None and prev_id in self.jobs_by_id:
                candidate = self.jobs_by_id[prev_id]
                if candidate.active and candidate.end_idx == gap_start - 1 and candidate.material == material:
                    prev_job = candidate

        if gap_end + 1 < len(self.dates):
            next_id = occ[gap_end + 1]
            if next_id is not None and next_id in self.jobs_by_id:
                candidate = self.jobs_by_id[next_id]
                if candidate.active and candidate.start_idx == gap_end + 1 and candidate.material == material:
                    next_job = candidate

        if prev_job is not None:
            if self.reflow_job_window(prev_job, prev_job.start_idx, gap_end, "gap-fill:neighbor-extend"):
                # If both sides are the same material and now contiguous, collapse to one job.
                if (
                    next_job is not None
                    and next_job.active
                    and next_job.start_idx == gap_end + 1
                    and prev_job.end_idx == next_job.start_idx - 1
                ):
                    merge_route = self.find_route_covering_slot(
                        prev_job.material,
                        line_key,
                        prev_job.start_idx,
                        next_job.end_idx,
                    )
                    if merge_route is None:
                        return True
                    merged_end = next_job.end_idx
                    self.remove_job(next_job)
                    if not self.reflow_job_window(prev_job, prev_job.start_idx, merged_end, "gap-fill:neighbor-merge"):
                        return False
                return True

        if next_job is not None:
            if self.reflow_job_window(next_job, gap_start, next_job.end_idx, "gap-fill:neighbor-extend"):
                return True

        return False

    def run_full_gap_fill_passes(self, max_passes: int = 3) -> tuple[int, int]:
        demand_totals = self.material_total_demands()
        ranked_materials = sorted(
            demand_totals,
            key=lambda material: (demand_totals[material], material),
            reverse=True,
        )
        filled_short = 0
        filled_long = 0
        for _ in range(max_passes):
            progress = False
            internal_gaps = self.find_internal_open_gaps()
            if not internal_gaps:
                break
            for line_key, gap_start, gap_end in internal_gaps:
                for segment_start, segment_end in self.iter_open_unoccupied_segments(
                    line_key,
                    gap_start,
                    gap_end,
                ):
                    gap_len = segment_end - segment_start + 1
                    if gap_len <= 0:
                        continue
                    if self.extend_adjacent_for_short_gap(
                        line_key,
                        segment_start,
                        segment_end,
                        demand_totals,
                    ):
                        if gap_len <= 2:
                            filled_short += gap_len
                        else:
                            filled_long += gap_len
                        progress = True
                        continue
                    if gap_len <= 2:
                        continue
                    if self.fill_line_gap_with_high_demand(
                        line_key,
                        segment_start,
                        segment_end,
                        ranked_materials,
                    ):
                        filled_long += gap_len
                        progress = True
            if not progress:
                break
        return filled_short, filled_long

    def run_internal_gap_close_passes(self, max_passes: int = 6) -> tuple[int, int, int]:
        filled_short, filled_long = self.run_full_gap_fill_passes(max_passes=max_passes)
        remaining = len(self.find_internal_open_gaps())
        return filled_short, filled_long, remaining

    def pick_residual_fill_candidate(
        self,
        line_key: tuple[str, str, str],
        segment_start: int,
        segment_end: int,
        demand_totals: dict[str, float],
    ) -> tuple[Candidate, int] | None:
        best_rank: tuple[int, float, float, str, int, int, int, int] | None = None
        best_choice: tuple[Candidate, int] | None = None
        for route in self.routes_by_line.get(line_key, []):
            start_idx = max(segment_start, route.start_idx)
            end_idx = min(segment_end, route.end_idx)
            if end_idx < start_idx:
                continue

            continuation_job_id: int | None = None
            if start_idx > 0:
                prev_job_id = self.occupancy[line_key][start_idx - 1]
                if prev_job_id is not None:
                    prev_job = self.jobs_by_id[prev_job_id]
                    if (
                        prev_job.material == route.material
                        and prev_job.fabrika == line_key[0]
                        and prev_job.firin == line_key[1]
                        and prev_job.hat == line_key[2]
                        and math.isclose(prev_job.other_qty, route.other_qty, rel_tol=0.0, abs_tol=EPSILON)
                        and math.isclose(prev_job.daily_ton, route.daily_ton, rel_tol=0.0, abs_tol=EPSILON)
                        and prev_job.end_idx == start_idx - 1
                    ):
                        continuation_job_id = prev_job_id

            candidate = Candidate(
                route=route,
                start_idx=start_idx,
                end_idx=end_idx,
                length=end_idx - start_idx + 1,
                min_run_days=self.min_run_days,
                continuation_job_id=continuation_job_id,
            )
            if candidate.length < candidate.min_days:
                continue
            if candidate.continuation_job_id is None and not self.can_add_start_in_month(
                line_key,
                candidate.start_idx,
            ):
                continue

            safe_days = self.max_parallel_safe_days(candidate, candidate.length)
            remaining_need = self.remaining_total_need(route.material)
            if remaining_need > EPSILON:
                safe_days = min(safe_days, self.max_days_for_qty_cap(candidate, remaining_need))
            if safe_days < candidate.min_days:
                continue

            ranking = (
                candidate.start_idx,
                -demand_totals.get(route.material, 0.0),
                -route.daily_ton,
                route.material,
                -safe_days,
                -candidate.length,
                route.start_idx,
                route.end_idx,
            )
            if best_rank is None or ranking < best_rank:
                best_rank = ranking
                best_choice = (candidate, safe_days)
        return best_choice

    def run_residual_capacity_fill_passes(self, max_passes: int = 3) -> tuple[int, int]:
        demand_totals = self.material_total_demands()
        filled_jobs = 0
        filled_days = 0
        for _ in range(max_passes):
            progress = False
            for line_key, gap_start, gap_end in self.find_open_gaps():
                cursor = gap_start
                while cursor <= gap_end:
                    while cursor <= gap_end and (
                        not self.base_open[line_key][cursor] or self.occupancy[line_key][cursor] is not None
                    ):
                        cursor += 1
                    if cursor > gap_end:
                        break
                    selected = self.pick_residual_fill_candidate(
                        line_key,
                        cursor,
                        gap_end,
                        demand_totals,
                    )
                    if selected is None:
                        break
                    candidate, days = selected
                    produced = self.apply_candidate(
                        candidate,
                        days,
                        "residual-fill:total-demand",
                    )
                    if produced <= EPSILON:
                        break
                    filled_jobs += 1
                    filled_days += days
                    progress = True
                    cursor = candidate.start_idx + days
            if not progress:
                break
        return filled_jobs, filled_days

    def persist_outputs(self) -> None:
        self.ensure_output_tables()
        self.clear_output_tables()
        self.write_jobs()
        self.write_parallel_product_range_summary()
        self.write_demand_stock()
        self.write_allocations()
        self.write_kpis()
        self.write_line_month_kpis()
        self.write_bottleneck_analysis()
        self.write_exceptions()
        self.validate_output_jobs_or_raise(self.prefix)
        self.conn.commit()

    def validate_output_jobs_or_raise(self, prefix: str | None = None, max_samples: int = 20) -> None:
        target_prefix = self.prefix if prefix is None else prefix
        jobs_table = f"{target_prefix}_Uretim_Isleri"
        cur = self.conn.cursor()
        table_exists = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
            (jobs_table,),
        ).fetchone()
        if table_exists is None:
            raise RuntimeError(f"Output validation failed: table [{jobs_table}] does not exist.")

        sample_issues, violation_counts = self.collect_output_validation_issues(
            target_prefix,
            max_samples=max_samples,
        )
        self.raise_validation_issues_or_return(jobs_table, sample_issues, violation_counts)

    def current_plan_job_rows(self) -> list[dict[str, Any]]:
        return [
            {
                "Is_ID": job.job_id,
                "Malzeme": job.material,
                "Fabrika": job.fabrika,
                "Firin": job.firin,
                "Hat": job.hat,
                "Baslangic_Tarihi": self.dates[job.start_idx].isoformat(),
                "Bitis_Tarihi": self.dates[job.end_idx].isoformat(),
            }
            for job in sorted(self.active_jobs(), key=lambda job: (job.start_idx, job.end_idx, job.job_id))
        ]

    def collect_current_plan_validation_issues(
        self,
        max_samples: int = 20,
    ) -> tuple[list[OutputValidationIssue], dict[str, int]]:
        return self.collect_output_validation_issues_from_rows(
            self.current_plan_job_rows(),
            max_samples=max_samples,
        )

    def validate_current_plan_or_raise(self, max_samples: int = 20) -> None:
        sample_issues, violation_counts = self.collect_current_plan_validation_issues(
            max_samples=max_samples,
        )
        self.raise_validation_issues_or_return(
            f"in-memory plan [{self.prefix}]",
            sample_issues,
            violation_counts,
        )

    def raise_validation_issues_or_return(
        self,
        label: str,
        sample_issues: list[OutputValidationIssue],
        violation_counts: dict[str, int],
    ) -> None:
        total_violations = sum(violation_counts.values())
        if total_violations <= 0:
            return

        summary = ", ".join(
            f"{code}={count}"
            for code, count in sorted(violation_counts.items())
        )
        lines = [
            f"Output validation failed for [{label}] with {total_violations} violation(s).",
            f"Breakdown: {summary}.",
            f"Sample (first {len(sample_issues)}):",
        ]
        for issue in sample_issues:
            job_text = "-" if issue.job_id is None else str(issue.job_id)
            lines.append(f"[{issue.code}] job={job_text} {issue.detail}")
        if total_violations > len(sample_issues):
            lines.append(f"... and {total_violations - len(sample_issues)} more violation(s).")
        raise RuntimeError("\n".join(lines))

    def collect_output_validation_issues(
        self,
        prefix: str,
        max_samples: int = 20,
    ) -> tuple[list[OutputValidationIssue], dict[str, int]]:
        jobs_table = f"{prefix}_Uretim_Isleri"
        rows = self.conn.cursor().execute(
            f"""
            SELECT
                Is_ID,
                Malzeme,
                Fabrika,
                Firin,
                Hat,
                Baslangic_Tarihi,
                Bitis_Tarihi
            FROM [{jobs_table}]
            ORDER BY Is_ID
            """
        ).fetchall()
        normalized_rows = [
            {
                "Is_ID": row["Is_ID"],
                "Malzeme": row["Malzeme"],
                "Fabrika": row["Fabrika"],
                "Firin": row["Firin"],
                "Hat": row["Hat"],
                "Baslangic_Tarihi": row["Baslangic_Tarihi"],
                "Bitis_Tarihi": row["Bitis_Tarihi"],
            }
            for row in rows
        ]
        return self.collect_output_validation_issues_from_rows(
            normalized_rows,
            max_samples=max_samples,
        )

    def collect_output_validation_issues_from_rows(
        self,
        rows: list[dict[str, Any]],
        max_samples: int = 20,
    ) -> tuple[list[OutputValidationIssue], dict[str, int]]:

        sample_issues: list[OutputValidationIssue] = []
        violation_counts: defaultdict[str, int] = defaultdict(int)
        line_day_jobs: defaultdict[tuple[str, str, str, date], list[int]] = defaultdict(list)
        material_day_lines: defaultdict[tuple[str, date], set[tuple[str, str, str]]] = defaultdict(set)
        job_records: list[tuple[tuple[str, str, str], date, date, int | None, str]] = []
        line_ranges: defaultdict[tuple[str, str, str], list[tuple[date, date, int | None]]] = defaultdict(list)
        min_scheduled_day: date | None = None
        max_scheduled_day: date | None = None

        def add_issue(code: str, job_id: int | None, detail: str) -> None:
            violation_counts[code] += 1
            if len(sample_issues) < max_samples:
                sample_issues.append(OutputValidationIssue(code=code, job_id=job_id, detail=detail))

        for row in rows:
            raw_job_id = row["Is_ID"]
            job_id: int | None = int(raw_job_id) if raw_job_id is not None else None
            try:
                start_day = parse_iso_date(row["Baslangic_Tarihi"])
                end_day = parse_iso_date(row["Bitis_Tarihi"])
            except Exception as exc:  # pragma: no cover - defensive guard
                add_issue(
                    "INVALID_DATE",
                    job_id,
                    f"Could not parse start/end date ({row['Baslangic_Tarihi']} -> {row['Bitis_Tarihi']}): {exc}",
                )
                continue

            if end_day < start_day:
                add_issue(
                    "INVALID_RANGE",
                    job_id,
                    f"End date {end_day.isoformat()} is earlier than start date {start_day.isoformat()}",
                )
                continue

            duration_days = (end_day - start_day).days + 1
            if duration_days < self.min_run_days:
                add_issue(
                    "MIN_DAYS",
                    job_id,
                    f"Job duration is {duration_days} day(s); minimum is {self.min_run_days}",
                )

            material = normalize_material(row["Malzeme"])
            line_key = (
                str(row["Fabrika"]).strip(),
                str(row["Firin"]).strip(),
                str(row["Hat"]).strip(),
            )
            job_records.append((line_key, start_day, end_day, job_id, material))
            line_ranges[line_key].append((start_day, end_day, job_id))
            if min_scheduled_day is None or start_day < min_scheduled_day:
                min_scheduled_day = start_day
            if max_scheduled_day is None or end_day > max_scheduled_day:
                max_scheduled_day = end_day
            current_day = start_day
            while current_day <= end_day:
                line_day_jobs[(line_key[0], line_key[1], line_key[2], current_day)].append(job_id if job_id is not None else -1)
                material_day_lines[(material, current_day)].add(line_key)
                current_day += timedelta(days=1)

        for (fabrika, firin, hat, day), job_ids in line_day_jobs.items():
            unique_jobs = sorted(set(job_ids))
            if len(unique_jobs) <= 1:
                continue
            rendered = ", ".join(str(job) for job in unique_jobs[:8])
            if len(unique_jobs) > 8:
                rendered += ", ..."
            add_issue(
                "LINE_OVERLAP",
                unique_jobs[0] if unique_jobs else None,
                f"{fabrika}/{firin}/{hat} on {day.isoformat()} has {len(unique_jobs)} overlapping jobs: {rendered}",
            )

        for (material, day), active_lines in material_day_lines.items():
            if len(active_lines) <= MAX_PARALLEL_LINES_PER_MATERIAL:
                continue
            rendered_lines = ", ".join(
                f"{f}/{r}/{h}" for f, r, h in sorted(active_lines)[:6]
            )
            if len(active_lines) > 6:
                rendered_lines += ", ..."
            add_issue(
                "MATERIAL_PARALLEL_LIMIT",
                None,
                f"Material {material} runs on {len(active_lines)} lines on {day.isoformat()} (max {MAX_PARALLEL_LINES_PER_MATERIAL}): {rendered_lines}",
            )

        if min_scheduled_day is not None and max_scheduled_day is not None:
            closed_days_by_line = self.collect_closed_days_for_validation(
                set(line_ranges),
                min_scheduled_day,
                max_scheduled_day,
            )
            one_day = timedelta(days=1)
            for line_key, ranges in line_ranges.items():
                closed_days = closed_days_by_line.get(line_key, set())
                if not closed_days:
                    continue
                for start_day, end_day, job_id in ranges:
                    day_cursor = start_day
                    closed_day_count = 0
                    first_closed_day: date | None = None
                    while day_cursor <= end_day:
                        if day_cursor in closed_days:
                            closed_day_count += 1
                            if first_closed_day is None:
                                first_closed_day = day_cursor
                        day_cursor += one_day
                    if closed_day_count > 0:
                        add_issue(
                            "CLOSED_DAY_PRODUCTION",
                            job_id,
                            (
                                f"{line_key[0]}/{line_key[1]}/{line_key[2]} job "
                                f"{start_day.isoformat()}..{end_day.isoformat()} overlaps closure "
                                f"on {closed_day_count} day(s) (first closed day "
                                f"{first_closed_day.isoformat() if first_closed_day else '-'})"
                            ),
                        )

            for line_key, ranges in line_ranges.items():
                if len(ranges) < 2:
                    continue
                sorted_ranges = sorted(ranges, key=lambda item: (item[0], item[1], item[2] or -1))
                current_start, current_end, current_job_id = sorted_ranges[0]
                for next_start, next_end, next_job_id in sorted_ranges[1:]:
                    if next_start <= current_end + one_day:
                        if next_end > current_end:
                            current_end = next_end
                            current_job_id = next_job_id
                        continue
                    gap_start = current_end + one_day
                    gap_end = next_start - one_day
                    closed_days = closed_days_by_line.get(line_key, set())
                    open_day_count = 0
                    first_open_day: date | None = None
                    day_cursor = gap_start
                    while day_cursor <= gap_end:
                        if day_cursor not in closed_days:
                            open_day_count += 1
                            if first_open_day is None:
                                first_open_day = day_cursor
                        day_cursor += one_day
                    if open_day_count > 0:
                        add_issue(
                            "OPEN_GAP",
                            next_job_id if next_job_id is not None else current_job_id,
                            (
                                f"{line_key[0]}/{line_key[1]}/{line_key[2]} has an open gap between jobs "
                                f"{gap_start.isoformat()}..{gap_end.isoformat()} "
                                f"({open_day_count} open day(s), first open day {first_open_day.isoformat() if first_open_day else '-'})"
                            ),
                        )
                    current_start = next_start
                    current_end = next_end
                    current_job_id = next_job_id

        validation_limits = self.read_line_month_change_limits(restrict_to_known_lines=False)
        for line_key, month, count, limit_value, sample_job_id in self.collect_line_month_change_limit_violations_from_records(
            job_records,
            validation_limits,
        ):
            add_issue(
                "LINE_MONTH_CHANGE_LIMIT",
                sample_job_id,
                f"{line_key[0]}/{line_key[1]}/{line_key[2]} month {month} has change count {count} (limit {limit_value}).",
            )

        return sample_issues, dict(violation_counts)

    def collect_closed_days_for_validation(
        self,
        line_keys: set[tuple[str, str, str]],
        min_day: date,
        max_day: date,
    ) -> dict[tuple[str, str, str], set[date]]:
        if not line_keys or max_day < min_day:
            return {}
        cur = self.conn.cursor()
        table_exists = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
            (CLOSURE_TABLE,),
        ).fetchone()
        if table_exists is None:
            return {}

        closure_columns = [
            str(row["name"])
            for row in cur.execute(
                f"PRAGMA table_info({quote_sql_identifier(CLOSURE_TABLE)})"
            ).fetchall()
        ]
        if not closure_columns:
            return {}

        fabrika_col = resolve_column_name(closure_columns, role="fabrika")
        firin_col = resolve_column_name(closure_columns, role="firin")
        start_col = resolve_column_name(closure_columns, role="start_date")
        end_col = resolve_column_name(closure_columns, role="end_date")
        renk_col = resolve_column_name(closure_columns, role="color")
        if None in {fabrika_col, firin_col, start_col, end_col, renk_col}:
            return {}

        line_pairs: defaultdict[tuple[str, str], list[tuple[str, str, str]]] = defaultdict(list)
        for line_key in line_keys:
            line_pairs[(line_key[0], line_key[1])].append(line_key)

        closed_days_by_line: defaultdict[tuple[str, str, str], set[date]] = defaultdict(set)
        closure_rows = cur.execute(
            f"""
            SELECT
                {quote_sql_identifier(str(fabrika_col))} AS fabrika,
                {quote_sql_identifier(str(firin_col))} AS firin,
                {quote_sql_identifier(str(start_col))} AS start_date,
                {quote_sql_identifier(str(end_col))} AS end_date,
                {quote_sql_identifier(str(renk_col))} AS renk
            FROM {quote_sql_identifier(CLOSURE_TABLE)}
            WHERE {quote_sql_identifier(str(start_col))} IS NOT NULL
              AND {quote_sql_identifier(str(end_col))} IS NOT NULL
            """
        ).fetchall()
        one_day = timedelta(days=1)
        for row in closure_rows:
            if not is_closed_color_label(row["renk"]):
                continue
            fabrika = str(row["fabrika"]).strip()
            firin = str(row["firin"]).strip()
            impacted_lines = line_pairs.get((fabrika, firin), [])
            if not impacted_lines:
                continue
            try:
                start_date = parse_iso_date(row["start_date"])
                end_date = parse_iso_date(row["end_date"])
            except ValueError:
                continue
            if end_date < start_date:
                continue
            clamped_start = max(start_date, min_day)
            clamped_end = min(end_date, max_day)
            if clamped_end < clamped_start:
                continue
            for line_key in impacted_lines:
                day_cursor = clamped_start
                while day_cursor <= clamped_end:
                    closed_days_by_line[line_key].add(day_cursor)
                    day_cursor += one_day
        return {line_key: set(days) for line_key, days in closed_days_by_line.items()}

    def ensure_output_tables(self) -> None:
        cur = self.conn.cursor()
        existing = {
            row[0]
            for row in cur.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        required = [f"{self.prefix}_{suffix}" for suffix in OUTPUT_TABLE_SUFFIXES]
        if all(name in existing for name in required):
            return
        self.drop_output_tables()
        self.create_output_tables()
        self.conn.commit()

    def drop_output_tables(self) -> None:
        cur = self.conn.cursor()
        for suffix in OUTPUT_TABLE_SUFFIXES:
            cur.execute(f"DROP TABLE IF EXISTS [{self.prefix}_{suffix}]")
        cur.execute(f"DROP TABLE IF EXISTS [{self.prefix}_Paralel_Urun_Hat_Detay]")

    def clear_output_tables(self) -> None:
        cur = self.conn.cursor()
        for suffix in OUTPUT_TABLE_SUFFIXES:
            cur.execute(f"DELETE FROM [{self.prefix}_{suffix}]")

    def create_output_tables(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_Uretim_Isleri] (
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
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_Talep_Stok] (
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Talep_Son_Tarihi TEXT,
                Donem_Basi_Stok REAL,
                Donem_Talebi REAL,
                Bu_Donemde_Uretilen REAL,
                Toplam_Kullanilabilir_Miktar REAL,
                Karsilanan_Talep_Miktari REAL,
                Donem_Sonu_Stok REAL,
                Kalan_Acik_Talep REAL
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_Paralel_Urun_Ozet_Aralik] (
                Baslangic_Tarihi TEXT,
                Bitis_Tarihi TEXT,
                Malzeme TEXT,
                Ayni_Gun_Aktif_Hat_Sayisi INTEGER,
                Hat_Listesi TEXT
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_Is_Talep_Esleme] (
                Is_ID INTEGER,
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Atanan_Miktar REAL
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_KPI_Ozet] (
                KPI TEXT,
                Deger REAL
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_Hat_Ay_KPI] (
                Ay TEXT,
                Fabrika TEXT,
                Firin TEXT,
                Hat TEXT,
                Teorik_Max_Ton REAL,
                Kullanilan_Ton REAL,
                Bos_Kalan_Ton REAL,
                Uretim_Gunu REAL,
                Kullanilan_Gun REAL,
                Bos_Gun REAL,
                Ton_Kapasite_Kullanim_Orani REAL,
                Gun_Kullanim_Orani REAL
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_Istisnalar] (
                Tip TEXT,
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Talep_Son_Tarihi TEXT,
                Acik_Miktar REAL,
                Detay TEXT
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE [{self.prefix}_Darbogaz_Analizi] (
                Malzeme TEXT,
                Talep_Donemi TEXT,
                Talep_Son_Tarihi TEXT,
                Kalan_Acik_Talep REAL,
                Alternatif_Hat_Sayisi INTEGER,
                Rota_Sayisi INTEGER,
                Serbest_Blok_Sayisi INTEGER,
                Serbest_Kapasite REAL,
                Toplam_Planlanan_Uretim REAL,
                Son_Donem_Stok REAL,
                Notlar TEXT
            )
            """
        )

    def write_jobs(self) -> None:
        cur = self.conn.cursor()
        active_jobs = self.active_jobs()
        self.db_job_id_map = {None: None}
        for db_job_id, job in enumerate(
            sorted(active_jobs, key=lambda job: (job.start_idx, job.end_idx, job.job_id)),
            start=1,
        ):
            self.db_job_id_map[job.job_id] = db_job_id
        rows = [
            (
                self.db_job_id_map[job.job_id],
                job.material,
                job.fabrika,
                job.firin,
                job.hat,
                self.dates[job.start_idx].isoformat(),
                self.dates[job.end_idx].isoformat(),
                job.end_idx - job.start_idx + 1,
                job.first_qty,
                job.other_qty,
                job.total_qty,
                job.total_ton,
                job.note,
            )
            for job in active_jobs
        ]
        cur.executemany(
            f"""
            INSERT INTO [{self.prefix}_Uretim_Isleri] (
                Is_ID, Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi,
                Uretim_Gun_Sayisi, Ilk_Gun_Uretim_Miktari, Diger_Gunler_Gunluk_Uretim_Miktari,
                Toplam_Uretim_Miktari, Toplam_Firin_Cekisi, Notlar
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    def write_parallel_product_range_summary(self) -> None:
        cur = self.conn.cursor()
        jobs = cur.execute(
            f"""
            SELECT Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi
            FROM [{self.prefix}_Uretim_Isleri]
            """
        ).fetchall()

        material_day_lines: defaultdict[tuple[str, date], set[tuple[str, str, str]]] = defaultdict(set)
        for row in jobs:
            material = normalize_material(row["Malzeme"])
            line_key = (
                str(row["Fabrika"]).strip(),
                str(row["Firin"]).strip(),
                str(row["Hat"]).strip(),
            )
            start_day = parse_iso_date(row["Baslangic_Tarihi"])
            end_day = parse_iso_date(row["Bitis_Tarihi"])
            if end_day < start_day:
                continue
            current_day = start_day
            while current_day <= end_day:
                material_day_lines[(material, current_day)].add(line_key)
                current_day += timedelta(days=1)

        by_material: defaultdict[str, list[tuple[date, tuple[tuple[str, str, str], ...]]]] = defaultdict(list)
        for (material, day), lines in sorted(material_day_lines.items(), key=lambda item: (item[0][0], item[0][1])):
            if len(lines) < 2:
                continue
            by_material[material].append((day, tuple(sorted(lines))))

        rows: list[tuple[str, str, str, int, str]] = []
        for material, day_rows in by_material.items():
            range_start: date | None = None
            range_end: date | None = None
            current_lines: tuple[tuple[str, str, str], ...] | None = None
            for day, line_tuple in day_rows:
                if (
                    range_start is not None
                    and range_end is not None
                    and current_lines is not None
                    and day == range_end + timedelta(days=1)
                    and line_tuple == current_lines
                ):
                    range_end = day
                    continue

                if range_start is not None and range_end is not None and current_lines is not None:
                    rows.append(
                        (
                            range_start.isoformat(),
                            range_end.isoformat(),
                            material,
                            len(current_lines),
                            ";".join(f"{f}/{r}/{h}" for f, r, h in current_lines),
                        )
                    )

                range_start = day
                range_end = day
                current_lines = line_tuple

            if range_start is not None and range_end is not None and current_lines is not None:
                rows.append(
                    (
                        range_start.isoformat(),
                        range_end.isoformat(),
                        material,
                        len(current_lines),
                        ";".join(f"{f}/{r}/{h}" for f, r, h in current_lines),
                    )
                )

        if not rows:
            return
        cur.executemany(
            f"""
            INSERT INTO [{self.prefix}_Paralel_Urun_Ozet_Aralik] (
                Baslangic_Tarihi, Bitis_Tarihi, Malzeme, Ayni_Gun_Aktif_Hat_Sayisi, Hat_Listesi
            ) VALUES (?, ?, ?, ?, ?)
            """,
            rows,
        )

    def write_demand_stock(self) -> None:
        cur = self.conn.cursor()
        rows: list[tuple[Any, ...]] = []
        for material, period_demands in self.material_periods.items():
            rolling_stock = self.material_initial_stock.get(material, 0.0)
            for demand_row in period_demands:
                start_idx = self._period_start_idx(demand_row.deadline)
                produced = self.produced_between(material, start_idx, demand_row.deadline_idx)
                available = rolling_stock + produced
                satisfied = min(available, demand_row.demand)
                ending_stock = available - satisfied
                open_demand = demand_row.demand - satisfied
                rows.append(
                    (
                        material,
                        demand_row.period,
                        demand_row.deadline.isoformat(),
                        rolling_stock,
                        demand_row.demand,
                        produced,
                        available,
                        satisfied,
                        ending_stock,
                        open_demand,
                    )
                )
                rolling_stock = ending_stock
        cur.executemany(
            f"""
            INSERT INTO [{self.prefix}_Talep_Stok] (
                Malzeme, Talep_Donemi, Talep_Son_Tarihi, Donem_Basi_Stok, Donem_Talebi,
                Bu_Donemde_Uretilen, Toplam_Kullanilabilir_Miktar, Karsilanan_Talep_Miktari,
                Donem_Sonu_Stok, Kalan_Acik_Talep
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    def write_allocations(self) -> None:
        cur = self.conn.cursor()
        rows: list[tuple[int | None, str, str, float]] = []
        for material, period_demands in self.material_periods.items():
            lots: deque[tuple[int | None, float]] = deque()
            initial_stock = self.material_initial_stock.get(material, 0.0)
            if initial_stock > EPSILON:
                lots.append((None, initial_stock))
            current_day_idx = 0
            for demand_row in period_demands:
                while current_day_idx <= demand_row.deadline_idx:
                    for lot in self.material_daily_lots[material][current_day_idx]:
                        lots.append(lot)
                    current_day_idx += 1
                remaining = demand_row.demand
                allocations: defaultdict[int | None, float] = defaultdict(float)
                while remaining > EPSILON and lots:
                    job_id, qty = lots[0]
                    assigned = min(qty, remaining)
                    allocations[job_id] += assigned
                    remaining -= assigned
                    qty -= assigned
                    lots.popleft()
                    if qty > EPSILON:
                        lots.appendleft((job_id, qty))
                for job_id, assigned in allocations.items():
                    if assigned > EPSILON:
                        rows.append((self.db_job_id_map.get(job_id, job_id), material, demand_row.period, assigned))
        cur.executemany(
            f"""
            INSERT INTO [{self.prefix}_Is_Talep_Esleme] (Is_ID, Malzeme, Talep_Donemi, Atanan_Miktar)
            VALUES (?, ?, ?, ?)
            """,
            rows,
        )

    def collect_kpi_rows(self) -> list[tuple[str, Any]]:
        comparison_bundle = self.compute_plan_comparison_bundle()
        rows: list[tuple[str, Any]] = [
            ("Toplam_Malzeme_Sayisi", comparison_bundle.total_materials),
            ("Tamamen_Karsilanan_Malzeme_Sayisi", comparison_bundle.fully_met_count),
            ("Tamamen_Karsilanan_Malzeme_Orani", comparison_bundle.fully_met_ratio),
            ("Toplam_Acik_Talep", comparison_bundle.total_open_demand),
            ("Toplam_Uretim_Isi", len(self.active_jobs())),
            ("Toplam_Istisna", len(self.exceptions)),
        ]
        rows.extend(self.additional_kpi_rows)
        return rows

    def write_kpis(self) -> None:
        cur = self.conn.cursor()
        rows = self.collect_kpi_rows()
        cur.executemany(f"INSERT INTO [{self.prefix}_KPI_Ozet] (KPI, Deger) VALUES (?, ?)", rows)

    def write_line_month_kpis(self) -> None:
        if not self.theoretical_line_month_rows:
            return
        cur = self.conn.cursor()
        used_ton, used_days = self.collect_used_line_month_metrics()
        out_rows: list[tuple[Any, ...]] = []
        for ay, fabrika, firin, hat, theoretical_ton, theoretical_days in self.theoretical_line_month_rows:
            key = (ay, fabrika, firin, hat)
            used_ton_value = used_ton.get(key, 0.0)
            used_day_value = float(used_days.get(key, 0))
            out_rows.append(
                (
                    key[0],
                    key[1],
                    key[2],
                    key[3],
                    theoretical_ton,
                    used_ton_value,
                    theoretical_ton - used_ton_value,
                    theoretical_days,
                    used_day_value,
                    theoretical_days - used_day_value,
                    used_ton_value / theoretical_ton if theoretical_ton > EPSILON else 0.0,
                    used_day_value / theoretical_days if theoretical_days > EPSILON else 0.0,
                )
            )
        cur.executemany(
            f"""
            INSERT INTO [{self.prefix}_Hat_Ay_KPI] (
                Ay, Fabrika, Firin, Hat, Teorik_Max_Ton, Kullanilan_Ton, Bos_Kalan_Ton,
                Uretim_Gunu, Kullanilan_Gun, Bos_Gun, Ton_Kapasite_Kullanim_Orani, Gun_Kullanim_Orani
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            out_rows,
        )

    def write_exceptions(self) -> None:
        cur = self.conn.cursor()
        rows = [
            (
                row.exception_type,
                row.material,
                row.period,
                row.deadline,
                row.open_qty,
                row.detail,
            )
            for row in self.exceptions
        ]
        if self.missing_route_lines:
            rows.append(
                (
                    "MISSING_PLAYGROUND_LINE",
                    "",
                    "",
                    "",
                    float(len(self.missing_route_lines)),
                    "Rota tablosunda geçen bazı hatlar Playground_x tablosunda bulunamadı: "
                    + "; ".join(f"{f}/{r}/{h}" for f, r, h in sorted(self.missing_route_lines)),
                )
            )
        cur.executemany(
            f"""
            INSERT INTO [{self.prefix}_Istisnalar] (
                Tip, Malzeme, Talep_Donemi, Talep_Son_Tarihi, Acik_Miktar, Detay
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    def write_bottleneck_analysis(self) -> None:
        cur = self.conn.cursor()
        final_stock_by_material = {
            row["Malzeme"]: row["Donem_Sonu_Stok"]
            for row in cur.execute(
                f"""
                SELECT Malzeme, Donem_Sonu_Stok
                FROM [{self.prefix}_Talep_Stok]
                WHERE Talep_Donemi = ?
                """,
                (self.periods[-1][0],),
            ).fetchall()
        }
        rows: list[tuple[Any, ...]] = []
        for material, period_label, deadline_idx, shortage in self.compute_open_shortages():
            candidates = self.build_candidates(material, deadline_idx)
            free_capacity = sum(candidate.max_qty for candidate in candidates)
            final_stock = safe_float(final_stock_by_material.get(material, 0.0))
            note_parts: list[str] = []
            if not candidates:
                note_parts.append("No free contiguous route block")
            if final_stock > EPSILON:
                note_parts.append("Material ends horizon with stock despite open earlier demand")
            rows.append(
                (
                    material,
                    period_label,
                    self.dates[deadline_idx].isoformat(),
                    shortage,
                    self.material_alt_lines.get(material, 0),
                    self.material_route_count.get(material, 0),
                    len(candidates),
                    free_capacity,
                    self.produced_total(material),
                    final_stock,
                    "; ".join(note_parts),
                )
            )
        cur.executemany(
            f"""
            INSERT INTO [{self.prefix}_Darbogaz_Analizi] (
                Malzeme, Talep_Donemi, Talep_Son_Tarihi, Kalan_Acik_Talep,
                Alternatif_Hat_Sayisi, Rota_Sayisi, Serbest_Blok_Sayisi, Serbest_Kapasite,
                Toplam_Planlanan_Uretim, Son_Donem_Stok, Notlar
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    def print_summary(self) -> None:
        cur = self.conn.cursor()
        kpis = {
            row["KPI"]: row["Deger"]
            for row in cur.execute(f"SELECT KPI, Deger FROM [{self.prefix}_KPI_Ozet]").fetchall()
        }
        print(f"DB: {self.db_path}")
        print(f"Output prefix: {self.prefix}")
        print(f"Jobs: {int(kpis.get('Toplam_Uretim_Isi', 0))}")
        print(
            "Fully met materials: "
            f"{int(kpis.get('Tamamen_Karsilanan_Malzeme_Sayisi', 0))} / "
            f"{int(kpis.get('Toplam_Malzeme_Sayisi', 0))}"
        )
        print(f"Total open demand: {kpis.get('Toplam_Acik_Talep', 0):,.3f}")
        print(f"Exceptions: {int(kpis.get('Toplam_Istisna', 0))}")


DEFAULT_DB_PATH = Path(__file__).resolve().parent / "planlama.sqlite"


def drop_all_planner_tables(db_path: Path) -> None:
    """Drops all tables related to the planner prefix to ensure a fresh start."""
    with sqlite3.connect(str(db_path)) as conn:
        cur = conn.cursor()
        # Hem eski prefix (ORTools_Plan) hem de yeni prefix (Full_ORTools_Plan) ile başlayanları bul
        patterns = [f"{OUTPUT_PREFIX}%", f"{FULL_OUTPUT_PREFIX}%"]
        tables_to_drop = []
        for pattern in patterns:
            for row in cur.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE ?", (pattern,)).fetchall():
                tables_to_drop.append(row[0])
        
        for table in tables_to_drop:
            cur.execute(f"DROP TABLE IF EXISTS [{table}]")
        conn.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a production plan with heuristic logic.")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database path")
    parser.add_argument(
        "--min-days",
        type=int,
        default=DEFAULT_MIN_RUN_DAYS,
        help=f"Minimum uninterrupted run days for new jobs ({MIN_RUN_DAYS_MIN}-{MIN_RUN_DAYS_MAX})",
    )
    args = parser.parse_args()
    if args.min_days < MIN_RUN_DAYS_MIN or args.min_days > MIN_RUN_DAYS_MAX:
        parser.error(
            f"--min-days must be between {MIN_RUN_DAYS_MIN} and {MIN_RUN_DAYS_MAX}"
        )

    db_path = Path(args.db)
    emit_progress(1, "startup", "Optimizasyon ortami hazirlaniyor")
    
    # Tüm çıktı tablolarını temizle (Sıfır başlangıç garantisi)
    drop_all_planner_tables(db_path)
    emit_progress(3, "cleanup", "Eski plan tablolari temizleniyor")
    
    vacuum_sqlite_database(db_path)

    planner = ProductionPlanner(
        db_path,
        FULL_OUTPUT_PREFIX,
        min_run_days=args.min_days,
    )
    try:
        emit_progress(5, "planner_init", "Planlayici baslatiliyor")
        planner.run()
        emit_progress(100, "completed", "Planlama adimi tamamlandi")
    finally:
        planner.conn.close()


if __name__ == "__main__":
    main()
