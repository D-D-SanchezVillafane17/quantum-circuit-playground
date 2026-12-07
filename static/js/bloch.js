// Esferas de Bloch en Canvas 2D con proyección ortográfica 3D y rotación por arrastre.

import { fmtAngleDeg, fmtNumber, html } from "./format.js";

const DEFAULT_VIEW = { yaw: -0.55, pitch: 0.38 };
const SEGMENTS = 96;

function cssVar(name, fallback) {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

/** Rota (x,y,z) de Bloch según la cámara y devuelve [pantallaX, pantallaY, profundidad]. */
function project([x, y, z], { yaw, pitch }) {
  const x1 = x * Math.cos(yaw) - y * Math.sin(yaw);
  const y1 = x * Math.sin(yaw) + y * Math.cos(yaw);
  const sy = -Math.sin(pitch) * x1 + Math.cos(pitch) * z;
  const depth = Math.cos(pitch) * x1 + Math.sin(pitch) * z;
  return [y1, sy, depth];
}

export class BlochPanel {
  constructor(container) {
    this.container = container;
    this.view = { ...DEFAULT_VIEW };
    this.spheres = [];
    this.palette = null;
    new ResizeObserver(() => this.drawAll()).observe(container);
  }

  resetView() {
    Object.assign(this.view, DEFAULT_VIEW);
    this.drawAll();
  }

  /** @param {Array<{qubit:number,x:number,y:number,z:number,r:number,theta:number,phi:number,purity:number,entropy:number}>} states */
  update(states) {
    this.palette ??= {
      wire: cssVar("--bloch-wire", "#3a4a70"),
      axis: cssVar("--bloch-axis", "#93a0bd"),
      vector: cssVar("--bloch-vector", "#e76624"),
      text: cssVar("--text-primary", "#e6ecf8"),
      muted: cssVar("--text-muted", "#66738f"),
      accent: cssVar("--accent", "#5ee7ff"),
    };
    if (this.spheres.length !== states.length) this.#build(states.length);
    states.forEach((s, i) => {
      const sphere = this.spheres[i];
      sphere.state = s;
      const entangled = s.r < 0.999;
      sphere.stats.replaceChildren(
        ...statRow("x, y, z", `${fmtNumber(s.x)}, ${fmtNumber(s.y)}, ${fmtNumber(s.z)}`),
        ...statRow("|r|", fmtNumber(s.r)),
        ...statRow("θ, φ", s.r > 1e-9 ? `${fmtAngleDeg(s.theta)}, ${fmtAngleDeg(s.phi)}` : "indefinidos"),
        ...statRow("Tr ρ²", fmtNumber(s.purity)),
        ...statRow("S(ρ)", `${fmtNumber(s.entropy)} bits`),
      );
      sphere.badge.textContent = entangled ? (s.r < 1e-6 ? "Máximamente entrelazado" : "Entrelazado (estado mixto)") : "Estado puro";
      sphere.badge.className = `badge${entangled ? " entangled" : ""}`;
      sphere.canvas.setAttribute(
        "aria-label",
        `Esfera de Bloch de q${s.qubit}: vector (${fmtNumber(s.x)}, ${fmtNumber(s.y)}, ${fmtNumber(s.z)}), longitud ${fmtNumber(s.r)}`,
      );
    });
    this.drawAll();
  }

  #build(count) {
    this.container.replaceChildren();
    this.spheres = [];
    for (let i = 0; i < count; i++) {
      const canvas = html("canvas", { role: "img", tabindex: 0 });
      const stats = html("dl", { class: "bloch-stats" });
      const badge = html("span", { class: "badge" });
      const card = html("figure", { class: "bloch-card" }, [html("h3", {}, `q${i}`), canvas, badge, stats]);
      this.container.append(card);
      this.#bindDrag(canvas);
      this.spheres.push({ canvas, stats, badge, state: null });
    }
  }

  #bindDrag(canvas) {
    let last = null;
    canvas.addEventListener("pointerdown", (e) => {
      last = [e.clientX, e.clientY];
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!last) return;
      const [lx, ly] = last;
      last = [e.clientX, e.clientY];
      this.view.yaw -= (e.clientX - lx) * 0.01;
      this.view.pitch = Math.max(-1.45, Math.min(1.45, this.view.pitch + (e.clientY - ly) * 0.01));
      this.drawAll();
    });
    const end = () => (last = null);
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
    canvas.addEventListener("keydown", (e) => {
      const step = 0.12;
      if (e.key === "ArrowLeft") this.view.yaw += step;
      else if (e.key === "ArrowRight") this.view.yaw -= step;
      else if (e.key === "ArrowUp") this.view.pitch = Math.min(1.45, this.view.pitch + step);
      else if (e.key === "ArrowDown") this.view.pitch = Math.max(-1.45, this.view.pitch - step);
      else return;
      e.preventDefault();
      this.drawAll();
    });
  }

  drawAll() {
    for (const sphere of this.spheres) if (sphere.state) this.#draw(sphere);
  }

  #draw({ canvas, state }) {
    const cssSize = canvas.clientWidth || 200;
    const dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(cssSize * dpr)) {
      canvas.width = Math.round(cssSize * dpr);
      canvas.height = Math.round(cssSize * dpr);
    }
    const ctx = canvas.getContext("2d");
    const pal = this.palette;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssSize, cssSize);

    const c = cssSize / 2;
    const R = cssSize * 0.34;
    const toScreen = (p) => {
      const [sx, sy, depth] = project(p, this.view);
      return [c + R * sx, c - R * sy, depth];
    };

    // Silueta
    const grad = ctx.createRadialGradient(c - R * 0.35, c - R * 0.4, R * 0.1, c, c, R);
    grad.addColorStop(0, "rgba(94, 231, 255, 0.10)");
    grad.addColorStop(1, "rgba(94, 231, 255, 0.02)");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(c, c, R, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = pal.wire;
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // Círculos máximos: ecuador (XY), meridianos XZ e YZ. Parte trasera discontinua.
    const circles = [
      (t) => [Math.cos(t), Math.sin(t), 0],
      (t) => [Math.cos(t), 0, Math.sin(t)],
      (t) => [0, Math.cos(t), Math.sin(t)],
    ];
    for (const [k, fn] of circles.entries()) {
      for (let i = 0; i < SEGMENTS; i++) {
        const t0 = (i / SEGMENTS) * Math.PI * 2;
        const t1 = ((i + 1) / SEGMENTS) * Math.PI * 2;
        const a = toScreen(fn(t0));
        const b = toScreen(fn(t1));
        const back = a[2] + b[2] < 0;
        if (back && i % 2) continue; // trazo discontinuo detrás
        ctx.globalAlpha = back ? 0.35 : k === 0 ? 0.9 : 0.6;
        ctx.strokeStyle = pal.wire;
        ctx.lineWidth = k === 0 ? 1.4 : 1;
        ctx.beginPath();
        ctx.moveTo(a[0], a[1]);
        ctx.lineTo(b[0], b[1]);
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;

    // Ejes y etiquetas de estados característicos
    const axes = [
      [[1, 0, 0], "x", "|+⟩"],
      [[0, 1, 0], "y", "|+i⟩"],
      [[0, 0, 1], "z", "|0⟩"],
      [[0, 0, -1], "", "|1⟩"],
      [[-1, 0, 0], "", "|−⟩"],
      [[0, -1, 0], "", "|−i⟩"],
    ];
    ctx.font = `11px ${cssVar("--font-mono", "monospace")}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const origin = toScreen([0, 0, 0]);
    for (const [dir, axisName, ket] of axes) {
      const end = toScreen(dir);
      const label = toScreen(dir.map((v) => v * 1.28));
      const back = end[2] < -0.05;
      ctx.globalAlpha = back ? 0.4 : 0.85;
      ctx.strokeStyle = pal.axis;
      ctx.lineWidth = 1;
      ctx.setLineDash(back ? [3, 3] : []);
      ctx.beginPath();
      ctx.moveTo(origin[0], origin[1]);
      ctx.lineTo(end[0], end[1]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = axisName ? pal.text : pal.muted;
      ctx.fillText(ket, label[0], label[1]);
    }
    ctx.globalAlpha = 1;

    // Vector de estado
    const v = [state.x, state.y, state.z];
    const tip = toScreen(v);
    if (state.r > 1e-6) {
      // Proyección sobre el plano XY (guía discontinua)
      const foot = toScreen([state.x, state.y, 0]);
      ctx.strokeStyle = pal.vector;
      ctx.globalAlpha = 0.45;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(origin[0], origin[1]);
      ctx.lineTo(foot[0], foot[1]);
      ctx.lineTo(tip[0], tip[1]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;

      ctx.strokeStyle = pal.vector;
      ctx.lineWidth = 2.6;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(origin[0], origin[1]);
      ctx.lineTo(tip[0], tip[1]);
      ctx.stroke();
      // Punta: anillo de superficie para separarla de los trazos de fondo
      ctx.beginPath();
      ctx.arc(tip[0], tip[1], 5.5, 0, Math.PI * 2);
      ctx.fillStyle = pal.vector;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = cssVar("--surface-1", "#0d1322");
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.arc(origin[0], origin[1], 5, 0, Math.PI * 2);
      ctx.fillStyle = pal.vector;
      ctx.fill();
    }
  }
}

function statRow(term, value) {
  return [html("dt", {}, term), html("dd", {}, value)];
}
