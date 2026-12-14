
CREATE TABLE IF NOT EXISTS eventos (
    id SERIAL PRIMARY KEY,
    tipo_evento VARCHAR(30) NOT NULL,
    placa VARCHAR(15),
    tipo_vehiculo VARCHAR(30),
    zona VARCHAR(10) NOT NULL,
    garita VARCHAR(100),
    movimiento VARCHAR(20),
    marca_tiempo TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resultado VARCHAR(20) NOT NULL,
    motivo TEXT
);

-- Indices para facilitar las consultas
CREATE INDEX IF NOT EXISTS idx_eventos_fecha
ON eventos (marca_tiempo);

CREATE INDEX IF NOT EXISTS idx_eventos_zona
ON eventos (zona);

CREATE INDEX IF NOT EXISTS idx_eventos_placa
ON eventos (placa);
