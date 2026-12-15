"""Ozon ПВЗ HR Bot — точка входа."""
import asyncio
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

from config import BOT_TOKEN, ADMIN_IDS, GROUP_CHAT_ID
from database import init_db
from handlers import common, applicant, admin

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


async def on_startup(bot: Bot):
    """Действия при запуске бота."""
    init_db()
    logger.info("База данных инициализирована")

    try:
        from data_loader import load_pvz_from_json
        load_pvz_from_json()
        logger.info("ПВЗ загружены из JSON")
    except Exception as e:
        logger.warning(f"Не удалось загрузить ПВЗ из JSON: {e}")

    bot_info = await bot.get_me()
    logger.info(f"Бот @{bot_info.username} запущен")
    if ADMIN_IDS:
        logger.info(f"Админы: {ADMIN_IDS}")
    if GROUP_CHAT_ID:
        logger.info(f"Группа уведомлений: {GROUP_CHAT_ID}")


async def on_shutdown(bot: Bot):
    """Действия при остановке бота."""
    logger.info("Бот остановлен")


async def main():
    """Главная функция."""
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        logger.error("❌ Укажите BOT_TOKEN в .env файле!")
        return

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Порядок важен: admin раньше applicant,
    # иначе applicant перехватит city_/pvz_ callback'и админа
    dp.include_router(common.router)
    dp.include_router(admin.router)
    dp.include_router(applicant.router)

    # === Кнопки главного меню (админ) ===

    @dp.message(F.text == "➕ Создать вакансию")
    async def btn_create_vacancy(message: Message, state: FSMContext):
        await admin.handle_create_vacancy(message, state)

    @dp.message(F.text == "📋 Мои вакансии")
    async def btn_my_vacancies(message: Message):
        await admin.handle_my_vacancies(message)

    @dp.message(F.text == "📊 Статистика")
    async def btn_stats(message: Message):
        await admin.handle_stats(message)

    @dp.message(F.text == "📍 Добавить ПВЗ")
    async def btn_add_pvz(message: Message, state: FSMContext):
        await admin.handle_add_pvz(message, state)

    # === Кнопки главного меню (соискатель) ===

    @dp.message(F.text == "🔍 Найти работу")
    async def btn_find_job(message: Message, state: FSMContext):
        await applicant.handle_find_job(message, state)

    @dp.message(F.text == "📄 Мои отклики")
    async def btn_my_applications(message: Message):
        from database import get_user_applications
        apps = get_user_applications(message.from_user.id)
        if not apps:
            await message.answer("📄 У вас пока нет откликов.")
            return

        status_text = {'new': '🆕 Новый', 'reviewed': '👁 Рассмотрен', 'accepted': '✅ Принят', 'rejected': '❌ Отклонён'}
        text = "📄 <b>Ваши отклики:</b>\n\n"
        for app in apps:
            status = status_text.get(app['status'], '🆕 Новый')
            salary = ""
            if app['salary_from'] and app['salary_to']:
                salary = f" | {app['salary_from']}–{app['salary_to']}₽"
            text += f"{status} <b>{app['title']}</b>{salary}\n   📍 {app['address']}, {app['city']}\n\n"
        await message.answer(text, parse_mode="HTML")

    @dp.message(F.text == "👤 Мой профиль")
    async def btn_my_profile(message: Message):
        from database import get_user
        user = get_user(message.from_user.id)
        if user:
            text = (
                f"👤 <b>Ваш профиль</b>\n\n"
                f"📛 Имя: {user['first_name'] or 'не указано'}\n"
                f"🆔 Telegram: @{user['username'] or 'не указан'}\n"
                f"🏙 Город: {user['city'] or 'не указан'}\n"
                f"📱 Телефон: {user['phone'] or 'не указан'}\n"
                f"📅 Регистрация: {user['created_at']}\n"
            )
            await message.answer(text, parse_mode="HTML")

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    logger.info("Запуск бота...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
