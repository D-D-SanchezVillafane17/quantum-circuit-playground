// Modelo del circuito: qubits, pasos y operaciones. Emite "change" al modificarse.

export const MAX_QUBITS = 4;
export const MAX_STEPS = 20;

export const GATES = {
  H: { label: "H", family: "clifford", arity: 1, title: "Hadamard: |0⟩→|+⟩, |1⟩→|−⟩" },
  X: { label: "X", family: "clifford", arity: 1, title: "Pauli-X (NOT): rotación π sobre X" },
  Y: { label: "Y", family: "clifford", arity: 1, title: "Pauli-Y: rotación π sobre Y" },
  Z: { label: "Z", family: "clifford", arity: 1, title: "Pauli-Z: invierte la fase de |1⟩" },
  S: { label: "S", family: "clifford", arity: 1, title: "Phase S: fase i en |1⟩ (√Z)" },
  T: { label: "T", family: "clifford", arity: 1, title: "T: fase e^{iπ/4} en |1⟩ (√S)" },
  RX: { label: "RX", family: "rotation", arity: 1, title: "Rotación RX(θ) = exp(−iθX/2)" },
  RY: { label: "RY", family: "rotation", arity: 1, title: "Rotación RY(θ) = exp(−iθY/2)" },
  RZ: { label: "RZ", family: "rotation", arity: 1, title: "Rotación RZ(θ) = exp(−iθZ/2)" },
  CNOT: { label: "CNOT", family: "multi", arity: 2, title: "NOT controlada: control → target (cualquier par)" },
  SWAP: { label: "SWAP", family: "multi", arity: 2, title: "Intercambia el estado de dos qubits" },
};

export const isRotation = (gate) => GATES[gate]?.family === "rotation";

const clamp = (value, lo, hi) => Math.min(hi, Math.max(lo, value));

export class Circuit extends EventTarget {
  constructor(numQubits = 2, numSteps = 8, operations = []) {
    super();
    this.numQubits = numQubits;
    this.numSteps = numSteps;
    this.operations = operations;
  }

  /** Operación que ocupa (step, qubit), si existe. */
  opAt(step, qubit) {
    return this.operations.find((op) => op.step === step && op.qubits.includes(qubit)) ?? null;
  }

  /** Coloca una operación sustituyendo las que ocupen sus celdas. */
  place(op) {
    const occupied = new Set(op.qubits);
    this.operations = this.operations.filter(
      (o) => !(o.step === op.step && o.qubits.some((q) => occupied.has(q))),
    );
    this.operations.push(op);
    this.#emit();
  }

  remove(step, qubit) {
    const before = this.operations.length;
    this.operations = this.operations.filter((o) => !(o.step === step && o.qubits.includes(qubit)));
    if (this.operations.length !== before) this.#emit();
  }

  clear() {
    this.operations = [];
    this.#emit();
  }

  setNumQubits(n) {
    this.numQubits = clamp(n, 1, MAX_QUBITS);
    this.operations = this.operations.filter((o) => o.qubits.every((q) => q < this.numQubits));
    this.#emit();
  }

  setNumSteps(n) {
    this.numSteps = clamp(n, 1, MAX_STEPS);
    this.operations = this.operations.filter((o) => o.step < this.numSteps);
    this.#emit();
  }

  load({ num_qubits, num_steps, operations }) {
    this.numQubits = clamp(num_qubits, 1, MAX_QUBITS);
    this.numSteps = clamp(num_steps, 1, MAX_STEPS);
    this.operations = operations
      .filter((o) => GATES[o.gate] && o.step < this.numSteps && o.qubits.every((q) => q < this.numQubits))
      .map((o) => ({ gate: o.gate, qubits: [...o.qubits], step: o.step, ...(isRotation(o.gate) ? { theta: o.theta } : {}) }));
    this.#emit();
  }

  toJSON() {
    return {
      num_qubits: this.numQubits,
      num_steps: this.numSteps,
      operations: [...this.operations]
        .sort((a, b) => a.step - b.step || a.qubits[0] - b.qubits[0])
        .map((o) => ({ ...o, qubits: [...o.qubits] })),
    };
  }

  #emit() {
    this.dispatchEvent(new Event("change"));
  }
}
