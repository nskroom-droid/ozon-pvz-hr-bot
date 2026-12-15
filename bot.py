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
)
from keyboards import (
    main_menu, role_kb, cities_kb, pvz_kb, vacancies_kb, vacancy_card_kb,
    admin_vacancy_kb, app_status_kb, schedule_kb, skip_kb,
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


# ==================== АДМИН: СОЗДАНИЕ ВАКАНСИИ ====================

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
    await finish_vacancy(callback.message, state, None)
    await callback.answer()


@router.message(Vac.description)
async def vac_description(message: Message, state: FSMContext):
    await finish_vacancy(message, state, message.text)


async def finish_vacancy(message: Message, state: FSMContext, description):
    data = await state.get_data()
    await state.clear()

    vid = create_vacancy(
        pvz_id=data['pvz_id'],
        title=data['title'],
        salary_from=data.get('salary_from'),
        salary_to=data.get('salary_to'),
        schedule=data.get('schedule'),
        description=description,
    )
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
        f"🕐 {data.get('schedule') or 'не указан'}\n\n"
        f"ID: {vid}",
        reply_markup=main_menu('admin'),
        parse_mode="HTML"
    )


# ==================== АДМИН: МОИ ВАКАНСИИ ====================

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
        f"📄 Всего откликов: {count_applications()}",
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

@router.message(F.text == "🔍 Найти работу")
async def btn_find_job(message: Message, state: FSMContext):
    await state.clear()
    if not get_all_cities():
        await message.answer("😔 Пока нет доступных вакансий.")
        return
    await message.answer("📍 Выберите город:", reply_markup=cities_kb("jcity"))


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
        f"🕐 {v['schedule'] or '—'}\n\n"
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
