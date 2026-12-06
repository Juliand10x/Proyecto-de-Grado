"""
Pruebas unitarias para el orquestador diario (src/daily_job.py).
"""

from pathlib import Path
from unittest.mock import patch

from src.daily_job import run_daily_pipeline


def test_daily_pipeline_isolates_failures(tmp_path: Path):
    """Si falla una fuente (ej. Meli), las demás siguen ejecutándose y queda log."""
    csv_file = tmp_path / "refs.csv"
    csv_file.write_text(
        "product_key,title,category_id,part_number,ml_url,observed_price_cop,min_competitor_price_cop,is_full,condition,curated_by,source_note,observed_date\n",
        encoding="utf-8",
    )
    log_dir = tmp_path / "logs"

    with patch("src.daily_job.sync_trm", return_value={"downloaded": 1, "inserted": 1}), \
         patch("src.daily_job.run_meli_collection", side_effect=RuntimeError("API timeout")):
        report = run_daily_pipeline(db_path=tmp_path / "db.sqlite", csv_path=csv_file, log_dir=log_dir)

    assert report["trm"]["status"] == "ok"
    assert report["meli"]["status"] == "error"
    assert "API timeout" in report["meli"]["error"]
    assert report["reference_prices"]["status"] == "ok"
    assert (log_dir / "daily_job.log").exists()
