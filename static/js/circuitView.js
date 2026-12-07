// Editor visual del circuito en SVG.

import { GATES, isRotation } from "./circuit.js";
import { fmtTheta, svg } from "./format.js";

const LEFT = 84;
const TOP = 30;
const COL = 58;
const ROW = 60;
const BOX = 42;

const wireY = (q) => TOP + q * ROW + ROW / 2;
const colX = (s) => LEFT + s * COL + COL / 2;

export class CircuitView {
  /**
   * @param {SVGSVGElement} root
   * @param {import("./circuit.js").Circuit} circuit
   * @param {{onHint?: (msg: string) => void}} options
   */
  constructor(root, circuit, { onHint = () => {} } = {}) {
    this.root = root;
    this.circuit = circuit;
    this.onHint = onHint;
    this.tool = "H";
    this.theta = Math.PI / 2;
    this.pending = null; // {step, qubit} para puertas de 2 qubits

    root.addEventListener("click", (e) => this.#onActivate(e));
    root.addEventListener("contextmenu", (e) => {
      const cell = e.target.closest?.(".cell");
      if (!cell) return;
      e.preventDefault();
      this.circuit.remove(Number(cell.dataset.step), Number(cell.dataset.qubit));
    });
    root.addEventListener("keydown", (e) => this.#onKey(e));
    circuit.addEventListener("change", () => {
      if (this.pending && (this.pending.step >= circuit.numSteps || this.pending.qubit >= circuit.numQubits)) {
        this.pending = null;
      }
      this.render();
    });
    this.render();
  }

  setTool(tool) {
    this.tool = tool;
    this.cancelPending();
    const meta = GATES[tool];
    if (tool === "ERASE") this.onHint("Goma: haz clic en una puerta para eliminarla.");
    else if (meta?.arity === 2) this.onHint(`${tool}: haz clic en el ${tool === "CNOT" ? "qubit de control" : "primer qubit"}.`);
    else this.onHint(`${meta.title}. Haz clic en una celda para colocarla.`);
  }

  setTheta(theta) {
    this.theta = theta;
  }

  cancelPending() {
    if (this.pending) {
      this.pending = null;
      this.render();
    }
  }

  #onKey(e) {
    const cell = e.target.closest?.(".cell");
    if (e.key === "Escape") {
      this.cancelPending();
      return;
    }
    if (!cell) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      this.#activate(Number(cell.dataset.step), Number(cell.dataset.qubit));
    } else if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      this.circuit.remove(Number(cell.dataset.step), Number(cell.dataset.qubit));
    } else if (e.key.startsWith("Arrow")) {
      e.preventDefault();
      let step = Number(cell.dataset.step);
      let qubit = Number(cell.dataset.qubit);
      if (e.key === "ArrowLeft") step = Math.max(0, step - 1);
      if (e.key === "ArrowRight") step = Math.min(this.circuit.numSteps - 1, step + 1);
      if (e.key === "ArrowUp") qubit = Math.max(0, qubit - 1);
      if (e.key === "ArrowDown") qubit = Math.min(this.circuit.numQubits - 1, qubit + 1);
      this.root.querySelector(`.cell[data-step="${step}"][data-qubit="${qubit}"]`)?.focus();
    }
  }

  #onActivate(e) {
    const cell = e.target.closest?.(".cell");
    if (cell) this.#activate(Number(cell.dataset.step), Number(cell.dataset.qubit));
  }

  #activate(step, qubit) {
    const { circuit, tool } = this;
    const meta = GATES[tool];

    if (this.pending) {
      const p = this.pending;
      if (p.step === step && p.qubit !== qubit) {
        this.pending = null;
        circuit.place({ gate: tool, qubits: [p.qubit, qubit], step });
        this.onHint(
          tool === "CNOT"
            ? `CNOT colocada: control q${p.qubit} → target q${qubit} (paso ${step + 1}).`
            : `SWAP colocado entre q${p.qubit} y q${qubit} (paso ${step + 1}).`,
        );
        return;
      }
      if (p.step === step && p.qubit === qubit) {
        this.pending = null;
        this.onHint("Colocación cancelada.");
        this.render();
        return;
      }
      // Clic en otra columna: reinicia la selección allí.
    }

    const existing = circuit.opAt(step, qubit);
    if (tool === "ERASE") {
      circuit.remove(step, qubit);
      return;
    }
    if (meta.arity === 2) {
      if (circuit.numQubits < 2) {
        this.onHint(`${tool} requiere al menos 2 qubits.`);
        return;
      }
      this.pending = { step, qubit };
      this.onHint(
        tool === "CNOT"
          ? `Control en q${qubit}. Ahora elige el target en el paso ${step + 1} (Esc para cancelar).`
          : `Primer qubit q${qubit}. Ahora elige el segundo en el paso ${step + 1} (Esc para cancelar).`,
      );
      this.render();
      return;
    }
    const sameGate =
      existing &&
      existing.gate === tool &&
      existing.qubits.length === 1 &&
      (!isRotation(tool) || Math.abs(existing.theta - this.theta) < 1e-12);
    if (sameGate) {
      circuit.remove(step, qubit);
      return;
    }
    circuit.place({ gate: tool, qubits: [qubit], step, ...(isRotation(tool) ? { theta: this.theta } : {}) });
  }

  render() {
    const { numQubits, numSteps, operations } = this.circuit;
    const focusedKey = document.activeElement?.closest?.(".cell")?.dataset.key;
    const width = LEFT + numSteps * COL + 16;
    const height = TOP + numQubits * ROW + 8;
    const root = this.root;
    root.replaceChildren();
    root.setAttribute("viewBox", `0 0 ${width} ${height}`);
    root.setAttribute("width", width);
    root.setAttribute("height", height);

    // Números de paso
    for (let s = 0; s < numSteps; s++) {
      root.append(svg("text", { class: "step-label", x: colX(s), y: 18 }, String(s + 1)));
    }
    // Cables y etiquetas
    for (let q = 0; q < numQubits; q++) {
      const y = wireY(q);
      root.append(
        svg("text", { class: "qubit-label", x: 12, y: y + 5 }, `q${q}`),
        svg("text", { class: "ket-label", x: 42, y: y + 5 }, "|0⟩"),
        svg("line", { class: "wire", x1: LEFT - 6, y1: y, x2: width - 10, y2: y }),
      );
    }

    // Puertas
    const gates = svg("g", { class: "gates" });
    for (const op of operations) gates.append(this.#drawGate(op));
    root.append(gates);

    // Celdas interactivas (encima, transparentes)
    const cells = svg("g", { class: "cells" });
    for (let s = 0; s < numSteps; s++) {
      for (let q = 0; q < numQubits; q++) {
        const op = this.circuit.opAt(s, q);
        const isPending = this.pending && this.pending.step === s && this.pending.qubit === q;
        const isPendingCol = this.pending && this.pending.step === s && !isPending;
        const desc = op ? describeOp(op, q) : "vacío";
        const cell = svg("rect", {
          class: `cell${isPending ? " pending" : ""}${isPendingCol ? " pending-target" : ""}`,
          x: LEFT + s * COL + 2,
          y: TOP + q * ROW + 2,
          width: COL - 4,
          height: ROW - 4,
          rx: 8,
          tabindex: 0,
          role: "button",
          "aria-label": `q${q}, paso ${s + 1}: ${desc}`,
          "data-step": s,
          "data-qubit": q,
          "data-key": `${s}:${q}`,
        });
        cell.append(svg("title", {}, `q${q} · paso ${s + 1} — ${desc}`));
        cells.append(cell);
      }
    }
    root.append(cells);

    if (focusedKey) root.querySelector(`.cell[data-key="${focusedKey}"]`)?.focus();
  }

  #drawGate(op) {
    const x = colX(op.step);
    const g = svg("g", { class: "gate" });

    if (op.gate === "CNOT") {
      const [c, t] = op.qubits;
      const yc = wireY(c);
      const yt = wireY(t);
      const r = 13;
      g.append(
        svg("line", { class: "link", x1: x, y1: yc, x2: x, y2: yt + (yt > yc ? r : -r) }),
        svg("circle", { class: "control-dot", cx: x, cy: yc, r: 6 }),
        svg("circle", { class: "target-ring", cx: x, cy: yt, r }),
        svg("line", { class: "target-cross", x1: x - r, y1: yt, x2: x + r, y2: yt }),
        svg("line", { class: "target-cross", x1: x, y1: yt - r, x2: x, y2: yt + r }),
      );
      return g;
    }

    if (op.gate === "SWAP") {
      const [a, b] = op.qubits;
      g.append(svg("line", { class: "link", x1: x, y1: wireY(a), x2: x, y2: wireY(b) }));
      for (const q of [a, b]) {
        const y = wireY(q);
        const d = 8;
        g.append(
          svg("line", { class: "swap-x", x1: x - d, y1: y - d, x2: x + d, y2: y + d }),
          svg("line", { class: "swap-x", x1: x - d, y1: y + d, x2: x + d, y2: y - d }),
        );
      }
      return g;
    }

    const y = wireY(op.qubits[0]);
    const meta = GATES[op.gate];
    g.append(
      svg("rect", {
        class: `gate-box ${meta.family}`,
        x: x - BOX / 2,
        y: y - BOX / 2,
        width: BOX,
        height: BOX,
        rx: 7,
      }),
    );
    if (isRotation(op.gate)) {
      g.append(
        svg("text", { class: "gate-text small", x, y: y - 6 }, op.gate),
        svg("text", { class: "gate-param", x, y: y + 14 }, fmtTheta(op.theta)),
      );
    } else {
      g.append(svg("text", { class: "gate-text", x, y }, op.gate));
    }
    return g;
  }
}

function describeOp(op, qubit) {
  if (op.gate === "CNOT") {
    return qubit === op.qubits[0] ? `control de CNOT → q${op.qubits[1]}` : `target de CNOT ← q${op.qubits[0]}`;
  }
  if (op.gate === "SWAP") {
    const other = op.qubits[0] === qubit ? op.qubits[1] : op.qubits[0];
    return `SWAP con q${other}`;
  }
  return isRotation(op.gate) ? `${op.gate}(${fmtTheta(op.theta)})` : op.gate;
}
