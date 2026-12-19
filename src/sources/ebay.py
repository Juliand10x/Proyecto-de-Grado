"""
Conector oficial para eBay Browse API (Fase 4).
Consulta únicamente productos nuevos (conditionIds:{1000}) a precio fijo
(buyingOptions:{FIXED_PRICE}) incluyendo tiendas oficiales como Newegg en eBay.
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
from dotenv import load_dotenv

from src.sources import upsert_source_product

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"

EBAY_TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
EBAY_BROWSE_SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
EBAY_SCOPE = "https://api.ebay.com/oauth/api_scope"

logger = logging.getLogger("sources.ebay")


def _save_raw_ebay(prefix: str, payload: Any, raw_dir: Optional[Path] = None) -> Path:
    target = raw_dir or RAW_DIR
    target.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath = target / f"{prefix}_{ts}.json"
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return filepath


class EbayClient:
    """Cliente oficial de eBay Browse API mediante Client Credentials Grant."""

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        timeout: int = 15,
    ):
        self.client_id = (client_id or os.getenv("EBAY_CLIENT_ID", "")).strip()
        self.client_secret = (client_secret or os.getenv("EBAY_CLIENT_SECRET", "")).strip()
        self.timeout = timeout
        self.access_token: str = ""
        self.session = requests.Session()

    def is_configured(self) -> bool:
        """Retorna True si hay credenciales de eBay configuradas en entorno."""
        return bool(self.client_id and self.client_secret)

    def authenticate(self) -> str:
        """Obtiene token OAuth 2.0 application token de eBay."""
        if not self.is_configured():
            raise RuntimeError(
                "Faltan EBAY_CLIENT_ID / EBAY_CLIENT_SECRET en .env para consultar eBay Browse API."
            )
        resp = self.session.post(
            EBAY_TOKEN_URL,
            auth=(self.client_id, self.client_secret),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "client_credentials", "scope": EBAY_SCOPE},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        self.access_token = data["access_token"]
        return self.access_token

    def search_new_products(
        self,
        query: str,
        limit: int = 10,
        min_price_usd: Optional[float] = None,
        raw_dir: Optional[Path] = None,
    ) -> List[Dict[str, Any]]:
        """
        Busca listados nuevos (conditionIds:{1000}) Buy-It-Now en eBay US.
        Retorna ofertas normalizadas y guarda el JSON crudo en data/raw/.
        """
        if not self.access_token:
            self.authenticate()

        filters = ["conditionIds:{1000}", "buyingOptions:{FIXED_PRICE}", "itemLocationCountry:US"]
        if min_price_usd is not None and min_price_usd > 0:
            filters.append(f"price:[{min_price_usd}..],priceCurrency:USD")

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
            "Accept": "application/json",
        }
        params = {
            "q": query,
            "limit": limit,
            "sort": "price",
            "filter": ",".join(filters),
        }
        resp = self.session.get(EBAY_BROWSE_SEARCH_URL, headers=headers, params=params, timeout=self.timeout)
        if resp.status_code == 401:
            self.authenticate()
            headers["Authorization"] = f"Bearer {self.access_token}"
            resp = self.session.get(EBAY_BROWSE_SEARCH_URL, headers=headers, params=params, timeout=self.timeout)
        resp.raise_for_status()
        payload = resp.json()
        _save_raw_ebay("ebay_browse_search", payload, raw_dir=raw_dir)

        offers: List[Dict[str, Any]] = []
        for item in payload.get("itemSummaries", []):
            cond = (item.get("condition") or "").lower()
            cond_id = str(item.get("conditionId") or "")
            if cond_id and cond_id != "1000":
                continue
            if cond and "new" not in cond:
                continue

            price_obj = item.get("price") or {}
            if price_obj.get("currency") != "USD":
                continue
            price_val = float(price_obj.get("value") or 0.0)
            if price_val <= 0:
                continue

            ship_cost = 0.0
            ship_opts = item.get("shippingOptions") or []
            if ship_opts:
                sc = (ship_opts[0].get("shippingCost") or {}).get("value")
                if sc is not None:
                    ship_cost = float(sc)

            seller_info = item.get("seller") or {}
            offers.append({
                "source": "ebay_us",
                "source_id": str(item["itemId"]),
                "title": item.get("title", ""),
                "origin_country": "US",
                "condition": "new",
                "current_price_usd": price_val,
                "shipping_usd": ship_cost,
                "url": item.get("itemWebUrl", ""),
                "specs_json": {
                    "seller": seller_info.get("username"),
                    "feedback_pct": seller_info.get("feedbackPercentage"),
                    "query": query,
                },
            })
        return offers


def fetch_and_store_ebay_offer(
    query: str,
    part_number: Optional[str] = None,
    category_hint: Optional[str] = None,
    client: Optional[EbayClient] = None,
    db_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Consulta eBay Browse API para un producto y guarda la mejor oferta nueva en source_products."""
    ebay = client or EbayClient()
    if not ebay.is_configured():
        logger.info("eBay Browse API no configurada en .env (EBAY_CLIENT_ID / EBAY_CLIENT_SECRET).")
        return None

    offers = ebay.search_new_products(query=query, limit=10, raw_dir=raw_dir)
    if not offers:
        return None

    best = min(offers, key=lambda x: x["current_price_usd"] + x["shipping_usd"])
    if part_number:
        best["part_number"] = part_number
    if category_hint:
        best["category_hint"] = category_hint
    sp_id = upsert_source_product(best, db_path=db_path)
    best["id"] = sp_id
    return best
