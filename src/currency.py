"""
Motor cambiario de la TRM oficial de Colombia (datos.gov.co / Superfinanciera).
Descarga el histórico completo y actualizaciones diarias, guarda datos crudos en
data/raw/ con timestamp UTC, persiste en SQLite (fx_rates) y calcula métricas
informativas (TRM efectiva con sobrecosto de tarjeta y medias móviles).
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
import yaml
from dotenv import load_dotenv

from src.database import get_db_connection, init_db

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config.yaml"
RAW_DIR = ROOT_DIR / "data" / "raw"

TRM_ENDPOINT = "https://www.datos.gov.co/resource/32sa-8pi3.json"

logger = logging.getLogger("currency")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def load_fx_spread(config_path: Optional[Path] = None) -> float:
    """Lee el sobrecosto de tarjeta/medio de pago desde config.yaml."""
    path = config_path or CONFIG_PATH
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return float(cfg.get("finance", {}).get("card_fx_spread", 0.0))


def save_raw_trm(records: List[Dict[str, Any]], tag: str = "batch") -> Path:
    """Guarda la respuesta cruda intacta de datos.gov.co en data/raw/ con timestamp UTC."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath = RAW_DIR / f"trm_raw_{tag}_{ts}.json"
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    logger.info(f"TRM cruda guardada en: {filepath.name} ({len(records)} registros)")
    return filepath


def parse_trm_records(
    raw_records: List[Dict[str, Any]],
    spread: float,
) -> List[Dict[str, Any]]:
    """Normaliza registros crudos de datos.gov.co calculando la TRM efectiva."""
    parsed: List[Dict[str, Any]] = []
    seen_dates = set()
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for rec in raw_records:
        raw_date = rec.get("vigenciadesde")
        raw_val = rec.get("valor")
        if not raw_date or raw_val is None:
            continue

        date_str = str(raw_date)[:10]
        if date_str in seen_dates:
            continue
        seen_dates.add(date_str)

        official_rate = float(raw_val)
        effective_rate = round(official_rate * (1.0 + spread), 4)
        parsed.append({
            "date": date_str,
            "official_rate": official_rate,
            "effective_rate": effective_rate,
            "source": "datos.gov.co",
            "created_at": now_utc,
        })

    return parsed


def fetch_trm_from_api(
    start_date: Optional[str] = None,
    page_size: int = 5000,
    timeout: int = 20,
) -> List[Dict[str, Any]]:
    """Descarga registros de TRM desde la API Socrata de datos.gov.co con paginación."""
    headers: Dict[str, str] = {"Accept": "application/json"}
    app_token = os.getenv("DATOS_GOV_TOKEN", "").strip()
    if app_token:
        headers["X-App-Token"] = app_token

    all_records: List[Dict[str, Any]] = []
    offset = 0

    while True:
        params: Dict[str, Any] = {
            "$order": "vigenciadesde ASC",
            "$limit": page_size,
            "$offset": offset,
        }
        if start_date:
            params["$where"] = f"vigenciadesde >= '{start_date}T00:00:00.000'"

        resp = requests.get(TRM_ENDPOINT, params=params, headers=headers, timeout=timeout)
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break

        all_records.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size

    return all_records


def save_trm_to_db(
    parsed_records: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> int:
    """Inserta registros de TRM en fx_rates sin sobrescribir fechas ya existentes."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    inserted = 0
    try:
        for row in parsed_records:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO fx_rates (
                    date, official_rate, effective_rate, source, created_at
                ) VALUES (?, ?, ?, ?, ?);
                """,
                (
                    row["date"],
                    row["official_rate"],
                    row["effective_rate"],
                    row["source"],
                    row["created_at"],
                ),
            )
            inserted += cur.rowcount
        conn.commit()
    finally:
        conn.close()
    return inserted


def sync_trm(
    full_history: bool = False,
    db_path: Optional[Path] = None,
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Sincroniza la tabla fx_rates con datos.gov.co:
    - Si la tabla está vacía o full_history=True, descarga todo el histórico.
    - En ejecuciones diarias incrementales, descarga desde la última fecha registrada.
    """
    init_db(db_path)
    spread = load_fx_spread(config_path)

    start_date: Optional[str] = None
    if not full_history:
        latest = get_latest_trm(db_path=db_path)
        if latest:
            start_date = latest["date"]

    tag = "full" if start_date is None else f"from_{start_date}"
    raw_records = fetch_trm_from_api(start_date=start_date)
    raw_file = save_raw_trm(raw_records, tag=tag)

    parsed = parse_trm_records(raw_records, spread=spread)
    inserted = save_trm_to_db(parsed, db_path=db_path)
    latest_after = get_latest_trm(db_path=db_path)

    logger.info(
        f"Sincronización TRM completada: {len(raw_records)} descargados, "
        f"{inserted} nuevos insertados. Última fecha: {latest_after['date'] if latest_after else 'N/A'}"
    )
    return {
        "downloaded": len(raw_records),
        "inserted": inserted,
        "raw_file": raw_file.name,
        "latest": latest_after,
    }


def get_latest_trm(db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Retorna la TRM más reciente almacenada en fx_rates."""
    conn = get_db_connection(db_path)
    try:
        row = conn.execute(
            "SELECT date, official_rate, effective_rate, source FROM fx_rates ORDER BY date DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_trm_for_date(target_date: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """
    Retorna la TRM vigente para una fecha YYYY-MM-DD (incluye fines de semana/festivos
    tomando la última vigencia publicada con date <= target_date).
    """
    conn = get_db_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT date, official_rate, effective_rate, source
            FROM fx_rates
            WHERE date <= ?
            ORDER BY date DESC
            LIMIT 1
            """,
            (target_date,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_trm_stats(db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Calcula métricas informativas sobre el historial de TRM (última, MA20, MA50)."""
    conn = get_db_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT date, official_rate, effective_rate FROM fx_rates ORDER BY date DESC LIMIT 50"
        ).fetchall()
        if not rows:
            return None

        rates = [r["official_rate"] for r in rows]
        latest = dict(rows[0])
        ma_20 = round(sum(rates[:20]) / min(len(rates), 20), 2)
        ma_50 = round(sum(rates) / len(rates), 2)
        return {
            "date": latest["date"],
            "official_rate": latest["official_rate"],
            "effective_rate": latest["effective_rate"],
            "ma_20": ma_20,
            "ma_50": ma_50,
            "min_50": min(rates),
            "max_50": max(rates),
            "observations": len(rates),
        }
    finally:
        conn.close()


if __name__ == "__main__":
    summary = sync_trm()
    stats = get_trm_stats()
    print("Resumen TRM:", summary)
    print("Estadísticas recientes:", stats)
