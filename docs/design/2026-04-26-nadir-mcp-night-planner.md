# Nadir — uso por MCP y superficie del planificador nocturno

**Fecha:** 2026-04-26
**Autor:** Enrique Vasallo
**Estado:** Draft listo para implementación incremental
**ADR de respaldo:** [ADR-0003](../adr/0003-nadir-mcp-capability-server.md)

---

## Resumen ejecutivo

Nadir se usará principalmente como **servidor MCP conectado a la IA favorita del astrónomo**. El usuario conversa con Claude, ChatGPT, Cursor o cualquier host compatible; el host usa Nadir para resolver la parte astronómica de forma determinista.

La tesis de producto es:

> Nadir no es "otro chat"; Nadir es el **cerebro astronómico** que ayuda a la IA anfitriona a contestar una pregunta muy concreta:  
> **"¿Qué merece la pena observar esta noche, desde aquí, con este equipo, y en qué orden?"**

## Objetivo de experiencia

Experiencia ideal:

1. El usuario conecta `nadir-mcp` a su host.
2. Le escribe algo natural:
   - "Me voy dos noches a Gredos con un Dobson 250 y quiero visual."
   - "Estoy en Menorca esta semana con un refractor 72ED y una 533MC; dame plan de foto."
3. La IA aclara solo lo necesario:
   - modo visual o foto,
   - fechas,
   - preferencias,
   - restricciones.
4. La IA usa Nadir para:
   - normalizar sitio,
   - entender la noche,
   - evaluar targets,
   - ordenarlos,
   - proponer plan y alternativas,
   - explicar por qué.
5. Si cambian las condiciones, replantea sin perder contexto.

Nadir debe sentirse como **infraestructura de decisión astronómica**, no como un conjunto de calculadoras inconexas.

## Reparto de responsabilidades

| Capa | Responsabilidad |
|------|------------------|
| Usuario | Expresa intención, gustos, restricciones y contexto real |
| IA anfitriona | Conversación, clarifying questions, narrativa, decisiones blandas |
| `nadir.mcp` | Descubribilidad MCP: tools, resources, prompts |
| `nadir.planner` | Ranking, scoring, heurísticas y construcción de planes |
| `nadir.core` | Física, efemérides, observabilidad, framing, compatibilidad |
| `nadir.feeds` | Meteo, catálogos, geocoding y demás I/O externo |
| `nadir.agent` | Opcional futuro; nunca requisito para el MCP |

## Principio rector MCP

El protocolo ya separa bien las piezas, y Nadir debe respetarlo:

- **Tools**: model-controlled. Son la interfaz canónica y ejecutable.
- **Prompts**: user-controlled. Son aceleradores de workflow, no la lógica principal.
- **Resources**: application-driven. Son contexto reutilizable y descubrible.

Eso implica:

- la planificación nocturna **no debe depender** de que el cliente soporte prompts;
- la IA anfitriona **sí debe poder** resolver el flujo completo solo con tools;
- prompts y resources mejoran onboarding, consistencia y DX.

## Journey canónico

### Journey A — primera planificación de viaje

Usuario:

> "Me voy del 14 al 16 de julio a Albarracín. Llevo un Newton 200/1000, EQ6-R, ASI533MC y filtro dual-band. Quiero nebulosas y algún objeto agradecido para RGB si la Luna molesta."

Flujo ideal del host:

1. Lee o recuerda el recurso `nadir://docs/capabilities`.
2. Si faltan datos críticos, pregunta solo lo necesario:
   - duración por noche,
   - tolerancia a Luna,
   - si quiere automatización o plan manual.
3. Llama `resolve_place("Albarracín")`.
4. Llama `night_overview(...)` para cada noche.
5. Llama `build_session_plan(...)`.
6. Para los 2-3 targets más prometedores, opcionalmente llama `frame_target(...)`.
7. Devuelve:
   - plan por noche,
   - targets A/B,
   - ventanas recomendadas,
   - advertencias,
   - alternativa si la noche empeora.

### Journey B — replanteo rápido

Usuario:

> "Se ha levantado viento y hay más Luna de la que esperaba; replánteame esto para una sesión de 90 minutos."

Flujo:

1. La IA reutiliza inputs previos.
2. Llama `replan_session_after_conditions_change` prompt, o directamente `build_session_plan(...)` con preferencias actualizadas.
3. Devuelve una versión más robusta:
   - menos targets,
   - mayor altura,
   - objetos brillantes o compactos,
   - secuencia más corta.

## Superficie MCP propuesta

## Tools

### Filosofía

La surface pública debe ser:

- **pequeña**: evita inflar el contexto del host;
- **estable**: nombres y schemas duran;
- **componible**: outputs aptos para code mode y para chaining;
- **astronómica**: la unidad pública es la tarea del usuario, no el proveedor HTTP.

### Set mínimo recomendado

1. `resolve_place(query)`
   - Input: nombre libre de lugar.
   - Output: `ResolvedPlace`.
   - Uso: normalización y deduplicación del sitio.

2. `night_overview(place, date, preferences?)`
   - Output: resumen de oscuridad astronómica útil, Luna, previsión y calidad esperada.
   - Uso: decidir si la noche merece la pena.

3. `target_observability(target, place, time_window, equipment?)`
   - Output: rise/set, culminación, altitud útil, moon separation, dificultad relativa.
   - Uso: inspección puntual de un target.

4. `rank_targets(place, time_window, equipment, preferences)`
   - Output: shortlist con score por target y factores explicativos.
   - Uso: descubrir qué objetivos tienen más sentido.

5. `build_session_plan(place, time_window, equipment, preferences)`
   - Output: plan ordenado de sesión con segmentos temporales, razones y alternativas.
   - Uso: tool compuesta principal.

6. `frame_target(target, place, when, equipment)`
   - Output: FOV, sampling, fits, SVG opcional.
   - Uso: validar encuadre de finalistas.

### Tools que NO deberían ser públicas en v1

- wrappers crudos a Open-Meteo,
- wrappers crudos a catálogos remotos,
- utilidades puramente internas de scoring,
- herramientas de mantenimiento o refresh de fixtures,
- variantes triviales que fragmenten en exceso el catálogo.

## Resources

### Objetivo

Dar a hosts y usuarios una forma de descubrir:

- qué sabe hacer Nadir,
- qué schemas espera,
- cómo interpreta score y supuestos.

### URI scheme

Usar esquema propio `nadir://` para recursos internos del dominio.

### Resources iniciales

1. `nadir://docs/capabilities`
   - Qué hace Nadir hoy.
   - Qué no hace todavía.
   - Qué tools son las canónicas.

2. `nadir://docs/night-planning-playbook`
   - Workflow recomendado para hosts y usuarios avanzados.

3. `nadir://docs/scoring-model`
   - Factores del ranking: altitud, oscuridad, Luna, encaje con equipo, dificultad.

4. `nadir://schemas/equipment-profile`
   - JSON example + field semantics.

5. `nadir://schemas/session-preferences`
   - Tipos de targets, duración, modo visual/imaging, tolerancia lunar, altura mínima, etc.

6. `nadir://schemas/session-request`
   - Objeto canónico para `build_session_plan`.

7. `nadir://catalog/featured-targets/{season}`
   - Resource template para descubrimiento guiado.

### Annotations recomendadas

Usar `audience`, `priority` y `lastModified`:

- `audience=["assistant"]` para schemas y playbooks técnicos;
- `audience=["user","assistant"]` para guías generales;
- `priority` alta en `capabilities` y `session-request`;
- `lastModified` para que el host pueda priorizar recursos recientes.

## Prompts

### Papel correcto

Los prompts **no sustituyen** a las tools. Sirven para:

- exponer slash commands útiles,
- acelerar workflows repetibles,
- incrustar resources relevantes sin que el usuario tenga que buscarlos.

### Prompts iniciales

1. `plan_night_session`
   - Argumentos:
     - `destination`
     - `dates`
     - `equipment_summary`
     - `session_goal`
   - Comportamiento:
     - instruye al host a recopilar faltantes,
     - remite al schema `session-request`,
     - sugiere usar `resolve_place`, `night_overview`, `build_session_plan`, `frame_target`.

2. `replan_session_after_conditions_change`
   - Argumentos:
     - `original_plan`
     - `new_conditions`
   - Uso: replan rápido.

3. `compare_sites_for_trip`
   - Argumentos:
     - `candidate_sites`
     - `dates`
     - `equipment_summary`
   - Uso: elegir destino.

4. `explain_plan_for_beginner`
   - Argumentos:
     - `plan_json`
   - Uso: convertir una propuesta técnica en explicación didáctica.

### Ejemplo de forma de prompt

El prompt no debería meter instrucciones vagas del tipo "usa lo que veas". Debería:

1. identificar inputs obligatorios;
2. enlazar un resource con el schema del request;
3. sugerir la secuencia de tools;
4. pedir que la respuesta final incluya plan + razones + alternativa.

## Canonical request object

El host puede llegar a él a través de conversación libre, pero Nadir necesita una forma estructurada estable.

```json
{
  "place": {
    "name": "Albarracin",
    "latitude": 40.406,
    "longitude": -1.444,
    "elevation_m": 1182
  },
  "window": {
    "start": "2026-07-14T21:30:00+02:00",
    "end": "2026-07-15T03:30:00+02:00"
  },
  "equipment": {
    "mode": "imaging",
    "telescope": "Newton 200/1000",
    "mount": "EQ6-R",
    "camera": "ASI533MC",
    "focal_length_mm": 1000,
    "aperture_mm": 200,
    "pixel_um": 3.76,
    "sensor_width_mm": 11.3,
    "sensor_height_mm": 11.3,
    "filters": ["dual-band"]
  },
  "preferences": {
    "target_classes": ["emission_nebula", "galaxy"],
    "min_altitude_deg": 30,
    "session_style": "efficient",
    "max_targets": 4,
    "moon_tolerance": "medium"
  }
}
```

## Reglas de diseño derivadas de mejores prácticas MCP

## 1. Tool descriptions ricas

Cada tool debe explicar:

- qué resuelve,
- cuándo usarla,
- qué significan sus argumentos,
- qué devuelve.

El host no debería necesitar prompt engineering externo para "entender" Nadir.

## 2. `outputSchema` siempre que haya composición

La documentación oficial de MCP recomienda `outputSchema` para que los hosts validen y tipen respuestas. En Nadir esto es especialmente importante porque:

- el host puede querer encadenar varias tools;
- el modo programmatic/code mode se beneficia de tipos precisos;
- reduce ambigüedad en scores, ventanas y planes.

## 3. Texto + estructura

Cuando una tool devuelva estructura importante, el servidor debería favorecer outputs utilizables por máquina y, cuando la librería lo permita cómodamente, acompañarlos de una representación textual breve o serializada.

## 4. Orden y nombres estables

El catálogo MCP no debería reorganizarse arbitrariamente. Nombres, orden y semántica estables ayudan a hosts con caché de herramientas.

## 5. Surface pública contenida

La guía oficial para clientes MCP advierte del coste de cargar muchos tools. Inferencia aplicada a Nadir: **mejor 6 buenas tools que 25 wrappers pequeños**.

## 6. Read-only first

En esta fase, Nadir no debe escribir en sistemas de terceros ni lanzar automatizaciones irreversibles. Eso simplifica seguridad, aprobación y adopción comunitaria.

## 7. Validación fuerte

Inputs inválidos deben producir errores accionables:

- fechas ambiguas,
- lugar no resoluble,
- equipo incompleto,
- target fuera de catálogo,
- rango temporal imposible.

## 8. Recursos con buen etiquetado

No basta con publicar resources; deben ir anotados y pensados para descubrimiento real.

## 9. Prompts como workflows explícitos

Como los prompts son user-controlled por diseño del protocolo, no debemos esconder lógica crítica ahí. Deben ser atajos UX, no dependencias invisibles.

## 10. Preparado para code mode

Si un host usa programmatic tool calling, Nadir debería seguir funcionando bien:

- outputs estructurados,
- sin blobs textuales innecesarios,
- sin pasos artificiales,
- sin side effects inesperados.

## Cómo lo implementaría en FastMCP

FastMCP ya soporta `tool`, `resource` y `prompt`, así que no hay fricción de framework.

Patrón:

```python
from fastmcp import FastMCP

mcp = FastMCP("nadir")


@mcp.resource(
    "nadir://docs/capabilities",
    name="Nadir capabilities",
    mime_type="text/markdown",
)
def capabilities() -> str:
    return "..."


@mcp.prompt(
    name="plan_night_session",
    description="Guide the host through a complete night-planning workflow.",
)
def plan_night_session(
    destination: str,
    dates: str,
    equipment_summary: str,
    session_goal: str,
) -> list[dict]:
    ...


@mcp.tool(
    name="build_session_plan",
    description="Build an ordered night session plan for a place, window, equipment, and observing preferences.",
    output_schema={...},
)
async def build_session_plan(...) -> dict:
    ...
```

## Testing y calidad MCP

Además de `pytest`, el servidor debe validarse con MCP Inspector:

1. conectividad básica;
2. capabilities negotiation;
3. listado de resources/prompts/tools;
4. argumentos inválidos;
5. prompts con argumentos faltantes;
6. concurrencia razonable;
7. errores legibles.

Y para `stdio`:

- **nunca** loggear a stdout;
- usar stderr o logging a fichero.

## Roadmap sugerido

### Fase 1 — surface MCP canónica

- ADR + design doc
- resources base
- prompts base
- output schemas para tools existentes

### Fase 2 — planner nocturno v1

- `nadir.planner`
- `night_overview`
- `target_observability`
- `rank_targets`
- `build_session_plan`

### Fase 3 — ergonomía comunitaria

- catálogos curados
- modo visual / imaging / outreach
- `compare_sites_for_trip`
- presets de equipo

### Fase 4 — agente Nadir opcional

- `nadir.agent`
- usa el mismo core/planner
- no reemplaza la surface MCP

## Referencias

- [MCP Tools specification](https://modelcontextprotocol.io/specification/draft/server/tools)
- [MCP Resources specification](https://modelcontextprotocol.io/specification/2025-06-18/server/resources)
- [MCP Prompts specification](https://modelcontextprotocol.io/specification/draft/server/prompts)
- [MCP client best practices](https://modelcontextprotocol.io/docs/develop/clients/client-best-practices)
- [MCP security best practices](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices)
- [MCP build-server guide](https://modelcontextprotocol.io/docs/develop/build-server)
- [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector)
