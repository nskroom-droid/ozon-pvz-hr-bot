"""Обработчики для соискателей."""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import (
    get_user, get_all_cities, get_pvz_by_city, get_pvz_by_id,
    get_vacancies_by_pvz, get_vacancy_by_id, create_application,
    has_applied, get_user_applications, update_user_phone
)
from keyboards import (
    city_selection_keyboard, pvz_selection_keyboard,
    vacancy_list_keyboard, vacancy_actions_keyboard, main_menu_keyboard
)

router = Router()


class ApplicationStates(StatesGroup):
    """Состояния для отклика."""
    cover_letter = F


# === Главное меню соискателя ===

async def handle_find_job(message_or_callback, state=None):
    """Поиск работы — выбор города."""
    cities = get_all_cities()
    if not cities:
        text = "😔 Пока нет доступных вакансий в системе."
    else:
        text = "📍 Выберите город:"

    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.edit_text(text, reply_markup=city_selection_keyboard())
        await message_or_callback.answer()
    else:
        await message_or_callback.answer(text, reply_markup=city_selection_keyboard())


# === Callback-обработчики ===

@router.callback_query(F.data == "choose_city")
async def callback_choose_city(callback: CallbackQuery):
    """Выбор города."""
    await handle_find_job(callback)


@router.callback_query(F.data.startswith("city_"))
async def callback_city_selected(callback: CallbackQuery):
    """Город выбран — показать ПВЗ."""
    city = callback.data.replace("city_", "")
    pvz_list = get_pvz_by_city(city)

    if not pvz_list:
        await callback.message.edit_text(
            f"😔 В городе {city} пока нет ПВЗ с вакансиями.",
            reply_markup=city_selection_keyboard()
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        f"📍 <b>{city}</b>\n\nВыберите пункт выдачи:",
        reply_markup=pvz_selection_keyboard(city),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("pvz_"))
async def callback_pvz_selected(callback: CallbackQuery):
    """ПВЗ выбран — показать вакансии."""
    pvz_id = int(callback.data.replace("pvz_", ""))
    pvz = get_pvz_by_id(pvz_id)
    vacancies = get_vacancies_by_pvz(pvz_id)

    if not vacancies:
        await callback.message.edit_text(
            f"📍 <b>{pvz['address']}</b>\n\n"
            f"😔 Пока нет активных вакансий в этом ПВЗ.",
            reply_markup=pvz_selection_keyboard(pvz['city']),
            parse_mode="HTML"
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        f"📍 <b>{pvz['address']}</b>\n"
        f"🏙 {pvz['city']}\n\n"
        f"Доступные вакансии ({len(vacancies)}):",
        reply_markup=vacancy_list_keyboard(pvz_id),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vacancy_"))
async def callback_vacancy_selected(callback: CallbackQuery):
    """Вакансия выбрана — показать детали."""
    vacancy_id = int(callback.data.replace("vacancy_", ""))
    vacancy = get_vacancy_by_id(vacancy_id)

    if not vacancy:
        await callback.answer("Вакансия не найдена", show_alert=True)
        return

    already = has_applied(callback.from_user.id, vacancy_id)

    salary_text = "Не указана"
    if vacancy['salary_from'] and vacancy['salary_to']:
        salary_text = f"{vacancy['salary_from']}–{vacancy['salary_to']}₽"
    elif vacancy['salary_from']:
        salary_text = f"от {vacancy['salary_from']}₽"
    elif vacancy['salary_to']:
        salary_text = f"до {vacancy['salary_to']}₽"

    text = (
        f"💼 <b>{vacancy['title']}</b>\n\n"
        f"📍 <b>Адрес:</b> {vacancy['address']}\n"
        f"🏙 <b>Город:</b> {vacancy['city']}\n"
        f"💰 <b>Зарплата:</b> {salary_text}\n"
    )
    if vacancy['schedule']:
        text += f"🕐 <b>График:</b> {vacancy['schedule']}\n"
    if vacancy['description']:
        text += f"\n📝 <b>Описание:</b>\n{vacancy['description']}\n"

    await callback.message.edit_text(
        text,
        reply_markup=vacancy_actions_keyboard(vacancy_id, already),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("apply_"))
async def callback_apply(callback: CallbackQuery, state: FSMContext):
    """Начало отклика на вакансию."""
    vacancy_id = int(callback.data.replace("apply_", ""))
    vacancy = get_vacancy_by_id(vacancy_id)

    if not vacancy:
        await callback.answer("Вакансия не найдена", show_alert=True)
        return

    await state.update_data(vacancy_id=vacancy_id)
    await callback.message.edit_text(
        f"✅ Отклик на вакансию <b>«{vacancy['title']}»</b>\n\n"
        f"📍 {vacancy['address']}, {vacancy['city']}\n\n"
        f"Напишите сопроводительное письмо (или отправьте /skip чтобы пропустить):",
        parse_mode="HTML"
    )
    await state.set_state(ApplicationStates.cover_letter)
    await callback.answer()


@router.callback_query(F.data == "already_applied")
async def callback_already_applied(callback: CallbackQuery):
    """Уже откликался."""
    await callback.answer("Вы уже откликнулись на эту вакансию", show_alert=True)


@router.callback_query(F.data == "back_to_menu")
async def callback_back_to_menu(callback: CallbackQuery):
    """Назад в главное меню."""
    user = get_user(callback.from_user.id)
    role = user['role'] if user else 'applicant'
    await callback.message.edit_text("Главное меню:")
    await callback.message.answer(
        "Выберите действие:",
        reply_markup=main_menu_keyboard(role)
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_pvz")
async def callback_back_to_pvz(callback: CallbackQuery):
    """Назад к списку ПВЗ — нужно вспомнить город."""
    # Простой вариант — показать выбор города
    await handle_find_job(callback)


@router.callback_query(F.data.startswith("back_to_vacancies_"))
async def callback_back_to_vacancies(callback: CallbackQuery):
    """Назад к списку вакансий."""
    vacancy_id = int(callback.data.replace("back_to_vacancies_", ""))
    vacancy = get_vacancy_by_id(vacancy_id)
    if vacancy:
        pvz_id = vacancy['pvz_id']
        pvz = get_pvz_by_id(pvz_id)
        await callback.message.edit_text(
            f"📍 <b>{pvz['address']}</b>\n\nДоступные вакансии:",
            reply_markup=vacancy_list_keyboard(pvz_id),
            parse_mode="HTML"
        )
    await callback.answer()


@router.callback_query(F.data == "cancel")
async def callback_cancel(callback: CallbackQuery, state: FSMContext):
    """Отмена действия."""
    await state.clear()
    user = get_user(callback.from_user.id)
    role = user['role'] if user else 'applicant'
    await callback.message.edit_text("❌ Действие отменено.")
    await callback.message.answer(
        "Главное меню:",
        reply_markup=main_menu_keyboard(role)
    )
    await callback.answer()


# === Обработчик текста для отклика ===

@router.message(ApplicationStates.cover_letter)
async def process_cover_letter(message: Message, state: FSMContext):
    """Обработка сопроводительного письма."""
    data = await state.get_data()
    vacancy_id = data['vacancy_id']

    if message.text == "/skip":
        cover_letter = None
    else:
        cover_letter = message.text

    app_id = create_application(vacancy_id, message.from_user.id, cover_letter)
    await state.clear()

    vacancy = get_vacancy_by_id(vacancy_id)
    await message.answer(
        f"✅ <b>Отклик отправлен!</b>\n\n"
        f"💼 {vacancy['title']}\n"
        f"📍 {vacancy['address']}, {vacancy['city']}\n\n"
        f"Работодатель получит уведомление. Удачи! 🍀",
        reply_markup=main_menu_keyboard('applicant'),
        parse_mode="HTML"
    )

    # Вернуть app_id для уведомления в группу
    return app_id


# === Мои отклики ===

@router.callback_query(F.data == "my_applications")
async def callback_my_applications(callback: CallbackQuery):
    """Список откликов пользователя."""
    apps = get_user_applications(callback.from_user.id)

    if not apps:
        await callback.message.edit_text("📄 У вас пока нет откликов.")
        await callback.answer()
        return

    status_emoji = {
        'new': '🆕',
        'reviewed': '👁',
        'accepted': '✅',
        'rejected': '❌'
    }
    status_text = {
        'new': 'Новый',
        'reviewed': 'Рассмотрен',
        'accepted': 'Принят',
        'rejected': 'Отклонён'
    }

    text = "📄 <b>Ваши отклики:</b>\n\n"
    for app in apps:
        emoji = status_emoji.get(app['status'], '🆕')
        status = status_text.get(app['status'], app['status'])
        salary = ""
        if app['salary_from'] and app['salary_to']:
            salary = f" | {app['salary_from']}–{app['salary_to']}₽"
        text += (
            f"{emoji} <b>{app['title']}</b>{salary}\n"
            f"   📍 {app['address']}, {app['city']}\n"
            f"   Статус: {status}\n\n"
        )

    await callback.message.edit_text(text, parse_mode="HTML")
    await callback.answer()
