"""Полная очистка ПВЗ и связанных данных. Запуск: python3 clear_pvz.py"""
import sys
sys.path.insert(0, "/opt/ozon-pvz-hr-bot")
from database import db, init_db

init_db()
with db() as conn:
    pvz = conn.execute("SELECT COUNT(*) c FROM pvz_points").fetchone()["c"]
    vac = conn.execute("SELECT COUNT(*) c FROM vacancies").fetchone()["c"]
    apps = conn.execute("SELECT COUNT(*) c FROM applications").fetchone()["c"]
    print(f"ДО:     ПВЗ={pvz}, вакансий={vac}, откликов={apps}")

    conn.execute("DELETE FROM applications")
    conn.execute("DELETE FROM vacancies")
    conn.execute("DELETE FROM pvz_points")

    print(f"ПОСЛЕ:  ПВЗ={conn.execute('SELECT COUNT(*) c FROM pvz_points').fetchone()['c']}, "
          f"вакансий={conn.execute('SELECT COUNT(*) c FROM vacancies').fetchone()['c']}, "
          f"откликов={conn.execute('SELECT COUNT(*) c FROM applications').fetchone()['c']}")
print("✅ База ПВЗ очищена")
