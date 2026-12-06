"""
Script de auditoría y exploración empírica de la API de Mercado Libre Colombia (MCO).
Prueba endpoint por endpoint (con o sin token según el .env local) para verificar
qué datos entrega realmente y guarda las respuestas crudas en data/raw/ con timestamp ISO.
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from dotenv import load_dotenv

from src.meli_client import MeliClient

load_dotenv()

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def save_raw_response(endpoint_name: str, data: Any) -> Path:
    """Guarda la respuesta cruda intacta en data/raw/ con timestamp ISO."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"meli_raw_{endpoint_name}_{timestamp}.json"
    filepath = RAW_DIR / filename
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logging.info(f"Dato crudo guardado en: {filepath.name}")
    return filepath


def probe_endpoint(
    client: MeliClient,
    name: str,
    endpoint: str,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Ejecuta una petición GET y analiza el status code, headers de cuota y payload."""
    logging.info(f"Probando endpoint [{name}]: {endpoint}")
    try:
        response = client.request("GET", endpoint, params=params)
        status_code = response.status_code
        try:
            body = response.json()
        except Exception:
            body = {"raw_text": response.text[:500]}

        rate_headers = {
            k: v for k, v in response.headers.items()
            if "ratelimit" in k.lower() or "retry" in k.lower()
        }

        saved_file = save_raw_response(name, {
            "probe_name": name,
            "endpoint": endpoint,
            "params": params,
            "authenticated": bool(client.access_token),
            "status_code": status_code,
            "rate_headers": rate_headers,
            "body": body,
        })

        return {
            "name": name,
            "endpoint": endpoint,
            "status_code": status_code,
            "ok": status_code == 200,
            "rate_headers": rate_headers,
            "file": saved_file.name,
            "body": body,
        }
    except Exception as e:
        logging.error(f"Error al probar {name}: {e}")
        return {
            "name": name,
            "endpoint": endpoint,
            "status_code": 0,
            "ok": False,
            "error": str(e),
        }


def run_full_probe() -> Dict[str, Any]:
    """Ejecuta la batería de pruebas sobre los endpoints clave de Mercado Libre Colombia."""
    client = MeliClient(
        access_token=os.getenv("MELI_ACCESS_TOKEN", ""),
        refresh_token=os.getenv("MELI_REFRESH_TOKEN", ""),
    )
    results: Dict[str, Any] = {}

    user_id = None
    if client.access_token:
        results["users_me"] = probe_endpoint(client, "users_me", "/users/me")
        if results["users_me"].get("ok"):
            user_id = results["users_me"]["body"].get("id")

    # Endpoints de búsqueda y catálogo
    results["search_ram_category"] = probe_endpoint(
        client, "search_ram_cat", "/sites/MCO/search", params={"category": "MCO1694", "limit": 5}
    )
    results["products_search_ram"] = probe_endpoint(
        client,
        "products_search_ram",
        "/products/search",
        params={"status": "active", "site_id": "MCO", "q": "memoria ram ddr4 16gb", "limit": 5},
    )
    results["highlights_ram"] = probe_endpoint(
        client, "highlights_ram", "/highlights/MCO/category/MCO1694"
    )

    # Categorías, atributos, tendencias y tarifas oficiales
    results["site_categories"] = probe_endpoint(client, "site_categories", "/sites/MCO/categories")
    results["category_detail"] = probe_endpoint(client, "category_computacion", "/categories/MCO1648")
    results["trends_mco"] = probe_endpoint(client, "trends_mco", "/trends/MCO")
    results["trends_computacion"] = probe_endpoint(client, "trends_computacion", "/trends/MCO/MCO1648")
    results["listing_prices_ram"] = probe_endpoint(
        client, "listing_prices_ram", "/sites/MCO/listing_prices", params={"price": 200000, "category_id": "MCO1694"}
    )

    # Inspección de producto de catálogo (si hubo resultados)
    prod_results = (results["products_search_ram"].get("body") or {}).get("results", [])
    if prod_results:
        prod_id = prod_results[0].get("id")
        if prod_id:
            results["product_detail"] = probe_endpoint(client, f"product_{prod_id}", f"/products/{prod_id}")
            results["product_items"] = probe_endpoint(client, f"product_items_{prod_id}", f"/products/{prod_id}/items")

    # Recursos propios del vendedor autenticado
    if user_id:
        results["own_items"] = probe_endpoint(client, "own_items", f"/users/{user_id}/items/search")
        results["own_orders"] = probe_endpoint(client, "own_orders", "/orders/search", params={"seller": user_id})

    return results


if __name__ == "__main__":
    probe_summary = run_full_probe()
    print("\n" + "=" * 65)
    print("RESUMEN DE AUDITORÍA DE LA API DE MERCADO LIBRE (MCO):")
    for key, res in probe_summary.items():
        status = res.get("status_code", "N/A")
        mark = "✅ HTTP 200 OK" if res.get("ok") else f"❌ HTTP {status}"
        print(f"- {key:22s}: {mark}")
    print("=" * 65)
