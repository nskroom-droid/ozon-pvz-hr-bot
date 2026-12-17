import hmac, hashlib, json, time
from urllib.parse import parse_qsl
from aiohttp import web
from config import BOT_TOKEN, INIT_DATA_TTL, HR_SECRET

def verify_init_data(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        pairs = dict(parse_qsl(init_data, strict_parsing=True))
    except ValueError:
        return None
    received = pairs.pop("hash", "")
    if not received:
        return None
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received):
        return None
    try:
        if time.time() - int(pairs.get("auth_date", 0)) > INIT_DATA_TTL:
            return None
        user = json.loads(pairs["user"])
    except (KeyError, ValueError):
        return None
    return user

def auth_middleware():
    @web.middleware
    async def mw(request, handler):
        path = request.path
        if path.startswith("/api/hr/"):
            secret = request.headers.get("X-HR-Secret", "")
            if not HR_SECRET or not hmac.compare_digest(secret, HR_SECRET):
                return web.json_response({"error": "unauthorized"}, status=401)
        elif path.startswith("/api/"):
            user = verify_init_data(request.headers.get("X-Init-Data", ""))
            if not user:
                return web.json_response({"error": "unauthorized"}, status=401)
            request["tg_user"] = user
        return await handler(request)
    return mw
