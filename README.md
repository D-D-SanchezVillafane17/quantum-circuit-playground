# Quantum Circuit Playground

Simulador interactivo de circuitos cuánticos de **1 a 4 qubits** basado en el vector de estado. El backend
(FastAPI + NumPy puro) realiza toda la matemática; el frontend (HTML/CSS/JS modular, sin frameworks ni CDN)
se sirve desde el mismo origen y muestra en tiempo real el estado en notación de Dirac, el histograma de
probabilidades, la simulación de mediciones y una esfera de Bloch 3D por qubit.

## Características

| Área | Detalle |
|---|---|
| Circuitos | 1–4 qubits inicializados en `\|0…0⟩`, 1–20 pasos (columnas) configurables |
| Puertas de 1 qubit | `H`, `X`, `Y`, `Z`, `S`, `T`, `RX(θ)`, `RY(θ)`, `RZ(θ)` |
| Puertas de 2 qubits | `CNOT` (control y target en **cualquier** par de qubits) y `SWAP` |
| Estado | Amplitud compleja, magnitud, fase y notación de Dirac |
| Medición | Histograma interactivo + colapso con N disparos (1–100 000), semilla opcional reproducible |
| Esfera de Bloch | Por qubit, desde la **matriz de densidad reducida** (traza parcial): muestra |r|, θ, φ, pureza Tr ρ² y entropía de von Neumann |
| Presets | Superposición uniforme, Bell \|Φ+⟩, GHZ y Teleportación cuántica, cada uno con su explicación física |

## Estructura

```
quantum-circuit-playground/
├── app/
│   ├── main.py              # Fábrica FastAPI, middlewares y montaje de estáticos
│   ├── middleware.py        # Límite de tamaño de cuerpo + cabeceras de seguridad (CSP…)
│   ├── api/
│   │   ├── routes.py        # /api/health, /api/presets, /api/presets/{id}, /api/simulate
│   │   └── schemas.py       # Modelos Pydantic v2 (validación estricta)
│   └── quantum/
│       ├── engine.py        # Motor matemático (NumPy)
│       └── presets.py       # Circuitos educativos
├── static/
│   ├── index.html
│   ├── styles.css           # Tema oscuro con variables CSS
│   ├── app.js               # Orquestador (módulo ES)
│   └── js/                  # api, circuit, circuitView, histogram, bloch, stateTable, format
├── tests/
│   ├── test_engine.py       # Pruebas matemáticas del motor
│   └── test_api.py          # Pruebas de la API y de los límites de seguridad
├── Dockerfile               # Multi-stage, usuario no-root `appuser`
├── docker-compose.yml       # Contenedor read-only, sin capabilities, con límites de recursos
├── requirements.txt         # Dependencias de ejecución (fijadas)
└── requirements-dev.txt     # + pytest, httpx
```

## Puesta en marcha

### Local

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Abre <http://localhost:8000>. La documentación OpenAPI interactiva está en <http://localhost:8000/docs>.

### Pruebas

```bash
pytest
```

### Docker

```bash
docker compose up --build -d
docker compose ps          # estado "healthy" tras unos segundos
```

Variables de entorno:

| Variable | Por defecto | Descripción |
|---|---|---|
| `PORT` | `8000` | Puerto interno de Uvicorn |
| `WEB_CONCURRENCY` | `2` | Número de workers |
| `QCP_ENABLE_DOCS` | `true` | Expone `/docs` y `/openapi.json` (ponlo a `false` para ocultarlos) |
| `QCP_MAX_BODY_BYTES` | `65536` | Tamaño máximo del cuerpo de una petición |
| `QCP_PORT` (compose) | `8000` | Puerto publicado en el host |

## Modelo matemático

### Convención de orden

El qubit 0 es el **bit más significativo** (big-endian): `|q0 q1 … q(n-1)⟩`, y el índice del vector de
estado es `Σ qₖ · 2^(n-1-k)`. Así, `X` sobre `q0` en 2 qubits lleva `|00⟩ → |10⟩`.

### Evolución del estado

El estado es un vector `ψ ∈ ℂ^(2ⁿ)`. El motor ofrece dos rutas equivalentes, verificadas entre sí en las pruebas:

* **Ruta didáctica** (`operation_unitary`, `circuit_unitary`): construye la unitaria completa con
  productos tensoriales, `U = I ⊗ … ⊗ G ⊗ … ⊗ I`. Para puertas controladas,
  `CU = |0⟩⟨0|_c ⊗ I + |1⟩⟨1|_c ⊗ U_t`; `SWAP` es una matriz de permutación.
* **Ruta eficiente** (`apply_operation`, usada por la API): remodela `ψ` como tensor de forma `(2,)*n` y
  contrae la puerta 2×2 sobre el eje del qubit con `np.tensordot` (coste O(2ⁿ) por puerta). La CNOT aplica
  `X` solo en la rebanada `control = 1` y el SWAP intercambia ejes.

Las puertas de un mismo paso actúan sobre qubits disjuntos, por lo que conmutan; los pasos se aplican en orden.

Rotaciones: `R_P(θ) = exp(−iθP/2) = cos(θ/2) I − i sin(θ/2) P` para `P ∈ {X, Y, Z}`.

### Estados reducidos y esfera de Bloch

Para el qubit `k` se calcula `ρₖ = Tr_{resto}(|ψ⟩⟨ψ|)` sin construir la matriz de densidad completa:
se lleva el eje `k` al frente, se aplana a `M` de forma `(2, 2ⁿ⁻¹)` y `ρₖ = M M†`. El vector de Bloch es
`r = (Tr ρX, Tr ρY, Tr ρZ)`. En un estado producto `|r| = 1`; si el qubit está entrelazado, `|r| < 1`
(en un estado de Bell, `ρ = I/2` y `r = 0`). También se reportan la pureza `Tr ρ²` y la entropía de
von Neumann `S = −Σ λ log₂ λ`. Existe además `partial_trace(ρ, keep, n)` genérica sobre matrices de densidad.

### Medición

Las probabilidades siguen la regla de Born, `p(x) = |⟨x|ψ⟩|²`. Con N disparos los conteos se muestrean de
una distribución multinomial; el resultado del último disparo determina el estado colapsado `|x⟩`.

### Teleportación sin medición intermedia

El preset usa el **principio de medición diferida**: las correcciones clásicas de Bob (`X^m₂ Z^m₁`) se
sustituyen por una `CNOT(q1→q2)` y una `CZ(q0→q2)`, implementada como `H·CNOT·H` sobre q2. El resultado es
`|+⟩|+⟩|ψ⟩`: q2 contiene el mensaje `RY(π/3)|0⟩` y q0 ya no lo contiene (no clonación).

## API

### `GET /api/health`

```json
{ "status": "ok", "version": "1.0.0", "max_qubits": 4, "max_steps": 20, "max_shots": 100000 }
```

### `GET /api/presets` · `GET /api/presets/{id}`

Devuelve `id`, `name`, `summary`, `explanation`, `expected_state` y `circuit` (listo para `/api/simulate`).

### `POST /api/simulate`

```json
{
  "num_qubits": 2,
  "num_steps": 4,
  "operations": [
    { "gate": "H",    "qubits": [0],    "step": 0 },
    { "gate": "CNOT", "qubits": [0, 1], "step": 1 },
    { "gate": "RZ",   "qubits": [0],    "step": 2, "theta": 1.5708 }
  ],
  "shots": 1024,
  "seed": 42
}
```

* `qubits`: `[target]` en puertas de 1 qubit, `[control, target]` en `CNOT`, `[a, b]` en `SWAP`.
* `theta` (radianes, |θ| ≤ 4π) es obligatorio en `RX/RY/RZ` y está prohibido en el resto.
* `shots = 0` (por defecto) no realiza medición.

Respuesta (resumida):

```json
{
  "dirac": "0.707|00⟩ + 0.707|11⟩",
  "amplitudes": [{ "basis": "00", "real": 0.7071, "imag": 0, "magnitude": 0.7071, "phase": 0, "probability": 0.5 }, "…"],
  "probabilities": { "00": 0.5, "01": 0, "10": 0, "11": 0.5 },
  "bloch": [{ "qubit": 0, "x": 0, "y": 0, "z": 0, "r": 0, "theta": 0, "phi": 0, "purity": 0.5, "entropy": 1 }, "…"],
  "measurement": { "shots": 1024, "counts": { "00": 519, "11": 505, "…": 0 }, "last_outcome": "11", "collapsed_state": "|11⟩" }
}
```

Errores de validación → `422` con el detalle de cada campo; cuerpo demasiado grande → `413`.

## Seguridad

* **Límites estrictos contra DoS:** máx. 4 qubits (16 amplitudes), 20 pasos, 80 operaciones, 100 000
  disparos; ángulos finitos y acotados; `extra="forbid"` en todos los modelos; cuerpos > 64 KiB rechazados
  con `413` incluso sin `Content-Length` (middleware ASGI que cuenta bytes reales).
* **Validación en dos capas:** Pydantic en la API y `validate_circuit` en el motor (defensa en profundidad).
* **Cabeceras:** CSP restrictiva (`default-src 'self'`, sin scripts en línea), `X-Content-Type-Options`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, COOP.
* **Frontend sin `innerHTML`:** todo el DOM se construye con nodos y `textContent`.
* **Contenedor:** imagen multi-stage `python:3.12-slim`, usuario `appuser` (UID 10001) sin shell, código
  propiedad de root (no modificable por el proceso), sistema de ficheros read-only, `cap_drop: ALL`,
  `no-new-privileges`, límites de CPU/memoria/PIDs y healthcheck.

## Accesibilidad

Celdas del circuito navegables con teclado (flechas, `Enter` para colocar, `Supr` para borrar, `Esc` para
cancelar), esferas de Bloch rotables con flechas, tooltips accesibles por foco, `aria-live` para el estado
y la tabla de amplitudes como vista tabular del histograma. La paleta de datos está validada para
daltonismo sobre la superficie oscura.
