"""Все клавиатуры приложения."""
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup,
)

from database import (
    get_cities, get_pvz_by_city, get_seeker_cities, get_vacancies_by_city,
    get_vacancies_by_pvz,
)


# ==================== ГЛАВНОЕ МЕНЮ ====================

BTN_CREATE_VACANCY = "➕ Создать вакансию"
BTN_MY_VACANCIES = "📋 Мои вакансии"
BTN_STATS = "📊 Статистика"
BTN_EMPLOYER_APPS = "📄 Отклики"
BTN_ADD_PVZ = "📍 Добавить ПВЗ"
BTN_PVZ_SEEKERS = "🏪 Анкеты соискателей"

BTN_FIND_JOB = "🔍 Найти работу"
BTN_SEEKER_FORM = "📝 Анкета ищу работу"
BTN_MY_SEEKER_FORMS = "📋 Мои анкеты"
BTN_MY_APPLICATIONS = "📄 Мои отклики"
BTN_PROFILE = "👤 Мой профиль"
BTN_SWITCH_ROLE = "🔄 Сменить роль"

# Нижнее меню в стиле Mira: 4 раздела
BTN_TAB_AGENT = "🤖 Агент"
BTN_TAB_SEARCH = "🔎 Поиск"
BTN_TAB_CREATE = "✨ Создать"
BTN_TAB_SETTINGS = "⚙️ Настройки"


def main_menu(role: str) -> ReplyKeyboardMarkup:
    """Нижнее меню из 4 разделов — как вкладки в Mira."""
    rows = [
        [KeyboardButton(text=BTN_TAB_AGENT), KeyboardButton(text=BTN_TAB_SEARCH)],
        [KeyboardButton(text=BTN_TAB_CREATE), KeyboardButton(text=BTN_TAB_SETTINGS)],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def section_kb(role: str) -> InlineKeyboardMarkup:
    """Содержимое раздела «Агент» — зависит от роли."""
    if role == "admin":
        rows = [
            [InlineKeyboardButton(text=BTN_CREATE_VACANCY, callback_data="sec:create")],
            [InlineKeyboardButton(text=BTN_MY_VACANCIES, callback_data="sec:myvacs")],
            [InlineKeyboardButton(text=BTN_EMPLOYER_APPS, callback_data="sec:apps")],
            [InlineKeyboardButton(text=BTN_PVZ_SEEKERS, callback_data="sec:seekers")],
            [InlineKeyboardButton(text=BTN_STATS, callback_data="sec:stats")],
        ]
    else:
        rows = [
            [InlineKeyboardButton(text=BTN_FIND_JOB, callback_data="sec:findjob")],
            [InlineKeyboardButton(text=BTN_SEEKER_FORM, callback_data="sec:form")],
            [InlineKeyboardButton(text=BTN_MY_SEEKER_FORMS, callback_data="sec:myforms")],
            [InlineKeyboardButton(text=BTN_MY_APPLICATIONS, callback_data="sec:myapps")],
        ]
    rows.append([InlineKeyboardButton(text=BTN_SWITCH_ROLE, callback_data="sec:role")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def settings_kb(s: dict) -> InlineKeyboardMarkup:
    """Раздел «Настройки»: переключатели и подразделы."""
    def mark(key):
        return "🟢" if s.get(key) else "⚪️"

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{mark('notify_apps')} Уведомления об откликах",
            callback_data="set:toggle:notify_apps")],
        [InlineKeyboardButton(
            text=f"{mark('show_phone')} Показывать телефон соискателя",
            callback_data="set:toggle:show_phone")],
        [InlineKeyboardButton(
            text=f"{mark('compact')} Компактные карточки",
            callback_data="set:toggle:compact")],
        [InlineKeyboardButton(text="🌙 Тихие часы", callback_data="set:quiet")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="set:profile")],
        [InlineKeyboardButton(text="🔄 Сменить роль", callback_data="sec:role")],
    ])


def quiet_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Выключить тихие часы", callback_data="set:quiet:off")],
        [InlineKeyboardButton(text="22:00 – 08:00", callback_data="set:quiet:22:00-08:00")],
        [InlineKeyboardButton(text="23:00 – 07:00", callback_data="set:quiet:23:00-07:00")],
        [InlineKeyboardButton(text="00:00 – 09:00", callback_data="set:quiet:00:00-09:00")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="set:back")],
    ])


# ==================== ОБЩИЕ ====================

def role_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Ищу работу", callback_data="role:applicant")],
        [InlineKeyboardButton(text="💼 Я работодатель", callback_data="role:admin")],
    ])


def start_kb() -> InlineKeyboardMarkup:
    """Кнопка «Начать» — открывает выбор роли."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Начать", callback_data="start")],
    ])


def phone_kb() -> InlineKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Отправить мой номер", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def skip_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip")],
    ])


def offer_skip_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="oskip")],
    ])


def back_kb(callback_data: str, text: str = "◀️ Назад") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=text, callback_data=callback_data)],
    ])


# ==================== ВЫБОР ГОРОДА / ПВЗ ====================

def cities_kb(prefix: str) -> InlineKeyboardMarkup:
    cities = get_cities()
    rows, row = [], []
    for city in cities:
        row.append(InlineKeyboardButton(text=city, callback_data=f"{prefix}:{city}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def seeker_cities_kb() -> InlineKeyboardMarkup:
    """Города, в которых есть анкеты соискателей."""
    cities = get_seeker_cities()
    rows, row = [], []
    for city in cities:
        row.append(InlineKeyboardButton(text=city, callback_data=f"scity:{city}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def my_seekers_kb(seekers: list) -> InlineKeyboardMarkup:
    """Кнопки удаления для своих анкет."""
    rows = []
    for s in seekers:
        rows.append([InlineKeyboardButton(
            text=f"🗑 {s['name']}", callback_data=f"delask:{s['id']}"
        )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_delete_kb(sid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🗑 Да, удалить", callback_data=f"delyes:{sid}"),
            InlineKeyboardButton(text="◀️ Отмена", callback_data="delno"),
        ],
    ])


def pvz_kb(city: str, prefix: str, back: str,
           back_text: str = "◀️ Сменить город") -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"📍 {p['address']}", callback_data=f"{prefix}:{p['id']}")]
        for p in get_pvz_by_city(city)
    ]
    rows.append([InlineKeyboardButton(text=back_text, callback_data=back)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def city_vacancies_kb(city: str) -> InlineKeyboardMarkup:
    """Все вакансии города — по одной кнопке на вакансию."""
    rows = []
    for v in get_vacancies_by_city(city):
        salary = ""
        if v["salary_from"] and v["salary_to"]:
            salary = f" · {v['salary_from']}–{v['salary_to']}₽"
        elif v["salary_from"]:
            salary = f" · от {v['salary_from']}₽"
        rows.append([InlineKeyboardButton(
            text=f"💼 {v['title']}{salary}", callback_data=f"vac:{v['id']}"
        )])
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back:jcities")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vacancies_kb(pvz_id: int, back: str) -> InlineKeyboardMarkup:
    rows = []
    for v in get_vacancies_by_pvz(pvz_id):
        salary = ""
        if v["salary_from"] and v["salary_to"]:
            salary = f" · {v['salary_from']}–{v['salary_to']}₽"
        elif v["salary_from"]:
            salary = f" · от {v['salary_from']}₽"
        rows.append([InlineKeyboardButton(
            text=f"💼 {v['title']}{salary}", callback_data=f"vac:{v['id']}"
        )])
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data=back)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ==================== ВАКАНСИИ ====================

def schedule_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="2/2 · 09:00–21:00", callback_data="sch:2/2 · 09:00–21:00")],
        [InlineKeyboardButton(text="2/2 · 10:00–22:00", callback_data="sch:2/2 · 10:00–22:00")],
        [InlineKeyboardButton(text="5/2 · 09:00–21:00", callback_data="sch:5/2 · 09:00–21:00")],
        [InlineKeyboardButton(text="5/2 · 10:00–22:00", callback_data="sch:5/2 · 10:00–22:00")],
        [InlineKeyboardButton(text="1/1 сменный · 09:00–21:00", callback_data="sch:1/1 сменный · 09:00–21:00")],
        [InlineKeyboardButton(text="1/1 сменный · 10:00–22:00", callback_data="sch:1/1 сменный · 10:00–22:00")],
        [InlineKeyboardButton(text="Подмена · 09:00–21:00", callback_data="sch:Подмена · 09:00–21:00")],
        [InlineKeyboardButton(text="Подмена · 10:00–22:00", callback_data="sch:Подмена · 10:00–22:00")],
        [InlineKeyboardButton(text="Гибкий", callback_data="sch:Гибкий")],
    ])


def vacancy_card_kb(vid: int, applied: bool) -> InlineKeyboardMarkup:
    if applied:
        row = [InlineKeyboardButton(text="✅ Вы уже откликнулись", callback_data="noop")]
    else:
        row = [InlineKeyboardButton(text="✅ Откликнуться", callback_data=f"apply:{vid}")]
    return InlineKeyboardMarkup(inline_keyboard=[
        row,
        [InlineKeyboardButton(text="◀️ К вакансиям", callback_data="back:vacs")],
    ])


def vacancy_open_kb(vid: int, applied: bool = False) -> InlineKeyboardMarkup:
    """Кнопки под карточкой вакансии в списке: отклик + назад."""
    if applied:
        row = [InlineKeyboardButton(text="✅ Вы уже откликнулись", callback_data="noop")]
    else:
        row = [InlineKeyboardButton(text="✅ Откликнуться", callback_data=f"apply:{vid}")]
    return InlineKeyboardMarkup(inline_keyboard=[
        row,
        [InlineKeyboardButton(text="◀️ К вакансиям", callback_data="back:vacs")],
    ])


def my_application_kb(aid: int, vid: int) -> InlineKeyboardMarkup:
    """Кнопки под карточкой своего отклика: удалить + к вакансиям."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Удалить отклик", callback_data=f"appdelask:{aid}")],
        [InlineKeyboardButton(text="◀️ К вакансиям", callback_data="back:vacs")],
    ])


def confirm_app_delete_kb(aid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🗑 Да, удалить", callback_data=f"appdelyes:{aid}"),
            InlineKeyboardButton(text="◀️ Отмена", callback_data="appdelno"),
        ],
    ])


def admin_vacancy_kb(vid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Отклики", callback_data=f"apps:{vid}")],
        [InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"vedit:{vid}")],
        [InlineKeyboardButton(text="🚫 Закрыть вакансию", callback_data=f"close:{vid}")],
    ])


def vacancy_edit_kb(vid: int) -> InlineKeyboardMarkup:
    """Что редактировать в вакансии."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📛 Название", callback_data=f"vedf:title:{vid}")],
        [InlineKeyboardButton(text="💰 Зарплата", callback_data=f"vedf:salary:{vid}")],
        [InlineKeyboardButton(text="🕐 График", callback_data=f"vedf:schedule:{vid}")],
        [InlineKeyboardButton(text="📝 Описание", callback_data=f"vedf:description:{vid}")],
        [InlineKeyboardButton(text="👤 Контактное лицо", callback_data=f"vedf:contact_name:{vid}")],
        [InlineKeyboardButton(text="📱 Телефон", callback_data=f"vedf:contact_phone:{vid}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"vedback:{vid}")],
    ])


def application_status_kb(aid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"app:accepted:{aid}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"app:rejected:{aid}"),
        ],
        [InlineKeyboardButton(text="👁 Рассмотрен", callback_data=f"app:reviewed:{aid}")],
        [InlineKeyboardButton(text="🗑 Удалить отклик", callback_data=f"appdelask:{aid}")],
    ])


# ==================== АНКЕТА «ИЩУ РАБОТУ В ПВЗ» ====================

def experience_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Есть опыт", callback_data="exp:yes")],
        [InlineKeyboardButton(text="❌ Нет опыта", callback_data="exp:no")],
    ])


def citizenship_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 РФ", callback_data="cit:rf")],
        [InlineKeyboardButton(text="🌍 Другое", callback_data="cit:other")],
    ])


def shifts_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="☀️ Дневные", callback_data="sh:day")],
        [InlineKeyboardButton(text="🌙 Ночные", callback_data="sh:night")],
        [InlineKeyboardButton(text="🔄 Любые", callback_data="sh:any")],
    ])


def official_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, нужно", callback_data="off:yes")],
        [InlineKeyboardButton(text="❌ Нет, не нужно", callback_data="off:no")],
        [InlineKeyboardButton(text="🤷 Не важно", callback_data="off:any")],
    ])


def term_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 На 1 день (замена)", callback_data="term:day")],
        [InlineKeyboardButton(text="📅 На 2 дня (замена)", callback_data="term:two")],
        [InlineKeyboardButton(text="📆 Постоянно", callback_data="term:long")],
    ])


def seeker_status_kb(sid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"sk:accepted:{sid}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"sk:rejected:{sid}"),
        ],
        [InlineKeyboardButton(text="👁 Рассмотрена", callback_data=f"sk:reviewed:{sid}")],
    ])

def _load_districts():
    import json, os
    path = os.path.join(os.path.dirname(__file__), "data", "microdistricts.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)["districts"]


def districts_kb(prefix: str, back: str,
                 back_text: str = "◀️ Назад") -> InlineKeyboardMarkup:
    """8 блоков районов Екатеринбурга — по кнопке на блок."""
    rows = [
        [InlineKeyboardButton(text=f"📍 {d['name']} район", callback_data=f"{prefix}dd:{d['name']}")]
        for d in _load_districts()
    ]
    rows.append([InlineKeyboardButton(text=back_text, callback_data=back)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def seeker_offer_kb(sid: int) -> InlineKeyboardMarkup:
    """Кнопка «Откликнуться» под анкетой соискателя."""
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✉️ Откликнуться", callback_data=f"soffer:{sid}"),
    ]])


def district_microdistricts(district: str) -> list:
    """Список микрорайонов района по его имени."""
    for d in _load_districts():
        if d["name"] == district:
            return list(d["microdistricts"])
    return []


def microdistricts_kb(prefix: str, back: str,
                      back_text: str = "◀️ Назад",
                      district: str | None = None) -> InlineKeyboardMarkup:
    """Микрорайоны внутри блока. Без district — список блоков."""
    if not district:
        return districts_kb(prefix, back, back_text)
    items = []
    for d in _load_districts():
        if d["name"] == district:
            items = d["microdistricts"]
            break
    rows = [
        [InlineKeyboardButton(text=f"🏘 {m}", callback_data=f"{prefix}md:{m}")]
        for m in items
    ]
    rows.append([InlineKeyboardButton(text="🔄 Другой район", callback_data=f"{prefix}back")])
    rows.append([InlineKeyboardButton(text=back_text, callback_data=back)])
    return InlineKeyboardMarkup(inline_keyboard=rows)
