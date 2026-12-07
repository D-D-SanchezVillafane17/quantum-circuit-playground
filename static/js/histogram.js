// Histograma SVG: probabilidad teórica (serie 1) y frecuencia medida (serie 2).

import { fmtPercent, html, svg } from "./format.js";

const MARGIN = { top: 16, right: 12, bottom: 34, left: 44 };
const HEIGHT = 280;
const GAP = 2; // separación de superficie entre barras adyacentes

/** Barra con esquinas superiores redondeadas (4px) anclada a la línea base. */
function barPath(x, y, w, h, r = 4) {
  if (h <= 0 || w <= 0) return "";
  const rr = Math.min(r, w / 2, h);
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
}

export class Histogram {
  constructor(root, legend, tooltip) {
    this.root = root;
    this.legend = legend;
    this.tooltip = tooltip;
    this.data = null;
    new ResizeObserver(() => this.data && this.render(this.data)).observe(root);
    root.addEventListener("pointerleave", () => this.#hideTip());
  }

  /** @param {{labels: string[], probs: number[], measurement?: {shots:number, counts:Record<string,number>}|null}} data */
  render(data) {
    this.data = data;
    const { labels, probs, measurement } = data;
    const width = Math.max(260, this.root.clientWidth || 520);
    const plotW = width - MARGIN.left - MARGIN.right;
    const plotH = HEIGHT - MARGIN.top - MARGIN.bottom;
    const root = this.root;
    root.replaceChildren();
    root.setAttribute("viewBox", `0 0 ${width} ${HEIGHT}`);

    const freqs = measurement ? labels.map((l) => (measurement.counts[l] ?? 0) / measurement.shots) : null;
    const yMax = 1;
    const yScale = (v) => MARGIN.top + plotH * (1 - v / yMax);

    // Leyenda: solo con dos series
    this.legend.replaceChildren(
      ...(freqs
        ? [
            html("span", { class: "legend-item" }, [html("span", { class: "legend-swatch theory" }), "Probabilidad teórica |α|²"]),
            html("span", { class: "legend-item" }, [
              html("span", { class: "legend-swatch measured" }),
              `Frecuencia medida (${measurement.shots.toLocaleString("es")} disparos)`,
            ]),
          ]
        : [html("span", {}, "Probabilidad teórica |α|² de cada resultado")]),
    );

    // Rejilla recesiva
    for (const tick of [0, 0.25, 0.5, 0.75, 1]) {
      const y = yScale(tick);
      root.append(
        svg("line", { class: tick === 0 ? "baseline" : "grid-line", x1: MARGIN.left, x2: width - MARGIN.right, y1: y, y2: y }),
        svg("text", { class: "axis-text", x: MARGIN.left - 8, y: y + 4, "text-anchor": "end" }, `${tick * 100}%`),
      );
    }

    const n = labels.length;
    const band = plotW / n;
    const groupW = Math.min(band * 0.72, 64);
    const series = freqs ? 2 : 1;
    const barW = (groupW - GAP * (series - 1)) / series;
    const showTickLabel = band >= 30;
    const best = probs.indexOf(Math.max(...probs));

    labels.forEach((label, i) => {
      const gx = MARGIN.left + i * band + (band - groupW) / 2;
      const values = freqs ? [probs[i], freqs[i]] : [probs[i]];
      values.forEach((v, k) => {
        const h = plotH * (v / yMax);
        const d = barPath(gx + k * (barW + GAP), yScale(v), barW, h);
        if (d) root.append(svg("path", { class: k === 0 ? "bar-theory" : "bar-measured", d }));
      });
      // Etiqueta directa selectiva: solo el resultado más probable
      if (i === best && probs[i] > 0) {
        root.append(
          svg("text", { class: "value-label", x: gx + barW / 2, y: yScale(probs[i]) - 5 }, fmtPercent(probs[i])),
        );
      }
      if (showTickLabel || i % Math.ceil(30 / band) === 0) {
        root.append(
          svg("text", { class: "axis-text", x: MARGIN.left + i * band + band / 2, y: HEIGHT - 12, "text-anchor": "middle" }, `|${label}⟩`),
        );
      }
      // Zona de interacción mayor que la marca
      const hit = svg("rect", {
        class: "hit",
        x: MARGIN.left + i * band,
        y: MARGIN.top,
        width: band,
        height: plotH,
        tabindex: 0,
        "aria-label": this.#describe(i),
      });
      hit.addEventListener("pointerenter", (e) => this.#showTip(i, e, hit));
      hit.addEventListener("pointermove", (e) => this.#moveTip(e));
      hit.addEventListener("focus", () => this.#showTip(i, null, hit));
      hit.addEventListener("blur", () => this.#hideTip());
      root.append(hit);
    });

    root.setAttribute(
      "aria-label",
      `Histograma de probabilidades: ${labels.map((l, i) => `|${l}⟩ ${fmtPercent(probs[i])}`).join(", ")}`,
    );
  }

  #describe(i) {
    const { labels, probs, measurement } = this.data;
    let text = `|${labels[i]}⟩: probabilidad ${fmtPercent(probs[i], 2)}`;
    if (measurement) {
      const c = measurement.counts[labels[i]] ?? 0;
      text += `, medido ${c} de ${measurement.shots} (${fmtPercent(c / measurement.shots, 2)})`;
    }
    return text;
  }

  #showTip(i, event, hit) {
    const { labels, probs, measurement } = this.data;
    this.root.querySelectorAll(".hit.active").forEach((el) => el.classList.remove("active"));
    hit.classList.add("active");
    const rows = [
      html("strong", {}, `|${labels[i]}⟩`),
      html("div", { class: "row" }, [html("span", { class: "legend-swatch theory" }), "Teórica ", html("b", {}, fmtPercent(probs[i], 2))]),
    ];
    if (measurement) {
      const c = measurement.counts[labels[i]] ?? 0;
      rows.push(
        html("div", { class: "row" }, [
          html("span", { class: "legend-swatch measured" }),
          "Medida ",
          html("b", {}, `${fmtPercent(c / measurement.shots, 2)}`),
          ` (${c.toLocaleString("es")}/${measurement.shots.toLocaleString("es")})`,
        ]),
      );
    }
    this.tooltip.replaceChildren(...rows);
    this.tooltip.hidden = false;
    if (event) this.#moveTip(event);
    else {
      const box = hit.getBoundingClientRect();
      this.#place(box.left + box.width / 2, box.top + 20);
    }
  }

  #moveTip(event) {
    this.#place(event.clientX, event.clientY);
  }

  #place(clientX, clientY) {
    const wrap = this.root.parentElement.getBoundingClientRect();
    const tip = this.tooltip;
    let left = clientX - wrap.left + 14;
    const top = clientY - wrap.top - 10;
    if (left + tip.offsetWidth > wrap.width) left = clientX - wrap.left - tip.offsetWidth - 14;
    tip.style.left = `${Math.max(0, left)}px`;
    tip.style.top = `${Math.max(0, top)}px`;
  }

  #hideTip() {
    this.tooltip.hidden = true;
    this.root.querySelectorAll(".hit.active").forEach((el) => el.classList.remove("active"));
  }
}
