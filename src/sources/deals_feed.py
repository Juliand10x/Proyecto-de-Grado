"""
Radar gratuito de ofertas multi-tienda vía RSS públicos (Fase 4).
Monitorea Slickdeals (Frontpage + Popdeals) y DealNews Computers para detectar
"gangazos" en Amazon US, B&H, Newegg, Woot, Walmart, Monoprice y otras tiendas
en sectores PC y no-PC (sin scraping evasivo ni bloqueos).
"""

import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"

DEFAULT_DEAL_FEEDS = {
    "slickdeals_frontpage": "https://slickdeals.net/newsearch.php?mode=frontpage&searcharea=deals&searchin=first&rss=1",
    "slickdeals_popdeals": "https://slickdeals.net/newsearch.php?mode=popdeals&searcharea=deals&searchin=first&rss=1",
    "dealnews_computers": "https://www.dealnews.com/c39/Computers/?rss=1",
}

NON_NEW_PATTERN = re.compile(r"\b(refurbished|refurb|used|pre-?owned|open[- ]box|renewed|reacondicionado)\b", re.I)
PRICE_PATTERN = re.compile(r"\$\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)")

STORE_HINTS = (
    ("amazon", "amazon_us"),
    ("walmart", "walmart"),
    ("bhphotovideo", "bhphoto"),
    ("b&h", "bhphoto"),
    ("newegg", "newegg"),
    ("woot", "woot"),
    ("monoprice", "monoprice"),
    ("ebay", "ebay_us"),
    ("best buy", "bestbuy"),
    ("aliexpress", "aliexpress_choice"),
    ("temu", "temu"),
)

TECH_HINTS = re.compile(r"\b(ssd|nvme|ram|ddr4|ddr5|ryzen|intel|monitor|usb-c|power bank|charger|laptop|gpu|rtx|mouse|keyboard|router|wifi|projector)\b", re.I)
NON_TECH_HINTS = re.compile(r"\b(shampoo|shaver|trimmer|tool|drill|milwaukee|dewalt|lego|perfume|backpack|lamp)\b", re.I)

logger = logging.getLogger("sources.deals_feed")


def _infer_store(title: str, link: str) -> str:
    combined = f"{title} {link}".lower()
    for token, store_key in STORE_HINTS:
        if token in combined:
            return store_key
    return "us_retail_deal"


def _infer_sector(title: str) -> str:
    if TECH_HINTS.search(title):
        return "tech_pc"
    if NON_TECH_HINTS.search(title):
        return "multi_sector"
    return "general"


def parse_rss_deals(xml_content: bytes, feed_name: str, max_price_usd: float = 200.0) -> List[Dict[str, Any]]:
    """Extrae ofertas nuevas con precio USD identificable desde XML RSS 2.0."""
    root = ET.fromstring(xml_content)
    deals: List[Dict[str, Any]] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        if not title or NON_NEW_PATTERN.search(title):
            continue

        prices = PRICE_PATTERN.findall(title)
        if not prices:
            continue
        try:
            price_usd = float(prices[0].replace(",", ""))
        except ValueError:
            continue
        if price_usd <= 0 or price_usd > max_price_usd:
            continue

        deals.append({
            "feed": feed_name,
            "title": title,
            "price_usd": price_usd,
            "store": _infer_store(title, link),
            "sector": _infer_sector(title),
            "url": link,
            "pub_date": pub_date,
        })
    return deals


def fetch_deals_radar(
    feeds: Optional[Dict[str, str]] = None,
    max_price_usd: float = 200.0,
    raw_dir: Optional[Path] = None,
    timeout: int = 12,
) -> List[Dict[str, Any]]:
    """Descarga feeds RSS públicos, guarda XML crudo (UTC) y consolida gangazos nuevos <= $200 USD."""
    target_raw = raw_dir or RAW_DIR
    target_raw.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "MeliArbitrageResearch/1.0 (+https://github.com/Juliand10x/Proyecto-de-Grado)"}

    all_deals: List[Dict[str, Any]] = []
    seen_titles = set()
    for name, url in (feeds or DEFAULT_DEAL_FEEDS).items():
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            resp.raise_for_status()
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            (target_raw / f"rss_{name}_{ts}.xml").write_bytes(resp.content)
            for deal in parse_rss_deals(resp.content, feed_name=name, max_price_usd=max_price_usd):
                key = deal["title"].lower()
                if key not in seen_titles:
                    seen_titles.add(key)
                    all_deals.append(deal)
        except Exception as exc:
            logger.warning(f"No se pudo leer feed RSS {name}: {exc}")

    return all_deals
