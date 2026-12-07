"""Motor matemático de Quantum Circuit Playground.

Implementa, solo con NumPy, todo lo necesario para simular circuitos de hasta
``MAX_QUBITS`` qubits sobre el vector de estado:

* Matrices unitarias de las puertas (H, X, Y, Z, S, T, RX, RY, RZ, CNOT, SWAP).
* Producto tensorial (``kron_all``) y expansión de puertas al espacio completo
  de ``2**n`` dimensiones (``expand_single_qubit_gate``, ``controlled_gate``...).
* Evolución eficiente del vector de estado mediante contracción tensorial
  (``apply_operation``), sin construir nunca la matriz de ``2**n x 2**n``.
* Traza parcial, matrices de densidad reducidas y coordenadas de la esfera de
  Bloch de cada qubit (válidas también para qubits entrelazados).
* Muestreo de mediciones (colapso del estado) con N disparos.

Convención de orden (big-endian): el qubit 0 es el bit MÁS significativo, es
decir, el de más a la izquierda en el ket. Para 3 qubits, ``|q0 q1 q2⟩`` y el
índice del vector es ``q0*4 + q1*2 + q2``.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import reduce

import numpy as np
from numpy.typing import NDArray

ComplexArray = NDArray[np.complex128]
RealArray = NDArray[np.float64]

MAX_QUBITS = 4
MAX_STEPS = 20
ATOL = 1e-10

# ---------------------------------------------------------------------------
# Matrices de puertas
# ---------------------------------------------------------------------------

_SQRT1_2 = 1.0 / math.sqrt(2.0)

I2: ComplexArray = np.eye(2, dtype=np.complex128)
H: ComplexArray = np.array([[1, 1], [1, -1]], dtype=np.complex128) * _SQRT1_2
X: ComplexArray = np.array([[0, 1], [1, 0]], dtype=np.complex128)
Y: ComplexArray = np.array([[0, -1j], [1j, 0]], dtype=np.complex128)
Z: ComplexArray = np.array([[1, 0], [0, -1]], dtype=np.complex128)
S: ComplexArray = np.array([[1, 0], [0, 1j]], dtype=np.complex128)
T: ComplexArray = np.array([[1, 0], [0, cmath.exp(1j * math.pi / 4)]], dtype=np.complex128)

# Proyectores |0⟩⟨0| y |1⟩⟨1| (usados para construir puertas controladas).
P0: ComplexArray = np.array([[1, 0], [0, 0]], dtype=np.complex128)
P1: ComplexArray = np.array([[0, 0], [0, 1]], dtype=np.complex128)

PAULIS: tuple[ComplexArray, ComplexArray, ComplexArray] = (X, Y, Z)


def rx(theta: float) -> ComplexArray:
    """Rotación alrededor del eje X: ``exp(-i θ X / 2)``."""
    c, s = math.cos(theta / 2), math.sin(theta / 2)
    return np.array([[c, -1j * s], [-1j * s, c]], dtype=np.complex128)


def ry(theta: float) -> ComplexArray:
    """Rotación alrededor del eje Y: ``exp(-i θ Y / 2)``."""
    c, s = math.cos(theta / 2), math.sin(theta / 2)
    return np.array([[c, -s], [s, c]], dtype=np.complex128)


def rz(theta: float) -> ComplexArray:
    """Rotación alrededor del eje Z: ``exp(-i θ Z / 2)``."""
    return np.array(
        [[cmath.exp(-1j * theta / 2), 0], [0, cmath.exp(1j * theta / 2)]],
        dtype=np.complex128,
    )


FIXED_GATES: dict[str, ComplexArray] = {"H": H, "X": X, "Y": Y, "Z": Z, "S": S, "T": T}
ROTATION_GATES = {"RX": rx, "RY": ry, "RZ": rz}
SINGLE_QUBIT_GATES = frozenset(FIXED_GATES) | frozenset(ROTATION_GATES)
TWO_QUBIT_GATES = frozenset({"CNOT", "SWAP"})
ALL_GATES = SINGLE_QUBIT_GATES | TWO_QUBIT_GATES


class CircuitError(ValueError):
    """Circuito inválido (qubits fuera de rango, puertas desconocidas, etc.)."""


def gate_matrix(name: str, theta: float | None = None) -> ComplexArray:
    """Devuelve la matriz 2x2 de una puerta de un qubit."""
    if name in FIXED_GATES:
        return FIXED_GATES[name]
    if name in ROTATION_GATES:
        if theta is None or not math.isfinite(theta):
            raise CircuitError(f"La puerta {name} requiere un ángulo θ finito")
        return ROTATION_GATES[name](theta)
    raise CircuitError(f"Puerta de un qubit desconocida: {name!r}")


def is_unitary(matrix: ComplexArray, atol: float = ATOL) -> bool:
    """Comprueba ``U† U = I``."""
    matrix = np.asarray(matrix)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1]:
        return False
    return bool(np.allclose(matrix.conj().T @ matrix, np.eye(matrix.shape[0]), atol=atol))


# ---------------------------------------------------------------------------
# Producto tensorial y operadores sobre el espacio completo
# ---------------------------------------------------------------------------


def kron_all(matrices: Iterable[ComplexArray]) -> ComplexArray:
    """Producto tensorial ``M0 ⊗ M1 ⊗ ... ⊗ Mk`` (M0 actúa sobre el qubit 0)."""
    mats = list(matrices)
    if not mats:
        return np.ones((1, 1), dtype=np.complex128)
    return reduce(np.kron, mats).astype(np.complex128, copy=False)


def _check_qubit(qubit: int, num_qubits: int) -> None:
    if not 0 <= qubit < num_qubits:
        raise CircuitError(f"Qubit {qubit} fuera de rango [0, {num_qubits - 1}]")


def expand_single_qubit_gate(gate: ComplexArray, target: int, num_qubits: int) -> ComplexArray:
    """Matriz ``2**n x 2**n`` de ``I ⊗ ... ⊗ U ⊗ ... ⊗ I`` con U en ``target``."""
    _check_qubit(target, num_qubits)
    return kron_all(gate if q == target else I2 for q in range(num_qubits))


def controlled_gate(gate: ComplexArray, control: int, target: int, num_qubits: int) -> ComplexArray:
    """Matriz completa de una puerta controlada: ``|0⟩⟨0|_c ⊗ I + |1⟩⟨1|_c ⊗ U_t``."""
    _check_qubit(control, num_qubits)
    _check_qubit(target, num_qubits)
    if control == target:
        raise CircuitError("Control y target deben ser qubits distintos")
    idle = kron_all(P0 if q == control else I2 for q in range(num_qubits))
    active = kron_all(
        P1 if q == control else gate if q == target else I2 for q in range(num_qubits)
    )
    return idle + active


def cnot_matrix(control: int, target: int, num_qubits: int) -> ComplexArray:
    """CNOT entre cualquier par de qubits (no necesariamente adyacentes)."""
    return controlled_gate(X, control, target, num_qubits)


def swap_matrix(qubit_a: int, qubit_b: int, num_qubits: int) -> ComplexArray:
    """SWAP entre dos qubits cualesquiera, como matriz de permutación."""
    _check_qubit(qubit_a, num_qubits)
    _check_qubit(qubit_b, num_qubits)
    if qubit_a == qubit_b:
        raise CircuitError("SWAP requiere dos qubits distintos")
    dim = 2**num_qubits
    shift_a = num_qubits - 1 - qubit_a
    shift_b = num_qubits - 1 - qubit_b
    matrix = np.zeros((dim, dim), dtype=np.complex128)
    for index in range(dim):
        bit_a = (index >> shift_a) & 1
        bit_b = (index >> shift_b) & 1
        swapped = index
        if bit_a != bit_b:
            swapped ^= (1 << shift_a) | (1 << shift_b)
        matrix[swapped, index] = 1
    return matrix


# ---------------------------------------------------------------------------
# Circuito
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Operation:
    """Una puerta colocada en el circuito.

    ``qubits`` es ``(target,)`` para puertas de un qubit, ``(control, target)``
    para CNOT y ``(a, b)`` para SWAP. ``step`` es la columna (0-indexada).
    """

    gate: str
    qubits: tuple[int, ...]
    step: int = 0
    theta: float | None = None


def validate_circuit(num_qubits: int, operations: Sequence[Operation], num_steps: int = MAX_STEPS) -> None:
    """Valida tamaño del circuito, aridad de puertas y colisiones por paso."""
    if not 1 <= num_qubits <= MAX_QUBITS:
        raise CircuitError(f"num_qubits debe estar entre 1 y {MAX_QUBITS}")
    if not 1 <= num_steps <= MAX_STEPS:
        raise CircuitError(f"num_steps debe estar entre 1 y {MAX_STEPS}")

    occupied: set[tuple[int, int]] = set()
    for op in operations:
        if op.gate not in ALL_GATES:
            raise CircuitError(f"Puerta desconocida: {op.gate!r}")
        expected = 2 if op.gate in TWO_QUBIT_GATES else 1
        if len(op.qubits) != expected:
            raise CircuitError(f"{op.gate} requiere {expected} qubit(s)")
        if len(set(op.qubits)) != len(op.qubits):
            raise CircuitError(f"{op.gate} requiere qubits distintos")
        for qubit in op.qubits:
            _check_qubit(qubit, num_qubits)
        if not 0 <= op.step < num_steps:
            raise CircuitError(f"Paso {op.step} fuera de rango [0, {num_steps - 1}]")
        if op.gate in ROTATION_GATES and (op.theta is None or not math.isfinite(op.theta)):
            raise CircuitError(f"La puerta {op.gate} requiere un ángulo θ finito")
        for qubit in op.qubits:
            slot = (op.step, qubit)
            if slot in occupied:
                raise CircuitError(f"El qubit {qubit} ya tiene una puerta en el paso {op.step}")
            occupied.add(slot)


def zero_state(num_qubits: int) -> ComplexArray:
    """Estado inicial ``|0...0⟩``."""
    if not 1 <= num_qubits <= MAX_QUBITS:
        raise CircuitError(f"num_qubits debe estar entre 1 y {MAX_QUBITS}")
    state = np.zeros(2**num_qubits, dtype=np.complex128)
    state[0] = 1.0
    return state


def _num_qubits_of(state: ComplexArray) -> int:
    size = state.shape[0]
    num_qubits = size.bit_length() - 1
    if size < 2 or 2**num_qubits != size:
        raise CircuitError("La longitud del vector de estado debe ser una potencia de 2")
    return num_qubits


def apply_single_qubit_gate(state: ComplexArray, gate: ComplexArray, target: int) -> ComplexArray:
    """Aplica U al qubit ``target`` contrayendo el tensor de estado (O(2**n))."""
    num_qubits = _num_qubits_of(state)
    _check_qubit(target, num_qubits)
    tensor = state.reshape((2,) * num_qubits)
    tensor = np.tensordot(gate, tensor, axes=([1], [target]))
    tensor = np.moveaxis(tensor, 0, target)
    return np.ascontiguousarray(tensor).reshape(-1)


def apply_controlled_gate(state: ComplexArray, gate: ComplexArray, control: int, target: int) -> ComplexArray:
    """Aplica U al ``target`` solo en el subespacio donde ``control`` = 1."""
    num_qubits = _num_qubits_of(state)
    _check_qubit(control, num_qubits)
    _check_qubit(target, num_qubits)
    if control == target:
        raise CircuitError("Control y target deben ser qubits distintos")
    tensor = state.reshape((2,) * num_qubits).copy()
    index: list[int | slice] = [slice(None)] * num_qubits
    index[control] = 1
    sub = tensor[tuple(index)]  # tensor de n-1 índices
    sub_target = target if target < control else target - 1
    sub = np.moveaxis(np.tensordot(gate, sub, axes=([1], [sub_target])), 0, sub_target)
    tensor[tuple(index)] = sub
    return tensor.reshape(-1)


def apply_swap(state: ComplexArray, qubit_a: int, qubit_b: int) -> ComplexArray:
    """Intercambia dos qubits permutando los ejes del tensor de estado."""
    num_qubits = _num_qubits_of(state)
    _check_qubit(qubit_a, num_qubits)
    _check_qubit(qubit_b, num_qubits)
    tensor = np.swapaxes(state.reshape((2,) * num_qubits), qubit_a, qubit_b)
    return np.ascontiguousarray(tensor).reshape(-1)


def apply_operation(state: ComplexArray, op: Operation) -> ComplexArray:
    """Evoluciona el estado con una operación (ruta rápida, sin matrices 2**n)."""
    if op.gate == "CNOT":
        control, target = op.qubits
        return apply_controlled_gate(state, X, control, target)
    if op.gate == "SWAP":
        return apply_swap(state, *op.qubits)
    return apply_single_qubit_gate(state, gate_matrix(op.gate, op.theta), op.qubits[0])


def operation_unitary(op: Operation, num_qubits: int) -> ComplexArray:
    """Matriz unitaria completa ``2**n x 2**n`` de una operación (ruta didáctica)."""
    if op.gate == "CNOT":
        return cnot_matrix(op.qubits[0], op.qubits[1], num_qubits)
    if op.gate == "SWAP":
        return swap_matrix(op.qubits[0], op.qubits[1], num_qubits)
    return expand_single_qubit_gate(gate_matrix(op.gate, op.theta), op.qubits[0], num_qubits)


def _ordered(operations: Sequence[Operation]) -> list[Operation]:
    # sorted() es estable; dentro de un paso las puertas actúan sobre qubits
    # disjuntos, así que conmutan y el orden interno no altera el resultado.
    return sorted(operations, key=lambda op: op.step)


def run_circuit(
    num_qubits: int,
    operations: Sequence[Operation],
    num_steps: int = MAX_STEPS,
    initial_state: ComplexArray | None = None,
) -> ComplexArray:
    """Simula el circuito completo y devuelve el vector de estado final."""
    validate_circuit(num_qubits, operations, num_steps)
    state = zero_state(num_qubits) if initial_state is None else np.asarray(initial_state, dtype=np.complex128)
    if state.shape != (2**num_qubits,):
        raise CircuitError("El estado inicial no coincide con el número de qubits")
    for op in _ordered(operations):
        state = apply_operation(state, op)
    return state


def circuit_unitary(num_qubits: int, operations: Sequence[Operation], num_steps: int = MAX_STEPS) -> ComplexArray:
    """Unitaria total del circuito ``U = U_k ··· U_1`` (útil para verificación)."""
    validate_circuit(num_qubits, operations, num_steps)
    unitary = np.eye(2**num_qubits, dtype=np.complex128)
    for op in _ordered(operations):
        unitary = operation_unitary(op, num_qubits) @ unitary
    return unitary


# ---------------------------------------------------------------------------
# Análisis del estado
# ---------------------------------------------------------------------------


def basis_labels(num_qubits: int) -> list[str]:
    """Etiquetas ``'00..0'`` ... ``'11..1'`` en el orden del vector de estado."""
    return [format(i, f"0{num_qubits}b") for i in range(2**num_qubits)]


def probabilities(state: ComplexArray) -> RealArray:
    """Regla de Born: ``p(i) = |⟨i|ψ⟩|²``."""
    probs = np.abs(state) ** 2
    total = probs.sum()
    return probs / total if total > 0 else probs


def density_matrix(state: ComplexArray) -> ComplexArray:
    """``ρ = |ψ⟩⟨ψ|``."""
    return np.outer(state, state.conj())


def partial_trace(rho: ComplexArray, keep: Sequence[int], num_qubits: int) -> ComplexArray:
    """Traza parcial de una matriz de densidad, conservando los qubits ``keep``."""
    keep_sorted = sorted(set(keep))
    for qubit in keep_sorted:
        _check_qubit(qubit, num_qubits)
    tensor = np.asarray(rho).reshape((2,) * (2 * num_qubits))
    remaining = num_qubits
    # Trazamos de mayor a menor índice para no desplazar los ejes pendientes.
    for qubit in sorted(set(range(num_qubits)) - set(keep_sorted), reverse=True):
        tensor = np.trace(tensor, axis1=qubit, axis2=qubit + remaining)
        remaining -= 1
    dim = 2 ** len(keep_sorted)
    return tensor.reshape(dim, dim)


def reduced_density_matrix(state: ComplexArray, keep: int | Sequence[int]) -> ComplexArray:
    """Matriz de densidad reducida de un estado puro, sin construir ``|ψ⟩⟨ψ|``.

    Reordena el tensor para que los qubits conservados queden delante, lo
    aplana a ``M`` de forma ``(2**k, 2**(n-k))`` y calcula ``ρ = M M†``.
    """
    num_qubits = _num_qubits_of(state)
    kept = [keep] if isinstance(keep, int) else sorted(set(keep))
    for qubit in kept:
        _check_qubit(qubit, num_qubits)
    tensor = np.moveaxis(state.reshape((2,) * num_qubits), kept, list(range(len(kept))))
    matrix = tensor.reshape(2 ** len(kept), -1)
    return matrix @ matrix.conj().T


def bloch_vector(rho: ComplexArray) -> tuple[float, float, float]:
    """Vector de Bloch ``r = (Tr ρX, Tr ρY, Tr ρZ)`` de una matriz 2x2."""
    rho = np.asarray(rho)
    if rho.shape != (2, 2):
        raise CircuitError("El vector de Bloch requiere una matriz de densidad 2x2")
    x, y, z = (float(np.real(np.trace(rho @ pauli))) for pauli in PAULIS)
    return x, y, z


def bloch_angles(x: float, y: float, z: float) -> tuple[float, float, float]:
    """Coordenadas esféricas ``(r, θ, φ)`` de un vector de Bloch."""
    r = math.sqrt(x * x + y * y + z * z)
    if r < ATOL:
        return 0.0, 0.0, 0.0
    theta = math.acos(max(-1.0, min(1.0, z / r)))
    phi = math.atan2(y, x) if math.hypot(x, y) > ATOL else 0.0
    return r, theta, phi


def purity(rho: ComplexArray) -> float:
    """``Tr(ρ²)``: 1 para estados puros, 1/d para el estado máximamente mezclado."""
    return float(np.real(np.trace(rho @ rho)))


def von_neumann_entropy(rho: ComplexArray) -> float:
    """Entropía ``S(ρ) = -Σ λ log₂ λ`` (en bits): mide el entrelazamiento."""
    eigenvalues = np.linalg.eigvalsh(rho)
    eigenvalues = eigenvalues[eigenvalues > ATOL]
    return float(max(0.0, -np.sum(eigenvalues * np.log2(eigenvalues))))


@dataclass(frozen=True, slots=True)
class QubitBloch:
    qubit: int
    x: float
    y: float
    z: float
    r: float
    theta: float
    phi: float
    purity: float
    entropy: float


def qubit_bloch_states(state: ComplexArray) -> list[QubitBloch]:
    """Vector de Bloch de cada qubit a partir de su matriz de densidad reducida."""
    num_qubits = _num_qubits_of(state)
    result = []
    for qubit in range(num_qubits):
        rho = reduced_density_matrix(state, qubit)
        x, y, z = bloch_vector(rho)
        r, theta, phi = bloch_angles(x, y, z)
        result.append(
            QubitBloch(qubit, x, y, z, r, theta, phi, purity(rho), von_neumann_entropy(rho))
        )
    return result


def _clean(value: float, digits: int) -> float:
    rounded = round(value, digits)
    return 0.0 if rounded == 0 else rounded  # evita "-0.0"


def format_complex(value: complex, digits: int = 3) -> str:
    """Representación compacta de un número complejo (``0.707``, ``-0.5i``, ``0.5+0.5i``)."""
    re, im = _clean(value.real, digits), _clean(value.imag, digits)
    if im == 0:
        return f"{re:g}"
    if re == 0:
        return f"{im:g}i"
    sign = "+" if im > 0 else "-"
    return f"({re:g}{sign}{abs(im):g}i)"


def dirac_notation(state: ComplexArray, digits: int = 3) -> str:
    """Estado en notación de Dirac, omitiendo amplitudes nulas."""
    num_qubits = _num_qubits_of(state)
    terms = []
    for label, amplitude in zip(basis_labels(num_qubits), state, strict=True):
        if abs(amplitude) < 10 ** (-digits) / 2:
            continue
        coefficient = format_complex(complex(amplitude), digits)
        if coefficient == "1":
            coefficient = ""
        elif coefficient == "-1":
            coefficient = "-"
        terms.append(f"{coefficient}|{label}⟩")
    if not terms:
        return "0"
    text = terms[0]
    for term in terms[1:]:
        text += f" - {term[1:]}" if term.startswith("-") else f" + {term}"
    return text


# ---------------------------------------------------------------------------
# Medición
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class MeasurementResult:
    shots: int
    counts: dict[str, int]
    last_outcome: str
    collapsed_state: ComplexArray


def measure(state: ComplexArray, shots: int, rng: np.random.Generator | None = None) -> MeasurementResult:
    """Mide todos los qubits ``shots`` veces en la base computacional.

    Cada disparo prepara de nuevo el estado y lo colapsa; los conteos siguen
    una distribución multinomial con las probabilidades de Born. Se devuelve
    además el estado colapsado del último disparo (un ket de la base).
    """
    if shots < 1:
        raise CircuitError("shots debe ser >= 1")
    num_qubits = _num_qubits_of(state)
    rng = rng or np.random.default_rng()
    probs = probabilities(state)
    counts_array = rng.multinomial(shots, probs)
    labels = basis_labels(num_qubits)
    counts = {label: int(count) for label, count in zip(labels, counts_array, strict=True)}
    # El último disparo se elige entre los resultados observados, con su peso.
    last_index = int(rng.choice(len(labels), p=counts_array / shots))
    collapsed = np.zeros_like(state)
    collapsed[last_index] = 1.0
    return MeasurementResult(shots, counts, labels[last_index], collapsed)
