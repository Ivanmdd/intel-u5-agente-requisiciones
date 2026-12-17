"""Carga y aplica policy.json.

Los ajustes en 'locked' no se pueden cambiar en ejecucion: si alguien los
modifica, el agente se niega a arrancar. Los 'adjustable' se validan contra
su rango declarado.
"""

from __future__ import annotations

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_POLICY = RAIZ / "policy.json"


class PolicyError(RuntimeError):
    """Se lanza cuando la configuracion viola la politica."""


class Policy:
    def __init__(self, raw: dict, ruta: Path):
        self._raw = raw
        self.ruta = ruta
        self.raiz = RAIZ
        self._validar()

    def _validar(self) -> None:
        locked = self._raw.get("locked")
        adjustable = self._raw.get("adjustable")
        if not isinstance(locked, dict) or not isinstance(adjustable, dict):
            raise PolicyError("policy.json debe tener las secciones 'locked' y 'adjustable'")

        # Ajustes bloqueados: no hay forma de saltarlos desde codigo.
        if locked.get("bind_host") != "127.0.0.1":
            raise PolicyError(
                "Viola la politica: bind_host esta bloqueado en 127.0.0.1 "
                f"(se encontro {locked.get('bind_host')!r})"
            )
        if locked.get("outbound_destinations"):
            raise PolicyError(
                "Viola la politica: outbound_destinations debe quedar vacio "
                "(regla de partida: denegar por defecto)"
            )
        if not locked.get("allowed_tools"):
            raise PolicyError("Viola la politica: allowed_tools no puede estar vacio")

        # Ajustes modificables: validados contra su rango.
        for clave, spec in adjustable.items():
            if isinstance(spec, dict) and "value" in spec:
                valor = spec["value"]
                minimo = spec.get("min")
                maximo = spec.get("max")
                if minimo is not None and valor < minimo:
                    raise PolicyError(f"{clave}={valor} por debajo del minimo {minimo}")
                if maximo is not None and valor > maximo:
                    raise PolicyError(f"{clave}={valor} por encima del maximo {maximo}")

    @property
    def locked(self) -> dict:
        return self._raw["locked"]

    @property
    def adjustable(self) -> dict:
        return self._raw["adjustable"]

    def valor(self, clave: str):
        """Devuelve el valor efectivo de una clave, sea locked o adjustable."""
        for seccion in (self.adjustable, self.locked):
            if clave in seccion:
                item = seccion[clave]
                if isinstance(item, dict) and "value" in item:
                    return item["value"]
                return item
        raise PolicyError(f"Clave desconocida en la politica: {clave}")

    def herramienta_permitida(self, nombre: str) -> bool:
        """Si la herramienta no esta en la lista, no existe para el agente."""
        return nombre in self.locked["allowed_tools"]

    def ruta_de(self, clave: str) -> Path:
        return self.raiz / self.valor(clave)


def cargar(ruta: str | Path | None = None) -> Policy:
    p = Path(ruta) if ruta else RUTA_POLICY
    if not p.is_absolute():
        p = RAIZ / p
    if not p.exists():
        raise PolicyError(f"No se encontro la politica: {p}")
    with p.open(encoding="utf-8") as f:
        raw = json.load(f)
    return Policy(raw, p)
