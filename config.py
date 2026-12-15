"""Конфигурация бота."""
import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

_admin_raw = os.getenv("ADMIN_IDS", "")
ADMIN_IDS = [int(x.strip()) for x in _admin_raw.split(",") if x.strip().isdigit()]

_group_raw = os.getenv("GROUP_CHAT_ID", "").strip()
GROUP_CHAT_ID = int(_group_raw) if _group_raw.lstrip("-").isdigit() else None

DATABASE_PATH = os.getenv("DATABASE_PATH", "data/bot.db")
PVZ_DATA_PATH = os.getenv("PVZ_DATA_PATH", "data/pvz_sverdlovsk.json")
