"""Конфигурация приложения."""
import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")

ADMIN_IDS: list[int] = [
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().lstrip("-").isdigit()
]

_group = os.getenv("GROUP_CHAT_ID", "").strip()
GROUP_CHAT_ID: int | None = int(_group) if _group.lstrip("-").isdigit() else None

DATABASE_PATH: str = os.getenv("DATABASE_PATH", "data/bot.db")
PVZ_DATA_PATH: str = os.getenv("PVZ_DATA_PATH", "data/pvz_sverdlovsk.json")
