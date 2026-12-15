"""Загрузка ПВЗ из JSON."""
import json
import os
from config import PVZ_DATA_PATH
from database import get_connection, count_pvz


def load_pvz_from_json(force=False):
    """Загрузить ПВЗ из JSON. force=True — перезаписать."""
    if not force and count_pvz() > 0:
        return 0

    if not os.path.exists(PVZ_DATA_PATH):
        return 0

    with open(PVZ_DATA_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    conn = get_connection()
    if force:
        conn.execute("DELETE FROM pvz_points")
    for p in data:
        conn.execute(
            "INSERT INTO pvz_points (city, address, lat, lon, ozon_code) VALUES (?, ?, ?, ?, ?)",
            (p['city'], p['address'], p.get('lat'), p.get('lon'), p.get('ozon_code'))
        )
    conn.commit()
    conn.close()
    return len(data)
