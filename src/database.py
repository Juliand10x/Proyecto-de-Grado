"""
Módulo de inicialización y gestión de la base de datos SQLite (data/meli.db).
Crea y gestiona las tablas del proyecto:
- Fase 1: ml_listings, source_products, product_matches, fx_rates, opportunities, orders
- Fase 2 (Arquitectura Híbrida): meli_trends, meli_category_snapshots,
  reference_prices, listing_fee_quotes, ml_listing_snapshots
"""

import sqlite3
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "meli.db"

SCHEMA_SQL = """
-- 1. Publicaciones capturadas de Mercado Libre
CREATE TABLE IF NOT EXISTS ml_listings (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category_id TEXT,
    price REAL NOT NULL,
    original_price REAL,
    currency_id TEXT DEFAULT 'COP',
    seller_id TEXT,
    seller_nickname TEXT,
    seller_power_status TEXT,
    logistic_type TEXT,
    free_shipping INTEGER DEFAULT 0,
    sold_quantity INTEGER,
    available_quantity INTEGER,
    condition TEXT,
    permalink TEXT,
    thumbnail TEXT,
    captured_at TEXT NOT NULL
);

-- 2. Catálogo de productos vigilados en proveedores externos (Amazon, eBay, AliExpress, Temu, etc.)
CREATE TABLE IF NOT EXISTS source_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,              -- 'amazon_us', 'ebay_us', 'aliexpress_choice', 'temu', 'bhphoto', etc.
    source_id TEXT NOT NULL,           -- ASIN, eBay Item ID o SKU origen
    title TEXT NOT NULL,
    brand TEXT,
    model TEXT,
    part_number TEXT,
    origin_country TEXT NOT NULL DEFAULT 'US', -- 'US' (TLC) o 'CN' (China/otros)
    condition TEXT NOT NULL DEFAULT 'new',     -- Únicamente 'new'
    category_hint TEXT,
    specs_json TEXT,                   -- JSON con specs (capacidad, velocidad, etc.)
    current_price_usd REAL,
    shipping_usd REAL DEFAULT 0.0,
    url TEXT,
    last_checked_at TEXT,
    UNIQUE(source, source_id)
);

-- 3. Equivalencias curadas manualmente entre Mercado Libre (reference_prices o propio) y proveedores
CREATE TABLE IF NOT EXISTS product_matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ml_item_id TEXT,                   -- Opcional: ID publicación propia en ml_listings
    reference_product_key TEXT,        -- Clave curada en reference_prices (Arquitectura Híbrida)
    source_product_id INTEGER NOT NULL,
    curated_by TEXT DEFAULT 'julian',
    curation_status TEXT DEFAULT 'approved', -- 'approved', 'rejected', 'pending'
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(ml_item_id) REFERENCES ml_listings(id),
    FOREIGN KEY(source_product_id) REFERENCES source_products(id),
    UNIQUE(reference_product_key, source_product_id)
);

-- 4. Histórico diario de la TRM oficial de Colombia
CREATE TABLE IF NOT EXISTS fx_rates (
    date TEXT PRIMARY KEY,             -- YYYY-MM-DD
    official_rate REAL NOT NULL,       -- TRM certificada Superfinanciera
    effective_rate REAL NOT NULL,      -- TRM oficial * (1 + spread)
    source TEXT DEFAULT 'datos.gov.co',
    created_at TEXT NOT NULL
);

-- 5. Oportunidades detectadas y márgenes proyectados
CREATE TABLE IF NOT EXISTS opportunities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id INTEGER NOT NULL,
    ml_target_price_cop REAL NOT NULL,
    source_price_usd REAL NOT NULL,
    trm_used REAL NOT NULL,
    landed_cost_cop REAL NOT NULL,
    meli_fee_cop REAL NOT NULL,
    shipping_cost_cop REAL NOT NULL,
    other_costs_cop REAL NOT NULL,
    net_profit_cop REAL NOT NULL,
    net_margin REAL NOT NULL,
    break_even_trm REAL NOT NULL,
    status TEXT DEFAULT 'pending',     -- 'pending', 'approved', 'rejected', 'ordered'
    created_at TEXT NOT NULL,
    FOREIGN KEY(match_id) REFERENCES product_matches(id)
);

-- 6. Registro de compras reales realizadas y sus costos efectivos para calibración
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reference_code TEXT,
    product_name TEXT NOT NULL,
    source TEXT NOT NULL,              -- 'amazon', 'ebay'
    source_order_id TEXT,
    purchase_date TEXT NOT NULL,
    purchase_price_usd REAL NOT NULL,
    fx_rate_charged REAL NOT NULL,     -- TRM real cobrada por el banco
    international_shipping_cop REAL DEFAULT 0.0,
    import_taxes_cop REAL DEFAULT 0.0,
    total_landed_cost_cop REAL NOT NULL,
    sale_platform TEXT,                -- 'mercadolibre', 'facebook_marketplace'
    sale_date TEXT,
    sale_price_cop REAL,
    platform_fee_cop REAL DEFAULT 0.0,
    local_shipping_cop REAL DEFAULT 0.0,
    real_net_profit_cop REAL,
    real_net_margin REAL,
    notes TEXT
);

-- 7. Histórico diario de tendencias de búsqueda en Mercado Libre (Fase 2)
CREATE TABLE IF NOT EXISTS meli_trends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL DEFAULT 'MCO',
    category_id TEXT NOT NULL DEFAULT '', -- '' para país general, o 'MCO1648', etc.
    rank INTEGER NOT NULL,
    keyword TEXT NOT NULL,
    url TEXT,
    captured_date TEXT NOT NULL,          -- YYYY-MM-DD (UTC)
    captured_at TEXT NOT NULL,            -- ISO UTC timestamp (...Z)
    UNIQUE(site_id, category_id, captured_date, rank)
);

-- 8. Histórico diario de volumen por categoría en Mercado Libre (Fase 2)
CREATE TABLE IF NOT EXISTS meli_category_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id TEXT NOT NULL,
    category_name TEXT NOT NULL,
    total_items INTEGER NOT NULL,
    captured_date TEXT NOT NULL,          -- YYYY-MM-DD (UTC)
    captured_at TEXT NOT NULL,            -- ISO UTC timestamp (...Z)
    UNIQUE(category_id, captured_date)
);

-- 9. Precios de referencia locales curados manualmente sin sobrescritura (Fase 2)
CREATE TABLE IF NOT EXISTS reference_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_key TEXT NOT NULL,
    title TEXT NOT NULL,
    category_id TEXT NOT NULL,
    part_number TEXT,
    ml_url TEXT,
    observed_price_cop REAL NOT NULL,
    min_competitor_price_cop REAL,
    is_full INTEGER NOT NULL DEFAULT 0,
    condition TEXT NOT NULL DEFAULT 'new',
    sold_badge_min INTEGER,               -- Piso visible de ventas (+25, +100, +1000)
    is_best_seller INTEGER NOT NULL DEFAULT 0,     -- Etiqueta "Más vendido"
    competitor_uses_ads INTEGER NOT NULL DEFAULT 0,-- Etiqueta "Promocionado" en referencia
    curated_by TEXT NOT NULL DEFAULT 'julian',
    source_note TEXT,
    observed_date TEXT NOT NULL,          -- YYYY-MM-DD
    created_at TEXT NOT NULL              -- ISO UTC timestamp (...Z)
);

-- 10. Cotizaciones dinámicas de comisiones de Mercado Libre por escenario (Fase 2)
CREATE TABLE IF NOT EXISTS listing_fee_quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id TEXT NOT NULL,
    price_cop REAL NOT NULL,
    listing_type_id TEXT NOT NULL,
    listing_type_name TEXT,
    percentage_fee REAL NOT NULL,
    fixed_fee_cop REAL NOT NULL DEFAULT 0.0,
    sale_fee_amount_cop REAL NOT NULL,
    captured_date TEXT NOT NULL,          -- YYYY-MM-DD (UTC)
    captured_at TEXT NOT NULL
);

-- 11. Snapshots diarios append-only de publicaciones monitoreadas (Fase 2)
CREATE TABLE IF NOT EXISTS ml_listing_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ml_item_id TEXT NOT NULL,
    price REAL NOT NULL,
    original_price REAL,
    available_quantity INTEGER,
    sold_quantity INTEGER,
    logistic_type TEXT,
    free_shipping INTEGER NOT NULL DEFAULT 0,
    status TEXT,
    captured_date TEXT NOT NULL,          -- YYYY-MM-DD (UTC)
    captured_at TEXT NOT NULL,
    FOREIGN KEY(ml_item_id) REFERENCES ml_listings(id),
    UNIQUE(ml_item_id, captured_date)
);

-- Índices de consulta frecuente
CREATE INDEX IF NOT EXISTS idx_ml_listings_category ON ml_listings(category_id);
CREATE INDEX IF NOT EXISTS idx_ml_listings_captured ON ml_listings(captured_at);
CREATE INDEX IF NOT EXISTS idx_opportunities_status ON opportunities(status);
CREATE INDEX IF NOT EXISTS idx_product_matches_status ON product_matches(curation_status);
CREATE INDEX IF NOT EXISTS idx_meli_trends_date ON meli_trends(captured_date, category_id);
CREATE INDEX IF NOT EXISTS idx_reference_prices_key ON reference_prices(product_key, observed_date);
CREATE INDEX IF NOT EXISTS idx_listing_fee_quotes_cat ON listing_fee_quotes(category_id, price_cop);
"""


def get_db_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Retorna una conexión a la base de datos SQLite con soporte para claves foráneas."""
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _ensure_column(
    conn: sqlite3.Connection,
    table: str,
    column: str,
    definition: str,
) -> None:
    """Agrega una columna si aún no existe en tablas previas (migración segura)."""
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table});").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def _migrate_product_matches_if_needed(conn: sqlite3.Connection) -> None:
    """
    Migra `product_matches` desde el esquema inicial de Fase 1 (`ml_item_id NOT NULL`)
    al esquema híbrido de Fase 4 (`reference_product_key` + `ml_item_id` opcional).
    """
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(product_matches);").fetchall()}
    if "reference_product_key" in cols:
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_product_matches_ref ON product_matches(reference_product_key);"
        )
        return

    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.executescript(
            """
            CREATE TABLE product_matches_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ml_item_id TEXT,
                reference_product_key TEXT,
                source_product_id INTEGER NOT NULL,
                curated_by TEXT DEFAULT 'julian',
                curation_status TEXT DEFAULT 'approved',
                notes TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(ml_item_id) REFERENCES ml_listings(id),
                FOREIGN KEY(source_product_id) REFERENCES source_products(id),
                UNIQUE(reference_product_key, source_product_id)
            );
            INSERT INTO product_matches_new (
                id, ml_item_id, reference_product_key, source_product_id,
                curated_by, curation_status, notes, created_at
            )
            SELECT id, ml_item_id, NULL, source_product_id,
                   curated_by, curation_status, notes, created_at
            FROM product_matches;
            DROP TABLE product_matches;
            ALTER TABLE product_matches_new RENAME TO product_matches;
            CREATE INDEX IF NOT EXISTS idx_product_matches_status ON product_matches(curation_status);
            CREATE INDEX IF NOT EXISTS idx_product_matches_ref ON product_matches(reference_product_key);
            """
        )
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def init_db(db_path: Optional[Path] = None) -> None:
    """Ejecuta el script DDL de creación de tablas en la base de datos."""
    conn = get_db_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _ensure_column(conn, "reference_prices", "sold_badge_min", "INTEGER")
        _ensure_column(conn, "reference_prices", "is_best_seller", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "reference_prices", "competitor_uses_ads", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "source_products", "origin_country", "TEXT NOT NULL DEFAULT 'US'")
        _ensure_column(conn, "source_products", "condition", "TEXT NOT NULL DEFAULT 'new'")
        _ensure_column(conn, "source_products", "category_hint", "TEXT")
        _migrate_product_matches_if_needed(conn)
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Base de datos SQLite inicializada exitosamente en: {DB_PATH}")
