// Utilidades de formato y creación de nodos SVG/DOM.

const SVG_NS = "http://www.w3.org/2000/svg";

/** Crea un elemento SVG con atributos e hijos. */
export function svg(tag, attrs = {}, children = []) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value !== undefined && value !== null && value !== false) el.setAttribute(key, String(value));
  }
  for (const child of [].concat(children)) {
    if (child == null) continue;
    el.append(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return el;
}

/** Crea un elemento HTML con propiedades/atributos e hijos (sin innerHTML). */
export function html(tag, attrs = {}, children = []) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "dataset") Object.assign(el.dataset, value);
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, String(value));
  }
  for (const child of [].concat(children)) {
    if (child == null) continue;
    el.append(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return el;
}

const clean = (x, digits) => {
  const r = Number(x.toFixed(digits));
  return Object.is(r, -0) || Math.abs(r) < 10 ** -digits / 2 ? 0 : r;
};

export function fmtNumber(x, digits = 3) {
  return String(clean(x, digits));
}

/** Número complejo compacto: 0.707, -0.5i, 0.5+0.5i */
export function fmtComplex(re, im, digits = 3) {
  const r = clean(re, digits);
  const i = clean(im, digits);
  if (i === 0) return String(r);
  if (r === 0) return `${i}i`;
  return `${r} ${i < 0 ? "−" : "+"} ${Math.abs(i)}i`;
}

export const toDegrees = (rad) => (rad * 180) / Math.PI;
export const toRadians = (deg) => (deg * Math.PI) / 180;

export function fmtAngleDeg(rad, digits = 1) {
  return `${fmtNumber(toDegrees(rad), digits)}°`;
}

/** θ legible: múltiplos simples de π cuando aplica. */
export function fmtTheta(rad) {
  const ratio = rad / Math.PI;
  const fractions = [
    [1, "π"], [-1, "−π"], [0.5, "π/2"], [-0.5, "−π/2"], [0.25, "π/4"], [-0.25, "−π/4"],
    [1 / 3, "π/3"], [-1 / 3, "−π/3"], [2, "2π"], [-2, "−2π"], [1.5, "3π/2"], [-1.5, "−3π/2"],
    [2 / 3, "2π/3"], [1 / 6, "π/6"], [-1 / 6, "−π/6"], [0.75, "3π/4"],
  ];
  for (const [value, label] of fractions) {
    if (Math.abs(ratio - value) < 1e-9) return label;
  }
  return fmtAngleDeg(rad, 0);
}

export function fmtPercent(p, digits = 1) {
  return `${(p * 100).toFixed(digits)}%`;
}
