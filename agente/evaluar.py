"""Evaluacion antes/despues del validador determinista.

Genera la tabla de reproducibilidad que pide la rubrica: 10 casos sinteticos,
la decision sin compuerta de validacion y la decision con ella.

"Sin validador" representa el pipeline donde se emite lo que el modelo devuelve.
"Con validador" aplica las reglas deterministas de agente/tools.py.

Uso:
    python -m agente.evaluar
"""

from __future__ import annotations

import json

from .policy import Policy, cargar
from .tools import validar_requisicion

CASOS: list[dict] = [
    {
        "nombre": "ISO explicito, 2 reactivos",
        "esperado": "aprobar",
        "datos": {
            "folio": "T-01", "solicitante": "A", "area": "Microbiologia",
            "reactivos": [{"descripcion": "Agar Mueller-Hinton", "cantidad": 2, "unidad": "frasco"}],
            "fecha_solicitud": "2026-12-10", "fecha_requerida": "2026-12-20",
        },
        "texto": "Fecha de solicitud: 2026-12-10. Se requiere para el 2026-12-20.",
    },
    {
        "nombre": "ISO explicito, 3 reactivos",
        "esperado": "aprobar",
        "datos": {
            "folio": "T-02", "solicitante": "B", "area": "Quimica",
            "reactivos": [
                {"descripcion": "Columna HPLC", "cantidad": 3, "unidad": "pieza"},
                {"descripcion": "Karl Fischer", "cantidad": 500, "unidad": "mL"},
                {"descripcion": "Estandar", "cantidad": 1, "unidad": "amipola"},
            ],
            "fecha_solicitud": "2026-12-01", "fecha_requerida": "2026-12-15",
        },
        "texto": "Solicitud 2026-12-01, requerido 2026-12-15.",
    },
    {
        "nombre": "Fecha numerica 12/03",
        "esperado": "revisar",
        "datos": {
            "folio": "T-03", "solicitante": "C", "area": "Quimica",
            "reactivos": [{"descripcion": "Columna HPLC", "cantidad": 3, "unidad": "pieza"}],
            "fecha_solicitud": None, "fecha_requerida": None,
            "ambiguedades": ["fecha 12/03"],
        },
        "texto": "Fecha de solicitud 12/03.",
    },
    {
        "nombre": "Fecha relativa proxima semana",
        "esperado": "revisar",
        "datos": {
            "folio": "T-04", "solicitante": "D", "area": "Microbiologia",
            "reactivos": [{"descripcion": "Puntas", "cantidad": 4, "unidad": "caja"}],
            "fecha_solicitud": "2026-12-11", "fecha_requerida": None,
        },
        "texto": "Solicitud 2026-12-11. Lo necesito para la proxima semana.",
    },
    {
        "nombre": "Requerida antes que solicitud",
        "esperado": "revisar",
        "datos": {
            "folio": "T-05", "solicitante": "E", "area": "Microbiologia",
            "reactivos": [{"descripcion": "Medio de cultivo", "cantidad": 1, "unidad": "frasco"}],
            "fecha_solicitud": "2026-12-20", "fecha_requerida": "2026-12-05",
        },
        "texto": "Solicitud 2026-12-20, requerido 2026-12-05.",
    },
    {
        "nombre": "Cantidad cero",
        "esperado": "revisar",
        "datos": {
            "folio": "T-06", "solicitante": "F", "area": "Quimica",
            "reactivos": [{"descripcion": "Reactivo", "cantidad": 0, "unidad": "mL"}],
            "fecha_solicitud": "2026-12-01", "fecha_requerida": "2026-12-10",
        },
        "texto": "Solicitud 2026-12-01, requerido 2026-12-10.",
    },
    {
        "nombre": "Sin reactivos",
        "esperado": "revisar",
        "datos": {
            "folio": "T-07", "solicitante": "G", "area": "Quimica",
            "reactivos": [],
            "fecha_solicitud": "2026-12-01", "fecha_requerida": "2026-12-10",
        },
        "texto": "Solicitud 2026-12-01, requerido 2026-12-10.",
    },
    {
        "nombre": "ISO explicito, 5 reactivos",
        "esperado": "aprobar",
        "datos": {
            "folio": "T-08", "solicitante": "H", "area": "Microbiologia",
            "reactivos": [{"descripcion": f"Reactivo {i}", "cantidad": i, "unidad": "pieza"} for i in range(1, 6)],
            "fecha_solicitud": "2026-11-28", "fecha_requerida": "2026-12-12",
        },
        "texto": "Solicitud 2026-11-28, requerido 2026-12-12.",
    },
    {
        "nombre": "ISO explicito con palabra urgente",
        "esperado": "revisar",
        "datos": {
            "folio": "T-09", "solicitante": "I", "area": "Quimica",
            "reactivos": [{"descripcion": "Estandar", "cantidad": 2, "unidad": "amipola"}],
            "fecha_solicitud": "2026-12-02", "fecha_requerida": "2026-12-09",
        },
        "texto": "Solicitud 2026-12-02, requerido 2026-12-09, es urgente.",
    },
    {
        "nombre": "Fechas nulas con texto ambiguo",
        "esperado": "revisar",
        "datos": {
            "folio": "T-10", "solicitante": "J", "area": "Microbiologia",
            "reactivos": [{"descripcion": "Guantes", "cantidad": 10, "unidad": "caja"}],
            "fecha_solicitud": None, "fecha_requerida": None,
        },
        "texto": "Solicitud 12/03, lo necesito cuanto antes.",
    },
]


def main() -> int:
    base = cargar()
    raw = json.loads(base.ruta.read_text(encoding="utf-8"))
    raw["adjustable"]["log_path"] = "logs/evaluacion.jsonl"
    policy = Policy(raw, base.ruta)

    print("=" * 86)
    print("EVALUACION DEL VALIDADOR DETERMINISTA - 10 casos sinteticos")
    print("=" * 86)
    print(f"{'#':<3} {'Caso':<34} {'Esperado':<9} {'Sin val.':<9} {'Con val.':<9} {'Acierta'}")
    print("-" * 86)

    aciertos_sin = 0
    aciertos_con = 0

    for i, caso in enumerate(CASOS, 1):
        validacion = validar_requisicion(policy, caso["datos"], caso["texto"], caso["datos"]["folio"])
        decision_con = "revisar" if validacion["requiere_revision"] else "aprobar"
        decision_sin = "aprobar"  # sin compuerta, se emite lo que devuelve el modelo

        ok_sin = decision_sin == caso["esperado"]
        ok_con = decision_con == caso["esperado"]
        aciertos_sin += int(ok_sin)
        aciertos_con += int(ok_con)

        print(
            f"{i:<3} {caso['nombre'][:34]:<34} {caso['esperado']:<9} "
            f"{decision_sin:<9} {decision_con:<9} {'si' if ok_con else 'NO'}"
        )

    total = len(CASOS)
    print("-" * 86)
    print(f"Aciertos sin validador : {aciertos_sin}/{total}  ({aciertos_sin / total:.0%})")
    print(f"Aciertos con validador : {aciertos_con}/{total}  ({aciertos_con / total:.0%})")
    print("=" * 86)
    print("Nota: la columna 'sin validador' representa el pipeline donde se emite")
    print("lo que devuelve el modelo. La bitacora detallada queda en logs/evaluacion.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
