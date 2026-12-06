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


def inspect_search_fields(search_body: Dict[str, Any]) -> Dict[str, Any]:
    """Resume la presencia real de campos clave de negocio en la respuesta de búsqueda."""
    results = search_body.get("results", [])
    if not results:
        return {"count": 0}

    sample = results[0]
    seller = sample.get("seller", {}) or {}
    shipping = sample.get("shipping", {}) or {}

    return {
        "count": len(results),
        "total_paging": search_body.get("paging", {}).get("total"),
        "has_sold_quantity": "sold_quantity" in sample,
        "sold_quantity_sample": sample.get("sold_quantity"),
        "has_available_quantity": "available_quantity" in sample,
        "has_original_price": "original_price" in sample,
        "logistic_type_sample": shipping.get("logistic_type"),
        "free_shipping_sample": shipping.get("free_shipping"),
        "seller_id_sample": seller.get("id"),
        "seller_has_reputation": "seller_reputation" in seller,
    }


def run_full_probe() -> Dict[str, Any]:
    """Ejecuta la batería de pruebas sobre los endpoints clave de Mercado Libre Colombia."""
    client = MeliClient(
        access_token=os.getenv("MELI_ACCESS_TOKEN", ""),
        refresh_token=os.getenv("MELI_REFRESH_TOKEN", ""),
    )
    results: Dict[str, Any] = {}

    if client.access_token:
        results["users_me"] = probe_endpoint(client, "users_me", "/users/me")

    results["search_ram_category"] = probe_endpoint(
        client,
        "search_ram_cat",
        "/sites/MCO/search",
        params={"category": "MCO1694", "limit": 5},
    )

    results["search_keyword"] = probe_endpoint(
        client,
        "search_ram_kw",
        "/sites/MCO/search",
        params={"q": "memoria ram ddr4 16gb", "limit": 5},
    )

    results["site_categories"] = probe_endpoint(client, "site_categories", "/sites/MCO/categories")
    results["category_detail"] = probe_endpoint(client, "category_computacion", "/categories/MCO1648")
    results["trends_mco"] = probe_endpoint(client, "trends_mco", "/trends/MCO")
    results["trends_computacion"] = probe_endpoint(client, "trends_computacion", "/trends/MCO/MCO1648")

    # Si alguna búsqueda devolvió ítems, inspeccionar /items/{id} y /users/{seller_id}
    first_item = None
    for key in ("search_ram_category", "search_keyword"):
        body = results[key].get("body", {})
        if isinstance(body, dict) and body.get("results"):
            first_item = body["results"][0]
            break

    if first_item and first_item.get("id"):
        item_id = first_item["id"]
        results["item_detail"] = probe_endpoint(client, f"item_{item_id}", f"/items/{item_id}")

        seller_id = (first_item.get("seller") or {}).get("id")
        if seller_id:
            results["seller_detail"] = probe_endpoint(client, f"seller_{seller_id}", f"/users/{seller_id}")
    else:
        results["item_detail"] = {"status_code": None, "ok": False, "note": "Sin ítem de búsqueda disponible."}

    return results


if __name__ == "__main__":
    probe_summary = run_full_probe()
    print("\n" + "=" * 60)
    print("RESUMEN DE AUDITORÍA DE LA API DE MERCADO LIBRE (MCO):")
    for key, res in probe_summary.items():
        status = res.get("status_code", "N/A")
        mark = "✅ HTTP 200 OK" if res.get("ok") else f"❌ HTTP {status}"
        print(f"- {key}: {mark}")

    for search_key in ("search_ram_category", "search_keyword"):
        if probe_summary.get(search_key, {}).get("ok"):
            summary = inspect_search_fields(probe_summary[search_key]["body"])
            print(f"\nCampos detectados en {search_key}: {summary}")
    print("=" * 60)
