"""
Gestión curada de precios de referencia locales en Mercado Libre Colombia (Fase 2).
Implementa el componente Human-in-the-Loop de la Arquitectura Híbrida:
- Valida registros manuales desde data/reference_prices.csv o CLI.
- Guarda el historial en SQLite (reference_prices) sin sobrescribir observaciones previas.
"""

import argparse
import csv
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.database import get_db_connection, init_db
from src.meli_client import MeliClient

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CSV_PATH = ROOT_DIR / "data" / "reference_prices.csv"

logger = logging.getLogger("reference_prices")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

REQUIRED_FIELDS = ("product_key", "title", "category_id", "observed_price_cop", "observed_date")


def _parse_bool_flag(val: Any) -> int:
    if isinstance(val, bool):
        return 1 if val else 0
    text = str(val or "").strip().lower()
    if text in ("1", "true", "si", "sí", "yes", "full"):
        return 1
    if text in ("0", "false", "no", ""):
        return 0
    raise ValueError(f"Valor inválido para is_full: '{val}' (usa 1/0 o si/no).")


def _parse_optional_sold_min(val: Any) -> Optional[int]:
    """Convierte sold_badge_min (ej. '+100', 100, '') en entero >= 0 o None."""
    if val is None or str(val).strip() == "":
        return None
    text = str(val).strip().lower().replace("+", "").replace(".", "").replace(",", "")
    if text.isdigit():
        return int(text)
    raise ValueError(f"Valor inválido para sold_badge_min: '{val}' (usa entero >= 0).")


def validate_reference_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Valida y normaliza un registro de precio de referencia observado en Colombia."""
    for field in REQUIRED_FIELDS:
        if record.get(field) is None or str(record.get(field)).strip() == "":
            raise ValueError(f"Campo obligatorio faltante: '{field}'.")

    product_key = str(record["product_key"]).strip().lower()
    title = str(record["title"]).strip()
    category_id = str(record["category_id"]).strip().upper()
    condition = str(record.get("condition") or "new").strip().lower()

    if condition != "new":
        raise ValueError(
            f"Solo se admiten productos nuevos (condition='new'); recibido '{condition}' para {product_key}."
        )

    observed_price = float(record["observed_price_cop"])
    if observed_price <= 0:
        raise ValueError(f"observed_price_cop debe ser > 0; recibido {observed_price}.")

    min_raw = record.get("min_competitor_price_cop")
    min_price: Optional[float] = None
    if min_raw is not None and str(min_raw).strip() != "":
        min_price = float(min_raw)
        if min_price <= 0:
            raise ValueError(f"min_competitor_price_cop debe ser > 0; recibido {min_price}.")

    observed_date = str(record["observed_date"]).strip()
    datetime.strptime(observed_date, "%Y-%m-%d")

    is_full = _parse_bool_flag(record.get("is_full", 0))
    sold_badge_min = _parse_optional_sold_min(record.get("sold_badge_min"))
    is_best_seller = _parse_bool_flag(record.get("is_best_seller", 0))
    competitor_uses_ads = _parse_bool_flag(record.get("competitor_uses_ads", 0))

    return {
        "product_key": product_key,
        "title": title,
        "category_id": category_id,
        "part_number": str(record.get("part_number") or "").strip() or None,
        "ml_url": str(record.get("ml_url") or "").strip() or None,
        "observed_price_cop": observed_price,
        "min_competitor_price_cop": min_price,
        "is_full": is_full,
        "condition": condition,
        "sold_badge_min": sold_badge_min,
        "is_best_seller": is_best_seller,
        "competitor_uses_ads": competitor_uses_ads,
        "curated_by": str(record.get("curated_by") or "julian").strip() or "julian",
        "source_note": str(record.get("source_note") or "").strip() or None,
        "observed_date": observed_date,
    }


def add_reference_price(
    record: Dict[str, Any],
    db_path: Optional[Path] = None,
) -> bool:
    """
    Inserta una observación validada en reference_prices sin sobrescribir historial.
    Retorna True si insertó una nueva observación, False si ya existía exactamente igual.
    """
    clean = validate_reference_record(record)
    init_db(db_path)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = get_db_connection(db_path)
    try:
        dup = conn.execute(
            """
            SELECT id, sold_badge_min, is_best_seller, competitor_uses_ads
            FROM reference_prices
            WHERE product_key = ?
              AND observed_date = ?
              AND observed_price_cop = ?
              AND COALESCE(min_competitor_price_cop, -1) = COALESCE(?, -1)
              AND is_full = ?
            LIMIT 1;
            """,
            (
                clean["product_key"],
                clean["observed_date"],
                clean["observed_price_cop"],
                clean["min_competitor_price_cop"],
                clean["is_full"],
            ),
        ).fetchone()
        if dup:
            # Completa metadatos de demanda/Ads si el registro histórico aún no los tenía
            if (
                (dup["sold_badge_min"] is None and clean["sold_badge_min"] is not None)
                or (dup["is_best_seller"] == 0 and clean["is_best_seller"] == 1)
                or (dup["competitor_uses_ads"] == 0 and clean["competitor_uses_ads"] == 1)
            ):
                conn.execute(
                    """
                    UPDATE reference_prices
                    SET sold_badge_min = COALESCE(sold_badge_min, ?),
                        is_best_seller = MAX(is_best_seller, ?),
                        competitor_uses_ads = MAX(competitor_uses_ads, ?)
                    WHERE id = ?;
                    """,
                    (
                        clean["sold_badge_min"],
                        clean["is_best_seller"],
                        clean["competitor_uses_ads"],
                        dup["id"],
                    ),
                )
                conn.commit()
            return False

        conn.execute(
            """
            INSERT INTO reference_prices (
                product_key, title, category_id, part_number, ml_url,
                observed_price_cop, min_competitor_price_cop, is_full,
                condition, sold_badge_min, is_best_seller, competitor_uses_ads,
                curated_by, source_note, observed_date, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                clean["product_key"],
                clean["title"],
                clean["category_id"],
                clean["part_number"],
                clean["ml_url"],
                clean["observed_price_cop"],
                clean["min_competitor_price_cop"],
                clean["is_full"],
                clean["condition"],
                clean["sold_badge_min"],
                clean["is_best_seller"],
                clean["competitor_uses_ads"],
                clean["curated_by"],
                clean["source_note"],
                clean["observed_date"],
                now_utc,
            ),
        )
        conn.commit()
        return True
    finally:
        conn.close()


def import_reference_prices_csv(
    csv_path: Optional[Path] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, int]:
    """Importa y valida filas desde data/reference_prices.csv hacia reference_prices."""
    path = csv_path or DEFAULT_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo CSV: {path}")

    processed = 0
    inserted = 0
    skipped_duplicates = 0

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not any(str(v or "").strip() for v in row.values()):
                continue
            processed += 1
            if add_reference_price(row, db_path=db_path):
                inserted += 1
            else:
                skipped_duplicates += 1

    logger.info(
        f"Precios de referencia CSV: {processed} leídos, "
        f"{inserted} nuevos insertados, {skipped_duplicates} duplicados omitidos."
    )
    return {"processed": processed, "inserted": inserted, "skipped": skipped_duplicates}


def get_latest_reference_prices(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Retorna la observación más reciente por cada product_key."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT r.*
            FROM reference_prices r
            INNER JOIN (
                SELECT product_key, MAX(id) AS max_id
                FROM reference_prices
                GROUP BY product_key
            ) latest ON r.id = latest.max_id
            ORDER BY r.observed_date DESC, r.product_key ASC;
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_price_history(product_key: str, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Retorna todo el historial cronológico de un product_key sin sobrescrituras."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT * FROM reference_prices
            WHERE product_key = ?
            ORDER BY observed_date ASC, id ASC;
            """,
            (product_key.strip().lower(),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


CSV_COLUMNS = [
    "product_key",
    "title",
    "category_id",
    "part_number",
    "ml_url",
    "observed_price_cop",
    "min_competitor_price_cop",
    "is_full",
    "condition",
    "sold_badge_min",
    "is_best_seller",
    "competitor_uses_ads",
    "curated_by",
    "source_note",
    "observed_date",
]

DEFAULT_PILOT_QUERIES = [
    ("MCO1694", "kingston fury beast 16gb ddr4 3200"),
    ("MCO1694", "crucial 16gb ddr4 2666 sodimm"),
    ("MCO1694", "corsair vengeance lpx 16gb ddr4 2666"),
    ("MCO1694", "kingston fury beast 16gb ddr5 6000"),
    ("MCO1694", "crucial 16gb ddr5 5600 sodimm"),
    ("MCO1694", "teamgroup t force vulcan ddr5 32gb"),
]


def _slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].strip("-")


def fetch_pilot_candidates_from_meli(
    client: MeliClient,
    queries: Optional[List[tuple]] = None,
) -> List[Dict[str, str]]:
    """Consulta el catálogo oficial de Meli para pre-llenar candidatos sin tipear manualmente."""
    candidates: List[Dict[str, str]] = []
    seen_keys = set()
    for cat_id, q in (queries or DEFAULT_PILOT_QUERIES):
        resp = client.request(
            "GET",
            "/products/search",
            params={"status": "active", "site_id": "MCO", "q": q, "limit": 1},
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if not results:
            continue

        prod_id = results[0]["id"]
        detail_resp = client.request("GET", f"/products/{prod_id}")
        detail_resp.raise_for_status()
        detail = detail_resp.json()
        attrs = {a["id"]: a.get("value_name") for a in detail.get("attributes", [])}

        title = detail.get("name") or q
        part_number = attrs.get("MODEL") or attrs.get("ALPHANUMERIC_MODEL") or ""
        key = _slugify(f"ram-{attrs.get('BRAND', '')}-{part_number or q}")
        if key in seen_keys:
            continue
        seen_keys.add(key)

        search_slug = _slugify(part_number or title, max_len=60)
        candidates.append({
            "product_key": key,
            "title": title,
            "category_id": cat_id,
            "part_number": part_number,
            "ml_url": f"https://listado.mercadolibre.com.co/{search_slug}",
            "catalog_product_id": prod_id,
        })
    return candidates


def append_record_to_csv(record: Dict[str, Any], csv_path: Optional[Path] = None) -> None:
    """Agrega una fila validada a data/reference_prices.csv manteniendo encabezados."""
    path = csv_path or DEFAULT_CSV_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = path.exists() and path.stat().st_size > 0

    clean = validate_reference_record(record)
    row = {
        **clean,
        "part_number": clean["part_number"] or "",
        "ml_url": clean["ml_url"] or "",
        "min_competitor_price_cop": (
            clean["min_competitor_price_cop"] if clean["min_competitor_price_cop"] is not None else ""
        ),
        "is_full": "si" if clean["is_full"] else "no",
        "sold_badge_min": clean["sold_badge_min"] if clean["sold_badge_min"] is not None else "",
        "is_best_seller": "si" if clean["is_best_seller"] else "no",
        "competitor_uses_ads": "si" if clean["competitor_uses_ads"] else "no",
        "source_note": clean["source_note"] or "",
    }
    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def run_wizard(csv_path: Optional[Path] = None, db_path: Optional[Path] = None) -> int:
    """Asistente rápido: pre-llena desde API Meli y solo pide precio + Full por producto."""
    env_path = ROOT_DIR / ".env"
    client = MeliClient(env_path=env_path if env_path.exists() else None)
    print("\nConsultando modelos reales en el catálogo oficial de Mercado Libre...")
    candidates = fetch_pilot_candidates_from_meli(client)
    today_str = datetime.now().strftime("%Y-%m-%d")
    saved = 0

    print(f"Se encontraron {len(candidates)} modelos piloto. Enter vacío salta un producto.\n")
    for idx, cand in enumerate(candidates, start=1):
        print(f"[{idx}/{len(candidates)}] {cand['title']} (Parte: {cand['part_number'] or 'N/A'})")
        print(f"    Ver en Meli: {cand['ml_url']}")
        price_raw = input("    Precio observado COP (Enter para saltar): ").strip()
        if not price_raw:
            continue

        min_raw = input("    Precio mínimo competidor COP (Enter = igual): ").strip()
        full_raw = input("    ¿Líder en Full? (s/N): ").strip().lower()

        record = {
            "product_key": cand["product_key"],
            "title": cand["title"],
            "category_id": cand["category_id"],
            "part_number": cand["part_number"],
            "ml_url": cand["ml_url"],
            "observed_price_cop": float(price_raw.replace(".", "").replace(",", "")),
            "min_competitor_price_cop": (
                float(min_raw.replace(".", "").replace(",", "")) if min_raw else float(price_raw.replace(".", "").replace(",", ""))
            ),
            "is_full": full_raw in ("s", "si", "sí", "1", "y"),
            "condition": "new",
            "curated_by": "julian",
            "source_note": f"Catalog {cand['catalog_product_id']}",
            "observed_date": today_str,
        }
        if add_reference_price(record, db_path=db_path):
            append_record_to_csv(record, csv_path=csv_path)
            saved += 1
            print("    ✅ Guardado.\n")

    print(f"\nListo: {saved} referencias guardadas en SQLite y {csv_path or DEFAULT_CSV_PATH}.")
    return saved


def _main() -> None:
    parser = argparse.ArgumentParser(description="Gestión de precios de referencia locales (MCO).")
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import", help="Importa observaciones desde CSV hacia SQLite.")
    imp.add_argument("--csv", type=Path, default=DEFAULT_CSV_PATH, help="Ruta al CSV curado.")

    add_p = sub.add_parser("add", help="Agrega una observación individual desde CLI.")
    add_p.add_argument("--key", required=True, help="Slug único del producto.")
    add_p.add_argument("--title", required=True, help="Nombre del producto.")
    add_p.add_argument("--category", default="MCO1694", help="ID de categoría Meli.")
    add_p.add_argument("--price", required=True, type=float, help="Precio observado en COP.")
    add_p.add_argument("--min-price", type=float, default=None, help="Precio mínimo competidor COP.")
    add_p.add_argument("--full", action="store_true", help="Indica si tiene envío Full.")
    add_p.add_argument("--part-number", default="", help="Número de parte del fabricante.")
    add_p.add_argument("--sold-min", type=int, default=None, help="Piso de ventas visible (+25, +100, +1000).")
    add_p.add_argument("--best-seller", action="store_true", help="Indica si tiene insignia Más vendido.")
    add_p.add_argument("--ads", action="store_true", help="Indica si la referencia usa Ads/Promocionado.")
    add_p.add_argument("--url", default="", help="URL observada en Mercado Libre.")
    add_p.add_argument("--note", default="", help="Nota de observación.")
    add_p.add_argument(
        "--date",
        default=datetime.now().strftime("%Y-%m-%d"),
        help="Fecha de observación YYYY-MM-DD.",
    )

    sub.add_parser("list", help="Muestra los últimos precios de referencia registrados.")
    sub.add_parser("wizard", help="Asistente rápido pre-llenado desde el catálogo oficial de Meli.")

    args = parser.parse_args()
    if args.command == "import":
        print(import_reference_prices_csv(csv_path=args.csv))
    elif args.command == "wizard":
        run_wizard()
    elif args.command == "add":
        created = add_reference_price({
            "product_key": args.key,
            "title": args.title,
            "category_id": args.category,
            "part_number": args.part_number,
            "ml_url": args.url,
            "observed_price_cop": args.price,
            "min_competitor_price_cop": args.min_price,
            "is_full": args.full,
            "condition": "new",
            "sold_badge_min": args.sold_min,
            "is_best_seller": args.best_seller,
            "competitor_uses_ads": args.ads,
            "source_note": args.note,
            "observed_date": args.date,
        })
        print({"inserted": created})
    elif args.command == "list":
        for item in get_latest_reference_prices():
            print(
                f"- {item['product_key']} | ${item['observed_price_cop']:,.0f} COP "
                f"| Full={bool(item['is_full'])} | {item['observed_date']}"
            )


if __name__ == "__main__":
    _main()
