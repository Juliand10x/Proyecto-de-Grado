"""
Pruebas unitarias para el colector diario de Mercado Libre (src/collect_meli.py).
"""

from pathlib import Path
from unittest.mock import MagicMock
import pytest

from src.collect_meli import (
    collect_category_snapshots,
    collect_fee_quotes,
    collect_own_listings,
    collect_trends,
)
from src.database import get_db_connection, init_db


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "test_collect.db"
    init_db(db_path)
    return db_path


def _mock_response(payload, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


def test_collect_trends_idempotent(temp_db: Path, tmp_path: Path):
    """Guarda tendencias sin duplicar registros en el mismo día."""
    client = MagicMock()
    client.request.return_value = _mock_response([
        {"keyword": "pasta termica", "url": "https://listado.mercadolibre.com.co/pasta-termica"},
        {"keyword": "memoria ram ddr4", "url": "https://listado.mercadolibre.com.co/memoria-ram-ddr4"},
    ])

    first = collect_trends(client, ["MCO1648"], db_path=temp_db, raw_dir=tmp_path)
    second = collect_trends(client, ["MCO1648"], db_path=temp_db, raw_dir=tmp_path)

    assert first["inserted"] == 2
    assert second["inserted"] == 0

    conn = get_db_connection(temp_db)
    rows = conn.execute("SELECT * FROM meli_trends ORDER BY rank").fetchall()
    conn.close()
    assert len(rows) == 2
    assert rows[0]["keyword"] == "pasta termica"


def test_collect_category_snapshots(temp_db: Path, tmp_path: Path):
    """Guarda snapshot diario de volumen por categoría."""
    client = MagicMock()
    client.get_category.return_value = {
        "id": "MCO1694",
        "name": "Memorias RAM",
        "total_items_in_this_category": 9874,
    }

    res = collect_category_snapshots(client, ["MCO1694"], db_path=temp_db, raw_dir=tmp_path)
    assert res["inserted"] == 1

    conn = get_db_connection(temp_db)
    row = conn.execute("SELECT * FROM meli_category_snapshots WHERE category_id = 'MCO1694'").fetchone()
    conn.close()
    assert row["total_items"] == 9874


def test_collect_fee_quotes(temp_db: Path, tmp_path: Path):
    """Persiste cotizaciones Clásica y Premium sin duplicar en el mismo día."""
    client = MagicMock()
    client.request.return_value = _mock_response([
        {
            "listing_type_id": "gold_special",
            "listing_type_name": "Clásica",
            "sale_fee_amount": 31000,
            "sale_fee_details": {"percentage_fee": 15.5, "fixed_fee": 0},
        },
        {
            "listing_type_id": "gold_pro",
            "listing_type_name": "Premium",
            "sale_fee_amount": 37000,
            "sale_fee_details": {"percentage_fee": 18.5, "fixed_fee": 0},
        },
    ])

    first = collect_fee_quotes(client, ["MCO1694"], [200000], db_path=temp_db, raw_dir=tmp_path)
    second = collect_fee_quotes(client, ["MCO1694"], [200000], db_path=temp_db, raw_dir=tmp_path)

    assert first["inserted"] == 2
    assert second["inserted"] == 0


def test_collect_own_listings_and_snapshots(temp_db: Path, tmp_path: Path):
    """Sincroniza publicaciones propias e inserta snapshot diario sin sobrescribir."""
    client = MagicMock()
    client.request.side_effect = [
        _mock_response({"id": 1460105780, "nickname": "ELRAYOTECH", "seller_reputation": {"power_seller_status": None}}),
        _mock_response({"results": ["MCO4696963296"]}),
    ]
    client.get_item.return_value = {
        "id": "MCO4696963296",
        "title": "Producto Test",
        "category_id": "MCO1694",
        "price": 180000,
        "original_price": 200000,
        "currency_id": "COP",
        "shipping": {"logistic_type": "drop_off", "free_shipping": True},
        "sold_quantity": 2,
        "available_quantity": 5,
        "condition": "new",
        "status": "active",
        "permalink": "https://articulo.mercadolibre.com.co/MCO-4696963296",
        "thumbnail": "https://http2.mlstatic.com/test.jpg",
    }

    res = collect_own_listings(client, db_path=temp_db, raw_dir=tmp_path)
    assert res["items"] == 1
    assert res["snapshots_inserted"] == 1

    conn = get_db_connection(temp_db)
    snap = conn.execute("SELECT * FROM ml_listing_snapshots WHERE ml_item_id = 'MCO4696963296'").fetchone()
    conn.close()
    assert snap["price"] == 180000.0
    assert snap["sold_quantity"] == 2
