"""Circuitos predefinidos con una breve explicación física."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from app.quantum.engine import Operation


@dataclass(frozen=True, slots=True)
class Preset:
    id: str
    name: str
    summary: str
    explanation: str
    expected_state: str
    num_qubits: int
    num_steps: int
    operations: tuple[Operation, ...] = field(default_factory=tuple)


def _op(gate: str, *qubits: int, step: int, theta: float | None = None) -> Operation:
    return Operation(gate=gate, qubits=tuple(qubits), step=step, theta=theta)


#: Ángulo con el que se prepara el estado "mensaje" en la teleportación.
TELEPORT_THETA = math.pi / 3

PRESETS: tuple[Preset, ...] = (
    Preset(
        id="uniform-superposition",
        name="Superposición uniforme",
        summary="Hadamard en cada qubit: todos los resultados equiprobables.",
        explanation=(
            "La puerta Hadamard lleva |0⟩ a |+⟩ = (|0⟩ + |1⟩)/√2. Aplicada a cada uno de los n "
            "qubits produce H⊗ⁿ|0…0⟩ = (1/√2ⁿ) Σₓ|x⟩: una superposición de los 2ⁿ estados de la "
            "base con idéntica amplitud. Es el punto de partida de algoritmos como Deutsch-Jozsa o "
            "Grover. Es un estado producto (sin entrelazamiento): cada vector de Bloch apunta a +X "
            "y tiene longitud 1."
        ),
        expected_state="(|000⟩ + |001⟩ + … + |111⟩)/√8",
        num_qubits=3,
        num_steps=4,
        operations=(_op("H", 0, step=0), _op("H", 1, step=0), _op("H", 2, step=0)),
    ),
    Preset(
        id="bell-phi-plus",
        name="Estado de Bell |Φ+⟩",
        summary="H + CNOT: entrelazamiento máximo de dos qubits.",
        explanation=(
            "H crea (|0⟩ + |1⟩)/√2 en q0 y la CNOT copia esa información de base en q1, dando "
            "|Φ+⟩ = (|00⟩ + |11⟩)/√2. Las mediciones de ambos qubits están perfectamente "
            "correlacionadas aunque cada uno, por separado, es aleatorio al 50 %. La matriz de "
            "densidad reducida de cada qubit es I/2 (estado máximamente mezclado): su vector de "
            "Bloch se reduce al centro de la esfera y su entropía es 1 bit."
        ),
        expected_state="(|00⟩ + |11⟩)/√2",
        num_qubits=2,
        num_steps=4,
        operations=(_op("H", 0, step=0), _op("CNOT", 0, 1, step=1)),
    ),
    Preset(
        id="ghz",
        name="Estado GHZ (3 qubits)",
        summary="Entrelazamiento genuino tripartito.",
        explanation=(
            "Generaliza el estado de Bell: H en q0 y una cascada de CNOT producen "
            "|GHZ⟩ = (|000⟩ + |111⟩)/√2. Basta medir un qubit para fijar el valor de los otros dos. "
            "Es frágil: perder un solo qubit destruye todo el entrelazamiento restante. Cada qubit "
            "individual aparece en el centro de la esfera de Bloch."
        ),
        expected_state="(|000⟩ + |111⟩)/√2",
        num_qubits=3,
        num_steps=4,
        operations=(_op("H", 0, step=0), _op("CNOT", 0, 1, step=1), _op("CNOT", 1, 2, step=2)),
    ),
    Preset(
        id="teleportation",
        name="Teleportación cuántica",
        summary="Transfiere el estado de q0 a q2 usando un par de Bell.",
        explanation=(
            "q0 contiene el mensaje |ψ⟩ = RY(π/3)|0⟩. Pasos 2-3: se crea un par de Bell entre q1 "
            "(Alice) y q2 (Bob). Pasos 4-5: Alice aplica CNOT(q0→q1) y H(q0), lo que equivale a "
            "medir en la base de Bell. En lugar de medir y enviar dos bits clásicos, se usa el "
            "principio de medición diferida: las correcciones de Bob se aplican como puertas "
            "controladas cuánticamente, X controlada por q1 (paso 6) y Z controlada por q0 "
            "(CZ = H·CNOT·H sobre q2, pasos 7-9). Al final la esfera de Bloch de q2 coincide con "
            "la del mensaje original y el estado global es |+⟩|+⟩|ψ⟩: q0 ya no contiene |ψ⟩, así "
            "que el estado no se copió (teorema de no clonación), se transfirió."
        ),
        expected_state="q2 = cos(π/6)|0⟩ + sin(π/6)|1⟩",
        num_qubits=3,
        num_steps=10,
        operations=(
            _op("RY", 0, step=0, theta=TELEPORT_THETA),
            _op("H", 1, step=1),
            _op("CNOT", 1, 2, step=2),
            _op("CNOT", 0, 1, step=3),
            _op("H", 0, step=4),
            _op("CNOT", 1, 2, step=5),
            _op("H", 2, step=6),
            _op("CNOT", 0, 2, step=7),
            _op("H", 2, step=8),
        ),
    ),
)

PRESETS_BY_ID: dict[str, Preset] = {preset.id: preset for preset in PRESETS}
