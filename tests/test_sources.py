"""
Pruebas unitarias para los conectores de proveedores Fase 4 (src/sources/).
Verifica validación estricta 'new', guardrails de Temu, cliente eBay Browse API,
parser RSS de gangazos y carga de watchlist + matches.
"""

from pathlib import Path
from unittest.mock import MagicMock
import pytest

from src.database import get_db_connection, init_db
from src.reference_prices import add_reference_price
from src.sources import upsert_source_product, validate_supplier_offer
from src.sources.amazon_watchlist import import_matches_csv, import_watchlist_csv
from src.sources.deals_feed import parse_rss_deals
from src.sources.ebay import EbayClient, fetch_and_store_ebay_offer


def test_validate_rejects_used_and_temu_critical_pc():
    """Bloquea productos usados/reacondicionados y categorías críticas de PC en Temu."""
    with pytest.raises(ValueError, match="nuevos"):
        validate_supplier_offer({
            "source": "ebay_us",
            "source_id": "123",
            "title": "SSD Usado",
            "condition": "refurbished",
            "current_price_usd": 50.0,
        })

    # Temu bloqueado para RAM (MCO1694) y SSD (MCO430796)
    with pytest.raises(ValueError, match="bloqueado"):
        validate_supplier_offer({
            "source": "temu",
            "source_id": "T-RAM-1",
            "title": "RAM 16GB Temu",
            "condition": "new",
            "category_hint": "MCO1694",
            "current_price_usd": 20.0,
        })

    # Temu sí permitido para Belleza no crítico (MCO1246) y asigna CN
    ok = validate_supplier_offer({
        "source": "temu",
        "source_id": "T-SHAVER-1",
        "title": "Afeitadora VGR V-332",
        "condition": "new",
        "category_hint": "MCO1246",
        "current_price_usd": 10.0,
    })
    assert ok["origin_country"] == "CN"
    assert ok["condition"] == "new"


def test_ebay_browse_api_new_only_and_store(tmp_path: Path):
    """Filtra únicamente condición NEW y guarda la oferta más barata en source_products."""
    db_path = tmp_path / "ebay.db"
    raw_dir = tmp_path / "raw"
    init_db(db_path)

    client = EbayClient(client_id="fake_id", client_secret="fake_secret")
    token_resp = MagicMock()
    token_resp.status_code = 200
    token_resp.json.return_value = {"access_token": "tok_ebay_123"}
    token_resp.raise_for_status.return_value = None

    search_resp = MagicMock()
    search_resp.status_code = 200
    search_resp.json.return_value = {
        "itemSummaries": [
            {
                "itemId": "v1|used|0",
                "title": "Used RAM",
                "condition": "Used",
                "conditionId": "3000",
                "price": {"value": "19.99", "currency": "USD"},
            },
            {
                "itemId": "v1|new1|0",
                "title": "Kingston Fury Beast 16GB New",
                "condition": "New",
                "conditionId": "1000",
                "price": {"value": "42.50", "currency": "USD"},
                "shippingOptions": [{"shippingCost": {"value": "0.00"}}],
                "itemWebUrl": "https://www.ebay.com/itm/111",
                "seller": {"username": "newegg", "feedbackPercentage": "99.5"},
            },
        ]
    }
    search_resp.raise_for_status.return_value = None

    client.session.post = MagicMock(return_value=token_resp)
    client.session.get = MagicMock(return_value=search_resp)

    stored = fetch_and_store_ebay_offer(
        query="KF432C16BB1/16WP",
        part_number="KF432C16BB1/16WP",
        category_hint="MCO1694",
        client=client,
        db_path=db_path,
        raw_dir=raw_dir,
    )
    assert stored is not None
    assert stored["source"] == "ebay_us"
    assert stored["current_price_usd"] == 42.50


def test_ebay_unconfigured_returns_none():
    """Si no hay credenciales eBay en .env, retorna None sin lanzar excepción."""
    client = EbayClient(client_id="", client_secret="")
    assert client.is_configured() is False
    assert fetch_and_store_ebay_offer("SSD", client=client) is None


def test_parse_rss_deals_filters_refurbished_and_over_200():
    """El parser RSS descarta usados/reacondicionados y ofertas > $200 USD."""
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Refurbished Apple iPad $120 + Free Shipping</title>
        <link>https://slickdeals.net/f/1</link>
      </item>
      <item>
        <title>Apple MacBook Pro $1999 at Amazon</title>
        <link>https://slickdeals.net/f/2</link>
      </item>
      <item>
        <title>TALIX 20000mAh 140W USB-C Power Bank $35 at Amazon + Free S&amp;H</title>
        <link>https://slickdeals.net/f/3</link>
      </item>
      <item>
        <title>Batiste Dry Shampoo 2-Pack $2.50 at Walmart</title>
        <link>https://slickdeals.net/f/4</link>
      </item>
    </channel></rss>"""

    deals = parse_rss_deals(xml, feed_name="slickdeals_frontpage", max_price_usd=200.0)
    assert len(deals) == 2
    assert deals[0]["store"] == "amazon_us"
    assert deals[0]["price_usd"] == 35.0
    assert deals[0]["sector"] == "tech_pc"
    assert deals[1]["store"] == "walmart"
    assert deals[1]["sector"] == "multi_sector"


def test_import_watchlist_and_matches_csv(tmp_path: Path):
    """Importa watchlist y matches curados hacia source_products y product_matches."""
    db_path = tmp_path / "wl.db"
    init_db(db_path)

    add_reference_price(
        {
            "product_key": "ssd-crucial-p3-plus-1tb",
            "title": "SSD Crucial P3 Plus 1TB",
            "category_id": "MCO430796",
            "observed_price_cop": 1329900,
            "sold_badge_min": 1000,
            "observed_date": "2026-12-05",
        },
        db_path=db_path,
    )

    wl_csv = tmp_path / "watchlist.csv"
    wl_csv.write_text(
        "source,source_id,title,brand,model,part_number,origin_country,condition,category_hint,current_price_usd,shipping_usd,weight_lb,url\n"
        "amazon_us,B0BYN8K1M2,Crucial P3 Plus 1TB,Crucial,P3 Plus,CT1000P3PSSD8,US,new,MCO430796,140.0,0.0,0.0,https://amazon.com/dp/B0B25LZGGW\n"
        "temu,BAD-RAM,RAM Temu Peligrosa,NoBrand,X,X,CN,new,MCO1694,15.0,0.0,0.2,https://temu.com/x\n",
        encoding="utf-8",
    )
    wl_res = import_watchlist_csv(csv_path=wl_csv, db_path=db_path, raw_dir=tmp_path / "raw")
    assert wl_res["upserted"] == 1
    assert len(wl_res["rejected"]) == 1

    m_csv = tmp_path / "matches.csv"
    m_csv.write_text(
        "reference_product_key,source,source_id,curation_status,curated_by,notes\n"
        "ssd-crucial-p3-plus-1tb,amazon_us,B0BYN8K1M2,approved,julian,Match exacto\n",
        encoding="utf-8",
    )
    m_res = import_matches_csv(csv_path=m_csv, db_path=db_path)
    assert m_res["upserted"] == 1

    conn = get_db_connection(db_path)
    cnt = conn.execute("SELECT COUNT(*) FROM product_matches WHERE curation_status='approved'").fetchone()[0]
    conn.close()
    assert cnt == 1
