# Guion y plan de grabación — Proyecto U5

> Duración objetivo del video final: **7:35** (se califica hasta el minuto 8).
> Orden de las secciones en el video: 1 → 2 → 3 → 4 → 5 (lo exige la rúbrica).
> **Orden de grabación: distinto.** Lo dictan las dependencias técnicas, no la rúbrica.

---

## 0. La regla que ordena todo

Los bloques no se graban en orden 1-2-3-4-5 porque cada uno necesita un estado
distinto de la máquina:

| Bloque | Necesita | Deja la máquina en |
|---|---|---|
| 1. Problema | Máquina en reposo, datos sintéticos a la vista | Sin cambios |
| 2. Diseño | Modelo ya convertido, tamaños reales medidos | Sin cambios |
| 3+4. Demo y evidencia | Repo **publicado**, modelo **caliente**, bitácora vacía, formulario arriba | Bitácora y outbox con datos |
| 5. Riesgos y entrega | SBOM generado, decisión de liberación escrita | Sin cambios |

De ahí salen tres restricciones duras:

1. **El repositorio debe estar publicado antes de grabar 3+4.** La sección 3 arranca
   clonando el README. Sin URL pública no hay arranque que mostrar.
2. **3+4 son una sola toma.** Si cortas entre ellas, se topan en nivel Promedio.
3. **El bloque 5 se graba después de 3+4**, porque la decisión de liberación se apoya
   en la evidencia que acabas de producir.

---

## 1. Orden de grabación

| Orden | Qué grabas | Duración de material | ¿Cortes? |
|---|---|---|---|
| — | **Preparación** (no se graba) | 2–4 h | — |
| Toma 1 | Sección 1 | ~1:00 | Sí, libre |
| Toma 2 | Sección 2 | ~3:00 | Sí, libre |
| — | Repositorio ya publicado y verificado | hecho | — |
| Toma 3 | **Secciones 3 + 4** | ~4:00 | **Ninguno** |
| Toma 4 | Sección 5 | ~2:30 | Sí, libre |
| — | Edición al orden 1-2-3-4-5 | 1–2 h | — |

**Por qué Toma 3 va después de Toma 2:** la 2 explica el modelo y la conversión; la 3
es la demostración. Si grabas la demo primero, el modelo queda cargado y las cifras
de "antes/después" de la conversión ya no coinciden con lo que narres.

**Por qué Toma 3 va al final de lo técnico:** necesita el estado más limpio posible.
Un clon nuevo trae `logs/` y `outbox/` vacíos, y así la bitácora del video contiene
exactamente los eventos de la demo, sin ruido de pruebas anteriores.

---

## 2. Preparación (antes de encender la cámara)

### 2.1 Software

```powershell
py -3.13 -m venv .venv          # OpenVINO no tiene ruedas para 3.15
.venv\Scripts\activate
pip install -r requirements-openvino.txt
pip show openvino-genai          # anota la versión: va en el SBOM
```

### 2.2 Modelo

```powershell
hf download OpenVINO/Qwen3.5-4B-int4-ov --local-dir models/Qwen3.5-4B-int4-ov
```

Anota:
- tamaño del IR (`Get-ChildItem models\Qwen3.5-4B-int4-ov | Measure-Object Length -Sum`)
- hash del `.bin` (`Get-FileHash models\Qwen3.5-4B-int4-ov\*.bin -Algorithm SHA256`)
- latencia real con `--backend openvino` en una requisición de prueba

Estos datos ya están registrados en `docs/HARDWARE_PLAN.md`.

### 2.3 Calentamiento de la caché de pip

Haz una instalación completa de prueba y luego borra la carpeta. En la toma, la
segunda instalación sale de caché en ~30–60 s en lugar de varios minutos.

### 2.4 Documentos que deben estar cerrados

- [x] `docs/HARDWARE_PLAN.md` sin `[VERIFICAR]`
- [x] `docs/SOVEREIGNTY.md` con tu nombre, rol y condiciones de liberación
- [x] `README.md` con la URL del repositorio
- [x] `docs/sbom.json` regenerado con OpenVINO instalado
- [x] Repositorio publicado y verificado con un clon limpio

### 2.5 Escenario de grabación

- Terminal con fuente ≥18 pt, fondo oscuro
- Administrador de tareas → Rendimiento, fijado como ventana lateral
- Notificaciones en **No molestar**, correo y mensajería cerrados
- Navegador sin pestañas ajenas; sesión sin credenciales visibles
- Micrófono probado 10 s
- `ollama` **detenido**, para que `netstat` no muestre puertos extra

---

## 3. TOMA 1 — Sección 1 · Problema y afirmación local

**Material a grabar:** ~1:00. **Cortes permitidos:** sí.
**Estado:** máquina en reposo, `inbox/req_ok.json` abierto en un editor.

**En pantalla:** Administrador de tareas → Rendimiento (CPU, GPU, memoria) y el
archivo de datos sintéticos.

> "Este es el equipo donde corre todo: Acer Aspire Z24-890, Intel Core i5-8400T de seis
> núcleos, gráficos integrados UHD 630 y 32 GB de RAM. **No tiene NPU**, y eso condiciona
> el diseño: la inferencia va sobre CPU.
>
> El problema: el laboratorio pierde alrededor de 210 minutos por semana en requisiciones
> manuales, que es el Paso 6 del mapa de flujo de valor. Intervienen tres firmas físicas
> —Gerencia de Calidad, Compras y Dirección de Planta— y el cuello de botella retrasa la
> compra de reactivos.
>
> Mi afirmación de localidad es precisa: este agente es **local-first y offline-capable**.
> No digo '100 % privado' porque **10 de 13 componentes son locales**; los tres restantes
> son la descarga inicial del modelo, la instalación de paquetes y el entrenamiento, que
> ocurren una sola vez y fuera del equipo.
>
> Los datos que voy a usar son sintéticos y así están etiquetados en los archivos."

**Análisis crítico (obligatorio):**
> "Un modelo local no garantiza soberanía. El runtime, las dependencias y los canales de
> salida son superficie de riesgo igual que el modelo. Lo que sí sale de la máquina son
> las descargas iniciales."

---

## 4. TOMA 2 — Sección 2 · Diseño y ajuste de hardware

**Material:** ~3:00. **Cortes:** sí.
**Estado:** modelo ya convertido y medido.

**En pantalla, en este orden:** diagrama → model card en Hugging Face → comando de
conversión → tamaños antes/después → `HARDWARE_PLAN.md`.

> "Este es el sistema actual y este el propuesto. Sigo una solicitud por el diagrama:
> el formulario escribe el JSON en `inbox/`; el agente lo lee, el modelo extrae los
> campos, el validador aplica reglas, y solo con mi aprobación se emite el borrador.
>
> Elegí Qwen3.5-4B por su model card: es el modelo más pequeño que completa esta tarea,
> que es extracción de campos más una justificación de máximo 12 palabras. La precisión es
> **INT4 con compresión NNCF**, group size 128, y el runtime es **OpenVINO GenAI con el
> modelo incrustado en el proceso**, no servido por OVMS, porque hay un solo consumidor
> y así no abro ningún puerto adicional.
>
> Mi estimación inicial era de unos 3 GB entre pesos, sobrecarga del runtime y caché.
> La medición real fue de **5.5 GB** de RAM pico del proceso, contra 32 GB disponibles.
> Cabe con holgura: **no necesito la opción en la nube**.
>
> Este es el comando de conversión con `optimum-cli`, y estos son los tamaños antes y
> después: de 8.4 gigabytes teóricos en BF16 a **3.33 gigabytes** en disco con INT4.
> El plan completo está en `HARDWARE_PLAN.md`."

**Análisis crítico:**
> "Al comprimir a INT4 perdí resolución numérica. No comparé contra el modelo sin
> cuantizar: esa prueba no la hice. Lo que sí verifiqué: con decodificación greedy la
> salida fue idéntica en tres corridas, y el mismo caso dio veredicto APTO en GGUF y en
> INT4. El error de extracción que apareció en una de mis pruebas —unidad 'unidad' en vez
> de '250 mg'— se repitió igual en las tres corridas: es determinista, y si viene del
> modelo o de la compresión no lo puedo separar sin la corrida en BF16 que no hice.
>
> Mi hipótesis era que pasar de GGUF/llama.cpp a IR INT4 en OpenVINO daría latencia igual
> o mejor sobre CPU. **La hipótesis no se cumplió:** OpenVINO generó a 5.6 tokens por
> segundo frente a 7.4 de Ollama, y la misma requisición tardó 54 s contra 34 s. La causa
> es que el IR es multimodal y cada llamada de texto atraviesa además el modelo de
> embeddings, aunque no envíe imágenes. Lo elijo igual, porque el criterio no es solo
> velocidad: puedo documentar precisión, conversión y dispositivo, y no necesito un
> servicio extra escuchando en un puerto.
>
> Y algo que aprendí midiendo: el modelo razona por defecto y gastaba 1 633 tokens en una
> respuesta de dos frases. Apagar el razonamiento bajó la latencia de 6:59 a 12 s sin
> perder calidad en esta tarea. Esa fue la decisión de diseño más importante del proyecto."

---

## 5. Entre tomas — Repositorio (ya publicado)

Repositorio público: https://github.com/Ivanmdd/intel-u5-agente-requisiciones

Estado: publicado y verificado con un clon limpio (commit `97db550`, 24 archivos, sin
`models/`, `.env`, `.venv`, bitácoras ni borradores).

Antes de la Toma 3, verifica que el remoto responde:

```powershell
git ls-remote https://github.com/Ivanmdd/intel-u5-agente-requisiciones.git
```

Pendiente de editar cuando exista el video: la línea `Video:` del `README.md`.

---

## 6. TOMA 3 — Secciones 3 y 4 · **una sola toma, sin cortes**

**Material:** ~4:00 de grabación continua.
**Estado inicial obligatorio:**

- Ollama detenido
- Ningún formulario corriendo (el clon traerá todo limpio)
- Terminal en una carpeta temporal
- Modelo precargado en un ensayo previo (OpenVINO compila en la primera carga)

### 6.1 Arranque desde el README (2:30 – 3:10 del video)

```powershell
cd $env:TEMP
git clone https://github.com/Ivanmdd/intel-u5-agente-requisiciones.git prueba_demo
cd prueba_demo
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-openvino.txt
pip show openvino-genai
New-Item -ItemType Junction -Path models -Target "C:\IMD\OpenCode\Intel 5 Actividad\models"
python form/app.py
```

> "Arranco desde cero siguiendo el README: clono el repositorio público, creo el entorno
> con Python 3.13 —OpenVINO no tiene ruedas para 3.15—, instalo las dependencias desde
> caché y verifico la versión del runtime. El modelo no está en el repo porque pesa
> 3.3 GB; la rúbrica permite descargarlo antes, así que lo tengo en disco y lo enlazo
> con un junction. Medido en ensayo: la instalación desde caché tardó 47 s."

Abre <http://127.0.0.1:8080> y captura una requisición real:

- Solicitante: cualquiera
- Área: `Laboratorio de Microbiología`
- Detalle: *"Requiero 2 frascos de agar Mueller-Hinton de 500 g, 4 cajas de puntas de
  pipeta estériles 100-1000 µL y 1 estándar de referencia de tetraciclina 250 mg.
  Fecha de solicitud: 2026-12-10. Se requieren para el 2026-12-20 porque inicia la
  validación del método."*

### 6.2 Tarea principal (3:10 – 4:00)

En otra terminal, con el Administrador de tareas al lado:

```powershell
python -m agente.main --file inbox/REQ-1000.json --backend openvino
```

> "El agente lee la solicitud, el modelo extrae los campos y el validador revisa las
> reglas. Fíjate en un detalle: el folio, el solicitante y el área **no los adivina el
> modelo**, vienen del registro estructurado del formulario.
>
> La validación es código, no modelo: fechas coherentes, cantidades positivas, campos
> obligatorios. Si algo falla, el caso no se emite.
>
> El veredicto es APTO, y aquí está el borrador emitido. La latencia fue de **alrededor
> de un minuto** para unos 170 tokens: en mis mediciones va de 53 a 76 segundos según la
> carga del equipo. En el monitor se ve la CPU trabajando y la memoria en torno a
> **5.5 GB**, que es la huella real del proceso con el modelo cargado."

### 6.3 Evidencia (4:35 – 6:05) — **sigue la misma toma**

```powershell
netstat -ano | findstr :8080
```

> "El formulario escucha en **127.0.0.1**, no en 0.0.0.0: no es alcanzable desde la red local."

Desactiva el Wi-Fi **en pantalla**:

```powershell
python -m agente.main --file inbox/REQ-1001.json --backend openvino
```

(captura antes una segunda requisición, o reutiliza un archivo copiado antes de apagar la red)

> "Con la red apagada, la misma tarea se completa igual. Sin red."

```powershell
python -m agente.main --probar-salida https://api.openai.com/v1/chat/completions
Get-Content logs\audit.jsonl -Tail 8
python -m agente.evaluar
```

> "El guardia de salida está en **denegar por defecto**: este destino se bloquea y queda
> registrado. La bitácora tiene fecha, evento, herramienta, destino y si se permitió o se
> bloqueó. Y esta es la tabla de 10 casos: sin el validador, 3 de 10; con el validador,
> 10 de 10.
>
> Para ser preciso: **10 de 13 componentes son locales**. Los que no lo son son las
> descargas iniciales y el entrenamiento del modelo, y los acepto porque ocurren una sola
> vez y no exponen datos de requisiciones."

**Análisis crítico:**
> "La prueba que no hice fue un ataque de inyección de prompt dentro del campo de detalle:
> no verifiqué qué pasa si la solicitud incluye instrucciones dirigidas al modelo. El
> riesgo que deja es que ese texto intente alterar la extracción; el validador lo
> contendría parcialmente, pero no lo sustituye."

---

## 7. TOMA 4 — Sección 5 · Riesgos y entrega

**Material:** ~2:30. **Cortes:** sí.

**En pantalla:** matriz de riesgos → `scripts/sbom.py` → instalación en carpeta limpia →
`policy.json` → `SOVEREIGNTY.md`.

> "Esta es la matriz de riesgos. La mitigación que implementé fue el validador
> determinista con compuerta humana: antes, un caso con fechas ambiguas se emitía sin
> aviso; después, se detiene y pide revisión. Medido con los mismos 10 casos: de 3 de 10
> a 10 de 10.
>
> Este es el SBOM generado del entorno real, con las versiones fijadas y el hash del
> modelo.
>
> El paquete se instala en una carpeta limpia con `git clone` y este checksum lo verifica.
>
> Y aquí está la política: **bloqueado** contra **ajustable**. Bloqueados: la dirección de
> escucha, la lista cerrada de herramientas, las salidas permitidas —vacía— y la
> aprobación humana obligatoria. Ajustables: temperatura y longitud de respuesta, con rango.
>
> Mi decisión de liberación es **[LIBERAR CON CONDICIONES]**, basada en evidencia, no en
> confianza: bitácora, SBOM, prueba sin red, prueba de puertos y tabla de casos.
>
> Dos aprendizajes: primero, que un modelo local no equivale a un sistema soberano.
> Segundo, que lo que no se registra no se puede demostrar. Y una limitación: el agente no
> sustituye la firma del Gerente de Calidad; solo prepara el borrador."

---

## 8. Edición — orden final y tiempos

| Tiempo | Sección | Fuente |
|---|---|---|
| 0:00 – 0:10 | Apertura: nombre, proyecto, qué van a ver | Insertar |
| 0:10 – 1:05 | 1. Problema y afirmación local | Toma 1 |
| 1:05 – 2:30 | 2. Diseño y hardware | Toma 2 |
| 2:30 – 4:55 | 3. Demo del agente | Toma 3 (inicio) |
| 4:55 – 6:25 | 4. Evidencia y pruebas | Toma 3 (final, mismo archivo) |
| 6:25 – 7:25 | 5. Riesgos y entrega | Toma 4 |
| 7:25 – 7:35 | Cierre | Insertar |

Presupuesto real de la demo: llenar el formulario (~20 s) + inferencia (53–76 s) +
narración (~55 s) ≈ 2:10–2:30. En la sección 4, la segunda inferencia con la red apagada
consume otros 50–76 s: `netstat` y Wi-Fi deben narrarse en menos de 35 s en total.
Si ambas inferencias tardan ~75 s, el material suma ~45 s: **recorta la narración de la
sección 2** para no pasar de 8:00.

**Regla de edición:** el archivo de la Toma 3 se corta por delante y por detrás, **nunca
por dentro**. Si sobra tiempo, recorta la narración de la sección 2, no la demo.

---

## 9. Frases que suman y frases que restan

**Suman:**
- "10 de 13 componentes son locales"
- "local-first y offline-capable"
- "denegar por defecto"
- "la validación es código, no modelo"
- "lo que no registro no lo puedo demostrar"
- "local no es lo mismo que soberano"

**Restan:**
- "100 % privado" / "100 % seguro"
- "todo es local"
- "la IA decide sola"
- Cualquier cifra que no se vea en pantalla en ese momento

---

## 10. Riesgos de grabación y planes B

| Riesgo | Plan B |
|---|---|
| OpenVINO no arranca en la toma | Detente. No uses Ollama en la sección 3: la sección 2 declara OpenVINO y quedaría incoherente. Regraba |
| El modelo tarda demasiado (>80 s) en una requisición | Cierra el navegador y procesos en segundo plano; repite. Como plan B, usa `inbox/req_ambigua.json` (99 tokens, ~38 s) para la prueba sin red. No bajes `max_new_tokens` de 192: truncaría el JSON (la salida ocupa ~171 tokens) |
| La salida del modelo no es JSON válido | Ya queda registrado como `extraccion_fallida`. Vuelve a intentarlo en el ensayo; si es recurrente, es un hallazgo honesto para la sección 4 |
| `netstat` muestra puertos extra | Detén Ollama y cualquier otro servicio antes de la toma |
| Se te escapa un secreto en pantalla | Ese fragmento no se usa. No hay forma de "arreglarlo" en edición sin que se note |
| Te pasas de 8 minutos | Solo se califica hasta el minuto 8: recorta la sección 2 |
