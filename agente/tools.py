"""Herramientas del agente.

Todo lo determinista vive aqui. Si una herramienta no esta en
policy.json -> allowed_tools, el agente no puede invocarla.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from .policy import Policy

PATRON_FECHA_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
PATRON_FECHA_NUM = re.compile(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b")

EXPRESIONES_RELATIVAS = (
    "proxima semana",
    "proximamente",
    "manana",
    "esta semana",
    "siguiente semana",
    "fin de mes",
    "lo antes posible",
    "cuanto antes",
    "en dos semanas",
    "urgente",
)


# --------------------------------------------------------------------------- #
# Bitacora de auditoria (solo de anadir)
# --------------------------------------------------------------------------- #
def ahora_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def registrar_evento(policy: Policy, evento: str, **campos) -> dict:
    """Escribe una linea JSON en logs/audit.jsonl. Nunca sobrescribe."""
    if not policy.herramienta_permitida("registrar_evento"):
        raise PermissionError("Herramienta no permitida por la politica: registrar_evento")

    ruta = policy.ruta_de("log_path")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    registro = {"ts": ahora_iso(), "evento": evento}
    registro.update(campos)
    with ruta.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    return registro


# --------------------------------------------------------------------------- #
# Herramientas
# --------------------------------------------------------------------------- #
def leer_solicitud(policy: Policy, ruta_rel: str | Path) -> dict:
    """Carga una solicitud del inbox local. No toca la red."""
    if not policy.herramienta_permitida("leer_solicitud"):
        raise PermissionError("Herramienta no permitida por la politica: leer_solicitud")

    ruta = Path(ruta_rel)
    if not ruta.is_absolute():
        ruta = policy.raiz / ruta
    if not ruta.exists():
        raise FileNotFoundError(f"No existe la solicitud: {ruta}")

    datos = json.loads(ruta.read_text(encoding="utf-8"))
    try:
        destino = str(ruta.relative_to(policy.raiz))
    except ValueError:
        destino = ruta.name

    registrar_evento(
        policy,
        "tool_call",
        herramienta="leer_solicitud",
        destino=destino,
        permitido=True,
        detalle={"bytes": ruta.stat().st_size},
    )
    return datos


def texto_desde_solicitud(solicitud: dict) -> str:
    """Convierte la solicitud del formulario en el texto plano que ve el modelo."""
    partes = [
        f"Solicitante: {solicitud.get('solicitante', '')}",
        f"Area: {solicitud.get('area', '')}",
        "Detalle de la requisicion:",
        str(solicitud.get("detalle", "")),
    ]
    return "\n".join(partes)


# --------------------------------------------------------------------------- #
# Validacion determinista (sin modelo)
# --------------------------------------------------------------------------- #
def detectar_ambiguedad(texto: str) -> list[str]:
    """Fechas numericas no ISO y expresiones relativas: senales de revision humana."""
    hallazgos: list[str] = []

    sin_iso = PATRON_FECHA_ISO.sub(" ", texto)
    for m in PATRON_FECHA_NUM.finditer(sin_iso):
        hallazgos.append(f"fecha_numerica:{m.group(0)}")

    bajo = texto.lower()
    for expr in EXPRESIONES_RELATIVAS:
        if expr in bajo:
            hallazgos.append(f"expresion_relativa:{expr}")

    return hallazgos


def _fecha(valor) -> dt.date | None:
    if not isinstance(valor, str):
        return None
    try:
        return dt.date.fromisoformat(valor.strip())
    except ValueError:
        return None


def validar_requisicion(
    policy: Policy,
    datos: dict,
    texto_original: str = "",
    trace_id: str | None = None,
) -> dict:
    """Reglas de negocio. Esto NO lo decide el modelo."""
    if not policy.herramienta_permitida("validar_requisicion"):
        raise PermissionError("Herramienta no permitida por la politica: validar_requisicion")

    fallas: list[str] = []
    notas: list[str] = []

    def falla(nombre: str) -> None:
        if nombre not in fallas:
            fallas.append(nombre)

    if not str(datos.get("folio") or "").strip():
        falla("folio_ausente")
    if not str(datos.get("solicitante") or "").strip():
        falla("solicitante_ausente")
    if not str(datos.get("area") or "").strip():
        falla("area_ausente")

    reactivos = datos.get("reactivos")
    if not isinstance(reactivos, list) or not reactivos:
        falla("reactivos_ausentes")
    else:
        for item in reactivos:
            if not isinstance(item, dict):
                falla("reactivo_malformado")
                break
            if not str(item.get("descripcion") or "").strip():
                falla("reactivo_sin_descripcion")
                break
            cantidad = item.get("cantidad")
            if not isinstance(cantidad, (int, float)) or isinstance(cantidad, bool) or cantidad <= 0:
                falla("cantidad_invalida")
                break

    fecha_solicitud = _fecha(datos.get("fecha_solicitud"))
    fecha_requerida = _fecha(datos.get("fecha_requerida"))
    if fecha_solicitud is None:
        falla("fecha_solicitud_ilegible")
    if fecha_requerida is None:
        falla("fecha_requerida_ilegible")
    if fecha_solicitud and fecha_requerida and fecha_requerida < fecha_solicitud:
        falla("fechas_incoherentes")

    ambiguas = detectar_ambiguedad(texto_original)
    if ambiguas:
        falla("fecha_ambigua_en_texto")

    for amb in datos.get("ambiguedades") or []:
        if str(amb).strip():
            notas.append(f"modelo_reporta:{amb}")

    requiere_revision = bool(fallas) or bool(notas)

    resultado = {
        "ok": not fallas,
        "reglas_fallidas": fallas,
        "notas": notas,
        "ambiguedades_detectadas": ambiguas,
        "requiere_revision": requiere_revision,
    }

    registrar_evento(
        policy,
        "validacion",
        trace_id=trace_id,
        resultado="revisar" if requiere_revision else "ok",
        reglas_fallidas=fallas,
        ambiguedades=ambiguas,
        permitido=True,
    )
    return resultado


# --------------------------------------------------------------------------- #
# Salida y guardia de red
# --------------------------------------------------------------------------- #
def verificar_destino(policy: Policy, destino: str) -> bool:
    """Regla de partida: denegar por defecto. Deja rastro en la bitacora."""
    permitidos = [d for d in (policy.valor("outbound_destinations") or []) if d]
    permitido = any(destino == d or destino.startswith(d) for d in permitidos)

    registrar_evento(
        policy,
        "outbound_allowed" if permitido else "outbound_blocked",
        destino=destino,
        permitido=permitido,
        motivo=None if permitido else "destino_no_en_lista",
    )
    return permitido


def emitir_borrador(
    policy: Policy,
    datos: dict,
    validacion: dict,
    aprobacion: str,
    trace_id: str,
) -> Path:
    """Escribe el borrador para Compras en outbox/."""
    if not policy.herramienta_permitida("emitir_borrador"):
        raise PermissionError("Herramienta no permitida por la politica: emitir_borrador")

    carpeta = policy.ruta_de("outbox_dir")
    carpeta.mkdir(parents=True, exist_ok=True)

    folio = str(datos.get("folio") or trace_id)
    ruta = carpeta / f"{folio}_borrador.md"

    lineas = [
        f"# Borrador de requisicion {folio}",
        "",
        f"- Solicitante: {datos.get('solicitante') or 'NO DETECTADO'}",
        f"- Area: {datos.get('area') or 'NO DETECTADO'}",
        f"- Fecha de solicitud: {datos.get('fecha_solicitud') or 'NO DETECTADA'}",
        f"- Fecha requerida: {datos.get('fecha_requerida') or 'NO DETECTADA'}",
        "",
        "## Reactivos",
        "",
    ]

    for item in datos.get("reactivos") or []:
        if isinstance(item, dict):
            lineas.append(
                f"- {item.get('descripcion', '?')} | "
                f"{item.get('cantidad', '?')} {item.get('unidad') or ''}".rstrip()
            )

    lineas += [
        "",
        "## Justificacion",
        "",
        str(datos.get("justificacion") or "(sin justificacion)"),
        "",
        "## Estado de validacion",
        "",
        f"- Resultado: {'OK' if validacion.get('ok') else 'CON OBSERVACIONES'}",
        f"- Reglas fallidas: {', '.join(validacion.get('reglas_fallidas') or []) or 'ninguna'}",
        f"- Ambiguedades detectadas: {', '.join(validacion.get('ambiguedades_detectadas') or []) or 'ninguna'}",
        f"- Aprobacion humana: {aprobacion}",
        f"- Traza: {trace_id}",
        "",
        "> Documento generado localmente. No sustituye la firma del Gerente de Calidad.",
    ]

    ruta.write_text("\n".join(lineas), encoding="utf-8")

    try:
        destino = str(ruta.relative_to(policy.raiz))
    except ValueError:
        destino = ruta.name

    registrar_evento(
        policy,
        "tool_call",
        herramienta="emitir_borrador",
        destino=destino,
        permitido=True,
        trace_id=trace_id,
        aprobacion=aprobacion,
    )
    return ruta
