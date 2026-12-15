"""Ozon ПВЗ HR Bot — точка входа. Вся логика в одном файле."""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery

from config import BOT_TOKEN, ADMIN_IDS, GROUP_CHAT_ID
from database import (
    init_db, get_user, create_user, update_user_role, update_user_phone,
    get_all_cities, get_pvz_by_city, get_pvz_by_id, add_pvz_point, count_pvz,
    create_vacancy, get_vacancy_by_id, get_vacancies_by_pvz, get_all_active_vacancies,
    close_vacancy, count_active_vacancies,
    create_application, has_applied, get_applications_by_vacancy,
    get_user_applications, update_application_status, get_application_by_id,
    count_applications,
    create_job_seeker, get_job_seekers, get_user_job_seekers,
    count_job_seekers, update_seeker_status,
    create_pvz_seeker, get_pvz_seekers, get_user_pvz_seekers,
    count_pvz_seekers, update_pvz_seeker_status,
)
from keyboards import (
    main_menu, role_kb, cities_kb, pvz_kb, vacancies_kb, vacancy_card_kb,
    admin_vacancy_kb, app_status_kb, schedule_kb, skip_kb,
    official_kb, term_kb, seeker_status_kb,
    experience_kb, citizenship_kb, shifts_kb, pvz_seeker_status_kb,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

router = Router()


class Vac(StatesGroup):
    city = State()
    pvz = State()
    title = State()
    salary_from = State()
    salary_to = State()
    schedule = State()
    description = State()
    contact_name = State()
    contact_phone = State()


class Seeker(StatesGroup):
    name = State()
    phone = State()
    birth_date = State()
    official = State()
    term = State()
    city = State()
    comment = State()


class PvzSeeker(StatesGroup):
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


class AddPvz(StatesGroup):
    city = State()
    address = State()


class Apply(StatesGroup):
    cover = State()


def is_admin(uid):
    return uid in ADMIN_IDS


def role_of(uid):
    u = get_user(uid)
    if u and u['role']:
        return u['role']
    return 'admin' if is_admin(uid) else 'applicant'


# ==================== СТАРТ ====================

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    user = get_user(uid)

    if not user:
        create_user(uid, message.from_user.username or "", message.from_user.first_name or "")

    if is_admin(uid):
        update_user_role(uid, 'admin')
        await message.answer(
            f"👋 Привет, {message.from_user.first_name}!\n\n"
            f"Вы — 💼 <b>работодатель</b>.\n"
            f"В базе: <b>{count_pvz()}</b> ПВЗ.",
            reply_markup=main_menu('admin'),
            parse_mode="HTML"
        )
        return

    if user and user['role']:
        await message.answer(
            f"👋 С возвращением, {message.from_user.first_name}!",
            reply_markup=main_menu(user['role'])
        )
        return

    await message.answer(
        "👋 Добро пожаловать в бот подбора персонала на ПВЗ Ozon!\n\n"
        "📍 Работаем по Свердловской области.\n\n"
        "Выберите роль:",
        reply_markup=role_kb(),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("role_"))
async def cb_role(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    role = callback.data.replace("role_", "")
    update_user_role(callback.from_user.id, role)
    label = "💼 Работодатель" if role == "admin" else "🔍 Соискатель"
    await callback.message.edit_text(f"✅ Роль: <b>{label}</b>", parse_mode="HTML")
    await callback.message.answer("Главное меню:", reply_markup=main_menu(role))
    await callback.answer()


@router.message(Command("help"))
async def cmd_help(message: Message):
    role = role_of(message.from_user.id)
    if role == 'admin':
        text = (
            "📖 <b>Помощь</b>\n\n"
            "➕ Создать вакансию — новая вакансия\n"
            "📋 Мои вакансии — список и отклики\n"
            "📊 Статистика — цифры по базе\n"
            "📍 Добавить ПВЗ — новая точка\n\n"
            "/start — меню\n/cancel — отменить"
        )
    else:
        text = (
            "📖 <b>Помощь</b>\n\n"
            "🔍 Найти работу — вакансии по городу\n"
            "📄 Мои отклики — статусы\n"
            "👤 Мой профиль — ваши данные\n\n"
            "/start — меню\n/cancel — отменить"
        )
    await message.answer(text, parse_mode="HTML")


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Отменено.", reply_markup=main_menu(role_of(message.from_user.id)))


@router.callback_query(F.data == "to_menu")
async def cb_to_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Главное меню — используйте кнопки ниже.")
    await callback.message.answer("Меню:", reply_markup=main_menu(role_of(callback.from_user.id)))
    await callback.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()


# ==================== КНОПКИ ГЛАВНОГО МЕНЮ (первыми) ====================

@router.message(F.text == "➕ Создать вакансию")
async def btn_create_vacancy(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Только для работодателей.")
        return
    if not get_all_cities():
        await message.answer("😔 Сначала добавьте ПВЗ через «📍 Добавить ПВЗ».")
        return
    await state.clear()
    await state.set_state(Vac.city)
    await message.answer("➕ <b>Создание вакансии</b>\n\n📍 Выберите город:", 
                         reply_markup=cities_kb(), parse_mode="HTML")

@router.message(F.text == "📋 Мои вакансии")
async def btn_my_vacancies(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Только для работодателей.")
        return
    await state.clear()
    vacs = get_all_active_vacancies()
    if not vacs:
        await message.answer("📋 Активных вакансий пока нет. Создайте через «➕ Создать вакансию».")
        return

    await message.answer(f"📋 <b>Ваши вакансии ({len(vacs)}):</b>", parse_mode="HTML")
    for v in vacs[:20]:
        sal = ""
        if v['salary_from'] and v['salary_to']:
            sal = f" · {v['salary_from']}–{v['salary_to']}₽"
        elif v['salary_from']:
            sal = f" · от {v['salary_from']}₽"
        await message.answer(
            f"💼 <b>{v['title']}</b>{sal}\n"
            f"📍 {v['address']}, {v['city']}\n"
            f"🕐 {v['schedule'] or '—'}",
            reply_markup=admin_vacancy_kb(v['id']),
            parse_mode="HTML"
        )

@router.message(F.text == "📊 Статистика")
async def btn_stats(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Только для работодателей.")
        return
    await state.clear()
    await message.answer(
        f"📊 <b>Статистика</b>\n\n"
        f"🏙 Городов: {len(get_all_cities())}\n"
        f"📍 ПВЗ в базе: {count_pvz()}\n"
        f"💼 Активных вакансий: {count_active_vacancies()}\n"
        f"📄 Всего откликов: {count_applications()}\n"
        f"📝 Анкет соискателей: {count_job_seekers()}\n"
        f"🏪 Анкет «Ищу работу в ПВЗ»: {count_pvz_seekers()}",
        parse_mode="HTML"
    )


# ==================== АДМИН: ДОБАВИТЬ ПВЗ ====================

@router.message(F.text == "📍 Добавить ПВЗ")
async def btn_add_pvz(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Только для работодателей.")
        return
    await state.clear()
    await state.set_state(AddPvz.city)
    await message.answer("📍 Введите город:")

@router.message(F.text == "🔍 Найти работу")
async def btn_find_job(message: Message, state: FSMContext):
    await state.clear()
    if not get_all_cities():
        await message.answer("😔 Пока нет доступных вакансий.")
        return
    await message.answer("📍 Выберите город:", reply_markup=cities_kb("jcity"))

@router.message(F.text == "📄 Мои отклики")
async def btn_my_apps(message: Message, state: FSMContext):
    await state.clear()
    apps = get_user_applications(message.from_user.id)
    if not apps:
        await message.answer("📄 У вас пока нет откликов.")
        return

    st = {'new': '🆕 Новый', 'reviewed': '👁 Рассмотрен',
          'accepted': '✅ Принят', 'rejected': '❌ Отклонён'}
    text = "📄 <b>Ваши отклики:</b>\n\n"
    for a in apps[:15]:
        text += (
            f"{st.get(a['status'], '🆕')} <b>{a['title']}</b>\n"
            f"   📍 {a['address']}, {a['city']}\n\n"
        )
    await message.answer(text, parse_mode="HTML")

@router.message(F.text == "👤 Мой профиль")
async def btn_profile(message: Message, state: FSMContext):
    await state.clear()
    u = get_user(message.from_user.id)
    if not u:
        await message.answer("Профиль не найден. Нажмите /start")
        return
    await message.answer(
        f"👤 <b>Ваш профиль</b>\n\n"
        f"📛 Имя: {u['first_name'] or '—'}\n"
        f"🆔 @{u['username'] or '—'}\n"
        f"🏙 Город: {u['city'] or '—'}\n"
        f"📱 Телефон: {u['phone'] or '—'}\n"
        f"📅 Регистрация: {u['created_at']}",
        parse_mode="HTML"
    )



# ==================== НАВИГАЦИЯ НАЗАД ====================

@router.message(F.text == "📝 Оставить анкету")
async def btn_seeker_form(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Seeker.name)
    await message.answer(
        "📝 <b>Анкета соискателя</b>\n\n"
        "Шаг 1 из 6. Введите ваше имя:",
        parse_mode="HTML"
    )

@router.message(F.text == "📋 Мои анкеты")
async def btn_my_seeker_forms(message: Message, state: FSMContext):
    await state.clear()
    items = get_user_job_seekers(message.from_user.id)
    if not items:
        await message.answer("📋 У вас пока нет анкет. Нажмите «📝 Оставить анкету».")
        return

    st = {'new': '🆕 Новая', 'reviewed': '👁 Рассмотрена',
          'accepted': '✅ Принята', 'rejected': '❌ Отклонена'}
    text = "📋 <b>Ваши анкеты:</b>\n\n"
    for s in items[:10]:
        text += (
            f"{st.get(s['status'], '🆕')} <b>{s['name']}</b>\n"
            f"   📱 {s['phone']} · 🏙 {s['city'] or '—'}\n"
            f"   📅 {s['created_at'][:16]}\n\n"
        )
    await message.answer(text, parse_mode="HTML")



# ==================== АДМИН: АНКЕТЫ СОИСКАТЕЛЕЙ ====================

@router.message(F.text == "📝 Анкеты соискателей")
async def btn_admin_seekers(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Только для работодателей.")
        return
    await state.clear()
    items = get_job_seekers(30)
    if not items:
        await message.answer("📝 Анкет пока нет.")
        return

    off_map = {"yes": "✅ Да", "no": "❌ Нет", "any": "🤷 Не важно"}
    term_map = {"day": "1 день", "two": "2 дня", "long": "Постоянно"}
    st = {'new': '🆕', 'reviewed': '👁', 'accepted': '✅', 'rejected': '❌'}

    await message.answer(f"📝 <b>Анкеты соискателей ({len(items)}):</b>", parse_mode="HTML")
    for s in items[:20]:
        await message.answer(
            f"{st.get(s['status'], '🆕')} <b>{s['name']}</b>\n"
            f"📱 {s['phone']}\n"
            f"🎂 {s['birth_date'] or '—'}\n"
            f"💼 Официально: {off_map.get(s['official'], '—')}\n"
            f"📅 Срок: {term_map.get(s['term'], '—')}\n"
            f"🏙 {s['city'] or '—'}\n"
            f"💬 {s['comment'] or '—'}\n"
            f"🕐 {s['created_at'][:16]}",
            reply_markup=seeker_status_kb(s['id']),
            parse_mode="HTML"
        )

@router.message(F.text == "Анкета ищу работу")
async def btn_pvz_seeker(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(PvzSeeker.name)
    await message.answer(
        "📝 <b>Анкета ищу работу</b>\n\n"
        "Шаг 1 из 10. Введите ваше имя:",
        parse_mode="HTML"
    )

@router.message(F.text == "📋 Мои анкеты ПВЗ")
async def btn_my_pvz_forms(message: Message, state: FSMContext):
    await state.clear()
    items = get_user_pvz_seekers(message.from_user.id)
    if not items:
        await message.answer("📋 У вас пока нет анкет ПВЗ. Нажмите «Анкета ищу работу».")
        return

    st = {'new': '🆕 Новая', 'reviewed': '👁 Рассмотрена',
          'accepted': '✅ Принята', 'rejected': '❌ Отклонена'}
    text = "📋 <b>Ваши анкеты ПВЗ:</b>\n\n"
    for s in items[:10]:
        text += (
            f"{st.get(s['status'], '🆕')} <b>{s['name']}</b>\n"
            f"   📱 {s['phone']} · 🏙 {s['city'] or '—'}\n"
            f"   📅 {s['created_at'][:16]}\n\n"
        )
    await message.answer(text, parse_mode="HTML")



# ==================== АДМИН: АНКЕТЫ ПВЗ ====================

@router.message(F.text == "🏪 Анкеты ПВЗ")
async def btn_admin_pvz_seekers(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Только для работодателей.")
        return
    await state.clear()
    items = get_pvz_seekers(30)
    if not items:
        await message.answer("🏪 Анкет ПВЗ пока нет.")
        return

    exp_map = {"yes": "✅ Есть", "no": "❌ Нет"}
    cit_map = {"rf": "🇷🇺 РФ", "other": "🌍 Другое"}
    sh_map = {"day": "☀️ Дневные", "night": "🌙 Ночные", "any": "🔄 Любые"}
    off_map = {"yes": "✅ Да", "no": "❌ Нет", "any": "🤷 Не важно"}
    term_map = {"day": "1 день", "two": "2 дня", "long": "Постоянно"}
    st = {'new': '🆕', 'reviewed': '👁', 'accepted': '✅', 'rejected': '❌'}

    await message.answer(f"🏪 <b>Анкеты «Ищу работу в ПВЗ» ({len(items)}):</b>", parse_mode="HTML")
    for s in items[:20]:
        sal = f"{s['salary_want']} ₽" if s['salary_want'] else "—"
        await message.answer(
            f"{st.get(s['status'], '🆕')} <b>{s['name']}</b>\n"
            f"📱 {s['phone']}\n"
            f"🎂 {s['birth_date'] or '—'}\n"
            f"🏙 {s['city'] or '—'}\n"
            f"💼 Опыт: {exp_map.get(s['experience'], '—')}\n"
            f"🪪 {cit_map.get(s['citizenship'], '—')}\n"
            f"🕐 {sh_map.get(s['shifts'], '—')}\n"
            f"💰 {sal}\n"
            f"📋 Официально: {off_map.get(s['official'], '—')}\n"
            f"📅 {term_map.get(s['term'], '—')}\n"
            f"💬 {s['comment'] or '—'}\n"
            f"🕐 {s['created_at'][:16]}",
            reply_markup=pvz_seeker_status_kb(s['id']),
            parse_mode="HTML"
        )



# ==================== АДМИН: СОЗДАНИЕ ВАКАНСИИ ====================


@router.callback_query(Vac.city, F.data.startswith("city_"))
async def vac_city(callback: CallbackQuery, state: FSMContext):
    city = callback.data[len("city_"):]
    await state.update_data(city=city)
    await state.set_state(Vac.pvz)
    await callback.message.edit_text(
        f"📍 <b>{city}</b>\n\nВыберите ПВЗ:",
        reply_markup=pvz_kb(city),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(Vac.pvz, F.data == "back_cities")
async def vac_back_cities(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Vac.city)
    await callback.message.edit_text("📍 Выберите город:", reply_markup=cities_kb())
    await callback.answer()


@router.callback_query(Vac.pvz, F.data.startswith("pvz_"))
async def vac_pvz(callback: CallbackQuery, state: FSMContext):
    pvz_id = int(callback.data[len("pvz_"):])
    pvz = get_pvz_by_id(pvz_id)
    if not pvz:
        await callback.answer("ПВЗ не найден", show_alert=True)
        return
    await state.update_data(pvz_id=pvz_id)
    await state.set_state(Vac.title)
    await callback.message.edit_text(
        f"📍 ПВЗ: <b>{pvz['address']}</b>, {pvz['city']}\n\n"
        f"Введите название вакансии:\n"
        f"<i>Например: Оператор ПВЗ</i>",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(Vac.title)
async def vac_title(message: Message, state: FSMContext):
    if not message.text or len(message.text) > 100:
        await message.answer("❌ Название до 100 символов. Попробуйте ещё:")
        return
    await state.update_data(title=message.text.strip())
    await state.set_state(Vac.salary_from)
    await message.answer("💰 Зарплата ОТ (₽). Или нажмите «Пропустить»:", reply_markup=skip_kb())


@router.callback_query(Vac.salary_from, F.data == "skip")
async def vac_salary_from_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(salary_from=None)
    await state.set_state(Vac.salary_to)
    await callback.message.edit_text("💰 Зарплата ДО (₽). Или «Пропустить»:", reply_markup=skip_kb())
    await callback.answer()


@router.message(Vac.salary_from)
async def vac_salary_from(message: Message, state: FSMContext):
    txt = (message.text or "").replace(" ", "").replace("₽", "")
    if not txt.isdigit():
        await message.answer("❌ Введите число или нажмите «Пропустить».")
        return
    await state.update_data(salary_from=int(txt))
    await state.set_state(Vac.salary_to)
    await message.answer("💰 Зарплата ДО (₽). Или «Пропустить»:", reply_markup=skip_kb())


@router.callback_query(Vac.salary_to, F.data == "skip")
async def vac_salary_to_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(salary_to=None)
    await state.set_state(Vac.schedule)
    await callback.message.edit_text("🕐 График работы:", reply_markup=schedule_kb())
    await callback.answer()


@router.message(Vac.salary_to)
async def vac_salary_to(message: Message, state: FSMContext):
    txt = (message.text or "").replace(" ", "").replace("₽", "")
    if not txt.isdigit():
        await message.answer("❌ Введите число или нажмите «Пропустить».")
        return
    await state.update_data(salary_to=int(txt))
    await state.set_state(Vac.schedule)
    await message.answer("🕐 График работы:", reply_markup=schedule_kb())


@router.callback_query(Vac.schedule, F.data.startswith("sch_"))
async def vac_schedule(callback: CallbackQuery, state: FSMContext):
    await state.update_data(schedule=callback.data[len("sch_"):])
    await state.set_state(Vac.description)
    await callback.message.edit_text(
        "📝 Описание вакансии. Или «Пропустить»:", reply_markup=skip_kb()
    )
    await callback.answer()


@router.callback_query(Vac.description, F.data == "skip")
async def vac_desc_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(description=None)
    await state.set_state(Vac.contact_name)
    await callback.message.edit_text(
        "👤 <b>Контактное лицо</b>\n\nВведите имя того, кто оставляет вакансию:",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(Vac.description)
async def vac_description(message: Message, state: FSMContext):
    await state.update_data(description=message.text)
    await state.set_state(Vac.contact_name)
    await message.answer(
        "👤 <b>Контактное лицо</b>\n\nВведите имя того, кто оставляет вакансию:",
        parse_mode="HTML"
    )


@router.message(Vac.contact_name)
async def vac_contact_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 60:
        await message.answer("❌ Имя от 2 до 60 символов. Попробуйте ещё:")
        return
    await state.update_data(contact_name=name)
    await state.set_state(Vac.contact_phone)
    await message.answer("📱 Введите номер телефона для связи:")


@router.message(Vac.contact_phone)
async def vac_contact_phone(message: Message, state: FSMContext):
    phone = (message.text or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 10:
        await message.answer("❌ Номер слишком короткий. Введите телефон ещё раз:")
        return
    await state.update_data(contact_phone=phone)
    await finish_vacancy(message, state)


async def finish_vacancy(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()

    try:
        vid = create_vacancy(
            pvz_id=data['pvz_id'],
            title=data['title'],
            salary_from=data.get('salary_from'),
            salary_to=data.get('salary_to'),
            schedule=data.get('schedule'),
            description=data.get('description'),
            contact_name=data.get('contact_name'),
            contact_phone=data.get('contact_phone'),
        )
    except Exception as e:
        logger.exception("Ошибка создания вакансии")
        await message.answer(
            f"❌ Не удалось сохранить вакансию.\n\n"
            f"Причина: <code>{type(e).__name__}: {e}</code>\n\n"
            f"Попробуйте ещё раз через «➕ Создать вакансию».",
            reply_markup=main_menu('admin'),
            parse_mode="HTML"
        )
        return

    pvz = get_pvz_by_id(data['pvz_id'])

    sal = "не указана"
    if data.get('salary_from') and data.get('salary_to'):
        sal = f"{data['salary_from']}–{data['salary_to']} ₽"
    elif data.get('salary_from'):
        sal = f"от {data['salary_from']} ₽"
    elif data.get('salary_to'):
        sal = f"до {data['salary_to']} ₽"

    await message.answer(
        f"✅ <b>Вакансия создана!</b>\n\n"
        f"💼 {data['title']}\n"
        f"📍 {pvz['address']}, {pvz['city']}\n"
        f"💰 {sal}\n"
        f"🕐 {data.get('schedule') or 'не указан'}\n"
        f"👤 {data.get('contact_name') or '—'} · {data.get('contact_phone') or '—'}\n\n"
        f"ID: {vid}",
        reply_markup=main_menu('admin'),
        parse_mode="HTML"
    )


# ==================== АДМИН: МОИ ВАКАНСИИ ====================


@router.callback_query(F.data.startswith("apps_"))
async def cb_apps(callback: CallbackQuery):
    vid = int(callback.data[len("apps_"):])
    vac = get_vacancy_by_id(vid)
    apps = get_applications_by_vacancy(vid)

    if not apps:
        await callback.message.edit_text(
            f"💼 <b>{vac['title']}</b>\n\n😔 Откликов пока нет.",
            parse_mode="HTML"
        )
        await callback.answer()
        return

    emoji = {'new': '🆕', 'reviewed': '👁', 'accepted': '✅', 'rejected': '❌'}
    await callback.message.edit_text(
        f"💼 <b>{vac['title']}</b>\n👥 Отклики: {len(apps)}",
        parse_mode="HTML"
    )
    for a in apps[:15]:
        name = a['first_name'] or a['username'] or "Аноним"
        phone = a['phone'] or "не указан"
        await callback.message.answer(
            f"{emoji.get(a['status'], '🆕')} <b>{name}</b>\n"
            f"📱 {phone}\n"
            f"💬 {a['cover_letter'] or '—'}",
            reply_markup=app_status_kb(a['id']),
            parse_mode="HTML"
        )
    await callback.answer()


@router.callback_query(F.data.startswith("st_"))
async def cb_status(callback: CallbackQuery):
    parts = callback.data.split("_", 2)
    status, aid = parts[1], int(parts[2])
    update_application_status(aid, status)

    app = get_application_by_id(aid)
    labels = {'accepted': '✅ Принят', 'rejected': '❌ Отклонён', 'reviewed': '👁 Рассмотрен'}
    await callback.message.edit_text(
        f"{labels.get(status, status)}\n\n"
        f"💼 {app['title']}\n📍 {app['address']}, {app['city']}",
        parse_mode="HTML"
    )
    await callback.answer("Готово")

    # уведомление соискателю
    try:
        await callback.bot.send_message(
            app['user_id'],
            f"📢 Статус вашего отклика обновлён:\n\n"
            f"💼 <b>{app['title']}</b>\n"
            f"📍 {app['address']}, {app['city']}\n"
            f"Статус: <b>{labels.get(status, status)}</b>",
            parse_mode="HTML"
        )
    except Exception as e:
        logger.warning(f"Не удалось уведомить соискателя: {e}")


@router.callback_query(F.data.startswith("close_"))
async def cb_close_vacancy(callback: CallbackQuery):
    vid = int(callback.data[len("close_"):])
    close_vacancy(vid)
    await callback.message.edit_text("🚫 Вакансия закрыта.")
    await callback.answer("Закрыто")


# ==================== АДМИН: СТАТИСТИКА ====================


@router.message(AddPvz.city)
async def addpvz_city(message: Message, state: FSMContext):
    await state.update_data(city=message.text.strip())
    await state.set_state(AddPvz.address)
    await message.answer("📍 Введите адрес (улица, дом):")


@router.message(AddPvz.address)
async def addpvz_address(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    add_pvz_point(data['city'], message.text.strip())
    await message.answer(
        f"✅ ПВЗ добавлен:\n📍 {message.text.strip()}, {data['city']}\n\n"
        f"Всего ПВЗ: {count_pvz()}",
        reply_markup=main_menu('admin')
    )


# ==================== СОИСКАТЕЛЬ ====================


@router.callback_query(F.data.startswith("jcity_"))
async def job_city(callback: CallbackQuery):
    city = callback.data[len("jcity_"):]
    await callback.message.edit_text(
        f"📍 <b>{city}</b>\n\nВыберите ПВЗ:",
        reply_markup=pvz_kb(city, "jpvz"),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("jpvz_"))
async def job_pvz(callback: CallbackQuery):
    pvz_id = int(callback.data[len("jpvz_"):])
    pvz = get_pvz_by_id(pvz_id)
    vacs = get_vacancies_by_pvz(pvz_id)
    if not vacs:
        await callback.message.edit_text(
            f"📍 <b>{pvz['address']}</b>\n\n😔 Вакансий пока нет.",
            parse_mode="HTML"
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        f"📍 <b>{pvz['address']}</b>\n\nВакансии:",
        reply_markup=vacancies_kb(pvz_id),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vac_"))
async def job_vacancy(callback: CallbackQuery):
    vid = int(callback.data[len("vac_"):])
    v = get_vacancy_by_id(vid)
    applied = has_applied(vid, callback.from_user.id)

    sal = "не указана"
    if v['salary_from'] and v['salary_to']:
        sal = f"{v['salary_from']}–{v['salary_to']} ₽"
    elif v['salary_from']:
        sal = f"от {v['salary_from']} ₽"

    await callback.message.edit_text(
        f"💼 <b>{v['title']}</b>\n\n"
        f"📍 {v['address']}, {v['city']}\n"
        f"💰 {sal}\n"
        f"🕐 {v['schedule'] or '—'}\n"
        f"👤 {v['contact_name'] or '—'} · {v['contact_phone'] or '—'}\n\n"
        f"{v['description'] or ''}",
        reply_markup=vacancy_card_kb(vid, applied),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("apply_"))
async def job_apply(callback: CallbackQuery, state: FSMContext):
    vid = int(callback.data[len("apply_"):])
    if has_applied(vid, callback.from_user.id):
        await callback.answer("Вы уже откликнулись", show_alert=True)
        return
    await state.update_data(vid=vid)
    await state.set_state(Apply.cover)
    await callback.message.edit_text(
        "✍️ Напишите сопроводительное письмо\n"
        "или нажмите «Пропустить»:",
        reply_markup=skip_kb()
    )
    await callback.answer()


@router.callback_query(Apply.cover, F.data == "skip")
async def apply_skip(callback: CallbackQuery, state: FSMContext):
    await do_apply(callback.message, state, callback.from_user, None)
    await callback.answer()


@router.message(Apply.cover)
async def apply_cover(message: Message, state: FSMContext):
    await do_apply(message, state, message.from_user, message.text)


async def do_apply(message: Message, state: FSMContext, user, cover):
    data = await state.get_data()
    await state.clear()
    vid = data.get('vid')
    if not vid:
        await message.answer("❌ Что-то пошло не так. Начните заново.")
        return

    create_application(vid, user.id, cover)
    v = get_vacancy_by_id(vid)

    await message.answer(
        f"✅ <b>Отклик отправлен!</b>\n\n"
        f"💼 {v['title']}\n"
        f"📍 {v['address']}, {v['city']}\n\n"
        f"Работодатель свяжется с вами.",
        reply_markup=main_menu(role_of(user.id)),
        parse_mode="HTML"
    )

    if GROUP_CHAT_ID:
        try:
            await message.bot.send_message(
                GROUP_CHAT_ID,
                f"🔔 <b>Новый отклик</b>\n\n"
                f"💼 {v['title']}\n"
                f"📍 {v['address']}, {v['city']}\n"
                f"👤 {user.first_name} (@{user.username or '—'})\n"
                f"💬 {cover or '—'}",
                parse_mode="HTML"
            )
        except Exception as e:
            logger.warning(f"Группа: {e}")



@router.callback_query(F.data == "back_pvz")
async def cb_back_pvz(callback: CallbackQuery):
    """Назад к списку ПВЗ (соискатель)."""
    await callback.message.edit_text("📍 Выберите город:", reply_markup=cities_kb("jcity"))
    await callback.answer()


@router.callback_query(F.data == "back_vacs")
async def cb_back_vacs(callback: CallbackQuery):
    """Назад к списку вакансий (соискатель)."""
    await callback.message.edit_text("📍 Выберите город:", reply_markup=cities_kb("jcity"))
    await callback.answer()



# ==================== СОИСКАТЕЛЬ: АНКЕТА ====================


@router.message(Seeker.name)
async def seeker_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 60:
        await message.answer("❌ Имя от 2 до 60 символов. Попробуйте ещё:")
        return
    await state.update_data(name=name)
    await state.set_state(Seeker.phone)
    await message.answer("Шаг 2 из 6. 📱 Введите номер телефона:")


@router.message(Seeker.phone)
async def seeker_phone(message: Message, state: FSMContext):
    phone = (message.text or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 10:
        await message.answer("❌ Номер слишком короткий. Введите телефон ещё раз:")
        return
    await state.update_data(phone=phone)
    await state.set_state(Seeker.birth_date)
    await message.answer("Шаг 3 из 6. 🎂 Дата рождения (например: 15.03.1995):")


@router.message(Seeker.birth_date)
async def seeker_birth(message: Message, state: FSMContext):
    txt = (message.text or "").strip()
    if len(txt) < 6:
        await message.answer("❌ Введите дату, например 15.03.1995:")
        return
    await state.update_data(birth_date=txt)
    await state.set_state(Seeker.official)
    await message.answer(
        "Шаг 4 из 6. 💼 Нужно официальное трудоустройство?",
        reply_markup=official_kb()
    )


@router.callback_query(Seeker.official, F.data.startswith("off_"))
async def seeker_official(callback: CallbackQuery, state: FSMContext):
    val = callback.data[len("off_"):]
    await state.update_data(official=val)
    await state.set_state(Seeker.term)
    await callback.message.edit_text(
        "Шаг 5 из 6. 📅 На какой срок ищете работу?",
        reply_markup=term_kb()
    )
    await callback.answer()


@router.callback_query(Seeker.term, F.data.startswith("term_"))
async def seeker_term(callback: CallbackQuery, state: FSMContext):
    val = callback.data[len("term_"):]
    await state.update_data(term=val)
    await state.set_state(Seeker.city)
    await callback.message.edit_text(
        "Шаг 6 из 6. 🏙 Введите город, где ищете работу:"
    )
    await callback.answer()


@router.message(Seeker.city)
async def seeker_city(message: Message, state: FSMContext):
    city = (message.text or "").strip()
    if len(city) < 2:
        await message.answer("❌ Введите город:")
        return
    await state.update_data(city=city)
    await state.set_state(Seeker.comment)
    await message.answer(
        "💬 Добавьте комментарий (опыт, пожелания) или нажмите «Пропустить»:",
        reply_markup=skip_kb()
    )


@router.callback_query(Seeker.comment, F.data == "skip")
async def seeker_comment_skip(callback: CallbackQuery, state: FSMContext):
    await finish_seeker(callback.message, state, callback.from_user, None)
    await callback.answer()


@router.message(Seeker.comment)
async def seeker_comment(message: Message, state: FSMContext):
    await finish_seeker(message, state, message.from_user, message.text)


async def finish_seeker(message: Message, state: FSMContext, user, comment):
    data = await state.get_data()
    await state.clear()

    try:
        sid = create_job_seeker(
            user_id=user.id,
            name=data['name'],
            phone=data['phone'],
            birth_date=data.get('birth_date'),
            official=data.get('official'),
            term=data.get('term'),
            city=data.get('city'),
            comment=comment,
        )
    except Exception as e:
        logger.exception("Ошибка сохранения анкеты")
        await message.answer(
            f"❌ Не удалось сохранить анкету.\n\n"
            f"Причина: <code>{type(e).__name__}: {e}</code>",
            parse_mode="HTML"
        )
        return

    off = {"yes": "✅ Да", "no": "❌ Нет", "any": "🤷 Не важно"}.get(data.get('official'), "—")
    term = {"day": "1 день", "two": "2 дня", "long": "Постоянно"}.get(data.get('term'), "—")

    await message.answer(
        f"✅ <b>Анкета отправлена!</b>\n\n"
        f"👤 {data['name']}\n"
        f"📱 {data['phone']}\n"
        f"🎂 {data.get('birth_date') or '—'}\n"
        f"💼 Официально: {off}\n"
        f"📅 Срок: {term}\n"
        f"🏙 Город: {data.get('city') or '—'}\n"
        f"💬 {comment or '—'}\n\n"
        f"Номер анкеты: {sid}",
        reply_markup=main_menu(role_of(user.id)),
        parse_mode="HTML"
    )

    if GROUP_CHAT_ID:
        try:
            await message.bot.send_message(
                GROUP_CHAT_ID,
                f"📝 <b>Новая анкета соискателя</b>\n\n"
                f"👤 {data['name']}\n"
                f"📱 {data['phone']}\n"
                f"🎂 {data.get('birth_date') or '—'}\n"
                f"💼 Официально: {off}\n"
                f"📅 Срок: {term}\n"
                f"🏙 Город: {data.get('city') or '—'}\n"
                f"💬 {comment or '—'}\n"
                f"🆔 @{user.username or '—'}",
                parse_mode="HTML"
            )
        except Exception as e:
            logger.warning(f"Группа (анкета): {e}")



@router.callback_query(F.data.startswith("sk_"))
async def cb_seeker_status(callback: CallbackQuery):
    parts = callback.data.split("_", 2)
    status, sid = parts[1], int(parts[2])
    update_seeker_status(sid, status)
    labels = {'accepted': '✅ Принята', 'rejected': '❌ Отклонена', 'reviewed': '👁 Рассмотрена'}
    await callback.message.edit_text(f"Анкета: {labels.get(status, status)}")
    await callback.answer("Готово")



# ==================== СОИСКАТЕЛЬ: АНКЕТА «ИЩУ РАБОТУ В ПВЗ» ====================


@router.message(PvzSeeker.name)
async def pvzsk_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 60:
        await message.answer("❌ Имя от 2 до 60 символов. Попробуйте ещё:")
        return
    await state.update_data(name=name)
    await state.set_state(PvzSeeker.phone)
    await message.answer("Шаг 2 из 10. 📱 Введите номер телефона:")


@router.message(PvzSeeker.phone)
async def pvzsk_phone(message: Message, state: FSMContext):
    phone = (message.text or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 10:
        await message.answer("❌ Номер слишком короткий. Введите телефон ещё раз:")
        return
    await state.update_data(phone=phone)
    await state.set_state(PvzSeeker.birth_date)
    await message.answer("Шаг 3 из 10. 🎂 Дата рождения (например: 15.03.1995):")


@router.message(PvzSeeker.birth_date)
async def pvzsk_birth(message: Message, state: FSMContext):
    txt = (message.text or "").strip()
    if len(txt) < 6:
        await message.answer("❌ Введите дату, например 15.03.1995:")
        return
    await state.update_data(birth_date=txt)
    await state.set_state(PvzSeeker.city)
    await message.answer("Шаг 4 из 10. 🏙 В каком городе ищете работу в ПВЗ?")


@router.message(PvzSeeker.city)
async def pvzsk_city(message: Message, state: FSMContext):
    city = (message.text or "").strip()
    if len(city) < 2:
        await message.answer("❌ Введите город:")
        return
    await state.update_data(city=city)
    await state.set_state(PvzSeeker.experience)
    await message.answer(
        "Шаг 5 из 10. 💼 Есть опыт работы в ПВЗ / на складе / в торговле?",
        reply_markup=experience_kb()
    )


@router.callback_query(PvzSeeker.experience, F.data.startswith("exp_"))
async def pvzsk_experience(callback: CallbackQuery, state: FSMContext):
    await state.update_data(experience=callback.data[len("exp_"):])
    await state.set_state(PvzSeeker.citizenship)
    await callback.message.edit_text(
        "Шаг 6 из 10. 🪪 Гражданство РФ?",
        reply_markup=citizenship_kb()
    )
    await callback.answer()


@router.callback_query(PvzSeeker.citizenship, F.data.startswith("cit_"))
async def pvzsk_citizenship(callback: CallbackQuery, state: FSMContext):
    await state.update_data(citizenship=callback.data[len("cit_"):])
    await state.set_state(PvzSeeker.shifts)
    await callback.message.edit_text(
        "Шаг 7 из 10. 🕐 Какие смены готовы работать?",
        reply_markup=shifts_kb()
    )
    await callback.answer()


@router.callback_query(PvzSeeker.shifts, F.data.startswith("sh_"))
async def pvzsk_shifts(callback: CallbackQuery, state: FSMContext):
    await state.update_data(shifts=callback.data[len("sh_"):])
    await state.set_state(PvzSeeker.salary)
    await callback.message.edit_text(
        "Шаг 8 из 10. 💰 Желаемая зарплата в месяц (₽). Или «Пропустить»:",
        reply_markup=skip_kb()
    )
    await callback.answer()


@router.callback_query(PvzSeeker.salary, F.data == "skip")
async def pvzsk_salary_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(salary_want=None)
    await state.set_state(PvzSeeker.official)
    await callback.message.edit_text(
        "Шаг 9 из 10. 💼 Нужно официальное трудоустройство?",
        reply_markup=official_kb()
    )
    await callback.answer()


@router.message(PvzSeeker.salary)
async def pvzsk_salary(message: Message, state: FSMContext):
    txt = (message.text or "").replace(" ", "").replace("₽", "")
    if not txt.isdigit():
        await message.answer("❌ Введите число или нажмите «Пропустить».")
        return
    await state.update_data(salary_want=int(txt))
    await state.set_state(PvzSeeker.official)
    await message.answer(
        "Шаг 9 из 10. 💼 Нужно официальное трудоустройство?",
        reply_markup=official_kb()
    )


@router.callback_query(PvzSeeker.official, F.data.startswith("off_"))
async def pvzsk_official(callback: CallbackQuery, state: FSMContext):
    await state.update_data(official=callback.data[len("off_"):])
    await state.set_state(PvzSeeker.term)
    await callback.message.edit_text(
        "Шаг 10 из 10. 📅 На какой срок ищете работу?",
        reply_markup=term_kb()
    )
    await callback.answer()


@router.callback_query(PvzSeeker.term, F.data.startswith("term_"))
async def pvzsk_term(callback: CallbackQuery, state: FSMContext):
    await state.update_data(term=callback.data[len("term_"):])
    await state.set_state(PvzSeeker.comment)
    await callback.message.edit_text(
        "💬 Добавьте комментарий (о себе, пожелания) или нажмите «Пропустить»:",
        reply_markup=skip_kb()
    )
    await callback.answer()


@router.callback_query(PvzSeeker.comment, F.data == "skip")
async def pvzsk_comment_skip(callback: CallbackQuery, state: FSMContext):
    await finish_pvz_seeker(callback.message, state, callback.from_user, None)
    await callback.answer()


@router.message(PvzSeeker.comment)
async def pvzsk_comment(message: Message, state: FSMContext):
    await finish_pvz_seeker(message, state, message.from_user, message.text)


async def finish_pvz_seeker(message: Message, state: FSMContext, user, comment):
    data = await state.get_data()
    await state.clear()

    try:
        sid = create_pvz_seeker(
            user_id=user.id,
            name=data['name'],
            phone=data['phone'],
            birth_date=data.get('birth_date'),
            city=data.get('city'),
            experience=data.get('experience'),
            citizenship=data.get('citizenship'),
            shifts=data.get('shifts'),
            salary_want=data.get('salary_want'),
            official=data.get('official'),
            term=data.get('term'),
            comment=comment,
        )
    except Exception as e:
        logger.exception("Ошибка сохранения анкеты ПВЗ")
        await message.answer(
            f"❌ Не удалось сохранить анкету.\n\n"
            f"Причина: <code>{type(e).__name__}: {e}</code>",
            parse_mode="HTML"
        )
        return

    exp = {"yes": "✅ Есть", "no": "❌ Нет"}.get(data.get('experience'), "—")
    cit = {"rf": "🇷🇺 РФ", "other": "🌍 Другое"}.get(data.get('citizenship'), "—")
    sh = {"day": "☀️ Дневные", "night": "🌙 Ночные", "any": "🔄 Любые"}.get(data.get('shifts'), "—")
    off = {"yes": "✅ Да", "no": "❌ Нет", "any": "🤷 Не важно"}.get(data.get('official'), "—")
    term = {"day": "1 день", "two": "2 дня", "long": "Постоянно"}.get(data.get('term'), "—")
    sal = f"{data['salary_want']} ₽" if data.get('salary_want') else "—"

    card = (
        f"👤 {data['name']}\n"
        f"📱 {data['phone']}\n"
        f"🎂 {data.get('birth_date') or '—'}\n"
        f"🏙 {data.get('city') or '—'}\n"
        f"💼 Опыт: {exp}\n"
        f"🪪 Гражданство: {cit}\n"
        f"🕐 Смены: {sh}\n"
        f"💰 Зарплата: {sal}\n"
        f"📋 Официально: {off}\n"
        f"📅 Срок: {term}\n"
        f"💬 {comment or '—'}"
    )

    await message.answer(
        f"✅ <b>Анкета «Ищу работу в ПВЗ» отправлена!</b>\n\n{card}\n\n"
        f"Номер анкеты: {sid}",
        reply_markup=main_menu(role_of(user.id)),
        parse_mode="HTML"
    )

    if GROUP_CHAT_ID:
        try:
            await message.bot.send_message(
                GROUP_CHAT_ID,
                f"🏪 <b>Новая анкета: ищу работу в ПВЗ</b>\n\n{card}\n"
                f"🆔 @{user.username or '—'}",
                parse_mode="HTML"
            )
        except Exception as e:
            logger.warning(f"Группа (анкета ПВЗ): {e}")



@router.callback_query(F.data.startswith("psk_"))
async def cb_pvz_seeker_status(callback: CallbackQuery):
    parts = callback.data.split("_", 2)
    status, sid = parts[1], int(parts[2])
    update_pvz_seeker_status(sid, status)
    labels = {'accepted': '✅ Принята', 'rejected': '❌ Отклонена', 'reviewed': '👁 Рассмотрена'}
    await callback.message.edit_text(f"Анкета ПВЗ: {labels.get(status, status)}")
    await callback.answer("Готово")


# ==================== ЗАПУСК ====================

async def on_startup(bot: Bot):
    init_db()
    from data_loader import load_pvz_from_json
    n = load_pvz_from_json()
    logger.info(f"БД готова. ПВЗ загружено: {n}, всего в базе: {count_pvz()}")
    me = await bot.get_me()
    logger.info(f"Бот @{me.username} запущен. Админы: {ADMIN_IDS}")


async def main():
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        logger.error("❌ BOT_TOKEN не задан в .env")
        return

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    dp.startup.register(on_startup)

    logger.info("Запуск polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
