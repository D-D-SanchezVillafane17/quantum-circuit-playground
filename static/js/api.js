// Cliente de la API REST (mismo origen: sin CORS).

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function describeValidation(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        const where = Array.isArray(d.loc) ? d.loc.filter((p) => p !== "body").join(".") : "";
        const msg = String(d.msg ?? "").replace(/^Value error, /, "");
        return where ? `${where}: ${msg}` : msg;
      })
      .join(" · ");
  }
  return "Error de validación";
}

async function request(path, { method = "GET", body, signal } = {}) {
  const response = await fetch(path, {
    method,
    signal,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* cuerpo vacío o no JSON */
  }
  if (!response.ok) {
    throw new ApiError(describeValidation(data?.detail) || `HTTP ${response.status}`, response.status);
  }
  return data;
}

export const api = {
  health: () => request("/api/health"),
  presets: () => request("/api/presets"),
  simulate: (circuit, { shots = 0, seed = null, signal } = {}) =>
    request("/api/simulate", {
      method: "POST",
      signal,
      body: { ...circuit, shots, ...(seed === null ? {} : { seed }) },
    }),
};
