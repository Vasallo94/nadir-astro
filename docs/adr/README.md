# Architecture Decision Records

Decisiones arquitectónicas de Nadir. Cada ADR captura un momento: qué sabíamos, qué decidimos y por qué — para que el siguiente mantenedor (yo dentro de 6 meses, o cualquiera que se apunte) entienda las restricciones que había sobre la mesa.

## Convenciones

- **Nomenclatura:** `NNNN-kebab-title.md`, empezando por `0001`.
- **Estado:** `Proposed` → `Accepted` → opcionalmente `Superseded by ADR-XXXX` o `Deprecated`.
- **Inmutabilidad:** un ADR aceptado no se edita. Se supersedece con uno nuevo que lo referencie.
- **Idioma:** español (conforme a `AGENTS.md`: docs en español permitidas).

## Índice

| # | Estado | Título |
|---|--------|--------|
| [0001](./0001-feeds-layer-contract.md) | Accepted | Contrato de la capa `feeds/` y modelo de datos solar |
| [0002](./0002-target-abstraction-and-ephemeris-boundary.md) | Accepted | Abstracción `Target`, frontera de astropy y contratos del Sprint 2 |
| [0003](./0003-nadir-mcp-capability-server.md) | Accepted | Nadir como servidor MCP de capacidades, no agente embebido |
| [0004](./0004-opennc-and-derived-scoring.md) | Accepted | OpenNGC empaquetado en el wheel y scoring derivado por fórmulas |
