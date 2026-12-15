"""Общие обработчики команд."""
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from database import get_user, create_user, update_user_role
from keyboards import main_menu_keyboard, role_selection_keyboard
from config import ADMIN_IDS

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message):
    """Обработчик /start."""
    user = get_user(message.from_user.id)

    if user and user['role']:
        # Пользователь уже зарегистрирован
        role = user['role']
        # Если пользователь в списке админов — повысить роль
        if message.from_user.id in ADMIN_IDS:
            role = 'admin'
            update_user_role(message.from_user.id, 'admin')
        await message.answer(
            f"👋 С возвращением, {message.from_user.first_name}!\n\n"
            f"Ваша роль: {'💼 Работодатель' if role == 'admin' else '🔍 Соискатель'}",
            reply_markup=main_menu_keyboard(role)
        )
        return

    # Новая регистрация
    create_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username or "",
        first_name=message.from_user.first_name or "",
        role='applicant'
    )

    # Если в списке админов — сразу админ
    if message.from_user.id in ADMIN_IDS:
        update_user_role(message.from_user.id, 'admin')
        await message.answer(
            "👋 Добро пожаловать!\n\n"
            "Вы зарегистрированы как 💼 <b>Работодатель</b> (админ).",
            reply_markup=main_menu_keyboard('admin'),
            parse_mode="HTML"
        )
        return

    await message.answer(
        "👋 Добро пожаловать в бот подбора персонала на ПВЗ Ozon!\n\n"
        "📍 Сервис работает по <b>Свердловской области</b>.\n\n"
        "Выберите вашу роль:",
        reply_markup=role_selection_keyboard(),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("role_"))
async def callback_role(callback: CallbackQuery):
    """Обработка выбора роли."""
    role = callback.data.replace("role_", "")
    update_user_role(callback.from_user.id, role)

    role_text = "💼 Работодатель" if role == "admin" else "🔍 Соискатель"
    await callback.message.edit_text(
        f"✅ Роль установлена: <b>{role_text}</b>\n\n"
        f"Теперь используйте меню ниже.",
        parse_mode="HTML"
    )
    await callback.message.answer(
        "Главное меню:",
        reply_markup=main_menu_keyboard(role)
    )
    await callback.answer()


@router.message(Command("help"))
async def cmd_help(message: Message):
    """Обработчик /help."""
    user = get_user(message.from_user.id)
    role = user['role'] if user else 'applicant'

    if role == 'admin':
        text = (
            "📖 <b>Помощь для работодателя</b>\n\n"
            "📋 <b>Мои вакансии</b> — просмотр всех вакансий\n"
            "➕ <b>Создать вакансию</b> — добавить новую вакансию\n"
            "📊 <b>Статистика</b> — общая статистика\n"
            "📍 <b>Добавить ПВЗ</b> — добавить новую точку\n\n"
            "Команды:\n"
            "/start — начало работы\n"
            "/help — помощь\n"
            "/cancel — отменить текущее действие"
        )
    else:
        text = (
            "📖 <b>Помощь для соискателя</b>\n\n"
            "🔍 <b>Найти работу</b> — поиск вакансий по городу и ПВЗ\n"
            "📄 <b>Мои отклики</b> — статус ваших откликов\n"
            "👤 <b>Мой профиль</b> — ваши данные\n\n"
            "Команды:\n"
            "/start — начало работы\n"
            "/help — помощь\n"
            "/cancel — отменить текущее действие"
        )
    await message.answer(text, parse_mode="HTML")


@router.message(Command("cancel"))
async def cmd_cancel(message: Message):
    """Отмена текущего действия."""
    user = get_user(message.from_user.id)
    role = user['role'] if user else 'applicant'
    await message.answer(
        "❌ Действие отменено.",
        reply_markup=main_menu_keyboard(role)
    )


# === Обработчики кнопок главного меню ===

@router.message(F.text == "➕ Создать вакансию")
async def btn_create_vacancy(message: Message, state: FSMContext):
    """Кнопка «Создать вакансию»."""
    from handlers.admin import handle_create_vacancy
    await handle_create_vacancy(message, state)


@router.message(F.text == "📋 Мои вакансии")
async def btn_my_vacancies(message: Message):
    """Кнопка «Мои вакансии»."""
    from handlers.admin import handle_my_vacancies
    await handle_my_vacancies(message)


@router.message(F.text == "📊 Статистика")
async def btn_stats(message: Message):
    """Кнопка «Статистика»."""
    from handlers.admin import handle_stats
    await handle_stats(message)


@router.message(F.text == "📍 Добавить ПВЗ")
async def btn_add_pvz(message: Message, state: FSMContext):
    """Кнопка «Добавить ПВЗ»."""
    from handlers.admin import start_add_pvz
    await start_add_pvz(message, state)


@router.message(F.text == "🔍 Найти работу")
async def btn_find_job(message: Message, state: FSMContext):
    """Кнопка «Найти работу»."""
    from handlers.applicant import handle_find_job
    await handle_find_job(message, state)


@router.message(F.text == "📄 Мои отклики")
async def btn_my_applications(message: Message):
    """Кнопка «Мои отклики»."""
    from handlers.applicant import handle_my_applications
    await handle_my_applications(message)


@router.message(F.text == "👤 Мой профиль")
async def btn_my_profile(message: Message):
    """Кнопка «Мой профиль»."""
    from handlers.applicant import handle_my_profile
    await handle_my_profile(message)
