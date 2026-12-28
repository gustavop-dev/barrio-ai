# Conector MCP de la búsqueda de empleo

Un servidor MCP dentro del backend (`team_backend/empleo_mcp.py`) para que el miembro lleve su búsqueda desde Claude en
la web o el celular. Dirección: `https://<EMPLEO_DOMAIN>/api/v1/empleo/mcp` (HTTP con respuestas JSON, sin flujo).

## Qué puede hacer

| Herramienta | Qué hace |
|---|---|
| `ofertas_por_aplicar`, `detalle_oferta` | La hoja «Por aplicar» y el texto guardado de cada oferta |
| `marcar_oferta` | Aplicada (pasa a Seguimiento) o descartada |
| `seguimiento`, `mover_etapa`, `anotar_postulacion` | La hoja de seguimiento; `mover_etapa` acepta las etapas de siempre o un nombre nuevo, que crea una etapa propia |
| `entrevistas`, `crear_entrevista` | El calendario de 02 |
| `correo_buscar`, `correo_leer` | El correo del miembro, con la sintaxis de búsqueda de Gmail; leer no marca como leído |
| `correo_etiquetar`, `correo_archivar`, `correo_marcar_leido` | Organizar |

No aplica a ofertas, no envía correos, no borra ni manda nada a la papelera.

## Encenderlo

En `deploy/.env` del servidor: `EMPLEO_MCP_TOKEN` (32+ caracteres), `EMPLEO_MCP_CUENTA`, y para el correo
`EMPLEO_CORREO_USUARIO` y `EMPLEO_CORREO_CLAVE` (contraseña de aplicación de Google; exige verificación en dos pasos).
Sin las dos primeras la dirección responde 404; sin las de correo, las herramientas de correo dicen que no está conectado.

En Claude: Configuración → Conectores → Añadir conector personalizado, con la dirección de arriba y la cabecera
`Authorization: Bearer <token>`.

## Seguridad

- El token da acceso a la búsqueda de una sola cuenta y a ese buzón; se compara en tiempo constante y no se registra.
- El contenido de ofertas y correos es de terceros: el servidor lo entrega como datos y las instrucciones del conector
  lo dicen así.
- Cada cambio queda en la auditoría (`employment.*`, con `via: mcp`).
