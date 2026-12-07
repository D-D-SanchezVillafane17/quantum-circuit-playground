"""Pruebas de la API REST (validación, límites y respuestas)."""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and body["max_qubits"] == 4 and body["max_steps"] == 20
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_index_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "Quantum Circuit Playground" in response.text


def test_presets_listed_and_simulable():
    response = client.get("/api/presets")
    assert response.status_code == 200
    presets = response.json()
    assert {p["id"] for p in presets} >= {"uniform-superposition", "bell-phi-plus", "ghz", "teleportation"}
    for preset in presets:
        sim = client.post("/api/simulate", json=preset["circuit"])
        assert sim.status_code == 200, sim.text


def test_unknown_preset_404():
    assert client.get("/api/presets/nope").status_code == 404


def test_simulate_bell_with_measurement():
    payload = {
        "num_qubits": 2,
        "num_steps": 3,
        "operations": [
            {"gate": "H", "qubits": [0], "step": 0},
            {"gate": "CNOT", "qubits": [0, 1], "step": 1},
        ],
        "shots": 1000,
        "seed": 3,
    }
    body = client.post("/api/simulate", json=payload).json()
    assert body["dirac"] == "0.707|00⟩ + 0.707|11⟩"
    assert math.isclose(body["probabilities"]["00"], 0.5)
    assert [a["basis"] for a in body["amplitudes"]] == ["00", "01", "10", "11"]
    assert all(abs(b["r"]) < 1e-9 and math.isclose(b["entropy"], 1.0) for b in body["bloch"])
    m = body["measurement"]
    assert m["shots"] == 1000 and sum(m["counts"].values()) == 1000
    assert m["counts"]["01"] == 0 and m["collapsed_state"] in {"|00⟩", "|11⟩"}


def test_rotation_phase_reported():
    payload = {"num_qubits": 1, "operations": [{"gate": "RZ", "qubits": [0], "step": 0, "theta": math.pi}]}
    body = client.post("/api/simulate", json=payload).json()
    assert math.isclose(body["amplitudes"][0]["phase"], -math.pi / 2)


@pytest.mark.parametrize(
    "payload",
    [
        {"num_qubits": 5},
        {"num_qubits": 0},
        {"num_qubits": 2, "num_steps": 21},
        {"num_qubits": 2, "shots": 10**7},
        {"num_qubits": 2, "operations": [{"gate": "H", "qubits": [2], "step": 0}]},
        {"num_qubits": 2, "operations": [{"gate": "CNOT", "qubits": [1, 1], "step": 0}]},
        {"num_qubits": 2, "operations": [{"gate": "CNOT", "qubits": [1], "step": 0}]},
        {"num_qubits": 2, "operations": [{"gate": "RX", "qubits": [0], "step": 0}]},
        {"num_qubits": 2, "operations": [{"gate": "H", "qubits": [0], "step": 0, "theta": 1}]},
        {"num_qubits": 2, "operations": [{"gate": "FOO", "qubits": [0], "step": 0}]},
        {"num_qubits": 2, "num_steps": 2, "operations": [{"gate": "H", "qubits": [0], "step": 2}]},
        {"num_qubits": 2, "operations": [{"gate": "H", "qubits": [0], "step": 0}, {"gate": "X", "qubits": [0], "step": 0}]},
        {"num_qubits": 2, "extra": 1},
    ],
)
def test_invalid_payloads_rejected(payload):
    assert client.post("/api/simulate", json=payload).status_code == 422


def test_non_finite_theta_rejected():
    raw = '{"num_qubits":1,"operations":[{"gate":"RX","qubits":[0],"step":0,"theta":NaN}]}'
    response = client.post("/api/simulate", content=raw, headers={"content-type": "application/json"})
    assert response.status_code == 422


def test_oversized_body_rejected():
    payload = '{"num_qubits":1,"pad":"' + "x" * 70_000 + '"}'
    response = client.post("/api/simulate", content=payload, headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_max_size_circuit_is_fast_and_valid():
    ops = [{"gate": "H", "qubits": [q], "step": s} for s in range(20) for q in range(4)]
    response = client.post("/api/simulate", json={"num_qubits": 4, "num_steps": 20, "operations": ops})
    assert response.status_code == 200
    assert len(response.json()["amplitudes"]) == 16
