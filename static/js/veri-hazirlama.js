(function () {
  const noticeEl = document.getElementById("notice");
  const runBtn = document.getElementById("run-btn");
  const uploadBtn = document.getElementById("upload-btn");
  const dbStateEl = document.getElementById("db-state");
  const cardsEl = document.getElementById("table-cards");
  const previewCaptionEl = document.getElementById("preview-caption");
  const previewShellEl = document.getElementById("preview-shell");

  const viewer = window.BIGBOSS.createPreviewTable(
    previewShellEl,
    previewCaptionEl,
    "Onizleme icin bir tablo secin."
  );

  const jobPanelEls = {
    pill: document.getElementById("job-pill"),
    type: document.getElementById("job-type"),
    status: document.getElementById("job-status"),
    exit: document.getElementById("job-exit"),
    created: document.getElementById("job-created"),
    started: document.getElementById("job-started"),
    finished: document.getElementById("job-finished"),
    log: document.getElementById("log-view"),
  };
  const waitAlert = window.BIGBOSS.createJobWaitAlert("veri_hazirlama");

  const PREVIEW_LIMIT = "all";
  let tables = [];
  let selectedTable = null;
  let lastCardsSignature = "";
  let previewLoadedTable = null;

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

  function setDbState(dbExists, availableCount) {
    dbStateEl.className = "inline-flex items-center rounded-full border px-3 py-1 text-xs font-bold";
    if (!dbExists) {
      dbStateEl.classList.add("border-slate-300", "bg-slate-100", "text-slate-700");
      dbStateEl.textContent = "Bekleniyor";
      return;
    }
    if (availableCount > 0) {
      dbStateEl.classList.add("border-emerald-300/70", "bg-emerald-100/70", "text-emerald-900");
      dbStateEl.textContent = "Hazir";
      return;
    }
    dbStateEl.classList.add("border-amber-300/70", "bg-amber-100/70", "text-amber-900");
    dbStateEl.textContent = "Dosya Var";
  }

  async function loadPreview(tableName) {
    const encodedName = encodeURIComponent(tableName);
    const { response, data } = await window.BIGBOSS.fetchJson(`/api/veri-hazirlama/tablo/${encodedName}?limit=${PREVIEW_LIMIT}`);
    if (!response.ok) {
      previewLoadedTable = null;
      viewer.placeholder(data.error || "Tablo onizlemesi alinamadi.");
      return;
    }
    previewLoadedTable = tableName;
    viewer.render(data);
  }

  function renderCards() {
    window.BIGBOSS.renderSelectionCards({
      container: cardsEl,
      items: tables,
      selectedKey: selectedTable,
      getKey: (item) => item.table,
      getTitle: (item) => item.title,
      getDescription: (item) => item.description,
      getAvailable: (item) => item.available,
      getCount: (item) => item.row_count,
      onSelect: (item) => {
        selectedTable = item.table;
        renderCards();
        loadPreview(item.table);
      },
      exportHref: (item) => `/api/veri-hazirlama/excel/${encodeURIComponent(item.table)}`,
      exportLabel: "Excele Aktar",
      emptyText: "Tablo listesi alinamadi.",
      unavailableText: "Olusmadi",
    });
  }

  async function refreshTables(job) {
    const { response, data } = await window.BIGBOSS.fetchJson("/api/veri-hazirlama/tablolar");
    if (!response.ok) {
      tables = [];
      selectedTable = null;
      lastCardsSignature = "";
      previewLoadedTable = null;
      setDbState(false, 0);
      renderCards();
      viewer.placeholder("Veri hazirlama tablo bilgisi su an alinamiyor.");
      return;
    }

    tables = data.tables || [];
    const available = tables.filter((item) => item.available);
    setDbState(Boolean(data.db_exists), available.length);
    const previousSelected = selectedTable;

    if (available.length === 0) {
      selectedTable = null;
      const nextSignature = JSON.stringify(tables.map((item) => [item.table, item.available, item.row_count]));
      if (nextSignature !== lastCardsSignature) {
        renderCards();
        lastCardsSignature = nextSignature;
      }
      if (job.type === "veri_hazirlama" && job.status === "running") {
        viewer.placeholder("Veri hazirlama calisiyor. Tablolar olustukca burada guncellenecek.");
      } else {
        viewer.placeholder("Veri hazirlama tamamlandiginda onizlemeler burada gosterilecek.");
      }
      previewLoadedTable = null;
      return;
    }

    if (!selectedTable || !available.some((item) => item.table === selectedTable)) {
      selectedTable = available[0].table;
    }

    const nextSignature = JSON.stringify(tables.map((item) => [item.table, item.available, item.row_count]));
    const shouldRenderCards =
      nextSignature !== lastCardsSignature ||
      previousSelected !== selectedTable;
    if (shouldRenderCards) {
      renderCards();
      lastCardsSignature = nextSignature;
    }

    const shouldReloadPreview =
      previewLoadedTable !== selectedTable ||
      (job.type === "veri_hazirlama" && job.status === "running");
    if (shouldReloadPreview) {
      await loadPreview(selectedTable);
    }
  }

  async function refreshJobAndData() {
    const { response, data } = await window.BIGBOSS.fetchJson("/api/is/durum");
    if (!response.ok) {
      return;
    }

    const status = window.BIGBOSS.renderJobPanel(data, jobPanelEls);
    waitAlert.sync(data);
    const busy = status === "queued" || status === "running";
    runBtn.disabled = busy;
    setFancyBusyButton(runBtn, busy, {
      busyIcon: "fa-gears",
      busyLabel: "Veri Hazirlama Calisiyor",
    });

    await refreshTables(data);
  }

  async function runVeriHazirlama() {
    runBtn.disabled = true;
    setFancyBusyButton(runBtn, true, {
      busyIcon: "fa-gears",
      busyLabel: "Veri Hazirlama Calisiyor",
    });
    const { response, data } = await window.BIGBOSS.fetchJson("/api/veri-hazirlama/baslat", { method: "POST" });
    if (response.ok) {
      window.BIGBOSS.setNotice(noticeEl, "Veri hazirlama isi siraya alindi.", "ok");
      waitAlert.sync(data);
    } else if (response.status === 409) {
      window.BIGBOSS.setNotice(noticeEl, data.error || "Baska bir is zaten calisiyor.", "warn");
    } else {
      window.BIGBOSS.setNotice(noticeEl, data.error || "Istek basarisiz oldu.", "error");
    }
    await refreshJobAndData();
  }

  async function uploadFile(event) {
    event.preventDefault();
    const fileInput = document.getElementById("file-input");
    if (!fileInput.files || fileInput.files.length === 0) {
      window.BIGBOSS.setNotice(noticeEl, "Lutfen bir Excel dosyasi secin.", "warn");
      return;
    }

    if (uploadBtn) {
      uploadBtn.disabled = true;
      setFancyBusyButton(uploadBtn, true, {
        busyIcon: "fa-cloud-arrow-up",
        busyLabel: "Dosya Yukleniyor",
      });
    }

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);

    try {
      const { response, data } = await window.BIGBOSS.fetchJson("/api/dosya/yukle", {
        method: "POST",
        body: formData,
      });
      if (response.ok) {
        if (data.warning) {
          window.BIGBOSS.setNotice(noticeEl, `Dosya yuklendi (gecici): ${data.warning}`, "warn");
        } else {
          window.BIGBOSS.setNotice(noticeEl, `Dosya yuklendi: ${data.saved_as}`, "ok");
        }
      } else {
        window.BIGBOSS.setNotice(noticeEl, data.error || "Yukleme basarisiz oldu.", "error");
      }
    } finally {
      if (uploadBtn) {
        uploadBtn.disabled = false;
        setFancyBusyButton(uploadBtn, false, {
          busyIcon: "fa-cloud-arrow-up",
          busyLabel: "Dosya Yukleniyor",
        });
      }
    }
  }

  document.getElementById("upload-form").addEventListener("submit", uploadFile);
  runBtn.addEventListener("click", runVeriHazirlama);

  refreshJobAndData();
  setInterval(refreshJobAndData, 2000);
})();
