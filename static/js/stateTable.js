// Tabla de amplitudes (también sirve como vista tabular accesible del histograma).

import { fmtAngleDeg, fmtComplex, fmtNumber, fmtPercent, html, svg } from "./format.js";

function phaseDial(phase) {
  const r = 7;
  return svg("svg", { class: "phase-dial", viewBox: "-9 -9 18 18", "aria-hidden": "true" }, [
    svg("circle", { r }),
    svg("line", { x1: 0, y1: 0, x2: r * Math.cos(phase), y2: -r * Math.sin(phase) }),
  ]);
}

export function renderStateTable(tbody, amplitudes, { hideZero = true } = {}) {
  const rows = amplitudes
    .filter((a) => !hideZero || a.magnitude > 5e-7)
    .map((a) => {
      const fill = html("div", { class: "prob-fill" });
      fill.style.width = `${(a.probability * 100).toFixed(3)}%`;
      return html("tr", {}, [
        html("td", { class: "basis" }, `|${a.basis}⟩`),
        html("td", {}, fmtComplex(a.real, a.imag, 4)),
        html("td", {}, fmtNumber(a.magnitude, 4)),
        html("td", {}, html("span", { class: "phase-cell" }, [phaseDial(a.phase), fmtAngleDeg(a.phase)])),
        html("td", {}, html("span", { class: "prob-cell" }, [html("span", { class: "prob-track" }, fill), fmtPercent(a.probability, 2)])),
      ]);
    });
  if (!rows.length) {
    rows.push(html("tr", { class: "empty-row" }, html("td", { colspan: 5 }, "Sin amplitudes no nulas")));
  }
  tbody.replaceChildren(...rows);
}
