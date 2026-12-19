"""Formulario local de requisiciones.

Escucha SOLO en 127.0.0.1 (lo impone policy.json -> locked.bind_host) y escribe
cada envio como un archivo JSON en inbox/. No usa la red para nada mas.

Uso:
    python form/app.py
    -> http://127.0.0.1:8080 (abre el navegador ~2 s despues de iniciar)

    python form/app.py --sin-navegador
    -> inicia el servidor sin abrir el navegador (util para pruebas)
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import threading
import webbrowser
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
input, select, textarea {
  width: 100%; padding: 12px 14px; font-size: 19px; font-family: inherit;
  border: 1px solid #c3ccd6; border-radius: 6px; background: #fff;
}
select { cursor: pointer; }
textarea { min-height: 170px; resize: vertical; }
button[type="submit"] {
  margin-top: 26px; padding: 14px 28px; font-size: 20px; font-weight: 600;
  color: #fff; background: #0b6bcb; border: 0; border-radius: 6px; cursor: pointer;
}
button[type="submit"]:hover { background: #095ab0; }
.rapida { display: flex; flex-wrap: wrap; align-items: center; gap: 10px;
          background: #eef4fb; border: 1px solid #c9d9ec; border-radius: 8px;
          padding: 12px 14px; margin: 0 0 6px; }
.rapida .titulo { width: 100%; font-size: 14px; font-weight: 600; color: #56636f; }
.rapida button { margin: 0; padding: 9px 14px; font-size: 15px; font-weight: 600;
                 color: #0b4f96; background: #fff; border: 1px solid #7ea9d8;
                 border-radius: 999px; cursor: pointer; }
.rapida button:hover { background: #dceafb; }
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


SOLICITANTES = [
    "Lucía Ortega (dato sintético)",
    "Diego Salas (dato sintético)",
    "Elena Vargas (dato sintético)",
]
AREAS = [
    "Laboratorio de Microbiología",
    "Laboratorio de Química Analítica",
    "Almacén de Reactivos",
]
# Plantillas de captura rapida: datos sinteticos, claramente etiquetados en la pagina.
PLANTILLAS = {
    "microbiologia": {
        "titulo": "Reactivos de microbiologia",
        "solicitante": SOLICITANTES[0],
        "area": AREAS[0],
        "detalle": (
            "Requiero 2 frascos de agar Mueller-Hinton de 500 g, 4 cajas de puntas de "
            "pipeta estériles 100-1000 µL y 1 estándar de referencia de tetraciclina "
            "250 mg. Fecha de solicitud: 2026-12-10. Se requieren para el 2026-12-20 "
            "porque inicia la validación del método."
        ),
    },
    "sin_red": {
        "titulo": "Segunda requisicion (prueba sin red)",
        "solicitante": SOLICITANTES[1],
        "area": AREAS[0],
        "detalle": (
            "Requiero 1 caja de guantes de nitrilo talla M, 2 frascos de alcohol "
            "isopropílico de 500 mL y 1 caja de puntas de pipeta estériles de 200 µL. "
            "Fecha de solicitud: 2026-12-11. Se requieren para el 2026-12-18 porque "
            "inicia la validación del método."
        ),
    },
}


def _opciones_select(valores: list[str]) -> str:
    return "".join(
        f'<option value="{html.escape(v, quote=True)}">{html.escape(v)}</option>'
        for v in valores
    )


def _formulario() -> str:
    opciones_solicitante = _opciones_select(SOLICITANTES)
    opciones_area = _opciones_select(AREAS)
    opciones_plantilla = "".join(
        f'<option value="{clave}">{html.escape(datos["titulo"])}</option>'
        for clave, datos in PLANTILLAS.items()
    )
    plantillas_js = json.dumps(
        {clave: {"solicitante": d["solicitante"], "area": d["area"], "detalle": d["detalle"]}
         for clave, d in PLANTILLAS.items()},
        ensure_ascii=False,
    )
    plantilla = """
<h1>Requisicion de reactivos</h1>
<p class="sub">Laboratorio ISO 17025 &middot; Paso 6 del VSM &middot; captura local en 127.0.0.1</p>
<div class="rapida" role="group" aria-label="Carga rapida con datos sinteticos">
  <span class="titulo">CARGA RAPIDA &middot; OPCIONES CON DATOS SINTETICOS</span>
  <button type="button" data-escenario="microbiologia">Escenario 1 &middot; Microbiologia</button>
  <button type="button" data-escenario="sin_red">Escenario 2 &middot; Prueba sin red</button>
</div>
<form method="post" action="/requisicion">
  <label for="solicitante">Solicitante</label>
  <select id="solicitante" name="solicitante" required>
    <option value="" disabled selected>Elige una opcion</option>
    __OPCIONES_SOLICITANTE__
  </select>

  <label for="area">Area</label>
  <select id="area" name="area" required>
    <option value="" disabled selected>Elige una opcion</option>
    __OPCIONES_AREA__
  </select>

  <label for="plantilla">Plantilla de detalle (datos sinteticos)</label>
  <select id="plantilla">
    <option value="">Elige una plantilla o escribe abajo</option>
    __OPCIONES_PLANTILLA__
    <option value="personalizada">Personalizada (vacia el detalle)</option>
  </select>

  <label for="detalle">Detalle de la requisicion</label>
  <textarea id="detalle" name="detalle" required maxlength="2000"
    placeholder="Describe reactivos, cantidades, unidades y fechas tal como lo escribirias en un correo"></textarea>

  <button type="submit">Enviar requisicion</button>
</form>
<script>
(function () {
  var PLANTILLAS = __PLANTILLAS_JS__;
  var selSol = document.getElementById('solicitante');
  var selArea = document.getElementById('area');
  var selPlantilla = document.getElementById('plantilla');
  var detalle = document.getElementById('detalle');

  function cargarPlantilla(clave) {
    var p = PLANTILLAS[clave];
    if (!p) { detalle.value = ''; return; }
    selSol.value = p.solicitante;
    selArea.value = p.area;
    selPlantilla.value = clave;
    detalle.value = p.detalle;
  }

  document.querySelectorAll('[data-escenario]').forEach(function (boton) {
    boton.addEventListener('click', function () {
      cargarPlantilla(boton.getAttribute('data-escenario'));
    });
  });

  selPlantilla.addEventListener('change', function () {
    if (selPlantilla.value === 'personalizada') {
      detalle.value = '';
      selPlantilla.value = 'personalizada';
      detalle.focus();
    } else if (selPlantilla.value) {
      cargarPlantilla(selPlantilla.value);
    }
  });

  detalle.addEventListener('input', function () {
    var actual = PLANTILLAS[selPlantilla.value];
    if (actual && actual.detalle !== detalle.value) {
      selPlantilla.value = 'personalizada';
    }
  });
})();
</script>
"""
    return (
        plantilla.replace("__OPCIONES_SOLICITANTE__", opciones_solicitante)
        .replace("__OPCIONES_AREA__", opciones_area)
        .replace("__OPCIONES_PLANTILLA__", opciones_plantilla)
        .replace("__PLANTILLAS_JS__", plantillas_js)
    )


FORMULARIO = _formulario()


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


def abrir_navegador(url: str, espera: float = 2.0) -> None:
    """Abre la URL en el navegador predeterminado despues de `espera` segundos.

    Se ejecuta en un hilo daemon para no bloquear el servidor. Si el servidor
    no llega a arrancar (por ejemplo, puerto ocupado), el temporizador ni
    siquiera se crea.
    """
    def _abrir() -> None:
        try:
            if webbrowser.open(url, new=2):
                return
        except Exception:
            pass
        try:
            subprocess.Popen(["cmd", "/c", "start", "", url], close_fds=True)
        except Exception:
            pass

    temporizador = threading.Timer(espera, _abrir)
    temporizador.daemon = True
    temporizador.start()


def main() -> int:
    if HOST != "127.0.0.1":
        print("La politica exige 127.0.0.1; el formulario no arranca.")
        return 3

    servidor = ThreadingHTTPServer((HOST, PUERTO), Manejador)
    url = f"http://{HOST}:{PUERTO}"
    print("=" * 60)
    print("FORMULARIO LOCAL DE REQUISICIONES")
    print(f"Escuchando en {url}  (solo loopback)")
    print(f"Inbox: {INBOX}")
    print("Ctrl+C para detener.")
    print("=" * 60)
    if "--sin-navegador" not in sys.argv[1:]:
        print(f"Abriendo el navegador en {url} (2 s despues de iniciar)...")
        abrir_navegador(url, 2.0)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
