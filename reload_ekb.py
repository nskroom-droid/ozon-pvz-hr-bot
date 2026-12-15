"""Полная перезагрузка ПВЗ: очищает вакансии и точки, грузит JSON заново."""
import sqlite3

from config import DATABASE_PATH
from database import init_db
from data_loader import load_pvz

init_db()

conn = sqlite3.connect(DATABASE_PATH)
conn.execute("PRAGMA foreign_keys = OFF")
for table in ("applications", "vacancies", "pvz_points"):
    try:
        conn.execute(f"DELETE FROM {table}")
        print(f"  очищено: {table}")
    except Exception as ex:
        print(f"  пропущено: {table} ({ex})")
conn.commit()
conn.execute("PRAGMA foreign_keys = ON")
conn.close()

print("Загружено ПВЗ:", load_pvz(force=True))

conn = sqlite3.connect(DATABASE_PATH)
print("Всего ПВЗ:", conn.execute("SELECT COUNT(*) FROM pvz_points").fetchone()[0])
print("Города:", [r[0] for r in conn.execute(
    "SELECT DISTINCT city FROM pvz_points ORDER BY city")])
conn.close()
