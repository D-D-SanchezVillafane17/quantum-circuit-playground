// Punto de entrada del frontend: conecta el modelo, las vistas y la API.

import { api } from "./js/api.js";
import { BlochPanel } from "./js/bloch.js";
import { Circuit, GATES, MAX_STEPS, isRotation } from "./js/circuit.js";
import { CircuitView } from "./js/circuitView.js";
import { html, toRadians } from "./js/format.js";
import { Histogram } from "./js/histogram.js";
import { renderStateTable } from "./js/stateTable.js";

const STORAGE_KEY = "qcp.circuit.v1";
const $ = (id) => document.getElementById(id);

const els = {
  status: $("api-status"),
  presetList: $("preset-list"),
  explanation: $("preset-explanation"),
  explanationTitle: $("explanation-title"),
  explanationExpected: $("explanation-expected"),
  explanationText: $("explanation-text"),
  numQubits: $("num-qubits"),
  numSteps: $("num-steps"),
  clear: $("clear-circuit"),
  palette: $("gate-palette"),
  thetaControl: $("theta-control"),
  thetaRange: $("theta-range"),
  thetaInput: $("theta-input"),
  circuitSvg: $("circuit"),
  hint: $("circuit-hint"),
  dirac: $("dirac"),
  error: $("sim-error"),
  measureForm: $("measure-form"),
  measureBtn: $("measure-btn"),
  shots: $("shots"),
  seed: $("seed"),
  collapse: $("collapse-info"),
  histogram: $("histogram"),
  legend: $("hist-legend"),
  tooltip: $("hist-tooltip"),
  blochGrid: $("bloch-grid"),
  resetView: $("reset-view"),
  hideZero: $("hide-zero"),
  ampsBody: $("amps-body"),
};

const state = {
  lastResult: null,
  measurement: null,
  activePreset: null,
  controller: null,
  debounce: 0,
  presets: [],
};

const circuit = new Circuit(2, 8);
const view = new CircuitView(els.circuitSvg, circuit, { onHint: (msg) => (els.hint.textContent = msg) });
const histogram = new Histogram(els.histogram, els.legend, els.tooltip);
const bloch = new BlochPanel(els.blochGrid);

// ---------------------------------------------------------------- Paleta

function buildPalette() {
  const buttons = [];
  let prevFamily = null;
  for (const [name, meta] of Object.entries(GATES)) {
    if (prevFamily && meta.family !== prevFamily) buttons.push(html("span", { class: "palette-sep", "aria-hidden": "true" }));
    prevFamily = meta.family;
    buttons.push(
      html("button", {
        type: "button",
        class: "gate-btn",
        role: "radio",
        "aria-checked": "false",
        title: meta.title,
        dataset: { gate: name, family: meta.family },
      }, meta.label),
    );
  }
  buttons.push(html("span", { class: "palette-sep", "aria-hidden": "true" }));
  buttons.push(
    html("button", { type: "button", class: "gate-btn", role: "radio", "aria-checked": "false", title: "Borrar puertas", dataset: { gate: "ERASE", family: "erase" } }, "⌫"),
  );
  els.palette.replaceChildren(...buttons);
  els.palette.addEventListener("click", (e) => {
    const btn = e.target.closest(".gate-btn");
    if (btn) selectTool(btn.dataset.gate);
  });
}

function selectTool(tool) {
  for (const btn of els.palette.querySelectorAll(".gate-btn")) {
    btn.setAttribute("aria-checked", String(btn.dataset.gate === tool));
  }
  els.thetaControl.classList.toggle("inactive", !isRotation(tool));
  view.setTool(tool);
}

function setTheta(deg, source) {
  const value = Math.max(-720, Math.min(720, Number(deg)));
  if (!Number.isFinite(value)) return;
  if (source !== "input") els.thetaInput.value = String(value);
  if (source !== "range") els.thetaRange.value = String(Math.max(-360, Math.min(360, value)));
  view.setTheta(toRadians(value));
}

// ---------------------------------------------------------------- Simulación

function scheduleSimulation() {
  clearTimeout(state.debounce);
  state.debounce = setTimeout(() => simulate(), 90);
}

async function simulate({ shots = 0, seed = null } = {}) {
  state.controller?.abort();
  const controller = new AbortController();
  state.controller = controller;
  try {
    const result = await api.simulate(circuit.toJSON(), { shots, seed, signal: controller.signal });
    els.error.hidden = true;
    state.lastResult = result;
    if (shots > 0) state.measurement = result.measurement;
    renderResult();
    return result;
  } catch (err) {
    if (err.name === "AbortError") return null;
    els.error.textContent = `Error de simulación: ${err.message}`;
    els.error.hidden = false;
    return null;
  }
}

function renderResult() {
  const result = state.lastResult;
  if (!result) return;
  els.dirac.textContent = `|ψ⟩ = ${result.dirac}`;
  histogram.render({
    labels: result.amplitudes.map((a) => a.basis),
    probs: result.amplitudes.map((a) => a.probability),
    measurement: state.measurement,
  });
  renderStateTable(els.ampsBody, result.amplitudes, { hideZero: els.hideZero.checked });
  bloch.update(result.bloch);
  renderCollapse();
}

function renderCollapse() {
  const m = state.measurement;
  els.collapse.hidden = !m;
  if (!m) return;
  els.collapse.replaceChildren(
    "Último disparo: se observó ",
    html("code", {}, m.last_outcome),
    ". El estado colapsa a ",
    html("code", {}, m.collapsed_state),
    " — la superposición se destruye y una nueva medición daría el mismo resultado con probabilidad 1.",
  );
}

// ---------------------------------------------------------------- Presets

async function loadPresets() {
  try {
    state.presets = await api.presets();
  } catch (err) {
    els.presetList.replaceChildren(html("p", { class: "error" }, `No se pudieron cargar: ${err.message}`));
    return;
  }
  els.presetList.replaceChildren(
    ...state.presets.map((p) =>
      html(
        "button",
        { type: "button", class: "preset", role: "listitem", "aria-pressed": "false", dataset: { id: p.id }, onclick: () => applyPreset(p) },
        [html("strong", {}, p.name), html("span", {}, p.summary)],
      ),
    ),
  );
}

function applyPreset(preset) {
  loadingPreset = true;
  circuit.load(preset.circuit);
  loadingPreset = false;
  state.activePreset = preset.id;
  syncControls();
  showExplanation(preset);
  history.replaceState(null, "", `#preset=${encodeURIComponent(preset.id)}`);
  for (const btn of els.presetList.querySelectorAll(".preset")) {
    btn.setAttribute("aria-pressed", String(btn.dataset.id === preset.id));
  }
}

function showExplanation(preset) {
  els.explanation.hidden = !preset;
  if (!preset) return;
  els.explanationTitle.textContent = preset.name;
  els.explanationExpected.textContent = preset.expected_state;
  els.explanationText.textContent = preset.explanation;
}

function clearPresetSelection() {
  if (!state.activePreset) return;
  state.activePreset = null;
  if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  for (const btn of els.presetList.querySelectorAll(".preset")) btn.setAttribute("aria-pressed", "false");
}

// ---------------------------------------------------------------- Estado del circuito

function syncControls() {
  els.numQubits.value = String(circuit.numQubits);
  els.numSteps.value = String(circuit.numSteps);
}

function persist() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(circuit.toJSON()));
  } catch {
    /* almacenamiento no disponible */
  }
}

function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
    if (saved && Array.isArray(saved.operations)) circuit.load(saved);
  } catch {
    localStorage.removeItem(STORAGE_KEY);
  }
}

let loadingPreset = false;
circuit.addEventListener("change", () => {
  state.measurement = null; // los conteos anteriores ya no corresponden al circuito
  if (!loadingPreset) clearPresetSelection();
  persist();
  scheduleSimulation();
});

// ---------------------------------------------------------------- Eventos de UI

els.numQubits.addEventListener("change", () => circuit.setNumQubits(Number(els.numQubits.value)));
els.numSteps.addEventListener("change", () => {
  const n = Math.round(Number(els.numSteps.value));
  circuit.setNumSteps(Number.isFinite(n) ? n : 8);
  els.numSteps.value = String(circuit.numSteps);
});
els.numSteps.max = String(MAX_STEPS);
els.clear.addEventListener("click", () => circuit.clear());
els.thetaRange.addEventListener("input", () => setTheta(els.thetaRange.value, "range"));
els.thetaInput.addEventListener("input", () => setTheta(els.thetaInput.value, "input"));
els.hideZero.addEventListener("change", renderResult);
els.resetView.addEventListener("click", () => bloch.resetView());
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") view.cancelPending();
});

els.measureForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const shots = Math.round(Number(els.shots.value));
  if (!Number.isFinite(shots) || shots < 1 || shots > 100000) {
    els.error.textContent = "El número de disparos debe estar entre 1 y 100 000.";
    els.error.hidden = false;
    return;
  }
  const seedText = els.seed.value.trim();
  const seed = seedText === "" ? null : Math.round(Number(seedText));
  els.measureBtn.disabled = true;
  clearTimeout(state.debounce);
  try {
    await simulate({ shots, seed });
  } finally {
    els.measureBtn.disabled = false;
  }
});

async function checkHealth() {
  const text = els.status.querySelector(".status-text");
  try {
    const health = await api.health();
    els.status.className = "status ok";
    text.textContent = `API v${health.version} · máx. ${health.max_qubits} qubits / ${health.max_steps} pasos`;
  } catch {
    els.status.className = "status error";
    text.textContent = "API no disponible";
  }
}

// ---------------------------------------------------------------- Arranque

buildPalette();
selectTool("H");
setTheta(90);
checkHealth();
loadingPreset = true;
restore();
loadingPreset = false;
syncControls();
await loadPresets();
const linked = new URLSearchParams(location.hash.slice(1)).get("preset");
const linkedPreset = state.presets.find((p) => p.id === linked);
if (linkedPreset) applyPreset(linkedPreset);
scheduleSimulation();
