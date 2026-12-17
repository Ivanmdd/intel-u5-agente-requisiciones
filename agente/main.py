"""Agente local de ingreso de requisiciones.

Uso:
  python -m agente.main --file inbox/req_ok.json
  python -m agente.main --file inbox/req_ambigua.json --backend openvino
  python -m agente.main --probar-salida https://api.openai.com/v1/chat/completions
"""

from __future__ import annotations

import argparse
import os
import sys

from .llm import construir_prompt, crear_backend, extraer_json
from .policy import PolicyError, cargar
from .tools import (
    emitir_borrador,
    leer_solicitud,
    registrar_evento,
    texto_desde_solicitud,
    validar_requisicion,
    verificar_destino,
)


def _linea(texto: str = "") -> None:
    print(texto)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agente local de ingreso de requisiciones (ISO 17025)")
    parser.add_argument("--file", help="Ruta de la solicitud, por ejemplo inbox/req_ok.json")
    parser.add_argument(
        "--backend",
        default="ollama",
        choices=["ollama", "openvino"],
        help="ollama = prototipo; openvino = entrega final",
    )
    parser.add_argument(
        "--probar-salida",
        metavar="DESTINO",
        help="Prueba el guardia de salida contra un destino y termina",
    )
    parser.add_argument("--policy", default=None, help="Ruta alternativa a policy.json")
    parser.add_argument("--debug", action="store_true", help="Muestra la respuesta cruda del modelo")
    args = parser.parse_args(argv)

    try:
        policy = cargar(args.policy)
    except PolicyError as exc:
        _linea(f"POLITICA INVALIDA: {exc}")
        return 3

    outbound = policy.valor("outbound_destinations") or []
    _linea("=" * 68)
    _linea("AGENTE LOCAL DE REQUISICIONES - ISO 17025 (Paso 6 del VSM)")
    _linea(f"Politica : {policy.ruta.name}")
    _linea(f"Escucha  : {policy.locked['bind_host']}:{policy.locked['bind_port']} (solo loopback)")
    _linea(f"Salida   : {', '.join(outbound) if outbound else 'ninguno (denegar por defecto)'}")
    _linea("=" * 68)

    if args.probar_salida:
        permitido = verificar_destino(policy, args.probar_salida)
        estado = "PERMITIDO" if permitido else "BLOQUEADO"
        _linea(f"Guardia de salida -> {args.probar_salida}: {estado}")
        _linea("Evento registrado en la bitacora de auditoria.")
        return 0 if not permitido else 1

    if not args.file:
        _linea("Falta --file. Solicitudes disponibles:")
        for ruta in sorted(policy.ruta_de("inbox_dir").glob("*.json")):
            _linea(f"  - {ruta.relative_to(policy.raiz)}")
        return 3

    # ---------------------------------------------------------------- 1. leer
    _linea(f"[1/5] Leyendo solicitud: {args.file}")
    try:
        solicitud = leer_solicitud(policy, args.file)
    except (FileNotFoundError, PermissionError) as exc:
        _linea(f"ERROR: {exc}")
        return 3

    texto = texto_desde_solicitud(solicitud)
    trace_id = str(solicitud.get("folio") or "SIN-FOLIO")
    _linea(f"      Folio {trace_id} | {len(texto)} caracteres de entrada")

    # ------------------------------------------------------------- 2. modelo
    backend = crear_backend(policy, args.backend)
    _linea(f"[2/5] Modelo: {backend.modelo} ({backend.nombre}, dispositivo {backend.dispositivo})")
    _linea("      Generando...")
    try:
        respuesta = backend.generar(construir_prompt(texto))
    except RuntimeError as exc:
        _linea(f"ERROR DE INFERENCIA: {exc}")
        return 3

    registrar_evento(
        policy,
        "model_inference",
        trace_id=trace_id,
        modelo=respuesta["modelo"],
        precision=respuesta["precision"],
        device=respuesta["dispositivo"],
        tokens_in=respuesta["tokens_in"],
        tokens_out=respuesta["tokens_out"],
        latencia_ms=respuesta["latencia_ms"],
        permitido=True,
    )

    # --------------------------------------------------------- 3. extraccion
    _linea("[3/5] Extrayendo JSON")
    if args.debug:
        _linea("--- respuesta cruda del modelo ---")
        _linea(respuesta["texto"])
        _linea("--- fin ---")
    try:
        datos = extraer_json(respuesta["texto"])
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de parseo se registra
        _linea(f"ERROR: {exc}")
        _linea("      La respuesta cruda quedo registrada como caso fallido.")
        registrar_evento(
            policy,
            "extraccion_fallida",
            trace_id=trace_id,
            motivo=str(exc)[:200],
            permitido=False,
        )
        return 3

    # El folio, el solicitante y el area ya vienen estructurados del formulario:
    # no se le piden al modelo. Solo se completan si el modelo devolvio null.
    rellenados = []
    for campo in ("folio", "solicitante", "area"):
        if not str(datos.get(campo) or "").strip():
            datos[campo] = solicitud.get(campo)
            rellenados.append(campo)
    if rellenados:
        _linea(f"      Metadatos tomados del formulario: {', '.join(rellenados)}")

    # --------------------------------------------------------- 4. validacion
    _linea("[4/5] Validacion determinista (no la decide el modelo)")
    validacion = validar_requisicion(policy, datos, texto, trace_id)

    if validacion["ok"]:
        _linea("      Reglas: OK")
    else:
        _linea(f"      Reglas fallidas: {', '.join(validacion['reglas_fallidas'])}")
    if validacion["ambiguedades_detectadas"]:
        _linea(f"      Ambiguedades: {', '.join(validacion['ambiguedades_detectadas'])}")
    if validacion["notas"]:
        _linea(f"      El modelo reporto: {', '.join(validacion['notas'])}")

    _linea(f"      Veredicto: {'REQUIERE REVISION HUMANA' if validacion['requiere_revision'] else 'APTO'}")

    # -------------------------------------------------------- 5. aprobacion
    _linea("[5/5] Compuerta de aprobacion humana")
    try:
        respuesta_humano = input("      ¿Aprueba emitir el borrador? [s/N]: ").strip().lower()
    except EOFError:
        respuesta_humano = "n"

    aprobado = respuesta_humano in {"s", "si", "sí", "y", "yes"}

    if not aprobado:
        registrar_evento(
            policy,
            "aprobacion_humana",
            trace_id=trace_id,
            actor="operador",
            decision="rechazado",
            permitido=False,
        )
        _linea("      NO se emitio el borrador. Caso enviado a revision manual.")
        _resumen(respuesta)
        return 0

    registrar_evento(
        policy,
        "aprobacion_humana",
        trace_id=trace_id,
        actor="operador",
        decision="aprobado",
        permitido=True,
    )

    ruta = emitir_borrador(policy, datos, validacion, "aprobado", trace_id)
    _linea(f"      Borrador emitido: {ruta.relative_to(policy.raiz)}")
    _resumen(respuesta)
    return 0


def _pico_ram_mb() -> float | None:
    """Pico de memoria del propio proceso. Solo en Windows, sin dependencias."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Contadores(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        funcion = kernel32.K32GetProcessMemoryInfo
        funcion.argtypes = [wintypes.HANDLE, ctypes.POINTER(Contadores), wintypes.DWORD]
        funcion.restype = wintypes.BOOL

        c = Contadores()
        c.cb = ctypes.sizeof(Contadores)
        if not funcion(kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return None
        return round(c.PeakWorkingSetSize / (1024 * 1024), 0)
    except Exception:  # noqa: BLE001
        return None


def _resumen(respuesta: dict) -> None:
    latencia_s = respuesta["latencia_ms"] / 1000
    tokens = respuesta["tokens_out"]
    ritmo = respuesta.get("throughput_tps") or 0.0
    tasa = f"{ritmo:.2f} tok/s" if ritmo else "n/d"
    ram = _pico_ram_mb()
    _linea("")
    _linea("-" * 68)
    _linea(f"Latencia total : {latencia_s:.2f} s")
    _linea(f"Tokens salida  : {tokens}  (generacion {tasa})")
    if ram:
        _linea(f"RAM pico       : {ram:.0f} MB (proceso completo)")
    _linea(f"Dispositivo    : {respuesta['dispositivo']} | precision {respuesta['precision']}")
    _linea("Bitacora       : ver logs/audit.jsonl")
    _linea("-" * 68)


if __name__ == "__main__":
    sys.exit(main())
