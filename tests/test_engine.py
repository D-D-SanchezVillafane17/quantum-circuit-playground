"""Pruebas matemáticas del motor cuántico."""

from __future__ import annotations

import math

import numpy as np
import pytest

from app.quantum import engine
from app.quantum.engine import CircuitError, Operation
from app.quantum.presets import PRESETS, PRESETS_BY_ID, TELEPORT_THETA

SQ = 1 / math.sqrt(2)


def op(gate: str, *qubits: int, step: int = 0, theta: float | None = None) -> Operation:
    return Operation(gate, tuple(qubits), step, theta)


def ket(bits: str) -> np.ndarray:
    state = np.zeros(2 ** len(bits), dtype=complex)
    state[int(bits, 2)] = 1
    return state


def random_state(num_qubits: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    vec = rng.normal(size=2**num_qubits) + 1j * rng.normal(size=2**num_qubits)
    return vec / np.linalg.norm(vec)


# --- Puertas -----------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(engine.FIXED_GATES))
def test_fixed_gates_are_unitary(name):
    assert engine.is_unitary(engine.gate_matrix(name))


@pytest.mark.parametrize("name", ["RX", "RY", "RZ"])
@pytest.mark.parametrize("theta", [0.0, 0.3, math.pi / 2, math.pi, -2.1, 4 * math.pi])
def test_rotations_are_unitary(name, theta):
    assert engine.is_unitary(engine.gate_matrix(name, theta))


def test_gate_identities():
    assert np.allclose(engine.H @ engine.H, engine.I2)
    assert np.allclose(engine.S @ engine.S, engine.Z)
    assert np.allclose(engine.T @ engine.T, engine.S)
    assert np.allclose(engine.X @ engine.Y, 1j * engine.Z)
    assert np.allclose(engine.H @ engine.X @ engine.H, engine.Z)


def test_rotations_match_paulis_up_to_global_phase():
    # R_P(π) = -i P
    assert np.allclose(engine.rx(math.pi), -1j * engine.X)
    assert np.allclose(engine.ry(math.pi), -1j * engine.Y)
    assert np.allclose(engine.rz(math.pi), -1j * engine.Z)
    assert np.allclose(engine.rz(0.0), engine.I2)


def test_rotation_requires_theta():
    with pytest.raises(CircuitError):
        engine.gate_matrix("RX")
    with pytest.raises(CircuitError):
        engine.gate_matrix("RY", float("nan"))


# --- Producto tensorial y operadores completos ------------------------------


def test_kron_all_order_is_big_endian():
    # X sobre q0 en 2 qubits: |00⟩ -> |10⟩
    full = engine.expand_single_qubit_gate(engine.X, 0, 2)
    assert np.allclose(full @ ket("00"), ket("10"))
    full = engine.expand_single_qubit_gate(engine.X, 1, 2)
    assert np.allclose(full @ ket("00"), ket("01"))


def test_cnot_two_qubit_truth_table():
    cnot = engine.cnot_matrix(0, 1, 2)
    expected = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]])
    assert np.allclose(cnot, expected)


@pytest.mark.parametrize("control,target", [(0, 2), (2, 0), (3, 1), (0, 3)])
def test_cnot_non_adjacent(control, target):
    num_qubits = 4
    cnot = engine.cnot_matrix(control, target, num_qubits)
    assert engine.is_unitary(cnot)
    for index in range(2**num_qubits):
        bits = list(format(index, "04b"))
        out = bits.copy()
        if bits[control] == "1":
            out[target] = "1" if bits[target] == "0" else "0"
        assert np.allclose(cnot @ ket("".join(bits)), ket("".join(out)))


def test_swap_matrix_and_decomposition():
    for a, b in [(0, 1), (0, 3), (2, 1)]:
        swap = engine.swap_matrix(a, b, 4)
        three_cnots = engine.cnot_matrix(a, b, 4) @ engine.cnot_matrix(b, a, 4) @ engine.cnot_matrix(a, b, 4)
        assert np.allclose(swap, three_cnots)
    assert np.allclose(engine.swap_matrix(0, 2, 3) @ ket("100"), ket("001"))


# --- Evolución rápida vs. matrices completas --------------------------------


ALL_OPS_4Q = [
    op("H", 0), op("X", 1), op("Y", 2), op("Z", 3), op("S", 1), op("T", 2),
    op("RX", 0, theta=0.7), op("RY", 3, theta=-1.3), op("RZ", 2, theta=2.2),
    op("CNOT", 0, 3), op("CNOT", 3, 1), op("CNOT", 2, 0), op("SWAP", 1, 3), op("SWAP", 2, 0),
]


@pytest.mark.parametrize("operation", ALL_OPS_4Q, ids=lambda o: f"{o.gate}{o.qubits}")
def test_fast_path_matches_full_unitary(operation):
    state = random_state(4, seed=7)
    fast = engine.apply_operation(state, operation)
    full = engine.operation_unitary(operation, 4) @ state
    assert np.allclose(fast, full)
    assert math.isclose(np.linalg.norm(fast), 1.0, abs_tol=1e-12)


@pytest.mark.parametrize("num_qubits", [1, 2, 3, 4])
def test_random_circuit_matches_circuit_unitary(num_qubits):
    rng = np.random.default_rng(num_qubits)
    ops = []
    for step in range(engine.MAX_STEPS):
        free = list(range(num_qubits))
        rng.shuffle(free)
        while free:
            if len(free) >= 2 and rng.random() < 0.4:
                gate = str(rng.choice(["CNOT", "SWAP"]))
                ops.append(op(gate, free.pop(), free.pop(), step=step))
            else:
                gate = str(rng.choice(sorted(engine.SINGLE_QUBIT_GATES)))
                theta = float(rng.uniform(-6, 6)) if gate in engine.ROTATION_GATES else None
                ops.append(op(gate, free.pop(), step=step, theta=theta))
    state = engine.run_circuit(num_qubits, ops)
    unitary = engine.circuit_unitary(num_qubits, ops)
    assert engine.is_unitary(unitary)
    assert np.allclose(state, unitary[:, 0])
    assert math.isclose(engine.probabilities(state).sum(), 1.0)


def test_operations_applied_in_step_order_regardless_of_list_order():
    ops = [op("CNOT", 0, 1, step=1), op("H", 0, step=0)]
    state = engine.run_circuit(2, ops)
    assert np.allclose(state, np.array([SQ, 0, 0, SQ]))


# --- Validación ---------------------------------------------------------------


@pytest.mark.parametrize(
    "num_qubits,ops",
    [
        (5, []),
        (0, []),
        (2, [op("H", 2)]),
        (2, [op("CNOT", 0, 0)]),
        (2, [op("CNOT", 0)]),
        (2, [op("H", 0), op("X", 0)]),  # colisión en el mismo paso
        (2, [op("H", 0, step=engine.MAX_STEPS)]),
        (2, [op("RZ", 0)]),
        (2, [op("FOO", 0)]),
    ],
)
def test_invalid_circuits_rejected(num_qubits, ops):
    with pytest.raises(CircuitError):
        engine.run_circuit(num_qubits, ops)


# --- Estados de referencia ---------------------------------------------------


def test_initial_state_is_all_zeros():
    assert np.allclose(engine.run_circuit(3, []), ket("000"))


def test_uniform_superposition():
    state = engine.run_circuit(4, [op("H", q) for q in range(4)])
    assert np.allclose(state, np.full(16, 0.25))
    for b in engine.qubit_bloch_states(state):
        assert np.allclose((b.x, b.y, b.z), (1, 0, 0))
        assert math.isclose(b.purity, 1.0)


def test_bell_state_and_reduced_states():
    state = engine.run_circuit(2, [op("H", 0), op("CNOT", 0, 1, step=1)])
    assert np.allclose(state, [SQ, 0, 0, SQ])
    for qubit in (0, 1):
        rho = engine.reduced_density_matrix(state, qubit)
        assert np.allclose(rho, np.eye(2) / 2)
        assert np.allclose(engine.bloch_vector(rho), (0, 0, 0), atol=1e-12)
        assert math.isclose(engine.purity(rho), 0.5)
        assert math.isclose(engine.von_neumann_entropy(rho), 1.0)


def test_ghz_state():
    state = engine.run_circuit(3, [op("H", 0), op("CNOT", 0, 1, step=1), op("CNOT", 1, 2, step=2)])
    expected = (ket("000") + ket("111")) * SQ
    assert np.allclose(state, expected)
    probs = dict(zip(engine.basis_labels(3), engine.probabilities(state), strict=True))
    assert math.isclose(probs["000"], 0.5) and math.isclose(probs["111"], 0.5)


def test_teleportation_transfers_state_to_q2():
    preset = PRESETS_BY_ID["teleportation"]
    state = engine.run_circuit(preset.num_qubits, preset.operations, preset.num_steps)
    message = engine.ry(TELEPORT_THETA) @ np.array([1, 0], dtype=complex)
    expected_rho = np.outer(message, message.conj())
    rho_q2 = engine.reduced_density_matrix(state, 2)
    assert np.allclose(rho_q2, expected_rho)
    x, y, z = engine.bloch_vector(rho_q2)
    assert np.allclose((x, y, z), (math.sin(TELEPORT_THETA), 0, math.cos(TELEPORT_THETA)))
    # Con medición diferida el estado final es el producto |+⟩|+⟩|ψ⟩:
    # q0 y q1 quedan en |+⟩ (los 4 resultados de Alice equiprobables) y desacoplados de q2.
    plus = np.array([SQ, SQ], dtype=complex)
    assert np.allclose(state, np.kron(np.kron(plus, plus), message))


@pytest.mark.parametrize("theta", [0.0, 0.4, 1.9, math.pi, -2.5])
def test_teleportation_works_for_any_message(theta):
    ops = [Operation("RY", (0,), 0, theta), Operation("RZ", (0,), 1, theta / 2)]
    ops += [Operation(o.gate, o.qubits, o.step + 2, o.theta) for o in PRESETS_BY_ID["teleportation"].operations[1:]]
    state = engine.run_circuit(3, ops)
    message = engine.rz(theta / 2) @ engine.ry(theta) @ np.array([1, 0], dtype=complex)
    assert np.allclose(engine.reduced_density_matrix(state, 2), np.outer(message, message.conj()))


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.id)
def test_presets_are_valid_and_normalized(preset):
    state = engine.run_circuit(preset.num_qubits, preset.operations, preset.num_steps)
    assert math.isclose(np.linalg.norm(state), 1.0)


# --- Traza parcial y esfera de Bloch ----------------------------------------


@pytest.mark.parametrize("keep", [[0], [1], [3], [0, 2], [1, 2, 3]])
def test_partial_trace_methods_agree(keep):
    state = random_state(4, seed=11)
    from_rho = engine.partial_trace(engine.density_matrix(state), keep, 4)
    from_state = engine.reduced_density_matrix(state, keep)
    assert np.allclose(from_rho, from_state)
    assert math.isclose(np.trace(from_rho).real, 1.0)
    assert np.allclose(from_rho, from_rho.conj().T)
    assert np.all(np.linalg.eigvalsh(from_rho) > -1e-12)


def test_partial_trace_of_product_state():
    a = engine.ry(0.9) @ np.array([1, 0], dtype=complex)
    b = engine.H @ np.array([1, 0], dtype=complex)
    state = np.kron(a, b)
    assert np.allclose(engine.reduced_density_matrix(state, 0), np.outer(a, a.conj()))
    assert np.allclose(engine.reduced_density_matrix(state, 1), np.outer(b, b.conj()))


@pytest.mark.parametrize(
    "gates,expected",
    [
        ([], (0, 0, 1)),
        ([engine.X], (0, 0, -1)),
        ([engine.H], (1, 0, 0)),
        ([engine.X, engine.H], (-1, 0, 0)),
        ([engine.H, engine.S], (0, 1, 0)),
        ([engine.H, engine.S, engine.Z], (0, -1, 0)),
    ],
)
def test_bloch_cardinal_points(gates, expected):
    state = np.array([1, 0], dtype=complex)
    for gate in gates:
        state = gate @ state
    assert np.allclose(engine.bloch_vector(engine.reduced_density_matrix(state, 0)), expected, atol=1e-12)


def test_bloch_angles_for_rotation():
    theta, phi = 1.1, 0.6
    state = engine.rz(phi) @ engine.ry(theta) @ np.array([1, 0], dtype=complex)
    r, t, p = engine.bloch_angles(*engine.bloch_vector(engine.reduced_density_matrix(state, 0)))
    assert math.isclose(r, 1.0) and math.isclose(t, theta) and math.isclose(p, phi)


# --- Notación de Dirac y medición -------------------------------------------


def test_dirac_notation():
    assert engine.dirac_notation(ket("01")) == "|01⟩"
    bell = np.array([SQ, 0, 0, -SQ], dtype=complex)
    assert engine.dirac_notation(bell) == "0.707|00⟩ - 0.707|11⟩"
    assert engine.dirac_notation(np.array([SQ, 1j * SQ])) == "0.707|0⟩ + 0.707i|1⟩"


def test_measurement_statistics_and_collapse():
    state = engine.run_circuit(2, [op("H", 0), op("CNOT", 0, 1, step=1)])
    result = engine.measure(state, 20_000, np.random.default_rng(42))
    assert sum(result.counts.values()) == 20_000
    assert result.counts["01"] == 0 and result.counts["10"] == 0
    assert abs(result.counts["00"] / 20_000 - 0.5) < 0.02
    assert result.last_outcome in {"00", "11"}
    assert np.allclose(result.collapsed_state, ket(result.last_outcome))


def test_measurement_is_reproducible_with_seed():
    state = engine.run_circuit(3, [op("H", q) for q in range(3)])
    a = engine.measure(state, 500, np.random.default_rng(1))
    b = engine.measure(state, 500, np.random.default_rng(1))
    assert a.counts == b.counts and a.last_outcome == b.last_outcome


def test_measurement_of_basis_state_is_deterministic():
    result = engine.measure(ket("101"), 100, np.random.default_rng(0))
    assert result.counts["101"] == 100 and result.last_outcome == "101"
