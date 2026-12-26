# Distribución local de Nadir

El objetivo es que un observador pueda importar un archivo y pedir un cálculo
sin crear una cuenta. Este documento prepara la publicación. No certifica
requisitos de terceros, disponibilidad de nombres ni aceptación en tiendas.

## Canales candidatos

| Canal | Entrega preparada | Antes de enviar |
|---|---|---|
| Extensiones de escritorio, empezando por Claude Desktop | Archivo MCPB experimental, herramientas descubiertas por stdio y permisos explicados en el README | Validar el manifiesto con el esquema oficial vigente, comprobar si el cliente admite el lanzador uv y verificar importación, actualización y desinstalación. Revisar firma y requisitos de ficha. |
| Registro oficial de MCP | Borrador `server.json` para el paquete PyPI con transporte stdio | Confirmar el espacio de nombres de GitHub, verificar el esquema y el mecanismo de titularidad vigentes y publicar la misma versión del paquete antes de presentar la ficha. |
| Clientes locales con configuración manual | Wheel y `nadir mcp-config` | Verificar el formato que admite cada cliente y probarlo con un perfil vacío. |
| Clientes que solo acepten URL | Sin publicación local prevista | No anunciar compatibilidad local sin una vía de ejecución en el equipo del usuario. |

Una ficha en el registro y la aceptación en un catálogo de una aplicación
son hitos separados. No se presupone que una entrada aparezca automáticamente
en Claude, ChatGPT, Google ni en otros productos.

## Borrador de ficha

**Nadir Astronomy** · Astronomía solar, observación visual y astrofotografía.

Calcula encuadres con tu equipo, compara las circunstancias de un eclipse
solar y prepara una sesión desde tu ubicación. Nadir se ejecuta en tu equipo.
Puedes empezar sin guardar datos ni contratar un servidor.

Pruebas de primera sesión sin perfil:

- «Resuelve M 31 con Nadir». Comprueba que devuelve NGC 224.
- «Calcula la escala de imagen para 1000 mm y píxeles de 3,76 µm». Espera aproximadamente 0,78 segundos de arco por píxel.
- «¿Qué campo cubre una cámara con sensor de 20 × 15 mm a 800 mm de focal?». Espera aproximadamente 1,43° × 1,07°.

**Privacidad.** El cliente y su agente reciben el resultado de cada herramienta.
Las consultas meteorológicas transmiten coordenadas sin redondear a Open-Meteo.
La búsqueda de lugares utiliza Nominatim y Open-Meteo. Los datos solares en vivo
proceden de NOAA. El servidor local permite guardar y eliminar ajustes de usuario
y consultar cabeceras FITS de carpetas explícitas. Revisar el consentimiento del
cliente para estas operaciones. El catálogo OpenNGC conserva su licencia CC BY-SA 4.0.

## Plugin común

`plugins/nadir-astro/` sirve a Claude, Codex, Antigravity y clientes con
[Agent Plugins](https://agent-plugins.org/). Todos arrancan el mismo servidor:

| Archivo | Quién lo lee |
|---|---|
| `plugin.json`, `mcp.json` | Estándar Agent Plugins: Codex, VS Code y otros |
| `.claude-plugin/plugin.json`, `.mcp.json` | Claude |
| `.antigravity-plugin/plugin.json`, `mcp_config.json` | Antigravity |
| `skills/` | Todos |

Los índices para instalar desde GitHub son `.claude-plugin/marketplace.json`
(Claude) y `.agents/plugins/marketplace.json` (Codex).

El plugin arranca Nadir 0.0.2 desde PyPI con `uv run --frozen` y su propio
`uv.lock`. Los índices se leen de `main`, así que para instalarlo desde GitHub
hay que integrar antes la rama. Para sacar otra versión:

1. Sube la versión en el paquete y `server.json`. El plugin sigue con la
   anterior, porque su lock necesita los archivos ya publicados.
2. Comprueba en el PR que pasa el ensayo de «Publish to PyPI», que hace todo
   menos subir los archivos. Después sube la etiqueta `vX.Y.Z`. [publish.yml](../.github/workflows/publish.yml)
   prueba, compila y publica en PyPI sin guardar ningún token. Después, en
   otro PR, sube la versión en los archivos del plugin, copia el `uv.lock` de la raíz en la carpeta del plugin y ejecuta allí
   `uv lock --no-config`. Así conserva las versiones ya probadas.
3. Comprueba que todas las dependencias del lock tienen wheel. Claude no admite otras.
4. Valida con `claude plugin validate plugins/nadir-astro --profile directory`
   y `agy plugin validate plugins/nadir-astro`.
5. Instala el plugin en cada cliente con un perfil vacío y pide «Resuelve M 31».
6. Lanza a mano [mcp-registry.yml](../.github/workflows/mcp-registry.yml) para
   actualizar la ficha del registro MCP.

El 26 de diciembre de 2026 se probó en macOS con el paquete de PyPI:
`mcp.json` y `.mcp.json` expusieron 32 herramientas y resolvieron M 31 en 9–10 s.

OpenAI solo admite servidores MCP locales de
[socios aprobados](https://developers.openai.com/plugins/deploy/desktop-only)
en su directorio público. En Codex la vía es añadir este repositorio.

El directorio de Claude solo admite servidores locales de organizaciones con
[estado Verified](https://claude.com/docs/directory/publish.md#prepare-for-review),
que exige un dominio propio y ser una empresa real. El 26 de diciembre de 2026
rechazó Nadir por ese motivo en su validación. La vía para Claude Code es este
repositorio: `/plugin install nadir-astro --marketplace Vasallo94/nadir-astro`.

## Extensión autónoma

Esta variante empaqueta el servidor de consola con el intérprete, el catálogo,
las dependencias científicas y los datos IERS. Usa el transporte stdio. El
cliente debe admitir el tipo `binary` de MCPB y conservar los permisos de
ejecución al extraerlo. La arquitectura aparece en el nombre del archivo.
Cada sistema y arquitectura requieren su propia compilación.

### Compilación automática con PyInstaller

El flujo [Native MCPB](../.github/workflows/native.yml) se puede ejecutar
manualmente en GitHub Actions y se activa al enviar una etiqueta `v*`.
En una ejecución por etiqueta, esta debe coincidir con la versión de
`pyproject.toml` y de Nadir, por ejemplo `v0.0.1`. No es necesario crear
una etiqueta para probar una rama desde la interfaz de Actions.

| Plataforma prevista | Ejecutor configurado | Identificador del artefacto |
|---|---|---|
| Windows de 64 bits, Intel o AMD | `windows-2022` | `nadir-win32-x86_64-pyinstaller` |
| Linux x86-64 | `ubuntu-22.04` | `nadir-linux-x86_64-pyinstaller` |
| Mac Intel | `macos-15-intel` | `nadir-darwin-x86_64-pyinstaller` |

Cada trabajo usa Python 3.12 gestionado por uv. Las versiones del empaquetador
y sus hooks están fijadas en el flujo. Se comprueba la arquitectura del host
y se lee la cabecera PE, ELF o Mach-O del ejecutable extraído antes de
arrancarlo. Un fallo en una plataforma deja continuar las demás.

Los trabajos que superen las pruebas conservan durante 14 días un artefacto
con la extensión `.mcpb`, su fichero `.sha256` y el informe JSON. Tras
descargarlo, descomprime el ZIP de Actions e importa el MCPB sin extraerlo.
El proceso no crea una publicación de GitHub, no envía paquetes a catálogos
y no usa certificados de distribución. La disponibilidad de cada ejecutor
y la instalación real requieren una ejecución externa. El paquete de
Apple Silicon sigue generándose por separado.

### Construcción local

En un entorno de construcción aislado con Python 3.12 y las dependencias
de ejecución de `uv.lock`, instala el empaquetador elegido. Estos comandos
son para quien construye la extensión. El observador solo necesita el MCPB.

```bash
uv run --locked --no-dev --python 3.12 --with pyinstaller==6.22.3 --with pyinstaller-hooks-contrib==2026.11 python scripts/build_native.py pyinstaller
uv run --locked --no-dev --python 3.12 --with nuitka==4.4.3 --with ordered-set --with zstandard python scripts/build_native.py nuitka
```

Los dos empaquetadores generan una carpeta. Así se evita volver a descomprimir
todo el entorno cada vez que arranca el agente. PyInstaller usa un hook
de Astropy que incluye los analizadores de unidades y coordenadas sin cargar
las pruebas de visualización. Para Nuitka se compila Nadir con dos procesos y
se conserva bytecode en varias bibliotecas grandes. Se necesita un compilador C.

El [constructor](../scripts/build_native.py) extrae la extensión en una
ruta con espacios, restaura los permisos del ZIP y lanza el comando del
manifiesto con un perfil temporal y un directorio vacío como `PATH`. Comprueba
el catálogo principal y suplementario, la generación de un SVG solar, el
recuento de darks a partir de dos FITS sintéticos y las posiciones del Sol,
objetos de cielo profundo y separación lunar con una tolerancia de 0,01°
frente a las [referencias de Skyfield](../tests/fixtures/skyfield_de421.json).

Solo después de superar la verificación se guarda el MCPB en
`dist/native/<versión>/`, con un informe JSON. Si el constructor detecta
rutas del entorno de desarrollo en el contenido, guarda solo el informe y
termina con error. Es un control parcial de privacidad, no una auditoría de
todos los recursos anidados. `check_seconds` mide tres
ejecuciones de `--check`, incluida la lectura de los destacados.
`discovery_seconds` mide otra ejecución hasta obtener la lista de herramientas.
Estos tiempos no representan la instalación ni el arranque en un cliente real.

Antes de publicar hacen falta la comprobación en un equipo limpio, una revisión
de licencias de redistribución, la firma y notarización cuando proceda y una
prueba en el cliente de destino. No desactives protecciones del sistema para
forzar la instalación. Estos artefactos experimentales no están publicados.

### Comparación local del 14 de diciembre de 2026

Servidor 0.0.1, macOS arm64, Python 3.12.12. Tamaños en MB decimales. Se
midió el archivo extraído en una carpeta nueva. El descubrimiento se realizó
después de las tres comprobaciones iniciales.

| Medida | PyInstaller 6.22.3 | Nuitka 4.4.3 |
|---|---:|---:|
| MCPB | 41,98 MB | 56,97 MB |
| Descomprimido | 84,56 MB | 173,51 MB |
| Primer `--check` | 7,285 s | 5,050 s |
| Mediana de tres `--check` | 1,215 s | 1,202 s |
| Descubrimiento MCP | 0,975 s | 1,103 s |
| Herramientas descubiertas | 32 | 32 |
| Ubicaciones contrastadas | 7 | 7 |

Se elige PyInstaller por tamaño y por superar el control de rutas locales.
Para esta prueba se desactivó el sellado de tiempo en la copia temporal de
PyInstaller y se usó firma ad hoc sin identidad personal. La diferencia de
arranque entre motores requiere más repeticiones antes de sacar conclusiones.

Nuitka necesitó añadir los metadatos de `httpx2` al directorio compilado
para poder arrancar. La receta incorpora esa opción para futuras compilaciones.
El ejecutable y la biblioteca de Python conservaron rutas del intérprete
de desarrollo. Se descartó la extensión de Nuitka. Para reconsiderarla hay
que reconstruir en un entorno limpio con una ruta neutra y repetir la prueba.

## Extensión con uv y paquete Python

Desde la raíz, con Python 3.12 y uv, ejecuta
`uv run --locked --python 3.12 python scripts/build_local.py`. El proceso
construye la rueda y la extensión, extrae el archivo en una carpeta temporal
con espacios y arranca el comando del manifiesto mediante stdio. Compara
las herramientas descubiertas y resuelve M 31 y el cúmulo de la Roseta.
La primera ejecución normal puede descargar dependencias.

La variante `uv run --offline --no-sync python scripts/build_local.py --offline`
reutiliza las dependencias del entorno de desarrollo y prueba el código extraído.
No comprueba la descarga inicial ni la importación en una aplicación real.

Los resultados quedan en `dist/local/<versión>/`. El archivo MCPB contiene
el código y catálogo de la rueda, los metadatos de instalación, las licencias y
el bloqueo de dependencias. El intérprete y las bibliotecas nativas no se
incluyen. `SHA256SUMS` permite comprobar la integridad de los archivos.
El borrador `server.json` es para revisión editorial y técnica. No lo importes
como configuración del cliente.

Antes de publicar, probar el paquete en entornos limpios en los tres sistemas,
confirmar que el ejecutable `nadir-astro` sirve MCP por stdio y comprobar los
textos, iconos, enlaces de soporte y política de privacidad exigidos por cada
catálogo. Revisar el contenido definitivo del archivo y obtener autorización
para publicar. El proceso de construcción no sube ningún artefacto.
