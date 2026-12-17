"""Genera el SBOM (inventario de componentes) en docs/sbom.json.

Solo usa biblioteca estandar: lee las distribuciones instaladas en el entorno
donde corre el agente y registra la plataforma y el modelo en uso.

Uso:
    python scripts/sbom.py
"""

from __future__ import annotations

import json
import platform
import sys
from datetime import datetime
from importlib import metadata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

DESTINO = RAIZ / "docs" / "sbom.json"


def componentes_instalados() -> list[dict]:
    vistos: set[str] = set()
    salida: list[dict] = []

    for dist in metadata.distributions():
        try:
            nombre = (dist.metadata["Name"] or "").strip()
            version = (dist.version or "").strip()
        except Exception:  # noqa: BLE001 - metadatos corruptos en el entorno
            continue
        if not nombre or not version:
            continue
        clave = nombre.lower()
        if clave in vistos:
            continue
        vistos.add(clave)

        licencia = ""
        for campo in ("License-Expression", "License"):
            try:
                valor = dist.metadata[campo] if campo in dist.metadata else None
            except Exception:  # noqa: BLE001
                valor = None
            licencia = (valor or "").strip()
            if licencia:
                break

        salida.append(
            {
                "tipo": "libreria",
                "nombre": nombre,
                "version": version,
                "licencia": (licencia or "NO DECLARADA").splitlines()[0][:80],
            }
        )

    return sorted(salida, key=lambda c: c["nombre"].lower())


def hash_modelo(ruta: Path) -> str | None:
    """SHA-256 del archivo .bin principal del IR, por bloques de 8 MB."""
    if not ruta.exists():
        return None
    import hashlib

    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def main() -> int:
    politica = {}
    ruta_policy = RAIZ / "policy.json"
    if ruta_policy.exists():
        politica = json.loads(ruta_policy.read_text(encoding="utf-8"))

    locked = politica.get("locked", {})
    ir = Path(locked.get("model_dir", "models/Qwen3.5-4B-int4-ov"))
    if not ir.is_absolute():
        ir = RAIZ / ir
    peso_principal = ir / "openvino_language_model.bin"
    digest = hash_modelo(peso_principal)
    if digest:
        print(f"hash calculado sobre {peso_principal.name}")

    sbom = {
        "bomFormat": "CycloneDX-simplificado",
        "specVersion": "1.5 (subconjunto)",
        "generado": datetime.now().astimezone().isoformat(timespec="seconds"),
        "herramienta": "scripts/sbom.py",
        "sistema": {
            "python": platform.python_version(),
            "plataforma": platform.platform(),
            "arquitectura": platform.machine(),
        },
        "modelo": {
            "nombre": "Qwen3.5-4B",
            "ir": str(ir.relative_to(RAIZ)).replace("\\", "/") if ir.is_relative_to(RAIZ) else str(ir),
            "precision": locked.get("model_precision", "int4"),
            "runtime": "OpenVINO GenAI",
            "dispositivo": locked.get("device", "CPU"),
            "licencia": "Apache-2.0",
            "archivo_hasheado": peso_principal.name,
            "hash_sha256": digest or "[modelo no descargado al generar el SBOM]",
        },
        "componentes": componentes_instalados(),
    }

    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(json.dumps(sbom, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"SBOM generado: {DESTINO.relative_to(RAIZ)}")
    print(f"Componentes registrados: {len(sbom['componentes'])}")
    print(f"Python {sbom['sistema']['python']} | {sbom['sistema']['plataforma']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
