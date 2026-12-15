"""
Analizador de señales de demanda orgánica y cobertura multi-sector (Fase 2).
Consolida las series acumuladas en data/meli.db:
1. Tendencias activas (Top 1-10) vs base persistente en Computación y otros sectores.
2. Saturación relativa por categoría (total_items en meli_category_snapshots).
3. Radar de ventaja orgánica sin Ads sobre reference_prices (ventas comprobadas,
   ausencia de Full/Ads en competidores o ventaja frente a Compra Internacional).
"""

import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.database import get_db_connection, init_db
from src.reference_prices import get_latest_reference_prices


def summarize_organic_trends(
    db_path: Optional[Path] = None,
    top_n_per_category: int = 10,
) -> Dict[str, List[Dict[str, Any]]]:
    """Resume búsquedas en tendencia por categoría priorizando rotación en Top 10."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                category_id,
                keyword,
                COUNT(DISTINCT captured_date) AS days_seen,
                COUNT(DISTINCT CASE WHEN rank <= 10 THEN captured_date END) AS days_in_top10,
                ROUND(AVG(rank), 2) AS avg_rank,
                MIN(rank) AS best_rank,
                MAX(captured_date) AS last_seen
            FROM meli_trends
            GROUP BY category_id, keyword
            ORDER BY
                category_id ASC,
                days_in_top10 DESC,
                days_seen DESC,
                avg_rank ASC;
            """
        ).fetchall()
    finally:
        conn.close()

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        cat_label = row["category_id"] or "MCO_GENERAL"
        bucket = grouped.setdefault(cat_label, [])
        if len(bucket) < top_n_per_category:
            bucket.append(dict(row))
    return grouped


def summarize_category_saturation(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Lista categorías vigiladas de menor a mayor saturación (total_items)."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                s.category_id,
                s.category_name,
                COUNT(DISTINCT s.captured_date) AS days_tracked,
                MIN(s.captured_date) AS first_date,
                MAX(s.captured_date) AS latest_date,
                (
                    SELECT total_items FROM meli_category_snapshots f
                    WHERE f.category_id = s.category_id
                    ORDER BY f.captured_date ASC LIMIT 1
                ) AS first_total_items,
                (
                    SELECT total_items FROM meli_category_snapshots l
                    WHERE l.category_id = s.category_id
                    ORDER BY l.captured_date DESC LIMIT 1
                ) AS latest_total_items
            FROM meli_category_snapshots s
            GROUP BY s.category_id, s.category_name
            ORDER BY latest_total_items ASC;
            """
        ).fetchall()
    finally:
        conn.close()

    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        first_val = int(item.get("first_total_items") or 0)
        latest_val = int(item.get("latest_total_items") or 0)
        item["delta_items"] = latest_val - first_val
        results.append(item)
    return results


def _compute_organic_score(ref: Dict[str, Any], category_totals: Dict[str, int]) -> Dict[str, Any]:
    """Calcula un puntaje transparente (0-100) de tracción orgánica sin pagar Ads."""
    score = 0
    reasons: List[str] = []

    sold_min = ref.get("sold_badge_min")
    if sold_min is not None:
        if sold_min >= 100:
            score += 40
            reasons.append(f"+{sold_min} vendidos")
        elif sold_min >= 25:
            score += 30
            reasons.append(f"+{sold_min} vendidos")
        elif sold_min > 0:
            score += 15
            reasons.append(f"+{sold_min} vendidos")

    if ref.get("is_best_seller"):
        score += 15
        reasons.append("Más vendido")

    if not ref.get("is_full"):
        score += 20
        reasons.append("Competencia sin Full")

    note = (ref.get("source_note") or "").lower()
    if "internacional" in note or "nocnoc" in note:
        score += 15
        reasons.append("Líder internacional (lento)")

    if not ref.get("competitor_uses_ads"):
        score += 10
        reasons.append("Líder orgánico (sin Ads)")

    total_in_cat = category_totals.get(ref.get("category_id", ""))
    if total_in_cat is not None and total_in_cat < 20000:
        score += 10
        reasons.append("Nicho baja saturación")

    return {
        "organic_score": min(score, 100),
        "reasons": reasons,
    }


def score_organic_references(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Ordena los productos de reference_prices por tracción comprobada y ventaja orgánica."""
    refs = get_latest_reference_prices(db_path=db_path)
    cats = summarize_category_saturation(db_path=db_path)
    cat_totals = {c["category_id"]: int(c["latest_total_items"] or 0) for c in cats}

    scored: List[Dict[str, Any]] = []
    for ref in refs:
        metrics = _compute_organic_score(ref, cat_totals)
        scored.append({**ref, **metrics})

    scored.sort(key=lambda r: (-r["organic_score"], -(r.get("sold_badge_min") or 0), r["product_key"]))
    return scored


def format_signals_report(db_path: Optional[Path] = None) -> str:
    """Genera un reporte legible de señales de demanda, saturación y ventaja orgánica."""
    lines: List[str] = ["=== REPORTE DE SEÑALES ORGÁNICAS Y MULTI-SECTOR (FASE 2) ==="]

    cats = summarize_category_saturation(db_path=db_path)
    lines.append("\n1. Saturación de Categorías (menor a mayor competencia):")
    if not cats:
        lines.append("   (Sin snapshots de categorías todavía)")
    for c in cats:
        lines.append(
            f"   - {c['category_id']} ({c['category_name']}): "
            f"{c['latest_total_items']:,} ítems (delta={c['delta_items']:+,}, {c['days_tracked']} días)"
        )

    trends = summarize_organic_trends(db_path=db_path, top_n_per_category=8)
    lines.append("\n2. Búsquedas Orgánicas en Tendencia (Top 10 rotativo):")
    for cat_label, items in trends.items():
        lines.append(f"   [{cat_label}]")
        for it in items:
            lines.append(
                f"     * {it['keyword']} | días_top10={it['days_in_top10']}/{it['days_seen']} "
                f"| mejor=#{it['best_rank']} (prom #{it['avg_rank']})"
            )

    refs = score_organic_references(db_path=db_path)
    lines.append("\n3. Ranking Orgánico de Referencias Curadas (sin pagar Ads):")
    for r in refs[:10]:
        reasons_txt = ", ".join(r["reasons"]) or "Sin señales extra"
        lines.append(
            f"   - [{r['organic_score']:>3}/100] {r['product_key']} "
            f"| ${r['observed_price_cop']:,.0f} COP | {reasons_txt}"
        )

    return "\n".join(lines)


def _main() -> None:
    parser = argparse.ArgumentParser(description="Reporte de señales orgánicas Fase 2.")
    parser.add_argument("--db", type=Path, default=None, help="Ruta opcional a SQLite.")
    args = parser.parse_args()
    print(format_signals_report(db_path=args.db))


if __name__ == "__main__":
    _main()
