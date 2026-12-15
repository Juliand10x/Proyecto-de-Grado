"""
Pruebas unitarias para el puente local de captura 1-clic (src/capture_bridge.py).
"""

import json
import threading
from pathlib import Path
from urllib.parse import quote
import requests
import pytest

from src.capture_bridge import (
    build_bookmarklet_js,
    make_handler,
    normalize_browser_payload,
    persist_browser_capture,
)
from src.database import init_db
from src.reference_prices import get_latest_reference_prices
from http.server import ThreadingHTTPServer


@pytest.fixture
def temp_env(tmp_path: Path):
    db_path = tmp_path / "bridge_test.db"
    csv_path = tmp_path / "bridge_refs.csv"
    init_db(db_path)
    return db_path, csv_path


def test_normalize_and_persist_capture(temp_env):
    """Normaliza payload de Chrome y lo guarda en SQLite y CSV."""
    db_path, csv_path = temp_env
    res = persist_browser_capture(
        {
            "title": "Memoria RAM Kingston Fury Beast 16GB DDR4 3200MHz",
            "observed_price_cop": "219.900",
            "min_competitor_price_cop": 199900,
            "is_full": True,
            "sold_badge_min": 50,
            "is_best_seller": True,
            "competitor_uses_ads": False,
            "ml_url": "https://articulo.mercadolibre.com.co/MCO-12345",
        },
        db_path=db_path,
        csv_path=csv_path,
    )
    assert res["inserted"] is True
    assert res["record"]["observed_price_cop"] == 219900.0
    assert csv_path.exists()

    latest = get_latest_reference_prices(db_path=db_path)
    assert len(latest) == 1
    assert latest[0]["is_full"] == 1
    assert latest[0]["sold_badge_min"] == 50
    assert latest[0]["is_best_seller"] == 1
    assert latest[0]["competitor_uses_ads"] == 0


def test_normalize_rejects_missing_price():
    """Falla claramente si el payload no trae título o precio válido."""
    with pytest.raises(ValueError, match="precio"):
        normalize_browser_payload({"title": "RAM Test", "observed_price_cop": ""})


def test_http_bridge_get_and_post(temp_env):
    """Prueba los endpoints HTTP / y /capture (GET y POST) en un puerto temporal."""
    db_path, csv_path = temp_env
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(db_path=db_path, csv_path=csv_path))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        r_home = requests.get(f"http://127.0.0.1:{port}/", timeout=5)
        assert r_home.status_code == 200
        assert "Guardar en RayoTech" in r_home.text

        payload = quote(json.dumps({
            "title": "Crucial 16GB DDR4 2666MHz SODIMM",
            "observed_price_cop": 185000,
            "min_competitor_price_cop": 179000,
            "is_full": False,
            "ml_url": "https://listado.mercadolibre.com.co/ct16g4s266m",
        }))
        r_get = requests.get(f"http://127.0.0.1:{port}/capture?payload={payload}", timeout=5)
        assert r_get.status_code == 200
        assert "185,000 COP" in r_get.text

        r_post = requests.post(
            f"http://127.0.0.1:{port}/capture",
            json={"title": "Kingston DDR5 16GB", "observed_price_cop": 295000, "is_full": True},
            timeout=5,
        )
        assert r_post.status_code == 200
        assert r_post.json()["inserted"] is True
        assert len(get_latest_reference_prices(db_path=db_path)) == 2
    finally:
        server.shutdown()
        server.server_close()


def test_bookmarklet_contains_capture_url():
    """El bookmarklet generado apunta a 127.0.0.1 con el puerto configurado."""
    js = build_bookmarklet_js(port=8765)
    assert js.startswith("javascript:")
    assert "http://127.0.0.1:8765/capture?payload=" in js
