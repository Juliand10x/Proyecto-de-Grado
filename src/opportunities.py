"""
Motor de generación de Fichas de Oportunidad (Fase 4).
Cruza:
1. Ofertas internacionales multi-proveedor (source_products) emparejadas en product_matches.
2. Precios de referencia locales y señales orgánicas de demanda (reference_prices + signals_report).
3. Calculadora financiera calibrada (src/costing.py) con regímenes DIAN, tarifas Meli y TRM oficial (fx_rates).
4. Radar en vivo de gangazos multi-sector vía RSS (Slickdeals / DealNews).
"""

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.costing import calculate_profitability, load_costing_config
from src.database import get_db_connection, init_db
from src.signals_report import _compute_organic_score, summarize_category_saturation
from src.sources.deals_feed import fetch_deals_radar

ROOT_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT_DIR / "reports"

logger = logging.getLogger("opportunities")


def _get_latest_official_trm(db_path: Optional[Path] = None) -> Dict[str, Any]:
    conn = get_db_connection(db_path)
    try:
        row = conn.execute(
            "SELECT date, official_rate, effective_rate FROM fx_rates ORDER BY date DESC LIMIT 1;"
        ).fetchone()
    finally:
        conn.close()
    if not row:
        raise RuntimeError("No hay registros de TRM en fx_rates. Ejecuta src.currency.sync_trm primero.")
    return dict(row)


def _classify_opportunity(
    calc: Dict[str, Any],
    sold_badge_min: Optional[int],
    is_best_seller: int,
    sales_tax_rate: float,
    weight_lb: float,
    origin_country: str,
) -> Dict[str, str]:
    margin = calc["net_margin"]
    min_margin = calc["min_net_margin"]
    headroom = calc["trm_headroom_cop"]
    has_demand = bool((sold_badge_min or 0) >= 25 or is_best_seller)

    if margin >= min_margin and headroom >= 0:
        verdict = "COMPRAR_ARBITRAJE" if has_demand else "VALIDAR_DEMANDA"
    elif margin >= 0.10 or headroom >= -450.0:
        verdict = "VIGILAR_TRM_O_DESCUENTO"
    else:
        verdict = "NO_VIABLE"

    # Confianza según trazabilidad de costos y demanda real
    if has_demand and (origin_country == "US" or calc["tax_breakdown"]["iva_rate"] > 0) and weight_lb >= 0:
        confidence = "ALTA" if (calc["fee_source"] != "config_fallback" and sales_tax_rate >= 0) else "MEDIA"
    elif has_demand or (sold_badge_min or 0) > 0:
        confidence = "MEDIA"
    else:
        confidence = "BAJA"

    return {"verdict": verdict, "confidence": confidence}


def generate_opportunities(
    db_path: Optional[Path] = None,
    config_path: Optional[Path] = None,
    official_trm: Optional[float] = None,
    persist: bool = True,
) -> List[Dict[str, Any]]:
    """
    Evalúa todas las parejas aprobadas en `product_matches` y retorna las Fichas de Oportunidad
    ordenadas por viabilidad, margen neto y tracción orgánica sin Ads.
    """
    init_db(db_path)
    cfg = load_costing_config(config_path)
    trm_info = (
        {"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "official_rate": float(official_trm)}
        if official_trm is not None
        else _get_latest_official_trm(db_path)
    )
    trm_val = float(trm_info["official_rate"])

    cat_totals = {c["category_id"]: int(c["latest_total_items"] or 0) for c in summarize_category_saturation(db_path)}

    conn = get_db_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                pm.id AS match_id,
                pm.reference_product_key,
                pm.notes AS match_notes,
                sp.source,
                sp.source_id,
                sp.title AS source_title,
                sp.part_number AS source_part_number,
                sp.origin_country,
                sp.condition AS source_condition,
                sp.specs_json,
                sp.current_price_usd,
                sp.shipping_usd,
                sp.url AS source_url,
                rp.title AS ml_title,
                rp.category_id,
                rp.ml_url,
                rp.observed_price_cop,
                rp.min_competitor_price_cop,
                rp.is_full,
                rp.sold_badge_min,
                rp.is_best_seller,
                rp.competitor_uses_ads,
                rp.source_note,
                rp.observed_date
            FROM product_matches pm
            INNER JOIN source_products sp ON sp.id = pm.source_product_id
            INNER JOIN (
                SELECT r1.*
                FROM reference_prices r1
                INNER JOIN (
                    SELECT product_key, MAX(id) AS max_id
                    FROM reference_prices
                    GROUP BY product_key
                ) r2 ON r1.id = r2.max_id
            ) rp ON rp.product_key = pm.reference_product_key
            WHERE pm.curation_status = 'approved'
              AND sp.condition = 'new'
              AND sp.current_price_usd > 0;
            """
        ).fetchall()

        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        fichas: List[Dict[str, Any]] = []

        for row in rows:
            r = dict(row)
            specs = {}
            if r.get("specs_json"):
                try:
                    specs = json.loads(r["specs_json"])
                except Exception:
                    specs = {}
            weight_lb = float(specs.get("weight_lb") or 0.0)

            # Precio objetivo conservador: menor competidor nuevo observado (o precio líder si no difiere)
            target_price = float(r.get("min_competitor_price_cop") or r["observed_price_cop"])
            leader_price = float(r["observed_price_cop"])

            # Si es Amazon Direct US >= $35 USD y weight_lb == 0, envío internacional directo gratis ($0 tax US)
            origin = (r.get("origin_country") or "US").upper()
            price_usd = float(r["current_price_usd"])
            ship_usd = float(r.get("shipping_usd") or 0.0)
            direct_amazon = r["source"] == "amazon_us" and weight_lb == 0.0 and price_usd >= 35.0
            sales_tax_rate = 0.0 if (direct_amazon or origin != "US") else float(cfg.get("taxes", {}).get("us_sales_tax_rate", 0.07))

            calc = calculate_profitability(
                target_price_cop=target_price,
                price_usd=price_usd,
                official_trm=trm_val,
                category_id=r["category_id"],
                origin_country=origin,
                intl_shipping_usd=ship_usd,
                sales_tax_rate=sales_tax_rate,
                listing_type_id="gold_special",
                weight_lb=weight_lb,
                ad_spend_rate=0.0,
                db_path=db_path,
                config=cfg,
            )

            org = _compute_organic_score(r, cat_totals)
            clf = _classify_opportunity(
                calc=calc,
                sold_badge_min=r.get("sold_badge_min"),
                is_best_seller=int(r.get("is_best_seller") or 0),
                sales_tax_rate=sales_tax_rate,
                weight_lb=weight_lb,
                origin_country=origin,
            )

            ficha = {
                "match_id": r["match_id"],
                "product_key": r["reference_product_key"],
                "ml_title": r["ml_title"],
                "category_id": r["category_id"],
                "source": r["source"],
                "source_id": r["source_id"],
                "source_title": r["source_title"],
                "origin_country": origin,
                "tax_regime": calc["tax_breakdown"]["regime"],
                "source_url": r["source_url"],
                "ml_url": r["ml_url"],
                "price_usd": price_usd,
                "shipping_usd": ship_usd,
                "k_usd": calc["k_usd"],
                "weight_lb": weight_lb,
                "trm_date": trm_info["date"],
                "official_trm": trm_val,
                "target_price_cop": target_price,
                "leader_price_cop": leader_price,
                "landed_cost_cop": calc["total_landed_cost_cop"],
                "meli_commission_rate": calc["meli_commission_rate"],
                "meli_fee_cop": calc["meli_commission_cop"] + calc["fixed_fee_cop"],
                "meli_shipping_cop": calc["meli_shipping_cop"],
                "other_costs_cop": calc["packaging_cop"] + calc["withholding_tax_cop"] + calc["provision_cop"],
                "net_profit_cop": calc["net_profit_cop"],
                "net_margin": calc["net_margin"],
                "break_even_trm": calc["break_even_official_trm"],
                "trm_headroom_cop": calc["trm_headroom_cop"],
                "is_viable": calc["is_viable"],
                "sold_badge_min": r.get("sold_badge_min"),
                "is_best_seller": bool(r.get("is_best_seller")),
                "is_full_competitor": bool(r.get("is_full")),
                "competitor_uses_ads": bool(r.get("competitor_uses_ads")),
                "organic_score": org["organic_score"],
                "organic_reasons": org["reasons"],
                "verdict": clf["verdict"],
                "confidence": clf["confidence"],
                "observed_date": r["observed_date"],
            }
            fichas.append(ficha)

            if persist:
                existing = conn.execute(
                    """
                    SELECT id, status FROM opportunities
                    WHERE match_id = ?
                    ORDER BY id DESC LIMIT 1;
                    """,
                    (r["match_id"],),
                ).fetchone()
                # Preserva decisiones ya tomadas ('approved', 'rejected', 'ordered') o inserta evaluación fresca
                if existing and existing["status"] == "pending":
                    conn.execute(
                        """
                        UPDATE opportunities
                        SET ml_target_price_cop = ?, source_price_usd = ?, trm_used = ?,
                            landed_cost_cop = ?, meli_fee_cop = ?, shipping_cost_cop = ?,
                            other_costs_cop = ?, net_profit_cop = ?, net_margin = ?,
                            break_even_trm = ?, created_at = ?
                        WHERE id = ?;
                        """,
                        (
                            ficha["target_price_cop"],
                            ficha["price_usd"],
                            ficha["official_trm"],
                            ficha["landed_cost_cop"],
                            ficha["meli_fee_cop"],
                            ficha["meli_shipping_cop"],
                            ficha["other_costs_cop"],
                            ficha["net_profit_cop"],
                            ficha["net_margin"],
                            ficha["break_even_trm"],
                            now_utc,
                            existing["id"],
                        ),
                    )
                    ficha["opportunity_id"] = existing["id"]
                    ficha["status"] = existing["status"]
                else:
                    cur = conn.execute(
                        """
                        INSERT INTO opportunities (
                            match_id, ml_target_price_cop, source_price_usd, trm_used,
                            landed_cost_cop, meli_fee_cop, shipping_cost_cop, other_costs_cop,
                            net_profit_cop, net_margin, break_even_trm, status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?);
                        """,
                        (
                            r["match_id"],
                            ficha["target_price_cop"],
                            ficha["price_usd"],
                            ficha["official_trm"],
                            ficha["landed_cost_cop"],
                            ficha["meli_fee_cop"],
                            ficha["meli_shipping_cop"],
                            ficha["other_costs_cop"],
                            ficha["net_profit_cop"],
                            ficha["net_margin"],
                            ficha["break_even_trm"],
                            now_utc,
                        ),
                    )
                    ficha["opportunity_id"] = cur.lastrowid
                    ficha["status"] = "pending"

        if persist:
            conn.commit()
    finally:
        conn.close()

    verdict_order = {
        "COMPRAR_ARBITRAJE": 0,
        "VALIDAR_DEMANDA": 1,
        "VIGILAR_TRM_O_DESCUENTO": 2,
        "NO_VIABLE": 3,
    }
    fichas.sort(key=lambda x: (verdict_order.get(x["verdict"], 9), -x["net_margin"], -x["organic_score"]))
    return fichas


def update_opportunity_status(
    opportunity_id: int,
    status: str,
    db_path: Optional[Path] = None,
) -> bool:
    """Actualiza el estado de revisión humana de una oportunidad ('approved', 'rejected', 'ordered')."""
    valid = {"pending", "approved", "rejected", "ordered"}
    norm = status.strip().lower()
    if norm not in valid:
        raise ValueError(f"Estado inválido '{status}'. Usa uno de: {sorted(valid)}")

    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        cur = conn.execute("UPDATE opportunities SET status = ? WHERE id = ?;", (norm, int(opportunity_id)))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def render_opportunities_report(
    fichas: List[Dict[str, Any]],
    live_deals: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Formatea un reporte Markdown legible con Fichas de Oportunidad y gangazos RSS."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    trm_txt = f"${fichas[0]['official_trm']:,.2f} COP ({fichas[0]['trm_date']})" if fichas else "N/A"
    viable_cnt = sum(1 for f in fichas if f["verdict"] == "COMPRAR_ARBITRAJE")
    watch_cnt = sum(1 for f in fichas if f["verdict"] in ("VALIDAR_DEMANDA", "VIGILAR_TRM_O_DESCUENTO"))

    lines: List[str] = [
        "# 🎯 Fichas de Oportunidad de Arbitraje (Fase 4 — Sin Ads)",
        f"**Generado:** `{now_str}` | **TRM Oficial:** `{trm_txt}` | **Evaluadas:** `{len(fichas)}` | "
        f"**Viables ($\\ge 20\\%$ + demanda):** `{viable_cnt}` | **En vigilancia:** `{watch_cnt}`\n",
        "---",
        "## 1. Resumen Comparativo de Watchlist Curada\n",
        "| Veredicto | Confianza | Producto | Proveedor (Origen) | Costo USD ($K$) | Venta Ref. COP | Comisión Meli | Utilidad Neta | Margen % | TRM* Quiebre | Demanda / Orgánico |",
        "| :--- | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]

    for f in fichas:
        demanda = f"+{f['sold_badge_min']} vend." if f["sold_badge_min"] else "Sin badge"
        if f["is_best_seller"]:
            demanda += " ★"
        lines.append(
            f"| **{f['verdict']}** | {f['confidence']} | `{f['product_key']}` | "
            f"{f['source']} (`{f['origin_country']}`) | ${f['k_usd']:.2f} | "
            f"${f['target_price_cop']:,.0f} | {f['meli_commission_rate']*100:.1f}% | "
            f"${f['net_profit_cop']:,.0f} | **{f['net_margin']*100:.1f}%** | "
            f"${f['break_even_trm']:,.0f} | {demanda} ({f['organic_score']}/100) |"
        )

    lines.append("\n---\n## 2. Fichas Detalladas para Revisión de Julián\n")
    for idx, f in enumerate(fichas, start=1):
        reasons = ", ".join(f["organic_reasons"]) or "Sin señales extra"
        lines.extend([
            f"### Ficha #{idx}: {f['ml_title']} (`{f['product_key']}`)",
            f"* **Veredicto:** `{f['verdict']}` | **Confianza:** `{f['confidence']}` | **ID Oportunidad:** `{f.get('opportunity_id', '-')}` (`{f.get('status', 'pending')}`)",
            f"* **Compra ({f['source']} / {f['tax_regime']}):** `${f['price_usd']:.2f}` + flete `${f['shipping_usd']:.2f}` $\\rightarrow$ **$K = \\${f['k_usd']:.2f}$ USD** ({f['source_url'] or 'URL pendiente'})",
            f"* **Venta Colombia ({f['category_id']}):** Precio conservador **`${f['target_price_cop']:,.0f} COP`** *(líder: `${f['leader_price_cop']:,.0f}` | captura: `{f['observed_date']}`)* ({f['ml_url'] or 'URL pendiente'})",
            f"* **Costos Locales:** Comisión Meli `{f['meli_commission_rate']*100:.1f}%` (`${f['meli_fee_cop']:,.0f}`) + Envío Meli `${f['meli_shipping_cop']:,.0f}` + Retenciones/Empaque/Provisión `${f['other_costs_cop']:,.0f}` | Landed `${f['landed_cost_cop']:,.0f}`",
            f"* **Resultado Financiero (Sin Ads):** Utilidad **`${f['net_profit_cop']:,.0f} COP`** | Margen **`{f['net_margin']*100:.2f}%`** | **TRM* Quiebre:** `${f['break_even_trm']:,.2f}` *(margen TRM: `{f['trm_headroom_cop']:+,.2f}`)*",
            f"* **Demanda & Tráfico Orgánico (`{f['organic_score']}/100`):** {reasons}\n",
        ])

    if live_deals is not None:
        lines.extend([
            "\n---\n## 3. Radar en Vivo de Gangazos RSS ($\\le \\$200$ USD — Multi-Sector)\n",
            "| Sector | Tienda | Precio USD | Oferta Detectada | Enlace |",
            "| :--- | :--- | :---: | :--- | :--- |",
        ])
        for d in live_deals[:20]:
            title_clean = d["title"].replace("|", "-")
            lines.append(
                f"| `{d['sector']}` | `{d['store']}` | `${d['price_usd']:.2f}` | {title_clean} | [Ver oferta]({d['url']}) |"
            )

    return "\n".join(lines)


def write_opportunities_report(
    db_path: Optional[Path] = None,
    reports_dir: Optional[Path] = None,
    include_rss_deals: bool = True,
) -> Dict[str, Any]:
    """Genera fichas, consulta opcionalmente el radar RSS y escribe reports/oportunidades_actuales.md."""
    fichas = generate_opportunities(db_path=db_path, persist=True)
    deals = fetch_deals_radar(max_price_usd=200.0) if include_rss_deals else None

    target_dir = reports_dir or REPORTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    today_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    report_text = render_opportunities_report(fichas, live_deals=deals)

    latest_path = target_dir / "oportunidades_actuales.md"
    dated_path = target_dir / f"oportunidades_fase4_{today_tag}.md"
    latest_path.write_text(report_text, encoding="utf-8")
    dated_path.write_text(report_text, encoding="utf-8")

    return {
        "fichas_count": len(fichas),
        "viable_count": sum(1 for f in fichas if f["verdict"] == "COMPRAR_ARBITRAJE"),
        "rss_deals_count": len(deals) if deals is not None else 0,
        "report_path": str(latest_path),
    }


def _main() -> None:
    parser = argparse.ArgumentParser(description="Generador y gestor de Fichas de Oportunidad (Fase 4).")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Evalúa matches y genera el reporte en reports/.")
    run_p.add_argument("--no-rss", action="store_true", help="Omitir consulta en vivo a feeds RSS.")

    app_p = sub.add_parser("approve", help="Aprueba una oportunidad por ID.")
    app_p.add_argument("--id", type=int, required=True)

    rej_p = sub.add_parser("reject", help="Rechaza una oportunidad por ID.")
    rej_p.add_argument("--id", type=int, required=True)

    args = parser.parse_args()
    if args.command == "run":
        res = write_opportunities_report(include_rss_deals=not args.no_rss)
        print(res)
    elif args.command == "approve":
        print({"updated": update_opportunity_status(args.id, "approved"), "id": args.id, "status": "approved"})
    elif args.command == "reject":
        print({"updated": update_opportunity_status(args.id, "rejected"), "id": args.id, "status": "rejected"})


if __name__ == "__main__":
    _main()
