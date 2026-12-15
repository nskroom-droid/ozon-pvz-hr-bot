"""Работа с базой данных SQLite."""
import sqlite3
import os
from config import DATABASE_PATH


def get_connection():
    d = os.path.dirname(DATABASE_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            role TEXT DEFAULT 'applicant',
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
            contact_name TEXT,
            contact_phone TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (pvz_id) REFERENCES pvz_points(id)
        );

        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vacancy_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            cover_letter TEXT,
            status TEXT DEFAULT 'new',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (vacancy_id) REFERENCES vacancies(id),
            FOREIGN KEY (user_id) REFERENCES users(telegram_id)
        );

        CREATE TABLE IF NOT EXISTS job_seekers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            birth_date TEXT,
            official TEXT,
            term TEXT,
            city TEXT,
            comment TEXT,
            status TEXT DEFAULT 'new',
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS pvz_seekers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            birth_date TEXT,
            city TEXT,
            experience TEXT,
            citizenship TEXT,
            shifts TEXT,
            salary_want INTEGER,
            official TEXT,
            term TEXT,
            comment TEXT,
            status TEXT DEFAULT 'new',
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_vac_pvz ON vacancies(pvz_id);
        CREATE INDEX IF NOT EXISTS idx_pvzseeker_user ON pvz_seekers(user_id);
        CREATE INDEX IF NOT EXISTS idx_seeker_user ON job_seekers(user_id);
        CREATE INDEX IF NOT EXISTS idx_app_vac ON applications(vacancy_id);
        CREATE INDEX IF NOT EXISTS idx_pvz_city ON pvz_points(city);
    """)

    # --- Миграции для старых баз ---
    _migrate(conn)
    conn.commit()
    conn.close()


def _migrate(conn):
    """Добавляет недостающие колонки в существующие таблицы."""
    def cols(table):
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}

    vac_cols = cols("vacancies")
    if "contact_name" not in vac_cols:
        conn.execute("ALTER TABLE vacancies ADD COLUMN contact_name TEXT")
    if "contact_phone" not in vac_cols:
        conn.execute("ALTER TABLE vacancies ADD COLUMN contact_phone TEXT")


# === Пользователи ===

def get_user(tid):
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE telegram_id = ?", (tid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def create_user(tid, username, first_name, role='applicant'):
    conn = get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO users (telegram_id, username, first_name, role) VALUES (?, ?, ?, ?)",
        (tid, username, first_name, role)
    )
    conn.commit()
    conn.close()


def update_user_role(tid, role):
    conn = get_connection()
    conn.execute("UPDATE users SET role = ? WHERE telegram_id = ?", (role, tid))
    conn.commit()
    conn.close()


def update_user_phone(tid, phone):
    conn = get_connection()
    conn.execute("UPDATE users SET phone = ? WHERE telegram_id = ?", (phone, tid))
    conn.commit()
    conn.close()


# === ПВЗ ===

def get_all_cities():
    conn = get_connection()
    rows = conn.execute(
        "SELECT DISTINCT city FROM pvz_points WHERE is_active = 1 ORDER BY city"
    ).fetchall()
    conn.close()
    return [r['city'] for r in rows]


def get_pvz_by_city(city):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM pvz_points WHERE city = ? AND is_active = 1 ORDER BY address",
        (city,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_pvz_by_id(pvz_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM pvz_points WHERE id = ?", (pvz_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def add_pvz_point(city, address, lat=None, lon=None, ozon_code=None):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO pvz_points (city, address, lat, lon, ozon_code) VALUES (?, ?, ?, ?, ?)",
        (city, address, lat, lon, ozon_code)
    )
    conn.commit()
    pid = cur.lastrowid
    conn.close()
    return pid


def count_pvz():
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) c FROM pvz_points WHERE is_active = 1").fetchone()['c']
    conn.close()
    return n


# === Вакансии ===

def create_vacancy(pvz_id, title, salary_from=None, salary_to=None, schedule=None,
                   description=None, contact_name=None, contact_phone=None):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO vacancies (pvz_id, title, salary_from, salary_to, schedule, description, "
        "contact_name, contact_phone) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (pvz_id, title, salary_from, salary_to, schedule, description, contact_name, contact_phone)
    )
    conn.commit()
    vid = cur.lastrowid
    conn.close()
    return vid


def get_vacancy_by_id(vid):
    conn = get_connection()
    row = conn.execute(
        "SELECT v.*, p.city, p.address FROM vacancies v JOIN pvz_points p ON v.pvz_id = p.id WHERE v.id = ?",
        (vid,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_vacancies_by_pvz(pvz_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM vacancies WHERE pvz_id = ? AND is_active = 1 ORDER BY created_at DESC",
        (pvz_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_active_vacancies():
    conn = get_connection()
    rows = conn.execute(
        "SELECT v.*, p.city, p.address FROM vacancies v JOIN pvz_points p ON v.pvz_id = p.id "
        "WHERE v.is_active = 1 ORDER BY v.created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def close_vacancy(vid):
    conn = get_connection()
    conn.execute("UPDATE vacancies SET is_active = 0 WHERE id = ?", (vid,))
    conn.commit()
    conn.close()


def count_active_vacancies():
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) c FROM vacancies WHERE is_active = 1").fetchone()['c']
    conn.close()
    return n


# === Отклики ===

def create_application(vacancy_id, user_id, cover_letter=None):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO applications (vacancy_id, user_id, cover_letter) VALUES (?, ?, ?)",
        (vacancy_id, user_id, cover_letter)
    )
    conn.commit()
    aid = cur.lastrowid
    conn.close()
    return aid


def has_applied(vacancy_id, user_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT 1 FROM applications WHERE vacancy_id = ? AND user_id = ?",
        (vacancy_id, user_id)
    ).fetchone()
    conn.close()
    return row is not None


def get_applications_by_vacancy(vid):
    conn = get_connection()
    rows = conn.execute(
        "SELECT a.*, u.first_name, u.username, u.phone FROM applications a "
        "LEFT JOIN users u ON a.user_id = u.telegram_id "
        "WHERE a.vacancy_id = ? ORDER BY a.created_at DESC",
        (vid,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_user_applications(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT a.*, v.title, v.salary_from, v.salary_to, p.city, p.address "
        "FROM applications a JOIN vacancies v ON a.vacancy_id = v.id "
        "JOIN pvz_points p ON v.pvz_id = p.id "
        "WHERE a.user_id = ? ORDER BY a.created_at DESC",
        (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_application_status(aid, status):
    conn = get_connection()
    conn.execute("UPDATE applications SET status = ? WHERE id = ?", (status, aid))
    conn.commit()
    conn.close()


def get_application_by_id(aid):
    conn = get_connection()
    row = conn.execute(
        "SELECT a.*, v.title, p.city, p.address FROM applications a "
        "JOIN vacancies v ON a.vacancy_id = v.id "
        "JOIN pvz_points p ON v.pvz_id = p.id WHERE a.id = ?",
        (aid,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def count_applications():
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) c FROM applications").fetchone()['c']
    conn.close()
    return n


# === Анкеты соискателей ===

def create_job_seeker(user_id, name, phone, birth_date=None, official=None,
                      term=None, city=None, comment=None):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO job_seekers (user_id, name, phone, birth_date, official, term, city, comment) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, name, phone, birth_date, official, term, city, comment)
    )
    conn.commit()
    sid = cur.lastrowid
    conn.close()
    return sid


def get_job_seekers(limit=50):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM job_seekers ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_user_job_seekers(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM job_seekers WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_job_seekers():
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) c FROM job_seekers").fetchone()['c']
    conn.close()
    return n


def update_seeker_status(sid, status):
    conn = get_connection()
    conn.execute("UPDATE job_seekers SET status = ? WHERE id = ?", (status, sid))
    conn.commit()
    conn.close()


# === Анкеты «Ищу работу в ПВЗ» ===

def create_pvz_seeker(user_id, name, phone, birth_date=None, city=None,
                      experience=None, citizenship=None, shifts=None,
                      salary_want=None, official=None, term=None, comment=None):
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO pvz_seekers (user_id, name, phone, birth_date, city, experience, "
        "citizenship, shifts, salary_want, official, term, comment) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, name, phone, birth_date, city, experience, citizenship,
         shifts, salary_want, official, term, comment)
    )
    conn.commit()
    sid = cur.lastrowid
    conn.close()
    return sid


def get_pvz_seekers(limit=50):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM pvz_seekers ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_user_pvz_seekers(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM pvz_seekers WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_pvz_seekers():
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) c FROM pvz_seekers").fetchone()['c']
    conn.close()
    return n


def update_pvz_seeker_status(sid, status):
    conn = get_connection()
    conn.execute("UPDATE pvz_seekers SET status = ? WHERE id = ?", (status, sid))
    conn.commit()
    conn.close()
