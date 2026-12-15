"""
Pruebas unitarias para el analizador de señales orgánicas y multi-sector (src/signals_report.py).
"""

from pathlib import Path

from src.database import get_db_connection, init_db
from src.reference_prices import add_reference_price
from src.signals_report import (
    format_signals_report,
    score_organic_references,
    summarize_category_saturation,
    summarize_organic_trends,
)


def _seed_sample_db(db_path: Path) -> None:
    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        conn.executemany(
            """
            INSERT INTO meli_trends (site_id, category_id, rank, keyword, url, captured_date, captured_at)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            [
                ("MCO", "MCO1648", 2, "computadora", "https://ml.co/computadora", "2026-12-14", "2026-12-14T02:00:00Z"),
                ("MCO", "MCO1648", 3, "computadora", "https://ml.co/computadora", "2026-12-15", "2026-12-15T02:00:00Z"),
                ("MCO", "MCO1648", 12, "ryzen 5", "https://ml.co/ryzen-5", "2026-12-14", "2026-12-14T02:00:00Z"),
                ("MCO", "", 1, "celulares", "https://ml.co/celulares", "2026-12-15", "2026-12-15T02:00:00Z"),
            ],
        )
        conn.executemany(
            """
            INSERT INTO meli_category_snapshots (category_id, category_name, total_items, captured_date, captured_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            [
                ("MCO1693", "Procesadores", 4500, "2026-12-14", "2026-12-14T02:00:00Z"),
                ("MCO1693", "Procesadores", 5200, "2026-12-15", "2026-12-15T02:00:00Z"),
                ("MCO447778", "Accesorios Gaming", 73000, "2026-12-14", "2026-12-14T02:00:00Z"),
                ("MCO447778", "Accesorios Gaming", 74000, "2026-12-15", "2026-12-15T02:00:00Z"),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    add_reference_price(
        {
            "product_key": "cpu-ryzen-5-5600x",
            "title": "AMD Ryzen 5 5600X",
            "category_id": "MCO1693",
            "observed_price_cop": 659000,
            "is_full": False,
            "sold_badge_min": 1000,
            "is_best_seller": True,
            "competitor_uses_ads": False,
            "source_note": "Nacional sin Full +1000 vendidos",
            "observed_date": "2026-12-15",
        },
        db_path=db_path,
    )
    add_reference_price(
        {
            "product_key": "mouse-nicho-ads",
            "title": "Mouse Nicho",
            "category_id": "MCO447778",
            "observed_price_cop": 120000,
            "is_full": True,
            "sold_badge_min": 0,
            "is_best_seller": False,
            "competitor_uses_ads": True,
            "source_note": "Full Promocionado",
            "observed_date": "2026-12-15",
        },
        db_path=db_path,
    )


def test_trends_and_saturation_summary(tmp_path: Path):
    """Prioriza Top 1-10 en tendencias y ordena categorías de menor a mayor saturación."""
    db_path = tmp_path / "signals.db"
    _seed_sample_db(db_path)

    trends = summarize_organic_trends(db_path=db_path)
    assert trends["MCO1648"][0]["keyword"] == "computadora"
    assert trends["MCO1648"][0]["days_in_top10"] == 2
    assert trends["MCO_GENERAL"][0]["keyword"] == "celulares"

    cats = summarize_category_saturation(db_path=db_path)
    assert [c["category_id"] for c in cats] == ["MCO1693", "MCO447778"]
    assert cats[0]["delta_items"] == 700


def test_organic_score_ranks_no_ads_high_demand_first(tmp_path: Path):
    """Puntúa más alto productos con ventas comprobadas y sin Full/Ads."""
    db_path = tmp_path / "signals.db"
    _seed_sample_db(db_path)

    scored = score_organic_references(db_path=db_path)
    assert scored[0]["product_key"] == "cpu-ryzen-5-5600x"
    assert scored[0]["organic_score"] > scored[1]["organic_score"]

    report = format_signals_report(db_path=db_path)
    assert "REPORTE DE SEÑALES ORGÁNICAS" in report
    assert "cpu-ryzen-5-5600x" in report
