# Validación científica y experiencia con agentes · 13 de diciembre de 2026

## Decisión

Priorizar que el observador reciba la fecha local, la duración útil y el
encuadre correctos. La repetición de una consulta con otro agente permite
separar un fallo del cálculo de un error al introducir el equipo o comunicar
el resultado. Las pruebas cubren escenarios simulados con perfiles vacíos.

## Contraste numérico

El [generador](../../scripts/reference_skyfield.py) usa Skyfield 1.55,
DE421 y la escala temporal incluida. Calcula [posiciones aparentes](https://rhodesmill.org/skyfield/api-position.html)
sin refracción y los [cruces del Sol por −18°](https://rhodesmill.org/skyfield/almanac.html).
La [prueba](../../tests/test_skyfield_reference.py) lee una
[referencia fija](../../tests/fixtures/skyfield_de421.json) sin red.
Se comparte la posición ICRS de partida. La comparación valida la transformación
de coordenadas, sin comprobar la astrometría original del catálogo.

Se evalúa el Sol al inicio y el objeto y su separación lunar doce horas después.
Las columnas angulares indican diferencias absolutas en segundos de arco.
Las dos últimas indican Nadir menos Skyfield en segundos de tiempo.

| Lugar y objeto | Inicio UTC de 2026 | Sol altura / acimut | Objeto altura / acimut | Luna | Inicio oscuridad | Fin oscuridad |
|---|---|---:|---:|---:|---:|---:|
| Ciudad del Cabo · M42 | 15 dic 12:00 | 2,28 / 4,46 | 1,48 / 4,45 | 1,61 | +2,31 | −2,66 |
| Quito · M45 | 15 dic 17:00 | 0,62 / 6,51 | 2,17 / 2,84 | 2,58 | +0,39 | +0,02 |
| Madrid · M31 | 15 oct 13:00 | 0,25 / 2,50 | 1,28 / 1,27 | 0,03 | +0,03 | +0,20 |
| Sídney · NGC 5139 | 15 jun 02:00 | 0,36 / 0,57 | 0,37 / 0,60 | 3,64 | −0,12 | −0,11 |
| Katmandú · M42 | 15 dic 06:00 | 0,16 / 3,43 | 0,02 / 5,20 | 1,66 | +0,34 | +0,54 |
| Chatham · M42 | 15 dic 00:00 | 0,31 / 6,83 | 0,10 / 4,47 | 1,70 | +2,93 | −5,08 |
| Tromsø · M31 | 19 mar 11:00 | 0,01 / 0,09 | 0,09 / 0,22 | 2,26 | +5,24 | −5,11 |

Las tolerancias de regresión son 0,01° y 60 s. La diferencia máxima en los
ocho cruces de las primeras cuatro ubicaciones bajó de 572 s a 2,66 s al
interpolar entre muestras de diez minutos. Con siete ubicaciones, el máximo
fue de 5,24 s en Tromsø. También se midieron los catorce cruces del centro
solar por +10° con muestras de cinco minutos. La mayor diferencia absoluta
fue de 0,68 s frente a la referencia redondeada al segundo (tolerancia de 15 s).

En Mahón, M31 descendía de 43° a las 00:05:11 UTC del 30 de noviembre en el
catálogo reducido. El ranking antes contaba diez minutos desde medianoche.
Ahora cuenta cinco y recorta el tramo al cruzar el umbral. También intersecta
los tramos de altura y oscuridad cuando ambos límites caen en el mismo paso.

Para repetir el contraste con dependencias ya disponibles localmente:

```bash
uv run --offline --script scripts/reference_skyfield.py
uv run --offline pytest tests/test_skyfield_reference.py tests/test_planner_scoring.py tests/test_mcp_contract.py
```

## Dos sesiones sin perfil

| Caso | Entrada | Resultado esperado de Nadir |
|---|---|---|
| Visual en español · Ciudad del Cabo | M42, 15 dic 21:00 a 16 dic 02:00 (+02:00). Dobson 200/1200, ocular 25 mm de 60° | Máximo muestreado el **16** a las 00:45, 61,4°. A 48× el campo estimado de 1,25° deja fuera parte de los 1,5° catalogados. |
| Fotografía en inglés · Quito | M45, 15 dic 19:00 a 23:00 (−05:00). Focal 135 mm, apertura 48,2 mm, sensor 23,5 × 15,6 mm, píxel 3,9 µm | Máximo muestreado el **15** a las 22:25, 65,6°. Cabe en 9,95° × 6,61°. |

Dos sesiones independientes de Codex usaron FastMCP. En visual hicieron falta
dos consultas de observabilidad y deducir el campo a partir del ocular. En
fotografía se consultó también el encuadre y apareció una hora local rotulada
como UTC en el SVG. Ahora el SVG convierte el instante a UTC y el
[contrato MCP](../../tests/test_mcp_contract.py) comprueba los dos casos en
una llamada por sesión, además de un cambio de hora con equipo incompleto.

En Ollama local se ofrecieron cuatro herramientas de FastMCP mediante un
adaptador de llamadas nativas. Se habilitaron observabilidad, resolución de
objetos, campo y escala de imagen, sin recursos ni memoria. Cada caso tuvo
hasta cinco turnos, temperatura cero, contexto de 4096 y 400 tokens de salida
por turno, con razonamiento desactivado. Se pidió contestar en el idioma de
la consulta e indicar el desfase horario.

En los primeros ensayos, exigir un nombre de lugar provocó reintentos de
Gemma. Qwen llegó a intercambiar apertura y focal. El esquema acepta ahora
coordenadas sin nombre y distingue ambas medidas. El resultado devuelve las
dimensiones utilizadas y el campo en grados. Si falta cámara u ocular, conserva
la geometría con una advertencia. Un ajuste indeterminado se expresa con
`null` cuando faltan dimensiones o puede influir la orientación.

### Última repetición local

| Modelo | Ciudad del Cabo | Quito |
|---|---|---|
| Qwen3-VL 8B Instruct Q4_K_M | Una llamada. Acertó las 00:45, los aumentos, el campo y el recorte. Indicó la fecha UTC y omitió que en hora local ya era día 16. | Dos llamadas. Acertó el campo y el ajuste. Dio el 16 a las 03:25 UTC, equivalente al 15 a las 22:25 locales, sin convertirlo. |
| Gemma 4 E4B | Se agotaron los 180 s de espera antes de recibir una llamada a herramienta. | La repetición se interrumpió antes de este caso. En el ensayo anterior calculó el campo por separado. |

El ensayo de Gemma queda inconcluso. Una espera agotada por el cliente
local no permite atribuir el fallo al cálculo astronómico. La prueba de
Qwen cubre una ejecución por caso con el contrato final. Conviene comprobar
por separado el instante físico y la fecha que leerá el observador.

## Segunda ronda con dos agentes Codex independientes

Cada agente descubrió las herramientas de FastMCP con un perfil temporal vacío.
Se usaron consultas locales en español e inglés, sin modelos locales ni servicios
externos. Ambos encontraron el mismo problema al terminar entre muestras.

| Sesión del 15 de diciembre | Resultado comprobado tras la corrección |
|---|---|
| Katmandú (+05:45), 19:00–23:03, M42, refractor 80/480 y ocular de 20 mm de 68° | Máximo de 53,90° a las 23:03. Supera 30° hacia las 20:35:32 y acumula 147 minutos completos. Cabe en 2,83° a 24×. |
| Chatham (+13:45), 22:00–01:13 del día 16, M42, refractor 100/600, reductor 0,8×, sensor de 23,5 × 15,6 mm | Máximo de 51,21° a las 01:13 del día 16. El encuadre y la observabilidad coinciden en 2,80° × 1,86° a 480 mm. |

Antes se perdían los tres minutos finales en ambos casos. El objeto seguía
subiendo. El máximo de la ventana no determina la hora de tránsito. En
Katmandú la valoración geométrica es baja porque no se superan 60° ni 180
minutos por encima del umbral, aunque el encuadre sea excelente.

El agente de Chatham detectó también que las etiquetas de muestreo estaban
invertidas. Con píxeles de 3,76 µm y seeing de 2″, la anchura a media altura
ocupa 1,24 píxeles a 480 mm, 2,00 a 775 mm y 12,89 a 5000 mm. Ahora se
clasifican, respectivamente, como submuestreo, muestreo adecuado y
sobremuestreo. La dirección del diagnóstico concuerda con la
[explicación de STScI](https://jwst-docs.stsci.edu/jwst-near-infrared-camera/nircam-operations/nircam-dithers-and-mosaics/nircam-subpixel-dithers/nircam-standard-subpixel-dithers).
El margen de tolerancia de Nadir de 1,4 a 3 píxeles es una heurística propia.
El seeing por sí solo no modela la respuesta óptica completa.

## Horizonte local y clientes MCP

Se tomó la [estimación anotada en noviembre](../feedback/USAGE_LOG.md#missing-feature-horizon-obstruction-should-be-a-profile-by-azimuth-not-one-number)
como ejemplo de un entorno con árboles y edificios. Se asignaron los cuatro
valores a los puntos cardinales, con interpolación lineal circular. El perfil
de prueba fue `[[0,45],[90,22],[180,38],[270,45]]`. En los tres lugares se
reutilizó la misma máscara para aislar su efecto. Las alturas no representan
mediciones de campo de esas ciudades. Ninguna prueba leyó el perfil personal.

Los clientes de los SDK MCP de Python y TypeScript descubrieron las 31
herramientas por `stdio`. Ambos devolvieron los mismos intervalos y estados
del máximo geométrico en las nueve consultas. Las cifras son minutos
completos por encima de la altura mínima, sin filtrar luz diurna.

| Caso del 15 de diciembre de 2026, horas UTC | Sin obstáculos | Uniforme 35° | Por acimut |
|---|---:|---:|---:|
| Mahón · M42, 18:00–06:00, mínimo 20°, Dobson 200/1200 con ocular de 25 mm y 60° | 464 | 270 | 269 |
| Madrid · Sol, 07:00–17:00, mínimo 10°, 80/800 y sensor de 11,3 mm de lado | 416 | 0 | 0 |
| Ciudad del Cabo · M42, 18:00–04:00, mínimo 20°, 100/600 con reductor 0,8× y sensor de 23,5 × 15,6 mm | 554 | 405 | 403 |

En Mahón el límite uniforme dio 21:25:33–01:56:28 UTC. Por acimut se obtuvo
20:39:55–01:09:51 UTC. Las duraciones casi coinciden, pero llegar a la
misma hora habría costado unos 46 minutos. En Madrid el máximo solar siguió
existiendo geométricamente, aunque quedó oculto durante toda la ventana.

El contraste independiente usó Skyfield y DE421, posiciones aparentes sin
refracción y `numpy.interp(period=360)`. Se buscaron cambios de signo entre
altura y el mayor de ambos límites con `almanac.find_discrete` y paso inicial
de un minuto. Los 14 cruces coincidieron con las referencias redondeadas al
segundo dentro de 1 s. La precisión depende de las muestras y de la forma
del horizonte. Cerca del cenit el acimut puede variar rápidamente.

Las [pruebas con FastMCP](../../tests/test_horizon.py) comprueban además
la persistencia en TOML, el paso por el norte, obstáculos entre muestras y
una obstrucción que divide la noche en dos tramos. En este último caso el
ranking y el plan evitan programar a través del obstáculo, con la previsión
simulada como ausente. La consulta individual muestrea cada cinco minutos y
el ranking cada diez. Los tramos se subdividen al cruzar vértices del perfil.
Si el máximo geométrico está oculto, la valoración individual conserva la
bonificación por duración y omite la del máximo.

## Primer contacto sin conocer Nadir · 26 de diciembre

Se repitió la prueba interrumpida el 14 de diciembre. Cuatro agentes nuevos
usaron FastMCP sin red y con el perfil vacío, dos antes y dos después de
cambiar los textos. Primero respondieron a «¿qué es y en qué me ayuda?» solo
con lo que muestra la conexión. Es una ejecución por caso con el mismo modelo.

| Caso | Antes | Después |
|---|---|---|
| Presentación | Deducida de los nombres de 32 herramientas | Tomada de las instrucciones del servidor |
| Sol en Soria, 40/400 y ocular de 20 mm | Tres consultas de observabilidad, dos encuadres rechazados y una cámara inventada para obtener el campo. Sin aviso de filtros | Una consulta de observabilidad. El aviso de filtros procede de Nadir |
| Wellington, 135 mm y cámara | Plan por defecto con cuatro objetos IC sin tamaño | Plan `showpiece` con dos objetos conocidos, demasiado pequeños para ese campo |

El último retoque de textos (planetas y Luna no disponibles, revisión de
`framing_label` y nombres australes) es posterior a estas ejecuciones.

Quedan problemas de cálculo o catálogo que los textos solo advierten:

- No hay previsión diurna para el Sol ni hora de salida de la Luna.
- La adquisición aconseja refrigeración y ganancia a quien usa una réflex y no
  tiene en cuenta la montura. Casi todas las horas se devuelven solo en UTC.

## Encuadre en el ranking · 26 de diciembre

El encuadre movía la nota de foto unos 13 puntos, frente a 35 de altura y 25
de duración. Ahora mueve hasta 40. El tope sigue siendo +10, así que un
objeto con encuadre `excellent` conserva su nota. Un objeto sin tamaño
conocido se puntúa como un encuadre malo y lleva un aviso.

Prueba con 135 mm, sensor APS-C, 8 de enero de 2027 y sin previsión:

| Lugar y estilo | Posición de M 42 antes | Después |
|---|---|---|
| Wellington, `showpiece` | 4 | 1 |
| Madrid, `showpiece` | Fuera de los 10 primeros | 3 |
| Wellington, `efficient` | Fuera de los 10 primeros | 4 |

En Wellington con `efficient`, nueve de los diez primeros no tenían tamaño
conocido. Ahora encabeza la lista Carina. Los pesos son una heurística propia,
no un modelo físico. La nota sigue sin medir lo vistoso que es un objeto: en
Madrid con `efficient` aparecen nebulosas IC extensas y poco conocidas. En
visual no cambia nada.

## Sol con ocular y cielo austral · 26 de diciembre

La observabilidad del Sol ya devuelve campo, aumentos y encuadre, con ocular o
cámara. El diámetro se toma en el instante de mayor altura de la ventana. El 26
de diciembre de 2026 son 32,53′. Con 400 mm y un ocular de 20 mm y 50° aparentes
salen 20 aumentos y 2,5° de campo, y el disco cabe entero.

Se añadieron nombres populares de 14 objetos australes, entre ellos la Gran
Nube de Magallanes, que faltaba en la captura de OpenNGC. Carina, Omega Centauri, 47 Tucanae
y otros objetos al sur de −40° figuran ahora en varias estaciones, porque desde
el sur siguen altos durante meses. La Gran Nube mide casi 11° en el catálogo y
no cabe con 135 mm en APS-C.

## Límites

El máximo de observabilidad se muestrea cada cinco minutos y sus intervalos
de altura pueden incluir luz diurna. Para tiempo útil en oscuridad se consulta
el ranking. Las etiquetas estacionales del catálogo se aplican por mes en
ambos hemisferios y la visibilidad se calcula en el lugar. La selección de
destacados sigue teniendo más objetos del norte. Quedan por contrastar cruces rasantes,
oculares reales y aplicaciones MCP de escritorio. Las pruebas no miden
las nubes ni la probabilidad de distinguir un objeto a simple vista. El
horizonte se aplica al centro del objeto o grupo. El encuadre y los cálculos
de eclipse siguen siendo geométricos.
