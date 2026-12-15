"""Загрузка данных ПВЗ из JSON."""
import json
import os
from config import PVZ_DATA_PATH
from database import get_connection, get_all_cities


def load_pvz_from_json():
    """Загрузить ПВЗ из JSON файла (только если база пуста)."""
    cities = get_all_cities()
    if cities:
        return  # Уже загружено

    if not os.path.exists(PVZ_DATA_PATH):
        return

    with open(PVZ_DATA_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    conn = get_connection()
    for pvz in data:
        conn.execute(
            "INSERT INTO pvz_points (city, address, lat, lon, ozon_code) VALUES (?, ?, ?, ?, ?)",
            (pvz['city'], pvz['address'], pvz.get('lat'), pvz.get('lon'), pvz.get('ozon_code'))
        )
    conn.commit()
    conn.close()
