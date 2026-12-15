"""
Pruebas unitarias para el flujo curado de precios de referencia (src/reference_prices.py).
"""

from pathlib import Path
from unittest.mock import MagicMock
import pytest

from src.database import init_db
from src.reference_prices import (
    add_reference_price,
    append_record_to_csv,
    fetch_pilot_candidates_from_meli,
    get_latest_reference_prices,
    get_price_history,
    import_reference_prices_csv,
    validate_reference_record,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "test_refs.db"
    init_db(db_path)
    return db_path


def test_validate_rejects_used_and_invalid_price():
    """Solo permite productos nuevos con precio positivo y fecha válida."""
    with pytest.raises(ValueError, match="nuevos"):
        validate_reference_record({
            "product_key": "ram-test",
            "title": "RAM Usada",
            "category_id": "MCO1694",
            "observed_price_cop": 120000,
            "condition": "used",
            "observed_date": "2026-12-05",
        })

    with pytest.raises(ValueError, match="> 0"):
        validate_reference_record({
            "product_key": "ram-test",
            "title": "RAM Precio 0",
            "category_id": "MCO1694",
            "observed_price_cop": 0,
            "condition": "new",
            "observed_date": "2026-12-05",
        })

    clean = validate_reference_record({
        "product_key": "ram-test",
        "title": "RAM Nueva",
        "category_id": "MCO1694",
        "observed_price_cop": 180000,
        "sold_badge_min": "+100",
        "is_best_seller": "si",
        "competitor_uses_ads": "no",
        "observed_date": "2026-12-05",
    })
    assert clean["sold_badge_min"] == 100
    assert clean["is_best_seller"] == 1
    assert clean["competitor_uses_ads"] == 0


def test_append_only_history_preserved(temp_db: Path):
    """Asegura que los cambios de precio crean historial sin sobrescribir el anterior."""
    base = {
        "product_key": "ram-kingston-fury-16gb-ddr4-3200",
        "title": "Kingston Fury Beast 16GB DDR4 3200MHz",
        "category_id": "MCO1694",
        "part_number": "KF432C16BB/16",
        "observed_price_cop": 215000,
        "min_competitor_price_cop": 199900,
        "is_full": True,
        "observed_date": "2026-12-05",
    }
    assert add_reference_price(base, db_path=temp_db) is True
    # Repetición idéntica se omite
    assert add_reference_price(base, db_path=temp_db) is False

    # Nueva observación al día siguiente se agrega sin borrar la del 05
    day2 = dict(base, observed_price_cop=209000, observed_date="2026-12-06")
    assert add_reference_price(day2, db_path=temp_db) is True

    history = get_price_history("ram-kingston-fury-16gb-ddr4-3200", db_path=temp_db)
    assert len(history) == 2
    assert history[0]["observed_price_cop"] == 215000
    assert history[1]["observed_price_cop"] == 209000

    latest = get_latest_reference_prices(db_path=temp_db)
    assert len(latest) == 1
    assert latest[0]["observed_price_cop"] == 209000


def test_import_reference_prices_csv(temp_db: Path, tmp_path: Path):
    """Importa registros válidos desde CSV y omite filas vacías."""
    csv_file = tmp_path / "refs.csv"
    csv_file.write_text(
        "product_key,title,category_id,part_number,ml_url,observed_price_cop,min_competitor_price_cop,is_full,condition,curated_by,source_note,observed_date\n"
        "ram-crucial-16gb-ddr5,Crucial 16GB DDR5 4800,MCO1694,CT16G48C40U5,,289900,275000,si,new,julian,Visto en Full,2026-12-05\n",
        encoding="utf-8",
    )

    res = import_reference_prices_csv(csv_path=csv_file, db_path=temp_db)
    assert res == {"processed": 1, "inserted": 1, "skipped": 0}
    res2 = import_reference_prices_csv(csv_path=csv_file, db_path=temp_db)
    assert res2 == {"processed": 1, "inserted": 0, "skipped": 1}


def test_fetch_pilot_candidates_and_append_csv(temp_db: Path, tmp_path: Path):
    """Genera candidatos desde catálogo Meli y persiste vía CSV + SQLite."""
    search_resp = MagicMock()
    search_resp.json.return_value = {"results": [{"id": "MCO64093902"}]}
    detail_resp = MagicMock()
    detail_resp.json.return_value = {
        "id": "MCO64093902",
        "name": "Memoria Ram Kingston Fury Beast 16GB DDR4",
        "attributes": [
            {"id": "BRAND", "value_name": "Kingston"},
            {"id": "MODEL", "value_name": "KF432C16BB1/16WP"},
        ],
    }

    client = MagicMock()
    client.request.side_effect = [search_resp, detail_resp]

    candidates = fetch_pilot_candidates_from_meli(client, queries=[("MCO1694", "kingston fury")])
    assert len(candidates) == 1
    assert candidates[0]["part_number"] == "KF432C16BB1/16WP"

    csv_file = tmp_path / "wizard_out.csv"
    record = {
        **candidates[0],
        "observed_price_cop": 219900,
        "min_competitor_price_cop": 199900,
        "is_full": True,
        "condition": "new",
        "observed_date": "2026-12-05",
    }
    append_record_to_csv(record, csv_path=csv_file)
    res = import_reference_prices_csv(csv_path=csv_file, db_path=temp_db)
    assert res["inserted"] == 1
