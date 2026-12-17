# HARDWARE_PLAN — Diseño y ajuste de hardware

> Rúbrica U5, sección 2 (20 puntos). Versión: revisada con mediciones reales.
> Medido el 14 de diciembre de 2026 en el equipo de desarrollo.

## 1. Sistema actual

| Componente | Valor | Fuente |
|---|---|---|
| Equipo | Acer Aspire Z24-890 (todo en uno) | `Win32_ComputerSystem` |
| CPU | Intel Core i5-8400T · 6 núcleos / 6 hilos · 1.7 GHz base | `Win32_Processor` |
| GPU | Intel UHD Graphics 630 (integrada, Gen9) | `Win32_VideoController` |
| NPU | **No tiene** | 8.ª generación no incluye NPU |
| RAM | 31.9 GB | `Win32_ComputerSystem.TotalPhysicalMemory` |
| Almacenamiento | Disco SATA | Tipo confirmado en el equipo |

Conclusión: el dispositivo de inferencia es **CPU**. La GPU Gen9 no acelera INT4 de
forma útil y no hay NPU disponible.

## 2. Sistema propuesto

```
Formulario local (127.0.0.1:8080)
        │  inbox/REQ-XXXX.json
        ▼
Agente Python (bucle, herramientas, validación)
        │  prompt + texto de la solicitud
        ▼
OpenVINO GenAI · VLMPipeline (modelo incrustado en el proceso)
        │  IR INT4
        ▼
CPU : Intel Core i5-8400T (6 hilos)
RAM : 31.9 GB disponibles
```

Se elige **OpenVINO GenAI incrustado** en lugar de **OVMS** porque:
- un solo consumidor (el agente), no hay varios clientes que compartir;
- menos superficie de red: no se abre ningún puerto adicional;
- el paquete se instala en una carpeta limpia sin configurar un servidor.

Alternativa descartada: **OVMS** — correcta si tres o más agentes compartieran el
modelo, pero aquí añadiría un endpoint de red y un servicio que administrar.

## 3. Modelo, precisión y compresión

| Elemento | Decisión |
|---|---|
| Modelo base | Qwen3.5-4B (`Qwen/Qwen3.5-4B`) |
| Model card | https://huggingface.co/Qwen/Qwen3.5-4B |
| IR utilizada | `OpenVINO/Qwen3.5-4B-int4-ov` |
| Precisión | INT4 asimétrico, `group_size=128`, `ratio=1.0` (NNCF) |
| Runtime | OpenVINO GenAI 2026.5.1.0 · dispositivo `CPU` |
| Python | 3.13 (el 3.15 no tiene rueda de OpenVINO) |
| Alternativa de prototipo | Ollama `qwen3.5:4b` · GGUF Q4_K_M (3.3 GB) |

**Por qué este modelo:** es el más pequeño que completa la tarea (extracción de campos
más una justificación de 12 palabras). No requiere razonamiento de varios pasos, así
que un modelo mayor solo añadiría latencia.

**Adaptación necesaria:** el modelo razona por defecto y este runtime no expone el
interruptor (`set_chat_template` responde *"Chat mode is not supported"*). La solución
fue aplicar al tokenizador una variante de la plantilla con `enable_thinking = false`,
que emite el bloque de razonamiento vacío. Es idempotente y está en
`agente/llm.py`. Efecto medido: la salida bajó de ~1 600 tokens de razonamiento a la
respuesta limpia.

## 4. Memoria real medida

| Concepto | Medido |
|---|---|
| IR en disco (total) | 3.33 GB |
| — modelo de lenguaje | 2 377 MB |
| — embeddings de texto | 607 MB |
| — torre de visión (3 archivos) | 319 MB |
| — modelo MTP (no usado) | 71 MB |
| — tokenizadores | 13 MB |
| **RAM pico del proceso completo** | **≈5.5 GB** (5 493–5 514 MB) |
| RAM disponible | 31.9 GB |

La estimación inicial era de ~3 GB; la medición real fue de ~5.5 GB. La diferencia
proviene de las copias de trabajo del runtime OpenVINO y de los buffers de inferencia,
que no son parte del peso en disco. Cabe con holgura: **no se requiere la opción en la
nube**.

## 5. Conversión y tamaño antes/después

```powershell
optimum-cli export openvino --model Qwen/Qwen3.5-4B --weight-format int4 --group-size 128 --ratio 1.0 models/Qwen3.5-4B-int4-ov
```

| Estado | Tamaño |
|---|---|
| Pesos originales BF16 (4.2 B × 2 bytes) | ~8.4 GB teóricos |
| IR INT4 en disco (medido) | **3.33 GB** |
| Reducción | ~60 % |

La entrega usa el IR ya publicado por OpenVINO, que documenta los mismos parámetros
(`INT4_ASYM`, `group_size 128`, `ratio 1.0`). Reproducir la conversión localmente
requiere `optimum-intel`, `nncf` y torch (~2 GB extra).

## 6. Latencias medidas

### Backend de entrega (OpenVINO, IR INT4, CPU)

| Métrica | Valor |
|---|---|
| Carga del modelo | 7.0 s |
| TTFT (prefill de 353 tokens) | 23.3–24.8 s |
| TPOT (por token generado) | 175–178 ms |
| Generación sostenida | **5.6–5.7 tok/s** en corridas limpias; 3.5 tok/s con el equipo ocupado |
| Requisición limpia (REQ-0042) | **54.2 s** · 172 tokens (53–76 s según la carga del equipo) |
| Requisición ambigua (REQ-0043) | **38.4 s** · 99 tokens |
| RAM pico | **≈5.5 GB** (5 493–5 514 MB en tres mediciones) |

**Variabilidad observada (17 dic 2026):** REQ-0042 (172 tokens) tardó 54.7 s en una
corrida limpia y 116.9 s en la primera corrida tras varios días; el texto de demo
REQ-1000 (171 tokens) tardó 75.9 s con el navegador abierto. La latencia depende de la
carga del equipo: sin NPU, la CPU se comparte con el sistema operativo y el navegador.
Las cifras de esta tabla son de corridas limpias; la variabilidad se declara como
limitación.

### Línea base (Ollama, GGUF Q4_K_M, CPU)

| Métrica | Valor |
|---|---|
| Razonamiento activo | 1 633 tokens · 6 min 59 s |
| Razonamiento apagado | 56 tokens · 12.6 s |
| Generación sostenida | **7.39 tok/s** |
| Requisición limpia (REQ-0042) | 33.6 s · 248 tokens |

**Decisión de diseño:** razonamiento apagado y tope de 320 tokens de salida. Sin eso,
una sola interacción consume los 8 minutos del video.

Presupuesto por requisición: ~23 s de prefill + ~30 s de generación ≈ **54 s** en
condiciones limpias; hasta ~76 s con el equipo ocupado.

## 7. Hipótesis y resultado

**Hipótesis:** *si cambio de GGUF/llama.cpp a IR INT4 con OpenVINO sobre CPU, la
latencia será igual o mejor y la huella de memoria será comparable o menor.*

**Resultado: la hipótesis NO se cumplió en latencia.**

| Comparación | GGUF (Ollama) | OpenVINO | Diferencia |
|---|---|---|---|
| Generación | 7.39 tok/s | 5.6–5.7 tok/s | OpenVINO ~24 % más lento |
| Extremo a extremo (misma solicitud) | 33.6 s | 54.2 s (53–76 s) | OpenVINO ~61 % más lento |

**Por qué:** el IR es multimodal. Cada llamada de texto atraviesa además el modelo de
embeddings de texto (607 MB) y el runtime reserva las copias de trabajo de la torre de
visión, aunque no se envíe ninguna imagen. Ollama ejecuta un GGUF de solo texto, sin
ese camino adicional.

**Por qué se elige OpenVINO de todos modos:** el criterio de la sección 2 no es solo
velocidad, sino control del pipeline. OpenVINO permite documentar precisión, conversión
y dispositivo, no requiere un servicio extra escuchando en un puerto y produce salida
determinista (`do_sample = False`, JSON idéntico en tres corridas consecutivas).

**La latencia se declara como limitación, no se oculta:** 54–76 s por requisición sirve
para el volumen real del laboratorio (unas 20 requisiciones al día), pero no para un
flujo interactivo en tiempo real.

## 8. Limitaciones declaradas

- Sin NPU: toda la inferencia compite con el sistema operativo y con el formulario.
- GPU Gen9: soportada por OpenVINO pero sin ventaja en INT4.
- TTFT de 23 s: el prefill es el componente más caro; acortar el prompt ayuda más que
  acortar la respuesta.
- Primera carga de 7 s: el modelo debe precargarse antes de la demostración.
- 5.5 GB de RAM en uso: deja margen amplio, pero impide correr dos instancias cómodas.
- Latencia variable (53–76 s, con picos de hasta 117 s): depende de la carga del equipo.

## 9. Qué se pierde al comprimir y qué se comprobó

INT4 reduce cada peso de 16 a 4 bits: se pierde resolución numérica y eso puede afectar
campos con formato estricto. Lo que se comprobó:

- Con decodificación greedy (`do_sample = False`) la salida fue **idéntica** en tres
  corridas consecutivas de la misma requisición.
- La misma requisición (REQ-0042) dio veredicto **APTO** en GGUF Q4_K_M (Ollama) y en
  IR INT4 (OpenVINO).
- Los 10 casos de `agente/evaluar.py` prueban el validador determinista con datos fijos
  (con y sin compuerta); **no** prueban la cuantización.

**No se comprobó:** la comparación contra el modelo sin cuantizar (BF16). Esa prueba no
se realizó y queda declarada como limitación.

Observación empírica: en la variante sin acentos de la solicitud (REQ-0042), el estándar
de tetraciclina salió con `unidad: "unidad"` en lugar de `250 mg`, igual en las tres
corridas. Es decir, el error es determinista y la compresión no introdujo variabilidad;
si se debe al modelo o a la cuantización no se puede separar sin la corrida en BF16 que
no se hizo. Con el texto acentuado de la demo (REQ-1000) la extracción fue `1 · 250 mg`,
correcta. Ese contraste es material para la sección 4.
