"""
Pruebas unitarias para el motor de Fichas de Oportunidad Fase 4 (src/opportunities.py).
"""

from pathlib import Path
import pytest

from src.database import get_db_connection, init_db
from src.opportunities import (
    generate_opportunities,
    update_opportunity_status,
    write_opportunities_report,
)
from src.reference_prices import add_reference_price
from src.sources import upsert_source_product


def _seed_opportunity_db(db_path: Path) -> None:
    init_db(db_path)
    conn = get_db_connection(db_path)
    conn.execute(
        """
        INSERT INTO fx_rates (date, official_rate, effective_rate, source, created_at)
        VALUES ('2026-12-19', 3445.69, 3514.6038, 'datos.gov.co', '2026-12-19T02:00:00Z');
        """
    )
    conn.commit()
    conn.close()

    # 1. Producto viable con alta demanda (Amazon US <= $200 TLC)
    add_reference_price(
        {
            "product_key": "ssd-crucial-p3-plus-1tb",
            "title": "SSD Crucial P3 Plus 1TB",
            "category_id": "MCO430796",
            "observed_price_cop": 1329900,
            "min_competitor_price_cop": 1329900,
            "is_full": False,
            "sold_badge_min": 1000,
            "observed_date": "2026-12-05",
        },
        db_path=db_path,
    )
    sp_us = upsert_source_product(
        {
            "source": "amazon_us",
            "source_id": "B0BYN8K1M2",
            "title": "Crucial P3 Plus 1TB",
            "origin_country": "US",
            "condition": "new",
            "category_hint": "MCO430796",
            "current_price_usd": 140.0,
            "shipping_usd": 0.0,
        },
        db_path=db_path,
    )

    # 2. Producto multi-sector China (+19% IVA)
    add_reference_price(
        {
            "product_key": "shaver-vgr-v332",
            "title": "Afeitadora VGR V-332",
            "category_id": "MCO1246",
            "observed_price_cop": 79900,
            "min_competitor_price_cop": 79900,
            "is_full": False,
            "sold_badge_min": 50,
            "observed_date": "2026-12-19",
        },
        db_path=db_path,
    )
    sp_cn = upsert_source_product(
        {
            "source": "temu",
            "source_id": "TEMU-VGR-V332",
            "title": "VGR V-332",
            "origin_country": "CN",
            "condition": "new",
            "category_hint": "MCO1246",
            "current_price_usd": 10.0,
            "shipping_usd": 0.0,
            "specs_json": {"weight_lb": 0.5},
        },
        db_path=db_path,
    )

    conn = get_db_connection(db_path)
    conn.execute(
        """
        INSERT INTO product_matches (reference_product_key, source_product_id, curation_status, created_at)
        VALUES ('ssd-crucial-p3-plus-1tb', ?, 'approved', '2026-12-19T19:00:00Z'),
               ('shaver-vgr-v332', ?, 'approved', '2026-12-19T19:00:00Z');
        """,
        (sp_us, sp_cn),
    )
    conn.commit()
    conn.close()


def test_generate_opportunities_and_approval_flow(tmp_path: Path):
    """Genera fichas, aplica DIAN por origen y permite aprobar/rechazar sin duplicar."""
    db_path = tmp_path / "opp.db"
    _seed_opportunity_db(db_path)

    fichas = generate_opportunities(db_path=db_path, persist=True)
    assert len(fichas) == 2

    crucial = next(f for f in fichas if f["product_key"] == "ssd-crucial-p3-plus-1tb")
    assert crucial["tax_regime"] == "US_UNDER_200"
    assert crucial["verdict"] == "COMPRAR_ARBITRAJE"
    assert crucial["net_margin"] > 0.20

    shaver = next(f for f in fichas if f["product_key"] == "shaver-vgr-v332")
    assert shaver["tax_regime"] == "NON_US_UNDER_200"
    assert shaver["k_usd"] == pytest.approx(11.9, abs=0.01)

    # Aprobar oportunidad y escribir reporte Markdown sin RSS en prueba offline
    assert update_opportunity_status(crucial["opportunity_id"], "approved", db_path=db_path) is True
    rep = write_opportunities_report(db_path=db_path, reports_dir=tmp_path / "reports", include_rss_deals=False)
    assert rep["fichas_count"] == 2
    assert (tmp_path / "reports" / "oportunidades_actuales.md").exists()
