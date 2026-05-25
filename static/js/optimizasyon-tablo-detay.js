(function () {
  const configEl = document.getElementById("table-page-config");
  if (!configEl) {
    return;
  }

  let config = {};
  try {
    config = JSON.parse(configEl.textContent || "{}");
  } catch (_error) {
    config = {};
  }

  const stateEl = document.getElementById("detail-state");
  const summaryEl = document.getElementById("detail-summary");
  const rowCountEl = document.getElementById("detail-row-count");
  const refreshBtn = document.getElementById("detail-refresh-btn");
  const exportLinkEl = document.getElementById("detail-export-link");
  const shellEl = document.getElementById("detail-shell");
  const captionEl = document.getElementById("detail-caption");
  const unitShellEl = document.getElementById("detail-unit-shell");

  const isReportPage = String(config.kind || "") === "report";
  const unitControl = isReportPage && config.unit_control && typeof config.unit_control === "object"
    ? config.unit_control
    : null;
  const configuredUnitOptions = unitControl && Array.isArray(unitControl.options)
    ? unitControl.options.map((item) => String(item || "").trim().toLowerCase()).filter(Boolean)
    : ["adet", "ton"];

  function normalizeUnit(value) {
    const unit = String(value || "").trim().toLowerCase();
    return unit === "adet" ? "adet" : "ton";
  }

  let selectedUnit = normalizeUnit(unitControl ? unitControl.default_unit : "ton");
  let unitLocked = Boolean(unitControl && unitControl.locked);
  let unitNote = unitControl ? String(unitControl.note || "") : "";

  const reportSlug = String(config.slug || "");
  const isRenkBazliFabrikaOzet = reportSlug === "renk-bazli-fabrika-ozet";
  const isAylikUretimDegisimSayisi = reportSlug === "aylik-uretim-degisim-sayisi";
  const isUssReport = reportSlug === "uss";
  const previewTableOptions = {};
  if (isReportPage) {
    previewTableOptions.textColumns = ["Kod", "ItemCode", "LocationCode", "Fabrika"];
    previewTableOptions.numberFormat = isAylikUretimDegisimSayisi
      ? {
          minimumFractionDigits: 0,
          maximumFractionDigits: 0,
          useGrouping: false,
        }
      : isUssReport
        ? {
            minimumFractionDigits: 0,
            maximumFractionDigits: 0,
            useGrouping: true,
          }
      : {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
          useGrouping: true,
        };
  }
  if (isRenkBazliFabrikaOzet) {
    previewTableOptions.quickFilterGroups = [
      {
        id: "tip",
        label: "Tip",
        column: "Tip",
        values: ["Uretim", "Stok", "Karsilanan"],
        allLabel: "Tum Tipler",
        sort: "none",
      },
      {
        id: "fabrika",
        label: "Fabrika",
        column: "Fabrika",
        allLabel: "Tum Fabrikalar",
        sort: "numeric",
      },
    ];
  }

  function showUssInfoModal() {
    if (!isUssReport || !window.Swal || typeof window.Swal.fire !== "function") {
      return;
    }
    window.Swal.fire({
      icon: "info",
      title: "ÜSS Talep Notu",
      html: "Bu tablodaki talepler, <b>ETL surecinden gecirilmemis ham talep verilerini</b> temsil eder.<br><br>Amac, ilk gelen talep fotografini oldugu gibi gormek ve planlama oncesi durumla karsilastirma yapmaktir.",
      confirmButtonText: "Anladim",
      confirmButtonColor: "#0e7490",
      background: "#f8fafc",
    });
  }

  const viewer = window.BIGBOSS.createPreviewTable(
    shellEl,
    captionEl,
    "Onizleme icin kaynak tablo bekleniyor.",
    previewTableOptions
  );

  function renderUnitControl() {
    if (!unitShellEl) {
      return;
    }
    if (!isReportPage || !unitControl) {
      unitShellEl.innerHTML = "";
      return;
    }

    const optionHtml = configuredUnitOptions
      .map((unit) => {
        const selected = unit === selectedUnit ? " selected" : "";
        const label = unit === "adet" ? "Adet" : "Ton";
        return `<option value="${unit}"${selected}>${label}</option>`;
      })
      .join("");
    const disabledAttr = unitLocked ? " disabled" : "";
    const noteText = unitNote || (unitLocked ? "Bu sayfada birim secimi sabittir." : "");
    const noteClass = noteText
      ? "mt-1 text-[11px] text-amber-700"
      : "mt-1 text-[11px] text-slate-500";

    unitShellEl.innerHTML = `
      <div class="mt-2 w-full rounded-xl border border-slate-200/80 bg-white/75 px-3 py-2">
        <div class="flex flex-wrap items-center gap-2">
          <label for="detail-unit-select" class="text-xs font-bold uppercase tracking-wide text-slate-600">Birim</label>
          <select
            id="detail-unit-select"
            class="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 outline-none transition focus:border-cyan-400 focus:ring-2 focus:ring-cyan-200 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
            ${disabledAttr}
          >
            ${optionHtml}
          </select>
          ${unitLocked ? "<span class='inline-flex items-center rounded-full border border-amber-300/70 bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-900'>Sabit</span>" : ""}
        </div>
        <p class="${noteClass}">${noteText || "Raporu secili birimde goruntuluyorsunuz."}</p>
      </div>
    `;

    const unitSelectEl = document.getElementById("detail-unit-select");
    if (unitSelectEl) {
      unitSelectEl.addEventListener("change", () => {
        selectedUnit = normalizeUnit(unitSelectEl.value);
        refreshDetail();
      });
    }
  }

  function setState(exists, available) {
    if (!stateEl) {
      return;
    }
    stateEl.className = "state-pill inline-flex items-center rounded-full border px-2.5 py-1 text-[11px] font-bold";
    if (!exists) {
      stateEl.classList.add("border-slate-300", "bg-slate-100", "text-slate-700");
      stateEl.textContent = "Bekleniyor";
      return;
    }
    if (available) {
      stateEl.classList.add("border-emerald-300/70", "bg-emerald-100/70", "text-emerald-900");
      stateEl.textContent = "Hazir";
      return;
    }
    stateEl.classList.add("border-amber-300/70", "bg-amber-100/70", "text-amber-900");
    stateEl.textContent = "Dosya Var";
  }

  function resolveExportUrl(href) {
    if (!href) {
      return null;
    }
    if (!isReportPage) {
      return href;
    }
    const unitParam = `unit=${encodeURIComponent(normalizeUnit(selectedUnit))}`;
    return href.includes("?") ? `${href}&${unitParam}` : `${href}?${unitParam}`;
  }

  function setExportLink(href) {
    if (!exportLinkEl) {
      return;
    }
    const resolvedHref = resolveExportUrl(href);
    const enabled = Boolean(resolvedHref);
    exportLinkEl.href = enabled ? resolvedHref : "#";
    exportLinkEl.classList.toggle("opacity-50", !enabled);
    exportLinkEl.classList.toggle("pointer-events-none", !enabled);
    exportLinkEl.setAttribute("aria-disabled", enabled ? "false" : "true");
    exportLinkEl.setAttribute("target", "_blank");
    exportLinkEl.setAttribute("rel", "noopener");
  }

  function findCatalogItem(catalogData) {
    if (!catalogData) {
      return null;
    }
    const items = catalogData[config.catalog_items_key] || [];
    return items.find((item) => String(item[config.catalog_item_key]) === String(config.key)) || null;
  }

  async function refreshDetail() {
    if (isReportPage && unitControl) {
      renderUnitControl();
    }
    setExportLink(config.export_api || null);

    const catalogResult = await window.BIGBOSS.fetchJson(config.catalog_api || "");
    if (!catalogResult.response.ok) {
      setState(false, false);
      if (summaryEl) {
        summaryEl.textContent = "Durum bilgisi alinamadi.";
      }
      if (rowCountEl) {
        rowCountEl.textContent = "Toplam kayit: -";
      }
      viewer.placeholder("Durum kontrolu su an yapilamiyor.");
      return;
    }

    const catalogData = catalogResult.data || {};
    const exists = Boolean(catalogData[config.catalog_exists_key]);
    const item = findCatalogItem(catalogData);
    const available = Boolean(item && item.available);
    setState(exists, available);

    if (summaryEl) {
      if (!exists) {
        summaryEl.textContent = "Kaynak dosya olusmadi. Optimizasyonu calistirin.";
      } else if (available) {
        summaryEl.textContent = "Sayfa onizlemeye hazir.";
      } else {
        summaryEl.textContent = "Kaynak dosya var ama bu sayfa henuz olusmamis.";
      }
    }

    if (!available) {
      if (rowCountEl) {
        rowCountEl.textContent = "Toplam kayit: -";
      }
      viewer.placeholder("Bu sayfa henuz hazir degil.");
      return;
    }

    const previewParams = [`limit=all`];
    if (isReportPage) {
      previewParams.push(`unit=${encodeURIComponent(normalizeUnit(selectedUnit))}`);
    }
    const previewResult = await window.BIGBOSS.fetchJson(`${config.preview_api}?${previewParams.join("&")}`);
    if (!previewResult.response.ok) {
      if (rowCountEl) {
        rowCountEl.textContent = "Toplam kayit: -";
      }
      viewer.placeholder((previewResult.data && previewResult.data.error) || "Onizleme alinamadi.");
      return;
    }

    const preview = previewResult.data || {};
    if (isReportPage) {
      if (typeof preview.effective_unit === "string" && preview.effective_unit) {
        selectedUnit = normalizeUnit(preview.effective_unit);
      }
      unitLocked = Boolean(preview.unit_locked);
      if (typeof preview.unit_note === "string") {
        unitNote = preview.unit_note;
      }
      renderUnitControl();
      setExportLink(config.export_api || null);
    }
    if (rowCountEl) {
      rowCountEl.textContent = `Toplam kayit: ${preview.row_count}`;
    }
    viewer.render(preview);
  }

  if (refreshBtn) {
    refreshBtn.addEventListener("click", refreshDetail);
  }

  if (isReportPage && unitControl) {
    renderUnitControl();
  }
  showUssInfoModal();
  viewer.placeholder("Onizleme hazirlaniyor...");
  refreshDetail();
})();
