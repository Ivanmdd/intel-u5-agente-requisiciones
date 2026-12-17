"""Backends de inferencia local.

Dos formas de correr el mismo agente:

  ollama    -> prototipo y linea base (GGUF / llama.cpp)
  openvino  -> entrega final (IR INT4 sobre OpenVINO GenAI, dispositivo CPU)

El agente no cambia: solo cambia quien produce el texto.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from .policy import Policy

PROMPT_SISTEMA = """Eres un asistente de un laboratorio ISO 17025. Convierte la requisicion a JSON.

Devuelve SOLO el JSON, en UNA sola linea, sin markdown ni texto adicional.

{"folio":null,"solicitante":null,"area":null,"reactivos":[{"descripcion":"","cantidad":0,"unidad":null}],"fecha_solicitud":null,"fecha_requerida":null,"ambiguedades":[],"justificacion":""}

Reglas:
1. Fechas en formato AAAA-MM-DD. Si son ambiguas (12/03) o relativas (proxima semana), dejalas en null y anotalas en "ambiguedades". No las adivines.
2. No inventes cantidades, fechas ni proveedores. Si un dato no aparece, usa null.
3. "cantidad" es un numero, sin unidades dentro del campo.
4. "justificacion": maximo 12 palabras.
"""


def construir_prompt(texto_solicitud: str) -> str:
    return f"{PROMPT_SISTEMA}\n\nSOLICITUD:\n{texto_solicitud}\n\nJSON:"


def extraer_json(texto: str) -> dict:
    """Recorta el primer objeto JSON de la respuesta del modelo."""
    inicio = texto.find("{")
    fin = texto.rfind("}")
    if inicio == -1 or fin <= inicio:
        raise ValueError(f"El modelo no devolvio un JSON reconocible:\n{texto[:300]}")
    return json.loads(texto[inicio : fin + 1])


class OllamaBackend:
    """Backend de prototipo. Requiere `ollama serve` en 127.0.0.1:11434."""

    nombre = "ollama"
    dispositivo = "CPU"

    def __init__(self, policy: Policy):
        self.policy = policy
        self.modelo = os.environ.get("OLLAMA_MODELO") or policy.valor("ollama_model")
        self.host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")

    def generar(self, prompt: str) -> dict:
        cuerpo = {
            "model": self.modelo,
            "prompt": prompt,
            "stream": False,
            "think": False,  # el modelo razona por defecto: aqui se apaga
            "keep_alive": "30m",
            "options": {
                "temperature": float(self.policy.valor("temperature")),
                "num_predict": int(self.policy.valor("max_new_tokens")),
            },
        }

        peticion = urllib.request.Request(
            f"{self.host}/api/generate",
            data=json.dumps(cuerpo).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(peticion, timeout=900) as respuesta:
                datos = json.loads(respuesta.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Ollama no responde en {self.host}. Inicia el servicio con: ollama serve"
            ) from exc

        latencia_ms = int((time.perf_counter() - t0) * 1000)
        eval_ns = datos.get("eval_duration") or 0
        tasa = (datos.get("eval_count") or 0) / (eval_ns / 1e9) if eval_ns else 0.0
        return {
            "texto": datos.get("response", ""),
            "modelo": self.modelo,
            "dispositivo": self.dispositivo,
            "precision": "Q4_K_M (GGUF)",
            "tokens_in": int(datos.get("prompt_eval_count") or 0),
            "tokens_out": int(datos.get("eval_count") or 0),
            "throughput_tps": float(tasa),
            "latencia_ms": latencia_ms,
        }


class OpenVINOBackend:
    """Backend de entrega. Requiere openvino-genai y el IR INT4 en models/."""

    nombre = "openvino"

    # El modelo razona por defecto. Este runtime no expone el interruptor
    # (set_chat_template falla con "Chat mode is not supported"), asi que la
    # plantilla se aplica al tokenizador. Es idempotente: se puede repetir.
    MARCA_SIN_THINK = "{%- set enable_thinking = false %}"

    def __init__(self, policy: Policy):
        self.policy = policy
        self.modelo = str(policy.ruta_de("model_dir"))
        self.dispositivo = str(policy.valor("device"))
        self._pipe = None
        self._config = None

    def _plantilla_sin_razonamiento(self) -> str:
        ruta = Path(self.modelo) / "chat_template.jinja"
        if not ruta.exists():
            raise RuntimeError(f"No se encontro la plantilla de chat en {ruta}")
        plantilla = ruta.read_text(encoding="utf-8")
        if self.MARCA_SIN_THINK not in plantilla:
            plantilla = self.MARCA_SIN_THINK + plantilla
        return plantilla

    def _cargar(self) -> None:
        try:
            import openvino_genai as ovg
        except ImportError as exc:
            raise RuntimeError(
                "Falta openvino-genai. Instala con:\n"
                "  py -3.13 -m venv .venv\n"
                "  .venv\\Scripts\\pip install -r requirements-openvino.txt"
            ) from exc

        if not os.path.isdir(self.modelo):
            raise RuntimeError(
                f"No existe el modelo IR en {self.modelo}.\n"
                "Descargalo con: hf download OpenVINO/Qwen3.5-4B-int4-ov "
                "--local-dir models/Qwen3.5-4B-int4-ov"
            )

        self._ovg = ovg
        plantilla = self._plantilla_sin_razonamiento()

        try:
            self._pipe = ovg.VLMPipeline(self.modelo, self.dispositivo)
            self._pipe.get_tokenizer().set_chat_template(plantilla)
        except Exception:  # noqa: BLE001 - IR de solo texto
            self._pipe = ovg.LLMPipeline(self.modelo, self.dispositivo)
            self._pipe.get_tokenizer().set_chat_template(plantilla)

        config = ovg.GenerationConfig()
        try:
            config.max_new_tokens = int(self.policy.valor("max_new_tokens"))
        except Exception:  # noqa: BLE001
            pass
        try:
            config.do_sample = False  # greedy: salida reproducible
        except Exception:  # noqa: BLE001
            pass
        self._config = config

    def generar(self, prompt: str) -> dict:
        if self._pipe is None:
            self._cargar()

        t0 = time.perf_counter()
        salida = self._pipe.generate(prompt, generation_config=self._config)
        latencia_ms = int((time.perf_counter() - t0) * 1000)

        textos = getattr(salida, "texts", None)
        texto = textos[0] if textos else (salida if isinstance(salida, str) else str(salida))

        tokens_in = tokens_out = 0
        throughput = 0.0
        try:
            medidas = salida.perf_metrics
            entrada = medidas.get_num_input_tokens()
            salida_n = medidas.get_num_generated_tokens()
            tokens_in = int(getattr(entrada, "mean", entrada))
            tokens_out = int(getattr(salida_n, "mean", salida_n))
            ritmo = medidas.get_throughput()
            throughput = float(getattr(ritmo, "mean", ritmo))
        except Exception:  # noqa: BLE001 - metricas opcionales
            pass

        return {
            "texto": texto,
            "modelo": os.path.basename(self.modelo.rstrip("\\/")),
            "dispositivo": self.dispositivo,
            "precision": str(self.policy.valor("model_precision")),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "throughput_tps": throughput,
            "latencia_ms": latencia_ms,
        }


def crear_backend(policy: Policy, nombre: str):
    if nombre == "ollama":
        return OllamaBackend(policy)
    if nombre == "openvino":
        return OpenVINOBackend(policy)
    raise ValueError(f"Backend desconocido: {nombre}")
