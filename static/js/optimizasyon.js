(function () {
  const noticeEl = document.getElementById("notice");
  const trainNoticeEl = document.getElementById("train-notice");
  const runBtn = document.getElementById("run-opt-btn");
  const trainBtn = document.getElementById("train-model-btn");
  const minDaysInput = document.getElementById("min-days-input");
  const trainMinDaysInput = document.getElementById("train-min-days-input");
  const trainEpisodesInput = document.getElementById("train-episodes-input");
  const trainBatchSizeInput = document.getElementById("train-batch-size-input");
  const trainBufferSizeInput = document.getElementById("train-buffer-size-input");
  const plannerStateEl = document.getElementById("planner-state");
  const reportStateEl = document.getElementById("report-state");

  const MIN_DAYS_MIN = 1;
  const MIN_DAYS_MAX = 30;
  const MIN_DAYS_DEFAULT = 3;
  const OPT_MIN_DAYS_PREF_KEY = "optimizasyon_min_days";
  const TRAIN_MIN_DAYS_PREF_KEY = "optimizasyon_train_min_days";
  const TRAIN_EPISODES_MIN = 1;
  const TRAIN_EPISODES_MAX = 5000;
  const TRAIN_EPISODES_DEFAULT = 100;
  const TRAIN_EPISODES_PREF_KEY = "optimizasyon_train_episodes";
  const TRAIN_BATCH_SIZE_MIN = 1;
  const TRAIN_BATCH_SIZE_MAX = 512;
  const TRAIN_BATCH_SIZE_DEFAULT = 32;
  const TRAIN_BATCH_SIZE_PREF_KEY = "optimizasyon_train_batch_size";
  const TRAIN_BUFFER_SIZE_MIN = 128;
  const TRAIN_BUFFER_SIZE_MAX = 100000;
  const TRAIN_BUFFER_SIZE_DEFAULT = 4096;
  const TRAIN_BUFFER_SIZE_PREF_KEY = "optimizasyon_train_buffer_size";

  const jobPanelEls = {
    pill: document.getElementById("job-pill"),
    type: document.getElementById("job-type"),
    status: document.getElementById("job-status"),
    exit: document.getElementById("job-exit"),
    created: document.getElementById("job-created"),
    started: document.getElementById("job-started"),
    finished: document.getElementById("job-finished"),
    duration: document.getElementById("job-duration"),
    progress: document.getElementById("job-progress"),
    progressBar: document.getElementById("job-progress-bar"),
    progressNote: document.getElementById("job-progress-note"),
    log: document.getElementById("log-view"),
  };
  const optimizationWaitAlert = window.BIGBOSS.createJobWaitAlert("optimizasyon");
  const trainingWaitAlert = window.BIGBOSS.createJobWaitAlert("dqn_egitim");

  function parseBoundedInt(value, minValue, maxValue) {
    const parsed = Number(value);
    if (!Number.isInteger(parsed)) {
      return null;
    }
    if (parsed < minValue || parsed > maxValue) {
      return null;
    }
    return parsed;
  }

  function setInputValue(input, value) {
    if (!input) {
      return;
    }
    input.value = String(value);
  }

  function saveNumericPreference(key, value) {
    try {
      window.localStorage.setItem(key, String(value));
    } catch (_err) {
      // Ignore storage failures.
    }
  }

  function loadNumericPreference(input, key, defaultValue, minValue, maxValue) {
    if (!input) {
      return defaultValue;
    }
    let savedValue = null;
    try {
      savedValue = window.localStorage.getItem(key);
    } catch (_err) {
      savedValue = null;
    }
    const parsed = parseBoundedInt(savedValue, minValue, maxValue);
    const value = parsed == null ? defaultValue : parsed;
    setInputValue(input, value);
    return value;
  }

  function getSelectedNumericPreference(input, key, defaultValue, minValue, maxValue) {
    if (!input) {
      return defaultValue;
    }
    const parsed = parseBoundedInt(input.value, minValue, maxValue);
    if (parsed == null) {
      return null;
    }
    setInputValue(input, parsed);
    saveNumericPreference(key, parsed);
    return parsed;
  }

  function bindNumericPreference(input, key, defaultValue, minValue, maxValue) {
    if (!input) {
      return;
    }
    loadNumericPreference(input, key, defaultValue, minValue, maxValue);
    input.addEventListener("change", () => {
      const parsed = parseBoundedInt(input.value, minValue, maxValue);
      if (parsed == null) {
        return;
      }
      setInputValue(input, parsed);
      saveNumericPreference(key, parsed);
    });
    input.addEventListener("blur", () => {
      const parsed = parseBoundedInt(input.value, minValue, maxValue);
      if (parsed == null) {
        setInputValue(input, loadNumericPreference(input, key, defaultValue, minValue, maxValue));
        return;
      }
      setInputValue(input, parsed);
      saveNumericPreference(key, parsed);
    });
  }

  function setFancyBusyButton(button, busy, config) {
    if (!button) {
      return;
    }
    if (!button.dataset.defaultHtml) {
      button.dataset.defaultHtml = button.innerHTML;
    }
    if (busy) {
      button.classList.add("is-busy-fancy");
      button.setAttribute("aria-busy", "true");
      button.innerHTML = `
        <i class="fa-solid ${config.busyIcon} busy-icon"></i>
        <span>${config.busyLabel}</span>
        <span class="busy-dots" aria-hidden="true"><span></span><span></span><span></span></span>
      `;
      return;
    }
    button.classList.remove("is-busy-fancy");
    button.removeAttribute("aria-busy");
    if (button.dataset.defaultHtml) {
      button.innerHTML = button.dataset.defaultHtml;
    }
  }

  function setStatePill(el, exists, availableCount) {
    if (!el) {
      return;
    }
    el.className = "inline-flex items-center rounded-full border px-3 py-1 text-xs font-bold";
    if (!exists) {
      el.classList.add("border-slate-300", "bg-slate-100", "text-slate-700");
      el.textContent = "Bekleniyor";
      return;
    }
    if (availableCount > 0) {
      el.classList.add("border-emerald-300/70", "bg-emerald-100/70", "text-emerald-900");
      el.textContent = "Hazir";
      return;
    }
    el.classList.add("border-amber-300/70", "bg-amber-100/70", "text-amber-900");
    el.textContent = "Dosya Var";
  }

  async function refreshOutputStates() {
    const plannerRes = await window.BIGBOSS.fetchJson("/api/optimizasyon/tablolar");
    if (plannerRes.response.ok) {
      const tables = plannerRes.data.tables || [];
      const available = tables.filter((item) => item.available);
      setStatePill(plannerStateEl, Boolean(plannerRes.data.db_exists), available.length);
    } else {
      setStatePill(plannerStateEl, false, 0);
    }

    const reportRes = await window.BIGBOSS.fetchJson("/api/optimizasyon/raporlar");
    if (reportRes.response.ok) {
      const sheets = reportRes.data.sheets || [];
      const available = sheets.filter((item) => item.available);
      setStatePill(reportStateEl, Boolean(reportRes.data.file_exists), available.length);
    } else {
      setStatePill(reportStateEl, false, 0);
    }
  }

  async function refreshJobStatus() {
    const { response, data } = await window.BIGBOSS.fetchJson("/api/is/durum");
    if (!response.ok) {
      return;
    }
    const status = window.BIGBOSS.renderJobPanel(data, jobPanelEls);
    optimizationWaitAlert.sync(data);
    trainingWaitAlert.sync(data);
    const busy = status === "queued" || status === "running";
    if (runBtn) {
      runBtn.disabled = busy;
      setFancyBusyButton(runBtn, busy, {
        busyIcon: "fa-gear",
        busyLabel: "Optimizasyon Calisiyor",
      });
    }
    if (trainBtn) {
      trainBtn.disabled = busy;
      setFancyBusyButton(trainBtn, busy, {
        busyIcon: "fa-brain",
        busyLabel: "Model Egitiliyor",
      });
    }
  }

  async function refreshAll() {
    await refreshJobStatus();
    await refreshOutputStates();
  }

  async function runOptimization() {
    const minDays = getSelectedNumericPreference(
      minDaysInput,
      OPT_MIN_DAYS_PREF_KEY,
      MIN_DAYS_DEFAULT,
      MIN_DAYS_MIN,
      MIN_DAYS_MAX,
    );
    if (minDays == null) {
      window.BIGBOSS.setNotice(noticeEl, "Minimum gun 1 ile 30 arasinda tamsayi olmali.", "error");
      return;
    }
    if (runBtn) {
      runBtn.disabled = true;
      setFancyBusyButton(runBtn, true, {
        busyIcon: "fa-gear",
        busyLabel: "Optimizasyon Calisiyor",
      });
    }
    const { response, data } = await window.BIGBOSS.fetchJson("/api/optimizasyon/baslat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ min_days: minDays }),
    });
    if (response.ok) {
      window.BIGBOSS.setNotice(noticeEl, "Optimizasyon isi (aylik rapor dahil) siraya alindi.", "ok");
      optimizationWaitAlert.sync(data);
    } else if (response.status === 409) {
      window.BIGBOSS.setNotice(noticeEl, data.error || "Baska bir is zaten calisiyor.", "warn");
    } else {
      window.BIGBOSS.setNotice(noticeEl, data.error || "Istek basarisiz oldu.", "error");
    }
    await refreshAll();
  }

  async function runTraining() {
    const minDays = getSelectedNumericPreference(
      trainMinDaysInput,
      TRAIN_MIN_DAYS_PREF_KEY,
      MIN_DAYS_DEFAULT,
      MIN_DAYS_MIN,
      MIN_DAYS_MAX,
    );
    const episodes = getSelectedNumericPreference(
      trainEpisodesInput,
      TRAIN_EPISODES_PREF_KEY,
      TRAIN_EPISODES_DEFAULT,
      TRAIN_EPISODES_MIN,
      TRAIN_EPISODES_MAX,
    );
    const batchSize = getSelectedNumericPreference(
      trainBatchSizeInput,
      TRAIN_BATCH_SIZE_PREF_KEY,
      TRAIN_BATCH_SIZE_DEFAULT,
      TRAIN_BATCH_SIZE_MIN,
      TRAIN_BATCH_SIZE_MAX,
    );
    const bufferSize = getSelectedNumericPreference(
      trainBufferSizeInput,
      TRAIN_BUFFER_SIZE_PREF_KEY,
      TRAIN_BUFFER_SIZE_DEFAULT,
      TRAIN_BUFFER_SIZE_MIN,
      TRAIN_BUFFER_SIZE_MAX,
    );

    if (minDays == null) {
      window.BIGBOSS.setNotice(trainNoticeEl, "Minimum gun 1 ile 30 arasinda tamsayi olmali.", "error");
      return;
    }
    if (episodes == null) {
      window.BIGBOSS.setNotice(trainNoticeEl, "Episode 1 ile 5000 arasinda tamsayi olmali.", "error");
      return;
    }
    if (batchSize == null) {
      window.BIGBOSS.setNotice(trainNoticeEl, "Batch size 1 ile 512 arasinda tamsayi olmali.", "error");
      return;
    }
    if (bufferSize == null) {
      window.BIGBOSS.setNotice(trainNoticeEl, "Buffer size 128 ile 100000 arasinda tamsayi olmali.", "error");
      return;
    }

    if (trainBtn) {
      trainBtn.disabled = true;
      setFancyBusyButton(trainBtn, true, {
        busyIcon: "fa-brain",
        busyLabel: "Model Egitiliyor",
      });
    }
    const { response, data } = await window.BIGBOSS.fetchJson("/api/optimizasyon/model-egit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        min_days: minDays,
        episodes,
        batch_size: batchSize,
        buffer_size: bufferSize,
      }),
    });
    if (response.ok) {
      window.BIGBOSS.setNotice(
        trainNoticeEl,
        "DQN model egitimi siraya alindi. Var olan model bulunursa ustune devam edilecek.",
        "ok",
      );
      trainingWaitAlert.sync(data);
    } else if (response.status === 409) {
      window.BIGBOSS.setNotice(trainNoticeEl, data.error || "Baska bir is zaten calisiyor.", "warn");
    } else {
      window.BIGBOSS.setNotice(trainNoticeEl, data.error || "Istek basarisiz oldu.", "error");
    }
    await refreshAll();
  }

  if (runBtn) {
    runBtn.addEventListener("click", runOptimization);
  }
  if (trainBtn) {
    trainBtn.addEventListener("click", runTraining);
  }

  bindNumericPreference(minDaysInput, OPT_MIN_DAYS_PREF_KEY, MIN_DAYS_DEFAULT, MIN_DAYS_MIN, MIN_DAYS_MAX);
  bindNumericPreference(trainMinDaysInput, TRAIN_MIN_DAYS_PREF_KEY, MIN_DAYS_DEFAULT, MIN_DAYS_MIN, MIN_DAYS_MAX);
  bindNumericPreference(
    trainEpisodesInput,
    TRAIN_EPISODES_PREF_KEY,
    TRAIN_EPISODES_DEFAULT,
    TRAIN_EPISODES_MIN,
    TRAIN_EPISODES_MAX,
  );
  bindNumericPreference(
    trainBatchSizeInput,
    TRAIN_BATCH_SIZE_PREF_KEY,
    TRAIN_BATCH_SIZE_DEFAULT,
    TRAIN_BATCH_SIZE_MIN,
    TRAIN_BATCH_SIZE_MAX,
  );
  bindNumericPreference(
    trainBufferSizeInput,
    TRAIN_BUFFER_SIZE_PREF_KEY,
    TRAIN_BUFFER_SIZE_DEFAULT,
    TRAIN_BUFFER_SIZE_MIN,
    TRAIN_BUFFER_SIZE_MAX,
  );
  refreshAll();
  setInterval(refreshAll, 2000);
})();
