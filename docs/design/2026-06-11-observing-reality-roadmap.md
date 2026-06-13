# Nadir — Observing Reality Roadmap

**Fecha:** 2026-06-11
**Estado:** Roadmap de producto; Sprint 5 implementado

## Tesis

Nadir ya sabe contestar una parte importante de la pregunta astronómica:

> ¿Qué está alto, oscuro, lejos de la Luna y encaja en mi sensor?

El siguiente salto no debe ser "más catálogo" ni exigir instrumentación rara al
usuario. Debe ser que Nadir entienda mejor la realidad de una sesión desde un
observatorio doméstico:

- qué filtro tengo puesto;
- cuánto tiempo puedo exponer;
- qué secuencia meto en ASIAIR;
- qué zonas del cielo tengo contaminadas u obstruidas;
- qué montura/seeing/viento hacen viable una recomendación.

La medición instrumental del brillo de cielo (SQM, NixNox, TAS, etc.) es útil,
pero es nicho. Debe quedar como entrada avanzada opcional, no como requisito
para que el planificador sea bueno.

## Decisiones De Alcance

### No Hacer Del SQM El Camino Principal

Muchos usuarios no tienen SQM ni barridos de cielo. Nadir debe funcionar bien
con datos cualitativos:

- "hacia Valladolid tengo domo de luz";
- "el este está fastidiado por farolas";
- "hasta 25 grados al sur me tapa la casa";
- "desde el patio puedo mirar norte/oeste cómodo, sur peor".

Las mediciones reales se usarán como refinamiento avanzado cuando existan.

### Registrar Restricciones Observacionales En La Localización

La localización no debe ser solo lat/lon/elevación/Bortle. Debe poder guardar
restricciones prácticas del sitio:

- notas de contaminación por dirección;
- obstáculos por azimut y altura;
- zonas preferidas del cielo;
- notas de montaje ("patio", "terraza", "salida al campo", "horizonte bajo").

Primero se puede capturar como datos cualitativos estructurados simples. Más
adelante se podrá convertir en modelos numéricos.

## Sprint 5 — Filters & Acquisition Plans

**Estado:** Implementado en la primera capa práctica.

**Objetivo:** Que Nadir recomiende no solo qué target observar, sino cómo
capturarlo con el equipo real y el filtro real.

### 5.1 Filtros Como Entidad De Perfil

Añadir `filters.toml` al perfil con entradas como:

- `dual-band`
- `uv-ir-cut`
- `l-pro`
- `ha-7nm`
- `oiii-6nm`
- `sii-6nm`

Cada filtro debe tener:

- tipo: broadband, light-pollution, dual-band, narrowband, planetary, solar;
- bandas principales;
- compatibilidad: OSC, mono, visual;
- notas opcionales.

### 5.2 Scoring Sensible Al Filtro

El ranking debe cambiar cuando se pasa un filtro:

- nebulosas de emisión suben con dual-band/narrowband;
- galaxias bajan con dual-band y narrowband;
- cúmulos globulares y abiertos quedan neutros o ligeramente penalizados con
  filtros agresivos;
- Luna/cielo mediocre penalizan menos si el filtro es apropiado.

### 5.3 Plan De Adquisición

Añadir una salida de "acquisition recommendation" para targets finalistas:

- exposición recomendada;
- rango alternativo;
- número de frames para una duración dada;
- dither cada N frames;
- riesgo de saturación;
- recomendación de filtro;
- notas de enfoque/refocus;
- advertencias de meridian flip si aplica.

La salida debe ser agnóstica del software, pero fácilmente traducible a ASIAIR.

### 5.4 Plan ASIAIR

Añadir una tool o campo compuesto que devuelva un bloque operativo:

```text
Target: M51
Window local: 00:10-01:45 CEST
Frames: 45 x 120s
Gain: camera default / profile default
Dither: every 3 frames
Autofocus: before target and after large temperature change
Notes: broadband target; avoid dual-band
```

Nadir no debe intentar controlar ASIAIR. Debe producir una receta clara que un
humano pueda meter en ASIAIR.

### Implementation Notes

Sprint 5 implementa:

- filtros como entidad de perfil (`filters.toml`) y herramientas MCP para
  guardarlos, eliminarlos y consultarlos;
- resolución semántica de filtros legacy y de perfil;
- scoring sensible a compatibilidad target/filtro;
- recomendaciones de adquisición para imaging: exposición, frames, dithering,
  filtro, autofocus, notas y warnings;
- inclusión de adquisición en `nadir_build_session_plan`;
- tool MCP `nadir_recommend_acquisition` para pedir una receta operativa de un
  target y duración concretos.

Quedan fuera de Sprint 5, de forma intencionada:

- límites por montura, guiado, RMS, viento o seeing;
- obstáculos/horizonte y contaminación por dirección;
- importadores SQM/NixNox/TAS;
- control directo o export real de ASIAIR.

Esos puntos siguen en Sprint 6, Sprint 7 y Future Estructurado.

## Sprint 6 — Site Constraints & Qualitative Sky Model

**Objetivo:** Que el sitio real influya en las recomendaciones aunque el usuario
no tenga SQM.

### 6.1 Perfil Observacional Del Sitio

Añadir al perfil de localización campos opcionales:

- `preferred_azimuth_ranges`
- `bad_azimuth_ranges`
- `obstructions`
- `light_pollution_notes`
- `setup_notes`

Ejemplo conceptual:

```toml
[[obstructions]]
azimuth_start_deg = 90
azimuth_end_deg = 140
altitude_limit_deg = 25
reason = "house roof"

[[bad_azimuth_ranges]]
azimuth_start_deg = 20
azimuth_end_deg = 90
severity = "strong"
reason = "Valladolid / street lights"
```

### 6.2 Onboarding Conversacional Por MCP

El MCP debe poder preguntar o sugerir:

- "¿Qué direcciones tienes peores por contaminación lumínica?"
- "¿Hay árboles, paredes o tejados que tapen partes del cielo?"
- "¿Qué orientación prefieres para montar?"

Esto es más universal que importar CSVs de instrumentos.

### 6.3 Penalización En Ranking

El ranking debe penalizar targets que:

- estén gran parte de la sesión dentro de azimuts malos;
- culminen detrás de obstáculos;
- requieran mucha señal de banda ancha en direcciones contaminadas.

La explicación debe decirlo:

> "M51 está alta, pero cae hacia el NW donde tienes notas de domo de luz
> moderado; se mantiene recomendada por altura y separación lunar."

## Sprint 7 — Mount, Guiding & Conditions

**Objetivo:** Que Nadir deje de recomendar exposiciones abstractas y tenga en
cuenta la viabilidad mecánica.

### 7.1 Monturas Como Entidad De Perfil

Añadir `mounts.toml`:

- tipo;
- carga realista;
- guiado disponible;
- RMS típico;
- límite de exposición cómodo;
- si requiere meridian flip;
- notas de viento.

### 7.2 Viabilidad De Exposición

Cruzar:

- escala de imagen;
- seeing;
- guiding RMS;
- viento;
- focal;
- tipo de montura.

Salida:

- exposición recomendada;
- exposición máxima prudente;
- advertencia si el sampling o RMS hacen inútil alargar.

### 7.3 Condiciones Astronómicas Más Finas

Separar meteo general de calidad astronómica:

- seeing;
- transparencia;
- humedad/rocío;
- jet stream;
- polvo/aerosoles cuando haya feed viable.

## Sprint 8 — Lunar & Planetary

**Objetivo:** Abrir el dominio solar/lunar/planetario sin mezclarlo con DSO.

### Lunar

- fase;
- altura;
- terminador;
- libración;
- targets lunares por noche;
- recomendación de focal/barlow/cámara.

### Planetaria

- diámetro aparente;
- altura;
- fase;
- elongación;
- tránsito de GRS cuando aplique;
- oposición/cercanía;
- sampling planetario recomendado.

## Future Estructurado

### Advanced Sky Brightness

Estos features quedan fuera del camino principal:

- `nadir_estimate_sky_brightness(lat, lon)` usando Falchi 2016 / VIIRS DNB;
- importador de mediciones SQM/NixNox/TAS;
- mapas direccionales de brillo de cielo.

Si se implementan, deben ser adaptadores explícitos, no un "CSV universal"
frágil. Formatos candidatos:

- TAS/NixNox `.txt` y `.ecsv` como primer adaptador dogfood;
- CSV de SQM si se define un schema mínimo;
- formato interno normalizado `SkyBrightnessSample`.

### Multi-Night Planning

Planificar viajes y proyectos:

- repartir targets por noche;
- evitar repetir mala señal;
- asignar canales por Luna/transparencia;
- elegir entre dos ubicaciones candidatas.

### EAA Mode

Separar EAA de astrofoto larga:

- menos integración;
- targets brillantes;
- feedback rápido;
- tolerancia mayor a cielos mediocres.

### Exporters

Exportar planes a formatos externos:

- texto ASIAIR-friendly;
- CSV de sesión;
- Markdown de bitácora;
- quizá formatos específicos si un ecosistema los soporta.

### Community Profiles

Permitir compartir perfiles de equipo/sitios sin datos sensibles:

- setups de ejemplo;
- filtros populares;
- monturas comunes;
- sitios públicos de observación.

## Orden Recomendado

1. Sprint 5: filtros + adquisición/ASIAIR.
2. Sprint 6: restricciones cualitativas del sitio.
3. Sprint 7: montura/guiding/condiciones finas.
4. Sprint 8: lunar/planetaria.
5. Future: importadores SQM y atlas como capa avanzada.

Este orden maximiza utilidad para usuarios sin instrumental especializado y
mantiene la puerta abierta a análisis más científico cuando existan datos.
