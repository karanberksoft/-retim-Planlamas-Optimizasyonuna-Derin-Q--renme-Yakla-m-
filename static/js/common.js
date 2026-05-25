(function () {
  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function formatDate(value) {
    if (!value) {
      return "-";
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
      return String(value);
    }
    return date.toLocaleString("tr-TR");
  }

  function formatDuration(value) {
    const seconds = Number(value);
    if (!Number.isFinite(seconds) || seconds < 0) {
      return "-";
    }
    const total = Math.round(seconds);
    const mins = Math.floor(total / 60);
    const secs = total % 60;
    const hours = Math.floor(mins / 60);
    const remMins = mins % 60;
    if (hours > 0) {
      return `${hours} sa ${remMins} dk ${secs} sn`;
    }
    if (mins > 0) {
      return `${mins} dk ${secs} sn`;
    }
    return `${secs} sn`;
  }

  function statusLabel(status) {
    const map = {
      idle: "Beklemede",
      queued: "Sirada",
      running: "Calisiyor",
      success: "Basarili",
      failed: "Basarisiz",
    };
    return map[status] || status || "-";
  }

  async function fetchJson(url, options) {
    const response = await fetch(url, options || {});
    let data = {};
    try {
      data = await response.json();
    } catch (_err) {
      data = {};
    }
    return { response, data };
  }

  function toast(text, level) {
    if (typeof Swal === "undefined") {
      return;
    }
    const iconMap = { ok: "success", warn: "warning", error: "error", bad: "error" };
    Swal.fire({
      toast: true,
      position: "top-end",
      icon: iconMap[level] || "info",
      title: text,
      showConfirmButton: false,
      timer: 2600,
      timerProgressBar: true,
      background: "#0f172a",
      color: "#e2e8f0",
    });
  }

  function setNotice(element, text, level) {
    element.className = "rounded-xl border px-4 py-3 text-sm font-semibold";
    const themeMap = {
      ok: "border-emerald-300/60 bg-emerald-100/70 text-emerald-900",
      warn: "border-amber-300/60 bg-amber-100/80 text-amber-900",
      error: "border-rose-300/60 bg-rose-100/80 text-rose-900",
      bad: "border-rose-300/60 bg-rose-100/80 text-rose-900",
    };
    element.classList.add(...((themeMap[level] || themeMap.ok).split(" ")));
    element.textContent = text;
    toast(text, level);
  }

  function setBadgeState(element, status) {
    element.className = "inline-flex items-center rounded-full border px-3 py-1 text-xs font-bold uppercase tracking-wide";
    if (status === "running") {
      element.classList.add("border-cyan-300/70", "bg-cyan-100/70", "text-cyan-900");
    } else if (status === "success") {
      element.classList.add("border-emerald-300/70", "bg-emerald-100/70", "text-emerald-900");
    } else if (status === "failed") {
      element.classList.add("border-rose-300/70", "bg-rose-100/70", "text-rose-900");
    } else {
      element.classList.add("border-slate-300/70", "bg-slate-100/70", "text-slate-700");
    }
    element.textContent = statusLabel(status);
  }

  function jobTypeLabel(type) {
    const map = {
      veri_hazirlama: "Veri Hazirlama",
      optimizasyon: "Optimizasyon",
      dqn_egitim: "DQN Model Egitimi",
    };
    return map[type] || type || "Islem";
  }

  function randomMotivation(type) {
    const quotesByType = {
      veri_hazirlama: [
        "Temiz veri, guclu planlamanin temelidir.",
        "Her satir duzeldiginde kararlar netlesir.",
        "Disiplinli hazirlik, hizli sonuc getirir.",
      ],
      optimizasyon: [
        "Dogru plan, dogru zamanda dogru kapasite demektir.",
        "Sistematik ilerleyis en guclu hizlandiricidir.",
        "Sabirli analiz, en iyi plana ulastirir.",
      ],
      dqn_egitim: [
        "Her egitim turu, politikanin karar kalitesini biraz daha netlestirir.",
        "Biriken deneyim, modelin en guclu sermayesidir.",
        "Sabirli egitim, daha guvenli hibrit kararlar getirir.",
      ],
    };
    const pool = quotesByType[type] || [
      "Sistem adim adim ilerliyor. Sonuca yakinsiniz.",
      "Tutarlilik, kaliteli ciktiyi garantiler.",
    ];
    return pool[Math.floor(Math.random() * pool.length)];
  }

  function computeJobProgressState(job) {
    const stepCount = Number(job && job.step_count ? job.step_count : 0);
    const currentStep = Number(job && job.current_step ? job.current_step : 0);
    const status = (job && job.status) || "idle";
    const stepLabel = (job && job.current_step_label) || "";
    const phaseLabel = (job && job.phase_label) || "";
    const hasStepProgress = job && typeof job.step_progress_percent !== "undefined" && job.step_progress_percent !== null;

    let stepProgress = Number(hasStepProgress ? job.step_progress_percent : NaN);
    if (Number.isFinite(stepProgress)) {
      stepProgress = Math.max(0, Math.min(100, Math.round(stepProgress)));
    }

    let percent = Number(job && typeof job.progress_percent !== "undefined" ? job.progress_percent : NaN);
    if (!Number.isFinite(percent)) {
      if (status === "success") {
        percent = 100;
      } else if (status === "running" && stepCount > 0) {
        if (Number.isFinite(stepProgress)) {
          const completed = Math.max(0, Math.min((currentStep || 1) - 1, stepCount));
          percent = Math.min(99, Math.round(((completed + (stepProgress / 100)) / stepCount) * 100));
        } else {
          percent = Math.min(99, Math.round((Math.max(0, Math.min(currentStep, stepCount)) / stepCount) * 100));
        }
      } else {
        percent = 0;
      }
    }
    percent = Math.max(0, Math.min(100, Math.round(percent)));

    let phaseText = phaseLabel || stepLabel || "";
    let stepText = "Adim bilgisi bekleniyor";
    if (status === "queued") {
      stepText = "Is sirada";
      phaseText = phaseText || "Hazirlaniyor";
    } else if (status === "running" && stepCount > 0) {
      const safeStep = Math.max(1, Math.min(currentStep || 1, stepCount));
      phaseText = phaseText || "Asama bilgisi bekleniyor";
      stepText = `Adim ${safeStep}/${stepCount} · ${phaseText}`;
    } else if (status === "success") {
      stepText = "Tamamlandi";
      phaseText = phaseText || "Tum adimlar tamamlandi";
    } else if (status === "failed") {
      stepText = "Hata ile durdu";
      phaseText = phaseText || "Calisma hata aninda sonlandi";
    } else {
      stepText = "Beklemede";
      phaseText = phaseText || "Beklemede";
    }

    return { percent, stepText, phaseText };
  }

  function createJobWaitAlert(expectedType) {
    let trackedJobId = null;

    function updateWaitProgress(job) {
      if (typeof Swal === "undefined") {
        return;
      }
      const container = Swal.getHtmlContainer();
      if (!container) {
        return;
      }
      const progressEl = container.querySelector("[data-role='wait-progress']");
      const stepEl = container.querySelector("[data-role='wait-step']");
      const phaseEl = container.querySelector("[data-role='wait-phase']");
      const barEl = container.querySelector("[data-role='wait-progress-bar']");
      const { percent, stepText, phaseText } = computeJobProgressState(job || {});
      if (progressEl) {
        progressEl.textContent = `%${percent}`;
      }
      if (stepEl) {
        stepEl.textContent = stepText;
      }
      if (phaseEl) {
        phaseEl.textContent = `Asama: ${phaseText}`;
      }
      if (barEl) {
        barEl.style.width = `${percent}%`;
      }
    }

    function showWait(jobType, job) {
      if (typeof Swal === "undefined") {
        return;
      }
      const label = jobTypeLabel(jobType);
      const quote = randomMotivation(jobType);
      Swal.fire({
        title: `${label} Calisiyor`,
        html: `
          <div style="font-size:14px;color:#cbd5e1;margin-bottom:8px;">Lutfen bekleyin, islem devam ediyor...</div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px;">
            <span style="font-size:12px;color:#94a3b8;text-transform:uppercase;letter-spacing:.08em;">Ilerleme</span>
            <strong data-role="wait-progress" style="font-size:14px;color:#e2e8f0;">%0</strong>
          </div>
          <div style="height:8px;background:#334155;border-radius:999px;overflow:hidden;margin-bottom:8px;">
            <div data-role="wait-progress-bar" style="height:8px;width:0%;background:#06b6d4;transition:width .35s ease;border-radius:999px;"></div>
          </div>
          <div data-role="wait-step" style="font-size:12px;color:#93c5fd;margin-bottom:8px;">Adim bilgisi bekleniyor</div>
          <div data-role="wait-phase" style="font-size:12px;color:#cbd5e1;margin-bottom:8px;">Asama: Bekleniyor</div>
          <div style="font-size:13px;color:#93c5fd;">"${quote}"</div>
        `,
        background: "#0f172a",
        color: "#e2e8f0",
        allowOutsideClick: false,
        allowEscapeKey: false,
        showConfirmButton: false,
        didOpen: () => {
          Swal.showLoading();
          updateWaitProgress(job || {});
        },
      });
    }

    function finalize(jobType, status, job) {
      if (typeof Swal === "undefined") {
        return;
      }
      const label = jobTypeLabel(jobType);
      const duration = formatDuration(job && job.duration_seconds);
      const durationText = duration === "-" ? "" : ` Son calisma suresi: ${duration}.`;
      if (status === "success") {
        Swal.fire({
          icon: "success",
          title: `${label} Tamamlandi`,
          text: `Islem basariyla sonlandi.${durationText}`,
          confirmButtonText: "Tamam",
          background: "#f8fafc",
        });
      } else {
        Swal.fire({
          icon: "error",
          title: `${label} Basarisiz`,
          text: `Islem hata ile bitti. Loglari kontrol edin.${durationText}`,
          confirmButtonText: "Tamam",
          background: "#f8fafc",
        });
      }
    }

    return {
      sync(job) {
        const typeMatches = job && job.type === expectedType;
        const status = (job && job.status) || "idle";
        const jobId = job && job.job_id;
        const running = typeMatches && (status === "queued" || status === "running") && Boolean(jobId);

        if (running && trackedJobId !== jobId) {
          trackedJobId = jobId;
          showWait(expectedType, job);
          return;
        }
        if (running && trackedJobId === jobId) {
          updateWaitProgress(job);
          return;
        }

        if (
          trackedJobId &&
          jobId === trackedJobId &&
          typeMatches &&
          (status === "success" || status === "failed")
        ) {
          trackedJobId = null;
          finalize(expectedType, status, job);
        }
      },
      reset() {
        trackedJobId = null;
      },
    };
  }

  function renderJobPanel(job, elements) {
    const status = job.status || "idle";
    const { percent: progress, stepText, phaseText } = computeJobProgressState(job);

    elements.type.textContent = job.type || "-";
    elements.status.textContent = statusLabel(status);
    elements.exit.textContent = job.exit_code === null || typeof job.exit_code === "undefined" ? "-" : String(job.exit_code);
    elements.created.textContent = formatDate(job.created_at);
    elements.started.textContent = formatDate(job.started_at);
    elements.finished.textContent = formatDate(job.finished_at);
    if (elements.duration) {
      elements.duration.textContent = formatDuration(job.duration_seconds);
    }
    setBadgeState(elements.pill, status);
    elements.log.textContent = (job.log_tail || []).join("\n");
    elements.log.scrollTop = elements.log.scrollHeight;

    if (elements.progress) {
      elements.progress.textContent = `${progress}%`;
    }
    if (elements.progressBar) {
      elements.progressBar.style.width = `${progress}%`;
      elements.progressBar.className = "h-2.5 rounded-full transition-all";
      if (status === "success") {
        elements.progressBar.classList.add("bg-emerald-500");
      } else if (status === "failed") {
        elements.progressBar.classList.add("bg-rose-500");
      } else if (status === "running") {
        elements.progressBar.classList.add("bg-cyan-500");
      } else {
        elements.progressBar.classList.add("bg-slate-400");
      }
    }
    if (elements.progressNote) {
      elements.progressNote.textContent = `${stepText} | Asama: ${phaseText}`;
    }
    return status;
  }

  function normalizeComparable(value) {
    if (value === null || typeof value === "undefined") {
      return "";
    }
    if (typeof value === "number") {
      return value;
    }
    const text = String(value).trim();
    const num = Number(text);
    if (!Number.isNaN(num) && text !== "") {
      return num;
    }
    return text.toLowerCase();
  }

  const defaultPreviewNumberFormatter = new Intl.NumberFormat("tr-TR", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
    useGrouping: false,
  });

  function resolvePreviewNumberFormatOptions(raw) {
    const options = raw && typeof raw === "object" ? raw : {};
    const minRaw = Number(options.minimumFractionDigits);
    const maxRaw = Number(options.maximumFractionDigits);
    const minimumFractionDigits = Number.isFinite(minRaw) && minRaw >= 0 ? Math.min(20, Math.floor(minRaw)) : 0;
    const maximumFractionDigits = Number.isFinite(maxRaw) && maxRaw >= minimumFractionDigits
      ? Math.min(20, Math.floor(maxRaw))
      : Math.max(2, minimumFractionDigits);
    const useGrouping = typeof options.useGrouping === "boolean" ? options.useGrouping : false;
    return {
      minimumFractionDigits,
      maximumFractionDigits,
      useGrouping,
    };
  }

  function createPreviewNumberFormatter(options) {
    const resolved = resolvePreviewNumberFormatOptions(options);
    return new Intl.NumberFormat("tr-TR", resolved);
  }

  function parsePreviewNumber(value) {
    if (typeof value === "number") {
      return Number.isFinite(value) ? value : null;
    }
    if (typeof value !== "string") {
      return null;
    }

    const compact = value.trim().replace(/\s+/g, "");
    if (!compact) {
      return null;
    }
    if (!/^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:e[+-]?\d+)?$/i.test(compact)) {
      return null;
    }

    let normalized = compact;
    if (normalized.includes(",") && normalized.includes(".")) {
      if (normalized.lastIndexOf(",") > normalized.lastIndexOf(".")) {
        normalized = normalized.split(".").join("").replace(",", ".");
      } else {
        normalized = normalized.split(",").join("");
      }
    } else if (normalized.includes(",")) {
      normalized = normalized.replace(",", ".");
    }

    const parsed = Number(normalized);
    return Number.isFinite(parsed) ? parsed : null;
  }

  const monthNamesTr = [
    "Ocak",
    "Subat",
    "Mart",
    "Nisan",
    "Mayis",
    "Haziran",
    "Temmuz",
    "Agustos",
    "Eylul",
    "Ekim",
    "Kasim",
    "Aralik",
  ];

  function formatMonthToken(value) {
    const text = String(value ?? "").trim();
    const match = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(text);
    if (!match) {
      return null;
    }
    const year = match[1];
    const monthIndex = Number(match[2]) - 1;
    const monthName = monthNamesTr[monthIndex];
    if (!monthName) {
      return null;
    }
    return `${monthName} ${year}`;
  }

  function formatPreviewFilterText(value) {
    const rawText = String(value ?? "").trim();
    if (!rawText) {
      return "";
    }
    const monthText = formatMonthToken(rawText);
    if (!monthText) {
      return rawText;
    }
    // Keep both raw and localized month text searchable.
    return `${rawText} ${monthText}`;
  }

  function stripDiacritics(value) {
    return String(value ?? "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }

  function hasPercentHint(value) {
    const text = stripDiacritics(value).toLowerCase();
    return /(oran|yuzde|ratio|percent|pct)/.test(text);
  }

  function isPercentLikeCell(preview, row, columnIndex) {
    const columnName = preview && Array.isArray(preview.columns) ? preview.columns[columnIndex] : "";
    if (hasPercentHint(columnName)) {
      return true;
    }

    if (columnIndex > 0 && Array.isArray(row) && row.length > 0 && hasPercentHint(row[0])) {
      return true;
    }

    if (columnIndex > 0) {
      return (
        hasPercentHint(preview ? preview.title : "") ||
        hasPercentHint(preview ? preview.sheet : "") ||
        hasPercentHint(preview ? preview.table : "") ||
        hasPercentHint(preview ? preview.suffix : "")
      );
    }

    return false;
  }

  function formatPreviewNumber(numberValue, asPercent, numberFormatter) {
    let value = numberValue;
    if (asPercent && Math.abs(value) <= 1) {
      value *= 100;
    }
    if (Math.abs(value) < 1e-12) {
      value = 0;
    }
    const formatter = numberFormatter || defaultPreviewNumberFormatter;
    const formatted = formatter.format(value);
    return asPercent ? `${formatted} %` : formatted;
  }

  function normalizePreviewColumnName(value) {
    return normalizePreviewText(value)
      .replaceAll("_", " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function resolveTextColumnIndexes(preview, configuredColumns) {
    const indexes = new Set();
    if (!preview || !Array.isArray(preview.columns) || !Array.isArray(configuredColumns) || configuredColumns.length === 0) {
      return indexes;
    }

    const normalizedColumns = preview.columns.map((columnName) => normalizePreviewColumnName(columnName));
    for (const rawColumnName of configuredColumns) {
      const normalizedTarget = normalizePreviewColumnName(rawColumnName);
      if (!normalizedTarget) {
        continue;
      }
      for (let index = 0; index < normalizedColumns.length; index += 1) {
        if (normalizedColumns[index] === normalizedTarget) {
          indexes.add(index);
        }
      }
    }
    return indexes;
  }

  function formatPreviewCell(preview, row, columnIndex, numberFormatter, textColumnIndexes) {
    const value = Array.isArray(row) ? row[columnIndex] : null;
    if (value === null || typeof value === "undefined") {
      return "-";
    }
    if (textColumnIndexes instanceof Set && textColumnIndexes.has(columnIndex)) {
      return String(value);
    }

    const parsedNumber = parsePreviewNumber(value);
    if (parsedNumber === null) {
      return formatMonthToken(value) || String(value);
    }
    const asPercent = isPercentLikeCell(preview, row, columnIndex);
    return formatPreviewNumber(parsedNumber, asPercent, numberFormatter);
  }

  function normalizePreviewText(value) {
    return stripDiacritics(value)
      .toLowerCase()
      .replaceAll("ı", "i")
      .trim();
  }

  function detectPreviewRowHighlight(row) {
    const rowType = detectPreviewRowType(row);
    if (rowType === "factory-total") {
      return "preview-row-factory-total";
    }
    if (rowType === "furnace-total") {
      return "preview-row-furnace-total";
    }
    return "";
  }

  function detectPreviewRowType(row) {
    if (!Array.isArray(row) || row.length === 0) {
      return "detail";
    }
    const firstCell = normalizePreviewText(row[0] ?? "");
    const rowText = firstCell || row
      .map((cell) => normalizePreviewText(cell))
      .filter((text) => text.length > 0)
      .join(" ");

    if (!rowText) {
      return "detail";
    }
    if (rowText.includes("genel toplam")) {
      return "grand-total";
    }
    if (rowText.includes("fabrika toplam")) {
      return "factory-total";
    }
    if (rowText.includes("firin toplam")) {
      return "furnace-total";
    }
    return "detail";
  }

  function createPreviewTable(shellEl, captionEl, defaultCaption, options) {
    let preview = null;
    let filterText = "";
    let sortIndex = -1;
    let sortDir = "asc";
    let columnFilters = {};
    let showColumnFilters = true;
    let hideHatRows = false;
    let textColumnIndexes = new Set();
    const tableOptions = options && typeof options === "object" ? options : {};
    const numberFormatter = createPreviewNumberFormatter(tableOptions.numberFormat);
    const configuredTextColumns = Array.isArray(tableOptions.textColumns) ? tableOptions.textColumns : [];
    const quickFilterGroups = Array.isArray(tableOptions.quickFilterGroups)
      ? tableOptions.quickFilterGroups
      : [];

    function normalizeFilterToken(value) {
      return String(value === null || typeof value === "undefined" ? "" : value).toLowerCase().trim();
    }

    function activeColumnFilters() {
      const colCount = preview && Array.isArray(preview.columns) ? preview.columns.length : 0;
      return Object.entries(columnFilters)
        .map(([idx, value]) => [Number(idx), normalizeFilterToken(value)])
        .filter(
          ([idx, value]) =>
            Number.isInteger(idx) &&
            idx >= 0 &&
            idx < colCount &&
            value.length > 0
        );
    }

    function normalizedColumnName(value) {
      return normalizePreviewColumnName(value);
    }

    function resolveQuickFilterColumnIndex(group) {
      if (!preview || !Array.isArray(preview.columns)) {
        return -1;
      }
      const columns = preview.columns.map((columnName) => normalizedColumnName(columnName));
      const rawCandidates = Array.isArray(group.column) ? group.column : [group.column];
      const candidates = rawCandidates
        .map((candidate) => normalizedColumnName(candidate))
        .filter((candidate) => candidate.length > 0);

      for (const candidate of candidates) {
        const exactIndex = columns.indexOf(candidate);
        if (exactIndex >= 0) {
          return exactIndex;
        }
      }
      for (const candidate of candidates) {
        const partialIndex = columns.findIndex(
          (columnName) => columnName.includes(candidate) || candidate.includes(columnName)
        );
        if (partialIndex >= 0) {
          return partialIndex;
        }
      }
      return -1;
    }

    function compareQuickFilterValues(left, right, mode) {
      if (mode === "numeric") {
        const leftNumber = Number(left);
        const rightNumber = Number(right);
        if (Number.isFinite(leftNumber) && Number.isFinite(rightNumber)) {
          if (leftNumber < rightNumber) {
            return -1;
          }
          if (leftNumber > rightNumber) {
            return 1;
          }
          return 0;
        }
      }
      return String(left).localeCompare(String(right), "tr", {
        numeric: true,
        sensitivity: "base",
      });
    }

    function resolveQuickFilterValues(group, columnIndex) {
      const existingValues = new Set();
      for (const row of preview.rows || []) {
        if (!Array.isArray(row) || columnIndex >= row.length) {
          continue;
        }
        const text = String(row[columnIndex] ?? "").trim();
        if (text.length > 0) {
          existingValues.add(text);
        }
      }

      const preferredOrder = Array.isArray(group.values) ? group.values : null;
      let values;
      if (preferredOrder && preferredOrder.length > 0) {
        values = preferredOrder
          .map((value) => String(value ?? "").trim())
          .filter((value) => value.length > 0 && existingValues.has(value));
      } else {
        values = Array.from(existingValues);
        if (group.sort !== "none") {
          const sortMode = group.sort === "numeric" ? "numeric" : "alpha";
          values.sort((left, right) => compareQuickFilterValues(left, right, sortMode));
        }
      }

      const excludedExact = Array.isArray(group.excludeValues)
        ? new Set(group.excludeValues.map((value) => normalizeFilterToken(value)))
        : null;
      const excludedContains = Array.isArray(group.excludeContains)
        ? group.excludeContains
            .map((value) => normalizeFilterToken(value))
            .filter((value) => value.length > 0)
        : [];
      if (excludedExact || excludedContains.length > 0) {
        values = values.filter((value) => {
          const token = normalizeFilterToken(value);
          if (excludedExact && excludedExact.has(token)) {
            return false;
          }
          if (excludedContains.some((snippet) => token.includes(snippet))) {
            return false;
          }
          return true;
        });
      }

      const maxOptions = Number(group.maxOptions);
      if (Number.isFinite(maxOptions) && maxOptions > 0 && values.length > maxOptions) {
        values = values.slice(0, maxOptions);
      }
      return values;
    }

    function collectQuickFilterGroups() {
      if (!preview || quickFilterGroups.length === 0) {
        return [];
      }
      return quickFilterGroups
        .map((group, index) => {
          const columnIndex = resolveQuickFilterColumnIndex(group || {});
          if (columnIndex < 0) {
            return null;
          }
          const values = resolveQuickFilterValues(group, columnIndex);
          if (values.length === 0) {
            return null;
          }
          return {
            id: String(group.id || `quick-filter-${index}`),
            label: String(group.label || "Filtre"),
            columnIndex,
            values,
            allLabel: String(group.allLabel || "Tum"),
          };
        })
        .filter((group) => group !== null);
    }

    function setColumnFilterValue(index, value) {
      const token = normalizeFilterToken(value);
      if (!Number.isInteger(index) || index < 0 || token.length === 0) {
        delete columnFilters[index];
        return;
      }
      columnFilters[index] = value;
    }

    function resetFilters() {
      filterText = "";
      columnFilters = {};
    }

    function isHatRowToggleAvailable() {
      if (!preview || !Array.isArray(preview.columns) || preview.columns.length === 0) {
        return false;
      }
      if (normalizedColumnName(preview.columns[0]) !== "kod") {
        return false;
      }
      let hasDetailRow = false;
      let hasTotalRow = false;
      for (const row of preview.rows || []) {
        const rowType = detectPreviewRowType(row);
        if (rowType === "detail") {
          hasDetailRow = true;
        } else {
          hasTotalRow = true;
        }
        if (hasDetailRow && hasTotalRow) {
          return true;
        }
      }
      return false;
    }

    function captureFocusState() {
      const activeEl = document.activeElement;
      if (!activeEl || !shellEl.contains(activeEl)) {
        return null;
      }

      const asInput = activeEl;
      const start = typeof asInput.selectionStart === "number" ? asInput.selectionStart : null;
      const end = typeof asInput.selectionEnd === "number" ? asInput.selectionEnd : null;

      if (activeEl.matches("input[data-role='global-filter']")) {
        return { kind: "global", start, end };
      }
      if (activeEl.matches("input[data-column-filter-index]")) {
        return {
          kind: "column",
          index: String(activeEl.dataset.columnFilterIndex || ""),
          start,
          end,
        };
      }
      return null;
    }

    function restoreFocusState(state) {
      if (!state) {
        return;
      }

      let target = null;
      if (state.kind === "global") {
        target = shellEl.querySelector("input[data-role='global-filter']");
      } else if (state.kind === "column") {
        target = shellEl.querySelector(`input[data-column-filter-index='${state.index}']`);
      }
      if (!target) {
        return;
      }

      target.focus({ preventScroll: true });
      if (
        typeof state.start === "number" &&
        typeof state.end === "number" &&
        typeof target.setSelectionRange === "function"
      ) {
        try {
          target.setSelectionRange(state.start, state.end);
        } catch (_error) {
          // Some input types may not allow selection restoration.
        }
      }
    }

    function renderPlaceholder(text) {
      preview = null;
      textColumnIndexes = new Set();
      captionEl.textContent = defaultCaption;
      shellEl.innerHTML = `<div class="rounded-2xl border border-slate-200/80 bg-white/70 p-5 text-sm text-slate-500">${escapeHtml(text)}</div>`;
    }

    function filteredSortedRows() {
      if (!preview) {
        return [];
      }
      const keyword = normalizeFilterToken(filterText);
      const perColumnFilters = activeColumnFilters();
      let rows = (preview.rows || []).slice();
      if (keyword) {
        rows = rows.filter((row) =>
          row.some((cell) => normalizeFilterToken(formatPreviewFilterText(cell)).includes(keyword))
        );
      }
      if (perColumnFilters.length > 0) {
        rows = rows.filter((row) =>
          perColumnFilters.every(([columnIndex, token]) =>
            normalizeFilterToken(formatPreviewFilterText(Array.isArray(row) ? row[columnIndex] : "")).includes(token)
          )
        );
      }
      if (sortIndex >= 0) {
        rows.sort((left, right) => {
          const leftValue = normalizeComparable(left[sortIndex]);
          const rightValue = normalizeComparable(right[sortIndex]);
          if (leftValue < rightValue) {
            return sortDir === "asc" ? -1 : 1;
          }
          if (leftValue > rightValue) {
            return sortDir === "asc" ? 1 : -1;
          }
          return 0;
        });
      }
      if (hideHatRows && isHatRowToggleAvailable()) {
        rows = rows.filter((row) => detectPreviewRowType(row) !== "detail");
      }
      return rows;
    }

    function redraw() {
      if (!preview || !preview.columns || preview.columns.length === 0) {
        renderPlaceholder("Tabloda kolon bulunamadi.");
        return;
      }

      const rows = filteredSortedRows();
      const description = preview && preview.description ? ` | ${preview.description}` : "";
      const activeFilterCount = activeColumnFilters().length;
      const filterToggleLabel = showColumnFilters ? "Kolon Filtrelerini Gizle" : "Kolon Filtrelerini Goster";
      const hatRowToggleAvailable = isHatRowToggleAvailable();
      if (!hatRowToggleAvailable) {
        hideHatRows = false;
      }
      const hatRowToggleLabel = hideHatRows ? "Hatti Goster" : "Hatti Gizle";
      const focusState = captureFocusState();
      const resolvedQuickFilters = collectQuickFilterGroups();
      captionEl.textContent = `${preview.title} · Toplam ${preview.row_count} kayit · Gosterilen ${rows.length}${description}`;

      const quickFiltersHtml = resolvedQuickFilters.length
        ? `
          <div class="flex w-full min-w-0 max-w-full flex-col gap-2 rounded-xl border border-slate-200/80 bg-white/70 p-2">
            <p class="text-[11px] font-bold uppercase tracking-wide text-slate-500">Hizli Filtreler</p>
            <div class="grid w-full gap-2 md:grid-cols-2 xl:grid-cols-3">
              ${resolvedQuickFilters
                .map((group) => {
                  const selectedToken = normalizeFilterToken(columnFilters[group.columnIndex] || "");
                  const selectId = `quick-filter-select-${escapeHtml(group.id)}`;
                  return `
                    <label class="flex min-w-0 flex-col gap-1 text-[11px] font-semibold text-slate-600" for="${selectId}">
                      <span>${escapeHtml(group.label)}</span>
                      <select
                        id="${selectId}"
                        data-role="quick-filter-select"
                        data-column-index="${group.columnIndex}"
                        class="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 outline-none transition focus:border-cyan-400 focus:ring-2 focus:ring-cyan-200"
                      >
                        <option value="">${escapeHtml(group.allLabel)}</option>
                        ${group.values
                          .map((value) => {
                            const valueToken = normalizeFilterToken(value);
                            const selected = selectedToken.length > 0 && selectedToken === valueToken;
                            return `<option value="${escapeHtml(value)}"${selected ? " selected" : ""}>${escapeHtml(value)}</option>`;
                          })
                          .join("")}
                      </select>
                    </label>
                  `;
                })
                .join("")}
            </div>
          </div>
        `
        : "";

      const headerHtml = preview.columns
        .map((column, index) => {
          const isActive = index === sortIndex;
          const dir = isActive ? (sortDir === "asc" ? "↑" : "↓") : "↕";
          const displayColumn = formatMonthToken(column) || column;
          return `
            <th class="whitespace-nowrap px-4 py-3 text-left text-xs font-bold uppercase tracking-wide text-slate-700">
              <button type="button" class="group inline-flex items-center gap-1 ${isActive ? "text-slate-900" : "text-slate-700/90"}" data-sort-index="${index}">
                <span>${escapeHtml(displayColumn)}</span>
                <span class="text-[10px] ${isActive ? "opacity-100" : "opacity-45 group-hover:opacity-80"}">${dir}</span>
              </button>
            </th>
          `;
        })
        .join("");
      const filterRowHtml = showColumnFilters
        ? preview.columns
            .map(
              (_, index) => `
                <th class="px-3 py-2">
                  <input
                    type="search"
                    data-column-filter-index="${index}"
                    value="${escapeHtml(columnFilters[index] || "")}"
                    placeholder="Kolon filtrele..."
                    class="w-full rounded-lg border border-slate-300/70 bg-white px-2.5 py-1.5 text-xs text-slate-700 outline-none transition focus:border-cyan-400 focus:ring-2 focus:ring-cyan-200"
                  >
                </th>
              `
            )
            .join("")
        : "";

      const bodyHtml = rows
        .map((row, rowIndex) => {
          const columns = row
            .map((_, columnIndex) => `<td class="whitespace-nowrap px-4 py-2.5 text-sm text-slate-700">${escapeHtml(formatPreviewCell(preview, row, columnIndex, numberFormatter, textColumnIndexes))}</td>`)
            .join("");
          const stripe = rowIndex % 2 === 0 ? "bg-white" : "bg-slate-50/70";
          const rowHighlightClass = detectPreviewRowHighlight(row);
          return `<tr class="${stripe} ${rowHighlightClass} hover:bg-cyan-50/70 transition-colors">${columns}</tr>`;
        })
        .join("");

      const fallbackRow = `<tr><td class="px-4 py-4 text-sm text-slate-500" colspan="${preview.columns.length}">Filtreye uygun kayit bulunamadi.</td></tr>`;
      shellEl.innerHTML = `
        <div class="w-full min-w-0 max-w-full overflow-hidden rounded-2xl border border-slate-200/80 bg-white/90 backdrop-blur">
          <div class="flex w-full min-w-0 max-w-full flex-col gap-3 border-b border-slate-200/80 bg-slate-50/80 p-3 xl:flex-row xl:items-center xl:justify-between">
            <div class="flex w-full min-w-0 flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
              ${quickFiltersHtml}
              <input data-role="global-filter" class="w-full rounded-xl border border-slate-300/70 bg-white px-3 py-2 text-sm text-slate-800 outline-none transition focus:border-cyan-400 focus:ring-2 focus:ring-cyan-200 sm:max-w-md" type="search" value="${escapeHtml(filterText)}" placeholder="Tum kolonlarda hizli ara...">
              <button type="button" data-role="clear-all-filters" class="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 transition hover:border-cyan-300 hover:bg-cyan-50">Filtreleri Temizle</button>
              <button type="button" data-role="toggle-column-filters" class="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 transition hover:border-cyan-300 hover:bg-cyan-50">${filterToggleLabel}</button>
              ${hatRowToggleAvailable ? `<button type="button" data-role="toggle-hide-hat-rows" class="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 transition hover:border-cyan-300 hover:bg-cyan-50">${hatRowToggleLabel}</button>` : ""}
            </div>
            <div class="flex w-full min-w-0 flex-wrap items-center justify-end gap-2 text-xs text-slate-500 xl:w-auto">
              <span class="rounded-full border border-slate-200 bg-white px-2 py-1">${activeFilterCount} aktif kolon filtresi</span>
              <span class="hidden sm:inline">Kolon basliklari ile siralama yapabilirsiniz</span>
            </div>
          </div>
          <div class="preview-table-scroll w-full min-w-0 max-w-full max-h-[72vh] overflow-x-auto overflow-y-auto">
            <table class="preview-data-table w-max min-w-full border-collapse">
              <thead class="sticky top-0 z-10 bg-slate-100/95 backdrop-blur">
                <tr>${headerHtml}</tr>
                ${showColumnFilters ? `<tr class="bg-slate-50/95">${filterRowHtml}</tr>` : ""}
              </thead>
              <tbody>${bodyHtml || fallbackRow}</tbody>
            </table>
          </div>
        </div>
      `;

      const filterInput = shellEl.querySelector("input[data-role='global-filter']");
      if (filterInput) {
        filterInput.addEventListener("input", (event) => {
          filterText = event.target.value || "";
          redraw();
        });
      }
      const clearButton = shellEl.querySelector("button[data-role='clear-all-filters']");
      if (clearButton) {
        clearButton.addEventListener("click", () => {
          resetFilters();
          redraw();
        });
      }
      const toggleFiltersButton = shellEl.querySelector("button[data-role='toggle-column-filters']");
      if (toggleFiltersButton) {
        toggleFiltersButton.addEventListener("click", () => {
          showColumnFilters = !showColumnFilters;
          redraw();
        });
      }
      const hatToggleButton = shellEl.querySelector("button[data-role='toggle-hide-hat-rows']");
      if (hatToggleButton) {
        hatToggleButton.addEventListener("click", () => {
          hideHatRows = !hideHatRows;
          redraw();
        });
      }
      for (const select of shellEl.querySelectorAll("select[data-role='quick-filter-select']")) {
        select.addEventListener("change", () => {
          const columnIndex = Number(select.dataset.columnIndex || "-1");
          if (columnIndex < 0) {
            return;
          }
          const value = select.value || "";
          if (normalizeFilterToken(value).length === 0) {
            delete columnFilters[columnIndex];
          } else {
            setColumnFilterValue(columnIndex, value);
          }
          redraw();
        });
      }

      for (const button of shellEl.querySelectorAll("button[data-sort-index]")) {
        button.addEventListener("click", () => {
          const clickedIndex = Number(button.dataset.sortIndex || "-1");
          if (clickedIndex < 0) {
            return;
          }
          if (sortIndex === clickedIndex) {
            sortDir = sortDir === "asc" ? "desc" : "asc";
          } else {
            sortIndex = clickedIndex;
            sortDir = "asc";
          }
          redraw();
        });
      }
      for (const input of shellEl.querySelectorAll("input[data-column-filter-index]")) {
        input.addEventListener("input", (event) => {
          const index = Number(input.dataset.columnFilterIndex || "-1");
          if (index < 0) {
            return;
          }
          columnFilters[index] = event.target.value || "";
          redraw();
        });
      }
      restoreFocusState(focusState);
    }

    return {
      placeholder(text) {
        renderPlaceholder(text);
      },
      render(nextPreview) {
        preview = nextPreview;
        textColumnIndexes = resolveTextColumnIndexes(preview, configuredTextColumns);
        resetFilters();
        sortIndex = -1;
        sortDir = "asc";
        showColumnFilters = true;
        hideHatRows = false;
        redraw();
      },
    };
  }

  function renderSelectionCards(config) {
    const {
      container,
      items,
      selectedKey,
      getKey,
      getTitle,
      getDescription,
      getAvailable,
      getCount,
      onSelect,
      emptyText,
      unavailableText,
      exportHref,
      exportLabel,
      compact,
    } = config;

    container.innerHTML = "";
    if (!items || items.length === 0) {
      container.innerHTML = `<div class="rounded-2xl border border-slate-200/80 bg-white/70 p-5 text-sm text-slate-500">${escapeHtml(emptyText || "Kayit bulunamadi.")}</div>`;
      return;
    }

    for (const item of items) {
      const key = getKey(item);
      const available = Boolean(getAvailable(item));
      const selected = selectedKey === key;
      const compactMode = Boolean(compact);

      const card = document.createElement("article");
      card.className = compactMode ? "rounded-xl border p-3 transition-all" : "rounded-2xl border p-4 transition-all";
      card.classList.add("bg-white/90", "backdrop-blur");
      if (selected) {
        card.classList.add("border-cyan-300", "shadow-lg", "shadow-cyan-100/70", "ring-2", "ring-cyan-200/60");
      } else {
        card.classList.add("border-slate-200/90", "hover:border-cyan-200", "hover:shadow-md", "hover:shadow-slate-200/70");
      }
      if (!available) {
        card.classList.add("opacity-60");
      }

      const count = getCount(item);
      const availabilityLabel = available ? "Hazir" : (unavailableText || "Bekleniyor");
      const description = typeof getDescription === "function" ? (getDescription(item) || "") : "";
      if (compactMode && description) {
        card.title = description;
      }
      card.classList.add("selection-card");
      if (compactMode) {
        card.classList.add("selection-card-compact");
      }

      const titleClass = compactMode
        ? "selection-card-title mb-1 text-[12px] font-bold leading-snug text-slate-900"
        : "mb-2 text-base font-bold text-slate-900";
      const descClass = compactMode
        ? "selection-card-desc text-[11px] text-slate-500"
        : "mb-3 min-h-[2.6rem] text-sm leading-relaxed text-slate-500";
      const metaClass = compactMode
        ? "selection-card-meta mb-1.5 flex items-center justify-between gap-2 text-[10px] font-semibold text-slate-500"
        : "mb-3 flex items-center justify-between text-xs font-semibold text-slate-500";
      card.innerHTML = `
        <h3 class="${titleClass}">${escapeHtml(getTitle(item))}</h3>
        ${compactMode ? "" : `<p class="${descClass}">${escapeHtml(description)}</p>`}
        <div class="${metaClass}">
          <span>${escapeHtml(availabilityLabel)}</span>
          <span>${escapeHtml(available ? `${count} kayit` : "-")}</span>
        </div>
      `;

      const actions = document.createElement("div");
      actions.className = compactMode
        ? "selection-card-actions mt-1 flex items-center gap-1"
        : "mt-2 flex flex-wrap gap-2";

      if (available) {
        const viewButton = document.createElement("button");
        viewButton.type = "button";
        viewButton.className = compactMode
          ? "inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-[10px] font-bold uppercase tracking-wide text-slate-800 transition hover:border-cyan-300 hover:bg-cyan-50"
          : "inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-bold text-slate-800 transition hover:border-cyan-300 hover:bg-cyan-50";
        viewButton.innerHTML = compactMode
          ? "<i class='fa-solid fa-table text-[10px]'></i><span>Ac</span>"
          : "<i class='fa-solid fa-table text-[11px]'></i><span>Goruntule</span>";
        if (compactMode) {
          viewButton.title = "Tabloyu ac";
        }
        viewButton.addEventListener("click", () => onSelect(item));
        actions.appendChild(viewButton);
      }

      if (available && typeof exportHref === "function") {
        const exportLink = document.createElement("a");
        exportLink.className = compactMode
          ? "inline-flex items-center gap-1 rounded-md border border-emerald-300/70 bg-emerald-50 px-2 py-1 text-[10px] font-bold uppercase tracking-wide text-emerald-800 transition hover:border-emerald-400 hover:bg-emerald-100"
          : "inline-flex items-center gap-2 rounded-lg border border-emerald-300/70 bg-emerald-50 px-3 py-1.5 text-xs font-bold text-emerald-800 transition hover:border-emerald-400 hover:bg-emerald-100";
        exportLink.href = exportHref(item);
        exportLink.innerHTML = compactMode
          ? "<i class='fa-solid fa-file-excel text-[10px]'></i><span>XLSX</span>"
          : `<i class='fa-solid fa-file-excel text-[11px]'></i><span>${escapeHtml(exportLabel || "Excele Aktar")}</span>`;
        if (compactMode) {
          exportLink.title = "Excel indir";
        }
        exportLink.setAttribute("target", "_blank");
        exportLink.setAttribute("rel", "noopener");
        actions.appendChild(exportLink);
      }

      if (actions.childElementCount > 0) {
        card.appendChild(actions);
      }

      container.appendChild(card);
    }
  }

  window.BIGBOSS = {
    fetchJson,
    setNotice,
    renderJobPanel,
    createPreviewTable,
    renderSelectionCards,
    createJobWaitAlert,
  };
})();
