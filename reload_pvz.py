#!/usr/bin/env python3
"""
Скрипт для очистки и перезагрузки базы данных ПВЗ.
Использование: python3 reload_pvz.py
"""

import os
import sqlite3
from config import DATABASE_PATH, PVZ_DATA_PATH
import json

def reload_database():
    """Очистить базу и загрузить ПВЗ заново."""
    print("🔄 Перезагрузка базы данных ПВЗ...")
    print()
    
    # Удаляем старую базу
    if os.path.exists(DATABASE_PATH):
        os.remove(DATABASE_PATH)
        print(f"✅ Удалена старая база: {DATABASE_PATH}")
    
    # Проверяем наличие JSON файла
    if not os.path.exists(PVZ_DATA_PATH):
        print(f"❌ Файл не найден: {PVZ_DATA_PATH}")
        return
    
    # Загружаем данные из JSON
    with open(PVZ_DATA_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print(f"✅ Загружено из JSON: {len(data)} ПВЗ")
    
    # Инициализируем новую базу
    from database import init_db
    init_db()
    print("✅ Создана новая база данных")
    
    # Вставляем данные
    from database import get_connection
    conn = get_connection()
    for pvz in data:
        conn.execute(
            "INSERT INTO pvz_points (city, address, lat, lon, ozon_code) VALUES (?, ?, ?, ?, ?)",
            (pvz['city'], pvz['address'], pvz.get('lat'), pvz.get('lon'), pvz.get('ozon_code'))
        )
    conn.commit()
    conn.close()
    
    print(f"✅ Добавлено {len(data)} ПВЗ в базу")
    print()
    
    # Статистика по городам
    conn = get_connection()
    cities = conn.execute(
        "SELECT city, COUNT(*) as count FROM pvz_points GROUP BY city ORDER BY count DESC"
    ).fetchall()
    conn.close()
    
    print("📊 Статистика по городам:")
    for city in cities:
        print(f"   {city['city']}: {city['count']} ПВЗ")
    
    print()
    print(f"💚 Всего в базе: {sum(c['count'] for c in cities)} ПВЗ")
    print()
    print("🔄 Перезапустите бота: systemctl restart ozon-bot")


if __name__ == "__main__":
    reload_database()
