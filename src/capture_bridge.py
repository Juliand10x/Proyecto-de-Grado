"""
Puente local de captura en 1 clic desde Chrome (Propuesta 1 - Respaldo Human-in-the-Loop).
Levanta un servidor HTTP ligero en 127.0.0.1:8765 con:
- GET / : Página de instalación donde arrastrar el Bookmarklet '⚡ Guardar en RayoTech' a Chrome.
- GET /capture?payload=... o POST /capture : Valida y guarda la observación en
  data/reference_prices.csv y data/meli.db (tabla reference_prices) sin sobrescribir historial.
"""

import json
import logging
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

from src.reference_prices import DEFAULT_CSV_PATH, add_reference_price, append_record_to_csv

logger = logging.getLogger("capture_bridge")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def _slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].strip("-")


def normalize_browser_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Normaliza un JSON capturado desde el Bookmarklet de Chrome al esquema reference_prices."""
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("No se pudo detectar el título del producto en la página.")

    price_raw = payload.get("observed_price_cop")
    if price_raw is None or str(price_raw).strip() == "":
        raise ValueError("No se pudo detectar un precio válido en la página.")
    observed_price = float(str(price_raw).replace(".", "").replace(",", "").replace("$", "").strip())

    min_raw = payload.get("min_competitor_price_cop")
    if min_raw is not None and str(min_raw).strip() != "":
        min_price = float(str(min_raw).replace(".", "").replace(",", "").replace("$", "").strip())
    else:
        min_price = observed_price

    product_key = str(payload.get("product_key") or "").strip() or _slugify(title)
    category_id = str(payload.get("category_id") or "MCO1694").strip().upper()
    observed_date = str(payload.get("observed_date") or datetime.now().strftime("%Y-%m-%d")).strip()

    return {
        "product_key": product_key,
        "title": title,
        "category_id": category_id,
        "part_number": str(payload.get("part_number") or "").strip(),
        "ml_url": str(payload.get("ml_url") or payload.get("url") or "").strip(),
        "observed_price_cop": observed_price,
        "min_competitor_price_cop": min_price,
        "is_full": bool(payload.get("is_full", False)),
        "condition": "new",
        "sold_badge_min": payload.get("sold_badge_min"),
        "is_best_seller": bool(payload.get("is_best_seller", False)),
        "competitor_uses_ads": bool(payload.get("competitor_uses_ads", False)),
        "curated_by": "julian",
        "source_note": str(payload.get("source_note") or "Captura 1-clic Chrome").strip(),
        "observed_date": observed_date,
    }


def persist_browser_capture(
    payload: Dict[str, Any],
    db_path: Optional[Path] = None,
    csv_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Valida y persiste la captura en SQLite y CSV."""
    record = normalize_browser_payload(payload)
    inserted = add_reference_price(record, db_path=db_path)
    if inserted:
        append_record_to_csv(record, csv_path=csv_path or DEFAULT_CSV_PATH)
    return {"inserted": inserted, "record": record}


def build_bookmarklet_js(port: int = DEFAULT_PORT) -> str:
    """Genera el JavaScript minificado del Bookmarklet para Mercado Libre Colombia."""
    js = (
        "javascript:(()=>{try{"
        "const t=(document.querySelector('h1.ui-pdp-title')?.innerText"
        "||document.querySelector('.ui-search-breadcrumb__title')?.innerText"
        "||document.title.split('|')[0]).trim();"
        "const prices=[...document.querySelectorAll('.andes-money-amount__fraction')]"
        ".map(e=>parseInt(e.innerText.replace(/\\D/g,''),10)).filter(n=>n>1000);"
        "const p=prices[0]||0;"
        "const m=prices.length?Math.min(...prices.slice(0,10)):p;"
        "const full=/full/i.test(document.body.innerText.slice(0,5000));"
        "const txt=document.body.innerText.slice(0,6000);"
        "const sm=txt.match(/\\+?(\\d+)\\s*(mil\\s*)?vendid/i);"
        "const soldMin=sm?(parseInt(sm[1],10)*(sm[2]?1000:1)):null;"
        "const best=/m[aá]s vendido/i.test(txt);"
        "const ads=/promocionado/i.test(txt);"
        "const payload=encodeURIComponent(JSON.stringify({"
        "title:t,observed_price_cop:p,min_competitor_price_cop:m,"
        "is_full:full,sold_badge_min:soldMin,is_best_seller:best,competitor_uses_ads:ads,"
        "ml_url:location.href,source_note:'Bookmarklet Chrome'"
        "}));"
        f"window.open('http://127.0.0.1:{port}/capture?payload='+payload,'rayotech_cap','width=460,height=340');"
        "}catch(e){alert('Error capturando datos: '+e.message);}})();"
    )
    return js


def make_handler(db_path: Optional[Path] = None, csv_path: Optional[Path] = None, port: int = DEFAULT_PORT):
    """Fábrica de handler HTTP con rutas configurables para pruebas y uso real."""

    class CaptureHandler(BaseHTTPRequestHandler):
        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._send_cors_headers()
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                bookmarklet = build_bookmarklet_js(port=port)
                html = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>RayoTech 1-Clic Bridge</title>
<style>body{{font-family:sans-serif;max-width:680px;margin:40px auto;padding:0 16px;}}
.btn{{display:inline-block;padding:12px 18px;background:#ffe600;color:#111;font-weight:bold;
text-decoration:none;border-radius:8px;border:2px solid #111;}}code{{background:#f4f4f4;padding:2px 6px;}}</style>
</head><body>
<h2>⚡ Puente de Captura 1-Clic — RayoTech</h2>
<p>Arrastra este botón a tu barra de marcadores de Chrome:</p>
<p><a class="btn" href="{bookmarklet}">⚡ Guardar en RayoTech</a></p>
<p>Luego, cuando estés viendo un producto o listado en Mercado Libre Colombia, haz 1 clic en el marcador y se guardará automáticamente en <code>data/meli.db</code> y <code>data/reference_prices.csv</code>.</p>
</body></html>"""
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html.encode("utf-8"))
                return

            if parsed.path == "/capture":
                qs = parse_qs(parsed.query)
                raw_payload = qs.get("payload", [""])[0]
                try:
                    data = json.loads(unquote(raw_payload))
                    res = persist_browser_capture(data, db_path=db_path, csv_path=csv_path)
                    rec = res["record"]
                    status_msg = "Guardado nuevo registro ✅" if res["inserted"] else "Ya estaba registrado hoy ℹ️"
                    html = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>RayoTech Captura</title><style>body{{font-family:sans-serif;padding:20px;}}</style></head>
<body><h3>{status_msg}</h3>
<p><b>Producto:</b> {rec['title']}</p>
<p><b>Precio observado:</b> ${rec['observed_price_cop']:,.0f} COP</p>
<p><b>Precio mínimo vista:</b> ${rec['min_competitor_price_cop']:,.0f} COP</p>
<p><b>Full detectado:</b> {'Sí' if rec['is_full'] else 'No'}</p>
<button onclick="window.close()">Cerrar ventana</button></body></html>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self._send_cors_headers()
                    self.end_headers()
                    self.wfile.write(html.encode("utf-8"))
                except Exception as exc:
                    self.send_response(400)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(f"<h3>Error al guardar</h3><p>{exc}</p>".encode("utf-8"))
                return

            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if self.path != "/capture":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body)
                res = persist_browser_capture(data, db_path=db_path, csv_path=csv_path)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            except Exception as exc:
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(exc)}).encode("utf-8"))

        def log_message(self, format: str, *args: Any) -> None:
            logger.info(format, *args)

    return CaptureHandler


def run_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    """Inicia el servidor local de captura en 127.0.0.1."""
    server = ThreadingHTTPServer((host, port), make_handler(port=port))
    print(f"⚡ Puente 1-clic activo en: http://{host}:{port}/")
    print("   Abre esa URL en Chrome para arrastrar el marcador '⚡ Guardar en RayoTech'.")
    print("   Presiona Ctrl+C para detenerlo.")
    server.serve_forever()


if __name__ == "__main__":
    run_server()
