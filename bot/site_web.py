"""Сайт: регистрация и вход, покупка, кабинет и веб-админка. Работает внутри процесса бота."""
import os
import secrets
import time
from pathlib import Path

from aiohttp import web

import cabinet
import promo
import webadmin

BUILD = Path(__file__).resolve().parent.parent / "web" / "app" / "build"
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:8080").rstrip("/")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
SECURE = PUBLIC_URL.startswith("https://")
TERMS = {"1 месяц": "1m", "3 месяца": "3m", "6 месяцев": "6m", "1 год": "1y"}
core = bot = None
attempts = {}


def limit(r, scope=""):
    ip = scope + str(r.headers.get("X-Real-IP", r.remote))
    recent = [t for t in attempts.get(ip, []) if t > time.time() - 600]
    if len(recent) >= 15:
        raise web.HTTPTooManyRequests(text="Слишком много попыток. Подождите 10 минут.")
    attempts[ip] = recent + [time.time()]


def cookie(resp, name, value, same="Lax"):
    resp.set_cookie(name, value, max_age=30 * 86400, httponly=True, secure=SECURE, samesite=same)


def account(r):
    return core.one("SELECT u.* FROM web_users u JOIN web_sessions s ON s.user_id=u.id "
                    "WHERE s.token=? AND s.created_at>?", r.cookies.get("sid", ""), time.time() - 30 * 86400)


async def auth(r):
    """mode: register — новый аккаунт, login — вход."""
    limit(r)
    try:
        data = await r.json()
        mode, email, password = data["mode"], str(data["email"]), str(data["password"])
        if mode not in ("login", "register"):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return web.json_response({"error": "Обновите страницу и попробуйте ещё раз"}, status=400)
    accounts = core.accounts
    try:
        user = (accounts.register if mode == "register" else accounts.check)(email, password)
    except accounts.AccountError as error:
        status = {accounts.EXISTS: 409, accounts.NOT_FOUND: 404, accounts.WRONG: 403}.get(str(error), 400)
        return web.json_response({"error": str(error)}, status=status)
    token = secrets.token_urlsafe(32)
    core.run("INSERT INTO web_sessions VALUES(?,?,?)", token, user["id"], time.time())
    resp = web.json_response({"ok": True})
    cookie(resp, "sid", token)
    return resp


async def session(r):
    """Для React: вошёл ли посетитель (cookie sid недоступна из JavaScript)."""
    return web.json_response({"auth": account(r) is not None}, headers={"Cache-Control": "no-store"})


async def buy(r):
    user = account(r)
    if not user:
        return web.json_response({"error": "Войдите в аккаунт"}, status=401)
    data = await r.json()
    code = TERMS.get(data.get("term"))
    cid = user["cid"]
    if not code or core.admin.is_blocked(cid):
        return web.json_response({"error": "Покупка недоступна"}, status=400)
    price = core.TARIFFS[code][2]
    promo_code = promo.normalize(data.get("promo"))
    if promo_code:
        limit(r, "promo:")   # чтобы коды нельзя было перебирать
        percent = promo.percent_of(core.db, promo_code)
        if not percent:
            return web.json_response({"error": "Промокод не действует"}, status=400)
        price = promo.discounted(price, percent)
    order = await core.get_order(bot, cid, code, price, PUBLIC_URL + "/cabinet")
    if not order:
        return web.json_response({"error": "Не удалось создать платёж, попробуйте позже"}, status=502)
    return web.json_response({"url": order["pay_url"]})


async def check_promo(r):
    """Скидка по промокоду и цены всех тарифов с ней — для страницы покупки."""
    if not account(r):
        return web.json_response({"error": "Войдите в аккаунт"}, status=401)
    try:
        code = promo.normalize((await r.json())["code"])
    except (ValueError, KeyError, TypeError):
        return web.json_response({"error": "Введите промокод"}, status=400)
    limit(r, "promo:")
    percent = promo.percent_of(core.db, code)
    if not percent:
        return web.json_response({"error": "Такого промокода нет"}, status=404)
    prices = {term: promo.discounted(core.TARIFFS[t][2], percent) for term, t in TERMS.items()}
    return web.json_response({"code": code, "percent": percent, "prices": prices})


async def static(r):
    path = (BUILD / r.match_info["path"]).resolve()
    if path.is_relative_to(BUILD) and path.is_file():
        return web.FileResponse(path)
    return web.FileResponse(BUILD / "index.html")


def make_app(core_module, bot_instance):
    global core, bot
    core, bot = core_module, bot_instance
    me = __import__(__name__)
    cabinet.setup(core, me)
    webadmin.setup(core, me)
    app = web.Application(client_max_size=64 * 1024)
    app.add_routes([web.post("/api/auth", auth), web.post("/api/buy", buy),
                    web.post("/api/promo", check_promo),
                    web.get("/api/session", session),
                    web.get("/api/cabinet", cabinet.data), web.post("/api/cabinet/{action}", cabinet.action),
                    web.get("/admin", webadmin.page), web.post("/admin/{action}", webadmin.action),
                    web.get("/{path:.*}", static)])
    return app


async def start(core_module, bot_instance):
    runner = web.AppRunner(make_app(core_module, bot_instance))
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", int(os.environ.get("WEB_PORT", "8080"))).start()
