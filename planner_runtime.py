from __future__ import annotations

import importlib.util
import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType


@lru_cache(maxsize=1)
def load_planner_module() -> ModuleType:
    module_path = Path(__file__).resolve().parent / "codex-ortools_planner.py"
    spec = importlib.util.spec_from_file_location("codex_ortools_planner_runtime", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load planner module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_PLANNER = load_planner_module()

ProductionPlanner = _PLANNER.ProductionPlanner
PlanComparisonBundle = _PLANNER.PlanComparisonBundle
FULL_OUTPUT_PREFIX = _PLANNER.FULL_OUTPUT_PREFIX
OUTPUT_PREFIX = _PLANNER.OUTPUT_PREFIX
OUTPUT_TABLE_SUFFIXES = _PLANNER.OUTPUT_TABLE_SUFFIXES
DEFAULT_DB_PATH = _PLANNER.DEFAULT_DB_PATH
DEFAULT_MIN_RUN_DAYS = _PLANNER.DEFAULT_MIN_RUN_DAYS
MIN_RUN_DAYS_MIN = _PLANNER.MIN_RUN_DAYS_MIN
MIN_RUN_DAYS_MAX = _PLANNER.MIN_RUN_DAYS_MAX
EPSILON = _PLANNER.EPSILON
emit_progress = _PLANNER.emit_progress
vacuum_sqlite_database = _PLANNER.vacuum_sqlite_database
drop_all_planner_tables = _PLANNER.drop_all_planner_tables


__all__ = [
    "DEFAULT_DB_PATH",
    "DEFAULT_MIN_RUN_DAYS",
    "EPSILON",
    "FULL_OUTPUT_PREFIX",
    "MIN_RUN_DAYS_MAX",
    "MIN_RUN_DAYS_MIN",
    "OUTPUT_PREFIX",
    "OUTPUT_TABLE_SUFFIXES",
    "PlanComparisonBundle",
    "ProductionPlanner",
    "drop_all_planner_tables",
    "emit_progress",
    "load_planner_module",
    "vacuum_sqlite_database",
]
