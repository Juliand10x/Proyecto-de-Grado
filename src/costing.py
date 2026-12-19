"""
Motor financiero de costos, tarifas dinámicas y TRM de quiebre (Fase 3).

Implementa:
1. Regímenes aduaneros DIAN por país de origen y tope USD ($200 FOB):
   - US_UNDER_200 (EE. UU. TLC <= $200 USD): 0% arancel + 0% IVA.
   - NON_US_UNDER_200 (China/otros <= $200 USD): 0% arancel + 19% IVA sobre CIF.
   - OVER_200 (> $200 USD cualquier origen): 10% arancel + 19% IVA sobre (CIF + Arancel).
2. Consulta y caché de comisiones oficiales (/sites/MCO/listing_prices) y costos de envío
   (/users/{id}/shipping_options/free) con respaldo en config.yaml.
3. Cálculo de utilidad neta, margen neto, TRM oficial de quiebre y comparativa
   Clásica vs Premium en estrategia orgánica sin Ads (ad_spend_rate = 0.0 por defecto).
4. Sincronización inicial de órdenes reales de Mercado Libre hacia la tabla orders.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml

from src.database import get_db_connection, init_db
from src.meli_client import MeliClient

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config.yaml"
RAW_DIR = ROOT_DIR / "data" / "raw"

logger = logging.getLogger("costing")


def load_costing_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """Carga parámetros financieros, logísticos y tributarios desde config.yaml."""
    path = config_path or CONFIG_PATH
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _save_raw_costing_json(prefix: str, payload: Any, raw_dir: Optional[Path] = None) -> Path:
    target = raw_dir or RAW_DIR
    target.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath = target / f"{prefix}_{ts}.json"
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return filepath


def compute_import_taxes_usd(
    price_usd: float,
    intl_shipping_usd: float = 0.0,
    origin_country: str = "US",
    sales_tax_rate: Optional[float] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Calcula costo puesto en USD (K) aplicando las reglas DIAN vigentes según origen y tope USD.
    """
    if price_usd <= 0:
        raise ValueError(f"price_usd debe ser > 0; recibido {price_usd}.")
    if intl_shipping_usd < 0:
        raise ValueError(f"intl_shipping_usd no puede ser negativo; recibido {intl_shipping_usd}.")

    cfg = config if config is not None else load_costing_config()
    taxes_cfg = cfg.get("taxes", {})
    threshold_usd = float(taxes_cfg.get("import_threshold_usd", 200.0))
    iva_rate = float(taxes_cfg.get("default_iva_rate", 0.19))
    over_tariff_rate = float(taxes_cfg.get("over_threshold_tariff_rate", taxes_cfg.get("default_tariff_rate", 0.10)))

    origin_norm = (origin_country or "US").strip().upper()
    is_us = origin_norm in ("US", "USA", "EEUU", "UNITED STATES")

    if sales_tax_rate is None:
        effective_sales_tax_rate = float(taxes_cfg.get("us_sales_tax_rate", 0.07)) if is_us else 0.0
    else:
        effective_sales_tax_rate = float(sales_tax_rate)

    sales_tax_usd = round(price_usd * effective_sales_tax_rate, 4)
    cif_usd = round(price_usd + sales_tax_usd + intl_shipping_usd, 4)

    if price_usd <= threshold_usd and is_us:
        regime = "US_UNDER_200"
        applied_tariff_rate = float(taxes_cfg.get("us_tlc_tariff_rate", 0.0))
        applied_iva_rate = 0.0
    elif price_usd <= threshold_usd:
        regime = "NON_US_UNDER_200"
        applied_tariff_rate = 0.0
        applied_iva_rate = iva_rate
    else:
        regime = "OVER_200"
        applied_tariff_rate = over_tariff_rate
        applied_iva_rate = iva_rate

    tariff_usd = round(cif_usd * applied_tariff_rate, 4)
    iva_usd = round((cif_usd + tariff_usd) * applied_iva_rate, 4)
    import_taxes_usd = round(tariff_usd + iva_usd, 4)
    total_landed_usd = round(cif_usd + import_taxes_usd, 4)

    return {
        "origin_country": origin_norm,
        "regime": regime,
        "price_usd": round(price_usd, 4),
        "sales_tax_rate": effective_sales_tax_rate,
        "sales_tax_usd": sales_tax_usd,
        "intl_shipping_usd": round(intl_shipping_usd, 4),
        "cif_usd": cif_usd,
        "tariff_rate": applied_tariff_rate,
        "iva_rate": applied_iva_rate,
        "tariff_usd": tariff_usd,
        "iva_usd": iva_usd,
        "import_taxes_usd": import_taxes_usd,
        "total_landed_usd": total_landed_usd,
    }


def _extract_fee_from_payload(quotes: List[Dict[str, Any]], listing_type_id: str) -> Optional[Dict[str, Any]]:
    for q in quotes:
        if q.get("listing_type_id") == listing_type_id:
            details = q.get("sale_fee_details") or {}
            pct = float(details.get("percentage_fee", 0.0) or 0.0)
            fixed = float(details.get("fixed_fee", 0.0) or 0.0)
            amount = float(q.get("sale_fee_amount", 0.0) or 0.0)
            return {
                "listing_type_id": listing_type_id,
                "listing_type_name": q.get("listing_type_name", listing_type_id),
                "percentage_fee": pct,
                "commission_rate": round(pct / 100.0, 6),
                "fixed_fee_cop": fixed,
                "sale_fee_amount_cop": amount,
            }
    return None


def get_meli_fee_quote(
    category_id: str,
    price_cop: float,
    listing_type_id: str = "gold_special",
    client: Optional[MeliClient] = None,
    db_path: Optional[Path] = None,
    config: Optional[Dict[str, Any]] = None,
    raw_dir: Optional[Path] = None,
    site_id: str = "MCO",
) -> Dict[str, Any]:
    """
    Obtiene comisión porcentual y cargo fijo aplicable para (categoría, precio, modalidad).
    Prioridad:
      1) Consulta API en vivo si se pasa `client` (y persiste en listing_fee_quotes + data/raw).
      2) Caché más cercana en SQLite (`listing_fee_quotes`).
      3) Respaldo configurado en `config.yaml`.
    """
    if price_cop <= 0:
        raise ValueError(f"price_cop debe ser > 0; recibido {price_cop}.")

    cat_norm = (category_id or "default").strip().upper()
    cfg = config if config is not None else load_costing_config()

    # 1. API en vivo cuando se suministra cliente autenticado
    if client is not None:
        resp = client.request(
            "GET",
            f"/sites/{site_id}/listing_prices",
            params={"price": price_cop, "category_id": cat_norm},
        )
        resp.raise_for_status()
        payload = resp.json()
        _save_raw_costing_json(f"costing_fees_{cat_norm}_{int(price_cop)}", payload, raw_dir=raw_dir)
        parsed = _extract_fee_from_payload(payload, listing_type_id)
        if parsed:
            if db_path is not None:
                init_db(db_path)
                now_dt = datetime.now(timezone.utc)
                conn = get_db_connection(db_path)
                try:
                    conn.execute(
                        """
                        INSERT INTO listing_fee_quotes (
                            category_id, price_cop, listing_type_id, listing_type_name,
                            percentage_fee, fixed_fee_cop, sale_fee_amount_cop,
                            captured_date, captured_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            cat_norm,
                            float(price_cop),
                            listing_type_id,
                            parsed["listing_type_name"],
                            parsed["percentage_fee"],
                            parsed["fixed_fee_cop"],
                            parsed["sale_fee_amount_cop"],
                            now_dt.strftime("%Y-%m-%d"),
                            now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        ),
                    )
                    conn.commit()
                finally:
                    conn.close()
            return {**parsed, "source": "api"}

    # 2. Caché en SQLite (mismo tipo de publicación y categoría; prioridad a precio más cercano)
    target_db = db_path
    if target_db is None:
        default_db = ROOT_DIR / "data" / "meli.db"
        if default_db.exists():
            target_db = default_db

    if target_db is not None and Path(target_db).exists():
        conn = get_db_connection(target_db)
        try:
            row = conn.execute(
                """
                SELECT percentage_fee, fixed_fee_cop, listing_type_name, price_cop
                FROM listing_fee_quotes
                WHERE category_id = ? AND listing_type_id = ?
                ORDER BY captured_date DESC, ABS(price_cop - ?) ASC
                LIMIT 1;
                """,
                (cat_norm, listing_type_id, float(price_cop)),
            ).fetchone()
            if row:
                pct = float(row["percentage_fee"])
                rate = round(pct / 100.0, 6)
                fixed = float(row["fixed_fee_cop"])
                return {
                    "listing_type_id": listing_type_id,
                    "listing_type_name": row["listing_type_name"] or listing_type_id,
                    "percentage_fee": pct,
                    "commission_rate": rate,
                    "fixed_fee_cop": fixed,
                    "sale_fee_amount_cop": round(price_cop * rate + fixed, 2),
                    "source": "db_cache",
                }
        finally:
            conn.close()

    # 3. Respaldo desde config.yaml
    meli_cfg = cfg.get("mercadolibre", {})
    rates = meli_cfg.get("commission_rates", {})
    base_rate = float(rates.get(cat_norm, rates.get("default", 0.155)))
    if listing_type_id == "gold_pro":
        delta = float(meli_cfg.get("premium_commission_delta", 0.03))
        rate = min(base_rate + delta, 0.99)
    else:
        rate = base_rate

    threshold = float(meli_cfg.get("fixed_fee_threshold_cop", 90000))
    fixed_cfg = float(meli_cfg.get("fixed_fee_cop", 0.0))
    fixed = fixed_cfg if price_cop < threshold else 0.0

    return {
        "listing_type_id": listing_type_id,
        "listing_type_name": "Premium" if listing_type_id == "gold_pro" else "Clásica",
        "percentage_fee": round(rate * 100.0, 4),
        "commission_rate": rate,
        "fixed_fee_cop": fixed,
        "sale_fee_amount_cop": round(price_cop * rate + fixed, 2),
        "source": "config_fallback",
    }


def get_meli_shipping_cost_cop(
    category_id: str,
    price_cop: float,
    listing_type_id: str = "gold_special",
    dimensions_cm_weight: Optional[str] = None,
    force_free_shipping: Optional[bool] = None,
    seller_id: Optional[str] = None,
    client: Optional[MeliClient] = None,
    config: Optional[Dict[str, Any]] = None,
    raw_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Estima o consulta oficialmente el costo de envío asumido por el vendedor en Mercado Envíos.
    Si se entrega `client` + `seller_id` + `dimensions_cm_weight` (ej. '21x13x5,575'),
    consulta /users/{seller_id}/shipping_options/free.
    """
    cfg = config if config is not None else load_costing_config()
    meli_cfg = cfg.get("mercadolibre", {})
    free_min = float(meli_cfg.get("free_shipping_min_cop", 60000))
    offers_free = force_free_shipping if force_free_shipping is not None else (price_cop >= free_min)

    if not offers_free:
        return {"shipping_cost_cop": 0.0, "free_shipping": False, "source": "buyer_pays"}

    if client is not None and seller_id and dimensions_cm_weight:
        resp = client.request(
            "GET",
            f"/users/{seller_id}/shipping_options/free",
            params={
                "currency_id": "COP",
                "listing_type_id": listing_type_id,
                "condition": "new",
                "category_id": category_id,
                "item_price": price_cop,
                "dimensions": dimensions_cm_weight,
                "verbose": "true",
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        _save_raw_costing_json(f"costing_ship_{category_id}_{int(price_cop)}", payload, raw_dir=raw_dir)
        all_country = (payload.get("coverage") or {}).get("all_country") or {}
        list_cost = all_country.get("list_cost")
        if list_cost is not None:
            return {
                "shipping_cost_cop": float(list_cost),
                "free_shipping": True,
                "billable_weight_g": all_country.get("billable_weight"),
                "source": "api",
            }

    default_ship = float(meli_cfg.get("default_shipping_cost_cop", 8500.0))
    return {"shipping_cost_cop": default_ship, "free_shipping": True, "source": "config_fallback"}


def calculate_profitability(
    target_price_cop: float,
    price_usd: float,
    official_trm: float,
    category_id: str = "MCO1694",
    origin_country: str = "US",
    intl_shipping_usd: float = 0.0,
    sales_tax_rate: Optional[float] = None,
    listing_type_id: str = "gold_special",
    meli_shipping_cop: Optional[float] = None,
    courier_cop: Optional[float] = None,
    weight_lb: float = 0.0,
    packaging_cop: Optional[float] = None,
    other_local_cop: float = 0.0,
    ad_spend_rate: Optional[float] = None,
    withholding_tax_rate: Optional[float] = None,
    provision_risk_rate: Optional[float] = None,
    card_fx_spread: Optional[float] = None,
    min_net_margin: Optional[float] = None,
    fee_quote: Optional[Dict[str, Any]] = None,
    client: Optional[MeliClient] = None,
    db_path: Optional[Path] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Calcula Landed Cost, utilidad neta, margen neto y TRM oficial de quiebre.

    Fórmula:
      U = P*(1 - c_meli - r_ret - c_ads - r_prov) - (fixed_fee + ship_meli) - (courier_cop + pack + other) - K*TRM_ef
      TRM_ef* = [ P*(1 - c_meli - r_ret - c_ads - r_prov - m_min) - F - O ] / K
      TRM* = TRM_ef* / (1 + spread)
    """
    if target_price_cop <= 0:
        raise ValueError(f"target_price_cop debe ser > 0; recibido {target_price_cop}.")
    if official_trm <= 0:
        raise ValueError(f"official_trm debe ser > 0; recibido {official_trm}.")

    cfg = config if config is not None else load_costing_config()
    fin_cfg = cfg.get("finance", {})
    log_cfg = cfg.get("logistics", {})

    spread = float(fin_cfg.get("card_fx_spread", 0.02)) if card_fx_spread is None else float(card_fx_spread)
    m_min = float(fin_cfg.get("min_net_margin", 0.20)) if min_net_margin is None else float(min_net_margin)
    r_ret = (
        float(fin_cfg.get("withholding_tax_rate", 0.01914))
        if withholding_tax_rate is None
        else float(withholding_tax_rate)
    )
    r_prov = float(fin_cfg.get("provision_risk_rate", 0.03)) if provision_risk_rate is None else float(provision_risk_rate)
    c_ads = float(fin_cfg.get("ad_spend_rate", 0.0)) if ad_spend_rate is None else float(ad_spend_rate)

    effective_trm = official_trm * (1.0 + spread)

    tax_breakdown = compute_import_taxes_usd(
        price_usd=price_usd,
        intl_shipping_usd=intl_shipping_usd,
        origin_country=origin_country,
        sales_tax_rate=sales_tax_rate,
        config=cfg,
    )
    k_usd = tax_breakdown["total_landed_usd"]

    fee_info = fee_quote or get_meli_fee_quote(
        category_id=category_id,
        price_cop=target_price_cop,
        listing_type_id=listing_type_id,
        client=client,
        db_path=db_path,
        config=cfg,
    )
    c_meli = float(fee_info["commission_rate"])
    fixed_fee_cop = float(fee_info["fixed_fee_cop"])

    if meli_shipping_cop is None:
        ship_info = get_meli_shipping_cost_cop(category_id, target_price_cop, listing_type_id=listing_type_id, config=cfg)
        ship_cop = float(ship_info["shipping_cost_cop"])
    else:
        ship_cop = float(meli_shipping_cop)

    if courier_cop is not None:
        local_courier_cop = float(courier_cop)
    elif weight_lb > 0:
        local_courier_cop = float(log_cfg.get("courier_rate_per_lb_cop", 18000)) * float(weight_lb)
    else:
        local_courier_cop = 0.0

    pack_cop = float(log_cfg.get("packaging_cost_cop", 3000)) if packaging_cop is None else float(packaging_cop)

    f_total_cop = fixed_fee_cop + ship_cop
    o_total_cop = local_courier_cop + pack_cop + float(other_local_cop)

    variable_rate = c_meli + r_ret + c_ads + r_prov
    meli_commission_cop = target_price_cop * c_meli
    withholding_tax_cop = target_price_cop * r_ret
    ads_cost_cop = target_price_cop * c_ads
    provision_cop = target_price_cop * r_prov

    usd_cost_cop = k_usd * effective_trm
    total_landed_cost_cop = usd_cost_cop + local_courier_cop
    total_cost_cop = target_price_cop * variable_rate + f_total_cop + o_total_cop + usd_cost_cop

    net_profit_cop = target_price_cop * (1.0 - variable_rate) - f_total_cop - o_total_cop - usd_cost_cop
    net_margin = net_profit_cop / target_price_cop

    # TRM de quiebre analítica (efectiva y oficial)
    numerator_cop = target_price_cop * (1.0 - variable_rate - m_min) - f_total_cop - o_total_cop
    break_even_effective_trm = numerator_cop / k_usd
    break_even_official_trm = break_even_effective_trm / (1.0 + spread)

    trm_headroom_cop = break_even_official_trm - official_trm
    is_viable = bool(net_margin >= m_min and break_even_official_trm >= official_trm and break_even_official_trm > 0)

    return {
        "category_id": category_id,
        "listing_type_id": listing_type_id,
        "target_price_cop": round(target_price_cop, 2),
        "official_trm": round(official_trm, 4),
        "effective_trm": round(effective_trm, 4),
        "card_fx_spread": spread,
        "min_net_margin": m_min,
        "tax_breakdown": tax_breakdown,
        "k_usd": round(k_usd, 4),
        "usd_cost_cop": round(usd_cost_cop, 2),
        "meli_commission_rate": c_meli,
        "meli_commission_cop": round(meli_commission_cop, 2),
        "fixed_fee_cop": round(fixed_fee_cop, 2),
        "meli_shipping_cop": round(ship_cop, 2),
        "courier_cop": round(local_courier_cop, 2),
        "packaging_cop": round(pack_cop, 2),
        "other_local_cop": round(other_local_cop, 2),
        "ad_spend_rate": c_ads,
        "ads_cost_cop": round(ads_cost_cop, 2),
        "withholding_tax_rate": r_ret,
        "withholding_tax_cop": round(withholding_tax_cop, 2),
        "provision_risk_rate": r_prov,
        "provision_cop": round(provision_cop, 2),
        "total_landed_cost_cop": round(total_landed_cost_cop, 2),
        "total_cost_cop": round(total_cost_cop, 2),
        "net_profit_cop": round(net_profit_cop, 2),
        "net_margin": round(net_margin, 6),
        "break_even_effective_trm": round(break_even_effective_trm, 2),
        "break_even_official_trm": round(break_even_official_trm, 2),
        "trm_headroom_cop": round(trm_headroom_cop, 2),
        "is_viable": is_viable,
        "fee_source": fee_info["source"],
    }


def compare_listing_scenarios(
    target_price_cop: float,
    price_usd: float,
    official_trm: float,
    category_id: str = "MCO1694",
    **kwargs: Any,
) -> Dict[str, Any]:
    """Compara rentabilidad orgánica en Clásica (gold_special) vs Premium (gold_pro)."""
    classic = calculate_profitability(
        target_price_cop=target_price_cop,
        price_usd=price_usd,
        official_trm=official_trm,
        category_id=category_id,
        listing_type_id="gold_special",
        **kwargs,
    )
    premium = calculate_profitability(
        target_price_cop=target_price_cop,
        price_usd=price_usd,
        official_trm=official_trm,
        category_id=category_id,
        listing_type_id="gold_pro",
        **kwargs,
    )
    best = classic if classic["net_profit_cop"] >= premium["net_profit_cop"] else premium
    return {
        "recommended_listing_type": best["listing_type_id"],
        "classic": classic,
        "premium": premium,
        "profit_difference_cop": round(classic["net_profit_cop"] - premium["net_profit_cop"], 2),
    }


def sync_meli_orders_to_db(
    client: Optional[MeliClient] = None,
    db_path: Optional[Path] = None,
    raw_dir: Optional[Path] = None,
    ignored_order_ids: Optional[List[str]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, int]:
    """
    Sincroniza órdenes reales pagadas del vendedor en Mercado Libre hacia la tabla `orders`
    para iniciar la calibración financiera (sin sobrescribir registros ya calibrados y
    omitiendo órdenes excluidas en config.yaml).
    """
    init_db(db_path)
    cfg = config if config is not None else load_costing_config()
    ignored_set = {
        str(oid)
        for oid in (
            ignored_order_ids
            if ignored_order_ids is not None
            else cfg.get("mercadolibre", {}).get("ignored_order_ids", [])
        )
    }

    meli = client or MeliClient(env_path=ROOT_DIR / ".env")
    me = meli.request("GET", "/users/me")
    me.raise_for_status()
    uid = me.json()["id"]

    orders_resp = meli.request("GET", "/orders/search", params={"seller": uid, "sort": "date_desc"})
    orders_resp.raise_for_status()
    orders_data = orders_resp.json()
    _save_raw_costing_json("costing_orders_search", orders_data, raw_dir=raw_dir)

    conn = get_db_connection(db_path)
    inserted = 0
    skipped = 0
    try:
        for order in orders_data.get("results", []):
            if order.get("status") != "paid":
                continue
            oid = str(order["id"])
            if oid in ignored_set:
                skipped += 1
                continue
            exists = conn.execute(
                "SELECT 1 FROM orders WHERE reference_code = ? LIMIT 1;",
                (oid,),
            ).fetchone()
            if exists:
                skipped += 1
                continue

            item = (order.get("order_items") or [{}])[0]
            title = (item.get("item") or {}).get("title") or f"Orden {oid}"
            sale_price = float(order.get("total_amount") or 0.0)
            sale_fee = float(item.get("sale_fee") or 0.0)
            sale_date = str(order.get("date_closed") or "")[:10]

            local_ship_cop = 0.0
            ship_id = (order.get("shipping") or {}).get("id")
            if ship_id:
                cost_resp = meli.request("GET", f"/shipments/{ship_id}/costs")
                if cost_resp.status_code == 200:
                    cost_json = cost_resp.json()
                    _save_raw_costing_json(f"costing_shipcost_{ship_id}", cost_json, raw_dir=raw_dir)
                    senders = cost_json.get("senders") or []
                    if senders:
                        local_ship_cop = float(senders[0].get("cost") or 0.0)

            conn.execute(
                """
                INSERT INTO orders (
                    reference_code, product_name, source, source_order_id,
                    purchase_date, purchase_price_usd, fx_rate_charged,
                    international_shipping_cop, import_taxes_cop, total_landed_cost_cop,
                    sale_platform, sale_date, sale_price_cop,
                    platform_fee_cop, local_shipping_cop, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    oid,
                    title,
                    "amazon",
                    None,
                    sale_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    "mercadolibre",
                    sale_date,
                    sale_price,
                    sale_fee,
                    local_ship_cop,
                    "Pendiente completar costo USD, TRM banco y flete internacional real para calibración.",
                ),
            )
            inserted += 1
        conn.commit()
    finally:
        conn.close()

    return {"fetched": len(orders_data.get("results", [])), "inserted": inserted, "skipped": skipped}
