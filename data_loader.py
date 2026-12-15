"""Загрузка справочника ПВЗ из JSON."""
import json
import os

from config import PVZ_DATA_PATH
from database import db, count_pvz


def load_pvz(force: bool = False) -> int:
    """Загружает ПВЗ из JSON. force=True — перезаписывает базу."""
    if not force and count_pvz() > 0:
        return 0
    if not os.path.exists(PVZ_DATA_PATH):
        return 0

    with open(PVZ_DATA_PATH, encoding="utf-8") as f:
        points = json.load(f)

    with db() as conn:
        if force:
            conn.execute("DELETE FROM pvz_points")
        conn.executemany(
            "INSERT INTO pvz_points (city, address, lat, lon, ozon_code) "
            "VALUES (?, ?, ?, ?, ?)",
            [(p["city"], p["address"], p.get("lat"), p.get("lon"), p.get("ozon_code"))
             for p in points],
        )
    return len(points)
