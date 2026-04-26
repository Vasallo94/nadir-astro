# ADR-0003: Nadir como servidor MCP de capacidades, no agente embebido

**Status:** Accepted
**Date:** 2026-04-26
**Deciders:** Enrique Vasallo (single maintainer — visión producto/plataforma)

---

## Decisión

Nadir se posiciona como **motor astronómico especializado accesible por MCP**, no como un agente autónomo oculto dentro del servidor MCP.

Decisiones concretas:

1. **`nadir.mcp` permanece thin**. Expone capacidades MCP y serializa resultados; no ejecuta bucles internos de planificación autónoma ni orquesta sub-agentes por debajo de `tools/call`.

2. **La inteligencia de dominio vive en capas deterministas**:
   - `nadir.core`: matemática, efemérides, observabilidad, compatibilidad equipo-target.
   - `nadir.feeds`: meteo, catálogos y demás I/O externo.
   - `nadir.planner` (nueva capa): scoring, ranking y construcción de planes nocturnos explicables.

3. **La IA anfitriona lleva la conversación**. Claude, ChatGPT, Cursor o el host que sea preguntan, aclaran ambigüedades, eligen cuándo llamar tools y redactan la respuesta final al usuario.

4. **Nadir usa las tres superficies MCP con roles distintos**:
   - **Tools**: contrato canónico y ejecutable por el modelo.
   - **Resources**: documentación, esquemas y catálogos legibles por cliente/modelo.
   - **Prompts**: workflows opt-in y user-controlled, útiles como slash commands o quick actions.

5. **Las tools públicas se mantienen pocas, estables y orientadas a tareas astronómicas**, no a wrappers crudos de proveedores. Exponemos decisiones como `build_session_plan`, no endpoints internos tipo `fetch_open_meteo_hourly_json`.

6. **Cada tool pública relevante debe tener `inputSchema` claro y `outputSchema` explícito** para facilitar composición por hosts, validación y programmatic tool calling.

7. **`nadir.agent` sigue existiendo como superficie opcional futura**, separada de `nadir.mcp`. Si algún día hay un agente Nadir standalone, consumirá el mismo `core`/`planner` y podrá incluso usar el mismo servidor MCP, pero no se incrusta dentro de él.

8. **La primera experiencia de Nadir debe ser local + read-only + segura**:
   - transporte `stdio` por defecto,
   - sin escritura en sistemas externos,
   - sin operaciones irreversibles,
   - sin logs en stdout.

## Contexto

Hasta Sprint 2, Nadir ya valida varias intuiciones:

- `core/` puro funciona bien para física y framing.
- `feeds/` async tipados sostienen integraciones reales sin contaminar `core/`.
- CLI y MCP son superficies ligeras que reutilizan el mismo dominio.

La pregunta abierta ya no es "qué cálculo astronómico añadimos", sino **cómo usa realmente Nadir un astrónomo desde su IA favorita**.

Escenario objetivo:

> "Me voy tres noches a Gredos, llevo un Newton 200/1000, una ASI533MC y filtro dual-band. Quiero galaxias y una o dos nebulosas agradecidas. ¿Qué harías?"

La IA anfitriona debe poder:

1. entender intención y restricciones;
2. traducirlas a inputs estructurados;
3. usar Nadir para calcular noche, Luna, visibilidad, ranking y framing;
4. devolver un plan claro, razonado y replanteable.

Fuerzas sobre la mesa:

1. **Interoperabilidad real**. Nadir tiene que funcionar bien con varias IAs/hosts, no solo con una experiencia "Nadir chat" propia.
2. **Explicabilidad**. La comunidad astronómica tolera mejor una recomendación cuando entiende por qué.
3. **Testabilidad**. Un planificador nocturno tiene que ser verificable con inputs y outputs deterministas; un agente escondido dentro del MCP lo hace más opaco.
4. **Coste de contexto**. Un host con muchos servidores MCP no puede cargar docenas de tools diminutas y text-only sin degradar rendimiento.
5. **Camino a comunidad**. Un servidor de capacidades reusable encaja mejor con ecosistemas MCP y marketplaces que un agente fuertemente acoplado a un cliente.

## Por qué no otras opciones

### Descartado: agente interno dentro de `nadir.mcp`

Parecería cómodo: el host llama una sola tool, y un agente oculto resuelve todo. **Pero rompe cuatro cosas importantes**:

1. **Difumina responsabilidades**: la conversación vive en el host, pero el razonamiento multi-step quedaría duplicado dentro del servidor.
2. **Hace el sistema menos visible**: el usuario y el host pierden trazabilidad sobre qué subpasos ocurrieron.
3. **Complica los tests**: ya no validamos funciones puras y planners deterministas, sino un comportamiento agentic más volátil.
4. **Acopla producto y protocolo**: el MCP deja de ser una capa de capacidades para convertirse en una caja negra.

### Descartado: tools-only, sin resources ni prompts

Es viable para demos pequeñas, pero deja valor sobre la mesa:

- los **resources** sirven para exponer esquemas, guías y catálogos con `audience`/`priority`;
- los **prompts** sirven para ofrecer workflows explícitos como `/plan-night-session`;
- ambos reducen fricción para hosts y humanos sin meter inteligencia escondida.

### Descartado: exponer todos los feeds crudos como tools MCP

La arquitectura interna puede tener muchos adaptadores, pero la superficie MCP pública debe hablar el lenguaje del astrónomo. Exponer `fetch_noaa_json`, `get_open_meteo_hourly`, `query_catalog_row` y veinte variantes más **infla el catálogo, aumenta tokens y obliga al host a reconstruir dominio que ya debería vivir en Nadir**.

## Consecuencias

**Se hace más fácil:**

- conectar Nadir a distintos hosts sin rehacer la lógica conversacional;
- testear el planificador nocturno con entradas y salidas conocidas;
- añadir prompts y resources como aceleradores UX sin tocar el contrato fundamental;
- soportar programmatic tool calling porque las outputs estarán tipadas;
- evolucionar hacia un agente propio en otra capa sin reescribir el servidor MCP.

**Se hace más difícil:**

- la superficie MCP pública requiere más diseño intencional: nombres, esquemas, output schemas, recursos y prompts bien escritos;
- algunas "comodidades mágicas" se desplazan al host, que tendrá que hacer clarifying questions y composición;
- hay que resistir la tentación de exponer herramientas internas demasiado pronto.

## Superficie MCP objetivo

### Tools públicas mínimas (v1 del planificador nocturno)

1. `resolve_place(query)`  
   Normaliza nombre de sitio a coordenadas, elevación y zona horaria operativa.

2. `night_overview(place, date, preferences?)`  
   Resumen de oscuridad útil, Luna, meteo y calidad esperada de la noche.

3. `target_observability(target, place, date_or_window, equipment?)`  
   Ventanas, altura, culminación, separación lunar, encaje de dificultad.

4. `rank_targets(place, date_or_window, equipment, preferences)`  
   Shortlist puntuado y explicable.

5. `build_session_plan(place, window, equipment, preferences)`  
   Plan ordenado de sesión con alternativas y justificación.

6. `frame_target(target, place, when, equipment)`  
   Framing/FOV, sampling y SVG opcional.

### Resources recomendados

- `nadir://docs/capabilities`
- `nadir://docs/night-planning-playbook`
- `nadir://docs/scoring-model`
- `nadir://schemas/equipment-profile`
- `nadir://schemas/session-preferences`
- `nadir://schemas/session-request`
- `nadir://catalog/featured-targets/{season}`

### Prompts recomendados

- `plan_night_session`
- `replan_session_after_conditions_change`
- `compare_sites_for_trip`
- `explain_plan_for_beginner`

## Principios operativos derivados de MCP

1. **Tools = model-controlled**. Son la interfaz ejecutable principal.
2. **Prompts = user-controlled**. Son workflows invocables, no instrucciones ocultas.
3. **Resources = application-driven**. El host decide cómo incluirlos o surfacarlos.
4. **Schemas explícitos y outputs estructurados** siempre que merezca composición.
5. **Orden estable y naming estable** en el catálogo de tools para favorecer caché y DX.
6. **Errores accionables**: si el host puede corregir y reintentar, la tool debe devolver un error útil, no una excepción opaca.
7. **Read-only first**. Nadir recomienda y calcula; no muta sistemas de terceros en esta fase.

## Action items

- [ ] Crear `docs/design/2026-04-26-nadir-mcp-night-planner.md` con journeys, surface y schemas.
- [ ] Introducir capa `nadir.planner/` para scoring y construcción de planes nocturnos.
- [ ] Añadir resources MCP para capacidades, esquemas y guías de workflow.
- [ ] Añadir prompts MCP para workflows explícitos de planificación.
- [ ] Revisar las tools públicas actuales para dotarlas de `outputSchema` donde aplique.
- [ ] Mantener el catálogo MCP público pequeño, estable y orientado a tareas.
- [ ] Añadir smoke tests con MCP Inspector y casos de error/argumentos incompletos.

## Referencias

- [MCP Tools specification](https://modelcontextprotocol.io/specification/draft/server/tools)
- [MCP Resources specification](https://modelcontextprotocol.io/specification/2025-06-18/server/resources)
- [MCP Prompts specification](https://modelcontextprotocol.io/specification/draft/server/prompts)
- [MCP client best practices](https://modelcontextprotocol.io/docs/develop/clients/client-best-practices)
- [MCP security best practices](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices)
- [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector)
- [ADR-0001 — Contrato de la capa feeds](./0001-feeds-layer-contract.md)
- [ADR-0002 — Abstracción `Target` y frontera de astropy](./0002-target-abstraction-and-ephemeris-boundary.md)
