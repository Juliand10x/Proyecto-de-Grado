"""
Pruebas unitarias obligatorias (Regla 5) para el motor financiero src/costing.py.
Verifica regímenes DIAN, consultas/caché de tarifas y envíos, utilidad, margen
y consistencia matemática exacta de la TRM de quiebre.
"""

from pathlib import Path
from unittest.mock import MagicMock
import pytest

from src.costing import (
    calculate_profitability,
    compare_listing_scenarios,
    compute_import_taxes_usd,
    get_meli_fee_quote,
    get_meli_shipping_cost_cop,
    sync_meli_orders_to_db,
)
from src.database import get_db_connection, init_db


def _mock_resp(payload, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


def test_dian_three_regimes_and_validation():
    """Verifica US <= $200 (0%), China <= $200 (19% IVA) y > $200 (10% + 19%)."""
    # 1. EE. UU. <= $200 (TLC) sin sales tax explícito
    us = compute_import_taxes_usd(price_usd=100.0, intl_shipping_usd=10.0, origin_country="US", sales_tax_rate=0.0)
    assert us["regime"] == "US_UNDER_200"
    assert us["import_taxes_usd"] == 0.0
    assert us["total_landed_usd"] == 110.0

    # 2. China <= $200 paga 19% IVA sobre CIF
    cn = compute_import_taxes_usd(price_usd=100.0, intl_shipping_usd=10.0, origin_country="CN", sales_tax_rate=0.0)
    assert cn["regime"] == "NON_US_UNDER_200"
    assert cn["tariff_usd"] == 0.0
    assert cn["iva_usd"] == pytest.approx(20.9, abs=1e-4)
    assert cn["total_landed_usd"] == pytest.approx(130.9, abs=1e-4)

    # 3. EE. UU. > $200 paga 10% arancel + 19% IVA sobre (CIF + Arancel)
    over = compute_import_taxes_usd(price_usd=250.0, intl_shipping_usd=20.0, origin_country="US", sales_tax_rate=0.0)
    assert over["regime"] == "OVER_200"
    assert over["tariff_usd"] == pytest.approx(27.0, abs=1e-4)  # 10% de 270
    assert over["iva_usd"] == pytest.approx(56.43, abs=1e-4)    # 19% de 297
    assert over["total_landed_usd"] == pytest.approx(353.43, abs=1e-4)

    with pytest.raises(ValueError, match="price_usd"):
        compute_import_taxes_usd(price_usd=0.0)


def test_fee_quote_priority_api_db_and_fallback(tmp_path: Path):
    """Prioriza API -> caché SQLite -> respaldo multi-sector en config.yaml."""
    db_path = tmp_path / "costing_fees.db"
    raw_dir = tmp_path / "raw"
    init_db(db_path)

    client = MagicMock()
    client.request.return_value = _mock_resp([
        {
            "listing_type_id": "gold_special",
            "listing_type_name": "Clásica",
            "sale_fee_amount": 24750,
            "sale_fee_details": {"percentage_fee": 16.5, "fixed_fee": 0},
        },
        {
            "listing_type_id": "gold_pro",
            "listing_type_name": "Premium",
            "sale_fee_amount": 29250,
            "sale_fee_details": {"percentage_fee": 19.5, "fixed_fee": 0},
        },
    ])

    # 1. API en vivo guarda en DB
    api_fee = get_meli_fee_quote("MCO1246", 150000, "gold_special", client=client, db_path=db_path, raw_dir=raw_dir)
    assert api_fee["source"] == "api"
    assert api_fee["commission_rate"] == pytest.approx(0.165)

    # 2. Sin client, lee desde caché SQLite
    cached_fee = get_meli_fee_quote("MCO1246", 150000, "gold_special", client=None, db_path=db_path)
    assert cached_fee["source"] == "db_cache"
    assert cached_fee["commission_rate"] == pytest.approx(0.165)

    # 3. Categoría no cacheada cae a respaldo multi-sector config.yaml
    fallback_mon = get_meli_fee_quote("MCO1656", 950000, "gold_special", db_path=db_path)
    assert fallback_mon["source"] == "config_fallback"
    assert fallback_mon["commission_rate"] == pytest.approx(0.125)

    fallback_tools = get_meli_fee_quote("MCO175794", 150000, "gold_pro", db_path=db_path)
    assert fallback_tools["commission_rate"] == pytest.approx(0.17)


def test_shipping_cost_buyer_vs_api(tmp_path: Path):
    """Si está debajo del mínimo paga comprador ($0), si no consulta API o usa respaldo."""
    buyer = get_meli_shipping_cost_cop("MCO1246", 45000)
    assert buyer["shipping_cost_cop"] == 0.0
    assert buyer["free_shipping"] is False

    client = MagicMock()
    client.request.return_value = _mock_resp({
        "coverage": {"all_country": {"list_cost": 8200, "billable_weight": 575}}
    })
    api_ship = get_meli_shipping_cost_cop(
        "MCO1694",
        250000,
        dimensions_cm_weight="21x13x5,575",
        seller_id="1460105780",
        client=client,
        raw_dir=tmp_path,
    )
    assert api_ship["source"] == "api"
    assert api_ship["shipping_cost_cop"] == 8200.0


def test_profitability_and_break_even_trm_mathematical_invariant(tmp_path: Path):
    """
    Al evaluar el producto exactamente en su TRM oficial de quiebre calculada,
    el margen neto resultante debe ser igual al min_net_margin configurado.
    """
    db_path = tmp_path / "empty_cache.db"
    init_db(db_path)

    res = calculate_profitability(
        target_price_cop=700000.0,
        price_usd=100.0,
        official_trm=3500.0,
        category_id="MCO1694",          # 15.5% Clásica
        origin_country="US",
        intl_shipping_usd=0.0,
        sales_tax_rate=0.0,             # K = $100 USD exactos
        meli_shipping_cop=8200.0,
        courier_cop=18000.0,
        packaging_cop=3000.0,
        ad_spend_rate=0.0,              # Orgánico sin Ads
        withholding_tax_rate=0.015,     # 1.5% ReteFuente verificada
        provision_risk_rate=0.03,
        card_fx_spread=0.02,
        min_net_margin=0.20,
        db_path=db_path,
    )

    # Verificación manual:
    # Ingresos tras tasa variable (15.5% + 1.5% + 0% + 3% = 20.0%): 700000 * 0.80 = 560,000
    # F + O = 8200 + (18000 + 3000) = 29,200
    # USD*TRM_ef = 100 * 3500 * 1.02 = 357,000
    # Utilidad = 560,000 - 29,200 - 357,000 = 173,800 (margen 24.8286%)
    assert res["net_profit_cop"] == pytest.approx(173800.0, abs=1.0)
    assert res["net_margin"] == pytest.approx(173800.0 / 700000.0, abs=1e-5)
    assert res["is_viable"] is True
    assert res["ads_cost_cop"] == 0.0
    assert res["withholding_tax_cop"] == pytest.approx(10500.0, abs=1.0)

    # Invariante exacto: si la TRM sube hasta break_even_official_trm, net_margin == 0.20
    at_breakeven = calculate_profitability(
        target_price_cop=700000.0,
        price_usd=100.0,
        official_trm=res["break_even_official_trm"],
        category_id="MCO1694",
        origin_country="US",
        intl_shipping_usd=0.0,
        sales_tax_rate=0.0,
        meli_shipping_cop=8200.0,
        courier_cop=18000.0,
        packaging_cop=3000.0,
        ad_spend_rate=0.0,
        withholding_tax_rate=0.015,
        provision_risk_rate=0.03,
        card_fx_spread=0.02,
        min_net_margin=0.20,
        db_path=db_path,
    )
    assert at_breakeven["net_margin"] == pytest.approx(0.20, abs=1e-4)


def test_compare_classic_vs_premium(tmp_path: Path):
    """Compara Clásica vs Premium mostrando ventaja orgánica de comisión menor."""
    db_path = tmp_path / "comp.db"
    init_db(db_path)

    comp = compare_listing_scenarios(
        target_price_cop=500000.0,
        price_usd=80.0,
        official_trm=3500.0,
        category_id="MCO1694",
        sales_tax_rate=0.0,
        db_path=db_path,
    )
    assert comp["recommended_listing_type"] == "gold_special"
    assert comp["profit_difference_cop"] == pytest.approx(15000.0, abs=1.0)


def test_sync_meli_orders_to_db_idempotent(tmp_path: Path):
    """Importa órdenes pagadas de Meli hacia `orders` sin duplicar en corridas repetidas."""
    db_path = tmp_path / "orders.db"
    raw_dir = tmp_path / "raw"
    init_db(db_path)

    client = MagicMock()
    client.request.side_effect = [
        _mock_resp({"id": 1460105780}),
        _mock_resp({
            "results": [
                {
                    "id": 2000019815507410,
                    "status": "paid",
                    "date_closed": "2026-11-27T09:03:50.000-04:00",
                    "total_amount": 851314,
                    "order_items": [{"item": {"title": "RAM Puskill 32GB"}, "sale_fee": 131954}],
                    "shipping": {"id": 48649287126},
                }
            ]
        }),
        _mock_resp({"senders": [{"cost": 8200}]}),
        # Segunda corrida
        _mock_resp({"id": 1460105780}),
        _mock_resp({
            "results": [
                {
                    "id": 2000019815507410,
                    "status": "paid",
                    "date_closed": "2026-11-27T09:03:50.000-04:00",
                    "total_amount": 851314,
                    "order_items": [{"item": {"title": "RAM Puskill 32GB"}, "sale_fee": 131954}],
                    "shipping": {"id": 48649287126},
                }
            ]
        }),
    ]

    first = sync_meli_orders_to_db(client=client, db_path=db_path, raw_dir=raw_dir)
    second = sync_meli_orders_to_db(client=client, db_path=db_path, raw_dir=raw_dir)

    assert first == {"fetched": 1, "inserted": 1, "skipped": 0}
    assert second == {"fetched": 1, "inserted": 0, "skipped": 1}

    conn = get_db_connection(db_path)
    row = conn.execute("SELECT * FROM orders WHERE reference_code = '2000019815507410'").fetchone()
    conn.close()
    assert row["sale_price_cop"] == 851314.0
    assert row["platform_fee_cop"] == 131954.0
    assert row["local_shipping_cop"] == 8200.0


def test_sync_meli_orders_skips_ignored_orders(tmp_path: Path):
    """Omite órdenes marcadas como anómalas en ignored_order_ids (ej. compras por error)."""
    db_path = tmp_path / "ignored.db"
    init_db(db_path)

    client = MagicMock()
    client.request.side_effect = [
        _mock_resp({"id": 1460105780}),
        _mock_resp({
            "results": [
                {
                    "id": 2000020102154810,
                    "status": "paid",
                    "date_closed": "2026-12-09T15:12:32.000-04:00",
                    "total_amount": 58435,
                    "order_items": [{"item": {"title": "Intercomunicador Moto"}, "sale_fee": 8765}],
                }
            ]
        }),
    ]

    res = sync_meli_orders_to_db(
        client=client,
        db_path=db_path,
        raw_dir=tmp_path / "raw",
        ignored_order_ids=["2000020102154810"],
    )
    assert res == {"fetched": 1, "inserted": 0, "skipped": 1}
