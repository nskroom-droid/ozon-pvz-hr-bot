"""Работа с базой данных SQLite."""
import sqlite3
import os
from datetime import datetime
from config import DATABASE_PATH


def get_connection():
    """Получить соединение с БД."""
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Инициализировать базу данных."""
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            role TEXT DEFAULT 'applicant' CHECK(role IN ('admin', 'applicant')),
            city TEXT,
            phone TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS pvz_points (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            city TEXT NOT NULL,
            address TEXT NOT NULL,
            lat REAL,
            lon REAL,
            ozon_code TEXT,
            is_active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS vacancies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pvz_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            salary_from INTEGER,
            salary_to INTEGER,
            schedule TEXT,
            description TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (pvz_id) REFERENCES pvz_points(id)
        );

        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vacancy_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            cover_letter TEXT,
            status TEXT DEFAULT 'new' CHECK(status IN ('new', 'reviewed', 'accepted', 'rejected')),
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (vacancy_id) REFERENCES vacancies(id),
            FOREIGN KEY (user_id) REFERENCES users(telegram_id)
        );

        CREATE INDEX IF NOT EXISTS idx_vacancies_pvz ON vacancies(pvz_id);
        CREATE INDEX IF NOT EXISTS idx_applications_vacancy ON applications(vacancy_id);
        CREATE INDEX IF NOT EXISTS idx_pvz_city ON pvz_points(city);
    """)
    conn.commit()
    conn.close()


# === Пользователи ===

def get_user(telegram_id):
    conn = get_connection()
    user = conn.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)).fetchone()
    conn.close()
    return dict(user) if user else None


def create_user(telegram_id, username, first_name, role='applicant'):
    conn = get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO users (telegram_id, username, first_name, role) VALUES (?, ?, ?, ?)",
        (telegram_id, username, first_name, role)
    )
    conn.commit()
    conn.close()


def update_user_role(telegram_id, role):
    conn = get_connection()
    conn.execute("UPDATE users SET role = ? WHERE telegram_id = ?", (role, telegram_id))
    conn.commit()
    conn.close()


def update_user_city(telegram_id, city):
    conn = get_connection()
    conn.execute("UPDATE users SET city = ? WHERE telegram_id = ?", (city, telegram_id))
    conn.commit()
    conn.close()


def update_user_phone(telegram_id, phone):
    conn = get_connection()
    conn.execute("UPDATE users SET phone = ? WHERE telegram_id = ?", (phone, telegram_id))
    conn.commit()
    conn.close()


# === ПВЗ ===

def get_all_cities():
    conn = get_connection()
    cities = conn.execute("SELECT DISTINCT city FROM pvz_points WHERE is_active = 1 ORDER BY city").fetchall()
    conn.close()
    return [row['city'] for row in cities]


def get_pvz_by_city(city):
    conn = get_connection()
    pvz_list = conn.execute(
        "SELECT * FROM pvz_points WHERE city = ? AND is_active = 1 ORDER BY address",
        (city,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in pvz_list]


def get_pvz_by_id(pvz_id):
    conn = get_connection()
    pvz = conn.execute("SELECT * FROM pvz_points WHERE id = ?", (pvz_id,)).fetchone()
    conn.close()
    return dict(pvz) if pvz else None


def add_pvz_point(city, address, lat=None, lon=None, ozon_code=None):
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO pvz_points (city, address, lat, lon, ozon_code) VALUES (?, ?, ?, ?, ?)",
        (city, address, lat, lon, ozon_code)
    )
    conn.commit()
    pvz_id = cursor.lastrowid
    conn.close()
    return pvz_id


# === Вакансии ===

def create_vacancy(pvz_id, title, salary_from=None, salary_to=None, schedule=None, description=None):
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO vacancies (pvz_id, title, salary_from, salary_to, schedule, description) VALUES (?, ?, ?, ?, ?, ?)",
        (pvz_id, title, salary_from, salary_to, schedule, description)
    )
    conn.commit()
    vacancy_id = cursor.lastrowid
    conn.close()
    return vacancy_id


def get_vacancies_by_pvz(pvz_id):
    conn = get_connection()
    vacancies = conn.execute(
        "SELECT v.*, p.city, p.address FROM vacancies v JOIN pvz_points p ON v.pvz_id = p.id WHERE v.pvz_id = ? AND v.is_active = 1 ORDER BY v.created_at DESC",
        (pvz_id,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in vacancies]


def get_vacancy_by_id(vacancy_id):
    conn = get_connection()
    vacancy = conn.execute(
        "SELECT v.*, p.city, p.address FROM vacancies v JOIN pvz_points p ON v.pvz_id = p.id WHERE v.id = ?",
        (vacancy_id,)
    ).fetchone()
    conn.close()
    return dict(vacancy) if vacancy else None


def get_active_vacancies_count():
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) as cnt FROM vacancies WHERE is_active = 1").fetchone()
    conn.close()
    return count['cnt']


# === Отклики ===

def create_application(vacancy_id, user_id, cover_letter=None):
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO applications (vacancy_id, user_id, cover_letter) VALUES (?, ?, ?)",
        (vacancy_id, user_id, cover_letter)
    )
    conn.commit()
    app_id = cursor.lastrowid
    conn.close()
    return app_id


def get_applications_by_vacancy(vacancy_id):
    conn = get_connection()
    apps = conn.execute(
        """SELECT a.*, u.username, u.first_name, u.phone, u.city as user_city
           FROM applications a
           JOIN users u ON a.user_id = u.telegram_id
           WHERE a.vacancy_id = ?
           ORDER BY a.created_at DESC""",
        (vacancy_id,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in apps]


def get_user_applications(user_id):
    conn = get_connection()
    apps = conn.execute(
        """SELECT a.*, v.title, v.salary_from, v.salary_to, p.city, p.address
           FROM applications a
           JOIN vacancies v ON a.vacancy_id = v.id
           JOIN pvz_points p ON v.pvz_id = p.id
           WHERE a.user_id = ?
           ORDER BY a.created_at DESC""",
        (user_id,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in apps]


def has_applied(user_id, vacancy_id):
    conn = get_connection()
    exists = conn.execute(
        "SELECT 1 FROM applications WHERE user_id = ? AND vacancy_id = ?",
        (user_id, vacancy_id)
    ).fetchone()
    conn.close()
    return exists is not None


def update_application_status(app_id, status):
    conn = get_connection()
    conn.execute("UPDATE applications SET status = ? WHERE id = ?", (status, app_id))
    conn.commit()
    conn.close()


def get_all_applications_count():
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) as cnt FROM applications").fetchone()
    conn.close()
    return count['cnt']
