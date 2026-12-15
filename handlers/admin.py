"""Обработчики для админов (работодателей)."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import (
    get_user, get_all_cities, get_pvz_by_city, get_pvz_by_id,
    get_vacancies_by_pvz, create_vacancy, get_vacancy_by_id,
    get_applications_by_vacancy, update_application_status,
    get_all_applications_count, get_active_vacancies_count,
    add_pvz_point
)
from keyboards import (
    city_selection_keyboard, pvz_selection_keyboard,
    admin_vacancy_actions_keyboard, application_status_keyboard,
    main_menu_keyboard, schedule_keyboard, confirm_keyboard
)
from config import ADMIN_IDS

router = Router()


class VacancyStates(StatesGroup):
    """Состояния для создания вакансии."""
    select_city = State()
    select_pvz = State()
    title = State()
    salary_from = State()
    salary_to = State()
    schedule = State()
    description = State()


class PvzAddStates(StatesGroup):
    """Состояния для добавления ПВЗ."""
    city = State()
    address = State()
    coordinates = State()


# === Проверка админа ===

def is_admin(user_id):
    return user_id in ADMIN_IDS


# === Мои вакансии ===

async def handle_my_vacancies(message_or_callback):
    """Список вакансий админа."""
    cities = get_all_cities()
    if not cities:
        text = "📋 Пока нет добавленных ПВЗ. Добавьте сначала через «📍 Добавить ПВЗ»."
    else:
        text = "📋 Выберите город для просмотра вакансий:"

    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.edit_text(text, reply_markup=city_selection_keyboard())
        await message_or_callback.answer()
    else:
        await message_or_callback.answer(text, reply_markup=city_selection_keyboard())


# === Создание вакансии ===

async def handle_create_vacancy(message_or_callback, state: FSMContext):
    """Начало создания вакансии — выбор города."""
    cities = get_all_cities()
    if not cities:
        text = "😔 Сначала добавьте хотя бы один ПВЗ через «📍 Добавить ПВЗ»."
        if isinstance(message_or_callback, CallbackQuery):
            await message_or_callback.message.edit_text(text)
            await message_or_callback.answer()
        else:
            await message_or_callback.answer(text)
        return

    await state.set_state(VacancyStates.select_city)
    text = "➕ Создание вакансии\n\n📍 Выберите город ПВЗ:"

    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.edit_text(text, reply_markup=city_selection_keyboard())
        await message_or_callback.answer()
    else:
        await message_or_callback.answer(text, reply_markup=city_selection_keyboard())


# === Статистика ===

async def handle_stats(message_or_callback):
    """Показать статистику."""
    active_vacancies = get_active_vacancies_count()
    total_apps = get_all_applications_count()
    cities = get_all_cities()

    text = (
        f"📊 <b>Статистика</b>\n\n"
        f"🏙 Городов: {len(cities)}\n"
        f"💼 Активных вакансий: {active_vacancies}\n"
        f"📄 Всего откликов: {total_apps}\n"
    )

    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.edit_text(text, parse_mode="HTML")
        await message_or_callback.answer()
    else:
        await message_or_callback.answer(text, parse_mode="HTML")


# === Callback-обработчики ===

@router.callback_query(F.data.startswith("city_"), VacancyStates.select_city)
async def admin_city_selected(callback: CallbackQuery, state: FSMContext):
    """Город выбран при создании вакансии."""
    city = callback.data.replace("city_", "")
    await state.update_data(city=city)
    await state.set_state(VacancyStates.select_pvz)

    pvz_list = get_pvz_by_city(city)
    await callback.message.edit_text(
        f"📍 <b>{city}</b>\n\nВыберите ПВЗ:",
        reply_markup=pvz_selection_keyboard(city),
        parse_mode="HTML"
    )
    await callback.answer()




@router.callback_query(F.data == "back_to_cities", VacancyStates.select_pvz)
async def back_to_cities(callback: CallbackQuery, state: FSMContext):
    """Возврат к выбору города."""
    await state.set_state(VacancyStates.select_city)
    await callback.message.edit_text(
        "📍 Выберите город ПВЗ:",
        reply_markup=city_selection_keyboard()
    )
    await callback.answer()

@router.callback_query(F.data.startswith("pvz_"), VacancyStates.select_pvz)
async def admin_pvz_selected(callback: CallbackQuery, state: FSMContext):
    """ПВЗ выбран — запросить название вакансии."""
    pvz_id = int(callback.data.replace("pvz_", ""))
    await state.update_data(pvz_id=pvz_id)
    await state.set_state(VacancyStates.title)

    pvz = get_pvz_by_id(pvz_id)
    await callback.message.edit_text(
        f"📍 ПВЗ: <b>{pvz['address']}</b>\n\n"
        f"Введите название вакансии:\n"
        f"<i>Например: Оператор ПВЗ, Менеджер, Приёмщик</i>",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(VacancyStates.title)
async def process_vacancy_title(message: Message, state: FSMContext):
    """Название вакансии."""
    await state.update_data(title=message.text)
    await state.set_state(VacancyStates.salary_from)
    await message.answer(
        "💰 Введите минимальную зарплату (или 0 чтобы пропустить):"
    )


@router.message(VacancyStates.salary_from)
async def process_salary_from(message: Message, state: FSMContext):
    """Минимальная зарплата."""
    try:
        salary = int(message.text) if message.text != "0" else None
    except ValueError:
        await message.answer("❌ Введите число. Попробуйте ещё раз:")
        return

    await state.update_data(salary_from=salary)
    await state.set_state(VacancyStates.salary_to)
    await message.answer(
        "💰 Введите максимальную зарплату (или 0 чтобы пропустить):"
    )


@router.message(VacancyStates.salary_to)
async def process_salary_to(message: Message, state: FSMContext):
    """Максимальная зарплата."""
    try:
        salary = int(message.text) if message.text != "0" else None
    except ValueError:
        await message.answer("❌ Введите число. Попробуйте ещё раз:")
        return

    await state.update_data(salary_to=salary)
    await state.set_state(VacancyStates.schedule)
    await message.answer(
        "🕐 Выберите график работы:",
        reply_markup=schedule_keyboard()
    )


@router.callback_query(F.data.startswith("schedule_"), VacancyStates.schedule)
async def process_schedule(callback: CallbackQuery, state: FSMContext):
    """График работы."""
    schedule_map = {
        "schedule_2/2": "2/2",
        "schedule_5/2": "5/2",
        "schedule_1/1": "1/1 (сменный)",
        "schedule_flexible": "Гибкий",
    }
    schedule = schedule_map.get(callback.data, callback.data.replace("schedule_", ""))
    await state.update_data(schedule=schedule)
    await state.set_state(VacancyStates.description)
    await callback.message.edit_text(
        "📝 Введите описание вакансии (или /skip чтобы пропустить):"
    )
    await callback.answer()


@router.message(VacancyStates.description)
async def process_description(message: Message, state: FSMContext):
    """Описание вакансии — финальный шаг."""
    description = None if message.text == "/skip" else message.text
    data = await state.get_data()

    vacancy_id = create_vacancy(
        pvz_id=data['pvz_id'],
        title=data['title'],
        salary_from=data.get('salary_from'),
        salary_to=data.get('salary_to'),
        schedule=data.get('schedule'),
        description=description
    )
    await state.clear()

    await message.answer(
        f"✅ <b>Вакансия создана!</b>\n\n"
        f"💼 {data['title']}\n"
        f"📍 ПВЗ #{data['pvz_id']}\n"
        f"ID вакансии: {vacancy_id}",
        reply_markup=main_menu_keyboard('admin'),
        parse_mode="HTML"
    )


# === Просмотр откликов на вакансию ===

@router.callback_query(F.data.startswith("admin_apps_"))
async def callback_admin_apps(callback: CallbackQuery):
    """Просмотр откликов на вакансию."""
    vacancy_id = int(callback.data.replace("admin_apps_", ""))
    vacancy = get_vacancy_by_id(vacancy_id)
    apps = get_applications_by_vacancy(vacancy_id)

    if not apps:
        await callback.message.edit_text(
            f"💼 <b>{vacancy['title']}</b>\n\n"
            f"😔 Пока нет откликов на эту вакансию.",
            parse_mode="HTML"
        )
        await callback.answer()
        return

    status_emoji = {'new': '🆕', 'reviewed': '👁', 'accepted': '✅', 'rejected': '❌'}

    text = f"💼 <b>{vacancy['title']}</b>\n👥 Отклики ({len(apps)}):\n\n"
    buttons = []

    for app in apps:
        emoji = status_emoji.get(app['status'], '🆕')
        name = app['first_name'] or app['username'] or "Аноним"
        phone = app['phone'] or "не указан"
        text += (
            f"{emoji} <b>{name}</b>\n"
            f"   📱 {phone}\n"
            f"   🏙 {app.get('user_city', 'не указан')}\n"
        )
        if app['cover_letter']:
            text += f"   📝 {app['cover_letter'][:100]}\n"
        text += "\n"
        buttons.append([application_status_keyboard(app['id']).inline_keyboard[0][0],
                        application_status_keyboard(app['id']).inline_keyboard[0][1]])

    # Упростим — покажем текстом и кнопки для каждого
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb_buttons = []
    for app in apps:
        kb_buttons.append([
            InlineKeyboardButton(text=f"✅ {app['first_name'] or app['username']}", callback_data=f"status_accepted_{app['id']}"),
            InlineKeyboardButton(text=f"❌ Отклонить", callback_data=f"status_rejected_{app['id']}"),
        ])

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_buttons),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("status_"))
async def callback_update_status(callback: CallbackQuery):
    """Обновление статуса отклика."""
    parts = callback.data.split("_", 2)
    status = parts[1]
    app_id = int(parts[2])

    update_application_status(app_id, status)

    status_text = {'accepted': '✅ Принят', 'rejected': '❌ Отклонён', 'reviewed': '👁 Рассмотрен'}
    await callback.answer(f"Статус обновлён: {status_text.get(status, status)}", show_alert=True)


# === Добавление ПВЗ ===

async def handle_add_pvz(message_or_callback, state: FSMContext):
    """Начало добавления ПВЗ."""
    await state.set_state(PvzAddStates.city)
    text = "📍 <b>Добавление ПВЗ</b>\n\nВведите город:"

    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.edit_text(text, parse_mode="HTML")
        await message_or_callback.answer()
    else:
        await message_or_callback.answer(text, parse_mode="HTML")


@router.message(PvzAddStates.city)
async def process_pvz_city(message: Message, state: FSMContext):
    """Город для нового ПВЗ."""
    await state.update_data(city=message.text)
    await state.set_state(PvzAddStates.address)
    await message.answer("Введите точный адрес ПВЗ:")


@router.message(PvzAddStates.address)
async def process_pvz_address(message: Message, state: FSMContext):
    """Адрес нового ПВЗ."""
    data = await state.get_data()
    pvz_id = add_pvz_point(data['city'], message.text)
    await state.clear()

    await message.answer(
        f"✅ <b>ПВЗ добавлен!</b>\n\n"
        f"🏙 {data['city']}\n"
        f"📍 {message.text}\n"
        f"ID: {pvz_id}\n\n"
        f"Теперь можете создать вакансию для этого ПВЗ.",
        reply_markup=main_menu_keyboard('admin'),
        parse_mode="HTML"
    )


@router.message(PvzAddStates.coordinates)
async def process_pvz_coords(message: Message, state: FSMContext):
    """Координаты (опционально)."""
    await state.clear()
    await message.answer("✅ Координаты сохранены.", reply_markup=main_menu_keyboard('admin'))
