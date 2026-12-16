"""Слой доступа к данным (SQLite)."""
import os
import sqlite3
from contextlib import contextmanager

from config import DATABASE_PATH


@contextmanager
def db():
    """Контекстный менеджер соединения: коммит при успехе, откат при ошибке."""
    folder = os.path.dirname(DATABASE_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _rows(cur):
    try:
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()


def _row(cur):
    try:
        r = cur.fetchone()
        return dict(r) if r else None
    finally:
        cur.close()


# ==================== СХЕМА ====================

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    role        TEXT DEFAULT 'applicant',
    phone       TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pvz_points (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    city       TEXT NOT NULL,
    address    TEXT NOT NULL,
    lat        REAL,
    lon        REAL,
    ozon_code  TEXT,
    is_active  INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS vacancies (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    pvz_id        INTEGER REFERENCES pvz_points(id),
    title         TEXT NOT NULL,
    salary_from   INTEGER,
    salary_to     INTEGER,
    schedule      TEXT,
    description   TEXT,
    contact_name  TEXT,
    contact_phone TEXT,
    is_active     INTEGER DEFAULT 1,
    owner_id      INTEGER,
    created_at    TEXT DEFAULT (datetime('now')),
    microdistrict TEXT
);

CREATE TABLE IF NOT EXISTS applications (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    vacancy_id   INTEGER NOT NULL REFERENCES vacancies(id),
    user_id      INTEGER NOT NULL,
    cover_letter TEXT,
    status       TEXT DEFAULT 'new',
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS seeker_offers (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    seeker_id    INTEGER NOT NULL,
    seeker_user  INTEGER NOT NULL,
    employer_id  INTEGER NOT NULL,
    vacancy_id   INTEGER,
    message      TEXT,
    status       TEXT DEFAULT 'new',
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pvz_seekers (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    name         TEXT NOT NULL,
    phone        TEXT NOT NULL,
    birth_date   TEXT,
    city         TEXT,
    microdistrict TEXT,
    experience   TEXT,
    citizenship  TEXT,
    shifts       TEXT,
    salary_want  INTEGER,
    official     TEXT,
    term         TEXT,
    comment      TEXT,
    status       TEXT DEFAULT 'new',
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id      INTEGER PRIMARY KEY,
    notify_apps  INTEGER DEFAULT 1,
    show_phone   INTEGER DEFAULT 1,
    compact      INTEGER DEFAULT 0,
    quiet_from   TEXT,
    quiet_to     TEXT
);

CREATE INDEX IF NOT EXISTS idx_pvz_city    ON pvz_points(city);
CREATE INDEX IF NOT EXISTS idx_vac_pvz     ON vacancies(pvz_id);
CREATE INDEX IF NOT EXISTS idx_app_vac     ON applications(vacancy_id);
CREATE INDEX IF NOT EXISTS idx_app_user    ON applications(user_id);
CREATE INDEX IF NOT EXISTS idx_seeker_user ON pvz_seekers(user_id);
"""

# Колонки, добавленные позже — для миграции старых баз
MIGRATIONS = {
    "vacancies": {
        "contact_name": "TEXT",
        "contact_phone": "TEXT",
        "owner_id": "INTEGER",
        "microdistrict": "TEXT",
    },
    "pvz_seekers": {
        "microdistrict": "TEXT",
    },
}


def init_db():
    """Создаёт схему и догоняет старые базы миграциями."""
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        for table, columns in MIGRATIONS.items():
            existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            for name, sql_type in columns.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
        _relax_pvz_not_null(conn)


def _relax_pvz_not_null(conn):
    """Старая схема требовала pvz_id NOT NULL — пересоздаём таблицу без этого."""
    info = list(conn.execute("PRAGMA table_info(vacancies)"))
    pvz_col = next((r for r in info if r[1] == "pvz_id"), None)
    if not pvz_col or pvz_col[3] == 0:  # уже nullable
        return
    cols = [r[1] for r in info]
    col_list = ", ".join(cols)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("""
        CREATE TABLE vacancies_new (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            pvz_id        INTEGER REFERENCES pvz_points(id),
            title         TEXT NOT NULL,
            salary_from   INTEGER,
            salary_to     INTEGER,
            schedule      TEXT,
            description   TEXT,
            contact_name  TEXT,
            contact_phone TEXT,
            is_active     INTEGER DEFAULT 1,
            owner_id      INTEGER,
            created_at    TEXT DEFAULT (datetime('now')),
            microdistrict TEXT
        )
    """)
    conn.execute(f"INSERT INTO vacancies_new ({col_list}) SELECT {col_list} FROM vacancies")
    conn.execute("DROP TABLE vacancies")
    conn.execute("ALTER TABLE vacancies_new RENAME TO vacancies")
    conn.execute("PRAGMA foreign_keys = ON")


# ==================== ПОЛЬЗОВАТЕЛИ ====================

def get_user(tid: int):
    with db() as conn:
        return _row(conn.execute("SELECT * FROM users WHERE telegram_id = ?", (tid,)))


def upsert_user(tid: int, username: str, first_name: str):
    with db() as conn:
        conn.execute(
            "INSERT INTO users (telegram_id, username, first_name) VALUES (?, ?, ?) "
            "ON CONFLICT(telegram_id) DO UPDATE SET username = excluded.username, "
            "first_name = excluded.first_name",
            (tid, username, first_name),
        )


DEFAULT_SETTINGS = {
    "notify_apps": 1,
    "show_phone": 1,
    "compact": 0,
    "quiet_from": None,
    "quiet_to": None,
}


def get_settings(user_id: int) -> dict:
    """Настройки пользователя; если записи нет — значения по умолчанию."""
    with db() as conn:
        row = _row(conn.execute(
            "SELECT * FROM user_settings WHERE user_id = ?", (user_id,)
        ))
    if not row:
        return dict(DEFAULT_SETTINGS)
    out = dict(DEFAULT_SETTINGS)
    out.update({k: v for k, v in row.items() if k != "user_id"})
    return out


def set_setting(user_id: int, key: str, value) -> None:
    """Меняет одну настройку. Ключ проверяется по белому списку."""
    if key not in DEFAULT_SETTINGS:
        raise ValueError(f"Неизвестная настройка: {key}")
    with db() as conn:
        conn.execute(
            "INSERT INTO user_settings (user_id) VALUES (?) "
            "ON CONFLICT(user_id) DO NOTHING", (user_id,)
        )
        conn.execute(
            f"UPDATE user_settings SET {key} = ? WHERE user_id = ?", (value, user_id)
        )


def toggle_setting(user_id: int, key: str) -> int:
    """Переключает 0/1 и возвращает новое значение."""
    current = get_settings(user_id).get(key, 0)
    new = 0 if current else 1
    set_setting(user_id, key, new)
    return new


def set_user_role(tid: int, role: str):
    """Сохраняет роль. Если пользователя ещё нет в базе — создаёт запись."""
    with db() as conn:
        cur = conn.execute("UPDATE users SET role = ? WHERE telegram_id = ?", (role, tid))
        if cur.rowcount == 0:
            conn.execute(
                "INSERT INTO users (telegram_id, role) VALUES (?, ?)", (tid, role)
            )


# ==================== ПВЗ ====================

def get_cities():
    with db() as conn:
        return [r["city"] for r in conn.execute(
            "SELECT DISTINCT city FROM pvz_points WHERE is_active = 1 ORDER BY city"
        )]


def get_pvz_by_city(city: str):
    with db() as conn:
        return _rows(conn.execute(
            "SELECT * FROM pvz_points WHERE city = ? AND is_active = 1 ORDER BY address",
            (city,),
        ))


def get_pvz(pvz_id: int):
    with db() as conn:
        return _row(conn.execute("SELECT * FROM pvz_points WHERE id = ?", (pvz_id,)))


def add_pvz(city: str, address: str):
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO pvz_points (city, address) VALUES (?, ?)", (city, address)
        )
        return cur.lastrowid


def count_pvz() -> int:
    with db() as conn:
        return conn.execute("SELECT COUNT(*) FROM pvz_points WHERE is_active = 1").fetchone()[0]


# ==================== ВАКАНСИИ ====================

def create_vacancy(pvz_id, title: str, salary_from=None, salary_to=None,
                   schedule=None, description=None, contact_name=None,
                   contact_phone=None, owner_id=None, microdistrict=None) -> int:
    with db() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(vacancies)")}
        if "microdistrict" in cols:
            cur = conn.execute(
                "INSERT INTO vacancies (pvz_id, title, salary_from, salary_to, schedule, "
                "description, contact_name, contact_phone, owner_id, microdistrict) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pvz_id, title, salary_from, salary_to, schedule, description,
                 contact_name, contact_phone, owner_id, microdistrict),
            )
        else:
            cur = conn.execute(
                "INSERT INTO vacancies (pvz_id, title, salary_from, salary_to, schedule, "
                "description, contact_name, contact_phone, owner_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pvz_id, title, salary_from, salary_to, schedule, description,
                 contact_name, contact_phone, owner_id),
            )
        return cur.lastrowid


def get_vacancy(vid: int):
    with db() as conn:
        return _row(conn.execute(
            "SELECT v.*, p.city, p.address FROM vacancies v "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id WHERE v.id = ?", (vid,)
        ))


def get_vacancies_by_pvz(pvz_id: int):
    with db() as conn:
        return _rows(conn.execute(
            "SELECT * FROM vacancies WHERE pvz_id = ? AND is_active = 1 "
            "ORDER BY created_at DESC", (pvz_id,)
        ))


def get_vacancies_by_city(city: str):
    """Все активные вакансии города, новые сверху."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT v.*, COALESCE(p.city, 'Екатеринбург') AS city, p.address "
            "FROM vacancies v "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id "
            "WHERE v.is_active = 1 AND COALESCE(p.city, 'Екатеринбург') = ? "
            "ORDER BY v.created_at DESC", (city,)
        ))


def get_vacancies_by_microdistrict(microdistrict: str, city: str = "Екатеринбург"):
    """Активные вакансии конкретного микрорайона, новые сверху."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT v.*, COALESCE(p.city, 'Екатеринбург') AS city, p.address "
            "FROM vacancies v "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id "
            "WHERE v.is_active = 1 AND v.microdistrict = ? "
            "AND COALESCE(p.city, 'Екатеринбург') = ? "
            "ORDER BY v.created_at DESC", (microdistrict, city)
        ))


def get_vacancy_microdistricts(city: str = "Екатеринбург"):
    """Микрорайоны, в которых есть активные вакансии."""
    with db() as conn:
        rows = conn.execute(
            "SELECT DISTINCT v.microdistrict FROM vacancies v "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id "
            "WHERE v.is_active = 1 AND v.microdistrict IS NOT NULL "
            "AND COALESCE(p.city, 'Екатеринбург') = ?", (city,)
        )
        return [r[0] for r in rows if r[0]]


def get_active_vacancies(limit: int = 50):
    """Все активные вакансии. LEFT JOIN — вакансии без ПВЗ тоже видны."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT v.*, COALESCE(p.city, 'Екатеринбург') AS city, p.address "
            "FROM vacancies v "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id "
            "WHERE v.is_active = 1 ORDER BY v.created_at DESC LIMIT ?", (limit,)
        ))


def claim_orphan_vacancies(owner_id: int) -> int:
    """Проставляет владельца вакансиям, созданным до появления owner_id."""
    with db() as conn:
        cur = conn.execute(
            "UPDATE vacancies SET owner_id = ? WHERE owner_id IS NULL", (owner_id,)
        )
        return cur.rowcount


def get_vacancies_by_owner(owner_id: int, limit: int = 50):
    """Вакансии конкретного работодателя, новые сверху."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT v.*, COALESCE(p.city, 'Екатеринбург') AS city, p.address "
            "FROM vacancies v "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id "
            "WHERE v.is_active = 1 AND v.owner_id = ? "
            "ORDER BY v.created_at DESC LIMIT ?", (owner_id, limit)
        ))


def update_vacancy(vid: int, owner_id: int, **fields) -> bool:
    """Обновляет поля вакансии, только если она принадлежит этому работодателю."""
    allowed = {"title", "salary_from", "salary_to", "schedule", "description",
               "contact_name", "contact_phone", "microdistrict"}
    sets, values = [], []
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key} = ?")
            values.append(value)
    if not sets:
        return False
    values.extend([vid, owner_id])
    with db() as conn:
        cur = conn.execute(
            f"UPDATE vacancies SET {', '.join(sets)} WHERE id = ? AND owner_id = ?",
            values,
        )
        return cur.rowcount > 0


def close_vacancy(vid: int):
    with db() as conn:
        conn.execute("UPDATE vacancies SET is_active = 0 WHERE id = ?", (vid,))


def count_vacancies() -> int:
    with db() as conn:
        return conn.execute("SELECT COUNT(*) FROM vacancies WHERE is_active = 1").fetchone()[0]


# ==================== ОТКЛИКИ ====================

def create_application(vacancy_id: int, user_id: int, cover_letter=None) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO applications (vacancy_id, user_id, cover_letter) VALUES (?, ?, ?)",
            (vacancy_id, user_id, cover_letter),
        )
        return cur.lastrowid


def get_vacancy_owner(vacancy_id: int):
    """Telegram ID работодателя, создавшего вакансию."""
    with db() as conn:
        row = conn.execute(
            "SELECT owner_id FROM vacancies WHERE id = ?", (vacancy_id,)
        ).fetchone()
        return row["owner_id"] if row else None


def has_applied(vacancy_id: int, user_id: int) -> bool:
    with db() as conn:
        return conn.execute(
            "SELECT 1 FROM applications WHERE vacancy_id = ? AND user_id = ?",
            (vacancy_id, user_id),
        ).fetchone() is not None


def get_applications(vacancy_id: int):
    """Отклики вакансии вместе с анкетой соискателя."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT a.*, u.first_name, u.username, "
            "       s.name AS s_name, s.phone AS s_phone, s.birth_date AS s_birth, "
            "       s.city AS s_city, s.experience AS s_exp, s.citizenship AS s_cit, "
            "       s.shifts AS s_shifts, s.salary_want AS s_salary, "
            "       s.official AS s_official, s.term AS s_term, s.comment AS s_comment "
            "FROM applications a "
            "LEFT JOIN users u ON a.user_id = u.telegram_id "
            "LEFT JOIN pvz_seekers s ON s.user_id = a.user_id "
            "WHERE a.vacancy_id = ? "
            "ORDER BY a.created_at DESC", (vacancy_id,)
        ))


def get_applications_by_owner(owner_id: int, limit: int = 50):
    """Все отклики на вакансии работодателя, новые сверху.

    Если у вакансии не записан владелец (старые вакансии), отклик всё равно
    показывается — иначе работодатель их не увидит.
    """
    with db() as conn:
        return _rows(conn.execute(
            "SELECT a.*, v.title, v.microdistrict AS vac_md, "
            "       COALESCE(p.city, 'Екатеринбург') AS city, p.address, "
            "       u.first_name, u.username, "
            "       s.name AS s_name, s.phone AS s_phone, s.birth_date AS s_birth, "
            "       s.city AS s_city, s.experience AS s_exp, s.citizenship AS s_cit, "
            "       s.shifts AS s_shifts, s.salary_want AS s_salary, "
            "       s.official AS s_official, s.term AS s_term, s.comment AS s_comment "
            "FROM applications a "
            "JOIN vacancies v ON a.vacancy_id = v.id "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id "
            "LEFT JOIN users u ON a.user_id = u.telegram_id "
            "LEFT JOIN pvz_seekers s ON s.user_id = a.user_id "
            "WHERE v.owner_id = ? "
            "ORDER BY a.created_at DESC LIMIT ?", (owner_id, limit)
        ))


def get_application(aid: int):
    with db() as conn:
        return _row(conn.execute(
            "SELECT a.*, v.title, v.microdistrict AS vac_md, "
            "       p.city, p.address FROM applications a "
            "LEFT JOIN vacancies v ON a.vacancy_id = v.id "
            "LEFT JOIN pvz_points p ON v.pvz_id = p.id WHERE a.id = ?", (aid,)
        ))


def get_user_applications(user_id: int):
    """Отклики соискателя с полными данными вакансии и работодателя."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT a.*, v.title, v.salary_from, v.salary_to, v.schedule, "
            "       v.description, v.contact_name, v.contact_phone, v.is_active, "
            "       v.created_at AS vac_created, "
            "       p.city, p.address "
            "FROM applications a "
            "JOIN vacancies v ON a.vacancy_id = v.id "
            "JOIN pvz_points p ON v.pvz_id = p.id "
            "WHERE a.user_id = ? ORDER BY a.created_at DESC", (user_id,)
        ))


def delete_application(aid: int, user_id: int) -> bool:
    """Удаляет отклик, только если он принадлежит этому пользователю."""
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM applications WHERE id = ? AND user_id = ?", (aid, user_id)
        )
        return cur.rowcount > 0


def delete_application_by_owner(aid: int, owner_id: int) -> bool:
    """Удаляет отклик, только если вакансия принадлежит этому работодателю."""
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM applications WHERE id = ? AND vacancy_id IN "
            "(SELECT id FROM vacancies WHERE owner_id = ?)", (aid, owner_id)
        )
        return cur.rowcount > 0


def set_application_status(aid: int, status: str) -> bool:
    with db() as conn:
        cur = conn.execute("UPDATE applications SET status = ? WHERE id = ?", (status, aid))
        return cur.rowcount > 0


def count_applications() -> int:
    with db() as conn:
        return conn.execute("SELECT COUNT(*) FROM applications").fetchone()[0]


# ==================== АНКЕТЫ «ИЩУ РАБОТУ В ПВЗ» ====================

def create_pvz_seeker(user_id: int, name: str, phone: str, birth_date=None,
                      city=None, experience=None, citizenship=None, shifts=None,
                      salary_want=None, official=None, term=None, comment=None,
                      microdistrict=None) -> int:
    with db() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(pvz_seekers)")}
        if "microdistrict" in cols:
            cur = conn.execute(
                "INSERT INTO pvz_seekers (user_id, name, phone, birth_date, city, "
                "microdistrict, experience, citizenship, shifts, salary_want, official, "
                "term, comment) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, name, phone, birth_date, city, microdistrict, experience,
                 citizenship, shifts, salary_want, official, term, comment),
            )
        else:
            cur = conn.execute(
                "INSERT INTO pvz_seekers (user_id, name, phone, birth_date, city, experience, "
                "citizenship, shifts, salary_want, official, term, comment) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, name, phone, birth_date, city, experience, citizenship,
                 shifts, salary_want, official, term, comment),
            )
        return cur.lastrowid


def user_has_active_seeker(user_id: int) -> bool:
    """Есть ли у пользователя неудалённая анкета."""
    with db() as conn:
        return conn.execute(
            "SELECT 1 FROM pvz_seekers WHERE user_id = ? AND status != 'deleted' LIMIT 1",
            (user_id,),
        ).fetchone() is not None


MAX_ACTIVE_VACANCIES = 3


def count_user_active_vacancies(user_id: int) -> int:
    """Сколько активных вакансий у работодателя."""
    with db() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM vacancies WHERE owner_id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()[0]


def user_has_active_vacancy(user_id: int) -> bool:
    """Достигнут ли лимит активных вакансий (MAX_ACTIVE_VACANCIES)."""
    return count_user_active_vacancies(user_id) >= MAX_ACTIVE_VACANCIES


def get_pvz_seekers(limit: int = 50):
    with db() as conn:
        return _rows(conn.execute(
            "SELECT * FROM pvz_seekers WHERE status != 'deleted' "
            "ORDER BY created_at DESC LIMIT ?", (limit,)
        ))


def get_user_pvz_seekers(user_id: int):
    with db() as conn:
        return _rows(conn.execute(
            "SELECT * FROM pvz_seekers WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
        ))


def set_pvz_seeker_status(sid: int, status: str):
    with db() as conn:
        conn.execute("UPDATE pvz_seekers SET status = ? WHERE id = ?", (status, sid))


def get_pvz_seekers_by_city(city: str):
    """Активные анкеты города, новые сверху."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT * FROM pvz_seekers WHERE city = ? AND status != 'deleted' "
            "ORDER BY created_at DESC", (city,)
        ))


def get_seeker_cities():
    """Города, в которых есть анкеты."""
    with db() as conn:
        return [r["city"] for r in conn.execute(
            "SELECT DISTINCT city FROM pvz_seekers "
            "WHERE city IS NOT NULL AND city != '' AND status != 'deleted' "
            "ORDER BY city"
        )]


def get_pvz_seeker(sid: int):
    with db() as conn:
        return _row(conn.execute("SELECT * FROM pvz_seekers WHERE id = ?", (sid,)))


def create_seeker_offer(seeker_id: int, seeker_user: int, employer_id: int,
                        vacancy_id=None, message=None) -> int:
    """Отклик работодателя на анкету соискателя."""
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO seeker_offers (seeker_id, seeker_user, employer_id, vacancy_id, message) "
            "VALUES (?, ?, ?, ?, ?)",
            (seeker_id, seeker_user, employer_id, vacancy_id, message),
        )
        return cur.lastrowid


def has_offered(seeker_id: int, employer_id: int) -> bool:
    with db() as conn:
        return conn.execute(
            "SELECT 1 FROM seeker_offers WHERE seeker_id = ? AND employer_id = ?",
            (seeker_id, employer_id),
        ).fetchone() is not None


def get_seeker_offers(seeker_user: int):
    """Отклики работодателей на анкеты соискателя."""
    with db() as conn:
        return _rows(conn.execute(
            "SELECT o.*, s.name AS s_name, v.title AS vac_title, "
            "       v.contact_name, v.contact_phone, v.schedule "
            "FROM seeker_offers o "
            "LEFT JOIN pvz_seekers s ON o.seeker_id = s.id "
            "LEFT JOIN vacancies v ON o.vacancy_id = v.id "
            "WHERE o.seeker_user = ? ORDER BY o.created_at DESC", (seeker_user,)
        ))


def delete_pvz_seeker(sid: int, user_id: int) -> bool:
    """Удаляет анкету, только если она принадлежит этому пользователю."""
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM pvz_seekers WHERE id = ? AND user_id = ?", (sid, user_id)
        )
        return cur.rowcount > 0


def count_pvz_seekers() -> int:
    with db() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM pvz_seekers WHERE status != 'deleted'"
        ).fetchone()[0]
