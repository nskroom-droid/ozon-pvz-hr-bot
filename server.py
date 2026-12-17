"""Точка входа: aiohttp API + aiogram бот в одном процессе."""
import asyncio, logging, os
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

import db as D
import api
from auth import auth_middleware
from config import BOT_TOKEN, HR_CHAT_ID, HOST, PORT

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("pvz")

WEBAPP_URL = os.getenv("WEBAPP_URL", "https://pvz-hr-i5wntcty.agent.mira.tg")

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

@dp.message(CommandStart())
async def start(m: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть приложение", web_app=WebAppInfo(url=WEBAPP_URL))
    ]])
    await m.answer("Привет! Открой приложение — там вакансии ПВЗ и анкета.", reply_markup=kb)

async def notify_hr(user: dict, vacancy_id: str):
    if not HR_CHAT_ID:
        return
    try:
        await bot.send_message(
            HR_CHAT_ID,
            f"Новый отклик\nКандидат: {user.get('first_name','')} @{user.get('username','—')}\n"
            f"tg_id: {user['id']}\nВакансия: {vacancy_id}")
    except Exception as e:
        log.warning("notify failed: %s", e)

async def main():
    await D.init_db()
    app = web.Application(middlewares=[auth_middleware()])
    app["notify"] = lambda u, v: asyncio.create_task(notify_hr(u, v))
    api.setup_routes(app)
    async def index(request):
        return web.FileResponse("static/index.html")

    app.router.add_get("/", index)
    app.router.add_static("/", "static")

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, HOST, PORT)
    await site.start()
    log.info("API on %s:%s", HOST, PORT)

    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
