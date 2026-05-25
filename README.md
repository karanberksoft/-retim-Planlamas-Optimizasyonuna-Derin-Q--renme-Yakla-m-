# DQL - Uretim Planlama ve Hibrit DQN

Bu proje, Excel'den gelen talep ve anaveriyi ETL adimlari ile duzenleyip SQLite'a tasir, ardindan hibrit planlayici ile uretim plani uretir ve aylik rapor ciktisi verir. Uygulama Flask tabanli bir web arayuz ve JSON API sunar.

## 1) Proje nasil calisir?

Uctan uca akis:

1. Excel dosyasi yuklenir (`/api/dosya/yukle`) ve `data.xlsx` olarak kaydedilir.
2. Veri hazirlama calistirilir (`/api/veri-hazirlama/baslat`).
   - `etl.py` calisir.
   - `etl.sqlite` ve `planlama.sqlite` guncellenir.
3. Optimizasyon calistirilir (`/api/optimizasyon/baslat`).
   - 1. adim: `hybrid_dqn_planner.py` (plan tablolari)
   - 2. adim: `aylik_fabrika_hat_raporu.py` (Excel rapor)
4. Sonuclar tablolar, rapor sayfalari ve simulasyon API'leri ile goruntulenir.
5. Istege bagli olarak DQN model egitimi (`/api/optimizasyon/model-egit`) ile `models/dqn_policy.pt` ve metadata dosyasi uretilir/guncellenir.

Is adimi yurutme mantigi `app.py` icindeki `JobManager` ile yonetilir:

- Ayni anda tek bir is calisir.
- Durum/progress bilgisi `/api/is/durum` endpointinden izlenir.
- Uzun suren komutlar log ve yuzde bilgisiyle asenkron yurur.

Not: Proje klasorunde zaten bir `data.xlsx` varsa, bunu dogrudan kaynak Excel olarak kullanabilirsiniz (yeniden yukleme zorunlu degil).

## 2) Temel dosyalar ve gorevleri

- `app.py`: Flask uygulamasi, endpointler, is orkestrasyonu, tablo/rapor preview ve export.
- `etl.py`: Excel -> ETL/planlama veritabani donusumu.
- `hybrid_dqn_planner.py`: Baseline + DQN secimli plan uretimi.
- `codex-ortools_planner.py`: Planlama cekirdegi ve tablo ciktisi.
- `aylik_fabrika_hat_raporu.py`: Aylik Excel rapor sayfalarini uretir.
- `train_dqn.py`: DQN model egitimi.
- `dqn_env.py`, `dqn_agent.py`: DQN ortam, ozellik vektoru, policy yukleme/egitim.
- `templates/`, `static/`: UI sayfalari, JS/CSS.

## 3) Bilgisayar kurulumu

### 3.1 Gereksinimler

- Python 3.11+ (onerilen: 3.11)
- pip
- (Opsiyonel) Node.js 18+ ve npm (Tailwind CSS derlemek icin)
- (Opsiyonel) Git

### 3.2 Proje ortami

Windows (PowerShell):

```powershell
cd C:\path\to\dql
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install flask pandas openpyxl pytest
```

macOS / Linux:

```bash
cd /path/to/dql
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install flask pandas openpyxl pytest
```

DQN egitimi/model kullanimi icin PyTorch kurun:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

GPU kurulumu gerekiyorsa kendi CUDA surumunuza uygun PyTorch paketini kullanin.

### 3.3 Frontend (opsiyonel)

`static/css/tailwind.generated.css` dosyasini yeniden uretmek icin:

```bash
npm install
npm run build:css
```

## 4) Uygulamayi calistirma

```bash
python app.py
```

Tarayicidan acin:

- `http://127.0.0.1:5000`

Excel girisi:

- Klasordeki mevcut `data.xlsx` dosyasini dogrudan kullanabilirsiniz.
- Isterseniz arayuzden yeni dosya yukleyip `data.xlsx` uzerine yazabilirsiniz.

## 5) Endpointler ve gorevleri

### 5.1 Sayfa endpointleri (UI)

| Method | Endpoint | Gorev |
|---|---|---|
| GET | `/` | Ana panel ve artefakt durum ozeti |
| GET | `/veri-hazirlama` | Veri hazirlama ekrani |
| GET | `/optimizasyon` | Optimizasyon ekrani |
| GET | `/optimizasyon/tablolar` | Tum tablo/sayfa kartlari |
| GET | `/optimizasyon/tablolar/<slug>` | Tek tablo detay sayfasi |
| GET | `/algoritma-nasil-calisir` | Algoritma aciklama dokumani |
| GET | `/surec-akisi` | Surec akisi gorseli/dokumani |
| GET | `/optimizasyon/simulasyon` | Simulasyon ekrani |

### 5.2 API endpointleri

| Method | Endpoint | Gorev | Not |
|---|---|---|---|
| GET | `/api/is/durum` | Aktif/son isin durumunu ve log tail'i doner | `status`, `progress_percent`, `phase_code`, `log_tail` vb. |
| GET | `/api/veri-hazirlama/tablolar` | ETL tablo katalog ozeti | `db_exists`, `tables[]` |
| GET | `/api/veri-hazirlama/tablo/<table_name>` | ETL tablo preview | `?limit=20` varsayilan, `max=200`, `all` destekli |
| GET | `/api/veri-hazirlama/excel/<table_name>` | ETL tablosunu xlsx disa aktarir | Dosya indirir |
| GET | `/api/optimizasyon/tablolar` | Planlama tablo katalog ozeti | `db_exists`, `tables[]` |
| GET | `/api/optimizasyon/tablo/<suffix>` | Planlama tablo preview | `?limit=20` varsayilan, `max=200`, `all` destekli |
| GET | `/api/optimizasyon/excel/<suffix>` | Planlama tablosunu xlsx disa aktarir | Dosya indirir |
| GET | `/api/optimizasyon/raporlar` | Aylik rapor sayfa katalogu | `file_exists`, `sheets[]` |
| GET | `/api/optimizasyon/rapor/<sheet_name>` | Rapor sayfasi preview | `?limit=` + `?unit=ton|adet` |
| GET | `/api/optimizasyon/rapor-excel/<sheet_name>` | Rapor sayfasini xlsx disa aktarir | `?unit=ton|adet` |
| GET | `/api/optimizasyon/simulasyon/plan` | Simulasyon icin lane/job JSON'u | `?limit=5000` varsayilan, `max=20000` |
| POST | `/api/dosya/yukle` | Excel dosyasi yukler | `multipart/form-data`, alan: `file` |
| POST | `/api/veri-hazirlama/baslat` | ETL isini baslatir | `etl.py` calisir |
| POST | `/api/optimizasyon/baslat` | Optimizasyon + aylik rapor isini baslatir | JSON: `min_days` (1-30), varsayilan 3 |
| POST | `/api/optimizasyon/model-egit` | DQN model egitim isini baslatir | JSON: `min_days`, `episodes`, `batch_size`, `buffer_size` |

### 5.3 DQN egitim parametre sinirlari

- `min_days`: 1-30
- `episodes`: 1-5000
- `batch_size`: 1-512
- `buffer_size`: 128-100000

Varsayilanlar:

- `min_days=3`
- `episodes=100`
- `batch_size=32`
- `buffer_size=4096`

## 6) Uretilen artefaktlar

- `data.xlsx`: Yuklenen aktif kaynak dosya
- `.uploads/active_data.xlsx`: `data.xlsx` kilitliyse gecici aktif kaynak
- `etl.sqlite`: Veri hazirlama ciktilari ve log tablolari
- `planlama.sqlite`: Planlama cikti tablolari
- `aylik_uretim_fabrika_firin_hat.xlsx`: Aylik rapor dosyasi
- `models/dqn_policy.pt`: DQN model agirliklari
- `models/dqn_policy.json`: DQN metadata ve benchmark ozetleri

## 7) Ornek API kullanimlari

Optimizasyon baslat (min_days=5):

```bash
curl -X POST http://127.0.0.1:5000/api/optimizasyon/baslat \
  -H "Content-Type: application/json" \
  -d '{"min_days":5}'
```

DQN egitimi baslat:

```bash
curl -X POST http://127.0.0.1:5000/api/optimizasyon/model-egit \
  -H "Content-Type: application/json" \
  -d '{"min_days":3,"episodes":100,"batch_size":32,"buffer_size":4096}'
```

Is durumunu izle:

```bash
curl http://127.0.0.1:5000/api/is/durum
```

## 8) Testler

Tum testler:

```bash
pytest
```

Sadece uygulama endpoint testleri:

```bash
pytest tests/test_app.py
```

## 9) Sik gorulen hatalar

- `etl.sqlite bulunamadi`: Once `/api/veri-hazirlama/baslat` calistirin.
- `planlama.sqlite bulunamadi`: ETL adimindan sonra optimizasyonu calistirin.
- `Aylik rapor dosyasi bulunamadi`: Optimizasyon isi ikinci adimda raporu uretir; is durumunu kontrol edin.
- `data.xlsx kilitli`: Uygulama dosyayi `.uploads/active_data.xlsx` altina stage ederek ETL'de kullanir.
