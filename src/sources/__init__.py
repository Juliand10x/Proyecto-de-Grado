"""
Paquete de conectores a proveedores internacionales (Fase 4).
Centraliza carga de reglas de proveedores desde config.yaml, validación estricta de
condición 'new', filtro de riesgo para Temu y persistencia en source_products.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
import yaml

from src.database import get_db_connection, init_db

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = ROOT_DIR / "config.yaml"


def load_sourcing_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """Carga reglas de abastecimiento y catálogo de proveedores desde config.yaml."""
    path = config_path or CONFIG_PATH
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return cfg.get("sourcing", {})


def validate_supplier_offer(
    offer: Dict[str, Any],
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Valida y normaliza una oferta de proveedor externo antes de guardarla en SQLite.
    Exige condición 'new', resuelve origin_country ('US'/'CN') y aplica bloqueos de riesgo.
    """
    cfg = load_sourcing_config(config_path)
    suppliers = cfg.get("suppliers", {})
    require_new = bool(cfg.get("require_new_condition", True))

    source = str(offer.get("source") or "").strip().lower()
    source_id = str(offer.get("source_id") or "").strip()
    title = str(offer.get("title") or "").strip()
    if not source or not source_id or not title:
        raise ValueError("source, source_id y title son obligatorios para registrar un proveedor.")

    condition = str(offer.get("condition") or "new").strip().lower()
    if require_new and condition != "new":
        raise ValueError(
            f"Solo se admiten productos nuevos (condition='new'); recibido '{condition}' en {source}:{source_id}."
        )

    price_usd = float(offer.get("current_price_usd") or 0.0)
    if price_usd <= 0:
        raise ValueError(f"current_price_usd debe ser > 0; recibido {price_usd} en {source}:{source_id}.")

    shipping_usd = float(offer.get("shipping_usd") or 0.0)
    if shipping_usd < 0:
        raise ValueError(f"shipping_usd no puede ser negativo; recibido {shipping_usd}.")

    category_hint = str(offer.get("category_hint") or "").strip().upper() or None
    supplier_meta = suppliers.get(source, {})
    blocked = {str(c).strip().upper() for c in supplier_meta.get("blocked_categories", [])}
    if category_hint and category_hint in blocked:
        raise ValueError(
            f"Proveedor '{source}' bloqueado para la categoría '{category_hint}' por política de calidad/riesgo."
        )

    origin = str(
        offer.get("origin_country") or supplier_meta.get("origin_country") or "US"
    ).strip().upper()

    specs = offer.get("specs_json")
    if isinstance(specs, dict):
        specs_json = json.dumps(specs, ensure_ascii=False)
    else:
        specs_json = str(specs).strip() if specs else None

    return {
        "source": source,
        "source_id": source_id,
        "title": title,
        "brand": str(offer.get("brand") or "").strip() or None,
        "model": str(offer.get("model") or "").strip() or None,
        "part_number": str(offer.get("part_number") or "").strip() or None,
        "origin_country": origin,
        "condition": condition,
        "category_hint": category_hint,
        "specs_json": specs_json,
        "current_price_usd": round(price_usd, 4),
        "shipping_usd": round(shipping_usd, 4),
        "url": str(offer.get("url") or "").strip() or None,
    }


def upsert_source_product(
    offer: Dict[str, Any],
    db_path: Optional[Path] = None,
    config_path: Optional[Path] = None,
) -> int:
    """Valida e inserta o actualiza una oferta en source_products, retornando su id."""
    clean = validate_supplier_offer(offer, config_path=config_path)
    init_db(db_path)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = get_db_connection(db_path)
    try:
        conn.execute(
            """
            INSERT INTO source_products (
                source, source_id, title, brand, model, part_number,
                origin_country, condition, category_hint, specs_json,
                current_price_usd, shipping_usd, url, last_checked_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source, source_id) DO UPDATE SET
                title = excluded.title,
                brand = COALESCE(excluded.brand, source_products.brand),
                model = COALESCE(excluded.model, source_products.model),
                part_number = COALESCE(excluded.part_number, source_products.part_number),
                origin_country = excluded.origin_country,
                condition = excluded.condition,
                category_hint = COALESCE(excluded.category_hint, source_products.category_hint),
                specs_json = COALESCE(excluded.specs_json, source_products.specs_json),
                current_price_usd = excluded.current_price_usd,
                shipping_usd = excluded.shipping_usd,
                url = COALESCE(excluded.url, source_products.url),
                last_checked_at = excluded.last_checked_at;
            """,
            (
                clean["source"],
                clean["source_id"],
                clean["title"],
                clean["brand"],
                clean["model"],
                clean["part_number"],
                clean["origin_country"],
                clean["condition"],
                clean["category_hint"],
                clean["specs_json"],
                clean["current_price_usd"],
                clean["shipping_usd"],
                clean["url"],
                now_utc,
            ),
        )
        row = conn.execute(
            "SELECT id FROM source_products WHERE source = ? AND source_id = ?;",
            (clean["source"], clean["source_id"]),
        ).fetchone()
        conn.commit()
        return int(row["id"])
    finally:
        conn.close()
