(function () {
  const plannerStateEl = document.getElementById("planner-state");
  const reportStateEl = document.getElementById("report-state");
  const plannerSummaryEl = document.getElementById("planner-summary");
  const reportSummaryEl = document.getElementById("report-summary");
  const cards = Array.from(document.querySelectorAll("[data-page-kind][data-page-key]"));

  function setStatePill(el, exists, availableCount) {
    if (!el) {
      return;
    }
    el.className = "state-pill inline-flex items-center rounded-full border px-2.5 py-1 text-[11px] font-bold";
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

  function setSummary(el, exists, availableCount, totalCount) {
    if (!el) {
      return;
    }
    if (!exists) {
      el.textContent = "Kaynak dosya olusmadi. Optimizasyonu calistirin.";
      return;
    }
    el.textContent = `${availableCount}/${totalCount} sayfa kullanima hazir.`;
  }

  function setCardState(card, exists, item) {
    const stateEl = card.querySelector("[data-role='item-state']");
    const countEl = card.querySelector("[data-role='item-count']");
    if (!stateEl || !countEl) {
      return;
    }

    stateEl.className = "state-pill inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-bold";
    if (!exists || !item) {
      stateEl.classList.add("border-slate-300", "bg-slate-100", "text-slate-700");
      stateEl.textContent = "Bekleniyor";
      countEl.textContent = "-";
      return;
    }

    countEl.textContent = item.row_count === null || typeof item.row_count === "undefined" ? "-" : String(item.row_count);
    if (item.available) {
      stateEl.classList.add("border-emerald-300/70", "bg-emerald-100/70", "text-emerald-900");
      stateEl.textContent = "Hazir";
      return;
    }

    stateEl.classList.add("border-amber-300/70", "bg-amber-100/70", "text-amber-900");
    stateEl.textContent = "Dosya Var";
  }

  function updateCards(kind, exists, items, keyName) {
    const map = new Map((items || []).map((item) => [String(item[keyName]), item]));
    for (const card of cards) {
      if (card.dataset.pageKind !== kind) {
        continue;
      }
      const key = String(card.dataset.pageKey || "");
      setCardState(card, exists, map.get(key) || null);
    }
  }

  async function refreshHub() {
    const plannerResult = await window.BIGBOSS.fetchJson("/api/optimizasyon/tablolar");
    const reportResult = await window.BIGBOSS.fetchJson("/api/optimizasyon/raporlar");

    if (plannerResult.response.ok) {
      const plannerItems = plannerResult.data.tables || [];
      const availableCount = plannerItems.filter((item) => item.available).length;
      setStatePill(plannerStateEl, Boolean(plannerResult.data.db_exists), availableCount);
      setSummary(plannerSummaryEl, Boolean(plannerResult.data.db_exists), availableCount, plannerItems.length);
      updateCards("planner", Boolean(plannerResult.data.db_exists), plannerItems, "suffix");
    } else {
      setStatePill(plannerStateEl, false, 0);
      setSummary(plannerSummaryEl, false, 0, 0);
      updateCards("planner", false, [], "suffix");
    }

    if (reportResult.response.ok) {
      const reportItems = reportResult.data.sheets || [];
      const availableCount = reportItems.filter((item) => item.available).length;
      setStatePill(reportStateEl, Boolean(reportResult.data.file_exists), availableCount);
      setSummary(reportSummaryEl, Boolean(reportResult.data.file_exists), availableCount, reportItems.length);
      updateCards("report", Boolean(reportResult.data.file_exists), reportItems, "sheet");
    } else {
      setStatePill(reportStateEl, false, 0);
      setSummary(reportSummaryEl, false, 0, 0);
      updateCards("report", false, [], "sheet");
    }
  }

  refreshHub();
})();
