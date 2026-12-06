"""
Pruebas unitarias para el motor de TRM oficial (src/currency.py).
"""

from pathlib import Path
from unittest.mock import patch
import pytest

from src.currency import (
    get_latest_trm,
    get_trm_for_date,
    get_trm_stats,
    load_fx_spread,
    parse_trm_records,
    save_trm_to_db,
    sync_trm,
)
from src.database import init_db


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "test_trm.db"
    init_db(db_path)
    return db_path


def test_load_fx_spread():
    """Verifica que el spread cambiario se lea desde config.yaml."""
    spread = load_fx_spread()
    assert isinstance(spread, float)
    assert 0.0 <= spread < 0.2


def test_parse_trm_records():
    """Valida normalización de fechas y cálculo de TRM efectiva con spread."""
    raw = [
        {"valor": "3500.00", "vigenciadesde": "2026-12-05T00:00:00.000"},
        {"valor": "3500.00", "vigenciadesde": "2026-12-05T00:00:00.000"},  # duplicado
        {"valor": "3480.50", "vigenciadesde": "2026-12-04T00:00:00.000"},
        {"valor": None, "vigenciadesde": "2026-12-03T00:00:00.000"},       # inválido
    ]
    parsed = parse_trm_records(raw, spread=0.02)
    assert len(parsed) == 2
    assert parsed[0]["date"] == "2026-12-05"
    assert parsed[0]["official_rate"] == 3500.0
    assert parsed[0]["effective_rate"] == 3570.0


def test_save_and_query_weekend_trm(temp_db: Path):
    """Valida inserción idempotente y consulta en fines de semana."""
    records = parse_trm_records(
        [
            {"valor": "3480.00", "vigenciadesde": "2026-12-04T00:00:00.000"},
            {"valor": "3523.12", "vigenciadesde": "2026-12-05T00:00:00.000"},
        ],
        spread=0.02,
    )
    inserted_first = save_trm_to_db(records, db_path=temp_db)
    inserted_second = save_trm_to_db(records, db_path=temp_db)

    assert inserted_first == 2
    assert inserted_second == 0  # no sobrescribe ni duplica

    latest = get_latest_trm(db_path=temp_db)
    assert latest["date"] == "2026-12-05"
    assert latest["official_rate"] == 3523.12

    # Domingo 2026-12-06 debe usar la TRM publicada el sábado 2026-12-05
    sunday = get_trm_for_date("2026-12-06", db_path=temp_db)
    assert sunday["date"] == "2026-12-05"
    assert sunday["official_rate"] == 3523.12


def test_sync_trm_mocked(temp_db: Path, tmp_path: Path):
    """Prueba el flujo completo de sync_trm con respuesta simulada."""
    fake_api = [
        {"valor": "3500.00", "vigenciadesde": "2026-12-03T00:00:00.000"},
        {"valor": "3520.00", "vigenciadesde": "2026-12-04T00:00:00.000"},
    ]
    with patch("src.currency.fetch_trm_from_api", return_value=fake_api), \
         patch("src.currency.RAW_DIR", tmp_path):
        summary = sync_trm(db_path=temp_db)
        assert summary["downloaded"] == 2
        assert summary["inserted"] == 2
        assert (tmp_path / summary["raw_file"]).exists()

    stats = get_trm_stats(db_path=temp_db)
    assert stats["ma_20"] == 3510.0
    assert stats["observations"] == 2
