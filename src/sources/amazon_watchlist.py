"""
Gestión curada de la Watchlist multi-proveedor y equivalencias (Fase 4).
Soporta Amazon US, B&H Photo, Walmart, Newegg, Woot!, Monoprice, AliExpress Choice
y Temu (solo accesorios/no-críticos) junto con matches curados en product_matches.
"""

import argparse
import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.database import get_db_connection, init_db
from src.sources import upsert_source_product
from src.sources.ebay import EbayClient, fetch_and_store_ebay_offer

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_WATCHLIST_CSV = ROOT_DIR / "data" / "watchlist.csv"
DEFAULT_MATCHES_CSV = ROOT_DIR / "data" / "matches.csv"
RAW_DIR = ROOT_DIR / "data" / "raw"

logger = logging.getLogger("sources.amazon_watchlist")

WATCHLIST_COLUMNS = [
    "source",
    "source_id",
    "title",
    "brand",
    "model",
    "part_number",
    "origin_country",
    "condition",
    "category_hint",
    "current_price_usd",
    "shipping_usd",
    "weight_lb",
    "url",
]

MATCHES_COLUMNS = [
    "reference_product_key",
    "source",
    "source_id",
    "curation_status",
    "curated_by",
    "notes",
]


def import_watchlist_csv(
    csv_path: Optional[Path] = None,
    db_path: Optional[Path] = None,
    config_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Lee data/watchlist.csv, valida cada fila (condición 'new', guardrails Temu, país origen),
    guarda respaldo crudo en data/raw/ e inserta/actualiza en `source_products`.
    """
    path = csv_path or DEFAULT_WATCHLIST_CSV
    if not path.exists():
        raise FileNotFoundError(f"No se encontró watchlist CSV en: {path}")

    init_db(db_path)
    processed = 0
    upserted = 0
    rejected: List[Dict[str, str]] = []
    snapshot_rows: List[Dict[str, Any]] = []

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not any(str(v or "").strip() for v in row.values()):
                continue
            processed += 1
            specs = {}
            if str(row.get("weight_lb") or "").strip():
                specs["weight_lb"] = float(row["weight_lb"])
            offer = {
                "source": row.get("source"),
                "source_id": row.get("source_id"),
                "title": row.get("title"),
                "brand": row.get("brand"),
                "model": row.get("model"),
                "part_number": row.get("part_number"),
                "origin_country": row.get("origin_country"),
                "condition": row.get("condition") or "new",
                "category_hint": row.get("category_hint"),
                "current_price_usd": row.get("current_price_usd"),
                "shipping_usd": row.get("shipping_usd") or 0.0,
                "url": row.get("url"),
                "specs_json": specs or None,
            }
            try:
                sp_id = upsert_source_product(offer, db_path=db_path, config_path=config_path)
                upserted += 1
                snapshot_rows.append({"source_product_id": sp_id, **offer})
            except ValueError as exc:
                rejected.append({"source_id": str(row.get("source_id")), "reason": str(exc)})

    target_raw = raw_dir or RAW_DIR
    target_raw.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (target_raw / f"watchlist_sync_{ts}.json").write_text(
        json.dumps(snapshot_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {"processed": processed, "upserted": upserted, "rejected": rejected}


def import_matches_csv(
    csv_path: Optional[Path] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, int]:
    """
    Importa equivalencias curadas desde data/matches.csv hacia `product_matches`,
    enlazando `reference_prices.product_key` con `source_products.id`.
    """
    path = csv_path or DEFAULT_MATCHES_CSV
    if not path.exists():
        raise FileNotFoundError(f"No se encontró matches CSV en: {path}")

    init_db(db_path)
    conn = get_db_connection(db_path)
    processed = 0
    upserted = 0
    missing_refs = 0
    missing_sources = 0
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if not any(str(v or "").strip() for v in row.values()):
                    continue
                processed += 1
                ref_key = str(row.get("reference_product_key") or "").strip().lower()
                src = str(row.get("source") or "").strip().lower()
                src_id = str(row.get("source_id") or "").strip()
                status = str(row.get("curation_status") or "approved").strip().lower()
                curated_by = str(row.get("curated_by") or "julian").strip() or "julian"
                notes = str(row.get("notes") or "").strip() or None

                ref_exists = conn.execute(
                    "SELECT 1 FROM reference_prices WHERE product_key = ? LIMIT 1;",
                    (ref_key,),
                ).fetchone()
                if not ref_exists:
                    missing_refs += 1
                    continue

                sp_row = conn.execute(
                    "SELECT id FROM source_products WHERE source = ? AND source_id = ?;",
                    (src, src_id),
                ).fetchone()
                if not sp_row:
                    missing_sources += 1
                    continue

                conn.execute(
                    """
                    INSERT INTO product_matches (
                        reference_product_key, source_product_id, curated_by,
                        curation_status, notes, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(reference_product_key, source_product_id) DO UPDATE SET
                        curation_status = excluded.curation_status,
                        curated_by = excluded.curated_by,
                        notes = COALESCE(excluded.notes, product_matches.notes);
                    """,
                    (ref_key, int(sp_row["id"]), curated_by, status, notes, now_utc),
                )
                upserted += 1
        conn.commit()
    finally:
        conn.close()

    return {
        "processed": processed,
        "upserted": upserted,
        "missing_refs": missing_refs,
        "missing_sources": missing_sources,
    }


def sync_ebay_for_reference_basket(
    db_path: Optional[Path] = None,
    ebay_client: Optional[EbayClient] = None,
    raw_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Si eBay Browse API está configurada en .env, busca ofertas nuevas para reference_prices."""
    client = ebay_client or EbayClient()
    if not client.is_configured():
        return {"status": "skipped", "reason": "Faltan EBAY_CLIENT_ID / EBAY_CLIENT_SECRET en .env"}

    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        refs = conn.execute(
            """
            SELECT r.product_key, r.title, r.part_number, r.category_id
            FROM reference_prices r
            INNER JOIN (
                SELECT product_key, MAX(id) AS max_id FROM reference_prices GROUP BY product_key
            ) m ON r.id = m.max_id;
            """
        ).fetchall()
    finally:
        conn.close()

    found = 0
    for r in refs:
        query = r["part_number"] or r["title"]
        offer = fetch_and_store_ebay_offer(
            query=query,
            part_number=r["part_number"],
            category_hint=r["category_id"],
            client=client,
            db_path=db_path,
            raw_dir=raw_dir,
        )
        if offer:
            found += 1
    return {"status": "ok", "queried": len(refs), "offers_stored": found}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sincroniza Watchlist y Matches de Fase 4.")
    parser.add_argument("--watchlist", type=Path, default=DEFAULT_WATCHLIST_CSV)
    parser.add_argument("--matches", type=Path, default=DEFAULT_MATCHES_CSV)
    args = parser.parse_args()
    print("Watchlist:", import_watchlist_csv(args.watchlist))
    print("Matches:", import_matches_csv(args.matches))
