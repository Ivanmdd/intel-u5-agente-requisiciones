# SOVEREIGNTY — Revisión de soberanía y decisión de liberación

> Rúbrica U5, sección 5 (20 puntos). Versión: borrador para revisión.
> Marco de referencia: ISO/IEC 42001 como hilo conductor de la Unidad 5.

## 1. Afirmación de localidad

Este agente es **local-first y offline-capable para el procesamiento**, con captura
híbrida: el formulario corre en el mismo equipo (`127.0.0.1`) y solo la descarga
inicial del modelo y de los paquetes requiere internet.

No se declara "100 % privado". Ver conteo de componentes abajo.

## 2. Conteo de componentes

| # | Componente | ¿Local? | Nota |
|---|---|---|---|
| 1 | Modelo (IR INT4) | Sí | En disco local |
| 2 | Runtime OpenVINO | Sí | Instalado en el equipo |
| 3 | Código del agente | Sí | Este repositorio |
| 4 | Herramientas (4) | Sí | `agente/tools.py` |
| 5 | Datos de entrada | Sí | `inbox/` |
| 6 | Bitácora de auditoría | Sí | `logs/audit.jsonl` |
| 7 | Política | Sí | `policy.json` |
| 8 | Formulario | Sí | Loopback |
| 9 | Generación de SBOM | Sí | Local |
| 10 | Compuerta de aprobación humana | Sí | Operador local; `require_human_approval` en `policy.json` |
| 11 | Descarga inicial del modelo | **No** | Hugging Face, una sola vez |
| 12 | Instalación de paquetes | **No** | PyPI, una sola vez |
| 13 | Entrenamiento del modelo | **No** | Qwen, externo (licencia Apache 2.0, documentada en el SBOM) |

**Resultado: 10 de 13 componentes son locales** (10 «Sí» y 3 «No»). La licencia
Apache 2.0 del modelo es una condición legal externa, no un componente del sistema;
se documenta en el SBOM y en el frente de Modelos.

## 3. Soberanía en cuatro frentes

### Datos
- Dónde viven: `inbox/`, `outbox/`, `logs/`. Todo en el equipo.
- En reposo: disco local. Cifrado: **no verificado**. La consulta de BitLocker exige
  elevación y no se ejecutó; queda como condición de liberación (§6).
- En tránsito: no hay tránsito durante el procesamiento.
- En uso: memoria del proceso. Sin cómputo confidencial (el hardware no lo soporta).

### Modelos
- Cuál: Qwen3.5-4B, Apache 2.0.
- Qué versión: fijada en `docs/HARDWARE_PLAN.md` y en el SBOM.
- De dónde vienen los pesos: Hugging Face, descarga única, verificable por hash.

### Infraestructura
- Equipos: un solo equipo, sin servidores externos.
- Red: escucha solo en `127.0.0.1`. Salida: denegada por defecto.
- Servicios: ninguno en el camino de ejecución.

### Talento
- Quién opera: Iván Morales Duarte, autor del prototipo y operador en esta entrega.
- Quién puede cambiar la política: requiere edición de código y revisión.
- Quién aprueba: el Gerente de Calidad, en la compuerta de aprobación.

## 4. Política como configuración

Ajustes **bloqueados** (modificarlos impide arrancar):

- `bind_host = 127.0.0.1`
- `outbound_destinations = []` (denegar por defecto)
- `allowed_tools` (lista cerrada de 4 herramientas)
- `require_human_approval = true`
- `model_precision = int4`, `device = CPU`

Ajustes **modificables** (con validación de rango):

- `temperature` ∈ [0.0, 0.5]
- `max_new_tokens` ∈ [64, 384]
- Rutas de `inbox`, `outbox`, bitácora

## 5. Mitigación implementada

| Riesgo | Antes | Mitigación | Después |
|---|---|---|---|
| Fecha inventada por el modelo | Se emitía sin aviso | Validador determinista + compuerta humana | De 3/10 a **10/10** aciertos en la tabla de casos |
| Exfiltración de datos | Sin control de salida | `verificar_destino()` con lista vacía | Todos los destinos externos bloqueados y registrados |

Resultados completos: `python -m agente.evaluar`.

## 6. Decisión de liberación

**Estado: LIBERAR CON CONDICIONES** — para uso interno, en un solo equipo y con
revisión humana obligatoria del borrador. No se libera como herramienta de producción
sin cerrar las condiciones de abajo.

La decisión se basa en evidencia, no en confianza:

1. Bitácora de auditoría con 8 tipos de evento documentados, solo de añadir.
2. SBOM con versiones fijadas.
3. Prueba sin red: se reproduce en la Toma 3 con el mismo caso (apagar Wi-Fi y
   repetir la inferencia). El backend OpenVINO carga el modelo desde disco y no usa
   la red.
4. Prueba de exposición de red (`netstat`).
5. Tabla de 10 casos antes/después del validador.

**Qué impediría liberarlo en un entorno real:**

- Cifrado de disco no verificado: sin BitLocker confirmado, un robo del equipo expone
  `inbox/`, `outbox/` y la bitácora.
- Falta una evaluación de impacto conforme a ISO/IEC 42005 sobre este caso de uso.
- La aprobación es una confirmación en terminal (`[s/N]`), no una firma electrónica con
  valor probatorio; el registro queda en la bitácora, no en el documento.
- No hay evaluación formal del personal que opera el agente ni procedimiento documentado
  de gestión de cambios para `policy.json`.
- Un solo equipo sin respaldo: el fallo del disco SATA no tiene recuperación definida.

## 7. Aprendizajes y limitación

**Aprendizaje 1:** un modelo local no garantiza soberanía; el runtime, las
dependencias y los canales de salida son superficie de riesgo tanto como el modelo.

**Aprendizaje 2:** lo que no se registra no se puede demostrar. La bitácora resultó
más útil que cualquier afirmación en el video.

**Limitación:** el agente no reemplaza la firma del Gerente de Calidad; solo prepara
el borrador. La responsabilidad sigue siendo humana.
