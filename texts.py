"""Формирование текстов сообщений."""

EXPERIENCE = {"yes": "✅ Есть", "no": "❌ Нет"}
CITIZENSHIP = {"rf": "🇷🇺 РФ", "other": "🌍 Другое"}
SHIFTS = {"9-21": "🕘 с 9:00 до 21:00", "10-22": "🕙 с 10:00 до 22:00", "any": "🔄 Любые"}
OFFICIAL = {"yes": "✅ Да", "no": "❌ Нет", "any": "🤷 Не важно"}
TERM = {"day": "1 день", "two": "2 дня", "long": "Постоянно", "urgent": "🚨 Выйду срочно на подмену"}
STATUS = {
    "new": "🆕 Новый",
    "reviewed": "👁 Рассмотрен",
    "accepted": "✅ Принят",
    "rejected": "❌ Отклонён",
}


def salary_range(salary_from, salary_to) -> str:
    if salary_from and salary_to:
        return f"{salary_from}–{salary_to} ₽"
    if salary_from:
        return f"от {salary_from} ₽"
    if salary_to:
        return f"до {salary_to} ₽"
    return "не указана"


def created_at(value: str) -> str:
    """Дата создания из SQLite (UTC) → ДД.ММ.ГГГГ ЧЧ:ММ."""
    if not value:
        return "—"
    try:
        date_part, time_part = value.split(" ")[0], value.split(" ")[1][:5]
        y, m, d = date_part.split("-")
        return f"{d}.{m}.{y} {time_part}"
    except Exception:
        return value[:16]


def vacancy_list_item(v: dict, index: int) -> str:
    """Строка списка вакансий города."""
    loc = v.get("microdistrict") or v.get("address") or "—"
    lines = [
        f"💼 <b>{v['title']}</b>",
        "",
        f"📍 {loc}, {v.get('city') or 'Екатеринбург'}",
        f"💰 {salary_range(v.get('salary_from'), v.get('salary_to'))}",
        f"🕐 {v.get('schedule') or '—'}",
        f"🗓 Опубликована: {created_at(v.get('created_at'))}",
    ]
    if v.get("contact_name") or v.get("contact_phone"):
        lines.append(f"👤 {v.get('contact_name') or '—'} · {v.get('contact_phone') or '—'}")
    return "\n".join(lines)


def vacancy_card(v: dict) -> str:
    """Карточка вакансии для соискателя."""
    lines = [
        f"💼 <b>{v['title']}</b>",
        "",
        f"📍 {v.get('microdistrict') or v.get('address') or '—'}, {v.get('city') or 'Екатеринбург'}",
        f"💰 {salary_range(v.get('salary_from'), v.get('salary_to'))}",
        f"🕐 {v.get('schedule') or '—'}",
        f"🗓 Опубликована: {created_at(v.get('created_at'))}",
    ]
    if v.get("contact_name") or v.get("contact_phone"):
        lines.append(f"👤 {v.get('contact_name') or '—'} · {v.get('contact_phone') or '—'}")
    if v.get("description"):
        lines += ["", v["description"]]
    return "\n".join(lines)


def vacancy_created(v: dict, pvz: dict, vid: int) -> str:
    return (
        f"✅ <b>Вакансия создана!</b>\n\n"
        f"💼 {v['title']}\n"
        f"📍 {pvz['address']}, {pvz['city']}\n"
        f"💰 {salary_range(v.get('salary_from'), v.get('salary_to'))}\n"
        f"🕐 {v.get('schedule') or 'не указан'}\n"
        f"👤 {v.get('contact_name') or '—'} · {v.get('contact_phone') or '—'}\n\n"
        f"ID: {vid}"
    )


_DISTRICTS_CACHE = None


def district_of(microdistrict: str | None) -> str:
    """Район Екатеринбурга по названию микрорайона."""
    global _DISTRICTS_CACHE
    if not microdistrict:
        return "—"
    if _DISTRICTS_CACHE is None:
        import json, os
        path = os.path.join(os.path.dirname(__file__), "data", "microdistricts.json")
        with open(path, encoding="utf-8") as f:
            _DISTRICTS_CACHE = json.load(f)["districts"]
    for d in _DISTRICTS_CACHE:
        if microdistrict in d["microdistricts"]:
            return d["name"]
    return "—"


def pvz_seeker_card(s: dict) -> str:
    """Карточка анкеты «Ищу работу в ПВЗ»."""
    salary = f"{s['salary_want']} ₽" if s.get("salary_want") else "—"
    return (
        f"👤 {s['name']}\n"
        f"📱 {s['phone']}\n"
        f"🎂 {s.get('birth_date') or '—'}\n"
        f"🏙 {s.get('city') or 'Екатеринбург'}"
        f"{', ' + s['microdistrict'] if s.get('microdistrict') else ''}\n"
        f"🏘 Район: {district_of(s.get('microdistrict'))}\n"
        f"💼 Опыт: {EXPERIENCE.get(s.get('experience'), '—')}\n"
        f"🪪 Гражданство: {CITIZENSHIP.get(s.get('citizenship'), '—')}\n"
        f"🕐 Смены: {SHIFTS.get(s.get('shifts'), '—')}\n"
        f"💰 Зарплата: {salary}\n"
        f"📋 Официально: {OFFICIAL.get(s.get('official'), '—')}\n"
        f"📅 Срок: {TERM.get(s.get('term'), '—')}\n"
        f"💬 {s.get('comment') or '—'}"
    )


def seeker_list_item(s: dict, index: int) -> str:
    """Строка списка анкет города для работодателя."""
    salary = f"{s['salary_want']} ₽" if s.get("salary_want") else "—"
    return (
        f"{index}. <b>{s['name']}</b> · {STATUS.get(s.get('status'), '🆕')}\n"
        f"   📱 {s['phone']}\n"
        f"   🏙 {s.get('city') or 'Екатеринбург'}"
        f"{', ' + s['microdistrict'] if s.get('microdistrict') else ''}\n"
        f"   🎂 {s.get('birth_date') or '—'} · 🪪 {CITIZENSHIP.get(s.get('citizenship'), '—')}\n"
        f"   💼 Опыт: {EXPERIENCE.get(s.get('experience'), '—')} · "
        f"🕐 {SHIFTS.get(s.get('shifts'), '—')}\n"
        f"   💰 {salary} · 📋 {OFFICIAL.get(s.get('official'), '—')} · "
        f"📅 {TERM.get(s.get('term'), '—')}\n"
        f"   🗓 {created_at(s.get('created_at'))}"
    )


def my_application_card(a: dict) -> str:
    """Карточка отклика для соискателя: вакансия + работодатель + статус."""
    if a.get("salary_from") and a.get("salary_to"):
        salary = f"{a['salary_from']}–{a['salary_to']} ₽"
    elif a.get("salary_from"):
        salary = f"от {a['salary_from']} ₽"
    elif a.get("salary_to"):
        salary = f"до {a['salary_to']} ₽"
    else:
        salary = "не указана"

    lines = [
        f"{STATUS.get(a['status'], '🆕')} <b>{a['title']}</b>",
        f"📍 {a['address']}, {a['city']}",
        f"💰 {salary}",
        f"⏰ График: {a.get('schedule') or '—'}",
        f"📝 {a.get('description') or '—'}",
        "",
        f"👤 Работодатель: {a.get('contact_name') or '—'}",
        f"📱 {a.get('contact_phone') or '—'}",
        "",
        f"✍️ Ваше письмо: {a.get('cover_letter') or '—'}",
        f"🗓 Отклик: {created_at(a.get('created_at'))}",
    ]
    if not a.get("is_active"):
        lines.insert(0, "🚫 <i>Вакансия закрыта</i>")
    return "\n".join(lines)


def application_card(a: dict) -> str:
    """Полная карточка отклика: анкета соискателя + сопроводительное письмо."""
    tg_name = a.get("first_name") or a.get("username") or "Аноним"
    username = f" (@{a['username']})" if a.get("username") else ""
    name = a.get("s_name") or tg_name
    salary = f"{a['s_salary']} ₽" if a.get("s_salary") else "—"

    lines = [
        f"{STATUS.get(a['status'], '🆕')} <b>{name}</b>",
        f"✈️ Telegram: {tg_name}{username}",
        f"📱 {a.get('s_phone') or '—'}",
        f"🎂 {a.get('s_birth') or '—'}",
        f"🏙 {a.get('s_city') or '—'}",
        f"💼 Опыт: {EXPERIENCE.get(a.get('s_exp'), '—')}",
        f"🪪 Гражданство: {CITIZENSHIP.get(a.get('s_cit'), '—')}",
        f"🕐 Смены: {SHIFTS.get(a.get('s_shifts'), '—')}",
        f"💰 Зарплата: {salary}",
        f"📋 Официально: {OFFICIAL.get(a.get('s_official'), '—')}",
        f"📅 Срок: {TERM.get(a.get('s_term'), '—')}",
        f"💬 О себе: {a.get('s_comment') or '—'}",
        "",
        f"✍️ <b>Сопроводительное:</b> {a.get('cover_letter') or '—'}",
        f"🗓 {created_at(a.get('created_at'))}",
    ]
    if not a.get("s_name"):
        lines.insert(1, "⚠️ Анкета не заполнена")
    return "\n".join(lines)
