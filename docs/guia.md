# Guía de Nadir

[English](guide.md) · [Volver al README](../README.es.md)

Instalación alternativa, configuración de clientes, uso detallado y privacidad.

## Instalación

### Paquete Python

Instala Nadir desde [PyPI](https://pypi.org/project/nadir-astro/) con
[`uv`](https://github.com/astral-sh/uv) y Python 3.12. La primera instalación
necesita internet.

```bash
uv tool install --python 3.12 nadir-astro
nadir-mcp --check
nadir mcp-config
```

La comprobación lee el catálogo y enumera las herramientas sin abrir puertos.
Si el sistema no encuentra los comandos, `uv tool dir --bin` muestra la carpeta
de los ejecutables. Para desinstalar usa `uv tool uninstall nadir-astro`.
Con el paquete instalado, omite `uv run` en los ejemplos siguientes.

Para trabajar desde el código fuente con Python 3.12 o posterior, usa

```bash
git clone https://github.com/Vasallo94/nadir-astro.git
cd nadir-astro
uv sync --locked
```

Verifica que arranca:

```bash
uv run nadir --help
uv run nadir-mcp                 # arranca el servidor MCP en stdio
```

### Extensión autónoma · experimental

En un Mac con Apple Silicon y un cliente que admita extensiones MCPB binarias,
selecciona `nadir-astro-0.0.2-darwin-arm64-pyinstaller.mcpb` en la opción de
importar extensiones. Revisa los permisos y pide «Resuelve M 31 con Nadir».
La respuesta esperada es NGC 224. Python, las bibliotecas científicas y el
catálogo van incluidos. No se necesita instalar `uv`, crear una cuenta ni
configurar un servidor.

Esta compilación de prueba no está notarizada por Apple. El cliente o macOS
pueden rechazarla. Si ocurre, conserva las protecciones del sistema y usa
una de las alternativas siguientes. Instala solo una variante por cliente.
Consulta [los límites y las pruebas de distribución](https://github.com/Vasallo94/nadir-astro/blob/main/docs/distribution.md)
y [qué datos salen del equipo](#privacidad-y-servicios-externos).

La [compilación automática](https://github.com/Vasallo94/nadir-astro/blob/main/docs/distribution.md#compilación-automática-con-pyinstaller)
está preparada para Windows x64, Linux x86-64 y Mac Intel. La disponibilidad
de cada extensión depende de que su trabajo de GitHub Actions termine con éxito.

### Extensión con uv · experimental

Si tu cliente importa extensiones MCPB y puede ejecutar [`uv`](https://github.com/astral-sh/uv),
elige **Importar extensión** o la opción equivalente y selecciona
`nadir-astro-0.0.2.mcpb`. Revisa los permisos antes de habilitarla.
No necesitas una cuenta de Nadir, una URL ni editar JSON.

El primer arranque requiere conexión para descargar Python 3.12 y las
dependencias que falten. El cliente debe poder crear un entorno en la carpeta
de la extensión. Después, prueba «Resuelve M 31 con Nadir». El resultado
esperado es NGC 224.

Las herramientas locales permiten modificar perfiles y leer cabeceras FITS
en carpetas seleccionadas. Consulta [qué datos salen del equipo](#privacidad-y-servicios-externos).
Si el cliente no encuentra `uv` o rechaza el archivo, usa la instalación
del paquete de abajo. Evita registrar ambos métodos en el mismo cliente.
Para quitar la extensión, desactívala y elimínala desde el cliente.
El perfil de Nadir se guarda por separado.

La extensión está en pruebas. La [ficha de distribución](https://github.com/Vasallo94/nadir-astro/blob/main/docs/distribution.md)
describe la preparación para catálogos y las verificaciones pendientes.

## Integración con un cliente MCP

Elige según lo que admita tu cliente. Para Claude, ChatGPT o herramientas de
Google comprueba primero si la aplicación y la cuenta aceptan un proceso
local o una URL MCP. No se ha certificado ninguna aplicación concreta.

| Si el cliente pide… | Usa… |
|---|---|
| Un comando local y sus argumentos | `uv run nadir mcp-config --layout entry` |
| JSON con `mcpServers` | `uv run nadir mcp-config` |
| JSON con `servers` | `uv run nadir mcp-config --layout servers` |
| Una URL de servidor MCP | La URL HTTPS de tu despliegue, terminada en `/mcp` |

El generador imprime JSON con el intérprete de la instalación actual.
Incorpora solo la entrada de Nadir a tu configuración y conserva los demás
servidores. Regenera la entrada si mueves la instalación. Añade `--portable`
para limitar las herramientas locales a las mismas que se sirven por HTTP.
Si instalas desde el repositorio con `uv tool install .`, ejecuta
`nadir mcp-config` desde esa instalación sin el prefijo `uv run`.

### Servidor portátil para clientes que piden una URL

Para una prueba local, `uv run nadir-mcp --transport http` escucha en
`http://127.0.0.1:8000/mcp` por defecto. Un cliente alojado en la nube
necesita una dirección accesible desde su red. El repositorio incluye un
[Dockerfile](../Dockerfile) para alojar el servicio. No hay un servidor público
incluido. El contenedor acepta la variable `PORT` y escucha en todas sus
interfaces. **El contenedor exige OAuth incluso si publicas el puerto solo
en loopback.** Sustituye los valores de [la plantilla](https://github.com/Vasallo94/nadir-astro/blob/main/deploy/oauth.env.example)
por los del proveedor de identidad y guárdalos en `.env.local`.

```bash
docker build -t nadir-mcp .
docker run --rm --env-file .env.local nadir-mcp --check
docker run --rm --env-file .env.local -p 127.0.0.1:8000:8000 nadir-mcp
```

Nadir valida tokens de acceso de un proveedor externo. La
[guía de despliegue](https://github.com/Vasallo94/nadir-astro/blob/main/deploy/README.md) explica el registro del cliente,
la audiencia, los permisos y la pasarela HTTPS. El operador del servidor
recibe las coordenadas y el equipo que envíes. Para clientes que acepten
JSON HTTP usa `nadir mcp-config --remote https://nadir.example.org` con
tu propio dominio. Nunca incluyas tokens en la URL.

El modo portátil ofrece ocho herramientas de solo lectura para resolver
objetos, calcular escala, campo y muestreo, comparar eclipses, resumir la
noche, ordenar objetivos y planificar sesiones de hasta 24 h. Indica
coordenadas y equipo explícitos, incluida la focal efectiva. No consulta
perfiles, FITS ni previsiones. Los ejemplos de guardado, calibraciones,
filtros del perfil y encuadre SVG requieren el modo local completo.

### Configuración manual de stdio

Si prefieres arrancar con `uv`, ajusta la ruta absoluta de tu copia.

```json
{
  "mcpServers": {
    "nadir": {
      "command": "uv",
      "args": ["run", "--directory", "/ruta/absoluta/a/nadir-astro", "nadir-mcp"]
    }
  }
}
```

Comprueba la conexión pidiendo al agente que resuelva M 31 con
`nadir_resolve_target`. El resultado debe identificar NGC 224. Funciona sin
perfil y sin red una vez instaladas las dependencias.

Para indicar un lugar sin guardarlo, usa por ejemplo
`{"name":"Ejemplo","latitude":-34,"longitude":18,"elevation_m":20}`.
Las coordenadas se expresan en grados decimales, con norte y este positivos.
Indica la zona horaria en cada fecha mediante `Z` o un desplazamiento UTC.

El planificador responde con el mismo desfase que pongas en `start`. Si esa noche
cambia la hora, los instantes posteriores al cambio conservan el desfase inicial.
La versión 0.0.1 responde siempre en UTC.

Para una sesión visual sin perfil, pasa estos campos a `nadir_build_session_plan`
junto con `location`, `start` y `end`.

```json
{
  "preferences": {"mode": "visual"},
  "telescope": {"focal_mm": 1000, "aperture_mm": 200},
  "eyepiece": {"focal_mm": 20, "afov_deg": 50}
}
```

El aumento es 50× y el campo real estimado es 1°. Para un ocular zoom, indica
la focal seleccionada y su campo aparente. La estimación divide el campo
aparente por el aumento y puede diferir del campo medido. El plan de cielo
profundo requiere oscuridad astronómica (Sol a −18° o menos).

### Privacidad y servicios externos

Estos envíos corresponden al modo local completo. El modo portátil realiza
los cálculos en el servidor MCP sin consultar a esos proveedores.

| Operación | Información enviada |
|---|---|
| Previsión, ranking y planificación | Coordenadas sin redondear y fechas UTC a Open-Meteo |
| Buscar un lugar o preparar un alta con `nadir_register_missing` de tipo `location` | Consulta a Nominatim y coordenadas a Open-Meteo para la elevación |
| Actividad solar | Consulta a NOAA SWPC sin datos del sitio |

Para mantener un alias privado, guarda las coordenadas directamente con
`nadir_save_location`. El encuadre, las efemérides y la observabilidad por MCP
funcionan sin red con coordenadas o un sitio guardado. El cliente recibe los
datos que consulta. Los registros HTTP del anfitrión pueden incluir las URL
completas con sus parámetros.

### ¿Hay cuatro horas seguidas para montar el equipo?

En `nadir_get_night_overview`, consulta `weather_summary.clear_windows` y
busca un tramo de al menos 240 minutos en `longest_clear_minutes`.
`clear_dark_minutes` suma todos los tramos, aunque estén separados.
`cloudiest_window` indica el primer intervalo de mayor nubosidad prevista.

Se cuentan los intervalos de oscuridad astronómica con menos del 30 % de
nubosidad prevista. Cada valor horario se aplica a la hora que empieza en
esa marca. Un hueco interrumpe el tramo. Si falta previsión para parte
de la oscuridad, las valoraciones meteorológica y global son `unknown`.
Sin oscuridad, la noche se califica como `poor` para cielo profundo.
El plan mantiene los horarios astronómicos y avisa si un bloque queda
total o parcialmente fuera de los tramos con poca nubosidad. Comprueba
también el viento, la humedad y las condiciones locales.

### Rocío y seeing

Pide a tu agente «¿A qué hora conviene revisar el objetivo por rocío?».
En `weather_summary.dew_risk_windows`, Nadir señala los tramos en que la
temperatura prevista del aire queda a 2 °C o menos del punto de rocío.
Es un aviso orientativo. La temperatura del cristal puede ser diferente.
El plan marca los bloques afectados, incluso con cielo despejado.
Si faltan datos y ningún tramo conocido activa el aviso, `dew_risk` vale
`null`.

Para ver el detalle, usa `include_hourly=true` en `nadir_get_night_overview`.
Las filas de `weather_summary.hourly` incluyen el viento en superficie y a
250 hPa en km/h. Consulta `wind_250hpa_coverage` antes de interpretar el pico.
El viento en altura aporta contexto. El seeing en segundos de arco requiere
una estimación independiente.

Para un equipo de 480 mm de focal y píxel de 3,76 µm, prueba
`nadir_check_sampling(focal_mm=480, pixel_um=3.76, expected_seeing_arcsec=2)`.
Con esa hipótesis, la anchura a media altura equivale a 1,24 píxeles.
La banda orientativa de muestreo adecuado para el equipo es de 2,26″ a
4,85″. El encuadre devuelve la hipótesis usada en `assumed_seeing_arcsec`
(2″ por defecto).

### Observar entre edificios o árboles

En `location` o al guardar un sitio, indica una altura uniforme con
`horizon_obstruction_deg` o varios pares de acimut y altura en grados con
`horizon_profile`. Por ejemplo, `[[0,45],[90,22],[180,38],[270,45]]`
describe el norte, este, sur y oeste. El perfil tiene prioridad y se interpola
entre puntos, incluido el paso por el norte. Añade puntos a ambos lados de
obstáculos estrechos. Usa 0 para el norte y omite 360.

La observabilidad, el ranking y el plan respetan estos límites. Si
`peak_blocked_by_horizon` vale `true`, el máximo geométrico está oculto.
Consulta `above_threshold_windows` para los tramos despejados y
`horizon_blocked_windows` para el tiempo perdido por encima de la altura mínima.
El encuadre y los cálculos de eclipses siguen siendo geométricos.

## Uso rápido — CLI

```bash
# Cálculo de sampling
uv run nadir sampling --focal 1000 --pixel 3.76 --seeing 2.0
# → Scale: 0.776 arcsec/px ; Nyquist: 1.55" ; Verdict: well-sampled

# Campo de visión
uv run nadir fov --focal 1000 --width 11.31 --height 11.31
# → FOV: 0.648° x 0.648°

# Encuadre de M 31 desde Teruel
uv run nadir frame --target "M 31" --place "Teruel" \
                   --when 2026-10-15T22:00:00Z --focal 1000 --aperture 200 \
                   --pixel 3.76 --sensor-w 11.31 --sensor-h 11.31

# Snapshot solar en vivo
uv run nadir sun

# Eclipse del 12 de agosto de 2026 desde coordenadas
uv run nadir eclipse --date 2026-08-12 --lat 42.546 --lon -6.591 \
                     --elevation 540 --tz Europe/Madrid

# Comparar sitios guardados
uv run nadir eclipse --date 2026-08-12 \
                     --location ponferrada --location sanabria \
                     --tz Europe/Madrid
```

Las circunstancias del eclipse son geometría de planificación, no una
predicción besseliana de precisión. Cerca del borde de la totalidad hay que
contrastarlas con una fuente oficial. La altura y el azimut son geométricos:
comprueba manualmente que el horizonte oeste real esté despejado.

## Uso desde el asistente (MCP)

Una vez conectado, basta con preguntar en lenguaje natural:

> *"Encuádrame M 31 desde mi sitio habitual esta noche."*

El agente lee `nadir://user/profile`, encuentra tu `default_location` y tu
`default_imaging_setup`, llama a `nadir_compose_frame(target="M 31", when=...)`
y te muestra el SVG resultante.

> *"Plan de sesión para esta noche, modo showpiece imaging."*

Llama a `nadir_build_session_plan` con tus defaults y devuelve los 4 mejores
targets ordenados por timing práctico. En modo imaging, cada target planificado
incluye una recomendación de adquisición.

> *"Con mi dual-band, dime una secuencia para NGC 6888 de dos horas."*

Llama a `nadir_recommend_acquisition` o usa `nadir_build_session_plan`, que ya
incluye recomendaciones de exposición, frames, dithering, filtro y autofocus.

> *"Compara mis sitios para el eclipse del 12 de agosto y avísame si el Sol queda demasiado bajo."*

Llama a `nadir_eclipse_circumstances`, descarta como observables los máximos
bajo el horizonte y ordena los sitios visibles. Cerca del borde de la banda se
debe contrastar el resultado con elementos besselianos oficiales.

> *"Igual que mi setup pero con la barlow 2x, a ver cómo queda M 13."*

`nadir_compose_frame(target="M 13", setup="newton-asi533", barlow=2.0)`.
Si te gusta el combo, te ofrecerá guardarlo como setup nuevo.

### Comparar objetivos

`nadir_target_observability` devuelve por defecto un resumen con los intervalos
por encima de la altura mínima (`above_threshold_windows`). Se estiman cada
cinco minutos, interpolando los cruces de altura, e incluyen el día.
La última muestra coincide con el fin de la sesión. Si el máximo cae en un
extremo, el tránsito puede quedar fuera. Solicita `include_curve=true` para recuperar
la curva completa. Para planificar con oscuridad astronómica usa
`nadir_rank_targets`, que descarta objetos sin minutos aprovechables.

Con `preferences.session_style="showpiece"` se usan destacados de ambos
hemisferios. Las mismas fechas comparten catálogo y la ubicación determina
qué se ve. En visual se valora la apertura y si el objeto cabe en el ocular.
En fotografía se valoran el encuadre y la continuidad. Compara los minutos
totales con el tramo recomendado alrededor del máximo de altura útil.

Puedes pasar solo `latitude` y `longitude` en `location`. El máximo muestreado
se muestra también en `culmination_at_input_offset` si los extremos tienen el
mismo desfase UTC. Si cambia, consulta `culmination_time`.
Para un objeto de cielo profundo, envía el telescopio junto con la cámara o
el ocular. Consulta el campo en grados en `field_of_view` y los aumentos en
`magnification` para visual. Si `fits_entire_target` es `null`, faltan datos
o el encuadre puede depender de la orientación. Con solo el telescopio,
`equipment_warning` explica qué falta. La valoración `rating` mide la
geometría del cielo y prescinde del equipo y de la meteorología.

Prueba «Cabeza de Caballo», «Cúmulo de la Roseta» o «Pléyades». Si falta el
diámetro angular, `target_fits_in_frame` vale `null` y el SVG solo marca la
posición. Consulta las [referencias del catálogo](https://github.com/Vasallo94/nadir-astro/blob/main/src/nadir/data/opennc/README.md).

### ¿Cabe si giro la cámara?

Para un objeto individual con ambos ejes conocidos, consulta
`nadir_compose_frame` o `field_of_view` en `nadir_target_observability`.
`rotation_fit.fits` evalúa la elipse completa del catálogo, centrada y sin
margen. El SVG muestra la mejor orientación relativa. El ranking fotográfico
también la tiene en cuenta. El indicador conservador `target_fits_in_frame`
sigue exigiendo que el diámetro ocupe menos del 90 % del lado corto.

`angle_to_width_deg` es el ángulo entre el eje mayor y el ancho del sensor.
Para orientar la cámara en el cielo, usa `sensor_width_pa_deg`, medido desde
el norte hacia el este. Si falta la orientación del catálogo, este último
valor es `null`. Para NGC 1499 en 2,24° × 1,50°, incluso a 32,22° relativos
queda fuera parte de la extensión catalogada de 160′ × 40′.

### ¿Qué darks, flats y bias me faltan?

Elige una carpeta de lights y, para cada tipo de calibración que quieras
comprobar, otra carpeta y un total deseado por configuración. Puedes combinar
las opciones de ambos ejemplos. Las cantidades son ilustrativas.

```bash
uv run nadir calibration-gaps --lights-dir ./lights --darks-dir ./darks --darks-per-set 20
uv run nadir calibration-gaps --lights-dir ./lights --flats-dir ./flats --flats-per-set 25 --bias-dir ./bias --bias-per-set 50
```

Añade `--json` para obtener los datos estructurados. En MCP usa
`nadir_calibration_gaps` con `lights_dir` y los pares que necesites
(`flats_dir` y `flats_per_set`, `bias_dir` y `bias_per_set`, o
`darks_dir` y `darks_per_set`). Usa carpetas separadas con rutas
absolutas del equipo donde se ejecuta Nadir. El cliente recibe recuentos y
ajustes de captura. La lectura local recorre subcarpetas y consulta cabeceras
primarias de imágenes FITS 2D sin comprimir (`.fit`, `.fits`, `.fts`).

Cada grupo exige coincidencia de cámara, ganancia, offset, binning y
dimensiones. También se comparan la temperatura objetivo, el origen
del recorte y el modo de lectura cuando constan. Revisa `needs_review` y los
descartes antes de dar por cubierta la sesión. Usa tomas individuales y
comprueba la identidad de la cámara si tienes varias del mismo modelo.

- Los darks requieren la misma exposición y temperatura objetivo.
- Los flats se separan por filtro y por telescopio, focal y rotación cuando
  constan. Sin `FILTER` el light queda fuera del cálculo de flats. Verifica
  el tren óptico, el foco, el polvo y la iluminación antes de reutilizarlos.
- Los bias se cuentan una vez por ajuste de cámara, aunque cambien el filtro
  o la exposición de los lights. Comprueba que tu cámara admite bias y que
  las tomas son adecuadas. Los dark flats quedan fuera del cálculo.

Si faltan flats o bias o hay lights sin clasificar, `capture_seconds` es
`null`. `dark_capture_seconds` conserva la integración de los darks conocidos.
Nadir no controla la cámara ni modifica imágenes.
