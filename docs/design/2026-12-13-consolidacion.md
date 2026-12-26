# Nadir 0.1 · Consolidación antes de ampliar capacidades

El objetivo es que un observador pueda consultar el mismo cálculo desde la CLI
o desde un cliente MCP sin depender de un modelo, un perfil previo o instrucciones
privadas. Se mantiene la prioridad solar y la separación de responsabilidades
del [ADR-0003](../adr/0003-nadir-mcp-capability-server.md).

## Plan y criterios de aceptación

1. **Descubrimiento.** El cliente identifica campos, unidades y alternativas
   mediante las herramientas. Debe resolver M 31 sin conexión y pedir un resumen
   con coordenadas explícitas sin registrar el sitio.
2. **Fiabilidad.** Separar datos observados, previsiones y recomendaciones.
   Una fuente ausente debe ser reconocible. Las duraciones deben caber en la
   ventana y la separación lunar debe referirse al lugar y momento seleccionados.
3. **Rendimiento.** Mantener la suite por debajo de 15 segundos. Medir aparte
   el ranking del catálogo completo, indicando sitio, duración y trabajo incluido.
4. **Distribución.** Instalar la rueda en un entorno vacío fuera del repositorio,
   iniciar la CLI y descubrir herramientas mediante un proceso MCP por stdio.
5. **Validación externa.** El usuario se ocupa de la prueba de campo y de
   los clientes de escritorio. Los preparativos del viaje de diciembre ya
   aportaron casos reales. Reproducir las fricciones en pruebas locales.

## Inventario del contrato MCP

El inventario completo corresponde a stdio local. El [modo portátil](../../src/nadir/mcp/portable.py)
limita el registro a ocho herramientas sin perfiles, archivos de usuario o
consultas meteorológicas. La [prueba de transporte](../../tests/test_mcp_portable.py)
verifica Streamable HTTP en memoria, incluido el descubrimiento y la resolución
de M 31. El despliegue y las pruebas con aplicaciones reales quedan fuera
de esta validación.

| Grupo | Herramientas | Validación y límites |
|---|---:|---|
| Escala, campo y muestreo | 3 | Cálculos locales. El modo lucky imaging sigue usando seeing como aproximación. |
| Sol, lugar y objeto | 3 | Catálogo local y fuentes externas separadas. Quedan nombres populares sin resolver. |
| Encuadre individual y de grupos | 2 | Rotación de la elipse individual. Los grupos mantienen su caja de catálogo. |
| Resumen, ranking, plan y observabilidad | 4 | Esquemas, cobertura horaria, tramos de poca nubosidad, Luna y duración cubiertos. |
| Eclipse y adquisición | 2 | Estimaciones de planificación. Contrastar circunstancias cerca del borde de la totalidad. |
| Calibraciones | 1 | Inventario local de lights, darks, flats y bias FITS y tiempo conocido de darks pendientes. |
| Guardar y quitar entidades | 12 | Escritura local. Validar rechazos y recuperación con perfiles temporales. |
| Valores predeterminados | 3 | Comprobar por separado los modos visual y fotográfico. |
| Preparación e inspección de entradas | 2 | Verificar que un agente sin recursos pueda recuperar los campos desde las herramientas. |

El [test de contrato](../../tests/test_mcp_contract.py) comprueba el descubrimiento
de esquemas y una consulta desde el hemisferio sur con previsión simulada.
También hay pruebas de encuadre visual y fotográfico, de planes visuales sin
perfil y de recuperación ante un ocular incompleto. La comprobación de transporte
usa el SDK MCP en una instalación aislada y un cliente JSON-RPC mínimo por stdio.
Ambos descubren las herramientas sin instrucciones privadas.
Estas pruebas no evalúan las decisiones conversacionales de un modelo.

## Servidor MCP y recuperación

[server.py](../../src/nadir/mcp/server.py) conserva el arranque y las
importaciones públicas. Los módulos de astronomía, planificación y perfil
registran las herramientas en una instancia compartida. Los contratos, los
recursos de documentación y los recursos de usuario tienen módulos propios.

Las [pruebas de recuperación](../../tests/test_mcp_recovery.py) simulan
fallos de red, límites de uso, búsquedas sin resultados y respuestas inválidas.
Los errores de proveedores omiten las consultas. Los registros de HTTPX o
del cliente pueden incluir parámetros de petición. La guía
`nadir://docs/capabilities` detalla los destinos y los códigos de error.
Las operaciones de guardado se marcan como potencialmente destructivas
porque admiten sobrescritura y un reintento puede crear otro identificador.

## Interpretación del ranking

Solo se ordenan objetivos con al menos un minuto por encima de la altura
mínima en oscuridad astronómica. El tiempo total puede sumar varios tramos.
La ventana recomendada corresponde al tramo que contiene la mejor muestra.

La altura aporta hasta 35 puntos y el tiempo hasta 25. Al superar
80° o cuatro horas, cada grado o minuto adicional aporta una quinta parte de
lo que aportaba antes. El máximo se normaliza a 90° y a toda la oscuridad
disponible. Cuando el intervalo no cruza el umbral, la escala es lineal. La tolerancia lunar baja, media y alta multiplica
la penalización por 1,5, 1 y 0,5 respectivamente, solo con la Luna sobre el
horizonte en el instante elegido. Son pesos heurísticos pendientes de validación
con observadores.

En fotografía el 60 % del componente temporal corresponde al tramo
recomendado alrededor del máximo y el 40 % al tiempo total. El tramo del
máximo puede ser más corto que otro tramo de la noche. El corte de magnitud
por apertura se aplica solo en visual. En visual también se restan hasta
10 puntos proporcionales a la fracción del diámetro mayor fuera del ocular.
La selección de destacados incorpora 30 objetos australes del catálogo local.
Se conserva el mes de referencia en ambas latitudes y se calcula la visibilidad
desde el sitio. Las [pruebas](../../tests/test_planner_scoring.py) contrastan
latitudes de ±35°, dos campos de ocular y dos ventanas de igual tiempo total.

## Preparación del viaje de diciembre

El [registro del viaje](../feedback/USAGE_LOG.md#2026-12-10) recoge una media
del 40 % de nubes, un máximo del 85 % y una valoración favorable. Faltaba
saber cuándo montar el equipo. La [regresión local](../../tests/test_planner_weather.py)
reproduce la media y el máximo con seis valores sintéticos de nubosidad
(10, 40, 85, 10, 55 y 40 %). Resultan dos horas por debajo del 30 %, separadas,
y solo una hora seguida. La secuencia original del viaje se desconoce.

Cada dato se toma como estimación de la hora siguiente a su marca UTC. Los
límites de la consulta y del crepúsculo recortan las horas inicial y final.
La duración del solapamiento pondera las medias. Se comunican los minutos
cubiertos, el total con poca nubosidad, la mayor duración continua y el
primer tramo de máxima nubosidad. No se unen horas a través de un hueco.
Sin oscuridad se resumen las horas disponibles y el cielo profundo recibe
`poor`. Con oscuridad y cobertura incompleta, ambas valoraciones quedan
en `unknown`. El ranking prescinde entonces del factor meteorológico.

El 30 % es el umbral orientativo propuesto en el registro. Si menos de la
mitad del tiempo oscuro cumple ese criterio, la nota meteorológica queda
como máximo en `fair`. Es una decisión heurística para evitar que una media
oculte interrupciones. La nota global tampoco supera `fair` si la previsión
es `fair` o `poor`. El plan conserva sus tramos astronómicos y marca los que
no encajan completos en una ventana de poca nubosidad. El criterio no
predice rocío, transparencia, seeing ni la nubosidad hacia un objeto concreto.

### Rocío y variación de la calidad de imagen

La humedad media del 93 % registrada durante el viaje motivó el aviso de
rocío. Se solicita el punto de rocío junto a la previsión existente. La
diferencia entre temperatura del aire y punto de rocío activa el aviso a
2 °C o menos. Se trata de un umbral de planificación pendiente de contrastar
con la temperatura de la óptica. Un hueco de datos separa tramos. Si faltan
datos y ninguna muestra activa el aviso, el resultado es desconocido.
Los avisos se cruzan con cada bloque del plan sin modificar los minutos
de poca nubosidad ni el ranking.

La sesión de M42 mostró cambios en la anchura de las estrellas. El viento
a 250 hPa se presenta por hora como contexto, con un máximo y un indicador
de cobertura. No se convierte en segundos de arco ni se usa para afirmar
qué causó aquel cambio. El muestreo indica la anchura en píxeles para el
seeing supuesto y el intervalo de seeing que corresponde a la banda de
1,4 a 3 píxeles. La cifra de 2″ del encuadre es un valor predeterminado.

Las [pruebas locales](../../tests/test_planner_weather.py) usan series
sintéticas, incluido un cruce de medianoche con 2,6 °C, 93 % de humedad
y dos márgenes respecto al punto de rocío. Sirven para comprobar las
ventanas y avisos, sin reconstruir el tiempo real de aquellas noches.

### Encuadre y darks · 14 de diciembre

El caso de California del [registro del viaje](../feedback/USAGE_LOG.md#2026-11-30)
muestra el límite de comparar únicamente la diagonal. Para dos diámetros
proyectados de una elipse, la suma de sus cuadrados permanece constante.
En minutos de arco, 160² + 40² = 27 200, mientras que 134,4² + 90² =
26 163,36. Ningún giro permite encajar la elipse completa en ese campo.
La [solución analítica](../../src/nadir/core/framing/rotation.py) minimiza la
mayor fracción ocupada en cada eje. A 32,22° relativos necesita 2,284° ×
1,529°. No se conoce el ángulo de posición celeste de esta entrada. El ajuste
se refiere a los ejes catalogados, sin estimar qué parte se verá a una
profundidad de exposición concreta. Se [contrasta](../../tests/test_rotation.py)
con un barrido independiente de 0° a 90° en pasos de 0,01°.

La [prueba de calibraciones](../../tests/test_calibration.py) reproduce con
FITS sintéticos las siete exposiciones del viaje. Se usan dos darks por
configuración únicamente para la prueba. Están cubiertos 3, 15, 180 y 300 s.
Faltan dos de 10, dos de 30 y dos de 120 s, en total 320 s de integración.
El recuento no depende del número de lights que comparten configuración.

Se requiere `IMAGETYP` o `FRAME` y se comparan `INSTRUME`, `EXPTIME`, `GAIN`,
`OFFSET`, `SET-TEMP`, `XBINNING`, `YBINNING`, `NAXIS1` y `NAXIS2`. Se conservan
`XORGSUBF`, `YORGSUBF` y `READMODE` si aparecen. No se sustituye la consigna
por la temperatura instantánea del sensor. Un master sin identificar o una
copia en otro archivo no se distingue de una toma individual solo por esos
datos. Las pruebas no abren la biblioteca personal ni acceden al ASIAIR.

### Flats y bias · 14 de diciembre

Cada biblioteca se solicita por separado. Los flats agrupan por `FILTER`
exacto y comparan `TELESCOP`, `FOCALLEN` y `ROTATANG` cuando constan.
La ausencia de un dato opcional solo coincide con otra ausencia. Un giro
de 180° forma otro grupo. Los bias admiten etiquetas Bias o Zero, con o sin
el sufijo Frame, y exposición cero o positiva. El tiempo por sí solo no
identifica un bias. Para ambos tipos se compara `SET-TEMP` si existe.

El caso mixto sintético reparte cuatro lights entre tres grupos de flats,
dos de darks y uno de bias. Con las bibliotecas de prueba faltan cuatro
flats, un dark de 60 s y un bias. El tiempo total queda indeterminado.
Un filtro ausente o datos ópticos inválidos solo afectan al plan de flats.
Las cabeceras no certifican la calidad ni la compatibilidad física.

## Trabajo pendiente antes de 0.1

- Mantener la [validación científica y con agentes](2026-12-13-validacion-cientifica.md)
  con casos reproducibles y medir el consumo de contexto.
- Contrastar el campo estimado con mediciones de oculares reales. Revisar
  las hipótesis de apertura y seeing. La aproximación usa campo aparente entre
  aumentos y no incorpora la distorsión propia del ocular.
- Las [pruebas de límites](../../tests/test_planner_boundaries.py) cubren dos
  cambios de hora en Madrid y el sol de medianoche en Tromsø. Queda ampliar
  el contraste independiente a cruces rasantes cerca de los círculos polares.
- Contrastar con sesiones de campo los pesos de continuidad y encuadre.
- Revisar errores de herramientas, privacidad de coordenadas, nombres populares
  y consumo de contexto en planes y encuadres con SVG. La curva de observabilidad
  ya es opcional por MCP.
- Comparar cómo interpretan los clientes las anotaciones de escritura y los
  errores recuperables. Verificar que no reintentan guardados automáticamente.

El planificador ya aplica el horizonte por acimut o una obstrucción uniforme.
Queda contrastarlo con mediciones de campo más densas. La previsión directa
de seeing y las restricciones por montura del
[roadmap de observación](2026-06-11-observing-reality-roadmap.md) siguen pendientes.
