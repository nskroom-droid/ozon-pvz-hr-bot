import aiosqlite
from contextlib import asynccontextmanager
from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  tg_id      INTEGER PRIMARY KEY,
  username   TEXT,
  role       TEXT DEFAULT 'cand',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS anketa (
  tg_id      INTEGER PRIMARY KEY REFERENCES users(tg_id),
  name TEXT, phone TEXT, city TEXT, age INTEGER,
  exp TEXT, about TEXT,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS vacancies (
  id         TEXT PRIMARY KEY,
  owner_id   INTEGER,
  title TEXT, city TEXT, pay TEXT, type TEXT,
  tags       TEXT,
  descr      TEXT,
  active     INTEGER DEFAULT 1,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS applications (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  tg_id      INTEGER REFERENCES users(tg_id),
  vacancy_id TEXT REFERENCES vacancies(id),
  status     TEXT DEFAULT 'sent',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(tg_id, vacancy_id)
);
CREATE INDEX IF NOT EXISTS idx_app_tg ON applications(tg_id);
CREATE INDEX IF NOT EXISTS idx_vac_owner ON vacancies(owner_id);
"""

SEED = [
    ("ekb-1", "Оператор ПВЗ", "Екатеринбург, ул. Малышева 51", "от 45 000 ₽", "Полная занятость", '[["cal","2/2"],["cap","обучение"]]'),
    ("ekb-2", "Оператор ПВЗ", "Екатеринбург, Вайнера 10", "от 42 000 ₽", "Полная занятость", '[["cal","5/2"],["metro","рядом с метро"]]'),
    ("ekb-3", "Старший оператор ПВЗ", "Екатеринбург, ул. Ленина 24", "от 52 000 ₽", "Полная занятость", '[["cal","2/2"],["star","опыт 1 год+"]]'),
]

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        for v in SEED:
            await db.execute(
                "INSERT OR IGNORE INTO vacancies (id, owner_id, title, city, pay, type, tags) "
                "VALUES (?, NULL, ?, ?, ?, ?, ?)", v)
        await db.commit()

@asynccontextmanager
async def connect():
    """Соединение на время запроса: открывается и закрывается в одном event loop."""
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    try:
        yield db
    finally:
        await db.close()
