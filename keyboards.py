"""Клавиатуры бота."""
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from database import get_all_cities, get_pvz_by_city, get_vacancies_by_pvz


def main_menu(role):
    if role == 'admin':
        rows = [
            [KeyboardButton(text="➕ Создать вакансию")],
            [KeyboardButton(text="📋 Мои вакансии")],
            [KeyboardButton(text="📊 Статистика")],
            [KeyboardButton(text="🏪 Анкеты ПВЗ")],
            [KeyboardButton(text="📝 Анкеты соискателей")],
            [KeyboardButton(text="📍 Добавить ПВЗ")],
        ]
    else:
        rows = [
            [KeyboardButton(text="🔍 Найти работу")],
            [KeyboardButton(text="🏪 Ищу работу в ПВЗ")],
            [KeyboardButton(text="📝 Оставить анкету")],
            [KeyboardButton(text="📋 Мои анкеты ПВЗ")],
            [KeyboardButton(text="📋 Мои анкеты")],
            [KeyboardButton(text="📄 Мои отклики")],
            [KeyboardButton(text="👤 Мой профиль")],
        ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def role_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Ищу работу", callback_data="role_applicant")],
        [InlineKeyboardButton(text="💼 Я работодатель", callback_data="role_admin")],
    ])


def cities_kb(prefix="city"):
    cities = get_all_cities()
    rows, row = [], []
    for c in cities:
        row.append(InlineKeyboardButton(text=c, callback_data=f"{prefix}_{c}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="◀️ В меню", callback_data="to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pvz_kb(city, prefix="pvz"):
    items = get_pvz_by_city(city)
    rows = []
    for p in items:
        rows.append([InlineKeyboardButton(
            text=f"📍 {p['address']}",
            callback_data=f"{prefix}_{p['id']}"
        )])
    rows.append([InlineKeyboardButton(text="◀️ Сменить город", callback_data="back_cities")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vacancies_kb(pvz_id):
    items = get_vacancies_by_pvz(pvz_id)
    rows = []
    for v in items:
        sal = ""
        if v['salary_from'] and v['salary_to']:
            sal = f" · {v['salary_from']}–{v['salary_to']}₽"
        elif v['salary_from']:
            sal = f" · от {v['salary_from']}₽"
        rows.append([InlineKeyboardButton(
            text=f"💼 {v['title']}{sal}",
            callback_data=f"vac_{v['id']}"
        )])
    rows.append([InlineKeyboardButton(text="◀️ К ПВЗ", callback_data="back_pvz")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vacancy_card_kb(vid, applied=False):
    rows = []
    if applied:
        rows.append([InlineKeyboardButton(text="✅ Вы уже откликнулись", callback_data="noop")])
    else:
        rows.append([InlineKeyboardButton(text="✅ Откликнуться", callback_data=f"apply_{vid}")])
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_vacs")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_vacancy_kb(vid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Отклики", callback_data=f"apps_{vid}")],
        [InlineKeyboardButton(text="🚫 Закрыть вакансию", callback_data=f"close_{vid}")],
    ])


def app_status_kb(aid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"st_accepted_{aid}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"st_rejected_{aid}"),
        ],
        [InlineKeyboardButton(text="👁 Рассмотрено", callback_data=f"st_reviewed_{aid}")],
    ])


def schedule_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="2/2", callback_data="sch_2/2")],
        [InlineKeyboardButton(text="5/2", callback_data="sch_5/2")],
        [InlineKeyboardButton(text="1/1 сменный", callback_data="sch_1/1")],
        [InlineKeyboardButton(text="Гибкий", callback_data="sch_Гибкий")],
    ])


def skip_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip")],
    ])


def official_kb():
    """Официальное трудоустройство."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, нужно", callback_data="off_yes")],
        [InlineKeyboardButton(text="❌ Нет, не нужно", callback_data="off_no")],
        [InlineKeyboardButton(text="🤷 Не важно", callback_data="off_any")],
    ])


def term_kb():
    """Срок работы."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 На 1 день (замена)", callback_data="term_day")],
        [InlineKeyboardButton(text="📅 На 2 дня (замена)", callback_data="term_two")],
        [InlineKeyboardButton(text="📆 Постоянно", callback_data="term_long")],
    ])


def seeker_status_kb(sid):
    """Статус анкеты соискателя (для админа)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"sk_accepted_{sid}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"sk_rejected_{sid}"),
        ],
        [InlineKeyboardButton(text="👁 Рассмотрена", callback_data=f"sk_reviewed_{sid}")],
    ])


def experience_kb():
    """Опыт работы."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Есть опыт", callback_data="exp_yes")],
        [InlineKeyboardButton(text="❌ Нет опыта", callback_data="exp_no")],
    ])


def citizenship_kb():
    """Гражданство."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 РФ", callback_data="cit_rf")],
        [InlineKeyboardButton(text="🌍 Другое", callback_data="cit_other")],
    ])


def shifts_kb():
    """Смены."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="☀️ Дневные", callback_data="sh_day")],
        [InlineKeyboardButton(text="🌙 Ночные", callback_data="sh_night")],
        [InlineKeyboardButton(text="🔄 Любые", callback_data="sh_any")],
    ])


def pvz_seeker_status_kb(sid):
    """Статус анкеты ПВЗ (для админа)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"psk_accepted_{sid}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"psk_rejected_{sid}"),
        ],
        [InlineKeyboardButton(text="👁 Рассмотрена", callback_data=f"psk_reviewed_{sid}")],
    ])
