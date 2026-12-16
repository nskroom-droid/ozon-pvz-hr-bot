"""Ozon ПВЗ HR Bot — точка входа.

Порядок регистрации обработчиков критичен:
1. Команды
2. Кнопки главного меню (текстовые) — всегда раньше состояний
3. Callback-кнопки меню
4. Обработчики состояний (FSM)
"""
import asyncio
import logging
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import BotCommand, FSInputFile
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import keyboards as kb
import texts
from config import ADMIN_IDS, BOT_TOKEN, GROUP_CHAT_ID
from data_loader import load_pvz
from database import (
    add_pvz,
    close_vacancy,
    count_applications,
    count_pvz,
    count_pvz_seekers,
    count_vacancies,
    create_application,
    delete_application,
    delete_application_by_owner,
    create_pvz_seeker,
    user_has_active_seeker,
    user_has_active_vacancy,
    create_seeker_offer,
    create_vacancy,
    delete_pvz_seeker,
    get_active_vacancies,
    claim_orphan_vacancies,
    get_application,
    get_applications,
    get_applications_by_owner,
    get_cities,
    get_pvz,
    get_pvz_seeker,
    get_pvz_seekers,
    get_pvz_seekers_by_city,
    get_seeker_cities,
    get_user,
    get_user_applications,
    get_user_pvz_seekers,
    get_vacancies_by_city,
    get_vacancies_by_microdistrict,
    get_vacancies_by_owner,
    get_vacancies_by_pvz,
    get_vacancy,
    get_vacancy_microdistricts,
    get_vacancy_owner,
    update_vacancy,
    has_applied,
    has_offered,
    MAX_ACTIVE_VACANCIES,
    get_settings,
    set_setting,
    toggle_setting,
    init_db,
    set_application_status,
    set_pvz_seeker_status,
    set_user_role,
    upsert_user,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Фото для карточек вакансий (файл лежит в репозитории)
VACANCY_PHOTO = Path(__file__).parent / "assets" / "vacancy.jpg"
SEEKER_PHOTO = Path(__file__).parent / "assets" / "anketa.jpg"

router = Router()


# ==================== СОСТОЯНИЯ ====================

class VacancyForm(StatesGroup):
    city = State()
    pvz = State()
    microdistrict = State()
    title = State()
    salary_from = State()
    salary_to = State()
    schedule = State()
    description = State()
    contact_name = State()
    contact_phone = State()


class VacancyEdit(StatesGroup):
    value = State()


class PvzForm(StatesGroup):
    city = State()
    address = State()


class ApplyForm(StatesGroup):
    cover = State()


class OfferForm(StatesGroup):
    message = State()


class SeekerForm(StatesGroup):
    name = State()
    phone = State()
    birth_date = State()
    city = State()
    experience = State()
    citizenship = State()
    shifts = State()
    salary = State()
    official = State()
    term = State()
    comment = State()


# ==================== ХЕЛПЕРЫ ====================

def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def role_of(uid: int) -> str:
    """Сохранённая роль важнее списка админов — пользователь может переключаться."""
    user = get_user(uid)
    if user and user.get("role"):
        return user["role"]
    return "admin" if is_admin(uid) else "applicant"


def is_group(message_or_cb) -> bool:
    """True, если сообщение/колбэк пришёл из группы или супергруппы."""
    chat = getattr(message_or_cb, "chat", None)
    if chat is None:
        msg = getattr(message_or_cb, "message", None)
        chat = getattr(msg, "chat", None)
    return getattr(chat, "type", "private") in ("group", "supergroup")


async def group_guard(event, state: FSMContext) -> bool:
    """В группе бот не ведёт анкеты и формы — только подсказывает личку."""
    if not is_group(event):
        return False
    await state.clear()
    text = (
        "👥 <b>В группе бот работает как справочник.</b>\n\n"
        "Анкеты, вакансии и отклики — только в личном чате, "
        "чтобы данные не путались между участниками.\n\n"
        "👉 Напишите боту в личку: @ozon_pvz_hr_bot"
    )
    if isinstance(event, CallbackQuery):
        await event.answer("Откройте бота в личке", show_alert=True)
        return True
    await event.answer(text, parse_mode="HTML")
    return True


def normalize_phone(text: str):
    """Приводит номер к +7XXXXXXXXXX. Возвращает None, если номер неверный."""
    digits = "".join(ch for ch in (text or "") if ch.isdigit())
    if len(digits) == 11 and digits[0] in "78":
        return "+7" + digits[1:]
    if len(digits) == 10 and digits[0] == "9":
        return "+7" + digits
    return None


def valid_phone(text: str) -> bool:
    return normalize_phone(text) is not None


def normalize_name(text: str):
    """Имя только на русском, без цифр. Возвращает очищенное имя или None."""
    import re as _re
    value = " ".join((text or "").split())
    if not 2 <= len(value) <= 60:
        return None
    if not _re.fullmatch(r"[А-Яа-яЁё\- ]+", value):
        return None
    if not _re.search(r"[А-Яа-яЁё]", value):
        return None
    return value.title()


def parse_birth_date(text: str):
    """Строгая проверка даты рождения ДД.ММ.ГГГГ. Возвращает строку или None."""
    import re as _re
    from datetime import date as _date
    value = (text or "").strip()
    m = _re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", value)
    if not m:
        return None
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        born = _date(year, month, day)
    except ValueError:
        return None
    today = _date.today()
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    if age < 14 or age > 80:
        return None
    return born.strftime("%d.%m.%Y")


async def safe_edit(message: Message, text: str, reply_markup=None, parse_mode="HTML"):
    """edit_text падает на фото-сообщении — тогда удаляем и шлём новое."""
    try:
        await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except Exception:
        try:
            await message.delete()
        except Exception:
            pass
        await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)

async def send_vacancy_card(message: Message, caption: str, reply_markup=None):
    """Карточка вакансии с фото «ВАКАНСИЯ»; без файла — обычный текст."""
    logger.info("send_vacancy_card: файл=%s exists=%s", VACANCY_PHOTO, VACANCY_PHOTO.exists())
    if VACANCY_PHOTO.exists():
        try:
            await message.answer_photo(
                FSInputFile(str(VACANCY_PHOTO)),
                caption=caption,
                reply_markup=reply_markup,
                parse_mode="HTML",
            )
            logger.info("send_vacancy_card: фото отправлено")
            return
        except Exception as exc:
            logger.error("send_vacancy_card: фото НЕ отправлено: %r", exc, exc_info=True)
    else:
        logger.error("send_vacancy_card: файл не найден %s", VACANCY_PHOTO)
    await message.answer(caption, reply_markup=reply_markup, parse_mode="HTML")

async def send_seeker_card(message: Message, text: str, reply_markup=None):
    """Карточка анкеты с фото «АНКЕТА»; без файла — обычный текст."""
    if SEEKER_PHOTO.exists():
        try:
            await message.answer_photo(
                FSInputFile(str(SEEKER_PHOTO)),
                caption=text,
                reply_markup=reply_markup,
                parse_mode="HTML",
            )
            return
        except Exception as exc:
            logger.warning("Фото анкеты не отправилось: %s", exc)
    else:
        logger.warning("Файл фото анкеты не найден: %s", SEEKER_PHOTO)
    await message.answer(text, reply_markup=reply_markup, parse_mode="HTML")

async def notify_group(bot: Bot, text: str):
    if not GROUP_CHAT_ID:
        return
    try:
        await bot.send_message(GROUP_CHAT_ID, text, parse_mode="HTML")
    except Exception as e:
        logger.warning("Не удалось отправить в группу: %s", e)


# ==================== 1. КОМАНДЫ ====================

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    if is_group(message):
        await message.answer(
            "👋 <b>Ozon ПВЗ HR</b> — подбор персонала для ПВЗ.\n\n"
            "В группе бот только подсказывает. Анкеты, вакансии и отклики — "
            "в личном чате, чтобы данные не путались между участниками.\n\n"
            "👉 @ozon_pvz_hr_bot",
            parse_mode="HTML",
        )
        return
    uid = message.from_user.id
    upsert_user(uid, message.from_user.username or "", message.from_user.first_name or "")

    user = get_user(uid)
    current = user.get("role") if user else None

    # вакансии, созданные до появления owner_id, закрепляем за первым работодателем
    if current == "admin":
        claimed = claim_orphan_vacancies(uid)
        if claimed:
            logger.info("Вакансий закреплено за %s: %s", uid, claimed)

    if current:
        label = "💼 Работодатель" if current == "admin" else "🔍 Соискатель"
        header = (
            f"👋 <b>С возвращением, {message.from_user.first_name}!</b>\n\n"
            f"Ваша роль: {label}\n"
            f"📍 Екатеринбург"
        )
    else:
        header = (
            f"👋 <b>Добро пожаловать, {message.from_user.first_name}!</b>\n\n"
            f"📍 Работаем по Екатеринбургу"
        )

    await message.answer(
        f"{header}\n"
        f"➖➖➖➖➖➖➖➖\n\n"
        f"<b>Ozon ПВЗ HR</b> — подбор персонала\n"
        f"для пунктов выдачи заказов.\n\n"
        f"Нажмите <b>«Начать»</b>, чтобы выбрать роль.",
        reply_markup=kb.start_kb(),
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    if is_group(message):
        await message.answer(
            "📖 <b>Помощь</b>\n\n"
            "В группе бот только подсказывает. Анкеты, вакансии и отклики — "
            "в личном чате: @ozon_pvz_hr_bot",
            parse_mode="HTML",
        )
        return
    if role_of(message.from_user.id) == "admin":
        text = (
            "📖 <b>Помощь — работодатель</b>\n\n"
            f"{kb.BTN_CREATE_VACANCY} — новая вакансия\n"
            f"{kb.BTN_MY_VACANCIES} — список и отклики\n"
            f"{kb.BTN_EMPLOYER_APPS} — отклики на ваши вакансии\n"
            f"{kb.BTN_PVZ_SEEKERS} — анкеты соискателей\n"
            f"\n"
            "/start — меню\n/cancel — отменить"
        )
    else:
        text = (
            "📖 <b>Помощь — соискатель</b>\n\n"
            f"{kb.BTN_FIND_JOB} — вакансии по городу\n"
            f"{kb.BTN_SEEKER_FORM} — анкета для работы в ПВЗ\n"
            f"{kb.BTN_MY_SEEKER_FORMS} — ваши анкеты\n"
            f"{kb.BTN_MY_APPLICATIONS} — ваши отклики\n"
            f"\n"
            "/start — меню\n/cancel — отменить"
        )
    await message.answer(text, parse_mode="HTML")


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "❌ Отменено.", reply_markup=kb.main_menu(role_of(message.from_user.id))
    )


# ==================== 1.5 РАЗДЕЛЫ МЕНЮ (в стиле Mira) ====================

def _role_label(role: str) -> str:
    return "💼 Работодатель" if role == "admin" else "🔍 Соискатель"


@router.message(F.text == kb.BTN_TAB_AGENT)
async def tab_agent(message: Message, state: FSMContext):
    await state.clear()
    role = role_of(message.from_user.id)
    await message.answer(
        f"🤖 <b>Агент</b>\n\n"
        f"Роль: <b>{_role_label(role)}</b>\n\n"
        f"Выберите действие:",
        reply_markup=kb.section_kb(role),
        parse_mode="HTML",
    )


@router.message(F.text == kb.BTN_TAB_SEARCH)
async def tab_search(message: Message, state: FSMContext):
    await state.clear()
    await show_all_vacancies(message)


@router.message(F.text == kb.BTN_TAB_CREATE)
async def tab_create(message: Message, state: FSMContext):
    await state.clear()
    role = role_of(message.from_user.id)
    if role == "admin":
        await menu_create_vacancy(message, state)
    else:
        await menu_seeker_form(message, state)


@router.message(F.text == kb.BTN_TAB_SETTINGS)
async def tab_settings(message: Message, state: FSMContext):
    await state.clear()
    await _send_settings(message)


async def _send_settings(message: Message):
    uid = message.from_user.id
    s = get_settings(uid)
    quiet = f"{s['quiet_from']} – {s['quiet_to']}" if s.get("quiet_from") else "выключены"
    await message.answer(
        f"⚙️ <b>Настройки</b>\n\n"
        f"Роль: <b>{_role_label(role_of(uid))}</b>\n"
        f"🌙 Тихие часы: <b>{quiet}</b>\n\n"
        f"Нажмите, чтобы переключить:",
        reply_markup=kb.settings_kb(s),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("set:toggle:"))
async def cb_setting_toggle(callback: CallbackQuery):
    key = callback.data.split(":", 2)[2]
    try:
        new = toggle_setting(callback.from_user.id, key)
    except ValueError:
        await callback.answer("Неизвестная настройка", show_alert=True)
        return
    s = get_settings(callback.from_user.id)
    try:
        await callback.message.edit_reply_markup(reply_markup=kb.settings_kb(s))
    except Exception:
        pass
    await callback.answer("Включено" if new else "Выключено")


@router.callback_query(F.data == "set:quiet")
async def cb_setting_quiet(callback: CallbackQuery):
    await callback.message.edit_text(
        "🌙 <b>Тихие часы</b>\n\n"
        "В это время уведомления об откликах не приходят — они придут утром.",
        reply_markup=kb.quiet_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("set:quiet:"))
async def cb_setting_quiet_set(callback: CallbackQuery):
    value = callback.data.split(":", 2)[2]
    uid = callback.from_user.id
    if value == "off":
        set_setting(uid, "quiet_from", None)
        set_setting(uid, "quiet_to", None)
        await callback.answer("Тихие часы выключены")
    else:
        start, end = value.split("-", 1)
        set_setting(uid, "quiet_from", start)
        set_setting(uid, "quiet_to", end)
        await callback.answer(f"Тихие часы: {start} – {end}")
    s = get_settings(uid)
    quiet = f"{s['quiet_from']} – {s['quiet_to']}" if s.get("quiet_from") else "выключены"
    await callback.message.edit_text(
        f"⚙️ <b>Настройки</b>\n\n"
        f"Роль: <b>{_role_label(role_of(uid))}</b>\n"
        f"🌙 Тихие часы: <b>{quiet}</b>\n\n"
        f"Нажмите, чтобы переключить:",
        reply_markup=kb.settings_kb(s),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "set:back")
async def cb_setting_back(callback: CallbackQuery):
    uid = callback.from_user.id
    s = get_settings(uid)
    quiet = f"{s['quiet_from']} – {s['quiet_to']}" if s.get("quiet_from") else "выключены"
    await callback.message.edit_text(
        f"⚙️ <b>Настройки</b>\n\n"
        f"Роль: <b>{_role_label(role_of(uid))}</b>\n"
        f"🌙 Тихие часы: <b>{quiet}</b>\n\n"
        f"Нажмите, чтобы переключить:",
        reply_markup=kb.settings_kb(s),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "set:profile")
async def cb_setting_profile(callback: CallbackQuery):
    user = get_user(callback.from_user.id)
    if not user:
        await callback.answer("Профиль не найден. Нажмите /start", show_alert=True)
        return
    await callback.message.answer(
        f"👤 <b>Ваш профиль</b>\n\n"
        f"📛 Имя: {user.get('first_name') or '—'}\n"
        f"🆔 @{user.get('username') or '—'}\n"
        f"🎭 Роль: {_role_label(user.get('role') or 'applicant')}\n"
        f"📅 Регистрация: {user.get('created_at') or '—'}",
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sec:"))
async def cb_section(callback: CallbackQuery, state: FSMContext):
    what = callback.data.split(":", 1)[1]
    await callback.answer()
    msg = callback.message
    if what == "create":
        await menu_create_vacancy(msg, state)
    elif what == "myvacs":
        await menu_my_vacancies(msg, state)
    elif what == "apps":
        await menu_employer_apps(msg, state)
    elif what == "seekers":
        await menu_pvz_seekers(msg, state)
    elif what == "stats":
        await _menu_stats_disabled(msg, state)
    elif what == "findjob":
        await show_all_vacancies(msg)
    elif what == "form":
        await menu_seeker_form(msg, state)
    elif what == "myforms":
        await menu_my_seeker_forms(msg, state)
    elif what == "myapps":
        await menu_my_applications(msg, state)
    elif what == "role":
        await menu_switch_role(msg, state)


# ==================== 2. КНОПКИ МЕНЮ (до состояний!) ====================

@router.message(F.text == kb.BTN_CREATE_VACANCY)
async def menu_create_vacancy(message: Message, state: FSMContext):
    await state.clear()
    if role_of(message.from_user.id) != "admin":
        await message.answer("⛔ Только для работодателей.")
        return
    if user_has_active_vacancy(message.from_user.id):
        await message.answer(
            f"⚠️ У вас уже {MAX_ACTIVE_VACANCIES} активные вакансии — это максимум.\n\n"
            f"Закройте одну в «Мои вакансии», чтобы создать новую.",
            reply_markup=kb.main_menu("admin"),
        )
        return
    city = "Екатеринбург"
    await state.update_data(city=city)
    await state.set_state(VacancyForm.microdistrict)
    await message.answer(
        f"➕ <b>Создание вакансии</b>\n\n"
        f"📍 <b>{city}</b>\n\nВыберите район:",
        reply_markup=kb.districts_kb("vmd", "back:adminmenu", "◀️ Назад"),
        parse_mode="HTML",
    )


@router.message(F.text == kb.BTN_MY_VACANCIES)
async def menu_my_vacancies(message: Message, state: FSMContext):
    await state.clear()
    if role_of(message.from_user.id) != "admin":
        await message.answer("⛔ Только для работодателей.")
        return
    vacancies = get_vacancies_by_owner(message.from_user.id)
    if not vacancies:
        vacancies = get_active_vacancies()
    if not vacancies:
        await message.answer("📋 Активных вакансий нет. Создайте через «➕ Создать вакансию».")
        return
    await message.answer(f"📋 <b>Ваши вакансии ({len(vacancies)}):</b>", parse_mode="HTML")
    for v in vacancies[:20]:
        await message.answer(
            f"💼 <b>{v['title']}</b> · {texts.salary_range(v['salary_from'], v['salary_to'])}\n"
            f"{vac_location(v)}, {v.get('city') or 'Екатеринбург'}\n"
            f"🕐 {v['schedule'] or '—'}",
            reply_markup=kb.admin_vacancy_kb(v["id"]),
            parse_mode="HTML",
        )


@router.message(F.text == kb.BTN_EMPLOYER_APPS)
async def menu_employer_apps(message: Message, state: FSMContext):
    await state.clear()
    if role_of(message.from_user.id) != "admin":
        await message.answer("⛔ Только для работодателей.")
        return
    apps = get_applications_by_owner(message.from_user.id)
    if not apps:
        await message.answer(
            "📄 У вас пока нет откликов на вакансии.\n\n"
            "Они появятся здесь, как только соискатель откликнется.",
            reply_markup=kb.main_menu("admin"),
        )
        return

    # группируем по вакансиям, новые сверху
    groups = {}
    for a in apps:
        groups.setdefault(a["vacancy_id"], []).append(a)

    new_count = sum(1 for a in apps if a["status"] == "new")
    await message.answer(
        f"📄 <b>Отклики на вакансии:</b> {len(apps)}"
        f" · вакансий: <b>{len(groups)}</b>"
        + (f" · новых: <b>{new_count}</b>" if new_count else ""),
        parse_mode="HTML",
    )

    for vid, items in groups.items():
        for a in items[:20]:
            await message.answer(
                texts.application_card(a),
                reply_markup=kb.application_status_kb(a["id"]),
                parse_mode="HTML",
            )


async def _menu_stats_disabled(message: Message, state: FSMContext):
    await state.clear()
    if role_of(message.from_user.id) != "admin":
        await message.answer("⛔ Только для работодателей.")
        return
    await message.answer(
        f"📊 <b>Статистика</b>\n\n"
        f"🏙 Городов: {len(get_cities())}\n"
        f"📍 ПВЗ в базе: {count_pvz()}\n"
        f"💼 Активных вакансий: {count_vacancies()}\n"
        f"📄 Всего откликов: {count_applications()}\n"
        f"🏪 Анкет «Ищу работу в ПВЗ»: {count_pvz_seekers()}",
        parse_mode="HTML",
    )


@router.message(F.text == kb.BTN_PVZ_SEEKERS)
async def menu_pvz_seekers(message: Message, state: FSMContext):
    await state.clear()
    if role_of(message.from_user.id) != "admin":
        await message.answer("⛔ Только для работодателей.")
        return
    seekers = get_pvz_seekers()
    if not seekers:
        await message.answer("🏪 Анкет пока нет.")
        return
    await message.answer(
        f"🏪 <b>Анкеты «Ищу работу в ПВЗ»</b>\n"
        f"Всего: <b>{len(seekers)}</b> · новые сверху",
        parse_mode="HTML",
    )
    for i, s in enumerate(seekers[:20], 1):
        await send_seeker_card(
            message,
            texts.seeker_list_item(s, i),
            reply_markup=kb.seeker_offer_kb(s["id"]),
        )


@router.callback_query(F.data.startswith("scity:"))
async def admin_seekers_city(callback: CallbackQuery):
    city = callback.data.split(":", 1)[1]
    seekers = get_pvz_seekers_by_city(city)

    if not seekers:
        await callback.message.edit_text(
            f"📍 <b>{city}</b>\n\n😔 Анкет пока нет.",
            reply_markup=kb.back_kb("back:scities", "◀️ Другой город"),
            parse_mode="HTML",
        )
        await callback.answer()
        return

    lines = [f"📍 <b>{city}</b>", f"🏪 Анкет: <b>{len(seekers)}</b>", ""]
    for i, s in enumerate(seekers[:20], 1):
        lines.append(texts.seeker_list_item(s, i))
        lines.append("")

    await callback.message.edit_text(
        "\n".join(lines).strip(),
        reply_markup=kb.back_kb("back:scities", "◀️ Другой город"),
        parse_mode="HTML",
    )
    await callback.answer()


async def _send_offer(message: Message, state: FSMContext, employer, text):
    """Сохраняет отклик и уведомляет соискателя."""
    data = await state.get_data()
    sid = data.get("offer_seeker_id")
    seeker = get_pvz_seeker(sid) if sid else None
    if not seeker:
        await state.clear()
        await message.answer("❌ Анкета не найдена. Откройте «🏪 Анкеты соискателей» заново.")
        return

    mine = get_vacancies_by_owner(employer.id)
    vacancy_id = mine[0]["id"] if mine else None

    create_seeker_offer(sid, seeker["user_id"], employer.id,
                        vacancy_id=vacancy_id, message=text)
    await state.clear()

    contact = f"@{employer.username}" if employer.username else f"ID {employer.id}"
    body = (
        f"✉️ <b>Вам откликнулся работодатель!</b>\n\n"
        f"Анкета: <b>{seeker['name']}</b>\n"
        f"Контакт работодателя: {contact}\n"
    )
    if text:
        body += f"\n💬 {text}"
    try:
        await message.bot.send_message(seeker["user_id"], body, parse_mode="HTML")
    except Exception as e:
        logger.warning("Не удалось уведомить соискателя %s: %s", seeker["user_id"], e)

    await message.answer(
        f"✅ Отклик отправлен соискателю <b>{seeker['name']}</b>.",
        reply_markup=kb.main_menu("admin"),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("soffer:"))
async def seeker_offer(callback: CallbackQuery, state: FSMContext):
    """Работодатель откликается на анкету соискателя."""
    sid = int(callback.data.split(":", 1)[1])
    seeker = get_pvz_seeker(sid)
    if not seeker:
        await callback.answer("Анкета не найдена", show_alert=True)
        return
    if seeker["user_id"] == callback.from_user.id:
        await callback.answer("Это ваша анкета", show_alert=True)
        return
    if has_offered(sid, callback.from_user.id):
        await callback.answer("Вы уже откликнулись на эту анкету", show_alert=True)
        return

    await state.update_data(offer_seeker_id=sid)
    await state.set_state(OfferForm.message)
    await callback.message.answer(
        f"✉️ Отклик на анкету <b>{seeker['name']}</b>\n\n"
        f"Напишите сообщение соискателю — вакансия, адрес ПВЗ, график, зарплата.\n"
        f"Или нажмите «Пропустить» — соискатель получит ваш контакт.",
        reply_markup=kb.offer_skip_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(OfferForm.message, F.data == "oskip")
async def seeker_offer_skip(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_reply_markup(reply_markup=None)
    await _send_offer(callback.message, state, callback.from_user, None)
    await callback.answer()


@router.message(OfferForm.message)
async def seeker_offer_message(message: Message, state: FSMContext):
    data = await state.get_data()
    sid = data.get("offer_seeker_id")
    seeker = get_pvz_seeker(sid) if sid else None
    if not seeker:
        await state.clear()
        await message.answer("❌ Анкета не найдена. Откройте «🏪 Анкеты соискателей» заново.")
        return

    text = (message.text or "").strip()
    if len(text) < 3:
        await message.answer("❌ Слишком коротко. Напишите сообщение или нажмите «Пропустить».")
        return
    await _send_offer(message, state, message.from_user, text)


@router.callback_query(F.data == "back:adminmenu")
async def back_admin_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "💼 <b>Меню работодателя</b>\n\nВыберите действие:",
        parse_mode="HTML",
    )
    await callback.message.answer(
        "Главное меню:",
        reply_markup=kb.main_menu("admin"),
    )
    await callback.answer()


@router.callback_query(F.data == "back:scities")
async def admin_back_scities(callback: CallbackQuery):
    cities = get_seeker_cities()
    await callback.message.edit_text(
        f"🏪 <b>Анкеты «Ищу работу в ПВЗ»</b>\n\n"
        f"Городов с анкетами: <b>{len(cities)}</b>\n\n"
        f"📍 Выберите город:",
        reply_markup=kb.seeker_cities_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(F.text == kb.BTN_ADD_PVZ)
async def menu_add_pvz(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "📍 Добавление ПВЗ отключено.\n\n"
        "Вакансии создаются с выбором района Екатеринбурга.",
        reply_markup=kb.main_menu(role_of(message.from_user.id)),
    )


async def _menu_add_pvz_disabled(message: Message, state: FSMContext):
    cities = get_cities()

    # Город один — сразу спрашиваем улицу
    if len(cities) == 1:
        city = cities[0]
        await state.update_data(city=city)
        await state.set_state(PvzForm.address)
        await message.answer(
            f"📍 <b>Добавление ПВЗ</b>\n\n"
            f"Город: <b>{city}</b>\n\n"
            f"Введите улицу и дом (например: <i>ул. Ленина, 50</i>):",
            reply_markup=kb.back_kb("back:adminmenu", "◀️ Назад"),
            parse_mode="HTML",
        )
        return

    await state.set_state(PvzForm.city)
    await message.answer("📍 Введите город:")


@router.message(F.text == kb.BTN_FIND_JOB)
async def menu_find_job(message: Message, state: FSMContext):
    await state.clear()
    await show_all_vacancies(message)


@router.message(F.text == kb.BTN_SEEKER_FORM)
async def menu_seeker_form(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(SeekerForm.name)
    await message.answer(
        "📝 <b>Анкета ищу работу</b>\n\n"
        "Шаг 1 из 10. Введите ваше имя:",
        parse_mode="HTML",
    )


@router.message(F.text == kb.BTN_MY_SEEKER_FORMS)
async def menu_my_seeker_forms(message: Message, state: FSMContext):
    await state.clear()
    seekers = get_user_pvz_seekers(message.from_user.id)
    if not seekers:
        await message.answer("📋 У вас пока нет анкет. Нажмите «Анкета ищу работу».")
        return
    await message.answer(
        f"📋 <b>Ваши анкеты:</b> {len(seekers)}\n\n"
        f"Каждая анкета — отдельным сообщением.\n"
        f"🗑 Чтобы удалить — нажмите кнопку под ней.",
        parse_mode="HTML",
    )
    for s in seekers[:10]:
        await message.answer(
            f"{texts.STATUS.get(s['status'], '🆕')} <b>{s['name']}</b>\n"
            f"📱 {s['phone']}\n"
            f"🏙 {s.get('city') or 'Екатеринбург'}"
            f"{', ' + s['microdistrict'] if s.get('microdistrict') else ''}\n"
            f"📅 {texts.created_at(s['created_at'])}",
            reply_markup=kb.my_seekers_kb([s]),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("delask:"))
async def seeker_delete_ask(callback: CallbackQuery):
    sid = int(callback.data.split(":", 1)[1])
    seeker = get_pvz_seeker(sid)
    if not seeker or seeker["user_id"] != callback.from_user.id:
        await callback.answer("Анкета не найдена", show_alert=True)
        return
    await callback.message.edit_text(
        f"🗑 <b>Удалить анкету?</b>\n\n"
        f"👤 {seeker['name']}\n"
        f"📱 {seeker['phone']}\n"
        f"🏙 {seeker.get('city') or '—'}\n"
        f"📅 {texts.created_at(seeker['created_at'])}\n\n"
        f"Действие необратимо.",
        reply_markup=kb.confirm_delete_kb(sid),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "delno")
async def seeker_delete_cancel(callback: CallbackQuery):
    await callback.message.edit_text("❌ Удаление отменено.")
    await callback.answer()


@router.callback_query(F.data.startswith("delyes:"))
async def seeker_delete_confirm(callback: CallbackQuery):
    sid = int(callback.data.split(":", 1)[1])
    if delete_pvz_seeker(sid, callback.from_user.id):
        await callback.message.edit_text("✅ Анкета удалена.")
    else:
        await callback.message.edit_text("❌ Анкета не найдена или уже удалена.")
    await callback.answer()


@router.message(F.text == kb.BTN_MY_APPLICATIONS)
async def menu_my_applications(message: Message, state: FSMContext):
    await state.clear()
    apps = get_user_applications(message.from_user.id)
    if not apps:
        await message.answer("📄 У вас пока нет откликов.")
        return
    await message.answer(
        f"📄 <b>Ваши отклики</b>\n\nВсего: <b>{len(apps)}</b>",
        parse_mode="HTML",
    )
    for a in apps[:15]:
        await message.answer(
            texts.my_application_card(a),
            reply_markup=kb.my_application_kb(a["id"], a["vacancy_id"]),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("appdelask:"))
async def application_delete_ask(callback: CallbackQuery):
    aid = int(callback.data.split(":", 1)[1])
    app = get_application(aid)
    if not app:
        await callback.answer("Отклик не найден", show_alert=True)
        return
    uid = callback.from_user.id
    is_owner = get_vacancy_owner(app["vacancy_id"]) == uid
    if app["user_id"] != uid and not is_owner:
        await callback.answer("Отклик не найден", show_alert=True)
        return
    await callback.message.edit_text(
        f"🗑 <b>Удалить отклик?</b>\n\n"
        f"💼 {app['title']}\n"
        f"📅 {texts.created_at(app['created_at'])}\n\n"
        f"Действие необратимо.",
        reply_markup=kb.confirm_app_delete_kb(aid),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "appdelno")
async def application_delete_cancel(callback: CallbackQuery):
    await callback.message.edit_text("❌ Удаление отменено.")
    await callback.answer()


@router.callback_query(F.data.startswith("appdelyes:"))
async def application_delete_confirm(callback: CallbackQuery):
    aid = int(callback.data.split(":", 1)[1])
    uid = callback.from_user.id
    if delete_application(aid, uid) or delete_application_by_owner(aid, uid):
        await callback.message.edit_text("✅ Отклик удалён.")
    else:
        await callback.message.edit_text("❌ Отклик не найден или уже удалён.")
    await callback.answer()


@router.message(F.text == kb.BTN_SWITCH_ROLE)
async def menu_switch_role(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🔄 <b>Смена роли</b>\n\n"
        "Выберите, кем хотите быть сейчас:\n\n"
        "🔍 <b>Соискатель</b> — поиск работы, анкета, отклики\n"
        "💼 <b>Работодатель</b> — вакансии, отклики, анкеты",
        reply_markup=kb.role_kb(),
        parse_mode="HTML",
    )


@router.message(F.text == kb.BTN_PROFILE)
async def menu_profile(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👤 Профиль убран из меню.\n\n"
        "Ваши данные — в анкете «Анкета ищу работу».",
        reply_markup=kb.main_menu(role_of(message.from_user.id)),
    )


async def _menu_profile_disabled(message: Message, state: FSMContext):
    user = get_user(message.from_user.id)
    if not user:
        await message.answer("Профиль не найден. Нажмите /start")
        return
    await message.answer(
        f"👤 <b>Ваш профиль</b>\n\n"
        f"📛 Имя: {user.get('first_name') or '—'}\n"
        f"🆔 @{user.get('username') or '—'}\n"
        f"🎭 Роль: {'💼 Работодатель' if user.get('role') == 'admin' else '🔍 Соискатель'}\n"
        f"📅 Регистрация: {user['created_at']}",
        parse_mode="HTML",
    )


# ==================== 3. CALLBACK-КНОПКИ МЕНЮ ====================

@router.callback_query(F.data == "start")
async def cb_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "🎯 <b>Кем вы хотите быть?</b>\n"
        "➖➖➖➖➖➖➖➖\n\n"
        "🔍 <b>Соискатель</b>\n"
        "<i>найти работу, анкета, отклики</i>\n\n"
        "💼 <b>Работодатель</b>\n"
        "<i>вакансии, отклики, анкеты</i>",
        reply_markup=kb.role_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("role:"))
async def cb_role(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    role = callback.data.split(":", 1)[1]
    set_user_role(callback.from_user.id, role)
    label = "💼 Работодатель" if role == "admin" else "🔍 Соискатель"
    await callback.message.edit_text(
        f"✅ <b>Роль выбрана</b>\n"
        f"➖➖➖➖➖➖➖➖\n\n"
        f"Вы — {label}\n"
        f"📍 Екатеринбург\n\n"
        f"<i>Меню внизу обновлено.</i>",
        parse_mode="HTML",
    )
    await callback.message.answer(
        "🏠 <b>Главное меню</b>", reply_markup=kb.main_menu(role), parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()


def vac_location(v) -> str:
    """Микрорайон, если есть; иначе адрес ПВЗ; иначе город."""
    md = v.get("microdistrict") if hasattr(v, "get") else None
    if md:
        return f"🏘 {md}"
    addr = v.get("address") if hasattr(v, "get") else None
    if addr:
        return f"📍 {addr}"
    return "📍 —"


# ==================== 4. СОСТОЯНИЯ: ВАКАНСИЯ ====================

@router.callback_query(VacancyForm.city, F.data.startswith("vcity:"))
async def vac_city(callback: CallbackQuery, state: FSMContext):
    city = callback.data.split(":", 1)[1]
    await state.update_data(city=city)
    await state.set_state(VacancyForm.microdistrict)
    await callback.message.edit_text(
        f"📍 <b>{city}</b>\n\nВыберите район:",
        reply_markup=kb.districts_kb("vmd", "back:vcities"),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(VacancyForm.microdistrict, F.data == "back:vcities")
async def vac_md_back_cities(callback: CallbackQuery, state: FSMContext):
    await state.set_state(VacancyForm.city)
    await callback.message.edit_text("📍 Выберите город:", reply_markup=kb.cities_kb("vcity"))
    await callback.answer()


@router.callback_query(VacancyForm.microdistrict, F.data.startswith("vmddd:"))
async def vac_district(callback: CallbackQuery, state: FSMContext):
    district = callback.data.split(":", 1)[1]
    data = await state.get_data()
    city = data.get("city") or "Екатеринбург"
    await callback.message.edit_text(
        f"📍 <b>{city}</b> → <b>{district}</b>\n\nВыберите микрорайон:",
        reply_markup=kb.microdistricts_kb("vmd", "back:adminmenu", "◀️ Назад", district=district),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(VacancyForm.microdistrict, F.data == "vmdback")
async def vac_district_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    city = data.get("city") or "Екатеринбург"
    await callback.message.edit_text(
        f"📍 <b>{city}</b>\n\nВыберите район:",
        reply_markup=kb.districts_kb("vmd", "back:adminmenu", "◀️ Назад"),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(VacancyForm.microdistrict, F.data.startswith("vmdmd:"))
async def vac_microdistrict(callback: CallbackQuery, state: FSMContext):
    md = callback.data.split(":", 1)[1]
    data = await state.get_data()
    city = data.get("city") or "Екатеринбург"
    await state.update_data(microdistrict=md)
    await state.set_state(VacancyForm.title)
    await callback.message.edit_text(
        f"🏘 Микрорайон: <b>{md}</b>, {city}\n\n"
        f"Введите название вакансии:\n<i>Например: Оператор ПВЗ</i>",
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(VacancyForm.pvz, F.data == "back:vcities")
async def vac_back_cities(callback: CallbackQuery, state: FSMContext):
    await state.set_state(VacancyForm.city)
    await callback.message.edit_text("📍 Выберите город:", reply_markup=kb.cities_kb("vcity"))
    await callback.answer()


@router.callback_query(VacancyForm.pvz, F.data.startswith("vpvz:"))
async def vac_pvz(callback: CallbackQuery, state: FSMContext):
    pvz_id = int(callback.data.split(":", 1)[1])
    pvz = get_pvz(pvz_id)
    if not pvz:
        await callback.answer("ПВЗ не найден", show_alert=True)
        return
    await state.update_data(pvz_id=pvz_id)
    await state.set_state(VacancyForm.title)
    await callback.message.edit_text(
        f"📍 ПВЗ: <b>{pvz['address']}</b>, {pvz['city']}\n\n"
        f"Введите название вакансии:\n<i>Например: Оператор ПВЗ</i>",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(VacancyForm.title)
async def vac_title(message: Message, state: FSMContext):
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 100:
        await message.answer("❌ Название от 2 до 100 символов. Попробуйте ещё:")
        return
    await state.update_data(title=title)
    await state.set_state(VacancyForm.salary_from)
    await message.answer("💰 Зарплата ОТ (₽). Или «Пропустить»:", reply_markup=kb.skip_kb())


@router.callback_query(VacancyForm.salary_from, F.data == "skip")
async def vac_salary_from_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(salary_from=None)
    await state.set_state(VacancyForm.salary_to)
    await callback.message.edit_text(
        "💰 Зарплата ДО (₽). Или «Пропустить»:", reply_markup=kb.skip_kb()
    )
    await callback.answer()


@router.message(VacancyForm.salary_from)
async def vac_salary_from(message: Message, state: FSMContext):
    value = (message.text or "").replace(" ", "").replace("₽", "")
    if not value.isdigit():
        await message.answer("❌ Введите число или нажмите «Пропустить».")
        return
    await state.update_data(salary_from=int(value))
    await state.set_state(VacancyForm.salary_to)
    await message.answer("💰 Зарплата ДО (₽). Или «Пропустить»:", reply_markup=kb.skip_kb())


@router.callback_query(VacancyForm.salary_to, F.data == "skip")
async def vac_salary_to_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(salary_to=None)
    await state.set_state(VacancyForm.schedule)
    await callback.message.edit_text("🕐 График работы:", reply_markup=kb.schedule_kb())
    await callback.answer()


@router.message(VacancyForm.salary_to)
async def vac_salary_to(message: Message, state: FSMContext):
    value = (message.text or "").replace(" ", "").replace("₽", "")
    if not value.isdigit():
        await message.answer("❌ Введите число или нажмите «Пропустить».")
        return
    await state.update_data(salary_to=int(value))
    await state.set_state(VacancyForm.schedule)
    await message.answer("🕐 График работы:", reply_markup=kb.schedule_kb())


@router.callback_query(VacancyForm.schedule, F.data.startswith("sch:"))
async def vac_schedule(callback: CallbackQuery, state: FSMContext):
    await state.update_data(schedule=callback.data.split(":", 1)[1])
    await state.set_state(VacancyForm.description)
    await callback.message.edit_text(
        "📝 Описание вакансии. Или «Пропустить»:", reply_markup=kb.skip_kb()
    )
    await callback.answer()


@router.callback_query(VacancyForm.description, F.data == "skip")
async def vac_description_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(description=None)
    await state.set_state(VacancyForm.contact_name)
    await callback.message.edit_text(
        "👤 <b>Контактное лицо</b>\n\nВведите имя того, кто оставляет вакансию:",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(VacancyForm.description)
async def vac_description(message: Message, state: FSMContext):
    await state.update_data(description=message.text)
    await state.set_state(VacancyForm.contact_name)
    await message.answer(
        "👤 <b>Контактное лицо</b>\n\nВведите имя того, кто оставляет вакансию:",
        parse_mode="HTML",
    )


@router.message(VacancyForm.contact_name)
async def vac_contact_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not 2 <= len(name) <= 60:
        await message.answer("❌ Имя от 2 до 60 символов. Попробуйте ещё:")
        return
    await state.update_data(contact_name=name)
    await state.set_state(VacancyForm.contact_phone)
    await message.answer(
        "📱 <b>Номер телефона для связи</b>\n\n"
        "Обязательное поле. Введите номер или отправьте контакт кнопкой ниже.\n"
        "<i>Например: +7 912 345-67-89</i>",
        reply_markup=kb.phone_kb(),
        parse_mode="HTML",
    )


@router.message(VacancyForm.contact_phone)
async def vac_contact_phone(message: Message, state: FSMContext):
    phone = (message.text or "").strip()
    if message.contact and message.contact.phone_number:
        phone = message.contact.phone_number
    if not valid_phone(phone):
        await message.answer(
            "❌ Номер не распознан. Нужны 11 цифр, начиная с 7 или 8.\n"
            "<i>Например: +7 912 345-67-89</i>\n\n"
            "Без телефона вакансию создать нельзя.",
            reply_markup=kb.phone_kb(),
            parse_mode="HTML",
        )
        return
    await state.update_data(contact_phone=normalize_phone(phone))

    data = await state.get_data()
    if not data.get("contact_phone"):
        await message.answer(
            "❌ Телефон обязателен. Введите номер ещё раз:",
            reply_markup=kb.phone_kb(),
        )
        return
    await state.clear()

    try:
        vid = create_vacancy(
            pvz_id=None,
            title=data["title"],
            salary_from=data.get("salary_from"),
            salary_to=data.get("salary_to"),
            schedule=data.get("schedule"),
            description=data.get("description"),
            contact_name=data.get("contact_name"),
            contact_phone=data.get("contact_phone"),
            owner_id=message.from_user.id,
            microdistrict=data.get("microdistrict"),
        )
    except Exception as e:
        logger.exception("Ошибка создания вакансии")
        await message.answer(
            f"❌ Не удалось сохранить вакансию.\n\n"
            f"Причина: <code>{type(e).__name__}: {e}</code>",
            reply_markup=kb.main_menu("admin"),
            parse_mode="HTML",
        )
        return

    pvz = get_pvz(data.get("pvz_id")) if data.get("pvz_id") else None
    if not pvz:
        pvz = {"address": data.get("microdistrict") or "—", "city": "Екатеринбург"}
    await message.answer(
        texts.vacancy_created(data, pvz, vid),
        reply_markup=kb.main_menu("admin"),
        parse_mode="HTML",
    )


# ==================== 3.5 РЕДАКТИРОВАНИЕ ВАКАНСИИ ====================

EDIT_LABELS = {
    "title": "📛 Название",
    "salary": "💰 Зарплата",
    "schedule": "🕐 График",
    "description": "📝 Описание",
    "contact_name": "👤 Контактное лицо",
    "contact_phone": "📱 Телефон",
}


def _vacancy_owner_ok(vid: int, uid: int) -> bool:
    return get_vacancy_owner(vid) == uid


@router.callback_query(F.data.startswith("vedit:"))
async def vacancy_edit_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    vid = int(callback.data.split(":", 1)[1])
    if not _vacancy_owner_ok(vid, callback.from_user.id):
        await callback.answer("Вакансия не найдена", show_alert=True)
        return
    v = get_vacancy(vid)
    if not v:
        await callback.answer("Вакансия не найдена", show_alert=True)
        return
    await callback.message.edit_text(
        f"✏️ <b>Редактирование вакансии</b>\n\n"
        f"💼 {v['title']}\n"
        f"💰 {texts.salary_range(v['salary_from'], v['salary_to'])}\n"
        f"🕐 {v['schedule'] or '—'}\n\n"
        f"Что изменить?",
        reply_markup=kb.vacancy_edit_kb(vid),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vedback:"))
async def vacancy_edit_back(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    vid = int(callback.data.split(":", 1)[1])
    v = get_vacancy(vid)
    if not v:
        await callback.answer("Вакансия не найдена", show_alert=True)
        return
    await callback.message.edit_text(
        f"💼 <b>{v['title']}</b> · {texts.salary_range(v['salary_from'], v['salary_to'])}\n"
        f"{vac_location(v)}, {v.get('city') or 'Екатеринбург'}\n"
        f"🕐 {v['schedule'] or '—'}",
        reply_markup=kb.admin_vacancy_kb(vid),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vedf:"))
async def vacancy_edit_field(callback: CallbackQuery, state: FSMContext):
    _, field, vid = callback.data.split(":")
    vid = int(vid)
    if not _vacancy_owner_ok(vid, callback.from_user.id):
        await callback.answer("Вакансия не найдена", show_alert=True)
        return
    await state.update_data(edit_vid=vid, edit_field=field)
    await state.set_state(VacancyEdit.value)

    if field == "salary":
        await callback.message.edit_text(
            "💰 Введите зарплату:\n\n"
            "<i>2000 — от 2000 ₽\n2000-3000 — диапазон</i>",
            parse_mode="HTML",
        )
    elif field == "schedule":
        await callback.message.edit_text("🕐 График работы:", reply_markup=kb.schedule_kb())
    elif field == "contact_phone":
        await callback.message.edit_text(
            "📱 Введите номер телефона:\n<i>Например: +7 912 345-67-89</i>",
            reply_markup=kb.phone_kb(),
            parse_mode="HTML",
        )
    else:
        await callback.message.edit_text(
            f"{EDIT_LABELS.get(field, field)}\n\nВведите новое значение:"
        )
    await callback.answer()


@router.callback_query(VacancyEdit.value, F.data.startswith("sch:"))
async def vacancy_edit_schedule(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    vid = data.get("edit_vid")
    await state.clear()
    if not vid or not update_vacancy(vid, callback.from_user.id, schedule=callback.data.split(":", 1)[1]):
        await callback.answer("Не удалось сохранить", show_alert=True)
        return
    await callback.message.edit_text("✅ График обновлён.")
    await callback.answer()


@router.message(VacancyEdit.value, F.contact)
async def vacancy_edit_contact(message: Message, state: FSMContext):
    """Кнопка «Отправить мой номер» — контакт приходит без текста."""
    data = await state.get_data()
    vid, field = data.get("edit_vid"), data.get("edit_field")
    if not vid or field != "contact_phone":
        await state.clear()
        return
    phone = message.contact.phone_number
    await state.clear()
    if update_vacancy(vid, message.from_user.id,
                      contact_phone=normalize_phone(phone)):
        await message.answer("✅ Телефон обновлён.",
                             reply_markup=kb.main_menu("admin"))
    else:
        await message.answer("❌ Не удалось сохранить.",
                             reply_markup=kb.main_menu("admin"))


@router.message(VacancyEdit.value)
async def vacancy_edit_value(message: Message, state: FSMContext):
    data = await state.get_data()
    vid, field = data.get("edit_vid"), data.get("edit_field")
    if not vid or not field:
        await state.clear()
        return
    text = (message.text or "").strip()
    if message.contact and message.contact.phone_number:
        text = message.contact.phone_number
    if not text:
        await message.answer("❌ Введите значение текстом или отправьте контакт.")
        return

    if field == "title":
        if not 2 <= len(text) <= 100:
            await message.answer("❌ Название от 2 до 100 символов. Попробуйте ещё:")
            return
        ok = update_vacancy(vid, message.from_user.id, title=text)
    elif field == "salary":
        raw = text.replace(" ", "").replace("₽", "")
        if "-" in raw:
            a, b = raw.split("-", 1)
            if not (a.isdigit() and b.isdigit()):
                await message.answer("❌ Формат: 2000-3000 или одно число.")
                return
            ok = update_vacancy(vid, message.from_user.id,
                                salary_from=int(a), salary_to=int(b))
        elif raw.isdigit():
            ok = update_vacancy(vid, message.from_user.id,
                                salary_from=int(raw), salary_to=None)
        else:
            await message.answer("❌ Введите число или диапазон: 2000-3000.")
            return
    elif field == "contact_phone":
        if not valid_phone(text):
            await message.answer(
                "❌ Номер не распознан. Нужны 11 цифр, начиная с 7 или 8.",
                reply_markup=kb.phone_kb(),
            )
            return
        ok = update_vacancy(vid, message.from_user.id,
                            contact_phone=normalize_phone(text))
    elif field == "contact_name":
        if not 2 <= len(text) <= 60:
            await message.answer("❌ Имя от 2 до 60 символов. Попробуйте ещё:")
            return
        ok = update_vacancy(vid, message.from_user.id, contact_name=text)
    elif field == "description":
        ok = update_vacancy(vid, message.from_user.id, description=text)
    else:
        ok = False

    await state.clear()
    if ok:
        await message.answer(
            "✅ Вакансия обновлена.",
            reply_markup=kb.main_menu("admin"),
        )
    else:
        await message.answer(
            "❌ Не удалось сохранить изменения.",
            reply_markup=kb.main_menu("admin"),
        )


# ==================== 4. СОСТОЯНИЯ: ПВЗ ====================

@router.message(PvzForm.city)
async def pvz_city(message: Message, state: FSMContext):
    city = (message.text or "").strip()
    if len(city) < 2:
        await message.answer("❌ Введите город:")
        return
    await state.update_data(city=city)
    await state.set_state(PvzForm.address)
    await message.answer("📍 Введите адрес (улица, дом):")


@router.message(PvzForm.address)
async def pvz_address(message: Message, state: FSMContext):
    address = (message.text or "").strip()
    if len(address) < 3:
        await message.answer("❌ Введите адрес:")
        return
    data = await state.get_data()
    await state.clear()
    add_pvz(data["city"], address)
    await message.answer(
        f"✅ ПВЗ добавлен:\n📍 {address}, {data['city']}\n\n"
        f"Всего ПВЗ: {count_pvz()}",
        reply_markup=kb.main_menu("admin"),
    )


# ==================== 4. СОСТОЯНИЯ: ПОИСК РАБОТЫ ====================

async def show_all_vacancies(message: Message):
    """Все активные вакансии Екатеринбурга, новые сверху."""
    send = message.answer
    user_id = message.from_user.id
    city = "Екатеринбург"
    vacancies = get_vacancies_by_city(city)
    if not vacancies:
        await send(
            f"📍 <b>{city}</b>\n\n"
            f"😔 Активных вакансий пока нет.\n"
            f"Загляните позже — новые появляются здесь сразу.",
            parse_mode="HTML",
        )
        return
    await send(
        f"📍 <b>{city}</b>\n"
        f"💼 Активных вакансий: <b>{len(vacancies)}</b>\n\n"
        f"Новые сверху. Нажмите на вакансию, чтобы открыть её.",
        parse_mode="HTML",
    )
    for i, v in enumerate(vacancies[:20], 1):
        await send_vacancy_card(
            message,
            texts.vacancy_list_item(v, i),
            reply_markup=kb.vacancy_open_kb(
                v["id"], has_applied(v["id"], user_id)
            ),
        )


@router.callback_query(F.data.startswith("jcity:"))
async def job_city(callback: CallbackQuery):
    city = callback.data.split(":", 1)[1]
    vacancies = get_vacancies_by_city(city)

    if not vacancies:
        await callback.message.edit_text(
            f"📍 <b>{city}</b>\n\n"
            f"😔 Активных вакансий пока нет.\n"
            f"Загляните позже — новые появляются здесь сразу.",
            reply_markup=kb.back_kb("back:jcities", "◀️ Другой город"),
            parse_mode="HTML",
        )
        await callback.answer()
        return

    # Заголовок
    await callback.message.edit_text(
        f"📍 <b>{city}</b>\n"
        f"💼 Активных вакансий: <b>{len(vacancies)}</b>\n\n"
        f"Нажмите на вакансию, чтобы открыть её.",
        reply_markup=kb.back_kb("back:jcities", "◀️ Назад"),
        parse_mode="HTML",
    )

    # Каждая вакансия — отдельным сообщением
    for i, v in enumerate(vacancies[:20], 1):
        await send_vacancy_card(
            callback.message,
            texts.vacancy_list_item(v, i),
            reply_markup=kb.vacancy_open_kb(
                v["id"], has_applied(v["id"], callback.from_user.id)
            ),
        )

    await callback.answer()


@router.callback_query(F.data == "back:jcities")
async def job_back_cities(callback: CallbackQuery):
    await callback.message.edit_text("📍 Выберите город:", reply_markup=kb.cities_kb("jcity"))
    await callback.answer()


@router.callback_query(F.data.startswith("jpvz:"))
async def job_pvz(callback: CallbackQuery):
    pvz_id = int(callback.data.split(":", 1)[1])
    pvz = get_pvz(pvz_id)
    vacancies = get_vacancies_by_pvz(pvz_id)
    if not vacancies:
        await callback.message.edit_text(
            f"📍 <b>{pvz['address']}</b>\n\n😔 Вакансий пока нет.", parse_mode="HTML"
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        f"📍 <b>{pvz['address']}</b>\n\nВакансии:",
        reply_markup=kb.vacancies_kb(pvz_id, "back:jcities"),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "back:vacs")
async def job_back_vacs(callback: CallbackQuery):
    # карточка вакансии — это фото с подписью, edit_text на ней падает
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_all_vacancies(callback.message)
    await callback.answer()


@router.callback_query(F.data.startswith("vac:"))
async def job_vacancy(callback: CallbackQuery):
    vid = int(callback.data.split(":", 1)[1])
    vacancy = get_vacancy(vid)
    if not vacancy:
        await callback.answer("Вакансия не найдена", show_alert=True)
        return
    applied = has_applied(vid, callback.from_user.id)
    caption = texts.vacancy_card(vacancy)
    markup = kb.vacancy_card_kb(vid, applied)
    try:
        await callback.message.delete()
    except Exception:
        pass
    sent = False
    if VACANCY_PHOTO.exists():
        try:
            await callback.message.answer_photo(
                FSInputFile(str(VACANCY_PHOTO)),
                caption=caption,
                reply_markup=markup,
                parse_mode="HTML",
            )
            sent = True
        except Exception as exc:
            logger.warning("Фото вакансии не отправилось: %s", exc)
    else:
        logger.warning("Файл фото не найден: %s", VACANCY_PHOTO)
    if not sent:
        await callback.message.answer(caption, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("apply:"))
async def job_apply(callback: CallbackQuery, state: FSMContext):
    vid = int(callback.data.split(":", 1)[1])
    if has_applied(vid, callback.from_user.id):
        await callback.answer("Вы уже откликнулись", show_alert=True)
        return
    await state.update_data(vid=vid)
    await state.set_state(ApplyForm.cover)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer(
        "✍️ Напишите сопроводительное письмо\nили нажмите «Пропустить»:",
        reply_markup=kb.skip_kb(),
    )
    await callback.answer()


@router.callback_query(ApplyForm.cover, F.data == "skip")
async def apply_skip(callback: CallbackQuery, state: FSMContext):
    await finish_application(callback.message, state, callback.from_user, None)
    await callback.answer()


@router.message(ApplyForm.cover)
async def apply_cover(message: Message, state: FSMContext):
    await finish_application(message, state, message.from_user, message.text)


def _notify_allowed(owner_id: int) -> bool:
    """Можно ли сейчас уведомлять работодателя: настройка + тихие часы."""
    s = get_settings(owner_id)
    if not s.get("notify_apps", 1):
        return False
    start, end = s.get("quiet_from"), s.get("quiet_to")
    if not start or not end:
        return True
    now = datetime.now().strftime("%H:%M")
    if start <= end:
        return not (start <= now < end)
    return not (now >= start or now < end)


async def finish_application(message: Message, state: FSMContext, user, cover):
    data = await state.get_data()
    await state.clear()
    vid = data.get("vid")
    if not vid:
        await message.answer("❌ Что-то пошло не так. Начните заново.")
        return

    try:
        create_application(vid, user.id, cover)
    except Exception as e:
        logger.exception("Ошибка создания отклика")
        await message.answer(
            f"❌ Не удалось отправить отклик.\n\n"
            f"Причина: <code>{type(e).__name__}: {e}</code>",
            parse_mode="HTML",
        )
        return

    vacancy = get_vacancy(vid)
    await message.answer(
        f"✅ <b>Отклик отправлен!</b>\n\n"
        f"💼 {vacancy['title']}\n"
        f"{vac_location(vacancy)}, {vacancy['city']}\n\n"
        f"Работодатель свяжется с вами.",
        reply_markup=kb.main_menu(role_of(user.id)),
        parse_mode="HTML",
    )
    # Уведомляем работодателя в личку — с полной анкетой соискателя
    owner_id = get_vacancy_owner(vid)
    recipients = [owner_id] if owner_id else list(ADMIN_IDS)
    if not recipients:
        logger.warning("У вакансии %s нет владельца и не задан ADMIN_IDS", vid)
    for owner_id in recipients:
        if not _notify_allowed(owner_id):
            logger.info("Уведомление работодателю %s пропущено (настройки)", owner_id)
            continue
        seeker = get_user_pvz_seekers(user.id)
        seeker = seeker[0] if seeker else None
        salary = f"{seeker['salary_want']} ₽" if seeker and seeker.get("salary_want") else "—"

        lines = [
            "🔔 <b>Новый отклик на вакансию</b>",
            "",
            f"💼 {vacancy['title']}",
            f"{vac_location(vacancy)}, {vacancy['city']}",
            "",
            f"👤 <b>{seeker['name'] if seeker else user.first_name}</b>",
            f"✈️ Telegram: {user.first_name}"
            f"{' (@' + user.username + ')' if user.username else ''}",
        ]
        if seeker:
            owner_settings = get_settings(owner_id)
            phone_line = (
                f"📱 {seeker['phone']}" if owner_settings.get("show_phone", 1)
                else "📱 скрыт — откройте в «📄 Отклики»"
            )
            lines += [
                phone_line,
                f"🎂 {seeker.get('birth_date') or '—'}",
                f"🏙 {seeker.get('city') or '—'}",
                f"💼 Опыт: {texts.EXPERIENCE.get(seeker.get('experience'), '—')}",
                f"🪪 Гражданство: {texts.CITIZENSHIP.get(seeker.get('citizenship'), '—')}",
                f"🕐 Смены: {texts.SHIFTS.get(seeker.get('shifts'), '—')}",
                f"💰 Зарплата: {salary}",
                f"📋 Официально: {texts.OFFICIAL.get(seeker.get('official'), '—')}",
                f"📅 Срок: {texts.TERM.get(seeker.get('term'), '—')}",
                f"💬 О себе: {seeker.get('comment') or '—'}",
            ]
        else:
            lines.append("⚠️ Анкета не заполнена")
        lines += [
            "",
            f"✍️ <b>Сопроводительное:</b> {cover or '—'}",
            "",
            "Открыть отклики: «📋 Мои вакансии» → «👥 Отклики».",
        ]

        try:
            await message.bot.send_message(
                owner_id, "\n".join(lines), parse_mode="HTML"
            )
        except Exception as e:
            logger.warning("Не удалось уведомить работодателя %s: %s", owner_id, e)

    await notify_group(
        message.bot,
        f"🔔 <b>Новый отклик</b>\n\n"
        f"💼 {vacancy['title']}\n"
        f"{vac_location(vacancy)}, {vacancy['city']}\n"
        f"👤 {user.first_name} (@{user.username or '—'})\n"
        f"💬 {cover or '—'}",
    )


# ==================== 4. СОСТОЯНИЯ: АНКЕТА «ИЩУ РАБОТУ» ====================

@router.message(SeekerForm.name)
async def seeker_name(message: Message, state: FSMContext):
    name = normalize_name(message.text)
    if not name:
        await message.answer(
            "❌ Имя только на русском, без цифр и символов.\n"
            "<i>Например: Иван Петров</i>",
            parse_mode="HTML",
        )
        return
    await state.update_data(name=name)
    await state.set_state(SeekerForm.phone)
    await message.answer("Шаг 2 из 10. 📱 Введите номер телефона:")


@router.message(SeekerForm.phone)
async def seeker_phone(message: Message, state: FSMContext):
    phone = (message.text or "").strip()
    if message.contact and message.contact.phone_number:
        phone = message.contact.phone_number
    normalized = normalize_phone(phone)
    if not normalized:
        await message.answer(
            "❌ Неверный номер. Нужно 11 цифр, начиная с +7.\n"
            "<i>Например: +7 912 345-67-89 или 89123456789</i>",
            parse_mode="HTML",
        )
        return
    await state.update_data(phone=normalized)
    await state.set_state(SeekerForm.birth_date)
    await message.answer("Шаг 3 из 10. 🎂 Дата рождения (например: 15.03.1995):")


@router.message(SeekerForm.birth_date)
async def seeker_birth_date(message: Message, state: FSMContext):
    value = (message.text or "").strip()
    parsed = parse_birth_date(value)
    if not parsed:
        await message.answer(
            "❌ Неверная дата. Введите в формате <b>ДД.ММ.ГГГГ</b>, например 15.03.1995.\n"
            "<i>Возраст — от 14 до 80 лет.</i>",
            parse_mode="HTML",
        )
        return
    await state.update_data(birth_date=parsed, city="Екатеринбург")
    await state.set_state(SeekerForm.city)
    await message.answer(
        "Шаг 4 из 10. 🏙 <b>Екатеринбург</b>\n\n"
        "1️⃣ Выберите <b>район</b>, где ищете работу:",
        reply_markup=kb.districts_kb("smd", "back:seekermenu", "◀️ Назад"),
        parse_mode="HTML",
    )


@router.callback_query(SeekerForm.city, F.data.startswith("smddd:"))
async def seeker_district(callback: CallbackQuery, state: FSMContext):
    district = callback.data.split(":", 1)[1]
    await callback.message.edit_text(
        f"📍 <b>Екатеринбург</b> → <b>{district} район</b>\n\n"
        f"2️⃣ Выберите <b>микрорайон</b>:",
        reply_markup=kb.microdistricts_kb("smd", "back:sdistricts", "◀️ К районам",
                                          district=district),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(SeekerForm.city, F.data == "back:sdistricts")
async def seeker_back_districts(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "Шаг 4 из 10. 🏙 <b>Екатеринбург</b>\n\n"
        "1️⃣ Выберите <b>район</b>, где ищете работу:",
        reply_markup=kb.districts_kb("smd", "back:seekermenu", "◀️ Назад"),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(SeekerForm.city, F.data.startswith("smdmd:"))
async def seeker_microdistrict(callback: CallbackQuery, state: FSMContext):
    md = callback.data.split(":", 1)[1]
    await state.update_data(microdistrict=md, city="Екатеринбург")
    await state.set_state(SeekerForm.experience)
    await callback.message.edit_text(
        f"🏘 <b>{md}</b>, Екатеринбург\n\n"
        f"Шаг 5 из 10. 💼 Есть опыт работы в ПВЗ / на складе / в торговле?",
        reply_markup=kb.experience_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(SeekerForm.experience, F.data.startswith("exp:"))
async def seeker_experience(callback: CallbackQuery, state: FSMContext):
    await state.update_data(experience=callback.data.split(":", 1)[1])
    await state.set_state(SeekerForm.citizenship)
    await callback.message.edit_text(
        "Шаг 6 из 10. 🪪 Гражданство РФ?", reply_markup=kb.citizenship_kb()
    )
    await callback.answer()


@router.callback_query(SeekerForm.citizenship, F.data.startswith("cit:"))
async def seeker_citizenship(callback: CallbackQuery, state: FSMContext):
    await state.update_data(citizenship=callback.data.split(":", 1)[1])
    await state.set_state(SeekerForm.shifts)
    await callback.message.edit_text(
        "Шаг 7 из 10. 🕐 Какие смены готовы работать?", reply_markup=kb.shifts_kb()
    )
    await callback.answer()


@router.callback_query(SeekerForm.shifts, F.data.startswith("sh:"))
async def seeker_shifts(callback: CallbackQuery, state: FSMContext):
    await state.update_data(shifts=callback.data.split(":", 1)[1])
    await state.set_state(SeekerForm.salary)
    await callback.message.edit_text(
        "Шаг 8 из 10. 💰 Желаемая зарплата в месяц (₽). Или «Пропустить»:",
        reply_markup=kb.skip_kb(),
    )
    await callback.answer()


@router.callback_query(SeekerForm.salary, F.data == "skip")
async def seeker_salary_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(salary_want=None)
    await state.set_state(SeekerForm.official)
    await callback.message.edit_text(
        "Шаг 9 из 10. 💼 Нужно официальное трудоустройство?", reply_markup=kb.official_kb()
    )
    await callback.answer()


@router.message(SeekerForm.salary)
async def seeker_salary(message: Message, state: FSMContext):
    value = (message.text or "").replace(" ", "").replace("₽", "")
    if not value.isdigit():
        await message.answer("❌ Введите число или нажмите «Пропустить».")
        return
    await state.update_data(salary_want=int(value))
    await state.set_state(SeekerForm.official)
    await message.answer(
        "Шаг 9 из 10. 💼 Нужно официальное трудоустройство?", reply_markup=kb.official_kb()
    )


@router.callback_query(SeekerForm.official, F.data.startswith("off:"))
async def seeker_official(callback: CallbackQuery, state: FSMContext):
    await state.update_data(official=callback.data.split(":", 1)[1])
    await state.set_state(SeekerForm.term)
    await callback.message.edit_text(
        "Шаг 10 из 10. 📅 На какой срок ищете работу?", reply_markup=kb.term_kb()
    )
    await callback.answer()


@router.callback_query(SeekerForm.term, F.data.startswith("term:"))
async def seeker_term(callback: CallbackQuery, state: FSMContext):
    await state.update_data(term=callback.data.split(":", 1)[1])
    await state.set_state(SeekerForm.comment)
    await callback.message.edit_text(
        "💬 Добавьте комментарий (о себе, пожелания) или «Пропустить»:",
        reply_markup=kb.skip_kb(),
    )
    await callback.answer()


@router.callback_query(SeekerForm.comment, F.data == "skip")
async def seeker_comment_skip(callback: CallbackQuery, state: FSMContext):
    await finish_seeker(callback.message, state, callback.from_user, None)
    await callback.answer()


@router.message(SeekerForm.comment)
async def seeker_comment(message: Message, state: FSMContext):
    await finish_seeker(message, state, message.from_user, message.text)


async def finish_seeker(message: Message, state: FSMContext, user, comment):
    data = await state.get_data()
    await state.clear()
    data["comment"] = comment

    if user_has_active_seeker(user.id):
        await message.answer(
            "⚠️ У вас уже есть активная анкета.\n\n"
            "Один пользователь — одна анкета. Удалите текущую в «Мои анкеты», "
            "чтобы создать новую.",
            reply_markup=kb.main_menu("seeker"),
        )
        return

    try:
        sid = create_pvz_seeker(
            user_id=user.id,
            name=data["name"],
            phone=data["phone"],
            birth_date=data.get("birth_date"),
            city=data.get("city") or "Екатеринбург",
            microdistrict=data.get("microdistrict"),
            experience=data.get("experience"),
            citizenship=data.get("citizenship"),
            shifts=data.get("shifts"),
            salary_want=data.get("salary_want"),
            official=data.get("official"),
            term=data.get("term"),
            comment=comment,
        )
    except Exception as e:
        logger.exception("Ошибка сохранения анкеты")
        await message.answer(
            f"❌ Не удалось сохранить анкету.\n\n"
            f"Причина: <code>{type(e).__name__}: {e}</code>",
            parse_mode="HTML",
        )
        return

    card = texts.pvz_seeker_card(data)
    await send_seeker_card(
        message,
        f"✅ <b>Анкета отправлена!</b>\n\n{card}\n\nНомер анкеты: {sid}",
        reply_markup=kb.main_menu(role_of(user.id)),
    )
    await notify_group(
        message.bot,
        f"🏪 <b>Новая анкета: ищу работу в ПВЗ</b>\n\n{card}\n"
        f"🆔 @{user.username or '—'}",
    )


# ==================== 4. СОСТОЯНИЯ: ОТКЛИКИ (АДМИН) ====================

@router.callback_query(F.data.startswith("apps:"))
async def admin_apps(callback: CallbackQuery):
    vid = int(callback.data.split(":", 1)[1])
    vacancy = get_vacancy(vid)
    applications = get_applications(vid)
    if not applications:
        await safe_edit(callback.message, 
            f"💼 <b>{vacancy['title']}</b>\n\n"
            f"📄 У вас пока нет откликов на эту вакансию.", parse_mode="HTML"
        )
        await callback.answer()
        return
    await safe_edit(callback.message, 
        f"💼 <b>{vacancy['title']}</b>\n👥 Отклики: {len(applications)}", parse_mode="HTML"
    )
    for a in applications[:15]:
        await callback.message.answer(
            texts.application_card(a),
            reply_markup=kb.application_status_kb(a["id"]),
            parse_mode="HTML",
        )
    await callback.answer()


@router.callback_query(F.data.startswith("app:"))
async def admin_app_status(callback: CallbackQuery):
    _, status, aid = callback.data.split(":")
    aid = int(aid)
    label = texts.STATUS.get(status, status)

    if not set_application_status(aid, status):
        await callback.answer("Отклик не найден", show_alert=True)
        return

    application = get_application(aid)
    if not application:
        await callback.answer("Отклик не найден", show_alert=True)
        return

    title = application.get("title") or "Вакансия"
    city = application.get("city") or "Екатеринбург"
    md = application.get("vac_md")
    addr = application.get("address")
    place = f"🏘 {md}" if md else (f"📍 {addr}" if addr else f"📍 {city}")

    try:
        await safe_edit(callback.message, 
            f"{label}\n\n💼 <b>{title}</b>\n{place}, {city}",
            parse_mode="HTML",
        )
    except Exception as e:
        logger.warning("Не удалось обновить сообщение отклика: %s", e)

    await callback.answer("Готово")
    try:
        await callback.bot.send_message(
            application["user_id"],
            f"📢 Статус вашего отклика обновлён:\n\n"
            f"💼 <b>{title}</b>\n"
            f"{place}, {city}\n"
            f"Статус: <b>{label}</b>",
            parse_mode="HTML",
        )
    except Exception as e:
        logger.warning("Не удалось уведомить соискателя: %s", e)


@router.callback_query(F.data.startswith("close:"))
async def admin_close_vacancy(callback: CallbackQuery):
    vid = int(callback.data.split(":", 1)[1])
    close_vacancy(vid)
    await safe_edit(callback.message, "🚫 Вакансия закрыта.")
    await callback.answer("Закрыто")


@router.callback_query(F.data.startswith("sk:"))
async def admin_seeker_status(callback: CallbackQuery):
    _, status, sid = callback.data.split(":")
    sid = int(sid)
    seeker = get_pvz_seeker(sid)
    if not seeker:
        await callback.answer("Анкета не найдена", show_alert=True)
        return
    set_pvz_seeker_status(sid, status)
    label = texts.STATUS.get(status, status)
    try:
        await safe_edit(callback.message, f"Анкета: {label}")
    except Exception as e:
        logger.warning("Не удалось обновить сообщение анкеты: %s", e)
    await callback.answer("Готово")

    # Уведомляем соискателя о смене статуса анкеты
    if seeker:
        try:
            await callback.bot.send_message(
                seeker["user_id"],
                f"📢 <b>Статус вашей анкеты обновлён</b>\n\n"
                f"👤 {seeker['name']}\n"
                f"🏙 {seeker.get('city') or '—'}\n"
                f"Статус: <b>{label}</b>",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.warning("Не удалось уведомить соискателя об анкете: %s", e)


# ==================== ЗАПУСК ====================

async def on_startup(bot: Bot):
    init_db()
    loaded = load_pvz()
    logger.info("БД готова. Загружено ПВЗ: %s, всего: %s", loaded, count_pvz())
    me = await bot.get_me()
    # кнопка «Начать» в меню Telegram — открывает /start
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="🚀 Начать — выбрать роль"),
            BotCommand(command="help", description="📖 Помощь"),
            BotCommand(command="cancel", description="❌ Отменить"),
        ])
        logger.info("Меню команд обновлено")
    except Exception as exc:
        logger.warning("Не удалось обновить меню команд: %s", exc)
    logger.info("Бот @%s запущен. Админы: %s", me.username, ADMIN_IDS)


async def main():
    if not BOT_TOKEN:
        logger.error("❌ BOT_TOKEN не задан в .env")
        return
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    @dp.message(F.chat.type.in_({"group", "supergroup"}))
    async def group_messages(message: Message, state: FSMContext):
        text = (message.text or "").strip()
        if text.startswith("/start") or text.startswith("/help"):
            return  # обработают обычные хендлеры
        await group_guard(message, state)

    @dp.callback_query(F.message.chat.type.in_({"group", "supergroup"}))
    async def group_callbacks(callback: CallbackQuery, state: FSMContext):
        await group_guard(callback, state)

    dp.include_router(router)
    dp.startup.register(on_startup)
    logger.info("Запуск polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
