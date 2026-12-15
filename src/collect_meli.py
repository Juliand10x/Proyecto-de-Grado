"""
Módulo de captura diaria oficial de Mercado Libre Colombia (Fase 2 - Arquitectura Híbrida).
Recolecta únicamente las fuentes viables verificadas en Fase 1:
1. Tendencias diarias (/trends/MCO y /trends/MCO/{category_id}) -> meli_trends
2. Snapshots diarios de volumen de categorías (/categories/{id}) -> meli_category_snapshots
3. Cotizaciones oficiales de comisiones (/sites/MCO/listing_prices) -> listing_fee_quotes
4. Publicaciones propias de ELRAYOTECH (/users/me, /items/{id}) -> ml_listings + ml_listing_snapshots

Cumple Regla 6 (datos crudos intactos en data/raw/ con timestamp UTC) y nunca sobrescribe historial.
"""

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml

from src.database import get_db_connection, init_db
from src.meli_client import MeliClient

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config.yaml"
ENV_PATH = ROOT_DIR / ".env"
RAW_DIR = ROOT_DIR / "data" / "raw"

logger = logging.getLogger("collect_meli")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def load_meli_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """Carga parámetros de captura de Mercado Libre desde config.yaml."""
    path = config_path or CONFIG_PATH
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return cfg.get("mercadolibre", {})


def save_raw_json(prefix: str, payload: Any, raw_dir: Optional[Path] = None) -> Path:
    """Guarda payload crudo intacto en data/raw/ con timestamp ISO UTC."""
    target_dir = raw_dir or RAW_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath = target_dir / f"{prefix}_{ts}.json"
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return filepath


def collect_trends(
    client: MeliClient,
    categories: List[str],
    db_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
    site_id: str = "MCO",
) -> Dict[str, int]:
    """Captura tendencias de búsqueda diarias y las inserta sin sobrescribir en meli_trends."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    now_dt = datetime.now(timezone.utc)
    captured_date = now_dt.strftime("%Y-%m-%d")
    captured_at = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    fetched = 0
    inserted = 0
    try:
        for cat in categories:
            cat_clean = (cat or "").strip()
            endpoint = f"/trends/{site_id}" if not cat_clean else f"/trends/{site_id}/{cat_clean}"
            resp = client.request("GET", endpoint)
            resp.raise_for_status()
            data = resp.json()

            tag = "general" if not cat_clean else cat_clean
            save_raw_json(f"meli_trends_{site_id}_{tag}", data, raw_dir=raw_dir)

            if isinstance(data, list):
                fetched += len(data)
                for idx, entry in enumerate(data, start=1):
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO meli_trends (
                            site_id, category_id, rank, keyword, url, captured_date, captured_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            site_id,
                            cat_clean,
                            idx,
                            entry.get("keyword", ""),
                            entry.get("url", ""),
                            captured_date,
                            captured_at,
                        ),
                    )
                    inserted += cur.rowcount
            time.sleep(0.2)
        conn.commit()
    finally:
        conn.close()

    logger.info(f"Tendencias Meli: {fetched} leídas, {inserted} nuevas guardadas ({captured_date} UTC).")
    return {"fetched": fetched, "inserted": inserted}


def collect_category_snapshots(
    client: MeliClient,
    category_ids: List[str],
    db_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
) -> Dict[str, int]:
    """Captura volumen total de publicaciones por categoría en meli_category_snapshots."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    now_dt = datetime.now(timezone.utc)
    captured_date = now_dt.strftime("%Y-%m-%d")
    captured_at = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    inserted = 0
    try:
        for cat_id in category_ids:
            data = client.get_category(cat_id)
            save_raw_json(f"meli_cat_{cat_id}", data, raw_dir=raw_dir)

            cur = conn.execute(
                """
                INSERT OR IGNORE INTO meli_category_snapshots (
                    category_id, category_name, total_items, captured_date, captured_at
                ) VALUES (?, ?, ?, ?, ?);
                """,
                (
                    data.get("id", cat_id),
                    data.get("name", ""),
                    int(data.get("total_items_in_this_category", 0) or 0),
                    captured_date,
                    captured_at,
                ),
            )
            inserted += cur.rowcount
            time.sleep(0.2)
        conn.commit()
    finally:
        conn.close()

    logger.info(f"Categorías Meli: {len(category_ids)} consultadas, {inserted} snapshots nuevos.")
    return {"checked": len(category_ids), "inserted": inserted}


def collect_fee_quotes(
    client: MeliClient,
    category_ids: List[str],
    reference_prices_cop: List[float],
    db_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
    site_id: str = "MCO",
) -> Dict[str, int]:
    """Consulta tarifas dinámicas oficiales (/sites/MCO/listing_prices) para escenarios clave."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    now_dt = datetime.now(timezone.utc)
    captured_date = now_dt.strftime("%Y-%m-%d")
    captured_at = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    inserted = 0
    try:
        for cat_id in category_ids:
            for price in reference_prices_cop:
                # Evitar duplicar cotización exacta del mismo día
                exists = conn.execute(
                    """
                    SELECT 1 FROM listing_fee_quotes
                    WHERE category_id = ? AND price_cop = ? AND captured_date = ?
                    LIMIT 1
                    """,
                    (cat_id, float(price), captured_date),
                ).fetchone()
                if exists:
                    continue

                resp = client.request(
                    "GET",
                    f"/sites/{site_id}/listing_prices",
                    params={"price": price, "category_id": cat_id},
                )
                resp.raise_for_status()
                quotes = resp.json()
                save_raw_json(f"meli_fees_{cat_id}_{int(price)}", quotes, raw_dir=raw_dir)

                for q in quotes:
                    ltype = q.get("listing_type_id")
                    if ltype not in ("gold_special", "gold_pro"):
                        continue
                    details = q.get("sale_fee_details") or {}
                    conn.execute(
                        """
                        INSERT INTO listing_fee_quotes (
                            category_id, price_cop, listing_type_id, listing_type_name,
                            percentage_fee, fixed_fee_cop, sale_fee_amount_cop,
                            captured_date, captured_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            cat_id,
                            float(price),
                            ltype,
                            q.get("listing_type_name", ""),
                            float(details.get("percentage_fee", 0.0) or 0.0),
                            float(details.get("fixed_fee", 0.0) or 0.0),
                            float(q.get("sale_fee_amount", 0.0) or 0.0),
                            captured_date,
                            captured_at,
                        ),
                    )
                    inserted += 1
                time.sleep(0.2)
        conn.commit()
    finally:
        conn.close()

    logger.info(f"Tarifas Meli: {inserted} cotizaciones nuevas guardadas ({captured_date} UTC).")
    return {"inserted": inserted}


def collect_own_listings(
    client: MeliClient,
    db_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
) -> Dict[str, int]:
    """Sincroniza publicaciones propias del vendedor autenticado y guarda snapshots diarios."""
    init_db(db_path)
    me_resp = client.request("GET", "/users/me")
    me_resp.raise_for_status()
    me = me_resp.json()
    user_id = me["id"]
    nickname = me.get("nickname", "")
    power_status = (me.get("seller_reputation") or {}).get("power_seller_status")

    items_resp = client.request("GET", f"/users/{user_id}/items/search")
    items_resp.raise_for_status()
    item_ids = items_resp.json().get("results", [])

    now_dt = datetime.now(timezone.utc)
    captured_date = now_dt.strftime("%Y-%m-%d")
    captured_at = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = get_db_connection(db_path)
    snapshots_inserted = 0
    try:
        for item_id in item_ids:
            item = client.get_item(item_id)
            save_raw_json(f"meli_own_item_{item_id}", item, raw_dir=raw_dir)
            shipping = item.get("shipping") or {}
            free_ship = 1 if shipping.get("free_shipping") else 0

            conn.execute(
                """
                INSERT INTO ml_listings (
                    id, title, category_id, price, original_price, currency_id,
                    seller_id, seller_nickname, seller_power_status, logistic_type,
                    free_shipping, sold_quantity, available_quantity, condition,
                    permalink, thumbnail, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    price = excluded.price,
                    original_price = excluded.original_price,
                    logistic_type = excluded.logistic_type,
                    free_shipping = excluded.free_shipping,
                    sold_quantity = excluded.sold_quantity,
                    available_quantity = excluded.available_quantity,
                    captured_at = excluded.captured_at;
                """,
                (
                    item["id"],
                    item.get("title", ""),
                    item.get("category_id"),
                    float(item.get("price", 0.0) or 0.0),
                    item.get("original_price"),
                    item.get("currency_id", "COP"),
                    str(user_id),
                    nickname,
                    power_status,
                    shipping.get("logistic_type"),
                    free_ship,
                    item.get("sold_quantity"),
                    item.get("available_quantity"),
                    item.get("condition"),
                    item.get("permalink"),
                    item.get("thumbnail"),
                    captured_at,
                ),
            )

            cur = conn.execute(
                """
                INSERT OR IGNORE INTO ml_listing_snapshots (
                    ml_item_id, price, original_price, available_quantity,
                    sold_quantity, logistic_type, free_shipping, status,
                    captured_date, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    item["id"],
                    float(item.get("price", 0.0) or 0.0),
                    item.get("original_price"),
                    item.get("available_quantity"),
                    item.get("sold_quantity"),
                    shipping.get("logistic_type"),
                    free_ship,
                    item.get("status"),
                    captured_date,
                    captured_at,
                ),
            )
            snapshots_inserted += cur.rowcount
            time.sleep(0.2)
        conn.commit()
    finally:
        conn.close()

    logger.info(
        f"Publicaciones propias: {len(item_ids)} sincronizadas, "
        f"{snapshots_inserted} snapshots diarios nuevos."
    )
    return {"items": len(item_ids), "snapshots_inserted": snapshots_inserted}


def run_meli_collection(
    client: Optional[MeliClient] = None,
    db_path: Optional[Path] = None,
    config_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Ejecuta toda la recolección diaria viable de Mercado Libre Colombia."""
    cfg = load_meli_config(config_path)
    meli = client or MeliClient(env_path=ENV_PATH)

    trends_cats = cfg.get("trends_categories", ["", "MCO1648"])
    tracked_cats = cfg.get("tracked_categories", ["MCO1694", "MCO430796", "MCO1648"])
    fee_cats = cfg.get("fee_quote_categories", tracked_cats)
    fee_prices = cfg.get("fee_quote_reference_prices_cop", [150000, 250000])

    summary: Dict[str, Any] = {}
    summary["trends"] = collect_trends(meli, trends_cats, db_path=db_path, raw_dir=raw_dir)
    summary["categories"] = collect_category_snapshots(meli, tracked_cats, db_path=db_path, raw_dir=raw_dir)
    summary["fee_quotes"] = collect_fee_quotes(meli, fee_cats, fee_prices, db_path=db_path, raw_dir=raw_dir)
    summary["own_listings"] = collect_own_listings(meli, db_path=db_path, raw_dir=raw_dir)
    return summary


if __name__ == "__main__":
    result = run_meli_collection()
    print("Resumen captura Mercado Libre:", result)
