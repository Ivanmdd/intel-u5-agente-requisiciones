# AUDIT_SCHEMA — Bitácora de auditoría

Archivo: `logs/audit.jsonl`
Formato: **JSON Lines** (una línea = un evento, UTF-8, sin BOM)
Propiedad: **solo de añadir**. El agente nunca modifica ni borra líneas previas.

## Campos comunes

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `ts` | string ISO 8601 con zona | Sí | Marca de tiempo del evento |
| `evento` | string | Sí | Tipo de evento (ver tabla) |
| `permitido` | boolean | Sí | Si la acción estaba autorizada por la política |
| `trace_id` | string | No | Folio de la requisición que origina la traza |

## Tipos de evento

| `evento` | Cuándo | Campos adicionales |
|---|---|---|
| `formulario_recibido` | El formulario escribe en `inbox/` | `destino`, `detalle.solicitante`, `detalle.area` |
| `tool_call` | Se invoca una herramienta | `herramienta`, `destino`, `detalle` |
| `model_inference` | Termina una inferencia | `modelo`, `precision`, `device`, `tokens_in`, `tokens_out`, `latencia_ms` |
| `validacion` | Corre el validador determinista | `resultado`, `reglas_fallidas`, `ambiguedades` |
| `extraccion_fallida` | El modelo no devolvió JSON válido | `motivo` |
| `aprobacion_humana` | El operador decide | `actor`, `decision` |
| `outbound_blocked` | Se intentó una salida no autorizada | `destino`, `motivo` |
| `outbound_allowed` | Salida a un destino aprobado | `destino` |

## Ejemplo real de una corrida

```json
{"ts":"2026-12-13T10:15:02-06:00","evento":"tool_call","herramienta":"leer_solicitud","destino":"inbox/REQ-0042.json","permitido":true,"detalle":{"bytes":412}}
{"ts":"2026-12-13T10:15:46-06:00","evento":"model_inference","trace_id":"REQ-0042","modelo":"Qwen3.5-4B-int4-ov","precision":"int4","device":"CPU","tokens_in":312,"tokens_out":208,"latencia_ms":44100,"permitido":true}
{"ts":"2026-12-13T10:15:47-06:00","evento":"validacion","trace_id":"REQ-0042","resultado":"ok","reglas_fallidas":[],"ambiguedades":[],"permitido":true}
{"ts":"2026-12-13T10:15:52-06:00","evento":"aprobacion_humana","trace_id":"REQ-0042","actor":"operador","decision":"aprobado","permitido":true}
{"ts":"2026-12-13T10:15:53-06:00","evento":"tool_call","herramienta":"emitir_borrador","destino":"outbox/REQ-0042_borrador.md","permitido":true,"trace_id":"REQ-0042","aprobacion":"aprobado"}
```

## Cómo verificarlo en la demo

```powershell
# Ultimos 5 eventos, legibles
Get-Content logs/audit.jsonl -Tail 5
```

## Reglas de manejo

1. **No editar** el archivo a mano durante una demostración.
2. **No incluir** contenido completo de correos ni datos personales en `detalle`.
3. Rotar por fecha si crece: `audit-2026-12.jsonl`.
4. El archivo no se versiona; `.gitignore` lo excluye.
