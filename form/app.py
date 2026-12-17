"""Formulario local de requisiciones.

Escucha SOLO en 127.0.0.1 (lo impone policy.json -> locked.bind_host) y escribe
cada envio como un archivo JSON en inbox/. No usa la red para nada mas.

Uso:
    python form/app.py
    -> http://127.0.0.1:8080
"""

from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from agente.policy import cargar  # noqa: E402
from agente.tools import ahora_iso, registrar_evento  # noqa: E402

POLICY = cargar()
HOST = POLICY.locked["bind_host"]
PUERTO = int(POLICY.locked["bind_port"])
INBOX = POLICY.ruta_de("inbox_dir")
INBOX.mkdir(parents=True, exist_ok=True)

MAX_DETALLE = 2000
PATRON_FOLIO = re.compile(r"REQ-(\d+)\.json$", re.IGNORECASE)


def siguiente_folio() -> str:
    numeros = [
        int(m.group(1))
        for m in (PATRON_FOLIO.search(p.name) for p in INBOX.glob("REQ-*.json"))
        if m
    ]
    # Los folios del formulario empiezan en 1000 para no chocar con los
    # archivos de prueba (req_ok.json / req_ambigua.json -> REQ-0042, REQ-0043).
    return f"REQ-{(max(numeros) + 1) if numeros else 1000:04d}"


ESTILO = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body {
  font-family: 'Segoe UI', system-ui, sans-serif;
  font-size: 20px; line-height: 1.5;
  margin: 0; padding: 32px;
  background: #f4f6f8; color: #16202a;
}
main { max-width: 780px; margin: 0 auto; background: #fff; padding: 32px 36px;
       border-radius: 10px; box-shadow: 0 2px 12px rgba(0,0,0,.08); }
h1 { font-size: 28px; margin: 0 0 4px; }
p.sub { color: #56636f; margin: 0 0 28px; font-size: 17px; }
label { display: block; font-weight: 600; margin: 20px 0 6px; }
input, textarea {
  width: 100%; padding: 12px 14px; font-size: 19px; font-family: inherit;
  border: 1px solid #c3ccd6; border-radius: 6px; background: #fff;
}
textarea { min-height: 190px; resize: vertical; }
button {
  margin-top: 26px; padding: 14px 28px; font-size: 20px; font-weight: 600;
  color: #fff; background: #0b6bcb; border: 0; border-radius: 6px; cursor: pointer;
}
button:hover { background: #095ab0; }
.dato { background: #eef4fb; border-left: 5px solid #0b6bcb;
        padding: 14px 18px; margin: 18px 0; border-radius: 4px; }
code { background: #eef1f4; padding: 2px 6px; border-radius: 4px; font-size: 18px; }
a { color: #0b6bcb; }
"""


def pagina(titulo: str, cuerpo: str) -> bytes:
    return (
        "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
        f"<title>{html.escape(titulo)}</title><style>{ESTILO}</style></head>"
        f"<body><main>{cuerpo}</main></body></html>"
    ).encode("utf-8")


FORMULARIO = """
<h1>Requisicion de reactivos</h1>
<p class="sub">Laboratorio ISO 17025 &middot; Paso 6 del VSM &middot; captura local en 127.0.0.1</p>
<form method="post" action="/requisicion">
  <label for="solicitante">Solicitante</label>
  <input id="solicitante" name="solicitante" required maxlength="120"
         placeholder="Nombre y apellido">

  <label for="area">Area</label>
  <input id="area" name="area" required maxlength="120"
         placeholder="Laboratorio de Microbiologia">

  <label for="detalle">Detalle de la requisicion</label>
  <textarea id="detalle" name="detalle" required maxlength="2000"
    placeholder="Describe reactivos, cantidades, unidades y fechas tal como lo escribirias en un correo"></textarea>

  <button type="submit">Enviar requisicion</button>
</form>
"""


class Manejador(BaseHTTPRequestHandler):
    server_version = "RequisicionesLocal/0.1"

    def _responder(self, codigo: int, cuerpo: bytes, tipo: str = "text/html; charset=utf-8") -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self) -> None:  # noqa: N802 - API de BaseHTTPRequestHandler
        if self.path in ("/", "/index.html"):
            self._responder(200, pagina("Requisicion", FORMULARIO))
            return
        if self.path == "/estado":
            pendientes = sorted(p.name for p in INBOX.glob("REQ-*.json"))
            cuerpo = json.dumps(
                {"escucha": f"{HOST}:{PUERTO}", "pendientes": pendientes},
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            self._responder(200, cuerpo, "application/json; charset=utf-8")
            return
        self._responder(404, pagina("No encontrado", "<h1>404</h1>"))

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/requisicion":
            self._responder(404, pagina("No encontrado", "<h1>404</h1>"))
            return

        largo = int(self.headers.get("Content-Length") or 0)
        if largo <= 0 or largo > 64_000:
            self._responder(400, pagina("Solicitud invalida", "<h1>Envio vacio o demasiado grande</h1>"))
            return

        crudo = self.rfile.read(largo).decode("utf-8", errors="replace")
        campos = parse_qs(crudo)
        solicitante = (campos.get("solicitante") or [""])[0].strip()
        area = (campos.get("area") or [""])[0].strip()
        detalle = (campos.get("detalle") or [""])[0].strip()

        if not solicitante or not area or not detalle:
            self._responder(
                400,
                pagina("Faltan datos", "<h1>Faltan campos</h1><p><a href='/'>Volver</a></p>"),
            )
            return

        registro = {
            "folio": siguiente_folio(),
            "recibido": ahora_iso(),
            "solicitante": solicitante[:120],
            "area": area[:120],
            "detalle": detalle[:MAX_DETALLE],
        }

        destino = INBOX / f"{registro['folio']}.json"
        destino.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")

        registrar_evento(
            POLICY,
            "formulario_recibido",
            destino=str(destino.relative_to(RAIZ)).replace("\\", "/"),
            permitido=True,
            detalle={"solicitante": registro["solicitante"], "area": registro["area"]},
        )

        cuerpo = f"""
        <h1>Requisicion registrada</h1>
        <p class="sub">El archivo quedo en el equipo. Procesalo con el agente local.</p>
        <div class="dato">Folio: <strong>{html.escape(registro['folio'])}</strong><br>
        Archivo: <code>inbox/{html.escape(registro['folio'])}.json</code><br>
        Recibido: {html.escape(registro['recibido'])}</div>
        <p>Siguiente paso en la terminal:</p>
        <div class="dato"><code>python -m agente.main --file inbox/{html.escape(registro['folio'])}.json</code></div>
        <p><a href="/">Capturar otra requisicion</a></p>
        """
        self._responder(200, pagina("Requisicion registrada", cuerpo))

    def log_message(self, formato: str, *args) -> None:
        sys.stderr.write(f"[form] {self.address_string()} {formato % args}\n")


def main() -> int:
    if HOST != "127.0.0.1":
        print("La politica exige 127.0.0.1; el formulario no arranca.")
        return 3

    servidor = ThreadingHTTPServer((HOST, PUERTO), Manejador)
    print("=" * 60)
    print("FORMULARIO LOCAL DE REQUISICIONES")
    print(f"Escuchando en http://{HOST}:{PUERTO}  (solo loopback)")
    print(f"Inbox: {INBOX}")
    print("Ctrl+C para detener.")
    print("=" * 60)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
