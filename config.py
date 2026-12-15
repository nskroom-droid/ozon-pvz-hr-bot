"""Конфигурация бота."""
import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]
GROUP_CHAT_ID = os.getenv("GROUP_CHAT_ID", "")  # ID группы для уведомлений
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/bot.db")
PVZ_DATA_PATH = os.getenv("PVZ_DATA_PATH", "data/pvz_sverdlovsk.json")
