import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
HR_CHAT_ID = int(os.getenv("HR_CHAT_ID", "0"))
DB_PATH = os.getenv("DB_PATH", "pvz_hr.db")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
INIT_DATA_TTL = 86400  # сутки
HR_SECRET = os.getenv("HR_SECRET", "")  # X-HR-Secret для HR-эндпоинтов
