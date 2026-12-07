"""Endpoints REST: /api/health, /api/presets y /api/simulate."""

from __future__ import annotations

import math

import numpy as np
from fastapi import APIRouter, HTTPException, status

from app import __version__
from app.api.schemas import (
    MAX_SHOTS,
    AmplitudeOut,
    BlochOut,
    CircuitIn,
    HealthOut,
    MeasurementOut,
    OperationIn,
    PresetOut,
    SimulateRequest,
    SimulateResponse,
)
from app.quantum import engine
from app.quantum.presets import PRESETS, PRESETS_BY_ID, Preset

router = APIRouter(prefix="/api", tags=["quantum"])

_DIGITS = 12  # precisión de los floats serializados


def _r(value: float) -> float:
    rounded = round(float(value), _DIGITS)
    return 0.0 if rounded == 0 else rounded


def _preset_out(preset: Preset) -> PresetOut:
    return PresetOut(
        id=preset.id,
        name=preset.name,
        summary=preset.summary,
        explanation=preset.explanation,
        expected_state=preset.expected_state,
        circuit=CircuitIn(
            num_qubits=preset.num_qubits,
            num_steps=preset.num_steps,
            operations=[
                OperationIn(gate=op.gate, qubits=list(op.qubits), step=op.step, theta=op.theta)
                for op in preset.operations
            ],
        ),
    )


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(
        status="ok",
        version=__version__,
        max_qubits=engine.MAX_QUBITS,
        max_steps=engine.MAX_STEPS,
        max_shots=MAX_SHOTS,
    )


@router.get("/presets", response_model=list[PresetOut])
def list_presets() -> list[PresetOut]:
    return [_preset_out(preset) for preset in PRESETS]


@router.get("/presets/{preset_id}", response_model=PresetOut)
def get_preset(preset_id: str) -> PresetOut:
    preset = PRESETS_BY_ID.get(preset_id)
    if preset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset no encontrado")
    return _preset_out(preset)


@router.post("/simulate", response_model=SimulateResponse)
def simulate(request: SimulateRequest) -> SimulateResponse:
    try:
        state = engine.run_circuit(request.num_qubits, request.engine_operations(), request.num_steps)
    except engine.CircuitError as exc:  # defensa en profundidad: el esquema ya valida
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    labels = engine.basis_labels(request.num_qubits)
    probs = engine.probabilities(state)
    amplitudes = [
        AmplitudeOut(
            basis=label,
            index=index,
            real=_r(amp.real),
            imag=_r(amp.imag),
            magnitude=_r(abs(amp)),
            phase=_r(math.atan2(amp.imag, amp.real)) if abs(amp) > engine.ATOL else 0.0,
            probability=_r(prob),
        )
        for index, (label, amp, prob) in enumerate(zip(labels, state, probs, strict=True))
    ]
    bloch = [
        BlochOut(
            qubit=b.qubit,
            x=_r(b.x),
            y=_r(b.y),
            z=_r(b.z),
            r=_r(b.r),
            theta=_r(b.theta),
            phi=_r(b.phi),
            purity=_r(b.purity),
            entropy=_r(b.entropy),
        )
        for b in engine.qubit_bloch_states(state)
    ]

    measurement = None
    if request.shots > 0:
        result = engine.measure(state, request.shots, np.random.default_rng(request.seed))
        measurement = MeasurementOut(
            shots=result.shots,
            counts=result.counts,
            frequencies={k: v / result.shots for k, v in result.counts.items()},
            last_outcome=result.last_outcome,
            collapsed_state=f"|{result.last_outcome}⟩",
        )

    return SimulateResponse(
        num_qubits=request.num_qubits,
        num_steps=request.num_steps,
        dirac=engine.dirac_notation(state),
        amplitudes=amplitudes,
        probabilities={label: _r(p) for label, p in zip(labels, probs, strict=True)},
        bloch=bloch,
        measurement=measurement,
    )
