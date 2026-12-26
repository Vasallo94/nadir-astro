# Nadir MCP · despliegue remoto

Esta guía prepara el servicio portátil de ocho herramientas. Para usarlo
en el mismo ordenador basta con [instalar Nadir](../README.es.md#instalación)
y utilizar stdio. El servidor remoto necesita un proveedor OAuth externo y
un dominio con HTTPS. No incluye cuentas de usuario ni emite tokens.

## 1. Configuración de identidad

Usa un dominio dedicado. Sustituye los dominios de ejemplo por valores
propios en una copia de [oauth.env.example](oauth.env.example). Los tres
valores son públicos. No añadas claves privadas, secretos de cliente ni
tokens de acceso al archivo, la imagen o el JSON del cliente.

| Variable | Qué configurar |
|---|---|
| `NADIR_PUBLIC_URL` | Origen HTTPS público sin ruta, por ejemplo `https://nadir.example.org`. |
| `NADIR_OAUTH_ISSUER` | Emisor HTTPS exacto del token, incluida la barra final si figura en `iss`. |
| `NADIR_OAUTH_JWKS_URL` | URL HTTPS pública de las claves de firma del emisor. El servidor necesita acceso saliente a esta URL. |
| `PORT` | Puerto interno del contenedor, por defecto 8000. |

Registra el recurso `https://nadir.example.org/mcp` en el proveedor. Configura
tokens de **acceso** JWT firmados con RS256, con identificador de clave
`kid`, audiencia `aud` igual a la URL completa del recurso, caducidad
`exp` en segundos enteros y permiso `nadir:read`. Si existe `nbf`, se
comprueba antes de aceptar el token. Usa un permiso específico del recurso
y reserva la audiencia para los tokens de acceso de Nadir.

Para cada cliente, acuerda con el proveedor el registro, la URL de retorno
exacta y el flujo de autorización con PKCE. Comprueba que admite el permiso
y la audiencia indicados. La disponibilidad de registro automático depende
del proveedor. Los clientes que solo admiten tokens opacos o una audiencia
distinta necesitan otra integración.

## 2. Comprobación sin publicar

Desde la raíz del proyecto y con los valores en `.env.local`:

```bash
docker build -t nadir-mcp .
docker run --rm --env-file .env.local nadir-mcp --check
```

Espera `oauth_configured: true`, ocho herramientas y el catálogo cargado.
La comprobación no escucha en red ni consulta al proveedor. No valida la
disponibilidad de sus claves ni el inicio de sesión. El proceso rechaza
configuraciones parciales. Solo `127.0.0.1` y `::1` admiten HTTP sin OAuth
cuando no se ha indicado ninguna de las tres variables de identidad.

## 3. Conexión del cliente

Mantén privado el puerto del contenedor. En la pasarela HTTPS conserva
las rutas, el encabezado `Authorization`, el desafío `WWW-Authenticate` y
el tipo de contenido. Limita la frecuencia, el tamaño y el tiempo de las
solicitudes. Evita registrar tokens, coordenadas y cuerpos de petición.

| Ruta | Resultado esperado |
|---|---|
| `GET /.well-known/oauth-protected-resource/mcp` | Metadatos públicos con recurso, emisor y permiso. |
| `POST /mcp` sin token | HTTP 401 con enlace a los metadatos. |
| `POST /mcp` con token válido | MCP Streamable HTTP sin estado. |

Introduce la URL HTTPS terminada en `/mcp` en el cliente compatible. Si
requiere JSON, prueba `nadir mcp-config --remote https://nadir.example.org --layout entry`.
El cliente gestiona el inicio de sesión y envía el token en la cabecera
Bearer. Comprueba que aparecen ocho herramientas y que M 31 devuelve NGC 224.
Si falla el acceso, revisa emisor, audiencia, caducidad, permiso y acceso
a las claves públicas. Mantén fuera del despliegue los perfiles y FITS.

# Remote deployment summary

Use a dedicated public HTTPS origin and an external OAuth authorization server.
Copy [the template](oauth.env.example) to `.env.local` in the project root.
Supply the origin without a path, the exact issuer including any trailing slash,
and its public HTTPS JWKS URL. Issue RS256 JWT access tokens with a key ID,
integer expiry, audience `<origin>/mcp` and scope `nadir:read`. Register the
client's exact redirect URI and use authorization code with PKCE. Nadir does
not issue tokens or manage client registrations.

Build and check the container with the commands in section 2. The check is
offline. Keep the port private, terminate TLS at the gateway and limit request
sizes, rates and timeouts. Forward the two paths in section 3 and preserve
Authorization and WWW-Authenticate headers without logging them. Verify
metadata, the unauthenticated 401 response and eight authenticated tools.
The client handles sign-in. Never embed tokens in URLs or configuration files.
