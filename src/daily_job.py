"""
Orquestador diario de Fase 2 (TRM oficial + Captura Mercado Libre + CSV de referencia).
Registra bitácoras de ejecución y errores en logs/daily_job.log (con rotación)
para monitorear ejecuciones desatendidas durante 5+ días seguidos.
"""

import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from src.collect_meli import run_meli_collection
from src.currency import sync_trm
from src.reference_prices import DEFAULT_CSV_PATH, import_reference_prices_csv

ROOT_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT_DIR / "logs"


def configure_logging(log_dir: Optional[Path] = None) -> logging.Logger:
    """Configura logger a archivo rotativo y consola."""
    target_dir = log_dir or LOG_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / "daily_job.log"

    job_logger = logging.getLogger("daily_job")
    job_logger.setLevel(logging.INFO)
    job_logger.propagate = False
    job_logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    file_handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    file_handler.setFormatter(fmt)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)

    job_logger.addHandler(file_handler)
    job_logger.addHandler(stream_handler)
    return job_logger


def run_daily_pipeline(
    db_path: Optional[Path] = None,
    csv_path: Optional[Path] = None,
    log_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Ejecuta cada fuente diaria de forma aislada:
    si una falla, registra el traceback en logs/daily_job.log y continúa con las demás.
    """
    job_logger = configure_logging(log_dir=log_dir)
    started_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    job_logger.info(f"=== Inicio ejecución diaria ({started_at}) ===")

    report: Dict[str, Any] = {
        "started_at": started_at,
        "trm": {"status": "pending"},
        "meli": {"status": "pending"},
        "reference_prices": {"status": "pending"},
    }

    # 1. Sincronización incremental de TRM
    try:
        trm_res = sync_trm(db_path=db_path)
        report["trm"] = {"status": "ok", "result": trm_res}
        job_logger.info(f"TRM OK: {trm_res}")
    except Exception as exc:
        job_logger.exception(f"Error en sincronización TRM: {exc}")
        report["trm"] = {"status": "error", "error": str(exc)}

    # 2. Captura oficial de Mercado Libre (tendencias, categorías, tarifas, propios)
    try:
        meli_res = run_meli_collection(db_path=db_path)
        report["meli"] = {"status": "ok", "result": meli_res}
        job_logger.info(f"Meli OK: {meli_res}")
    except Exception as exc:
        job_logger.exception(f"Error en captura Mercado Libre: {exc}")
        report["meli"] = {"status": "error", "error": str(exc)}

    # 3. Importación de precios de referencia curados (si el CSV existe)
    target_csv = csv_path or DEFAULT_CSV_PATH
    try:
        if target_csv.exists():
            ref_res = import_reference_prices_csv(csv_path=target_csv, db_path=db_path)
            report["reference_prices"] = {"status": "ok", "result": ref_res}
            job_logger.info(f"Reference prices OK: {ref_res}")
        else:
            report["reference_prices"] = {"status": "skipped", "reason": "CSV no encontrado"}
    except Exception as exc:
        job_logger.exception(f"Error importando precios de referencia: {exc}")
        report["reference_prices"] = {"status": "error", "error": str(exc)}

    finished_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report["finished_at"] = finished_at
    job_logger.info(f"=== Fin ejecución diaria ({finished_at}) ===")
    return report


if __name__ == "__main__":
    summary = run_daily_pipeline()
    print(summary)
