import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";

const sceneHost = document.getElementById("scene-host");
const simLayoutEl = document.getElementById("sim-layout");
const controlPanelEl = document.getElementById("control-panel");
const toggleControlPanelBtn = document.getElementById("toggle-control-panel-btn");
const laneListEl = document.getElementById("lane-list");
const statusEl = document.getElementById("sim-status");
const statLanesEl = document.getElementById("stat-lanes");
const statFurnacesEl = document.getElementById("stat-furnaces");
const statJobsEl = document.getElementById("stat-jobs");
const statSkippedEl = document.getElementById("stat-skipped");
const statRangeEl = document.getElementById("stat-range");
const statClockEl = document.getElementById("stat-clock");
const sceneOverlayEl = document.getElementById("scene-overlay");
const clockBadgeEl = document.getElementById("sim-clock-badge");

const playBtn = document.getElementById("play-btn");
const resetBtn = document.getElementById("reset-btn");
const stepBackBtn = document.getElementById("step-back-btn");
const stepForwardBtn = document.getElementById("step-forward-btn");
const speedRange = document.getElementById("speed-range");
const speedValue = document.getElementById("speed-value");
const windowStartEl = document.getElementById("window-start");
const windowEndEl = document.getElementById("window-end");
const applyWindowBtn = document.getElementById("window-apply");
const resetWindowBtn = document.getElementById("window-reset");
const timelineRangeEl = document.getElementById("timeline-range");
const timelineStartEl = document.getElementById("timeline-start");
const timelineCurrentEl = document.getElementById("timeline-current");
const timelineEndEl = document.getElementById("timeline-end");
const fitViewBtn = document.getElementById("fit-view-btn");
const topViewBtn = document.getElementById("top-view-btn");
const lineViewBtn = document.getElementById("line-view-btn");
const camForwardBtn = document.getElementById("cam-forward-btn");
const camBackBtn = document.getElementById("cam-back-btn");
const camUpBtn = document.getElementById("cam-up-btn");
const camDownBtn = document.getElementById("cam-down-btn");
const camLeftBtn = document.getElementById("cam-left-btn");
const camRightBtn = document.getElementById("cam-right-btn");
const camZoomInBtn = document.getElementById("cam-zoom-in-btn");
const camZoomOutBtn = document.getElementById("cam-zoom-out-btn");
const droneFlyBtn = document.getElementById("drone-fly-btn");

const filterSummaryEl = document.getElementById("filter-summary");
const factorySelectEl = document.getElementById("filter-fabrika");
const furnaceSelectEl = document.getElementById("filter-firin");
const laneSelectEl = document.getElementById("filter-hat");
const selectAllFactoryBtn = document.getElementById("select-all-fabrika");
const selectAllFurnaceBtn = document.getElementById("select-all-firin");
const selectAllLaneBtn = document.getElementById("select-all-hat");

const SIM_MONTH_MS = 30 * 24 * 60 * 60 * 1000;
const REAL_SEC_PER_MONTH = 60;
const BASE_SIM_MS_PER_SEC = SIM_MONTH_MS / REAL_SEC_PER_MONTH;
const DAY_MS = 24 * 60 * 60 * 1000;
const CONTROL_PANEL_PREF_KEY = "optimizasyon_sim_control_panel_hidden";

const MAX_JOB_BOXES = 4000;
const CLOCK_TEXT_REFRESH_MS = 120;
const LANE_STATUS_REFRESH_MS = 200;
const FLOW_UNITS_PER_JOB = 6;
const FLOW_TRAVEL_MIN_MS = 2.1 * DAY_MS;
const FLOW_TRAVEL_MAX_MS = 6.5 * DAY_MS;
const FLOW_ANIMATION_MS_PER_SEC = BASE_SIM_MS_PER_SEC * 0.22;
const FURNACE_GROUP_GAP = 12;
const FACTORY_GROUP_GAP = 28;

const TRACK_LENGTH = 240;
const LANE_SPACING = 12;
const STREAM_UNIT_LENGTH = 2.1;
const STREAM_GAP = 0.55;
const LANE_BRIDGE_GAP_MS = 18 * 60 * 60 * 1000;
const LANE_ENTRY_X = -TRACK_LENGTH / 2 - 4.8;
const FURNACE_X = -TRACK_LENGTH / 2 - 15.8;
const FURNACE_MANIFOLD_X = -TRACK_LENGTH / 2 - 13.0;
const FACTORY_X = -TRACK_LENGTH / 2 - 30.5;
const FACTORY_MANIFOLD_X = -TRACK_LENGTH / 2 - 27.0;
const MAX_WALKERS = 32;
const WORKER_IDLE_SWAY_PER_SEC = 1.55;
const WORKER_PATROL_AMPLITUDE = 1.45;
const WORKER_PATROL_RATE = 0.72;
const FORKLIFT_IDLE_SWAY_PER_SEC = 1.1;
const FORKLIFT_PATROL_AMPLITUDE = 1.15;
const FORKLIFT_PATROL_RATE = 0.9;
const PALLET_CAPACITY = 24;
const PALLET_ROWS = 3;
const PALLET_COLS = 4;
const PALLET_LAYERS = 2;
const PALLET_BOX_STEP_X = 0.62;
const PALLET_BOX_STEP_Z = 0.54;
const ROBOT_WORK_CYCLES_PER_SEC = 2.6;
const ROBOT_IDLE_CYCLES_PER_SEC = 0.6;
const JOB_EXIT_TRIGGER_X = TRACK_LENGTH / 2 - 10.5;
const FURNACE_SMOKE_PARTICLE_COUNT = 28;
const FURNACE_SMOKE_HEIGHT = 7.4;
const FURNACE_LAVA_FLICKER_HZ = 4.2;
const DRONE_INTRO_SEC = 2.1;
const DRONE_FLIGHT_SEC = 120;
const DRONE_CRUISE_ALTITUDE = 13.5;
const DRONE_TOP_ALTITUDE = 32;

const CLOSED_LANE_RAIL = new THREE.Color(0x334155);
const CLOSED_LANE_BASE = new THREE.Color(0x1e293b);
const CLOSED_MARKER = new THREE.Color(0x64748b);
const CONFLICT_COLOR = new THREE.Color(0xf43f5e);
const CONFLICT_EMISSIVE = new THREE.Color(0x7f1d1d);

const state = {
  allLanes: [],
  allJobs: [],
  filteredLanes: [],
  filteredJobs: [],
  furnaceColorSchedule: [],
  scheduleByFurnace: new Map(),
  laneStateById: new Map(),
  laneIndexById: new Map(),
  laneZById: new Map(),
  laneMeshes: new Map(),
  furnaceMeshes: new Map(),
  factoryMeshes: new Map(),
  domLabels: [],
  walkerActors: [],
  workerElapsedSec: 0,
  jobActors: [],
  stationByLane: new Map(),
  laneUiRefs: new Map(),
  labelTextureCache: new Map(),
  datasetMinMs: 0,
  datasetMaxMs: 1,
  windowStartMs: 0,
  windowEndMs: 1,
  minMs: 0,
  maxMs: 1,
  currentMs: 0,
  flowMs: 0,
  skippedRows: 0,
  colorSource: "Renk_Plani_X",
  colorSourceFallback: true,
  shownJobCount: 0,
  playing: true,
  speedMultiplier: Number(speedRange.value || 1),
  selectedFactories: new Set(),
  selectedFurnaces: new Set(),
  selectedHats: new Set(),
  uiClockElapsedMs: 0,
  uiLaneElapsedMs: 0,
  activeByLane: new Map(),
  timelineDragging: false,
  furnaceFxElapsedSec: 0,
  controlPanelCollapsed: false,
  droneCinematic: null,
};

let renderer;
let labelRenderer;
let scene;
let camera;
let controls;
let animationFrameId = null;
let resizeObserver = null;
const threeClock = new THREE.Clock();

function toFriendlyUiMessage(message) {
  const raw = String(message || "").trim();
  if (!raw) {
    return "Simulasyon baslatilamadi.";
  }
  let text = raw;
  text = text.replaceAll("Full_ORTools_Plan_Uretim_Isleri", "Uretim Isleri");
  text = text.replaceAll("Renk_Plani_X", "Renk Plani");
  text = text.replace(/tablosu bulunamadi/gi, "kaynak verisi bulunamadi");
  text = text.replace(
    /Simulasyon icin yeterli Plan verisi bulunamadi\./gi,
    "Simulasyon icin yeterli uretim verisi bulunamadi."
  );
  return text;
}

function showError(message) {
  const uiMessage = toFriendlyUiMessage(message);
  if (typeof Swal !== "undefined") {
    Swal.fire({
      icon: "error",
      title: "Simulasyon Baslatilamadi",
      text: uiMessage,
      background: "#0f172a",
      color: "#e2e8f0",
      confirmButtonText: "Tamam",
    });
  }
}

function updateControlPanelToggleLabel() {
  if (!toggleControlPanelBtn) {
    return;
  }
  const labelEl = toggleControlPanelBtn.querySelector("[data-role='label']");
  const iconEl = toggleControlPanelBtn.querySelector("i");
  const collapsed = Boolean(state.controlPanelCollapsed);

  if (labelEl) {
    labelEl.textContent = collapsed ? "Kontrol Kulesini Goster" : "Kontrol Kulesini Gizle";
  }
  if (iconEl) {
    iconEl.classList.toggle("fa-eye", collapsed);
    iconEl.classList.toggle("fa-eye-slash", !collapsed);
  }
  toggleControlPanelBtn.setAttribute("aria-pressed", collapsed ? "true" : "false");
}

function setControlPanelCollapsed(nextCollapsed, persist = true) {
  const collapsed = Boolean(nextCollapsed);
  state.controlPanelCollapsed = collapsed;
  document.body.classList.toggle("control-panel-collapsed", collapsed);
  if (controlPanelEl) {
    controlPanelEl.setAttribute("aria-hidden", collapsed ? "true" : "false");
  }
  if (simLayoutEl) {
    simLayoutEl.style.gridTemplateColumns = collapsed ? "minmax(0, 1fr)" : "";
  }
  updateControlPanelToggleLabel();
  if (persist) {
    try {
      localStorage.setItem(CONTROL_PANEL_PREF_KEY, collapsed ? "1" : "0");
    } catch (_err) {
      // no-op: storage can be unavailable in private browsing contexts
    }
  }
}

function bindLayoutControls() {
  if (!toggleControlPanelBtn) {
    return;
  }
  toggleControlPanelBtn.addEventListener("click", () => {
    setControlPanelCollapsed(!state.controlPanelCollapsed);
  });
  let savedCollapsed = false;
  try {
    savedCollapsed = localStorage.getItem(CONTROL_PANEL_PREF_KEY) === "1";
  } catch (_err) {
    savedCollapsed = false;
  }
  setControlPanelCollapsed(savedCollapsed, false);
}

function toDate(value) {
  const dt = new Date(value);
  return Number.isNaN(dt.getTime()) ? null : dt;
}

function normalizeToken(value) {
  const map = {
    "ç": "c",
    "ğ": "g",
    "ı": "i",
    "ö": "o",
    "ş": "s",
    "ü": "u",
  };
  const text = String(value || "").toLowerCase();
  let normalized = "";
  for (const ch of text) {
    normalized += map[ch] || ch;
  }
  return normalized;
}

function hashColor(seed) {
  let hash = 0;
  const text = String(seed || "-");
  for (let i = 0; i < text.length; i += 1) {
    hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
  }
  const hue = hash % 360;
  const color = new THREE.Color();
  color.setHSL(hue / 360, 0.78, 0.53);
  return color;
}

function toReadableLabelColor(color) {
  const c = (color || new THREE.Color(0x0f172a)).clone();
  const luminance = c.r * 0.299 + c.g * 0.587 + c.b * 0.114;
  if (luminance > 0.72) {
    c.lerp(new THREE.Color(0x0f172a), 0.68);
  } else if (luminance < 0.22) {
    c.lerp(new THREE.Color(0xe2e8f0), 0.55);
  } else {
    c.lerp(new THREE.Color(0x0f172a), 0.22);
  }
  return c.getStyle();
}

function colorFromPlanName(name, fallbackSeed = "-") {
  const raw = String(name || "").trim();
  const hexMatch = raw.match(/#?([0-9a-fA-F]{6})\b/);
  if (hexMatch) {
    return new THREE.Color(`#${hexMatch[1]}`);
  }
  const token = normalizeToken(name);
  const rules = [
    { terms: ["renksiz", "clear", "seffaf"], hex: "#7dd3fc" },
    { terms: ["yesil", "green", "zeytin"], hex: "#34d399" },
    { terms: ["mavi", "blue", "lacivert"], hex: "#60a5fa" },
    { terms: ["sari", "yellow", "amber", "bal"], hex: "#fbbf24" },
    { terms: ["kirmizi", "red"], hex: "#ef4444" },
    { terms: ["turuncu", "orange"], hex: "#fb923c" },
    { terms: ["siyah", "black"], hex: "#0f172a" },
    { terms: ["beyaz", "white"], hex: "#e2e8f0" },
    { terms: ["mor", "purple", "violet"], hex: "#a78bfa" },
    { terms: ["pembe", "pink"], hex: "#f472b6" },
    { terms: ["gri", "gray", "grey"], hex: "#94a3b8" },
    { terms: ["kahve", "brown"], hex: "#b45309" },
  ];
  for (const rule of rules) {
    if (rule.terms.some((term) => token.includes(term))) {
      return new THREE.Color(rule.hex);
    }
  }
  return hashColor(fallbackSeed);
}

function formatDate(value, includeSeconds = true) {
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) {
    return "-";
  }
  return dt.toLocaleString("tr-TR", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: includeSeconds ? "2-digit" : undefined,
  });
}

function formatTopClockDate(value) {
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) {
    return "-";
  }
  const dayText = dt
    .toLocaleDateString("tr-TR", {
      day: "numeric",
      month: "long",
      weekday: "long",
    });
  const hour = String(dt.getHours()).padStart(2, "0");
  const minute = String(dt.getMinutes()).padStart(2, "0");
  return `${dayText} Saat ${hour} ${minute}`;
}

function formatDateInputValue(value) {
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) {
    return "";
  }
  const pad = (num) => String(num).padStart(2, "0");
  const year = dt.getFullYear();
  const month = pad(dt.getMonth() + 1);
  const day = pad(dt.getDate());
  const hour = pad(dt.getHours());
  const minute = pad(dt.getMinutes());
  return `${year}-${month}-${day}T${hour}:${minute}`;
}

function clampMs(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function smoothStep01(value) {
  const t = clampMs(value, 0, 1);
  return t * t * (3 - 2 * t);
}

function mapMsToTimelineValue(value) {
  if (state.maxMs <= state.minMs) {
    return 0;
  }
  const ratio = (value - state.minMs) / (state.maxMs - state.minMs);
  return Math.round(clampMs(ratio, 0, 1) * 1000);
}

function mapTimelineValueToMs(rawValue) {
  const value = Number(rawValue);
  if (!Number.isFinite(value) || state.maxMs <= state.minMs) {
    return state.minMs;
  }
  const ratio = clampMs(value / 1000, 0, 1);
  return state.minMs + ratio * (state.maxMs - state.minMs);
}

function sortTextValues(values) {
  return [...values].sort((a, b) => a.localeCompare(b, "tr", { sensitivity: "base", numeric: true }));
}

function selectAllOptions(selectEl) {
  for (const option of selectEl.options) {
    option.selected = true;
  }
}

function getSelectedValues(selectEl) {
  return new Set([...selectEl.selectedOptions].map((opt) => opt.value));
}

function setStatus(running) {
  statusEl.className = "inline-flex items-center rounded-full border px-3 py-1 text-[11px] font-bold uppercase tracking-wide";
  if (running) {
    statusEl.classList.add("border-cyan-400/70", "bg-cyan-500/20", "text-cyan-100");
    statusEl.textContent = "Calisiyor";
  } else {
    statusEl.classList.add("border-amber-400/70", "bg-amber-500/20", "text-amber-100");
    statusEl.textContent = "Duraklatildi";
  }
}

function updatePlayButton() {
  playBtn.innerHTML = state.playing
    ? "<i class='fa-solid fa-pause'></i><span>Duraklat</span>"
    : "<i class='fa-solid fa-play'></i><span>Devam Et</span>";
}

function updateDroneButtonLabel() {
  if (!droneFlyBtn) {
    return;
  }
  const active = Boolean(state.droneCinematic?.active);
  droneFlyBtn.innerHTML = active
    ? "<i class='fa-solid fa-square'></i><span>Drone Gosterisini Bitir</span>"
    : "<i class='fa-solid fa-helicopter'></i><span>Drone Ucur</span>";
}

function updateSpeedLabel() {
  speedValue.textContent = `${state.speedMultiplier.toFixed(1)}x`;
}

function buildScheduleIndex() {
  state.scheduleByFurnace.clear();
  for (const item of state.furnaceColorSchedule) {
    const start = toDate(item.start_iso);
    const end = toDate(item.end_iso) || start;
    if (!start || !end) {
      continue;
    }
    const startMs = start.getTime();
    const endMs = end.getTime() >= startMs ? end.getTime() : startMs;
    const key = `${item.fabrika}/${item.firin}`;
    if (!state.scheduleByFurnace.has(key)) {
      state.scheduleByFurnace.set(key, []);
    }
    const renkText = String(item.renk || "BILINMEYEN");
    const token = normalizeToken(renkText);
    const isClosed = token.includes("kapali") || token.includes("calisilmaz") || token.includes("durus");
    state.scheduleByFurnace.get(key).push({
      startMs,
      endMs,
      renk: renkText,
      closed: isClosed,
      color: isClosed ? CLOSED_LANE_RAIL.clone() : colorFromPlanName(item.renk, key),
    });
  }

  for (const [key, entries] of state.scheduleByFurnace.entries()) {
    entries.sort((a, b) => a.startMs - b.startMs);
    state.scheduleByFurnace.set(key, entries);
  }
}

function getFurnaceStateAt(fabrika, firin, atMs) {
  if (state.colorSourceFallback) {
    return {
      open: true,
      color: hashColor(`${fabrika}/${firin}`),
      renk: "FALLBACK",
    };
  }
  const entries = state.scheduleByFurnace.get(`${fabrika}/${firin}`) || [];
  for (const entry of entries) {
    if (atMs >= entry.startMs && atMs <= entry.endMs) {
      return {
        open: !entry.closed,
        color: entry.closed ? CLOSED_LANE_RAIL.clone() : entry.color,
        renk: entry.renk,
      };
    }
  }
  return { open: false, color: CLOSED_LANE_RAIL, renk: "KAPALI" };
}

function populateSelect(selectEl, options, selectedValues) {
  selectEl.innerHTML = "";
  for (const value of options) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = value;
    opt.selected = selectedValues.has(value);
    selectEl.appendChild(opt);
  }
}

function buildFactoryOptions() {
  const values = sortTextValues(new Set(state.allLanes.map((lane) => lane.fabrika)));
  const selected = values.length ? new Set(values) : new Set();
  populateSelect(factorySelectEl, values, selected);
}

function rebuildFurnaceOptions() {
  const selectedFactories = getSelectedValues(factorySelectEl);
  const available = sortTextValues(
    new Set(
      state.allLanes
        .filter((lane) => selectedFactories.has(lane.fabrika))
        .map((lane) => lane.firin)
    )
  );
  const prev = getSelectedValues(furnaceSelectEl);
  const next = new Set([...prev].filter((value) => available.includes(value)));
  if (!next.size && available.length) {
    available.forEach((value) => next.add(value));
  }
  populateSelect(furnaceSelectEl, available, next);
}

function rebuildLaneOptions() {
  const selectedFactories = getSelectedValues(factorySelectEl);
  const selectedFurnaces = getSelectedValues(furnaceSelectEl);

  const available = sortTextValues(
    new Set(
      state.allLanes
        .filter((lane) => selectedFactories.has(lane.fabrika) && selectedFurnaces.has(lane.firin))
        .map((lane) => lane.hat)
    )
  );
  const prev = getSelectedValues(laneSelectEl);
  const next = new Set([...prev].filter((value) => available.includes(value)));
  if (!next.size && available.length) {
    available.forEach((value) => next.add(value));
  }
  populateSelect(laneSelectEl, available, next);
}

function updateFilterState() {
  state.selectedFactories = getSelectedValues(factorySelectEl);
  state.selectedFurnaces = getSelectedValues(furnaceSelectEl);
  state.selectedHats = getSelectedValues(laneSelectEl);
}

function updateTimeWindowUi() {
  timelineStartEl.textContent = formatDate(state.minMs, false);
  timelineEndEl.textContent = formatDate(state.maxMs, false);
  timelineCurrentEl.textContent = formatDate(state.currentMs, true);
  timelineRangeEl.value = String(mapMsToTimelineValue(state.currentMs));
  windowStartEl.value = formatDateInputValue(state.minMs);
  windowEndEl.value = formatDateInputValue(state.maxMs);
}

function setSimulationWindow(startMs, endMs, resetCurrent = false) {
  const boundedStart = clampMs(startMs, state.datasetMinMs, state.datasetMaxMs);
  const boundedEnd = clampMs(endMs, state.datasetMinMs, state.datasetMaxMs);
  const finalStart = Math.min(boundedStart, boundedEnd);
  const finalEnd = Math.max(boundedStart, boundedEnd);

  state.windowStartMs = finalStart;
  state.windowEndMs = finalEnd;
  state.minMs = finalStart;
  state.maxMs = finalEnd > finalStart ? finalEnd : finalStart + DAY_MS;

  if (resetCurrent || !Number.isFinite(state.currentMs)) {
    state.currentMs = state.minMs;
  } else {
    state.currentMs = clampMs(state.currentMs, state.minMs, state.maxMs);
  }
  if (resetCurrent || !Number.isFinite(state.flowMs)) {
    state.flowMs = state.currentMs;
  } else {
    state.flowMs = clampMs(state.flowMs, state.minMs, state.maxMs);
  }
  updateTimeWindowUi();
}

function applyWindowInputs(resetCurrent = false) {
  const start = toDate(windowStartEl.value);
  const end = toDate(windowEndEl.value);

  const startMs = start ? start.getTime() : state.datasetMinMs;
  const endMs = end ? end.getTime() : state.datasetMaxMs;
  setSimulationWindow(startMs, endMs, resetCurrent);
}

function applyFilters() {
  updateFilterState();

  const rawFilteredLanes = state.allLanes.filter(
    (lane) => state.selectedFactories.has(lane.fabrika)
      && state.selectedFurnaces.has(lane.firin)
      && state.selectedHats.has(lane.hat)
  );

  const furnaceBuckets = new Map();
  for (const lane of rawFilteredLanes) {
    const key = `${lane.fabrika}/${lane.firin}`;
    if (!furnaceBuckets.has(key)) {
      furnaceBuckets.set(key, []);
    }
    furnaceBuckets.get(key).push(lane);
  }

  const sortedFurnaceKeys = sortTextValues(new Set(furnaceBuckets.keys()));
  const arrangedLanes = [];
  const zMap = new Map();
  let zCursor = 0;
  let previousFactory = null;

  for (const furnaceKey of sortedFurnaceKeys) {
    const [factoryCode] = furnaceKey.split("/");
    const bucket = [...(furnaceBuckets.get(furnaceKey) || [])].sort((a, b) => {
      if (a.hat === b.hat) {
        return a.lane_id.localeCompare(b.lane_id, "tr", { sensitivity: "base", numeric: true });
      }
      return a.hat.localeCompare(b.hat, "tr", { sensitivity: "base", numeric: true });
    });
    if (arrangedLanes.length) {
      zCursor += previousFactory && previousFactory !== factoryCode ? FACTORY_GROUP_GAP : FURNACE_GROUP_GAP;
    }
    for (const lane of bucket) {
      arrangedLanes.push(lane);
      zMap.set(lane.lane_id, zCursor);
      zCursor += LANE_SPACING;
    }
    previousFactory = factoryCode;
  }

  if (arrangedLanes.length) {
    const values = [...zMap.values()];
    const minZ = Math.min(...values);
    const maxZ = Math.max(...values);
    const centerZ = (minZ + maxZ) / 2;
    for (const [laneId, z] of zMap.entries()) {
      zMap.set(laneId, z - centerZ);
    }
  }

  state.filteredLanes = arrangedLanes;
  state.laneZById = zMap;

  const visibleLaneIds = new Set(state.filteredLanes.map((lane) => lane.lane_id));
  state.filteredJobs = state.allJobs.filter(
    (job) => visibleLaneIds.has(job.lane_id)
      && job.endMs >= state.minMs
      && job.startMs <= state.maxMs
  );
  state.filteredJobs.sort((a, b) => a.startMs - b.startMs);

  const summary = [];
  summary.push(`Fabrika ${state.selectedFactories.size}`);
  summary.push(`Firin ${state.selectedFurnaces.size}`);
  summary.push(`Hat ${state.selectedHats.size}`);
  summary.push(`Aralik ${formatDate(state.minMs, false)} - ${formatDate(state.maxMs, false)}`);
  filterSummaryEl.textContent = summary.join(" | ");
}

function updateStats() {
  const totalFurnaces = new Set(state.allLanes.map((lane) => `${lane.fabrika}/${lane.firin}`)).size;
  const filteredFurnaces = new Set(state.filteredLanes.map((lane) => `${lane.fabrika}/${lane.firin}`)).size;
  statLanesEl.textContent = `${state.filteredLanes.length}/${state.allLanes.length}`;
  statFurnacesEl.textContent = `${filteredFurnaces}/${totalFurnaces}`;
  statJobsEl.textContent = `${state.filteredJobs.length}/${state.allJobs.length}`;
  statSkippedEl.textContent = String(state.skippedRows);
  statRangeEl.textContent = `${formatDate(state.minMs, false)} - ${formatDate(state.maxMs, false)}`;
}

function clearObjectFromScene(object) {
  if (!object) {
    return;
  }
  object.traverse((child) => {
    if (child.geometry && typeof child.geometry.dispose === "function") {
      child.geometry.dispose();
    }
    const materials = child.material
      ? (Array.isArray(child.material) ? child.material : [child.material])
      : [];
    for (const material of materials) {
      if (material.map && !state.labelTextureCache.has(material.map.__labelKey)) {
        material.map.dispose();
      }
      if (typeof material.dispose === "function") {
        material.dispose();
      }
    }
  });
  scene.remove(object);
}

function clearDynamicScene() {
  if (state.droneCinematic) {
    stopDroneCinematic(false);
  }
  for (const refs of state.laneMeshes.values()) {
    clearObjectFromScene(refs.group);
  }
  for (const refs of state.furnaceMeshes.values()) {
    clearObjectFromScene(refs.group);
  }
  for (const refs of state.factoryMeshes.values()) {
    clearObjectFromScene(refs.group);
  }
  for (const walker of state.walkerActors) {
    clearObjectFromScene(walker.group);
    if (walker.forkliftGroup) {
      clearObjectFromScene(walker.forkliftGroup);
    }
    if (walker.robotGroup) {
      clearObjectFromScene(walker.robotGroup);
    }
    if (walker.palletGroup) {
      clearObjectFromScene(walker.palletGroup);
    }
  }
  for (const actor of state.jobActors) {
    for (const unit of actor.units) {
      clearObjectFromScene(unit);
    }
    if (actor.label) {
      clearObjectFromScene(actor.label);
    }
  }
  state.laneMeshes.clear();
  state.furnaceMeshes.clear();
  state.factoryMeshes.clear();
  state.domLabels = [];
  state.walkerActors = [];
  state.workerElapsedSec = 0;
  state.jobActors = [];
  state.furnaceFxElapsedSec = 0;
  state.stationByLane.clear();
  state.laneIndexById.clear();
  state.laneStateById.clear();
}

function createLanePanel() {
  if (!state.filteredLanes.length) {
    laneListEl.innerHTML = "<div class='text-slate-500'>Filtreye uygun hat yok.</div>";
    state.laneUiRefs.clear();
    return;
  }

  laneListEl.innerHTML = state.filteredLanes.map((lane) => {
    const laneId = lane.lane_id;
    return `
      <div class="mb-2 rounded-lg border border-slate-700/70 bg-slate-800/60 px-2 py-1.5 transition hover:border-cyan-400/60 hover:bg-slate-700/50" data-lane-id="${laneId}">
        <div class="flex items-center justify-between gap-2 text-[11px]">
          <span class="inline-flex items-center gap-2">
            <span class="inline-block h-2.5 w-2.5 rounded-full bg-slate-400" data-role="dot"></span>
            <strong>${lane.fabrika}/${lane.firin}/${lane.hat}</strong>
          </span>
          <span class="text-[11px] text-slate-300" data-role="state">-</span>
        </div>
        <div class="mt-1 flex items-center justify-between text-[11px] text-slate-400">
          <span data-role="active">0 aktif</span>
          <button type="button" class="rounded border border-slate-500/80 bg-slate-700/60 px-1.5 py-0.5 text-[10px] font-semibold text-slate-200 hover:bg-slate-600/70" data-role="focus">
            Odakla
          </button>
        </div>
      </div>
    `;
  }).join("");

  state.laneUiRefs.clear();
  for (const card of laneListEl.querySelectorAll("[data-lane-id]")) {
    const laneId = card.getAttribute("data-lane-id");
    const focusBtn = card.querySelector("[data-role='focus']");
    if (focusBtn) {
      focusBtn.addEventListener("click", () => {
        focusLane(laneId);
      });
    }
    state.laneUiRefs.set(laneId, {
      dotEl: card.querySelector("[data-role='dot']"),
      stateEl: card.querySelector("[data-role='state']"),
      activeEl: card.querySelector("[data-role='active']"),
      cardEl: card,
    });
  }
}

function createTextTexture(labelText) {
  const key = String(labelText || "-");
  if (state.labelTextureCache.has(key)) {
    return state.labelTextureCache.get(key);
  }

  const canvas = document.createElement("canvas");
  const width = 860;
  const height = 188;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");

  if (!ctx) {
    return null;
  }

  ctx.fillStyle = "rgba(255, 255, 255, 0.98)";
  ctx.strokeStyle = "rgba(15, 23, 42, 0.88)";
  ctx.lineWidth = 4;
  ctx.shadowColor = "rgba(15, 23, 42, 0.18)";
  ctx.shadowBlur = 12;
  ctx.shadowOffsetY = 4;
  if (typeof ctx.roundRect === "function") {
    ctx.beginPath();
    ctx.roundRect(10, 10, width - 20, height - 42, 30);
    ctx.fill();
    ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.shadowOffsetY = 0;
    ctx.beginPath();
    ctx.moveTo(width / 2 - 22, height - 42);
    ctx.lineTo(width / 2 + 22, height - 42);
    ctx.lineTo(width / 2, height - 14);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else {
    ctx.fillRect(10, 10, width - 20, height - 42);
    ctx.strokeRect(10, 10, width - 20, height - 42);
  }

  ctx.fillStyle = "#0f172a";
  ctx.font = "800 50px Manrope, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const text = key.length > 31 ? `${key.slice(0, 30)}...` : key;
  ctx.fillText(text, width / 2, height / 2 - 10);

  const texture = new THREE.CanvasTexture(canvas);
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.__labelKey = key;
  state.labelTextureCache.set(key, texture);
  return texture;
}

function createLabelSprite(labelText, scaleX = 3.2, scaleY = 0.58, options = {}) {
  const { fixedSize = false, alwaysOnTop = false } = options;
  const texture = createTextTexture(labelText);
  if (!texture) {
    return null;
  }
  const material = new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthTest: !alwaysOnTop,
    depthWrite: false,
    sizeAttenuation: !fixedSize,
  });
  const sprite = new THREE.Sprite(material);
  sprite.renderOrder = alwaysOnTop ? 90 : 6;
  sprite.scale.set(scaleX, scaleY, 1);
  return sprite;
}

function createDomLabel(labelText, role = "furnace") {
  const root = document.createElement("div");
  root.className = `scene-label scene-label-${role}`;
  root.textContent = String(labelText || "-");
  const label = new CSS2DObject(root);
  if (label.center) {
    // Anchor label bottom-center so text sits just above the related geometry.
    label.center.set(0.5, 1);
  }
  return label;
}

function createForkliftActor() {
  const group = new THREE.Group();
  const chassisMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, metalness: 0.28, roughness: 0.34 });
  const frameMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.34, roughness: 0.28 });
  const seatMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.12, roughness: 0.5 });
  const forkMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.58, roughness: 0.23 });
  const tireMat = new THREE.MeshStandardMaterial({ color: 0x111827, metalness: 0.05, roughness: 0.82 });
  const rimMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.72, roughness: 0.2 });
  const glassMat = new THREE.MeshStandardMaterial({
    color: 0xbfdbfe,
    emissive: new THREE.Color(0x1d4ed8),
    emissiveIntensity: 0.18,
    metalness: 0.1,
    roughness: 0.18,
    transparent: true,
    opacity: 0.58,
  });
  const beaconMat = new THREE.MeshStandardMaterial({
    color: 0xf59e0b,
    emissive: new THREE.Color(0xf59e0b),
    emissiveIntensity: 1.05,
    metalness: 0.08,
    roughness: 0.24,
    transparent: true,
    opacity: 0.85,
  });

  const chassis = new THREE.Mesh(new THREE.BoxGeometry(2.85, 0.82, 1.58), chassisMat);
  chassis.position.set(0, 1.54, 0);
  group.add(chassis);

  const counterWeight = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.84, 1.5), frameMat.clone());
  counterWeight.position.set(-1.02, 1.82, 0);
  group.add(counterWeight);

  const seatBase = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.2, 0.62), seatMat.clone());
  seatBase.position.set(-0.2, 2.0, 0);
  group.add(seatBase);
  const seatBack = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.56, 0.62), seatMat);
  seatBack.position.set(-0.44, 2.34, 0);
  group.add(seatBack);

  const roofPosts = [
    { x: -0.55, z: -0.57 },
    { x: -0.55, z: 0.57 },
    { x: 0.18, z: -0.57 },
    { x: 0.18, z: 0.57 },
  ];
  for (const post of roofPosts) {
    const mesh = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 1.06, 10), frameMat.clone());
    mesh.position.set(post.x, 2.44, post.z);
    group.add(mesh);
  }
  const roof = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.08, 1.36), frameMat.clone());
  roof.position.set(-0.18, 2.97, 0);
  group.add(roof);

  const mastLeft = new THREE.Mesh(new THREE.BoxGeometry(0.12, 2.2, 0.12), frameMat.clone());
  mastLeft.position.set(1.15, 2.24, -0.42);
  group.add(mastLeft);
  const mastRight = new THREE.Mesh(new THREE.BoxGeometry(0.12, 2.2, 0.12), frameMat.clone());
  mastRight.position.set(1.15, 2.24, 0.42);
  group.add(mastRight);
  const mastTop = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.1, 0.96), frameMat.clone());
  mastTop.position.set(1.15, 3.3, 0);
  group.add(mastTop);

  const carriage = new THREE.Group();
  carriage.position.set(1.3, 1.95, 0);
  carriage.userData.baseY = carriage.position.y;
  const carriagePlate = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.64, 0.94), forkMat.clone());
  carriagePlate.position.set(0, 0, 0);
  carriage.add(carriagePlate);
  const forkLeft = new THREE.Mesh(new THREE.BoxGeometry(1.12, 0.09, 0.14), forkMat.clone());
  forkLeft.position.set(0.62, -0.35, -0.26);
  carriage.add(forkLeft);
  const forkRight = new THREE.Mesh(new THREE.BoxGeometry(1.12, 0.09, 0.14), forkMat.clone());
  forkRight.position.set(0.62, -0.35, 0.26);
  carriage.add(forkRight);
  group.add(carriage);

  const windscreen = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.54, 0.05), glassMat);
  windscreen.position.set(0.45, 2.42, 0);
  windscreen.rotation.z = -0.08;
  group.add(windscreen);

  const headLampL = new THREE.Mesh(new THREE.SphereGeometry(0.07, 10, 8), new THREE.MeshStandardMaterial({
    color: 0xfef3c7,
    emissive: new THREE.Color(0xf59e0b),
    emissiveIntensity: 0.38,
    metalness: 0.08,
    roughness: 0.28,
  }));
  headLampL.position.set(1.4, 1.9, -0.46);
  group.add(headLampL);
  const headLampR = new THREE.Mesh(new THREE.SphereGeometry(0.07, 10, 8), headLampL.material.clone());
  headLampR.position.set(1.4, 1.9, 0.46);
  group.add(headLampR);

  const beacon = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.14, 12), beaconMat);
  beacon.position.set(-0.95, 3.06, 0);
  group.add(beacon);

  const wheelData = [
    { x: 0.68, z: -0.64, radius: 0.37, width: 0.24 },
    { x: 0.68, z: 0.64, radius: 0.37, width: 0.24 },
    { x: -0.92, z: -0.62, radius: 0.28, width: 0.2 },
    { x: -0.92, z: 0.62, radius: 0.28, width: 0.2 },
  ];
  const wheels = [];
  for (const spec of wheelData) {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(spec.radius, spec.radius, spec.width, 18), tireMat.clone());
    wheel.position.set(spec.x, 1.08, spec.z);
    wheel.rotation.z = Math.PI / 2;
    group.add(wheel);
    wheels.push(wheel);

    const rim = new THREE.Mesh(new THREE.CylinderGeometry(spec.radius * 0.5, spec.radius * 0.5, spec.width + 0.02, 16), rimMat.clone());
    rim.position.copy(wheel.position);
    rim.rotation.z = Math.PI / 2;
    group.add(rim);
  }

  return {
    group,
    wheels,
    beacon,
    carriage,
  };
}

function createPalletBaseMesh() {
  const pallet = new THREE.Group();
  const woodMat = new THREE.MeshStandardMaterial({ color: 0xb98152, metalness: 0.05, roughness: 0.84 });
  const woodDark = new THREE.MeshStandardMaterial({ color: 0x8a5a34, metalness: 0.05, roughness: 0.88 });

  const runnerZ = [-0.63, 0, 0.63];
  for (const z of runnerZ) {
    const runner = new THREE.Mesh(new THREE.BoxGeometry(2.62, 0.14, 0.3), woodDark.clone());
    runner.position.set(0, 0.08, z);
    pallet.add(runner);
  }
  const plankZ = [-0.72, -0.36, 0, 0.36, 0.72];
  for (const z of plankZ) {
    const plank = new THREE.Mesh(new THREE.BoxGeometry(2.7, 0.08, 0.24), woodMat.clone());
    plank.position.set(0, 0.2, z);
    pallet.add(plank);
  }
  return pallet;
}

function createPalletStackActor() {
  const group = new THREE.Group();
  const palletBase = createPalletBaseMesh();
  group.add(palletBase);

  const boxes = [];
  const bottleGeom = createBottleGeometry(0.58, 0.14, 0.05, 10);
  const perLayer = PALLET_ROWS * PALLET_COLS;
  const xStart = -((PALLET_COLS - 1) * PALLET_BOX_STEP_X) / 2;
  const zStart = -((PALLET_ROWS - 1) * PALLET_BOX_STEP_Z) / 2;
  const layerHeight = 0.44;

  for (let layer = 0; layer < PALLET_LAYERS; layer += 1) {
    for (let row = 0; row < PALLET_ROWS; row += 1) {
      for (let col = 0; col < PALLET_COLS; col += 1) {
        const idx = layer * perLayer + row * PALLET_COLS + col;
        if (idx >= PALLET_CAPACITY) {
          continue;
        }
        const box = new THREE.Mesh(
          bottleGeom,
          new THREE.MeshStandardMaterial({
            color: 0xcbd5e1,
            emissive: new THREE.Color(0x1e293b),
            emissiveIntensity: 0.05,
            metalness: 0.08,
            roughness: 0.16,
            transparent: true,
            opacity: 0.9,
          })
        );
        box.position.set(
          xStart + col * PALLET_BOX_STEP_X,
          0.5 + layer * layerHeight,
          zStart + row * PALLET_BOX_STEP_Z
        );
        box.visible = false;
        group.add(box);
        boxes.push(box);
      }
    }
  }
  return { group, boxes };
}

function createCarriedPalletActor() {
  const group = new THREE.Group();
  group.add(createPalletBaseMesh());
  const boxes = [];
  const carriedGeom = createBottleGeometry(0.56, 0.14, 0.05, 10);
  const coords = [
    [-0.42, 0.52, -0.3],
    [-0.42, 0.52, 0.3],
    [0.18, 0.52, -0.3],
    [0.18, 0.52, 0.3],
    [-0.12, 0.94, -0.3],
    [-0.12, 0.94, 0.3],
    [0.48, 0.94, -0.3],
    [0.48, 0.94, 0.3],
  ];
  for (const [x, y, z] of coords) {
    const box = new THREE.Mesh(
      carriedGeom,
      new THREE.MeshStandardMaterial({
        color: 0xcbd5e1,
        emissive: new THREE.Color(0x334155),
        emissiveIntensity: 0.08,
        metalness: 0.08,
        roughness: 0.16,
        transparent: true,
        opacity: 0.9,
      })
    );
    box.position.set(x, y, z);
    group.add(box);
    boxes.push(box);
  }
  group.visible = false;
  return { group, boxes };
}

function createPalletRobotActor() {
  const group = new THREE.Group();
  const orange = new THREE.MeshStandardMaterial({ color: 0xf97316, metalness: 0.22, roughness: 0.3 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x1f2937, metalness: 0.28, roughness: 0.32 });
  const steel = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.58, roughness: 0.2 });

  const pedestal = new THREE.Mesh(new THREE.CylinderGeometry(0.52, 0.58, 0.38, 22), dark.clone());
  pedestal.position.set(0, 0.2, 0);
  group.add(pedestal);
  const baseRing = new THREE.Mesh(new THREE.CylinderGeometry(0.46, 0.46, 0.18, 20), orange.clone());
  baseRing.position.set(0, 0.48, 0);
  group.add(baseRing);

  const turret = new THREE.Group();
  turret.position.set(0, 0.55, 0);
  group.add(turret);

  const shoulder = new THREE.Group();
  shoulder.position.set(0, 0.42, 0);
  turret.add(shoulder);

  const shoulderBody = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.46, 0.42), orange.clone());
  shoulderBody.position.set(0.26, 0, 0);
  shoulder.add(shoulderBody);

  const upperArm = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.28, 0.3), orange.clone());
  upperArm.position.set(0.92, 0, 0);
  shoulder.add(upperArm);

  const elbow = new THREE.Group();
  elbow.position.set(1.5, 0, 0);
  shoulder.add(elbow);
  const elbowJoint = new THREE.Mesh(new THREE.CylinderGeometry(0.19, 0.19, 0.34, 16), dark.clone());
  elbowJoint.rotation.x = Math.PI / 2;
  elbow.add(elbowJoint);

  const forearm = new THREE.Mesh(new THREE.BoxGeometry(0.96, 0.24, 0.26), orange.clone());
  forearm.position.set(0.58, 0, 0);
  elbow.add(forearm);

  const wrist = new THREE.Group();
  wrist.position.set(1.06, 0, 0);
  elbow.add(wrist);
  const wristHub = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.24, 14), dark.clone());
  wristHub.rotation.x = Math.PI / 2;
  wrist.add(wristHub);

  const wristBar = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.08, 0.14), steel.clone());
  wristBar.position.set(0.18, 0, 0);
  wrist.add(wristBar);

  const fingerL = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.04, 0.06), steel.clone());
  fingerL.position.set(0.4, -0.08, -0.14);
  wrist.add(fingerL);
  const fingerR = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.04, 0.06), steel.clone());
  fingerR.position.set(0.4, -0.08, 0.14);
  wrist.add(fingerR);

  return {
    group,
    turret,
    shoulder,
    elbow,
    wrist,
    fingerL,
    fingerR,
  };
}

function syncPalletVisual(actor) {
  const baseColor = hashColor(actor.lastProduct || actor.laneId || "-");
  for (let i = 0; i < actor.palletBoxes.length; i += 1) {
    const box = actor.palletBoxes[i];
    const visible = actor.palletGroup.visible && i < actor.palletLoad;
    box.visible = visible;
    if (!visible) {
      continue;
    }
    const layer = Math.floor(i / (PALLET_ROWS * PALLET_COLS));
    const colTint = (i % PALLET_COLS) * 0.05 + layer * 0.08;
    const color = baseColor.clone().lerp(new THREE.Color(0xffffff), 0.16 + colTint);
    box.material.color.copy(color);
    box.material.emissive.copy(color.clone().multiplyScalar(0.09));
  }
}

function syncCarriedPalletVisual(actor) {
  const baseColor = hashColor(actor.lastProduct || actor.laneId || "-");
  for (let i = 0; i < actor.carriedPalletBoxes.length; i += 1) {
    const box = actor.carriedPalletBoxes[i];
    const color = baseColor.clone().lerp(new THREE.Color(0xffffff), 0.14 + (i % 2) * 0.08);
    box.material.color.copy(color);
    box.material.emissive.copy(color.clone().multiplyScalar(0.1));
  }
}

function buildWorkerActors() {
  state.stationByLane.clear();
  for (let idx = 0; idx < state.filteredLanes.length; idx += 1) {
    const lane = state.filteredLanes[idx];
    const laneZ = state.laneZById.get(lane.lane_id) ?? 0;
    const side = idx % 2 === 0 ? 1 : -1;
    const laneExitX = TRACK_LENGTH / 2 + 2.2;
    const stationZ = laneZ + side * 2.35;
    const robotX = laneExitX + 0.7;
    const robotZ = laneZ;
    const palletX = laneExitX + 5.5;
    const palletZ = stationZ;
    const workerX = laneExitX + 3.05;
    const workerZ = stationZ + side * 0.9;
    const forkliftStandbyX = laneExitX + 11.6;
    const forkliftPickupX = palletX + 1.35;
    const forkliftCarryX = forkliftStandbyX + 8.4;
    const forkliftZ = stationZ;

    const group = new THREE.Group();

    const suit = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.18, roughness: 0.52 });
    const vest = new THREE.MeshStandardMaterial({ color: 0xf59e0b, metalness: 0.1, roughness: 0.38 });
    const skin = new THREE.MeshStandardMaterial({ color: 0xf7d3b4, metalness: 0.02, roughness: 0.74 });
    const helmetMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, metalness: 0.22, roughness: 0.24 });
    const visorMat = new THREE.MeshStandardMaterial({
      color: 0x93c5fd,
      emissive: new THREE.Color(0x1d4ed8),
      emissiveIntensity: 0.12,
      metalness: 0.1,
      roughness: 0.2,
      transparent: true,
      opacity: 0.62,
    });
    const bootsMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.12, roughness: 0.72 });

    const torso = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.72, 0.26), suit.clone());
    torso.position.set(0, 2.95, 0);
    group.add(torso);

    const vestCover = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.65, 0.28), vest.clone());
    vestCover.position.set(0, 2.95, 0.02);
    group.add(vestCover);
    const vestStripe = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.62, 0.3), new THREE.MeshStandardMaterial({
      color: 0xfef08a,
      metalness: 0.08,
      roughness: 0.35,
    }));
    vestStripe.position.set(0, 2.95, 0.05);
    group.add(vestStripe);

    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.09, 10), skin.clone());
    neck.position.set(0, 3.36, 0);
    group.add(neck);

    const head = new THREE.Mesh(new THREE.SphereGeometry(0.19, 16, 12), skin);
    head.position.set(0, 3.58, 0);
    group.add(head);

    const helmet = new THREE.Mesh(new THREE.SphereGeometry(0.21, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.58), helmetMat);
    helmet.position.set(0, 3.72, 0);
    group.add(helmet);
    const visor = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.11, 0.04), visorMat);
    visor.position.set(0, 3.58, 0.18);
    group.add(visor);

    const hips = new THREE.Mesh(new THREE.BoxGeometry(0.35, 0.22, 0.24), suit.clone());
    hips.position.set(0, 2.56, 0);
    group.add(hips);

    const legL = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.09, 0.62, 10), suit.clone());
    legL.position.set(-0.11, 2.2, 0);
    group.add(legL);
    const legR = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.09, 0.62, 10), suit.clone());
    legR.position.set(0.11, 2.2, 0);
    group.add(legR);

    const bootL = new THREE.Mesh(new THREE.BoxGeometry(0.17, 0.1, 0.24), bootsMat.clone());
    bootL.position.set(-0.11, 1.84, 0.03);
    group.add(bootL);
    const bootR = new THREE.Mesh(new THREE.BoxGeometry(0.17, 0.1, 0.24), bootsMat.clone());
    bootR.position.set(0.11, 1.84, 0.03);
    group.add(bootR);

    const armL = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.065, 0.58, 10), suit.clone());
    armL.position.set(-0.3, 2.92, 0);
    group.add(armL);
    const armR = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.065, 0.58, 10), suit.clone());
    armR.position.set(0.3, 2.92, 0);
    group.add(armR);

    const handL = new THREE.Mesh(new THREE.SphereGeometry(0.06, 10, 8), skin.clone());
    handL.position.set(-0.3, 2.58, 0.01);
    group.add(handL);
    const handR = new THREE.Mesh(new THREE.SphereGeometry(0.06, 10, 8), skin.clone());
    handR.position.set(0.3, 2.58, 0.01);
    group.add(handR);

    group.position.set(workerX, 0, workerZ);
    group.rotation.y = side > 0 ? -Math.PI / 2 : Math.PI / 2;
    scene.add(group);

    const forklift = createForkliftActor();
    forklift.group.position.set(forkliftStandbyX, 0, forkliftZ);
    forklift.group.rotation.y = Math.PI;
    scene.add(forklift.group);

    const carriedPallet = createCarriedPalletActor();
    carriedPallet.group.position.set(0.42, -0.28, 0);
    forklift.carriage.add(carriedPallet.group);

    const robot = createPalletRobotActor();
    robot.group.position.set(robotX, 0, robotZ);
    robot.group.rotation.y = Math.PI;
    scene.add(robot.group);

    const pallet = createPalletStackActor();
    pallet.group.position.set(palletX, 0, palletZ);
    scene.add(pallet.group);

    const actor = {
      group,
      laneZ,
      laneId: lane.lane_id,
      torso,
      head,
      legL,
      legR,
      armL,
      armR,
      workerBase: new THREE.Vector3(workerX, 0, workerZ),
      workerBaseYaw: group.rotation.y,
      forkliftGroup: forklift.group,
      forkliftWheels: forklift.wheels,
      forkliftBeacon: forklift.beacon,
      forkliftCarriage: forklift.carriage,
      forkliftBase: new THREE.Vector3(forkliftStandbyX, 0, forkliftZ),
      forkliftBaseYaw: forklift.group.rotation.y,
      forkliftStandbyX,
      forkliftPickupX,
      forkliftCarryX,
      forkliftMode: "idle",
      forkliftProgress: 0,
      carriedPalletGroup: carriedPallet.group,
      carriedPalletBoxes: carriedPallet.boxes,
      robotGroup: robot.group,
      robotTurret: robot.turret,
      robotShoulder: robot.shoulder,
      robotElbow: robot.elbow,
      robotWrist: robot.wrist,
      robotFingerL: robot.fingerL,
      robotFingerR: robot.fingerR,
      robotBaseYaw: robot.group.rotation.y,
      robotShoulderLocalY: 0.97,
      robotTarget: new THREE.Vector3(TRACK_LENGTH / 2 - 0.35, 1.96, laneZ),
      robotCycle: (idx % 19) / 19,
      queueLoad: 0,
      palletLoad: 0,
      palletCapacity: PALLET_CAPACITY,
      palletGroup: pallet.group,
      palletBoxes: pallet.boxes,
      lastProduct: "-",
      phaseOffset: (idx % 29) / 29,
    };
    state.walkerActors.push(actor);
    state.stationByLane.set(lane.lane_id, actor);
    syncPalletVisual(actor);
  }
}

function updateWorkerActors(deltaSec) {
  if (!state.walkerActors.length) {
    return;
  }
  state.workerElapsedSec += deltaSec;
  const clamp01 = (v) => Math.max(0, Math.min(1, v));
  const lerp = THREE.MathUtils.lerp;

  for (const actor of state.walkerActors) {
    const phase = actor.phaseOffset * Math.PI * 2;
    const workerIdleT = state.workerElapsedSec * WORKER_IDLE_SWAY_PER_SEC + phase;
    const workerPatrolT = state.workerElapsedSec * WORKER_PATROL_RATE + phase * 0.82;
    const forkliftT = state.workerElapsedSec * FORKLIFT_IDLE_SWAY_PER_SEC + phase;
    const workerPatrolOffset = Math.sin(workerPatrolT) * WORKER_PATROL_AMPLITUDE;
    const workerPatrolVel = Math.cos(workerPatrolT) * WORKER_PATROL_AMPLITUDE * WORKER_PATROL_RATE;

    actor.group.position.set(
      actor.workerBase.x + workerPatrolOffset,
      actor.workerBase.y + Math.abs(Math.sin(workerIdleT * 1.6)) * 0.018,
      actor.workerBase.z
    );
    const patrolYaw = workerPatrolVel >= 0 ? -Math.PI / 2 : Math.PI / 2;
    actor.group.rotation.y = patrolYaw + Math.sin(workerIdleT * 0.55) * 0.035;

    const gaitStrength = Math.min(0.32, 0.08 + Math.abs(workerPatrolVel) * 0.32);
    const gait = Math.sin(workerPatrolT * 2.6) * gaitStrength;
    actor.armL.rotation.x = -0.18 + gait;
    actor.armR.rotation.x = -0.18 - gait * 0.9;
    actor.legL.rotation.x = gait * 0.75;
    actor.legR.rotation.x = -gait * 0.75;
    actor.torso.rotation.z = Math.sin(workerIdleT * 0.72) * 0.045;
    actor.head.rotation.y = Math.sin(workerIdleT * 0.58) * 0.22;

    const laneState = state.laneStateById.get(actor.laneId) || { open: true };
    const robotActive = laneState.open
      && actor.forkliftMode === "idle"
      && actor.queueLoad > 0
      && actor.palletLoad < actor.palletCapacity;
    const prevRobotCycle = actor.robotCycle;
    const robotRate = robotActive ? ROBOT_WORK_CYCLES_PER_SEC : ROBOT_IDLE_CYCLES_PER_SEC;
    actor.robotCycle = (actor.robotCycle + deltaSec * robotRate) % 1;
    if (robotActive && actor.robotCycle < prevRobotCycle) {
      actor.queueLoad = Math.max(0, actor.queueLoad - 1);
      actor.palletLoad = Math.min(actor.palletCapacity, actor.palletLoad + 1);
    }

    const robotPhase = actor.robotCycle * Math.PI * 2;
    const workGain = robotActive ? 1 : 0.35;
    const l1 = 1.5;
    const l2 = 1.06;
    const target = actor.robotTarget;
    const targetX = target.x;
    const targetY = target.y + Math.sin(robotPhase * 2.2) * 0.06 * workGain;
    const targetZ = target.z;
    const dx = targetX - actor.robotGroup.position.x;
    const dz = targetZ - actor.robotGroup.position.z;
    const planar = Math.max(0.05, Math.sqrt(dx * dx + dz * dz));
    const turretWorldYaw = Math.atan2(dz, dx);
    actor.robotTurret.rotation.y = turretWorldYaw - actor.robotBaseYaw + Math.sin(robotPhase * 0.45) * 0.03 * workGain;

    const shoulderWorldY = actor.robotGroup.position.y + actor.robotShoulderLocalY;
    const dy = targetY - shoulderWorldY;
    const reachRaw = Math.sqrt(planar * planar + dy * dy);
    const minReach = Math.abs(l1 - l2) + 0.05;
    const maxReach = l1 + l2 - 0.04;
    const reach = Math.max(minReach, Math.min(maxReach, reachRaw));
    const cosElbow = Math.max(-1, Math.min(1, (reach * reach - l1 * l1 - l2 * l2) / (2 * l1 * l2)));
    const elbow = Math.acos(cosElbow);
    const shoulder = Math.atan2(dy, planar) - Math.atan2(l2 * Math.sin(elbow), l1 + l2 * Math.cos(elbow));

    actor.robotShoulder.rotation.z = shoulder + Math.sin(robotPhase * 1.8) * 0.05 * workGain;
    actor.robotElbow.rotation.z = elbow - Math.sin(robotPhase * 1.4) * 0.04 * workGain;
    actor.robotWrist.rotation.z = -actor.robotShoulder.rotation.z - actor.robotElbow.rotation.z - 0.22;
    const gripperGap = robotActive
      ? 0.03 + (0.5 + 0.5 * Math.sin(robotPhase * 2)) * 0.05
      : 0.065;
    actor.robotFingerL.position.z = -0.14 - gripperGap;
    actor.robotFingerR.position.z = 0.14 + gripperGap;

    if (actor.forkliftMode === "idle" && actor.palletLoad >= actor.palletCapacity) {
      actor.forkliftMode = "pickup";
      actor.forkliftProgress = 0;
    }

    let targetForkX = actor.forkliftStandbyX + Math.sin(forkliftT * FORKLIFT_PATROL_RATE) * FORKLIFT_PATROL_AMPLITUDE;
    let wheelSpeed = 0.24;
    let targetYaw = actor.forkliftBaseYaw;
    if (actor.forkliftMode === "pickup") {
      actor.forkliftProgress += deltaSec * 0.72;
      const t = clamp01(actor.forkliftProgress);
      targetForkX = lerp(actor.forkliftStandbyX, actor.forkliftPickupX, t);
      wheelSpeed = 0.7;
      targetYaw = Math.PI;
      if (t >= 1) {
        actor.forkliftMode = "carry";
        actor.forkliftProgress = 0;
        actor.palletGroup.visible = false;
        actor.carriedPalletGroup.visible = true;
        syncCarriedPalletVisual(actor);
      }
    } else if (actor.forkliftMode === "carry") {
      actor.forkliftProgress += deltaSec * 1.05;
      const t = clamp01(actor.forkliftProgress);
      targetForkX = lerp(actor.forkliftPickupX, actor.forkliftCarryX, t);
      wheelSpeed = 1.05;
      targetYaw = 0;
      if (t >= 1) {
        actor.forkliftMode = "return";
        actor.forkliftProgress = 0;
        actor.carriedPalletGroup.visible = false;
        actor.palletLoad = 0;
      }
    } else if (actor.forkliftMode === "return") {
      actor.forkliftProgress += deltaSec * 0.92;
      const t = clamp01(actor.forkliftProgress);
      targetForkX = lerp(actor.forkliftCarryX, actor.forkliftStandbyX, t);
      wheelSpeed = 0.9;
      targetYaw = Math.PI;
      if (t >= 1) {
        actor.forkliftMode = "idle";
        actor.forkliftProgress = 0;
        actor.palletGroup.visible = true;
      }
    } else {
      actor.carriedPalletGroup.visible = false;
      actor.palletGroup.visible = true;
    }

    if (actor.forkliftGroup) {
      actor.forkliftGroup.position.set(
        targetForkX,
        actor.forkliftBase.y + Math.abs(Math.sin(forkliftT * 2.1)) * 0.009,
        actor.forkliftBase.z
      );
      actor.forkliftGroup.rotation.y = targetYaw + Math.sin(forkliftT * 0.36) * 0.02;
    }
    if (actor.forkliftCarriage) {
      actor.forkliftCarriage.position.y = actor.forkliftCarriage.userData.baseY + Math.sin(forkliftT * 0.85) * 0.04;
    }
    if (actor.forkliftBeacon?.material) {
      const pulse = Math.max(0, Math.sin(forkliftT * 3.9));
      actor.forkliftBeacon.material.emissiveIntensity = 0.7 + pulse * 1.1;
      actor.forkliftBeacon.material.opacity = 0.5 + pulse * 0.45;
    }
    for (const wheel of actor.forkliftWheels || []) {
      wheel.rotation.x += deltaSec * wheelSpeed;
    }
    syncPalletVisual(actor);
  }
}

function createDronePilotActor() {
  const group = new THREE.Group();
  const suitMat = new THREE.MeshStandardMaterial({ color: 0x1f2937, metalness: 0.12, roughness: 0.56 });
  const vestMat = new THREE.MeshStandardMaterial({ color: 0x06b6d4, metalness: 0.08, roughness: 0.42 });
  const skinMat = new THREE.MeshStandardMaterial({ color: 0xf7d3b4, metalness: 0.02, roughness: 0.74 });
  const gloveMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.24, roughness: 0.52 });
  const remoteMat = new THREE.MeshStandardMaterial({
    color: 0x111827,
    emissive: new THREE.Color(0x0ea5e9),
    emissiveIntensity: 0.2,
    metalness: 0.3,
    roughness: 0.34,
  });

  const torso = new THREE.Mesh(new THREE.BoxGeometry(0.58, 0.9, 0.34), suitMat.clone());
  torso.position.set(0, 2.96, 0);
  group.add(torso);

  const vest = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.74, 0.36), vestMat);
  vest.position.set(0, 2.97, 0.03);
  group.add(vest);

  const hips = new THREE.Mesh(new THREE.BoxGeometry(0.4, 0.24, 0.28), suitMat.clone());
  hips.position.set(0, 2.42, 0);
  group.add(hips);

  const legL = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.7, 10), suitMat.clone());
  legL.position.set(-0.13, 2.02, 0);
  group.add(legL);
  const legR = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.7, 10), suitMat.clone());
  legR.position.set(0.13, 2.02, 0);
  group.add(legR);

  const head = new THREE.Mesh(new THREE.SphereGeometry(0.2, 16, 12), skinMat);
  head.position.set(0, 3.52, 0);
  group.add(head);
  const helmet = new THREE.Mesh(new THREE.SphereGeometry(0.22, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.58), gloveMat.clone());
  helmet.position.set(0, 3.67, 0);
  group.add(helmet);

  const leftArmPivot = new THREE.Group();
  leftArmPivot.position.set(-0.33, 3.2, 0.02);
  const leftArm = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.58, 10), suitMat.clone());
  leftArm.position.set(0, -0.3, 0);
  leftArm.rotation.z = 0.16;
  leftArmPivot.add(leftArm);
  group.add(leftArmPivot);

  const rightArmPivot = new THREE.Group();
  rightArmPivot.position.set(0.33, 3.2, 0.02);
  const rightArm = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.58, 10), suitMat.clone());
  rightArm.position.set(0, -0.3, 0);
  rightArm.rotation.z = -0.2;
  rightArmPivot.add(rightArm);
  group.add(rightArmPivot);

  const handL = new THREE.Mesh(new THREE.SphereGeometry(0.065, 10, 8), skinMat.clone());
  handL.position.set(-0.4, 2.88, 0.02);
  group.add(handL);
  const handR = new THREE.Mesh(new THREE.SphereGeometry(0.065, 10, 8), skinMat.clone());
  handR.position.set(0.4, 2.88, 0.02);
  group.add(handR);

  const remote = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.12, 0.2), remoteMat);
  remote.position.set(0.12, 2.86, 0.2);
  remote.rotation.x = -0.26;
  group.add(remote);

  return {
    group,
    leftArmPivot,
    rightArmPivot,
    remote,
  };
}

function createDroneActor() {
  const group = new THREE.Group();
  const shellMat = new THREE.MeshStandardMaterial({
    color: 0x0f172a,
    emissive: new THREE.Color(0x0ea5e9),
    emissiveIntensity: 0.2,
    metalness: 0.42,
    roughness: 0.28,
  });
  const trimMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.48, roughness: 0.24 });
  const bladeMat = new THREE.MeshStandardMaterial({ color: 0x111827, metalness: 0.22, roughness: 0.54 });

  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.58, 0.3, 22), shellMat.clone());
  body.position.y = 0.04;
  group.add(body);
  const cap = new THREE.Mesh(new THREE.SphereGeometry(0.34, 16, 12), shellMat.clone());
  cap.position.y = 0.23;
  group.add(cap);

  const armX = new THREE.Mesh(new THREE.BoxGeometry(2.18, 0.08, 0.2), trimMat.clone());
  armX.position.y = 0.14;
  group.add(armX);
  const armZ = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.08, 2.18), trimMat.clone());
  armZ.position.y = 0.14;
  group.add(armZ);

  const cameraPod = new THREE.Mesh(new THREE.SphereGeometry(0.13, 12, 10), trimMat.clone());
  cameraPod.position.set(0, -0.08, 0.36);
  group.add(cameraPod);

  const beacon = new THREE.Mesh(
    new THREE.SphereGeometry(0.08, 12, 10),
    new THREE.MeshStandardMaterial({
      color: 0x22d3ee,
      emissive: new THREE.Color(0x06b6d4),
      emissiveIntensity: 0.8,
      transparent: true,
      opacity: 0.88,
      metalness: 0.08,
      roughness: 0.3,
    })
  );
  beacon.position.set(0, 0.36, 0);
  group.add(beacon);

  const rotors = [];
  for (const [x, z] of [
    [-0.98, -0.98],
    [0.98, -0.98],
    [-0.98, 0.98],
    [0.98, 0.98],
  ]) {
    const rotor = new THREE.Group();
    rotor.position.set(x, 0.2, z);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.1, 12), trimMat.clone());
    hub.position.y = 0.04;
    rotor.add(hub);
    const bladeA = new THREE.Mesh(new THREE.BoxGeometry(0.82, 0.02, 0.08), bladeMat.clone());
    bladeA.position.y = 0.08;
    rotor.add(bladeA);
    const bladeB = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.02, 0.82), bladeMat.clone());
    bladeB.position.y = 0.08;
    rotor.add(bladeB);
    group.add(rotor);
    rotors.push(rotor);
  }

  return {
    group,
    rotors,
    beacon,
  };
}

function buildDroneFlightCurve(startPoint) {
  const points = [startPoint.clone()];
  const sortedFactories = [...state.factoryMeshes.values()].sort((a, b) => a.body.position.z - b.body.position.z);
  const sortedFurnaces = [...state.furnaceMeshes.values()].sort((a, b) => a.body.position.z - b.body.position.z);
  const sortedStations = [...state.walkerActors].sort((a, b) => a.forkliftBase.z - b.forkliftBase.z);
  const sortedLanes = [...state.laneMeshes.values()].sort((a, b) => a.laneZ - b.laneZ);

  if (sortedFactories.length) {
    const first = sortedFactories[0];
    const last = sortedFactories[sortedFactories.length - 1];
    points.push(new THREE.Vector3(FACTORY_X + 7.4, DRONE_CRUISE_ALTITUDE + 0.9, first.body.position.z));
    if (last !== first) {
      points.push(new THREE.Vector3(FACTORY_X + 6.7, DRONE_CRUISE_ALTITUDE + 1.2, last.body.position.z));
    }
  }

  if (sortedFurnaces.length) {
    const mid = sortedFurnaces[Math.floor(sortedFurnaces.length / 2)];
    const first = sortedFurnaces[0];
    const last = sortedFurnaces[sortedFurnaces.length - 1];
    points.push(new THREE.Vector3(FURNACE_X + 7.8, DRONE_CRUISE_ALTITUDE + 0.6, first.body.position.z));
    points.push(new THREE.Vector3(FURNACE_X + 6.6, DRONE_CRUISE_ALTITUDE + 1.6, mid.body.position.z));
    if (last !== first) {
      points.push(new THREE.Vector3(FURNACE_X + 8.0, DRONE_CRUISE_ALTITUDE + 0.85, last.body.position.z));
    }
  }

  const stationSample = sortedStations.slice(0, Math.min(3, sortedStations.length));
  for (const actor of stationSample) {
    points.push(new THREE.Vector3(actor.forkliftStandbyX - 1.4, DRONE_CRUISE_ALTITUDE + 1.8, actor.forkliftBase.z));
  }

  if (sortedLanes.length) {
    const minZ = sortedLanes[0].laneZ;
    const maxZ = sortedLanes[sortedLanes.length - 1].laneZ;
    points.push(new THREE.Vector3(-16, DRONE_CRUISE_ALTITUDE + 2.2, minZ));
    points.push(new THREE.Vector3(30, DRONE_CRUISE_ALTITUDE + 2.9, maxZ));
  }

  const dedupedPoints = [];
  for (const point of points) {
    if (!dedupedPoints.length) {
      dedupedPoints.push(point);
      continue;
    }
    const prev = dedupedPoints[dedupedPoints.length - 1];
    if (prev.distanceToSquared(point) > 6) {
      dedupedPoints.push(point);
    }
  }

  if (dedupedPoints.length < 4) {
    const bounds = getSimulationBounds();
    const center = bounds ? bounds.getCenter(new THREE.Vector3()) : new THREE.Vector3(0, 0, 0);
    const spanZ = bounds ? Math.max(18, bounds.max.z - bounds.min.z) : 28;
    dedupedPoints.push(
      new THREE.Vector3(center.x - 16, DRONE_CRUISE_ALTITUDE + 1.0, center.z - spanZ * 0.45),
      new THREE.Vector3(center.x + 6, DRONE_CRUISE_ALTITUDE + 1.7, center.z),
      new THREE.Vector3(center.x + 20, DRONE_CRUISE_ALTITUDE + 1.1, center.z + spanZ * 0.45)
    );
  }

  return new THREE.CatmullRomCurve3(dedupedPoints, true, "centripetal", 0.18);
}

function startDroneCinematic() {
  if (!scene || !camera || !controls) {
    return;
  }
  if (state.droneCinematic?.active) {
    return;
  }

  const bounds = getSimulationBounds();
  if (!bounds) {
    return;
  }
  const center = bounds.getCenter(new THREE.Vector3());
  const anchorWorker = state.walkerActors[Math.floor(state.walkerActors.length / 2)] || null;
  const sortedStations = [...state.walkerActors].sort((a, b) => a.forkliftBase.z - b.forkliftBase.z);
  const focusStation = sortedStations.length
    ? sortedStations[Math.floor(sortedStations.length * 0.6)]
    : anchorWorker;
  const operatorX = anchorWorker ? anchorWorker.workerBase.x + 1.2 : center.x + 20;
  const operatorZ = anchorWorker ? anchorWorker.workerBase.z : center.z;

  const pilot = createDronePilotActor();
  pilot.group.position.set(operatorX, 0, operatorZ);
  pilot.group.rotation.y = -Math.PI / 2;
  scene.add(pilot.group);

  const drone = createDroneActor();
  const launchStart = new THREE.Vector3(operatorX + 0.72, 3.2, operatorZ);
  const launchEnd = new THREE.Vector3(operatorX + 2.1, DRONE_CRUISE_ALTITUDE - 0.45, operatorZ);
  drone.group.position.copy(launchStart);
  scene.add(drone.group);

  const curve = buildDroneFlightCurve(launchEnd);
  const introCamTarget = new THREE.Vector3(operatorX, 3.0, operatorZ);
  const introCamPos = introCamTarget.clone().add(new THREE.Vector3(9.2, 5.6, 6.6));

  controls.enabled = false;
  state.droneCinematic = {
    active: true,
    elapsedSec: 0,
    pilot,
    drone,
    curve,
    launchStart,
    launchEnd,
    introSec: DRONE_INTRO_SEC,
    flightSec: DRONE_FLIGHT_SEC,
    cameraStartPos: camera.position.clone(),
    cameraStartTarget: controls.target.clone(),
    introCamPos,
    introCamTarget,
    focusStation,
    loopCenter: center.clone(),
    topLookPoint: new THREE.Vector3(center.x + 1.8, DRONE_TOP_ALTITUDE, center.z),
    topLookTarget: new THREE.Vector3(center.x, 1.35, center.z),
    loopOffset: Math.random(),
  };

  updateDroneButtonLabel();
}

function stopDroneCinematic(restoreCamera = true) {
  const cinematic = state.droneCinematic;
  if (!cinematic) {
    updateDroneButtonLabel();
    return;
  }

  if (cinematic.pilot?.group) {
    clearObjectFromScene(cinematic.pilot.group);
  }
  if (cinematic.drone?.group) {
    clearObjectFromScene(cinematic.drone.group);
  }

  if (controls) {
    controls.enabled = true;
  }
  if (restoreCamera && camera && controls) {
    camera.position.copy(cinematic.cameraStartPos);
    controls.target.copy(cinematic.cameraStartTarget);
  }
  controls?.update();

  state.droneCinematic = null;
  updateDroneButtonLabel();
}

function updateDroneCinematic(deltaSec) {
  const cinematic = state.droneCinematic;
  if (!cinematic?.active || !camera || !controls) {
    return;
  }

  cinematic.elapsedSec += deltaSec;

  const pilotSway = Math.sin(cinematic.elapsedSec * 4.4);
  if (cinematic.pilot?.leftArmPivot) {
    cinematic.pilot.leftArmPivot.rotation.z = 0.1 + pilotSway * 0.08;
    cinematic.pilot.leftArmPivot.rotation.x = -0.15 + Math.sin(cinematic.elapsedSec * 2.2) * 0.05;
  }
  if (cinematic.pilot?.rightArmPivot) {
    cinematic.pilot.rightArmPivot.rotation.z = -0.42 + pilotSway * 0.12;
    cinematic.pilot.rightArmPivot.rotation.x = -0.52 + Math.sin(cinematic.elapsedSec * 3.1) * 0.1;
  }
  if (cinematic.pilot?.remote) {
    cinematic.pilot.remote.rotation.z = Math.sin(cinematic.elapsedSec * 2.8) * 0.06;
  }

  for (const rotor of cinematic.drone?.rotors || []) {
    rotor.rotation.y += deltaSec * 22;
  }
  if (cinematic.drone?.beacon?.material) {
    const pulse = 0.65 + Math.max(0, Math.sin(cinematic.elapsedSec * 6.5)) * 0.9;
    cinematic.drone.beacon.material.emissiveIntensity = pulse;
    cinematic.drone.beacon.material.opacity = 0.54 + pulse * 0.25;
  }

  const introEnd = cinematic.introSec;

  if (cinematic.elapsedSec <= introEnd) {
    cinematic.drone.group.visible = false;
    const introT = smoothStep01(cinematic.elapsedSec / introEnd);
    const hoverPoint = cinematic.launchEnd.clone();
    hoverPoint.y += Math.sin(cinematic.elapsedSec * 5.2) * 0.08;
    cinematic.drone.group.position.lerpVectors(cinematic.launchStart, hoverPoint, introT);
    cinematic.drone.group.rotation.y = -Math.PI / 2 + introT * 0.22;
    camera.position.lerpVectors(cinematic.cameraStartPos, cinematic.introCamPos, introT);
    controls.target.lerpVectors(cinematic.cameraStartTarget, cinematic.introCamTarget, introT);
    return;
  }

  const routePointAt = (rawT) => {
    const t = ((rawT % 1) + 1) % 1;
    return cinematic.curve.getPointAt(t);
  };
  const forwardTarget = (from, aheadPoint, distance = 11, dipY = 1) => {
    const dir = aheadPoint.clone().sub(from);
    if (dir.lengthSq() <= 0.000001) {
      return from.clone().add(new THREE.Vector3(distance * 0.6, -dipY, 0));
    }
    dir.normalize();
    const target = from.clone().add(dir.multiplyScalar(distance));
    target.y -= dipY;
    return target;
  };

  const loopProgressRaw = (cinematic.elapsedSec - introEnd) / cinematic.flightSec;
  const cycleT = loopProgressRaw - Math.floor(loopProgressRaw);
  const routeOffset = Number.isFinite(cinematic.loopOffset) ? cinematic.loopOffset : 0;
  const cruiseEndT = routeOffset + 0.78;
  const routeEndPoint = routePointAt(cruiseEndT);
  const routeEndAhead = routePointAt(cruiseEndT + 0.012);

  const station = cinematic.focusStation || null;
  const forkBase = station?.forkliftBase
    ? station.forkliftBase.clone()
    : new THREE.Vector3(cinematic.loopCenter.x + 18, 0, cinematic.loopCenter.z);
  const forkliftRearPoint = new THREE.Vector3(forkBase.x + 7.2, 6.6, forkBase.z);
  const forkliftLookPoint = new THREE.Vector3(forkBase.x + 0.1, 2.25, forkBase.z);

  const topPoint = cinematic.topLookPoint.clone();
  topPoint.x += Math.sin(cinematic.elapsedSec * 0.22) * 1.35;
  topPoint.z += Math.cos(cinematic.elapsedSec * 0.18) * 1.15;
  const topLookTarget = cinematic.topLookTarget.clone();

  let dronePos = routePointAt(routeOffset);
  let lookTarget = forwardTarget(dronePos, routePointAt(routeOffset + 0.012), 11.4, 1.0);
  let camBlend = 0.11;
  let targetBlend = 0.15;

  if (cycleT < 0.52) {
    const local = smoothStep01(cycleT / 0.52);
    const cruiseT = routeOffset + local * 0.78;
    const cruisePoint = routePointAt(cruiseT);
    const cruiseAhead = routePointAt(cruiseT + 0.012);
    dronePos = cruisePoint.clone();
    dronePos.y += Math.sin(cinematic.elapsedSec * 2.8) * 0.1;
    lookTarget = forwardTarget(cruisePoint, cruiseAhead, 11.8, 1.05);
    camBlend = 0.095;
    targetBlend = 0.13;
  } else if (cycleT < 0.68) {
    const local = smoothStep01((cycleT - 0.52) / 0.16);
    const exitPoint = routeEndPoint.clone();
    exitPoint.y += Math.sin(cinematic.elapsedSec * 2.2) * 0.08;
    dronePos = new THREE.Vector3().lerpVectors(exitPoint, topPoint, local);
    const routeLookStart = forwardTarget(routeEndPoint, routeEndAhead, 9.6, 0.85);
    lookTarget = new THREE.Vector3().lerpVectors(routeLookStart, topLookTarget, local);
    camBlend = 0.082;
    targetBlend = 0.11;
  } else if (cycleT < 0.86) {
    const local = smoothStep01((cycleT - 0.68) / 0.18);
    dronePos = new THREE.Vector3().lerpVectors(topPoint, forkliftRearPoint, local);
    dronePos.x += Math.sin(cinematic.elapsedSec * 0.85) * 0.26;
    dronePos.y += Math.sin(cinematic.elapsedSec * 1.35) * 0.06;
    lookTarget = new THREE.Vector3().lerpVectors(topLookTarget, forkliftLookPoint, local);
    camBlend = 0.07;
    targetBlend = 0.095;
  } else if (cycleT < 0.95) {
    dronePos = forkliftRearPoint.clone();
    dronePos.x += Math.sin(cinematic.elapsedSec * 0.42) * 0.42;
    dronePos.z += Math.cos(cinematic.elapsedSec * 0.46) * 0.55;
    dronePos.y += Math.sin(cinematic.elapsedSec * 1.1) * 0.035;
    lookTarget = forkliftLookPoint.clone();
    lookTarget.x += Math.sin(cinematic.elapsedSec * 0.7) * 0.2;
    lookTarget.z += Math.cos(cinematic.elapsedSec * 0.76) * 0.24;
    camBlend = 0.05;
    targetBlend = 0.07;
  } else {
    const local = smoothStep01((cycleT - 0.95) / 0.05);
    const rejoinT = routeOffset + local * 0.06;
    const rejoinPoint = routePointAt(rejoinT);
    const rejoinAhead = routePointAt(rejoinT + 0.012);
    dronePos = new THREE.Vector3().lerpVectors(forkliftRearPoint, rejoinPoint, local);
    const rejoinTarget = forwardTarget(rejoinPoint, rejoinAhead, 10.9, 0.95);
    lookTarget = new THREE.Vector3().lerpVectors(forkliftLookPoint, rejoinTarget, local);
    camBlend = 0.085;
    targetBlend = 0.12;
  }

  cinematic.drone.group.position.copy(dronePos);
  cinematic.drone.group.visible = false;

  const lookDir = lookTarget.clone().sub(dronePos);
  if (lookDir.lengthSq() > 0.000001) {
    lookDir.normalize();
    cinematic.drone.group.rotation.y = Math.atan2(lookDir.x, lookDir.z);
  }

  const eye = dronePos.clone().add(new THREE.Vector3(0, 0.58, 0));
  camera.position.lerp(eye, camBlend);
  controls.target.lerp(lookTarget, targetBlend);
}

function addEnvironment() {
  scene.background = new THREE.Color(0xffffff);
  scene.fog = new THREE.Fog(0xf1f5f9, 190, 420);

  const ambient = new THREE.AmbientLight(0xffffff, 0.5);
  scene.add(ambient);

  const hemi = new THREE.HemisphereLight(0xf8fafc, 0xcbd5e1, 0.5);
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(0xffffff, 0.72);
  keyLight.position.set(42, 48, 25);
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0xe2e8f0, 0.36);
  rimLight.position.set(-35, 22, -28);
  scene.add(rimLight);

  const grid = new THREE.GridHelper(300, 30, 0x94a3b8, 0xcbd5e1);
  grid.position.set(0, 0, 0);
  scene.add(grid);

  const axis = new THREE.AxesHelper(18);
  axis.position.set(-120, 0.01, -80);
  scene.add(axis);
}

function createPipeMesh(startVec, endVec, radius, material) {
  const direction = new THREE.Vector3().subVectors(endVec, startVec);
  const length = direction.length();
  const center = new THREE.Vector3().addVectors(startVec, endVec).multiplyScalar(0.5);
  const geometry = new THREE.CylinderGeometry(radius, radius, Math.max(length, 0.001), 10);
  const mesh = new THREE.Mesh(geometry, material);
  mesh.position.copy(center);
  const up = new THREE.Vector3(0, 1, 0);
  mesh.quaternion.setFromUnitVectors(up, direction.clone().normalize());
  return mesh;
}

function createBottleGeometry(height = 1.04, bodyRadius = 0.32, neckRadius = 0.12, radialSegments = 12) {
  const h = Math.max(0.3, height);
  const half = h / 2;
  const points = [
    new THREE.Vector2(0.018, -half),
    new THREE.Vector2(bodyRadius * 0.92, -half + h * 0.03),
    new THREE.Vector2(bodyRadius, -half + h * 0.12),
    new THREE.Vector2(bodyRadius, half - h * 0.38),
    new THREE.Vector2(bodyRadius * 0.84, half - h * 0.26),
    new THREE.Vector2(neckRadius * 1.22, half - h * 0.14),
    new THREE.Vector2(neckRadius, half - h * 0.05),
    new THREE.Vector2(neckRadius * 0.72, half),
    new THREE.Vector2(0.018, half + 0.01),
  ];
  const geometry = new THREE.LatheGeometry(points, radialSegments);
  geometry.computeVertexNormals();
  return geometry;
}

function createFurnaceSmokeParticles(hostGroup, origin, count = FURNACE_SMOKE_PARTICLE_COUNT) {
  const particles = [];
  const puffGeometry = new THREE.SphereGeometry(0.32, 9, 8);
  const baseMaterial = new THREE.MeshStandardMaterial({
    color: 0x94a3b8,
    emissive: new THREE.Color(0x1f2937),
    emissiveIntensity: 0.08,
    metalness: 0,
    roughness: 1,
    transparent: true,
    opacity: 0,
    depthWrite: false,
  });
  for (let i = 0; i < count; i += 1) {
    const puff = new THREE.Mesh(puffGeometry, baseMaterial.clone());
    puff.position.copy(origin);
    puff.scale.setScalar(0.001);
    hostGroup.add(puff);
    particles.push({
      mesh: puff,
      phase: Math.random() * Math.PI * 2,
      spin: 0.7 + Math.random() * 1.3,
      driftX: (Math.random() - 0.5) * 0.95,
      driftZ: (Math.random() - 0.5) * 0.95,
      baseScale: 0.44 + Math.random() * 0.34,
    });
  }
  return particles;
}

function buildLaneMeshes() {
  const furnaceClusters = new Map();
  const factoryClusters = new Map();

  state.filteredLanes.forEach((lane, idx) => {
    const laneZ = state.laneZById.get(lane.lane_id) ?? 0;
    state.laneIndexById.set(lane.lane_id, idx);
    const furnaceKey = `${lane.fabrika}/${lane.firin}`;
    if (!furnaceClusters.has(furnaceKey)) {
      furnaceClusters.set(furnaceKey, {
        fabrika: lane.fabrika,
        firin: lane.firin,
        zValues: [],
      });
    }
    furnaceClusters.get(furnaceKey).zValues.push(laneZ);
    if (!factoryClusters.has(lane.fabrika)) {
      factoryClusters.set(lane.fabrika, {
        fabrika: lane.fabrika,
        zValues: [],
      });
    }
    factoryClusters.get(lane.fabrika).zValues.push(laneZ);

    const group = new THREE.Group();

    const baseMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_LANE_BASE.clone(),
      metalness: 0.3,
      roughness: 0.45,
    });
    const railMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_LANE_RAIL.clone(),
      emissive: new THREE.Color(0x0f172a),
      metalness: 0.16,
      roughness: 0.35,
    });
    const markerMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_MARKER.clone(),
      metalness: 0.2,
      roughness: 0.45,
    });

    const base = new THREE.Mesh(new THREE.BoxGeometry(TRACK_LENGTH, 0.52, 2.2), baseMaterial);
    base.position.set(0, 1.2, laneZ);
    group.add(base);

    const railA = new THREE.Mesh(new THREE.BoxGeometry(TRACK_LENGTH, 0.14, 0.21), railMaterial);
    railA.position.set(0, 1.58, laneZ - 0.78);
    group.add(railA);

    const railB = new THREE.Mesh(new THREE.BoxGeometry(TRACK_LENGTH, 0.14, 0.21), railMaterial.clone());
    railB.position.set(0, 1.58, laneZ + 0.78);
    group.add(railB);

    const marker = new THREE.Mesh(new THREE.BoxGeometry(2.0, 2.0, 2.0), markerMaterial);
    marker.position.set(LANE_ENTRY_X, 2.1, laneZ);
    group.add(marker);

    const laneLabel = createDomLabel(String(lane.hat || "-"), "lane");
    if (laneLabel) {
      laneLabel.position.set(marker.position.x, marker.position.y + 1.75, marker.position.z);
      group.add(laneLabel);
      state.domLabels.push({ object: laneLabel, priority: 2 });
    }

    scene.add(group);
    state.laneMeshes.set(lane.lane_id, {
      lane,
      laneZ,
      group,
      base,
      railA,
      railB,
      marker,
      laneLabel,
      feederA: null,
      feederB: null,
      furnaceKey,
      factoryKey: lane.fabrika,
    });
  });

  for (const factoryCode of sortTextValues(new Set(factoryClusters.keys()))) {
    const cluster = factoryClusters.get(factoryCode);
    if (!cluster) {
      continue;
    }
    const avgZ = cluster.zValues.reduce((sum, z) => sum + z, 0) / Math.max(1, cluster.zValues.length);
    const group = new THREE.Group();

    const bodyMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_MARKER.clone(),
      metalness: 0.22,
      roughness: 0.36,
    });
    const capMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_LANE_RAIL.clone(),
      emissive: new THREE.Color(0x0f172a),
      metalness: 0.2,
      roughness: 0.4,
    });
    const manifoldLength = Math.max(4, cluster.zValues.length * 3.3);

    const platform = new THREE.Mesh(new THREE.BoxGeometry(4.8, 0.38, manifoldLength), capMaterial.clone());
    platform.position.set(FACTORY_X, 1.02, avgZ);
    group.add(platform);

    const body = new THREE.Mesh(new THREE.BoxGeometry(3.3, 2.2, manifoldLength * 0.82), bodyMaterial);
    body.position.set(FACTORY_X, 2.35, avgZ);
    group.add(body);

    const topCap = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.34, manifoldLength * 0.74), capMaterial);
    topCap.position.set(FACTORY_X, 3.7, avgZ);
    group.add(topCap);

    const manifold = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.45, manifoldLength), capMaterial.clone());
    manifold.position.set(FACTORY_MANIFOLD_X, 2.22, avgZ);
    group.add(manifold);

    const factoryLabel = createDomLabel(String(cluster.fabrika || "-"), "factory");
    if (factoryLabel) {
      factoryLabel.position.set(body.position.x, topCap.position.y + 1.05, body.position.z);
      group.add(factoryLabel);
      state.domLabels.push({ object: factoryLabel, priority: 0 });
    }

    scene.add(group);
    state.factoryMeshes.set(factoryCode, {
      group,
      platform,
      body,
      topCap,
      manifold,
      label: factoryLabel,
      fabrika: cluster.fabrika,
    });
  }

  for (const furnaceKey of sortTextValues(new Set(furnaceClusters.keys()))) {
    const cluster = furnaceClusters.get(furnaceKey);
    if (!cluster) {
      continue;
    }
    const avgZ = cluster.zValues.reduce((sum, z) => sum + z, 0) / Math.max(1, cluster.zValues.length);
    const group = new THREE.Group();

    const shellMaterial = new THREE.MeshStandardMaterial({
      color: 0x2b3138,
      emissive: new THREE.Color(0x0f172a),
      metalness: 0.54,
      roughness: 0.34,
    });
    const capMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_LANE_RAIL.clone(),
      emissive: new THREE.Color(0x0f172a),
      metalness: 0.42,
      roughness: 0.28,
    });
    const trimMaterial = new THREE.MeshStandardMaterial({
      color: 0x111827,
      emissive: new THREE.Color(0x0f172a),
      metalness: 0.56,
      roughness: 0.24,
    });
    const lavaMaterial = new THREE.MeshStandardMaterial({
      color: 0xff7a1a,
      emissive: new THREE.Color(0xff4d0d),
      emissiveIntensity: 0.78,
      metalness: 0.08,
      roughness: 0.18,
      transparent: true,
      opacity: 0.96,
      side: THREE.DoubleSide,
    });

    const furnaceBodyWidth = 3.32;
    const furnaceBodyDepth = 3.08;
    const furnaceHalfWidth = furnaceBodyWidth / 2;
    const baseSkirt = new THREE.Mesh(new THREE.BoxGeometry(3.9, 0.46, 3.66), shellMaterial.clone());
    baseSkirt.position.set(FURNACE_X, 1.46, avgZ);
    group.add(baseSkirt);

    const body = new THREE.Mesh(new THREE.BoxGeometry(furnaceBodyWidth, 3.35, furnaceBodyDepth), shellMaterial);
    body.position.set(FURNACE_X, 3.22, avgZ);
    group.add(body);

    const bodyBands = [];
    for (const bandY of [2.24, 3.05, 3.88]) {
      const band = new THREE.Mesh(new THREE.BoxGeometry(furnaceBodyWidth + 0.2, 0.12, furnaceBodyDepth + 0.2), trimMaterial.clone());
      band.position.set(FURNACE_X, bandY, avgZ);
      group.add(band);
      bodyBands.push(band);
    }

    const topCap = new THREE.Mesh(new THREE.BoxGeometry(2.96, 0.28, 2.72), capMaterial);
    topCap.position.set(FURNACE_X, 4.92, avgZ);
    group.add(topCap);

    const nozzle = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.34, 0.96, 14), capMaterial.clone());
    nozzle.position.set(FURNACE_X, 5.52, avgZ);
    group.add(nozzle);

    const chimneyBase = new THREE.Mesh(new THREE.CylinderGeometry(0.62, 0.7, 0.42, 16), trimMaterial.clone());
    chimneyBase.position.set(FURNACE_X + 0.06, 6.2, avgZ);
    group.add(chimneyBase);

    const chimneyStack = new THREE.Mesh(new THREE.CylinderGeometry(0.44, 0.58, 4.85, 20), capMaterial.clone());
    chimneyStack.position.set(FURNACE_X + 0.06, 8.83, avgZ);
    group.add(chimneyStack);

    const chimneyRim = new THREE.Mesh(new THREE.TorusGeometry(0.58, 0.08, 10, 22), trimMaterial.clone());
    chimneyRim.rotation.x = Math.PI / 2;
    chimneyRim.position.set(chimneyStack.position.x, chimneyStack.position.y + 2.44, avgZ);
    group.add(chimneyRim);

    const hearthFrame = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.64, 0.24, 18), trimMaterial.clone());
    hearthFrame.rotation.z = Math.PI / 2;
    hearthFrame.position.set(FURNACE_X + furnaceHalfWidth + 0.24, 2.86, avgZ);
    group.add(hearthFrame);

    const hearthGlow = new THREE.Mesh(new THREE.CircleGeometry(0.5, 18), lavaMaterial.clone());
    hearthGlow.rotation.y = Math.PI / 2;
    hearthGlow.position.set(FURNACE_X + furnaceHalfWidth + 0.38, 2.86, avgZ);
    group.add(hearthGlow);

    const lavaPool = new THREE.Mesh(new THREE.BoxGeometry(1.96, 0.14, 1.76), lavaMaterial.clone());
    lavaPool.position.set(FURNACE_X, 5.05, avgZ);
    lavaPool.userData.baseY = lavaPool.position.y;
    group.add(lavaPool);

    const lavaSpout = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.22, 1.08, 14), lavaMaterial.clone());
    lavaSpout.rotation.z = Math.PI / 2;
    lavaSpout.position.set(FURNACE_X + furnaceHalfWidth + 0.42, 2.48, avgZ);
    group.add(lavaSpout);

    const manifold = new THREE.Mesh(
      new THREE.BoxGeometry(0.52, 0.38, Math.max(1.2, cluster.zValues.length * 2.6)),
      capMaterial.clone()
    );
    manifold.position.set(FURNACE_MANIFOLD_X, 2.38, avgZ);
    group.add(manifold);

    const smokeOrigin = new THREE.Vector3(chimneyStack.position.x, chimneyStack.position.y + 2.48, avgZ);
    const smokeParticles = createFurnaceSmokeParticles(group, smokeOrigin);

    const furnaceLabel = createDomLabel(String(cluster.firin || "-"), "furnace");
    if (furnaceLabel) {
      const labelY = smokeOrigin.y + FURNACE_SMOKE_HEIGHT + 1.05;
      furnaceLabel.position.set(body.position.x, labelY, body.position.z);
      group.add(furnaceLabel);
      state.domLabels.push({ object: furnaceLabel, priority: 1 });
    }

    scene.add(group);
    state.furnaceMeshes.set(furnaceKey, {
      group,
      baseSkirt,
      body,
      bodyBands,
      topCap,
      nozzle,
      chimneyBase,
      chimneyStack,
      chimneyRim,
      hearthFrame,
      hearthGlow,
      lavaPool,
      lavaSpout,
      smokeParticles,
      smokeOrigin,
      smokeHeight: FURNACE_SMOKE_HEIGHT,
      heatSeed: Math.random() * Math.PI * 2,
      isOpen: false,
      activeColor: CLOSED_LANE_RAIL.clone(),
      manifold,
      label: furnaceLabel,
      fabrika: cluster.fabrika,
      firin: cluster.firin,
      factoryKey: cluster.fabrika,
      upstreamA: null,
      upstreamB: null,
    });
  }

  for (const furnaceRefs of state.furnaceMeshes.values()) {
    const factoryRefs = state.factoryMeshes.get(furnaceRefs.factoryKey);
    if (!factoryRefs) {
      continue;
    }
    const from = new THREE.Vector3(FACTORY_MANIFOLD_X, 2.22, factoryRefs.manifold.position.z);
    const bend = new THREE.Vector3(FURNACE_X - 4.8, 2.3, furnaceRefs.body.position.z);
    const to = new THREE.Vector3(FURNACE_X - 1.3, 2.35, furnaceRefs.body.position.z);
    const transferMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_LANE_RAIL.clone(),
      emissive: new THREE.Color(0x0f172a),
      metalness: 0.16,
      roughness: 0.42,
    });
    const upstreamA = createPipeMesh(from, bend, 0.14, transferMaterial);
    const upstreamB = createPipeMesh(bend, to, 0.14, transferMaterial.clone());
    furnaceRefs.group.add(upstreamA);
    furnaceRefs.group.add(upstreamB);
    furnaceRefs.upstreamA = upstreamA;
    furnaceRefs.upstreamB = upstreamB;
  }

  for (const laneRefs of state.laneMeshes.values()) {
    const furnaceRefs = state.furnaceMeshes.get(laneRefs.furnaceKey);
    if (!furnaceRefs) {
      continue;
    }
    const from = new THREE.Vector3(FURNACE_MANIFOLD_X, 2.35, furnaceRefs.body.position.z);
    const bend = new THREE.Vector3(LANE_ENTRY_X - 3.2, 2.22, laneRefs.laneZ);
    const to = new THREE.Vector3(LANE_ENTRY_X - 0.8, 1.95, laneRefs.laneZ);
    const feederMaterial = new THREE.MeshStandardMaterial({
      color: CLOSED_LANE_RAIL.clone(),
      emissive: new THREE.Color(0x0f172a),
      metalness: 0.14,
      roughness: 0.42,
    });
    const feederA = createPipeMesh(from, bend, 0.11, feederMaterial);
    const feederB = createPipeMesh(bend, to, 0.11, feederMaterial.clone());
    laneRefs.group.add(feederA);
    laneRefs.group.add(feederB);
    laneRefs.feederA = feederA;
    laneRefs.feederB = feederB;
  }
}

function buildJobActors() {
  const laneJobs = new Map();
  for (const job of state.filteredJobs) {
    if (!laneJobs.has(job.lane_id)) {
      laneJobs.set(job.lane_id, []);
    }
    laneJobs.get(job.lane_id).push(job);
  }
  for (const jobs of laneJobs.values()) {
    jobs.sort((a, b) => a.startMs - b.startMs);
  }

  const unitGeometry = createBottleGeometry(1.08, 0.34, 0.11, 12);
  const trackSpan = TRACK_LENGTH - 4;
  const serialStepT = (STREAM_UNIT_LENGTH + STREAM_GAP) / trackSpan;
  const unitCount = clampMs(Math.ceil(trackSpan / Math.max(0.001, STREAM_UNIT_LENGTH + STREAM_GAP)) + 2, 24, 104);
  const travelMs = clampMs((state.maxMs - state.minMs) * 0.04, FLOW_TRAVEL_MIN_MS, FLOW_TRAVEL_MAX_MS);

  state.jobActors = [];
  for (const lane of state.filteredLanes) {
    const jobs = laneJobs.get(lane.lane_id) || [];
    if (!jobs.length) {
      continue;
    }
    const laneIdx = state.laneIndexById.get(lane.lane_id) || 0;
    const laneZ = state.laneZById.get(lane.lane_id) ?? 0;
    const units = [];

    for (let i = 0; i < unitCount; i += 1) {
      const unitMaterial = new THREE.MeshStandardMaterial({
        color: new THREE.Color(0xe2e8f0),
        emissive: new THREE.Color(0x334155),
        metalness: 0.06,
        roughness: 0.14,
        transparent: true,
        opacity: 0.93,
      });
      const unit = new THREE.Mesh(unitGeometry, unitMaterial);
      unit.position.set(-TRACK_LENGTH / 2 + 2, 2.27, laneZ);
      unit.visible = false;
      scene.add(unit);
      units.push(unit);
    }

    const label = createDomLabel("-", "product");
    label.visible = false;
    scene.add(label);
    state.domLabels.push({ object: label, priority: 3 });

    state.jobActors.push({
      laneId: lane.lane_id,
      laneZ,
      jobs,
      units,
      label,
      exitFlags: new Array(unitCount).fill(false),
      travelMs,
      serialStepT,
      phaseOffsetMs: (laneIdx % 17) / 17 * travelMs,
    });
  }

  state.shownJobCount = state.jobActors.reduce((sum, actor) => sum + actor.units.length, 0);
}

function updateLaneVisualStates() {
  state.laneStateById.clear();
  const furnaceStateCache = new Map();
  const darkEmissive = new THREE.Color(0x0f172a);

  for (const lane of state.filteredLanes) {
    const laneRefs = state.laneMeshes.get(lane.lane_id);
    if (!laneRefs) {
      continue;
    }

    const furnaceState = getFurnaceStateAt(lane.fabrika, lane.firin, state.currentMs);
    state.laneStateById.set(lane.lane_id, furnaceState);

    if (furnaceState.open) {
      const railColor = furnaceState.color;
      const baseColor = railColor.clone().lerp(CLOSED_LANE_BASE, 0.65);

      laneRefs.base.material.color.copy(baseColor);
      laneRefs.railA.material.color.copy(railColor);
      laneRefs.railB.material.color.copy(railColor);
      laneRefs.railA.material.emissive.copy(railColor.clone().multiplyScalar(0.22));
      laneRefs.railB.material.emissive.copy(railColor.clone().multiplyScalar(0.22));
        laneRefs.marker.material.color.copy(railColor);
        if (laneRefs.laneLabel?.element) {
          laneRefs.laneLabel.element.style.color = toReadableLabelColor(railColor);
        }
      if (laneRefs.feederA?.material) {
        laneRefs.feederA.material.color.copy(railColor);
        laneRefs.feederA.material.emissive.copy(railColor.clone().multiplyScalar(0.2));
      }
      if (laneRefs.feederB?.material) {
        laneRefs.feederB.material.color.copy(railColor);
        laneRefs.feederB.material.emissive.copy(railColor.clone().multiplyScalar(0.2));
      }
    } else {
      laneRefs.base.material.color.copy(CLOSED_LANE_BASE);
      laneRefs.railA.material.color.copy(CLOSED_LANE_RAIL);
      laneRefs.railB.material.color.copy(CLOSED_LANE_RAIL);
      laneRefs.railA.material.emissive.copy(darkEmissive);
      laneRefs.railB.material.emissive.copy(darkEmissive);
      laneRefs.marker.material.color.copy(CLOSED_MARKER);
        if (laneRefs.laneLabel?.element) {
          laneRefs.laneLabel.element.style.color = "#94a3b8";
        }
      if (laneRefs.feederA?.material) {
        laneRefs.feederA.material.color.copy(CLOSED_LANE_RAIL);
        laneRefs.feederA.material.emissive.copy(darkEmissive);
      }
      if (laneRefs.feederB?.material) {
        laneRefs.feederB.material.color.copy(CLOSED_LANE_RAIL);
        laneRefs.feederB.material.emissive.copy(darkEmissive);
      }
    }

    const furnaceKey = `${lane.fabrika}/${lane.firin}`;
    if (!furnaceStateCache.has(furnaceKey)) {
      furnaceStateCache.set(furnaceKey, furnaceState);
    }
  }

  for (const [furnaceKey, furnaceRefs] of state.furnaceMeshes.entries()) {
    const furnaceState = furnaceStateCache.get(furnaceKey) || getFurnaceStateAt(furnaceRefs.fabrika, furnaceRefs.firin, state.currentMs);
    if (!furnaceRefs.activeColor) {
      furnaceRefs.activeColor = CLOSED_LANE_RAIL.clone();
    }
    if (furnaceState.open) {
      const shellTone = furnaceState.color.clone().lerp(new THREE.Color(0x111827), 0.74);
      const trimTone = furnaceState.color.clone().lerp(new THREE.Color(0x020617), 0.64);
      const lavaTone = furnaceState.color.clone().lerp(new THREE.Color(0xff6b1a), 0.48);

      furnaceRefs.baseSkirt?.material.color.copy(shellTone.clone().lerp(new THREE.Color(0x020617), 0.14));
      furnaceRefs.body.material.color.copy(shellTone);
      furnaceRefs.body.material.emissive.copy(lavaTone.clone().multiplyScalar(0.07));
      for (const band of furnaceRefs.bodyBands || []) {
        band.material.color.copy(trimTone);
        band.material.emissive.copy(furnaceState.color.clone().multiplyScalar(0.14));
      }

      furnaceRefs.topCap.material.color.copy(furnaceState.color.clone().lerp(new THREE.Color(0xffffff), 0.16));
      furnaceRefs.topCap.material.emissive.copy(furnaceState.color.clone().multiplyScalar(0.3));
      furnaceRefs.nozzle.material.color.copy(furnaceState.color.clone().lerp(new THREE.Color(0xffffff), 0.22));
      furnaceRefs.nozzle.material.emissive.copy(furnaceState.color.clone().multiplyScalar(0.28));
      furnaceRefs.chimneyBase?.material.color.copy(trimTone);
      if (furnaceRefs.chimneyStack?.material) {
        furnaceRefs.chimneyStack.material.color.copy(trimTone.clone().lerp(furnaceState.color, 0.15));
        furnaceRefs.chimneyStack.material.emissive.copy(furnaceState.color.clone().multiplyScalar(0.18));
      }
      furnaceRefs.chimneyRim?.material.color.copy(trimTone.clone().lerp(new THREE.Color(0x0f172a), 0.2));
      furnaceRefs.hearthFrame?.material.color.copy(trimTone);
      if (furnaceRefs.hearthGlow?.material) {
        furnaceRefs.hearthGlow.material.color.copy(lavaTone.clone().lerp(new THREE.Color(0xffffff), 0.22));
        furnaceRefs.hearthGlow.material.emissive.copy(lavaTone.clone().multiplyScalar(1.05));
        furnaceRefs.hearthGlow.material.emissiveIntensity = 0.88;
      }
      if (furnaceRefs.lavaPool?.material) {
        furnaceRefs.lavaPool.material.color.copy(lavaTone);
        furnaceRefs.lavaPool.material.emissive.copy(lavaTone.clone().multiplyScalar(0.96));
        furnaceRefs.lavaPool.material.emissiveIntensity = 0.82;
      }
      if (furnaceRefs.lavaSpout?.material) {
        furnaceRefs.lavaSpout.material.color.copy(lavaTone.clone().lerp(new THREE.Color(0xffffff), 0.16));
        furnaceRefs.lavaSpout.material.emissive.copy(lavaTone.clone().multiplyScalar(0.92));
        furnaceRefs.lavaSpout.material.emissiveIntensity = 0.78;
      }
      furnaceRefs.manifold.material.color.copy(furnaceState.color);
      furnaceRefs.manifold.material.emissive.copy(furnaceState.color.clone().multiplyScalar(0.24));
      if (furnaceRefs.upstreamA?.material) {
        furnaceRefs.upstreamA.material.color.copy(furnaceState.color);
        furnaceRefs.upstreamA.material.emissive.copy(furnaceState.color.clone().multiplyScalar(0.22));
      }
      if (furnaceRefs.upstreamB?.material) {
        furnaceRefs.upstreamB.material.color.copy(furnaceState.color);
        furnaceRefs.upstreamB.material.emissive.copy(furnaceState.color.clone().multiplyScalar(0.22));
      }
      furnaceRefs.isOpen = true;
      furnaceRefs.activeColor.copy(furnaceState.color);
      if (furnaceRefs.label?.element) {
        furnaceRefs.label.element.style.color = toReadableLabelColor(furnaceState.color);
      }
    } else {
      const idleLava = new THREE.Color(0xb45309);
      furnaceRefs.baseSkirt?.material.color.copy(new THREE.Color(0x1f2937));
      furnaceRefs.body.material.color.copy(new THREE.Color(0x2b3138));
      furnaceRefs.body.material.emissive.copy(new THREE.Color(0x111827));
      for (const band of furnaceRefs.bodyBands || []) {
        band.material.color.copy(new THREE.Color(0x111827));
        band.material.emissive.copy(darkEmissive);
      }
      furnaceRefs.topCap.material.color.copy(CLOSED_LANE_RAIL);
      furnaceRefs.topCap.material.emissive.copy(darkEmissive);
      furnaceRefs.nozzle.material.color.copy(CLOSED_LANE_RAIL);
      furnaceRefs.nozzle.material.emissive.copy(darkEmissive);
      furnaceRefs.chimneyBase?.material.color.copy(new THREE.Color(0x1f2937));
      if (furnaceRefs.chimneyStack?.material) {
        furnaceRefs.chimneyStack.material.color.copy(new THREE.Color(0x374151));
        furnaceRefs.chimneyStack.material.emissive.copy(darkEmissive);
      }
      furnaceRefs.chimneyRim?.material.color.copy(new THREE.Color(0x0f172a));
      furnaceRefs.hearthFrame?.material.color.copy(new THREE.Color(0x0f172a));
      if (furnaceRefs.hearthGlow?.material) {
        furnaceRefs.hearthGlow.material.color.copy(idleLava);
        furnaceRefs.hearthGlow.material.emissive.copy(new THREE.Color(0x7c2d12));
        furnaceRefs.hearthGlow.material.emissiveIntensity = 0.25;
        furnaceRefs.hearthGlow.material.opacity = 0.62;
      }
      if (furnaceRefs.lavaPool?.material) {
        furnaceRefs.lavaPool.material.color.copy(idleLava);
        furnaceRefs.lavaPool.material.emissive.copy(new THREE.Color(0x7c2d12));
        furnaceRefs.lavaPool.material.emissiveIntensity = 0.2;
      }
      if (furnaceRefs.lavaSpout?.material) {
        furnaceRefs.lavaSpout.material.color.copy(idleLava.clone().lerp(new THREE.Color(0x94a3b8), 0.1));
        furnaceRefs.lavaSpout.material.emissive.copy(new THREE.Color(0x7c2d12));
        furnaceRefs.lavaSpout.material.emissiveIntensity = 0.2;
      }
      furnaceRefs.manifold.material.color.copy(CLOSED_LANE_RAIL);
      furnaceRefs.manifold.material.emissive.copy(darkEmissive);
      if (furnaceRefs.upstreamA?.material) {
        furnaceRefs.upstreamA.material.color.copy(CLOSED_LANE_RAIL);
        furnaceRefs.upstreamA.material.emissive.copy(darkEmissive);
      }
      if (furnaceRefs.upstreamB?.material) {
        furnaceRefs.upstreamB.material.color.copy(CLOSED_LANE_RAIL);
        furnaceRefs.upstreamB.material.emissive.copy(darkEmissive);
      }
      furnaceRefs.isOpen = false;
      furnaceRefs.activeColor.copy(CLOSED_LANE_RAIL);
      if (furnaceRefs.label?.element) {
        furnaceRefs.label.element.style.color = "#94a3b8";
      }
    }
  }

  for (const [factoryCode, factoryRefs] of state.factoryMeshes.entries()) {
    const relatedStates = [];
    for (const [furnaceKey, furnaceState] of furnaceStateCache.entries()) {
      if (furnaceKey.startsWith(`${factoryCode}/`)) {
        relatedStates.push(furnaceState);
      }
    }
    const openStates = relatedStates.filter((item) => item.open);
    if (openStates.length) {
      const mixedColor = new THREE.Color(0x000000);
      for (const item of openStates) {
        mixedColor.r += item.color.r;
        mixedColor.g += item.color.g;
        mixedColor.b += item.color.b;
      }
      mixedColor.r /= openStates.length;
      mixedColor.g /= openStates.length;
      mixedColor.b /= openStates.length;

      factoryRefs.body.material.color.copy(mixedColor.clone().lerp(new THREE.Color(0x0f172a), 0.22));
      factoryRefs.topCap.material.color.copy(mixedColor);
      factoryRefs.topCap.material.emissive.copy(mixedColor.clone().multiplyScalar(0.25));
      factoryRefs.platform.material.color.copy(mixedColor.clone().lerp(new THREE.Color(0x111827), 0.35));
      factoryRefs.manifold.material.color.copy(mixedColor);
      factoryRefs.manifold.material.emissive.copy(mixedColor.clone().multiplyScalar(0.22));
        if (factoryRefs.label?.element) {
          factoryRefs.label.element.style.color = toReadableLabelColor(mixedColor);
        }
    } else {
      factoryRefs.body.material.color.copy(CLOSED_MARKER);
      factoryRefs.topCap.material.color.copy(CLOSED_LANE_RAIL);
      factoryRefs.topCap.material.emissive.copy(darkEmissive);
      factoryRefs.platform.material.color.copy(CLOSED_LANE_BASE);
      factoryRefs.manifold.material.color.copy(CLOSED_LANE_RAIL);
      factoryRefs.manifold.material.emissive.copy(darkEmissive);
        if (factoryRefs.label?.element) {
          factoryRefs.label.element.style.color = "#94a3b8";
        }
    }
  }
}

function updateFurnaceEffects(deltaSec) {
  state.furnaceFxElapsedSec += deltaSec;
  const t = state.furnaceFxElapsedSec;
  for (const furnaceRefs of state.furnaceMeshes.values()) {
    const heat = furnaceRefs.isOpen ? 1 : 0.42;
    const pulseA = 0.62 + 0.38 * Math.sin(t * FURNACE_LAVA_FLICKER_HZ + furnaceRefs.heatSeed);
    const pulseB = 0.56 + 0.44 * Math.sin(t * (FURNACE_LAVA_FLICKER_HZ + 1.25) + furnaceRefs.heatSeed * 0.7);

    if (furnaceRefs.lavaPool?.material) {
      const baseY = Number.isFinite(furnaceRefs.lavaPool.userData.baseY)
        ? furnaceRefs.lavaPool.userData.baseY
        : furnaceRefs.lavaPool.position.y;
      furnaceRefs.lavaPool.position.y = baseY + Math.sin(t * 2.15 + furnaceRefs.heatSeed) * 0.03 * heat;
      furnaceRefs.lavaPool.material.emissiveIntensity = 0.14 + (0.48 + pulseA * 0.64) * heat;
    }
    if (furnaceRefs.hearthGlow?.material) {
      furnaceRefs.hearthGlow.material.emissiveIntensity = 0.12 + (0.5 + pulseB * 0.76) * heat;
      furnaceRefs.hearthGlow.material.opacity = 0.52 + pulseA * 0.38 * heat;
    }
    if (furnaceRefs.lavaSpout?.material) {
      furnaceRefs.lavaSpout.material.emissiveIntensity = 0.12 + (0.44 + pulseB * 0.72) * heat;
      furnaceRefs.lavaSpout.rotation.y = Math.sin(t * 0.6 + furnaceRefs.heatSeed) * 0.03;
    }

    const smokeParticles = furnaceRefs.smokeParticles || [];
    if (!smokeParticles.length) {
      continue;
    }
    const smokeSpeed = 0.46 + heat * 1.02;
    const smokeOpacityMax = 0.24 + heat * 0.36;
    const smokeHeight = furnaceRefs.smokeHeight || FURNACE_SMOKE_HEIGHT;
    const origin = furnaceRefs.smokeOrigin || new THREE.Vector3(
      furnaceRefs.chimneyStack?.position.x || furnaceRefs.nozzle?.position.x || FURNACE_X,
      (furnaceRefs.chimneyStack?.position.y || 7.5) + 2,
      furnaceRefs.body?.position.z || 0
    );
    for (let i = 0; i < smokeParticles.length; i += 1) {
      const particle = smokeParticles[i];
      const mesh = particle.mesh;
      const cycle = 2.05 + i * 0.12;
      const u = ((t * smokeSpeed * particle.spin + particle.phase) % cycle) / cycle;
      const riseY = u * smokeHeight;
      const drift = 0.24 + u * 1.15;
      mesh.position.set(
        origin.x + Math.sin(u * 10 + particle.phase) * drift + particle.driftX * u,
        origin.y + riseY,
        origin.z + Math.cos(u * 9 + particle.phase * 0.8) * drift * 0.72 + particle.driftZ * u
      );
      const scale = particle.baseScale * (0.7 + u * 2.45);
      mesh.scale.set(scale, scale * 0.86, scale);
      mesh.material.opacity = Math.max(0, (1 - u) * smokeOpacityMax);
    }
  }
}

function updateJobActors() {
  const activeByLane = new Map();
  const white = new THREE.Color(0xffffff);
  const trackSpan = TRACK_LENGTH - 4;
  const colorCache = new Map();
  const projected = new THREE.Vector3();

  const getJobColor = (malzeme) => {
    const key = String(malzeme || "-");
    if (!colorCache.has(key)) {
      colorCache.set(key, hashColor(key));
    }
    return colorCache.get(key);
  };

  const findJobAt = (jobs, atMs) => {
    if (!jobs.length) {
      return null;
    }
    let lo = 0;
    let hi = jobs.length - 1;
    while (lo <= hi) {
      const mid = Math.floor((lo + hi) / 2);
      const candidate = jobs[mid];
      if (atMs < candidate.startMs) {
        hi = mid - 1;
      } else if (atMs > candidate.endMs) {
        lo = mid + 1;
      } else {
        return candidate;
      }
    }
    const prevIdx = hi;
    const nextIdx = lo;
    const prev = prevIdx >= 0 ? jobs[prevIdx] : null;
    const next = nextIdx < jobs.length ? jobs[nextIdx] : null;
    if (prev && next) {
      const gapMs = next.startMs - prev.endMs;
      if (gapMs >= 0 && gapMs <= LANE_BRIDGE_GAP_MS) {
        const midpoint = prev.endMs + gapMs / 2;
        return atMs <= midpoint ? prev : next;
      }
    }
    return null;
  };

  for (const actor of state.jobActors) {
    const { units, jobs, label, exitFlags } = actor;
    if (!jobs.length) {
      for (const unit of units) {
        unit.visible = false;
      }
      if (label) {
        label.visible = false;
      }
      exitFlags?.fill(false);
      continue;
    }

    const firstJobStart = jobs[0].startMs;
    const lastJobEnd = jobs[jobs.length - 1].endMs;
    if (state.currentMs < firstJobStart || state.currentMs > lastJobEnd + actor.travelMs) {
      for (const unit of units) {
        unit.visible = false;
      }
      if (label) {
        label.visible = false;
      }
      exitFlags?.fill(false);
      continue;
    }

    const flowBaseMs = state.flowMs - state.minMs + actor.phaseOffsetMs;
    let leadT = (flowBaseMs / actor.travelMs) % 1;
    leadT = leadT < 0 ? leadT + 1 : leadT;

    const laneState = state.laneStateById.get(actor.laneId) || { open: false };
    let visibleUnits = 0;
    let bestLabelUnit = null;
    let bestLabelJob = null;
    let bestScreenScore = Number.POSITIVE_INFINITY;
    for (let i = 0; i < units.length; i += 1) {
      const unit = units[i];
      const rawProgress = leadT - i * actor.serialStepT;
      const progress = ((rawProgress % 1) + 1) % 1;
      const sourceMs = state.currentMs - progress * actor.travelMs;
      const sourceJob = findJobAt(jobs, sourceMs);
      if (!sourceJob) {
        unit.visible = false;
        if (exitFlags) {
          exitFlags[i] = false;
        }
        continue;
      }

      const x = -TRACK_LENGTH / 2 + 2 + progress * trackSpan;
      const wave = Math.sin((progress + 0.11 * i) * Math.PI * 2) * 0.055;
      unit.position.set(x, 2.27 + wave, actor.laneZ);
      unit.rotation.set(0, Math.sin(state.flowMs / 1100 + i * 0.6) * 0.05, 0);
      unit.visible = true;
      unit.material.opacity = laneState.open ? 0.94 : 0.9;
      visibleUnits += 1;

      if (exitFlags) {
        const inExitZone = x >= JOB_EXIT_TRIGGER_X;
        if (inExitZone && !exitFlags[i]) {
          exitFlags[i] = true;
          const station = state.stationByLane.get(actor.laneId);
          if (station) {
            station.queueLoad += 1;
            station.lastProduct = String(sourceJob.malzeme || "-");
          }
        } else if (!inExitZone && x < JOB_EXIT_TRIGGER_X - 6.2) {
          exitFlags[i] = false;
        }
      }

      if (camera) {
        projected.copy(unit.position).project(camera);
        const onScreen = (
          projected.z >= -1
          && projected.z <= 1
          && Math.abs(projected.x) <= 1
          && Math.abs(projected.y) <= 1
        );
        if (onScreen) {
          const score = Math.abs(projected.x) + Math.abs(projected.y);
          if (score < bestScreenScore) {
            bestScreenScore = score;
            bestLabelUnit = unit;
            bestLabelJob = sourceJob;
          }
        }
      }

      const baseColor = getJobColor(sourceJob.malzeme);
      if (laneState.open) {
        unit.material.color.copy(baseColor.clone().lerp(white, Math.min(0.28, i * 0.06)));
        unit.material.emissive.copy(baseColor.clone().multiplyScalar(0.18));
      } else {
        unit.material.color.copy(CONFLICT_COLOR.clone().lerp(white, Math.min(0.2, i * 0.06)));
        unit.material.emissive.copy(CONFLICT_EMISSIVE);
      }
    }

    if (visibleUnits > 0) {
      activeByLane.set(actor.laneId, (activeByLane.get(actor.laneId) || 0) + visibleUnits);
    }
    if (label?.element && bestLabelUnit && bestLabelJob) {
      const rawText = String(bestLabelJob.malzeme || "-");
      const nextText = rawText.length > 28 ? `${rawText.slice(0, 27)}...` : rawText;
      if (label.userData.labelKey !== nextText) {
        label.element.textContent = nextText;
        label.userData.labelKey = nextText;
      }
      label.position.set(bestLabelUnit.position.x, bestLabelUnit.position.y + 0.9, bestLabelUnit.position.z);
      label.element.style.color = laneState.open
        ? toReadableLabelColor(laneState.color)
        : "#94a3b8";
      label.visible = true;
    } else if (label) {
      label.visible = false;
    }
  }

  state.activeByLane = activeByLane;
}

function updateLanePanel() {
  for (const lane of state.filteredLanes) {
    const refs = state.laneUiRefs.get(lane.lane_id);
    if (!refs) {
      continue;
    }

    const laneState = state.laneStateById.get(lane.lane_id) || { open: false, renk: "KAPALI" };
    const activeCount = state.activeByLane.get(lane.lane_id) || 0;

    refs.activeEl.textContent = `${activeCount} aktif`;
    if (refs.cardEl) {
      refs.cardEl.classList.toggle("ring-1", activeCount > 0);
      refs.cardEl.classList.toggle("ring-cyan-400/60", activeCount > 0);
    }

    if (laneState.open) {
      refs.stateEl.textContent = `ACIK (${laneState.renk})`;
      refs.stateEl.className = "text-[11px] text-emerald-300";
      refs.dotEl.style.background = `#${laneState.color.getHexString()}`;
    } else {
      refs.stateEl.textContent = laneState.renk && laneState.renk !== "KAPALI"
        ? `KAPALI (${laneState.renk})`
        : "KAPALI";
      refs.stateEl.className = "text-[11px] text-rose-300";
      refs.dotEl.style.background = "#64748b";
    }
  }
}

function updateClockDisplays() {
  const text = formatDate(state.currentMs, true);
  statClockEl.textContent = text;
  clockBadgeEl.textContent = formatTopClockDate(state.currentMs);
  timelineCurrentEl.textContent = text;
  if (!state.timelineDragging) {
    timelineRangeEl.value = String(mapMsToTimelineValue(state.currentMs));
  }
}

function updateDomLabelVisibility() {
  if (!labelRenderer || !state.domLabels.length) {
    return;
  }
  const hostRect = sceneHost.getBoundingClientRect();
  const viewportW = hostRect.width;
  const viewportH = hostRect.height;
  const placed = [];
  const entries = [...state.domLabels].sort((a, b) => a.priority - b.priority);

  const overlaps = (a, b) => (
    a.left < b.right + 8
    && a.right > b.left - 8
    && a.top < b.bottom + 6
    && a.bottom > b.top - 6
  );

  for (const entry of entries) {
    const element = entry.object?.element;
    if (!element) {
      continue;
    }
    element.style.opacity = "0";
    element.style.visibility = "hidden";
  }

  for (const entry of entries) {
    const element = entry.object?.element;
    if (!element) {
      continue;
    }
    element.style.opacity = "1";
    element.style.visibility = "visible";
    const rect = element.getBoundingClientRect();
    const localRect = {
      left: rect.left - hostRect.left,
      right: rect.right - hostRect.left,
      top: rect.top - hostRect.top,
      bottom: rect.bottom - hostRect.top,
    };

    const isOut = localRect.right < 0 || localRect.left > viewportW || localRect.bottom < 0 || localRect.top > viewportH;
    const blocked = placed.some((prev) => overlaps(localRect, prev));
    if (isOut || blocked) {
      element.style.opacity = "0";
      element.style.visibility = "hidden";
      continue;
    }
    placed.push(localRect);
  }
}

function getSimulationBounds() {
  const bounds = new THREE.Box3();
  let hasBounds = false;
  for (const refs of state.laneMeshes.values()) {
    const parts = [refs.base, refs.railA, refs.railB, refs.marker, refs.feederA, refs.feederB];
    for (const part of parts) {
      if (!part) {
        continue;
      }
      part.updateWorldMatrix(true, false);
      bounds.expandByObject(part);
      hasBounds = true;
    }
  }
  for (const refs of state.furnaceMeshes.values()) {
    const parts = [
      refs.baseSkirt,
      refs.body,
      ...(refs.bodyBands || []),
      refs.topCap,
      refs.nozzle,
      refs.chimneyBase,
      refs.chimneyStack,
      refs.chimneyRim,
      refs.hearthFrame,
      refs.hearthGlow,
      refs.lavaPool,
      refs.lavaSpout,
      refs.manifold,
      refs.upstreamA,
      refs.upstreamB,
    ];
    for (const part of parts) {
      if (!part) {
        continue;
      }
      part.updateWorldMatrix(true, false);
      bounds.expandByObject(part);
      hasBounds = true;
    }
  }
  for (const refs of state.factoryMeshes.values()) {
    const parts = [refs.platform, refs.body, refs.topCap, refs.manifold];
    for (const part of parts) {
      if (!part) {
        continue;
      }
      part.updateWorldMatrix(true, false);
      bounds.expandByObject(part);
      hasBounds = true;
    }
  }
  for (const actor of state.walkerActors) {
    const parts = [actor.group, actor.forkliftGroup, actor.robotGroup, actor.palletGroup];
    for (const part of parts) {
      if (!part) {
        continue;
      }
      part.updateWorldMatrix(true, false);
      bounds.expandByObject(part);
      hasBounds = true;
    }
  }
  return hasBounds ? bounds : null;
}

function fitCameraToSimulation() {
  if (!camera || !controls) {
    return;
  }
  const bounds = getSimulationBounds();
  if (!bounds) {
    return;
  }

  const center = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3());
  const maxDim = Math.max(size.x, size.z, 36);
  const fovRad = THREE.MathUtils.degToRad(camera.fov);
  const rawDistance = (maxDim * 0.54) / Math.max(Math.tan(fovRad / 2), 0.001);
  const distance = clampMs(rawDistance, 30, 210);
  const y = Math.max(28, size.y * 2.1 + 6);

  camera.position.set(center.x + distance * 0.62, center.y + y, center.z + distance * 0.74);
  controls.target.set(center.x, center.y + 2, center.z);
  controls.update();
}

function setCameraPreset(mode) {
  if (!camera || !controls) {
    return;
  }
  const bounds = getSimulationBounds();
  if (!bounds) {
    return;
  }

  const center = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3());
  if (mode === "top") {
    const elevation = Math.max(92, size.z * 1.15);
    camera.position.set(center.x + 0.01, center.y + elevation, center.z + 0.01);
  } else if (mode === "line") {
    const lateral = Math.max(42, size.z * 0.75);
    camera.position.set(center.x + 24, center.y + 14, center.z + lateral);
  } else {
    fitCameraToSimulation();
    return;
  }
  controls.target.set(center.x, center.y + 1.8, center.z);
  controls.update();
}

function focusLane(laneId) {
  if (!camera || !controls) {
    return;
  }
  const refs = state.laneMeshes.get(laneId);
  if (!refs) {
    return;
  }

  camera.position.set(26, 15, refs.laneZ + 24);
  controls.target.set(0, 1.8, refs.laneZ);
  controls.update();
}

function panCameraByVector(delta) {
  if (!camera || !controls) {
    return;
  }
  camera.position.add(delta);
  controls.target.add(delta);
  controls.update();
}

function nudgeCamera(direction, amount = 6) {
  if (!camera || !controls) {
    return;
  }
  const viewDir = new THREE.Vector3().subVectors(controls.target, camera.position).normalize();
  const rightDir = new THREE.Vector3().crossVectors(viewDir, camera.up).normalize();

  if (direction === "forward") {
    panCameraByVector(viewDir.multiplyScalar(amount));
  } else if (direction === "back") {
    panCameraByVector(viewDir.multiplyScalar(-amount));
  } else if (direction === "left") {
    panCameraByVector(rightDir.multiplyScalar(-amount));
  } else if (direction === "right") {
    panCameraByVector(rightDir.multiplyScalar(amount));
  } else if (direction === "up") {
    panCameraByVector(new THREE.Vector3(0, amount, 0));
  } else if (direction === "down") {
    panCameraByVector(new THREE.Vector3(0, -amount, 0));
  }
}

function zoomCamera(factor = 0.9) {
  if (!camera || !controls) {
    return;
  }
  const direction = new THREE.Vector3().subVectors(camera.position, controls.target).normalize();
  const currentDistance = camera.position.distanceTo(controls.target);
  const minDistance = Number.isFinite(controls.minDistance) ? controls.minDistance : 8;
  const maxDistance = Number.isFinite(controls.maxDistance) ? controls.maxDistance : 1200;
  const nextDistance = clampMs(currentDistance * factor, minDistance, maxDistance);
  camera.position.copy(controls.target.clone().add(direction.multiplyScalar(nextDistance)));
  controls.update();
}

function bindCameraNudgeControls() {
  camForwardBtn?.addEventListener("click", () => nudgeCamera("forward", 8));
  camBackBtn?.addEventListener("click", () => nudgeCamera("back", 8));
  camLeftBtn?.addEventListener("click", () => nudgeCamera("left", 8));
  camRightBtn?.addEventListener("click", () => nudgeCamera("right", 8));
  camUpBtn?.addEventListener("click", () => nudgeCamera("up", 8));
  camDownBtn?.addEventListener("click", () => nudgeCamera("down", 8));
  camZoomInBtn?.addEventListener("click", () => zoomCamera(0.85));
  camZoomOutBtn?.addEventListener("click", () => zoomCamera(1.2));
}

function initThree() {
  scene = new THREE.Scene();
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(sceneHost.clientWidth, sceneHost.clientHeight);
  sceneHost.appendChild(renderer.domElement);
  labelRenderer = new CSS2DRenderer();
  labelRenderer.setSize(sceneHost.clientWidth, sceneHost.clientHeight);
  labelRenderer.domElement.style.position = "absolute";
  labelRenderer.domElement.style.top = "0";
  labelRenderer.domElement.style.left = "0";
  labelRenderer.domElement.style.pointerEvents = "none";
  labelRenderer.domElement.style.zIndex = "18";
  sceneHost.appendChild(labelRenderer.domElement);

  camera = new THREE.PerspectiveCamera(52, sceneHost.clientWidth / sceneHost.clientHeight, 0.1, 1400);
  camera.position.set(0, 38, 98);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.05;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 4;
  controls.maxDistance = 760;
  controls.zoomSpeed = 1.35;
  controls.panSpeed = 1.1;
  controls.target.set(0, 1.8, 0);

  addEnvironment();

  resizeObserver = new ResizeObserver(() => {
    const width = sceneHost.clientWidth;
    const height = sceneHost.clientHeight;
    if (width < 2 || height < 2) {
      return;
    }
    renderer.setSize(width, height);
    labelRenderer.setSize(width, height);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  });
  resizeObserver.observe(sceneHost);
}

function rebuildSimulation() {
  clearDynamicScene();

  createLanePanel();
  updateStats();

  const fallbackNote = state.colorSourceFallback ? " | Fallback renk modu" : "";

  if (!state.filteredLanes.length) {
    sceneOverlayEl.textContent = `Filtreye uygun simulasyon verisi yok.${fallbackNote}`;
    return;
  }

  buildLaneMeshes();
  buildWorkerActors();
  if (state.filteredJobs.length) {
    buildJobActors();
  } else {
    state.shownJobCount = 0;
  }
  updateLaneVisualStates();
  updateFurnaceEffects(0);
  updateJobActors();
  updateLanePanel();
  fitCameraToSimulation();

  const furnaceCount = new Set(state.filteredLanes.map((lane) => `${lane.fabrika}/${lane.firin}`)).size;

  if (!state.filteredJobs.length) {
    sceneOverlayEl.textContent = `Secili hatlarda aktif urun isi bulunmuyor.${fallbackNote}`;
  } else {
    sceneOverlayEl.textContent = `${furnaceCount} firin | ${state.filteredLanes.length} hat | ${state.shownJobCount}/${state.filteredJobs.length} urun birimi seri akis modunda.${fallbackNote}`;
  }
}

function animate() {
  animationFrameId = requestAnimationFrame(animate);
  const deltaSec = threeClock.getDelta();
  const simRange = Math.max(1, state.maxMs - state.minMs);

  if (state.playing) {
    const nextMs = state.currentMs + deltaSec * BASE_SIM_MS_PER_SEC * state.speedMultiplier;
    if (nextMs >= state.maxMs) {
      state.currentMs = state.maxMs;
      setPlaying(false);
    } else {
      state.currentMs = nextMs;
    }
    state.flowMs += deltaSec * FLOW_ANIMATION_MS_PER_SEC;
    while (state.flowMs > state.maxMs) {
      state.flowMs -= simRange;
    }
    while (state.flowMs < state.minMs) {
      state.flowMs += simRange;
    }
  }

  state.uiClockElapsedMs += deltaSec * 1000;
  state.uiLaneElapsedMs += deltaSec * 1000;

  if (state.uiLaneElapsedMs >= LANE_STATUS_REFRESH_MS) {
    updateLaneVisualStates();
    state.uiLaneElapsedMs = 0;
  }

  updateFurnaceEffects(deltaSec);
  updateWorkerActors(deltaSec);
  updateJobActors();

  if (state.uiClockElapsedMs >= CLOCK_TEXT_REFRESH_MS) {
    updateClockDisplays();
    updateLanePanel();
    state.uiClockElapsedMs = 0;
  }

  updateDroneCinematic(deltaSec);
  controls.update();
  renderer.render(scene, camera);
  labelRenderer?.render(scene, camera);
  updateDomLabelVisibility();
}

function parsePayload(payload) {
  state.allLanes = payload.lanes || [];
  state.skippedRows = Number(payload.skipped_rows || 0);
  state.colorSource = payload.color_source || "Renk_Plani_X";
  state.colorSourceFallback = Boolean(payload.color_source_fallback);

  const parsedJobs = [];
  let minMs = Number.POSITIVE_INFINITY;
  let maxMs = Number.NEGATIVE_INFINITY;

  for (const job of payload.jobs || []) {
    const start = toDate(job.start_iso);
    const end = toDate(job.end_iso);
    if (!start) {
      continue;
    }

    const startMs = start.getTime();
    const endMs = end ? end.getTime() : startMs;
    const safeEndMs = endMs >= startMs ? endMs : startMs;

    parsedJobs.push({ ...job, startMs, endMs: safeEndMs });
    minMs = Math.min(minMs, startMs);
    maxMs = Math.max(maxMs, safeEndMs);
  }

  if (!parsedJobs.length || !state.allLanes.length) {
    throw new Error("Simulasyon icin yeterli Plan verisi bulunamadi.");
  }

  state.allJobs = parsedJobs;
  state.datasetMinMs = minMs;
  state.datasetMaxMs = maxMs > minMs ? maxMs : minMs + DAY_MS;
  setSimulationWindow(state.datasetMinMs, state.datasetMaxMs, true);

  state.furnaceColorSchedule = payload.furnace_color_schedule || [];
  buildScheduleIndex();
}

async function fetchSimulationData() {
  const { response, data } = await fetch("/api/optimizasyon/simulasyon/plan?limit=20000").then(async (res) => {
    let parsed = {};
    try {
      parsed = await res.json();
    } catch (_err) {
      parsed = {};
    }
    return { response: res, data: parsed };
  });

  if (!response.ok) {
    throw new Error(data.error || "Simulasyon verisi alinamadi.");
  }
  return data;
}

function applyFiltersAndRebuild() {
  applyFilters();
  rebuildSimulation();
  updateClockDisplays();
}

function bindFilterControls() {
  factorySelectEl.addEventListener("change", () => {
    rebuildFurnaceOptions();
    rebuildLaneOptions();
    applyFiltersAndRebuild();
  });

  furnaceSelectEl.addEventListener("change", () => {
    rebuildLaneOptions();
    applyFiltersAndRebuild();
  });

  laneSelectEl.addEventListener("change", () => {
    applyFiltersAndRebuild();
  });

  selectAllFactoryBtn.addEventListener("click", () => {
    selectAllOptions(factorySelectEl);
    rebuildFurnaceOptions();
    rebuildLaneOptions();
    applyFiltersAndRebuild();
  });

  selectAllFurnaceBtn.addEventListener("click", () => {
    selectAllOptions(furnaceSelectEl);
    rebuildLaneOptions();
    applyFiltersAndRebuild();
  });

  selectAllLaneBtn.addEventListener("click", () => {
    selectAllOptions(laneSelectEl);
    applyFiltersAndRebuild();
  });
}

function seekSimulation(nextMs) {
  state.currentMs = clampMs(nextMs, state.minMs, state.maxMs);
  state.flowMs = state.currentMs;
  updateLaneVisualStates();
  updateJobActors();
  updateClockDisplays();
  updateLanePanel();
}

function setPlaying(nextPlaying) {
  state.playing = nextPlaying;
  setStatus(state.playing);
  updatePlayButton();
}

function bindPlaybackControls() {
  playBtn.addEventListener("click", () => {
    setPlaying(!state.playing);
  });

  resetBtn.addEventListener("click", () => {
    seekSimulation(state.minMs);
  });

  stepBackBtn.addEventListener("click", () => {
    setPlaying(false);
    seekSimulation(state.currentMs - DAY_MS);
  });

  stepForwardBtn.addEventListener("click", () => {
    setPlaying(false);
    seekSimulation(state.currentMs + DAY_MS);
  });

  applyWindowBtn.addEventListener("click", () => {
    setPlaying(false);
    applyWindowInputs(true);
    applyFiltersAndRebuild();
  });

  resetWindowBtn.addEventListener("click", () => {
    setPlaying(false);
    setSimulationWindow(state.datasetMinMs, state.datasetMaxMs, true);
    applyFiltersAndRebuild();
  });

  timelineRangeEl.addEventListener("input", () => {
    state.timelineDragging = true;
    setPlaying(false);
    seekSimulation(mapTimelineValueToMs(timelineRangeEl.value));
  });
  timelineRangeEl.addEventListener("change", () => {
    state.timelineDragging = false;
  });
  timelineRangeEl.addEventListener("pointerup", () => {
    state.timelineDragging = false;
  });
  timelineRangeEl.addEventListener("blur", () => {
    state.timelineDragging = false;
  });

  fitViewBtn.addEventListener("click", () => {
    setCameraPreset("fit");
  });
  topViewBtn.addEventListener("click", () => {
    setCameraPreset("top");
  });
  lineViewBtn.addEventListener("click", () => {
    setCameraPreset("line");
  });
  droneFlyBtn?.addEventListener("click", () => {
    if (state.droneCinematic?.active) {
      stopDroneCinematic(true);
      return;
    }
    startDroneCinematic();
  });

  speedRange.addEventListener("input", () => {
    state.speedMultiplier = Number(speedRange.value || 1);
    updateSpeedLabel();
  });

  window.addEventListener("keydown", (event) => {
    const target = event.target;
    const tagName = target && "tagName" in target ? String(target.tagName).toLowerCase() : "";
    const isTyping = tagName === "input" || tagName === "textarea" || tagName === "select";
    if (isTyping) {
      return;
    }
    if (event.code === "Space") {
      event.preventDefault();
      setPlaying(!state.playing);
    } else if (event.code === "ArrowLeft") {
      event.preventDefault();
      setPlaying(false);
      seekSimulation(state.currentMs - DAY_MS);
    } else if (event.code === "ArrowRight") {
      event.preventDefault();
      setPlaying(false);
      seekSimulation(state.currentMs + DAY_MS);
    }
  });
}

function initializeFilterDefaults() {
  buildFactoryOptions();
  rebuildFurnaceOptions();
  rebuildLaneOptions();
  applyFilters();
}

async function bootstrap() {
  setStatus(true);
  updatePlayButton();
  updateDroneButtonLabel();
  updateSpeedLabel();
  bindLayoutControls();

  bindPlaybackControls();
  bindFilterControls();

  try {
    const payload = await fetchSimulationData();
    parsePayload(payload);
    initializeFilterDefaults();
    initThree();
    bindCameraNudgeControls();
    rebuildSimulation();
    updateClockDisplays();
    animate();
  } catch (err) {
    const message = err instanceof Error ? err.message : "Simulasyon baslatilamadi.";
    showError(message);
    statClockEl.textContent = "-";
    clockBadgeEl.textContent = "-";
  }
}

bootstrap();

window.addEventListener("beforeunload", () => {
  if (animationFrameId !== null) {
    cancelAnimationFrame(animationFrameId);
  }
  if (resizeObserver) {
    resizeObserver.disconnect();
  }
});
