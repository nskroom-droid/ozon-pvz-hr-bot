"""Клавиатуры бота."""
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from database import get_all_cities, get_pvz_by_city, get_vacancies_by_pvz


def main_menu_keyboard(role):
    """Главное меню в зависимости от роли."""
    if role == 'admin':
        buttons = [
            [KeyboardButton(text="📋 Мои вакансии")],
            [KeyboardButton(text="➕ Создать вакансию")],
            [KeyboardButton(text="📊 Статистика")],
            [KeyboardButton(text="📍 Добавить ПВЗ")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="🔍 Найти работу")],
            [KeyboardButton(text="📄 Мои отклики")],
            [KeyboardButton(text="👤 Мой профиль")],
        ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def role_selection_keyboard():
    """Выбор роли при регистрации."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Ищу работу (соискатель)", callback_data="role_applicant")],
        [InlineKeyboardButton(text="💼 Я работодатель (админ)", callback_data="role_admin")],
    ])


def city_selection_keyboard():
    """Выбор города."""
    cities = get_all_cities()
    buttons = []
    row = []
    for i, city in enumerate(cities):
        row.append(InlineKeyboardButton(text=city, callback_data=f"city_{city}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def pvz_selection_keyboard(city):
    """Выбор ПВЗ в городе."""
    pvz_list = get_pvz_by_city(city)
    buttons = []
    for pvz in pvz_list:
        address = pvz.get('address', 'Адрес не указан')
        buttons.append([InlineKeyboardButton(
            text=f"📍 {address}",
            callback_data=f"pvz_{pvz['id']}"
        )])
    buttons.append([InlineKeyboardButton(text="◀️ Сменить город", callback_data="back_to_cities")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def vacancy_list_keyboard(pvz_id):
    """Список вакансий в ПВЗ."""
    vacancies = get_vacancies_by_pvz(pvz_id)
    buttons = []
    for v in vacancies:
        salary = ""
        if v['salary_from'] and v['salary_to']:
            salary = f" | {v['salary_from']}–{v['salary_to']}₽"
        elif v['salary_from']:
            salary = f" | от {v['salary_from']}₽"
        buttons.append([InlineKeyboardButton(
            text=f"💼 {v['title']}{salary}",
            callback_data=f"vacancy_{v['id']}"
        )])
    buttons.append([InlineKeyboardButton(text="◀️ К списку ПВЗ", callback_data="back_to_pvz")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def vacancy_actions_keyboard(vacancy_id, has_applied=False):
    """Действия с вакансией."""
    buttons = []
    if not has_applied:
        buttons.append([InlineKeyboardButton(text="✅ Откликнуться", callback_data=f"apply_{vacancy_id}")])
    else:
        buttons.append([InlineKeyboardButton(text="✅ Вы уже откликнулись", callback_data="already_applied")])
    buttons.append([InlineKeyboardButton(text="◀️ К вакансиям", callback_data=f"back_to_vacancies_{vacancy_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_vacancy_actions_keyboard(vacancy_id):
    """Действия админа с вакансией."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Отклики", callback_data=f"admin_apps_{vacancy_id}")],
        [InlineKeyboardButton(text="🚫 Закрыть вакансию", callback_data=f"admin_close_{vacancy_id}")],
    ])


def application_status_keyboard(app_id):
    """Управление статусом отклика (для админа)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"status_accepted_{app_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"status_rejected_{app_id}"),
        ],
        [InlineKeyboardButton(text="👁 Рассмотрено", callback_data=f"status_reviewed_{app_id}")],
    ])


def confirm_keyboard(action):
    """Подтверждение действия."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да", callback_data=f"confirm_{action}"),
            InlineKeyboardButton(text="❌ Нет", callback_data="cancel"),
        ]
    ])


def schedule_keyboard():
    """Выбор графика работы."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="2/2", callback_data="schedule_2/2")],
        [InlineKeyboardButton(text="5/2", callback_data="schedule_5/2")],
        [InlineKeyboardButton(text="1/1 (сменный)", callback_data="schedule_1/1")],
        [InlineKeyboardButton(text="Гибкий", callback_data="schedule_flexible")],
    ])
