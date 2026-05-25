from __future__ import annotations

import io
import sqlite3
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
pytest.importorskip("flask")
from openpyxl import Workbook, load_workbook

import app as app_module
from app import JOB_PROGRESS_PREFIX, JobState, JobStep, create_app

TABLE_PAGE_SLUGS = [
    "kpi-ozet",
    "istisnalar",
    "talep-stok",
    "darbogaz-analizi",
    "uretim-isleri",
    "hat-ay-kpi",
    "paralel-urun-ozet-aralik",
    "is-talep-esleme",
    "anaveri-hatalari",
    "aylik-uretim",
    "aylik-uretim-firin-cekisi",
    "aylik-uretim-oran",
    "aylik-uretim-degisim-sayisi",
    "renk-bazli-fabrika-ozet",
    "uss",
    "yuklenecek-uretim-plani",
]


class FakeProcess:
    def __init__(
        self,
        lines: list[str] | None = None,
        exit_code: int = 0,
        gate: threading.Event | None = None,
    ) -> None:
        self.stdout = io.StringIO("")
        for line in lines or []:
            if line.endswith("\n"):
                self.stdout.write(line)
            else:
                self.stdout.write(f"{line}\n")
        self.stdout.seek(0)
        self._exit_code = exit_code
        self._gate = gate

    def wait(self) -> int:
        if self._gate is not None:
            self._gate.wait(timeout=5)
        return self._exit_code


@pytest.fixture
def app_client(tmp_path: Path):
    flask_app = create_app(tmp_path)
    flask_app.config.update(TESTING=True)
    client = flask_app.test_client()
    yield client, flask_app
    flask_app.config["JOB_MANAGER"].shutdown()


def wait_for_terminal_status(client, timeout_sec: float = 5.0) -> dict[str, object]:
    deadline = time.time() + timeout_sec
    payload: dict[str, object] = {}
    while time.time() < deadline:
        response = client.get("/api/is/durum")
        payload = response.get_json()
        if payload["status"] in {"success", "failed"}:
            return payload
        time.sleep(0.05)
    raise AssertionError(f"Job did not finish in time. Last status={payload}")


def wait_for_snapshot(client, predicate, timeout_sec: float = 5.0) -> dict[str, object]:
    deadline = time.time() + timeout_sec
    payload: dict[str, object] = {}
    while time.time() < deadline:
        response = client.get("/api/is/durum")
        payload = response.get_json()
        if predicate(payload):
            return payload
        time.sleep(0.05)
    raise AssertionError(f"Snapshot predicate timeout. Last status={payload}")


def test_weighted_progress_uses_step_baseline_for_signal_jobs() -> None:
    job = JobState(
        job_id="job-1",
        job_type="optimizasyon",
        steps=[
            JobStep(label="adim-1", command=["python", "a.py"]),
            JobStep(label="adim-2", command=["python", "b.py"]),
        ],
        status="running",
        created_at="2026-01-01T00:00:00+00:00",
        supports_progress_signals=True,
    )
    job.current_step = 2
    job.step_progress_active = True
    job.step_progress_percent = 0
    assert job.progress_percent() == 50


def test_home_page_shows_recommendation_when_no_artifacts(app_client) -> None:
    client, _ = app_client
    response = client.get("/")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Kapasite Planlama'ya Hos Geldiniz" in body
    assert "Yeni veri yukleyin" in body


def test_job_snapshot_includes_phase_fields_when_idle(app_client) -> None:
    client, _ = app_client
    response = client.get("/api/is/durum")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "idle"
    assert "step_progress_percent" in body
    assert "phase_code" in body
    assert "phase_label" in body
    assert "duration_seconds" in body
    assert body["duration_seconds"] is None


def test_new_pages_are_available(app_client) -> None:
    client, _ = app_client
    home = client.get("/")
    veri_hazirlama = client.get("/veri-hazirlama")
    optimizasyon = client.get("/optimizasyon")
    optimizasyon_tablolar = client.get("/optimizasyon/tablolar")
    simulasyon = client.get("/optimizasyon/simulasyon")
    algoritma = client.get("/algoritma-nasil-calisir")
    surec = client.get("/surec-akisi")

    home_body = home.get_data(as_text=True)
    assert home.status_code == 200
    assert "/algoritma-nasil-calisir" in home_body

    assert veri_hazirlama.status_code == 200
    veri_body = veri_hazirlama.get_data(as_text=True)
    assert "Veri Hazirlama Is Akisi" in veri_body
    assert "/algoritma-nasil-calisir" in veri_body

    assert optimizasyon.status_code == 200
    optimizasyon_body = optimizasyon.get_data(as_text=True)
    assert "Optimizasyon Is Akisi" in optimizasyon_body
    assert "/algoritma-nasil-calisir" in optimizasyon_body
    assert "min-days-input" in optimizasyon_body
    assert "Minimum Gun Secimi Hakkinda" in optimizasyon_body
    assert "train-model-btn" in optimizasyon_body
    assert "train-episodes-input" in optimizasyon_body
    assert "train-batch-size-input" in optimizasyon_body
    assert "train-buffer-size-input" in optimizasyon_body

    assert optimizasyon_tablolar.status_code == 200
    optimizasyon_tablolar_body = optimizasyon_tablolar.get_data(as_text=True)
    assert "Tablo Calisma Ekrani" in optimizasyon_tablolar_body
    assert "Optimizasyon Tablolari ve Aylik Rapor Sayfalari" in optimizasyon_tablolar_body
    for slug in TABLE_PAGE_SLUGS:
        assert f"/optimizasyon/tablolar/{slug}" in optimizasyon_tablolar_body

    assert simulasyon.status_code == 200
    simulasyon_body = simulasyon.get_data(as_text=True)
    assert "3D Hat Simulasyonu" in simulasyon_body
    assert "sim-clock-badge" in simulasyon_body
    assert "Kontrol Kulesi" in simulasyon_body
    assert "/algoritma-nasil-calisir" in simulasyon_body

    assert algoritma.status_code == 200
    algoritma_body = algoritma.get_data(as_text=True)
    assert "Bu Motor Bu Projede Nasil Calisir?" in algoritma_body
    assert "/api/optimizasyon/baslat" in algoritma_body
    assert "hybrid_dqn_planner.py" in algoritma_body
    assert "Full_ORTools_Plan_*" in algoritma_body
    assert "/surec-akisi" in algoritma_body

    assert surec.status_code == 200
    surec_body = surec.get_data(as_text=True)
    assert "Surec Akisi" in surec_body
    assert "Master Harita" in surec_body
    assert "/algoritma-nasil-calisir" in surec_body


def test_algoritma_page_documents_actual_planner_flow(app_client) -> None:
    client, _ = app_client

    response = client.get("/algoritma-nasil-calisir")
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    assert "Skorlama Mantigi" in body
    assert "capacity_utilization_score" in body
    assert "run_residual_capacity_fill_passes" in body
    assert "residual-fill:total-demand" in body
    assert "Surec Akisi" in body
    assert "load_inputs()" in body
    assert "Bos_Gun" in body
    assert "Bos_Kalan_Ton" in body
    assert "MAX_PARALLEL_LINES_PER_MATERIAL = 5" in body
    assert "Paralel_Urun_Ozet_Aralik" in body
    assert "Tamamen_Karsilanan_Malzeme_Orani" in body
    assert "Gun_Kullanim_Orani" in body
    assert "Ton_Kapasite_Kullanim_Orani" in body
    assert "Malzeme_Fabrika_Firin_Hat_Tarih_Uyumu" in body
    assert "Mumkunse tam karsilar" in body
    assert "kismi karsilanir" in body
    assert "Kalan_Acik_Talep" in body
    assert "satisfied = min(available, demand)" in body
    assert "#bos-kapasite" in body
    assert "#paralel-kurallari" in body
    assert "#gun-ton-farki" in body
    assert "#hat-bos-kalir" in body


def test_surec_akisi_page_documents_full_pipeline(app_client) -> None:
    client, _ = app_client

    response = client.get("/surec-akisi")
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    assert "load_inputs()" in body
    assert "PD_Talepler" in body
    assert "Playground_x" in body
    assert "Renk_Plani_X" in body
    assert "material_daily_lots" in body
    assert "schedule_all()" in body
    assert "run_destructive_reoptimizer()" in body
    assert "run_residual_capacity_fill_passes()" in body
    assert "Full_ORTools_Plan_Uretim_Isleri" in body
    assert "Full_ORTools_Plan_Talep_Stok" in body
    assert "validate_output_jobs_or_raise()" in body
    assert "LINE_OVERLAP" in body
    assert "cytoscape.min.js" in body
    assert "surec-akisi.js" in body
    assert 'id="flow-zoom-in"' in body
    assert 'id="flow-rotate"' in body
    assert 'id="flow-fullscreen"' in body


def test_optimizasyon_table_detail_pages_are_available_and_invalid_slug_returns_404(app_client) -> None:
    client, _ = app_client

    for slug in TABLE_PAGE_SLUGS:
        response = client.get(f"/optimizasyon/tablolar/{slug}")
        assert response.status_code == 200

    assert client.get("/optimizasyon/tablolar/gecersiz-slug").status_code == 404


def test_optimizasyon_table_detail_pages_include_preview_and_export_bindings(app_client) -> None:
    client, _ = app_client

    planner_page = client.get("/optimizasyon/tablolar/kpi-ozet")
    assert planner_page.status_code == 200
    planner_body = planner_page.get_data(as_text=True)
    assert "/api/optimizasyon/tablo/KPI_Ozet" in planner_body
    assert "data-export-url=\"/api/optimizasyon/excel/KPI_Ozet\"" in planner_body

    anaveri_page = client.get("/optimizasyon/tablolar/anaveri-hatalari")
    assert anaveri_page.status_code == 200
    anaveri_body = anaveri_page.get_data(as_text=True)
    assert "/api/optimizasyon/tablo/Anaveri_Hatalari" in anaveri_body
    assert "data-export-url=\"/api/optimizasyon/excel/Anaveri_Hatalari\"" in anaveri_body

    report_page = client.get("/optimizasyon/tablolar/aylik-uretim")
    assert report_page.status_code == 200
    report_body = report_page.get_data(as_text=True)
    assert "/api/optimizasyon/rapor/Aylik_Uretim" in report_body
    assert "data-export-url=\"/api/optimizasyon/rapor-excel/Aylik_Uretim\"" in report_body
    assert "\"unit_control\"" in report_body

    uss_page = client.get("/optimizasyon/tablolar/uss")
    assert uss_page.status_code == 200
    uss_body = uss_page.get_data(as_text=True)
    assert "/api/optimizasyon/rapor/USS" in uss_body
    assert "data-export-url=\"/api/optimizasyon/rapor-excel/USS\"" in uss_body


def test_home_page_shows_existing_tables_message_when_artifacts_exist(app_client) -> None:
    client, flask_app = app_client

    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
        conn.execute("CREATE TABLE loglar_x (Id INTEGER PRIMARY KEY, Zaman TEXT, Islem TEXT, Aciklama TEXT, Kayit_Sayisi INTEGER)")
        conn.execute("INSERT INTO loglar_x (Id, Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (1, '2026-01-01', 'ETL', 'ok', 1)")
        conn.commit()

    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    with sqlite3.connect(planner_db) as conn:
        conn.execute("CREATE TABLE Full_ORTools_Plan_KPI_Ozet (KPI TEXT, Deger REAL)")
        conn.execute("INSERT INTO Full_ORTools_Plan_KPI_Ozet (KPI, Deger) VALUES ('Toplam_Uretim_Isi', 1)")
        conn.commit()

    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"
    workbook = Workbook()
    ws = workbook.active
    ws.title = "Aylik_Uretim"
    ws.append(["Kod", "Toplam"])
    ws.append(["10-20-A", 12.5])
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    workbook.create_sheet("Yuklenecek Uretim Plani")
    workbook.save(report_path)

    response = client.get("/")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Mevcut tablolar bulundu" in body


def test_old_endpoints_are_removed(app_client) -> None:
    client, _ = app_client
    assert client.post("/jobs/etl").status_code == 404
    assert client.get("/etl/tables").status_code == 404
    assert client.post("/upload").status_code == 404


def test_upload_success_and_saved_as_data_xlsx(app_client) -> None:
    client, flask_app = app_client
    payload = {
        "file": (io.BytesIO(b"excel-bytes"), "input.xlsx"),
    }
    response = client.post("/api/dosya/yukle", data=payload, content_type="multipart/form-data")

    assert response.status_code == 200
    body = response.get_json()
    assert body["filename"] == "input.xlsx"
    assert body["saved_as"] == "data.xlsx"
    assert body["uploaded_at"]
    assert (flask_app.config["WORKSPACE_DIR"] / "data.xlsx").read_bytes() == b"excel-bytes"


def test_upload_rejects_invalid_extension(app_client) -> None:
    client, _ = app_client
    payload = {"file": (io.BytesIO(b"abc"), "bad.txt")}
    response = client.post("/api/dosya/yukle", data=payload, content_type="multipart/form-data")
    assert response.status_code == 400
    assert "Excel dosyalarina" in response.get_json()["error"]


def test_upload_rejects_empty_file(app_client) -> None:
    client, _ = app_client
    payload = {"file": (io.BytesIO(b""), "empty.xlsx")}
    response = client.post("/api/dosya/yukle", data=payload, content_type="multipart/form-data")
    assert response.status_code == 400
    assert "bos" in response.get_json()["error"].lower()


def test_upload_stages_file_when_target_file_is_locked(app_client, monkeypatch) -> None:
    client, flask_app = app_client

    def fail_replace(*args, **kwargs):
        raise PermissionError("locked")

    monkeypatch.setattr("app.replace_file_atomically", fail_replace)
    payload = {"file": (io.BytesIO(b"new-data"), "input.xlsx")}
    response = client.post("/api/dosya/yukle", data=payload, content_type="multipart/form-data")

    assert response.status_code == 200
    body = response.get_json()
    assert body["source_mode"] == "staged"
    assert body["saved_as"].endswith("active_data.xlsx")
    assert "gecici alana" in body["warning"].lower()
    assert (
        flask_app.config["WORKSPACE_DIR"] / ".uploads" / "active_data.xlsx"
    ).read_bytes() == b"new-data"


def test_optimizasyon_requires_planlama_sqlite_and_etl_sqlite(app_client) -> None:
    client, flask_app = app_client
    response = client.post("/api/optimizasyon/baslat")
    assert response.status_code == 400
    assert "planlama.sqlite" in response.get_json()["error"]

    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")
    response = client.post("/api/optimizasyon/baslat")
    assert response.status_code == 400
    assert "etl.sqlite" in response.get_json()["error"]


def test_optimizasyon_rejects_invalid_min_days_values(app_client) -> None:
    client, flask_app = app_client
    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")
    (flask_app.config["WORKSPACE_DIR"] / "etl.sqlite").write_bytes(b"db")

    invalid_payloads = [
        {"min_days": 0},
        {"min_days": 31},
        {"min_days": -2},
        {"min_days": 2.5},
        {"min_days": "5"},
    ]
    for payload in invalid_payloads:
        response = client.post("/api/optimizasyon/baslat", json=payload)
        assert response.status_code == 400
        assert "min_days" in response.get_json()["error"]


def test_optimizasyon_accepts_custom_min_days_and_passes_to_planner(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    commands: list[list[str]] = []

    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")
    (flask_app.config["WORKSPACE_DIR"] / "etl.sqlite").write_bytes(b"db")

    def fake_popen(command, **kwargs):
        commands.append(command)
        return FakeProcess(lines=[f"run-{len(commands)}"], exit_code=0)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    response = client.post("/api/optimizasyon/baslat", json={"min_days": 5})
    assert response.status_code == 202

    finished = wait_for_terminal_status(client)
    assert finished["status"] == "success"
    assert len(commands) == 2
    assert "--min-days" in commands[0]
    min_days_idx = commands[0].index("--min-days")
    assert commands[0][min_days_idx + 1] == "5"


def test_dqn_training_requires_planlama_sqlite(app_client) -> None:
    client, _flask_app = app_client
    response = client.post("/api/optimizasyon/model-egit")
    assert response.status_code == 400
    assert "planlama.sqlite" in response.get_json()["error"]


def test_dqn_training_rejects_invalid_integer_values(app_client) -> None:
    client, flask_app = app_client
    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")

    invalid_payloads = [
        {"episodes": 0},
        {"episodes": 5001},
        {"batch_size": 0},
        {"batch_size": 513},
        {"buffer_size": 127},
        {"buffer_size": 100001},
        {"min_days": 0},
        {"episodes": "100"},
        {"batch_size": 2.5},
        {"buffer_size": True},
    ]
    for payload in invalid_payloads:
        response = client.post("/api/optimizasyon/model-egit", json=payload)
        assert response.status_code == 400


def test_dqn_training_accepts_custom_values_and_passes_to_script(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    commands: list[list[str]] = []

    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")

    def fake_popen(command, **kwargs):
        commands.append(command)
        return FakeProcess(lines=["train-ok"], exit_code=0)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    response = client.post(
        "/api/optimizasyon/model-egit",
        json={
            "min_days": 3,
            "episodes": 100,
            "batch_size": 32,
            "buffer_size": 4096,
        },
    )
    assert response.status_code == 202

    finished = wait_for_terminal_status(client)
    assert finished["status"] == "success"
    assert finished["type"] == "dqn_egitim"
    assert len(commands) == 1
    assert commands[0][1] == "train_dqn.py"
    assert commands[0][commands[0].index("--db") + 1] == "planlama.sqlite"
    assert commands[0][commands[0].index("--output") + 1] == "models/dqn_policy.pt"
    assert commands[0][commands[0].index("--episodes") + 1] == "100"
    assert commands[0][commands[0].index("--batch-size") + 1] == "32"
    assert commands[0][commands[0].index("--buffer-size") + 1] == "4096"
    assert commands[0][commands[0].index("--min-days") + 1] == "3"


def test_job_lock_returns_409_when_active(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    gate = threading.Event()

    def fake_popen(*args, **kwargs):
        return FakeProcess(lines=["running"], exit_code=0, gate=gate)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")
    (flask_app.config["WORKSPACE_DIR"] / "etl.sqlite").write_bytes(b"db")

    first = client.post("/api/veri-hazirlama/baslat")
    assert first.status_code == 202

    second = client.post("/api/optimizasyon/baslat")
    assert second.status_code == 409

    gate.set()
    finished = wait_for_terminal_status(client)
    assert finished["status"] == "success"


def test_job_success_collects_logs(app_client, monkeypatch) -> None:
    client, _ = app_client

    def fake_popen(*args, **kwargs):
        return FakeProcess(lines=["line one", "line two"], exit_code=0)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    response = client.post("/api/veri-hazirlama/baslat")
    assert response.status_code == 202

    finished = wait_for_terminal_status(client)
    assert finished["status"] == "success"
    assert finished["exit_code"] == 0
    combined = "\n".join(finished["log_tail"])
    assert "line one" in combined
    assert "line two" in combined


def test_progress_signal_lines_are_parsed_and_hidden_from_logs(app_client, monkeypatch) -> None:
    client, _ = app_client
    gate = threading.Event()
    progress_line = (
        f'{JOB_PROGRESS_PREFIX}'
        '{"percent":42,"phase_code":"transform","phase_label":"Veri donusumu calisiyor"}'
    )

    def fake_popen(*args, **kwargs):
        return FakeProcess(lines=[progress_line, "normal-log-line"], exit_code=0, gate=gate)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)
    monkeypatch.setattr("app.read_etl_log_rows", lambda *args, **kwargs: [])

    response = client.post("/api/veri-hazirlama/baslat")
    assert response.status_code == 202

    running = wait_for_snapshot(
        client,
        lambda snapshot: snapshot["status"] == "running" and snapshot.get("phase_code") == "transform",
    )
    assert running["step_progress_percent"] == 42
    assert running["phase_label"] == "Veri donusumu calisiyor"
    assert running["progress_percent"] == 42
    assert running["duration_seconds"] is not None

    gate.set()
    finished = wait_for_terminal_status(client)
    assert finished["status"] == "success"
    assert finished["phase_code"] == "completed"
    assert finished["step_progress_percent"] == 100
    assert finished["duration_seconds"] is not None
    log_text = "\n".join(finished["log_tail"])
    assert "normal-log-line" in log_text
    assert JOB_PROGRESS_PREFIX not in log_text


def test_veri_hazirlama_success_reads_log_rows_from_sqlite(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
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
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:00", "SAYFA_YUKLE", "Talepler sayfasi yuklendi", 120),
        )
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:05", "TOPLULASTIRMA", "Ayni malzemeler birlestirildi", 8),
        )
        conn.commit()

    def fake_popen(*args, **kwargs):
        return FakeProcess(lines=["stdout satiri"], exit_code=0)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    response = client.post("/api/veri-hazirlama/baslat")
    assert response.status_code == 202

    finished = wait_for_terminal_status(client)
    assert finished["status"] == "success"

    snapshot = client.get("/api/is/durum").get_json()
    combined = "\n".join(snapshot["log_tail"])
    assert "SAYFA_YUKLE" in combined
    assert "TOPLULASTIRMA" in combined
    assert "stdout satiri" not in combined


def test_veri_hazirlama_tables_endpoint_returns_catalog_with_friendly_metadata(app_client) -> None:
    client, flask_app = app_client
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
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
        conn.execute(
            """
            CREATE TABLE Hatalar_X (
                Hata_Tipi TEXT,
                Aciklama TEXT
            )
            """
        )
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:00", "ETL", "Basladi", 1),
        )
        conn.execute("INSERT INTO Hatalar_X (Hata_Tipi, Aciklama) VALUES (?, ?)", ("Rota_Eksik", "detay"))
        conn.commit()

    response = client.get("/api/veri-hazirlama/tablolar")
    assert response.status_code == 200
    body = response.get_json()
    assert body["db_exists"] is True

    tables = {item["table"]: item for item in body["tables"]}
    assert tables["loglar_x"]["title"] == "Islem Gecmisi"
    assert tables["loglar_x"]["description"]
    assert tables["loglar_x"]["available"] is True
    assert tables["loglar_x"]["row_count"] == 1
    assert tables["PD_Talepler"]["available"] is False
    assert tables["PD_Talepler"]["row_count"] is None


def test_veri_hazirlama_table_preview_endpoint_returns_rows(app_client) -> None:
    client, flask_app = app_client
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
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
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:00", "SAYFA_YUKLE", "Talepler yuklendi", 120),
        )
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:05", "TOPLULASTIRMA", "Kayitlar birlesti", 8),
        )
        conn.commit()

    response = client.get("/api/veri-hazirlama/tablo/loglar_x?limit=1")
    assert response.status_code == 200
    body = response.get_json()
    assert body["table"] == "loglar_x"
    assert body["title"] == "Islem Gecmisi"
    assert body["row_count"] == 2
    assert body["limit"] == 1
    assert body["columns"] == ["Id", "Zaman", "Islem", "Aciklama", "Kayit_Sayisi"]
    assert len(body["rows"]) == 1
    assert body["rows"][0][2] == "SAYFA_YUKLE"


def test_veri_hazirlama_table_preview_limit_all_returns_all_rows(app_client) -> None:
    client, flask_app = app_client
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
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
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:00", "A", "A", 1),
        )
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:01", "B", "B", 2),
        )
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:02", "C", "C", 3),
        )
        conn.commit()

    response = client.get("/api/veri-hazirlama/tablo/loglar_x?limit=all")
    assert response.status_code == 200
    body = response.get_json()
    assert body["limit"] == "all"
    assert body["row_count"] == 3
    assert len(body["rows"]) == 3


def test_veri_hazirlama_export_endpoint_returns_excel(app_client) -> None:
    client, flask_app = app_client
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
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
        conn.execute(
            "INSERT INTO loglar_x (Zaman, Islem, Aciklama, Kayit_Sayisi) VALUES (?, ?, ?, ?)",
            ("2026-01-01 10:00:00", "SAYFA_YUKLE", "Talepler yuklendi", 120),
        )
        conn.commit()

    response = client.get("/api/veri-hazirlama/excel/loglar_x")
    assert response.status_code == 200
    assert response.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert response.data[:2] == b"PK"


def test_optimizasyon_tables_endpoint_returns_missing_when_db_not_found(app_client) -> None:
    client, _ = app_client
    response = client.get("/api/optimizasyon/tablolar")
    assert response.status_code == 200
    body = response.get_json()
    assert body["db_exists"] is False
    assert len(body["tables"]) == 9
    assert all(item["available"] is False for item in body["tables"])


def test_optimizasyon_tables_endpoint_returns_full_plan_tables(app_client) -> None:
    client, flask_app = app_client
    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    with sqlite3.connect(planner_db) as conn:
        conn.execute("CREATE TABLE ORTools_Plan_KPI_Ozet (KPI TEXT, Deger REAL)")
        conn.execute("INSERT INTO ORTools_Plan_KPI_Ozet (KPI, Deger) VALUES (?, ?)", ("Toplam_Uretim_Isi", 12))
        conn.execute("CREATE TABLE Full_ORTools_Plan_KPI_Ozet (KPI TEXT, Deger REAL)")
        conn.execute("INSERT INTO Full_ORTools_Plan_KPI_Ozet (KPI, Deger) VALUES (?, ?)", ("Toplam_Uretim_Isi", 15))
        conn.commit()
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
        conn.execute(
            """
            CREATE TABLE Hatalar_X (
                Hata_Tipi TEXT,
                Malzeme TEXT,
                "Kalıp" TEXT,
                Detay TEXT
            )
            """
        )
        conn.execute(
            'INSERT INTO Hatalar_X (Hata_Tipi, Malzeme, "Kalıp", Detay) VALUES (?, ?, ?, ?)',
            ("Kalip_Bilgisi_Eksik", "204", "1234", "detay"),
        )
        conn.commit()

    response = client.get("/api/optimizasyon/tablolar")
    assert response.status_code == 200
    body = response.get_json()
    assert body["db_exists"] is True

    tables = {item["suffix"]: item for item in body["tables"]}
    assert tables["KPI_Ozet"]["available"] is True
    assert tables["KPI_Ozet"]["row_count"] == 1
    assert tables["KPI_Ozet"]["table"] == "Full_ORTools_Plan_KPI_Ozet"
    assert tables["Anaveri_Hatalari"]["available"] is True
    assert tables["Anaveri_Hatalari"]["row_count"] == 1
    assert tables["Anaveri_Hatalari"]["table"] == "Hatalar_X"


def test_optimizasyon_table_preview_endpoint_returns_rows_and_clamps_limit(app_client) -> None:
    client, flask_app = app_client
    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    with sqlite3.connect(planner_db) as conn:
        conn.execute("CREATE TABLE Full_ORTools_Plan_KPI_Ozet (KPI TEXT, Deger REAL)")
        conn.execute("INSERT INTO Full_ORTools_Plan_KPI_Ozet (KPI, Deger) VALUES (?, ?)", ("Toplam_Uretim_Isi", 12))
        conn.execute("INSERT INTO Full_ORTools_Plan_KPI_Ozet (KPI, Deger) VALUES (?, ?)", ("Toplam_Acik_Talep", 3.5))
        conn.commit()

    response = client.get("/api/optimizasyon/tablo/KPI_Ozet?limit=999")
    assert response.status_code == 200
    body = response.get_json()
    assert body["suffix"] == "KPI_Ozet"
    assert body["table"] == "Full_ORTools_Plan_KPI_Ozet"
    assert body["limit"] == 200
    assert body["row_count"] == 2
    assert body["columns"] == ["KPI", "Deger"]
    assert len(body["rows"]) == 2


def test_optimizasyon_table_preview_endpoint_returns_anaveri_hatalari_from_etl(app_client) -> None:
    client, flask_app = app_client
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
        conn.execute(
            """
            CREATE TABLE Hatalar_X (
                Hata_Tipi TEXT,
                Hata_Aciklamasi TEXT,
                Excel_Duzeltme TEXT,
                Malzeme TEXT,
                "Kalıp" TEXT,
                Detay TEXT
            )
            """
        )
        conn.executemany(
            'INSERT INTO Hatalar_X (Hata_Tipi, Hata_Aciklamasi, Excel_Duzeltme, Malzeme, "Kalıp", Detay) VALUES (?, ?, ?, ?, ?, ?)',
            [
                ("Kalip_Bilgisi_Eksik", "a", "b", "204", "1234", "detay-1"),
                ("Rota_Eksik", "a", "b", "205", "5678", "detay-2"),
            ],
        )
        conn.commit()

    response = client.get("/api/optimizasyon/tablo/Anaveri_Hatalari?limit=1")
    assert response.status_code == 200
    body = response.get_json()
    assert body["suffix"] == "Anaveri_Hatalari"
    assert body["table"] == "Hatalar_X"
    assert body["row_count"] == 2
    assert body["columns"] == ["Hata_Tipi", "Malzeme", "Kalıp", "Detay"]
    assert len(body["rows"]) == 1


def test_optimizasyon_table_preview_endpoint_handles_invalid_requests(app_client) -> None:
    client, flask_app = app_client

    missing_db = client.get("/api/optimizasyon/tablo/KPI_Ozet")
    assert missing_db.status_code == 404

    invalid_suffix = client.get("/api/optimizasyon/tablo/Unknown_Suffix")
    assert invalid_suffix.status_code == 404

    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    with sqlite3.connect(planner_db) as conn:
        conn.execute("CREATE TABLE Full_ORTools_Plan_KPI_Ozet (KPI TEXT, Deger REAL)")
        conn.commit()

    missing_table = client.get("/api/optimizasyon/tablo/Talep_Stok")
    assert missing_table.status_code == 404


def test_optimizasyon_table_export_endpoint_returns_excel_and_handles_invalid_requests(app_client) -> None:
    client, flask_app = app_client

    missing_db = client.get("/api/optimizasyon/excel/KPI_Ozet")
    assert missing_db.status_code == 404

    invalid_suffix = client.get("/api/optimizasyon/excel/Unknown_Suffix")
    assert invalid_suffix.status_code == 404

    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    with sqlite3.connect(planner_db) as conn:
        conn.execute("CREATE TABLE Full_ORTools_Plan_KPI_Ozet (KPI TEXT, Deger REAL)")
        conn.execute("INSERT INTO Full_ORTools_Plan_KPI_Ozet (KPI, Deger) VALUES (?, ?)", ("Toplam_Uretim_Isi", 7))
        conn.commit()

    response = client.get("/api/optimizasyon/excel/KPI_Ozet")
    assert response.status_code == 200
    assert response.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert response.data[:2] == b"PK"

    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"
    with sqlite3.connect(etl_db) as conn:
        conn.execute(
            """
            CREATE TABLE Hatalar_X (
                Hata_Tipi TEXT,
                Hata_Aciklamasi TEXT,
                Excel_Duzeltme TEXT,
                Malzeme TEXT,
                "Kalıp" TEXT,
                Detay TEXT
            )
            """
        )
        conn.execute(
            'INSERT INTO Hatalar_X (Hata_Tipi, Hata_Aciklamasi, Excel_Duzeltme, Malzeme, "Kalıp", Detay) VALUES (?, ?, ?, ?, ?, ?)',
            ("Rota_Eksik", "", "", "204", "1234", "detay"),
        )
        conn.commit()
    anaveri_export = client.get("/api/optimizasyon/excel/Anaveri_Hatalari")
    assert anaveri_export.status_code == 200
    assert anaveri_export.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert anaveri_export.data[:2] == b"PK"

    missing_table = client.get("/api/optimizasyon/excel/Talep_Stok")
    assert missing_table.status_code == 404


def test_optimizasyon_old_group_endpoints_are_removed(app_client) -> None:
    client, _ = app_client
    assert client.get("/api/optimizasyon/tablo/full/KPI_Ozet").status_code == 404
    assert client.get("/api/optimizasyon/tablo/normal/KPI_Ozet").status_code == 404
    assert client.get("/api/optimizasyon/excel/full/KPI_Ozet").status_code == 404
    assert client.get("/api/optimizasyon/simulasyon/full-plan").status_code == 404


def test_optimizasyon_job_runs_planner_and_report_steps(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    commands: list[list[str]] = []

    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")
    (flask_app.config["WORKSPACE_DIR"] / "etl.sqlite").write_bytes(b"db")

    def fake_popen(command, **kwargs):
        commands.append(command)
        return FakeProcess(lines=[f"run-{len(commands)}"], exit_code=0)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    response = client.post("/api/optimizasyon/baslat")
    assert response.status_code == 202

    finished = wait_for_terminal_status(client)
    assert finished["status"] == "success"
    assert finished["type"] == "optimizasyon"
    assert finished["step_count"] == 2
    assert finished["current_step"] == 2
    assert finished["progress_percent"] == 100

    assert len(commands) == 2
    assert commands[0][1] == "hybrid_dqn_planner.py"
    assert "--min-days" in commands[0]
    min_days_idx = commands[0].index("--min-days")
    assert commands[0][min_days_idx + 1] == "3"
    assert commands[1][1] == "aylik_fabrika_hat_raporu.py"

    log_text = "\n".join(finished["log_tail"])
    assert "[adim 1/2]" in log_text
    assert "[adim 2/2]" in log_text


def test_optimizasyon_job_fails_if_report_step_fails(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    commands: list[list[str]] = []

    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")
    (flask_app.config["WORKSPACE_DIR"] / "etl.sqlite").write_bytes(b"db")

    def fake_popen(command, **kwargs):
        commands.append(command)
        if len(commands) == 1:
            return FakeProcess(lines=["planner-ok"], exit_code=0)
        return FakeProcess(lines=["report-fail"], exit_code=2)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    response = client.post("/api/optimizasyon/baslat")
    assert response.status_code == 202

    finished = wait_for_terminal_status(client)
    assert finished["status"] == "failed"
    assert finished["exit_code"] == 2
    assert finished["current_step"] == 2
    assert finished["progress_percent"] == 50
    assert len(commands) == 2

    log_text = "\n".join(finished["log_tail"])
    assert "[adim-hata] Aylik rapor adimi" in log_text


def test_optimizasyon_failed_job_keeps_last_known_weighted_progress(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    commands: list[list[str]] = []

    (flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite").write_bytes(b"db")
    (flask_app.config["WORKSPACE_DIR"] / "etl.sqlite").write_bytes(b"db")

    step2_signal = (
        f'{JOB_PROGRESS_PREFIX}'
        '{"percent":20,"phase_code":"report_write","phase_label":"Rapor yazimi calisiyor"}'
    )

    def fake_popen(command, **kwargs):
        commands.append(command)
        if len(commands) == 1:
            return FakeProcess(lines=["planner-ok"], exit_code=0)
        return FakeProcess(lines=[step2_signal, "report-fail"], exit_code=2)

    monkeypatch.setattr("app.subprocess.Popen", fake_popen)

    response = client.post("/api/optimizasyon/baslat")
    assert response.status_code == 202

    finished = wait_for_terminal_status(client)
    assert finished["status"] == "failed"
    assert finished["exit_code"] == 2
    assert finished["step_progress_percent"] == 20
    assert finished["phase_code"] == "report_write"
    assert finished["phase_label"] == "Rapor yazimi calisiyor"
    assert finished["progress_percent"] == 60

    log_text = "\n".join(finished["log_tail"])
    assert "report-fail" in log_text
    assert JOB_PROGRESS_PREFIX not in log_text


def test_optimizasyon_report_preview_endpoints_return_sheet_rows(app_client) -> None:
    client, flask_app = app_client
    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Aylik_Uretim"
    ws.append(["Kod", "2026-01", "Toplam"])
    ws.append(["10-20-A", 12.5, 12.5])
    ws.append(["Genel Toplam", 12.5, 12.5])
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    workbook.create_sheet("Yuklenecek Uretim Plani")
    workbook.save(report_path)

    tables = client.get("/api/optimizasyon/raporlar")
    assert tables.status_code == 200
    tables_body = tables.get_json()
    assert tables_body["file_exists"] is True
    assert tables_body["output"] == "aylik_uretim_fabrika_firin_hat.xlsx"
    sheet_map = {item["sheet"]: item for item in tables_body["sheets"]}
    assert sheet_map["Aylik_Uretim"]["available"] is True
    assert sheet_map["Aylik_Uretim"]["row_count"] == 2

    preview = client.get("/api/optimizasyon/rapor/Aylik_Uretim?limit=1")
    assert preview.status_code == 200
    preview_body = preview.get_json()
    assert preview_body["sheet"] == "Aylik_Uretim"
    assert preview_body["title"] == "Aylik Uretim"
    assert preview_body["columns"] == ["Kod", "2026-01", "Toplam"]
    assert preview_body["row_count"] == 2
    assert preview_body["limit"] == 1
    assert len(preview_body["rows"]) == 1
    assert preview_body["rows"][0][0] == "10-20-A"


def test_optimizasyon_report_preview_ignores_empty_rows_and_counts_only_data(app_client) -> None:
    client, flask_app = app_client
    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Renk_Bazli_Fabrika_Ozet"
    ws.append(["Fabrika", "Tip", "Renk", "2026-01"])
    ws.append(["5001", "Uretim", "RENKSIZ", 12.5])
    ws.append([None, None, None, None])
    ws.append(["5001", "Karsilanan", "Toplam", 11.3])
    workbook.create_sheet("Aylik_Uretim")
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Yuklenecek Uretim Plani")
    workbook.save(report_path)

    catalog = client.get("/api/optimizasyon/raporlar")
    assert catalog.status_code == 200
    catalog_map = {item["sheet"]: item for item in catalog.get_json()["sheets"]}
    assert catalog_map["Renk_Bazli_Fabrika_Ozet"]["available"] is True
    assert catalog_map["Renk_Bazli_Fabrika_Ozet"]["row_count"] == 2

    preview = client.get("/api/optimizasyon/rapor/Renk_Bazli_Fabrika_Ozet?limit=all")
    assert preview.status_code == 200
    body = preview.get_json()
    assert body["row_count"] == 2
    assert len(body["rows"]) == 2
    assert body["rows"][0][0] == "5001"
    assert body["rows"][1][1] == "Karsilanan"


def test_optimizasyon_report_export_endpoint_returns_excel(app_client) -> None:
    client, flask_app = app_client
    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Aylik_Uretim"
    ws.append(["Kod", "Toplam"])
    ws.append(["10-20-A", 12.5])
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    workbook.create_sheet("Yuklenecek Uretim Plani")
    workbook.save(report_path)

    response = client.get("/api/optimizasyon/rapor-excel/Aylik_Uretim")
    assert response.status_code == 200
    assert response.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert response.data[:2] == b"PK"


def test_optimizasyon_report_preview_supports_unit_parameter_and_metadata(app_client) -> None:
    client, flask_app = app_client
    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Aylik_Uretim"
    ws.append(["Kod", "2026-01", "Toplam"])
    ws.append(["10-20-A", 12.5, 12.5])
    ws_adet = workbook.create_sheet("Aylik_Uretim_Adet")
    ws_adet.append(["Kod", "2026-01", "Toplam"])
    ws_adet.append(["10-20-A", 12500, 12500])
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    ws_color = workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    ws_color.append(["Fabrika", "Tip", "Renk", "2026-01"])
    ws_color.append(["5001", "Karsilanan", "Toplam", 1.2])
    ws_color_adet = workbook.create_sheet("Renk_Bazli_Fabrika_Ozet_Adet")
    ws_color_adet.append(["Fabrika", "Tip", "Renk", "2026-01"])
    ws_color_adet.append(["5001", "Karsilanan", "Toplam", 1200])
    ws_uss = workbook.create_sheet("USS")
    ws_uss.append(["Tip", "2026-01", "Toplam"])
    ws_uss.append(["Uretilen Talep", 8.4, 8.4])
    ws_uss.append(["Donem Sonu Stok", 3.1, 3.1])
    ws_uss_adet = workbook.create_sheet("USS_Adet")
    ws_uss_adet.append(["Tip", "2026-01", "Toplam"])
    ws_uss_adet.append(["Uretilen Talep", 8400, 8400])
    ws_uss_adet.append(["Donem Sonu Stok", 3100, 3100])
    ws_upload = workbook.create_sheet("Yuklenecek Uretim Plani")
    ws_upload.append(["ItemCode", "LocationCode", "Period", "SupplyCategory", "SupplyQuantity", "SupplyType", "UnitOfMeasure"])
    ws_upload.append(["170", "5001", "1.03.2026", "", 242139, "Production", "ADT"])
    workbook.save(report_path)

    ton_preview = client.get("/api/optimizasyon/rapor/Aylik_Uretim?limit=all&unit=ton")
    assert ton_preview.status_code == 200
    ton_body = ton_preview.get_json()
    assert ton_body["requested_unit"] == "ton"
    assert ton_body["effective_unit"] == "ton"
    assert ton_body["unit_locked"] is False
    assert ton_body["source_sheet"] == "Aylik_Uretim"
    assert ton_body["rows"][0][1] == 12.5

    adet_preview = client.get("/api/optimizasyon/rapor/Aylik_Uretim?limit=all&unit=adet")
    assert adet_preview.status_code == 200
    adet_body = adet_preview.get_json()
    assert adet_body["requested_unit"] == "adet"
    assert adet_body["effective_unit"] == "adet"
    assert adet_body["unit_locked"] is False
    assert adet_body["source_sheet"] == "Aylik_Uretim_Adet"
    assert adet_body["rows"][0][1] == 12500

    uss_ton_preview = client.get("/api/optimizasyon/rapor/USS?limit=all&unit=ton")
    assert uss_ton_preview.status_code == 200
    uss_ton_body = uss_ton_preview.get_json()
    assert uss_ton_body["requested_unit"] == "ton"
    assert uss_ton_body["effective_unit"] == "ton"
    assert uss_ton_body["source_sheet"] == "USS"
    assert uss_ton_body["rows"][0][1] == 8.4
    assert uss_ton_body["rows"][1][0] == "Donem Sonu Stok"
    assert uss_ton_body["rows"][1][1] == 3.1

    uss_adet_preview = client.get("/api/optimizasyon/rapor/USS?limit=all&unit=adet")
    assert uss_adet_preview.status_code == 200
    uss_adet_body = uss_adet_preview.get_json()
    assert uss_adet_body["requested_unit"] == "adet"
    assert uss_adet_body["effective_unit"] == "adet"
    assert uss_adet_body["source_sheet"] == "USS_Adet"
    assert uss_adet_body["rows"][0][1] == 8400
    assert uss_adet_body["rows"][1][0] == "Donem Sonu Stok"
    assert uss_adet_body["rows"][1][1] == 3100


def test_optimizasyon_report_preview_regenerates_missing_unit_sheet(app_client, monkeypatch) -> None:
    client, flask_app = app_client
    workspace = flask_app.config["WORKSPACE_DIR"]
    report_path = workspace / "aylik_uretim_fabrika_firin_hat.xlsx"
    (workspace / "planlama.sqlite").touch()
    (workspace / "etl.sqlite").touch()

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Aylik_Uretim"
    ws.append(["Kod", "2026-01", "Toplam"])
    ws.append(["10-20-A", 12.5, 12.5])
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    workbook.create_sheet("Yuklenecek Uretim Plani")
    workbook.save(report_path)

    class FakeCompleted:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_run(command, **kwargs):
        assert "aylik_fabrika_hat_raporu.py" in command[1]
        wb = load_workbook(report_path)
        if "Aylik_Uretim_Adet" not in wb.sheetnames:
            ws_adet = wb.create_sheet("Aylik_Uretim_Adet")
            ws_adet.append(["Kod", "2026-01", "Toplam"])
            ws_adet.append(["10-20-A", 12500, 12500])
        wb.save(report_path)
        wb.close()
        return FakeCompleted()

    monkeypatch.setattr(app_module.subprocess, "run", fake_run)

    response = client.get("/api/optimizasyon/rapor/Aylik_Uretim?limit=all&unit=adet")
    assert response.status_code == 200
    body = response.get_json()
    assert body["effective_unit"] == "adet"
    assert body["source_sheet"] == "Aylik_Uretim_Adet"
    assert body["rows"][0][1] == 12500


def test_optimizasyon_report_preview_rejects_invalid_unit(app_client) -> None:
    client, flask_app = app_client
    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Aylik_Uretim"
    ws.append(["Kod", "Toplam"])
    ws.append(["10-20-A", 12.5])
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    workbook.create_sheet("Yuklenecek Uretim Plani")
    workbook.save(report_path)

    response = client.get("/api/optimizasyon/rapor/Aylik_Uretim?unit=kg")
    assert response.status_code == 400
    assert "ton veya adet" in response.get_json()["error"]


def test_optimizasyon_report_preview_locks_upload_plan_to_adet(app_client) -> None:
    client, flask_app = app_client
    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Yuklenecek Uretim Plani"
    ws.append(["ItemCode", "LocationCode", "Period", "SupplyCategory", "SupplyQuantity", "SupplyType", "UnitOfMeasure"])
    ws.append(["170", "5001", "1.03.2026", "", 242139, "Production", "ADT"])
    workbook.create_sheet("Aylik_Uretim")
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    workbook.save(report_path)

    preview = client.get("/api/optimizasyon/rapor/Yuklenecek%20Uretim%20Plani?limit=all&unit=ton")
    assert preview.status_code == 200
    body = preview.get_json()
    assert body["requested_unit"] == "ton"
    assert body["effective_unit"] == "adet"
    assert body["unit_locked"] is True
    assert body["source_sheet"] == "Yuklenecek Uretim Plani"
    assert "sabit adet" in body["unit_note"].lower()


def test_optimizasyon_report_export_endpoint_accepts_unit_parameter(app_client) -> None:
    client, flask_app = app_client
    report_path = flask_app.config["WORKSPACE_DIR"] / "aylik_uretim_fabrika_firin_hat.xlsx"

    workbook = Workbook()
    ws = workbook.active
    ws.title = "Aylik_Uretim_Adet"
    ws.append(["Kod", "Toplam"])
    ws.append(["10-20-A", 12500])
    workbook.create_sheet("Aylik_Uretim")
    workbook.create_sheet("Aylik_Uretim_Firin_Cekisi")
    workbook.create_sheet("Aylik_Uretim_Oran")
    workbook.create_sheet("Aylik_Uretim_Degisim_Sayisi")
    workbook.create_sheet("Renk_Bazli_Fabrika_Ozet")
    workbook.create_sheet("Yuklenecek Uretim Plani")
    workbook.save(report_path)

    response = client.get("/api/optimizasyon/rapor-excel/Aylik_Uretim?unit=adet")
    assert response.status_code == 200
    assert response.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert response.data[:2] == b"PK"


def test_frontend_scripts_include_tip_quick_filter_and_hide_hat_toggle() -> None:
    project_root = Path(__file__).resolve().parents[1]
    detail_js = (project_root / "static" / "js" / "optimizasyon-tablo-detay.js").read_text(encoding="utf-8")
    common_js = (project_root / "static" / "js" / "common.js").read_text(encoding="utf-8")

    assert '"Uretim", "Stok", "Karsilanan"' in detail_js
    assert "Karsilanamayan" not in detail_js
    assert 'textColumns = ["Kod", "ItemCode", "LocationCode", "Fabrika"]' in detail_js
    assert 'reportSlug === "aylik-uretim-degisim-sayisi"' in detail_js
    assert 'reportSlug === "uss"' in detail_js
    assert "textColumnIndexes.has(columnIndex)" in common_js
    assert "formatMonthToken" in common_js
    assert "formatPreviewFilterText" in common_js
    assert "toggle-hide-hat-rows" in common_js
    assert "Hatti Gizle" in common_js


def test_optimizasyon_simulation_endpoint_requires_plan_table(app_client) -> None:
    client, flask_app = app_client
    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    with sqlite3.connect(planner_db) as conn:
        conn.execute("CREATE TABLE dummy (id INTEGER)")
        conn.commit()

    response = client.get("/api/optimizasyon/simulasyon/plan")
    assert response.status_code == 404
    assert "Plan uretim tablosu" in response.get_json()["error"]


def test_optimizasyon_simulation_endpoint_returns_lanes_and_jobs(app_client) -> None:
    client, flask_app = app_client
    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    with sqlite3.connect(planner_db) as conn:
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Uretim_Isleri (
                Is_ID INTEGER PRIMARY KEY,
                Malzeme TEXT,
                Fabrika TEXT,
                Firin TEXT,
                Hat TEXT,
                Baslangic_Tarihi TEXT,
                Bitis_Tarihi TEXT,
                Uretim_Gun_Sayisi INTEGER,
                Toplam_Uretim_Miktari REAL,
                Toplam_Firin_Cekisi REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Uretim_Isleri
            (Is_ID, Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi, Uretim_Gun_Sayisi, Toplam_Uretim_Miktari, Toplam_Firin_Cekisi)
            VALUES
            (1, 'M-100', '10', '20', 'A', '2026-01-01', '2026-01-03', 3, 260, 3.0),
            (2, 'M-200', '10', '20', 'B', '2026-01-02', '2026-01-05', 4, 300, 4.2)
            """
        )
        conn.commit()

    response = client.get("/api/optimizasyon/simulasyon/plan?limit=100")
    assert response.status_code == 200
    body = response.get_json()
    assert body["table"] == "Full_ORTools_Plan_Uretim_Isleri"
    assert body["lane_count"] == 2
    assert body["job_count"] == 2
    assert body["skipped_rows"] == 0
    assert len(body["lanes"]) == 2
    assert len(body["jobs"]) == 2
    assert body["color_source"] == "Renk_Plani_X"
    assert body["color_source_fallback"] is True
    assert body["furnace_color_schedule"] == []
    first_job = body["jobs"][0]
    assert first_job["lane_id"] == "10/20/A"
    assert first_job["start_iso"].startswith("2026-01-01")


def test_optimizasyon_simulation_endpoint_returns_furnace_color_schedule_when_available(app_client) -> None:
    client, flask_app = app_client
    planner_db = flask_app.config["WORKSPACE_DIR"] / "planlama.sqlite"
    etl_db = flask_app.config["WORKSPACE_DIR"] / "etl.sqlite"

    with sqlite3.connect(planner_db) as conn:
        conn.execute(
            """
            CREATE TABLE Full_ORTools_Plan_Uretim_Isleri (
                Is_ID INTEGER PRIMARY KEY,
                Malzeme TEXT,
                Fabrika TEXT,
                Firin TEXT,
                Hat TEXT,
                Baslangic_Tarihi TEXT,
                Bitis_Tarihi TEXT,
                Uretim_Gun_Sayisi INTEGER,
                Toplam_Uretim_Miktari REAL,
                Toplam_Firin_Cekisi REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO Full_ORTools_Plan_Uretim_Isleri
            (Is_ID, Malzeme, Fabrika, Firin, Hat, Baslangic_Tarihi, Bitis_Tarihi, Uretim_Gun_Sayisi, Toplam_Uretim_Miktari, Toplam_Firin_Cekisi)
            VALUES
            (1, 'M-100', '10', '20', 'A', '2026-01-01', '2026-01-03', 3, 260, 3.0)
            """
        )
        conn.commit()

    with sqlite3.connect(etl_db) as conn:
        conn.execute(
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
        conn.execute(
            """
            INSERT INTO Renk_Plani_X
            (Fabrika, Firin, "Başlangıç Tarihi", "Bitiş Tarihi", Renk)
            VALUES
            ('10', '20', '2026-01-01 00:00:00', '2026-01-31 23:59:59', 'DARK GREEN')
            """
        )
        conn.commit()

    response = client.get("/api/optimizasyon/simulasyon/plan?limit=100")
    assert response.status_code == 200
    body = response.get_json()
    assert body["color_source"] == "Renk_Plani_X"
    assert body["color_source_fallback"] is False
    assert len(body["furnace_color_schedule"]) == 1
    assert body["furnace_color_schedule"][0]["fabrika"] == "10"
    assert body["furnace_color_schedule"][0]["firin"] == "20"
    assert body["furnace_color_schedule"][0]["renk"] == "DARK GREEN"
