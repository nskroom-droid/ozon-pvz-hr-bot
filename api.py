import json
from aiohttp import web
import db as D
from config import HR_CHAT_ID

LIMIT_APPLY = 1
LIMIT_VAC = 3

def jr(data, status=200):
    return web.json_response(data, status=status, dumps=lambda o: json.dumps(o, ensure_ascii=False))

async def ensure_user(conn, user):
    await conn.execute(
        "INSERT OR IGNORE INTO users (tg_id, username) VALUES (?, ?)",
        (user["id"], user.get("username")))
    await conn.commit()

async def me(request):
    user = request["tg_user"]
    async with D.connect() as conn:
        await ensure_user(conn, user)
        cur = await conn.execute("SELECT * FROM anketa WHERE tg_id=?", (user["id"],))
        ank = await cur.fetchone()
        cur = await conn.execute("SELECT role FROM users WHERE tg_id=?", (user["id"],))
        role = (await cur.fetchone())["role"]
        cur = await conn.execute("SELECT COUNT(*) c FROM applications WHERE tg_id=?", (user["id"],))
        applied = (await cur.fetchone())["c"]
        cur = await conn.execute(
            "SELECT COUNT(*) c FROM applications WHERE tg_id=? AND status='invite'", (user["id"],))
        invites = (await cur.fetchone())["c"]
    return jr({
        "tg_id": user["id"],
        "first_name": user.get("first_name", ""),
        "role": role,
        "anketa": dict(ank) if ank else None,
        "counters": {"applied": applied, "invites": invites},
    })

async def save_anketa(request):
    user = request["tg_user"]
    b = await request.json()
    name = (b.get("name") or "").strip()
    phone = (b.get("phone") or "").strip()
    if not name or not phone:
        return jr({"error": "name and phone required"}, 400)
    async with D.connect() as conn:
        await ensure_user(conn, user)
        await conn.execute(
            """INSERT INTO anketa (tg_id, name, phone, city, age, exp, about, updated_at)
               VALUES (?,?,?,?,?,?,?, CURRENT_TIMESTAMP)
               ON CONFLICT(tg_id) DO UPDATE SET
                 name=excluded.name, phone=excluded.phone, city=excluded.city,
                 age=excluded.age, exp=excluded.exp, about=excluded.about,
                 updated_at=CURRENT_TIMESTAMP""",
            (user["id"], name, phone, b.get("city"), b.get("age"), b.get("exp"), b.get("about")))
        await conn.commit()
    return jr({"ok": True})

async def vacancies(request):
    async with D.connect() as conn:
        cur = await conn.execute(
            "SELECT id,title,city,pay,type,tags,descr,owner_id FROM vacancies WHERE active=1 ORDER BY created_at DESC")
        rows = [dict(r) for r in await cur.fetchall()]
    for r in rows:
        r["tags"] = json.loads(r["tags"] or "[]")
        r["mine"] = bool(r["owner_id"])
    return jr({"items": rows})

async def apply(request):
    user = request["tg_user"]
    b = await request.json()
    vid = b.get("vacancy_id")
    if not vid:
        return jr({"error": "vacancy_id required"}, 400)
    async with D.connect() as conn:
        await ensure_user(conn, user)
        cur = await conn.execute("SELECT 1 FROM anketa WHERE tg_id=?", (user["id"],))
        if not await cur.fetchone():
            return jr({"error": "anketa_required"}, 409)
        cur = await conn.execute("SELECT COUNT(*) c FROM applications WHERE tg_id=?", (user["id"],))
        if (await cur.fetchone())["c"] >= LIMIT_APPLY:
            return jr({"error": "limit_apply"}, 409)
        cur = await conn.execute("SELECT 1 FROM vacancies WHERE id=? AND active=1", (vid,))
        if not await cur.fetchone():
            return jr({"error": "vacancy_not_found"}, 404)
        try:
            await conn.execute(
                "INSERT INTO applications (tg_id, vacancy_id) VALUES (?,?)", (user["id"], vid))
            await conn.commit()
        except Exception:
            return jr({"error": "already_applied"}, 409)
    request.app["notify"](user, vid)
    return jr({"ok": True})

async def applications(request):
    user = request["tg_user"]
    async with D.connect() as conn:
        cur = await conn.execute(
            """SELECT a.id, a.vacancy_id, a.status, a.created_at,
                      v.title, v.city, v.pay
               FROM applications a JOIN vacancies v ON v.id=a.vacancy_id
               WHERE a.tg_id=? ORDER BY a.created_at DESC""", (user["id"],))
        rows = [dict(r) for r in await cur.fetchall()]
    return jr({"items": rows})

async def cancel(request):
    user = request["tg_user"]
    aid = request.match_info["aid"]
    async with D.connect() as conn:
        cur = await conn.execute(
            "DELETE FROM applications WHERE id=? AND tg_id=?", (aid, user["id"]))
        await conn.commit()
        if cur.rowcount == 0:
            return jr({"error": "not_found"}, 404)
    return jr({"ok": True})

async def set_status(request):
    """HR меняет статус отклика: sent|review|invite|decision|rejected"""
    b = await request.json()
    aid, st = b.get("id"), b.get("status")
    if st not in ("sent", "review", "invite", "decision", "rejected"):
        return jr({"error": "bad_status"}, 400)
    async with D.connect() as conn:
        await conn.execute("UPDATE applications SET status=? WHERE id=?", (st, aid))
        await conn.commit()
    return jr({"ok": True})


# ---------- ВАКАНСИИ РАБОТОДАТЕЛЯ ----------

async def my_vacancies(request):
    user = request["tg_user"]
    async with D.connect() as conn:
        cur = await conn.execute(
            """SELECT v.id, v.title, v.city, v.pay, v.type, v.tags, v.descr, v.active, v.created_at,
                      (SELECT COUNT(*) FROM applications a WHERE a.vacancy_id=v.id) AS responses
               FROM vacancies v WHERE v.owner_id=? ORDER BY v.created_at DESC""", (user["id"],))
        rows = [dict(r) for r in await cur.fetchall()]
    for r in rows:
        r["tags"] = json.loads(r["tags"] or "[]")
    return jr({"items": rows, "limit": LIMIT_VAC})

async def create_vacancy(request):
    user = request["tg_user"]
    b = await request.json()
    title = (b.get("title") or "").strip()
    city = (b.get("city") or "").strip()
    pay = (b.get("pay") or "").strip()
    if not title or not city:
        return jr({"error": "title and city required"}, 400)
    if not pay:
        return jr({"error": "pay required"}, 400)
    async with D.connect() as conn:
        await ensure_user(conn, user)
        cur = await conn.execute(
            "SELECT COUNT(*) c FROM vacancies WHERE owner_id=? AND active=1", (user["id"],))
        if (await cur.fetchone())["c"] >= LIMIT_VAC:
            return jr({"error": "limit_vacancies"}, 409)
        vid = "my-" + str(int(__import__("time").time() * 1000))
        await conn.execute(
            """INSERT INTO vacancies (id, owner_id, title, city, pay, type, tags, descr)
               VALUES (?,?,?,?,?,?,?,?)""",
            (vid, user["id"], title, city, pay, b.get("type") or "Полная занятость",
             json.dumps(b.get("tags") or [], ensure_ascii=False), b.get("descr") or ""))
        await conn.commit()
    return jr({"ok": True, "id": vid})

async def delete_vacancy(request):
    user = request["tg_user"]
    vid = request.match_info["vid"]
    async with D.connect() as conn:
        cur = await conn.execute(
            "DELETE FROM vacancies WHERE id=? AND owner_id=?", (vid, user["id"]))
        await conn.commit()
        if cur.rowcount == 0:
            return jr({"error": "not_found"}, 404)
    return jr({"ok": True})

async def vacancy_responses(request):
    """Отклики по вакансиям работодателя."""
    user = request["tg_user"]
    async with D.connect() as conn:
        cur = await conn.execute(
            """SELECT a.id, a.vacancy_id, a.status, a.created_at,
                      u.username, k.name, k.phone, k.city, k.age, k.exp, k.about
               FROM applications a
               JOIN vacancies v ON v.id=a.vacancy_id
               LEFT JOIN users u ON u.tg_id=a.tg_id
               LEFT JOIN anketa k ON k.tg_id=a.tg_id
               WHERE v.owner_id=? ORDER BY a.created_at DESC""", (user["id"],))
        rows = [dict(r) for r in await cur.fetchall()]
    return jr({"items": rows})

def setup_routes(app):
    app.router.add_get("/api/me", me)
    app.router.add_post("/api/anketa", save_anketa)
    app.router.add_get("/api/vacancies", vacancies)
    app.router.add_post("/api/apply", apply)
    app.router.add_get("/api/applications", applications)
    app.router.add_post("/api/applications/{aid}/cancel", cancel)
    app.router.add_post("/api/hr/status", set_status)
    app.router.add_get("/api/my-vacancies", my_vacancies)
    app.router.add_post("/api/my-vacancies", create_vacancy)
    app.router.add_delete("/api/my-vacancies/{vid}", delete_vacancy)
    app.router.add_get("/api/my-responses", vacancy_responses)
