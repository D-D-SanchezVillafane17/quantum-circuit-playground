"""Modelos Pydantic v2 de entrada/salida de la API."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.quantum.engine import MAX_QUBITS, MAX_STEPS, ROTATION_GATES, TWO_QUBIT_GATES, Operation

MAX_SHOTS = 100_000
MAX_THETA = 4 * math.pi
MAX_OPERATIONS = MAX_QUBITS * MAX_STEPS


class GateName(StrEnum):
    H = "H"
    X = "X"
    Y = "Y"
    Z = "Z"
    S = "S"
    T = "T"
    RX = "RX"
    RY = "RY"
    RZ = "RZ"
    CNOT = "CNOT"
    SWAP = "SWAP"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=64)


class OperationIn(StrictModel):
    gate: GateName
    qubits: list[int] = Field(
        min_length=1,
        max_length=2,
        description="[target] para puertas de 1 qubit; [control, target] para CNOT; [a, b] para SWAP.",
    )
    step: int = Field(ge=0, lt=MAX_STEPS, description="Columna del circuito (0-indexada).")
    theta: float | None = Field(
        default=None,
        ge=-MAX_THETA,
        le=MAX_THETA,
        allow_inf_nan=False,
        description="Ángulo en radianes (solo RX, RY, RZ).",
    )

    @model_validator(mode="after")
    def _check_gate_shape(self) -> Self:
        expected = 2 if self.gate in TWO_QUBIT_GATES else 1
        if len(self.qubits) != expected:
            raise ValueError(f"{self.gate} requiere exactamente {expected} qubit(s)")
        if len(set(self.qubits)) != len(self.qubits):
            raise ValueError(f"{self.gate} requiere qubits distintos")
        if any(q < 0 or q >= MAX_QUBITS for q in self.qubits):
            raise ValueError(f"Los índices de qubit deben estar en [0, {MAX_QUBITS - 1}]")
        is_rotation = self.gate in ROTATION_GATES
        if is_rotation and self.theta is None:
            raise ValueError(f"{self.gate} requiere el parámetro theta")
        if not is_rotation and self.theta is not None:
            raise ValueError(f"{self.gate} no admite el parámetro theta")
        return self

    def to_engine(self) -> Operation:
        return Operation(gate=self.gate.value, qubits=tuple(self.qubits), step=self.step, theta=self.theta)


class CircuitIn(StrictModel):
    num_qubits: int = Field(ge=1, le=MAX_QUBITS)
    num_steps: int = Field(default=8, ge=1, le=MAX_STEPS)
    operations: list[OperationIn] = Field(default_factory=list, max_length=MAX_OPERATIONS)

    @model_validator(mode="after")
    def _check_layout(self) -> Self:
        occupied: set[tuple[int, int]] = set()
        for index, op in enumerate(self.operations):
            if op.step >= self.num_steps:
                raise ValueError(f"operations[{index}]: paso {op.step} fuera de rango (num_steps={self.num_steps})")
            for qubit in op.qubits:
                if qubit >= self.num_qubits:
                    raise ValueError(
                        f"operations[{index}]: qubit {qubit} fuera de rango (num_qubits={self.num_qubits})"
                    )
                if (op.step, qubit) in occupied:
                    raise ValueError(f"operations[{index}]: el qubit {qubit} ya está ocupado en el paso {op.step}")
                occupied.add((op.step, qubit))
        return self

    def engine_operations(self) -> list[Operation]:
        return [op.to_engine() for op in self.operations]


class SimulateRequest(CircuitIn):
    shots: int = Field(default=0, ge=0, le=MAX_SHOTS, description="0 = no medir.")
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1, description="Semilla para mediciones reproducibles.")


class AmplitudeOut(BaseModel):
    basis: str
    index: int
    real: float
    imag: float
    magnitude: float
    phase: float = Field(description="Fase en radianes, en (-π, π].")
    probability: float


class BlochOut(BaseModel):
    qubit: int
    x: float
    y: float
    z: float
    r: float
    theta: float
    phi: float
    purity: float
    entropy: float


class MeasurementOut(BaseModel):
    shots: int
    counts: dict[str, int]
    frequencies: dict[str, float]
    last_outcome: str
    collapsed_state: str


class SimulateResponse(BaseModel):
    num_qubits: int
    num_steps: int
    dirac: str
    amplitudes: list[AmplitudeOut]
    probabilities: dict[str, float]
    bloch: list[BlochOut]
    measurement: MeasurementOut | None = None


class PresetOut(BaseModel):
    id: str
    name: str
    summary: str
    explanation: str
    expected_state: str
    circuit: CircuitIn


class HealthOut(BaseModel):
    status: str
    version: str
    max_qubits: int
    max_steps: int
    max_shots: int
