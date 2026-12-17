# Agente local de ingreso de requisiciones (ISO 17025 · Paso 6 del VSM)

Agente que recibe una requisición de reactivos, la convierte a JSON estructurado,
valida contradicciones con reglas deterministas y exige aprobación humana antes de
emitir el borrador para Compras.

Todo el procesamiento ocurre en el equipo. La captura es un formulario que escucha
únicamente en `127.0.0.1`.

**Enlaces**
- Repositorio: https://github.com/Ivanmdd/intel-u5-agente-requisiciones
- Video: [PENDIENTE: enlace del video]

---

## Requisitos

- Windows, Linux o macOS
- Python 3.13 para el backend OpenVINO (probado con 3.13 y OpenVINO 2026.5.1)
- **Sin dependencias para el modo prototipo** (solo biblioteca estándar)
- Para la entrega final: `openvino-genai` y el modelo IR INT4 (3.33 GB en disco)

> **Aviso de compatibilidad:** OpenVINO no publica ruedas para todas las versiones
> de Python. En este equipo hay 3.15 (por defecto) y 3.13; usa la 3.13:
> ```
> py -3.13 -m venv .venv
> .venv\Scripts\activate
> ```

## Instalación

```powershell
git clone https://github.com/Ivanmdd/intel-u5-agente-requisiciones.git
cd intel-u5-agente-requisiciones
py -3.13 -m venv .venv
.venv\Scripts\activate
```

En Linux o macOS, el equivalente es `python3.13 -m venv .venv`. Si `python` de tu
sistema es 3.15, `python -m venv .venv` **no sirve** para OpenVINO: falla al instalar
`openvino-genai` porque no hay rueda para esa versión.

No hay nada más que instalar para probar el pipeline completo con Ollama.

## 1. Arrancar el formulario

```powershell
python form/app.py
```

Abre <http://127.0.0.1:8080> y captura una requisición. El envío queda como
`inbox/REQ-XXXX.json`.

Los folios del formulario empiezan en **REQ-1000**; los archivos de prueba incluidos
(`req_ok.json`, `req_ambigua.json`) usan REQ-0042 y REQ-0043 para no chocar.

El servidor rechaza arrancar si `policy.json` no declara `bind_host: 127.0.0.1`.

## 2. Correr el agente

```powershell
# Prototipo con Ollama (debe estar corriendo: ollama serve)
python -m agente.main --file inbox/req_ok.json

# Entrega final con OpenVINO
python -m agente.main --file inbox/req_ok.json --backend openvino
```

Salidas:
- `outbox/REQ-XXXX_borrador.md` — borrador para Compras
- `logs/audit.jsonl` — bitácora de auditoría (solo de añadir)

## 3. Descargar el modelo (OpenVINO)

```powershell
pip install -r requirements-openvino.txt
hf download OpenVINO/Qwen3.5-4B-int4-ov --local-dir models/Qwen3.5-4B-int4-ov
```

El agente busca el modelo en `models/Qwen3.5-4B-int4-ov` dentro de la raíz del
repositorio. Si ya lo tienes en otro lado, enlázalo en lugar de copiarlo:

```powershell
New-Item -ItemType Junction -Path models -Target "RUTA\AL\models"
```

Si prefieres convertirlo tú mismo, para que quede el comando reproducible en la
evidencia:

```powershell
optimum-cli export openvino --model Qwen/Qwen3.5-4B --weight-format int4 --group-size 128 --ratio 1.0 models/Qwen3.5-4B-int4-ov
```

El modo Ollama usa el modelo `qwen3.5:4b` (GGUF Q4_K_M). Ambos son el mismo modelo
en dos formatos: sirve como comparación antes/después.

## 4. Prueba sin red

1. Completa una requisición con el formulario.
2. Desactiva el Wi-Fi.
3. Ejecuta el agente con `--backend openvino`.

Debe completar la tarea igual. Con `--backend ollama` también funciona, siempre que
el modelo esté cargado en memoria.

## 5. Verificar la exposición de red

```powershell
netstat -ano | findstr :8080
```

Debe mostrar `127.0.0.1:8080` y **no** `0.0.0.0:8080`.

## 6. Probar el guardia de salida

```powershell
python -m agente.main --probar-salida https://api.openai.com/v1/chat/completions
```

Debe responder `BLOQUEADO` y dejar un evento `outbound_blocked` en la bitácora.

## 7. Evaluar el validador

```powershell
python -m agente.evaluar
```

Imprime la tabla de 10 casos sintéticos con la comparación antes/después.

## 8. Generar el SBOM

```powershell
python scripts/sbom.py
```

Escribe `docs/sbom.json` con las versiones instaladas, la plataforma y el modelo en
uso. Es el inventario que respalda la revisión de soberanía.

---

## Estructura

```
policy.json              ajustes bloqueados y ajustables
agente/
  policy.py              carga y aplica la política
  llm.py                 backends ollama / openvino
  tools.py               herramientas y validación determinista
  main.py                flujo del agente
  evaluar.py             tabla antes/después del validador
form/app.py              formulario en 127.0.0.1
inbox/                   solicitudes capturadas
outbox/                  borradores emitidos
logs/audit.jsonl         bitácora de auditoría
docs/                    HARDWARE_PLAN, SOVEREIGNTY, AUDIT_SCHEMA
models/                  modelo IR (no se versiona)
```

## Qué NO se versiona

`models/`, `.env`, `logs/*.jsonl` y `outbox/*` quedan fuera del repositorio: pueden
contener datos o binarios grandes. Ver `.gitignore`.

## Resultados medidos (14 dic 2026)

### Backend de entrega — OpenVINO 2026.5.1.0, IR INT4, CPU

| Métrica | Valor |
|---|---|
| Carga del modelo | 7.0 s |
| TTFT (prefill 353 tokens) | 23.3–24.8 s |
| Generación sostenida | 5.6–5.7 tok/s (3.5 tok/s con el equipo ocupado) |
| Requisición limpia | 54.2 s · 172 tokens (53–76 s según la carga del equipo) |
| RAM pico del proceso | ≈5.5 GB (5 493–5 514 MB) |
| Salida | idéntica en 3 corridas (`do_sample=False`) |

La latencia varía con la carga del equipo: 54.7 s en corrida limpia, 75.9 s con el
navegador abierto y 116.9 s en la primera corrida tras varios días. Ver
`docs/HARDWARE_PLAN.md` §6.

### Línea base — Ollama `qwen3.5:4b`, GGUF Q4_K_M, CPU

| Métrica | Valor |
|---|---|
| Razonamiento activo | 1 633 tokens · 6 min 59 s |
| Razonamiento apagado | 56 tokens · 12.6 s |
| Generación sostenida | 7.39 tok/s |
| Requisición limpia | 33.6 s · 248 tokens |

Equipo: Acer Aspire Z24-890 · Intel Core i5-8400T (6C/6T) · UHD 630 · 32 GB RAM · sin NPU.

**La hipótesis de la sección 2 no se cumplió en latencia** (OpenVINO resultó 24 % más
lento por token). El detalle y la justificación de la decisión están en
`docs/HARDWARE_PLAN.md`, sección 7.
