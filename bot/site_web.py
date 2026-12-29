"""Сайт: регистрация, покупка, кабинет и веб-админка /admin. Работает внутри процесса бота."""
import asyncio, hashlib, hmac, html, os, re, secrets, time
from pathlib import Path
from aiohttp import web

BUILD = Path(__file__).resolve().parent.parent / "web" / "app" / "build"
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:8080").rstrip("/")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
SECURE = PUBLIC_URL.startswith("https://")
TERMS = {"1 месяц": "1m", "3 месяца": "3m", "6 месяцев": "6m", "1 год": "1y"}
core = bot = None
admin_sessions, attempts = {}, {}

def hashed(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)

async def send_key(cid, sub):
    """Письмо с ключом клиенту сайта. Ошибка не отменяет выдачу: ключ остаётся в кабинете."""
    api_key, sender = os.environ.get("RESEND_API_KEY"), os.environ.get("MAIL_FROM")
    user = core.one("SELECT email FROM web_users WHERE id=?", -cid)
    if not (api_key and sender and user):
        return
    text = (f"Оплата получена. Ваш ключ:\n\n{sub['subscriptionUrl']}\n\n"
            f"Действует до {core.admin.day(core.parse_iso(sub['expireAt']))}.\n"
            "Добавьте ссылку в приложение Happ или INCY.\n\n"
            f"Личный кабинет: {PUBLIC_URL}/cabinet")
    try:
        await core.request("POST", "https://api.resend.com/emails", {"Authorization": f"Bearer {api_key}"},
                           {"from": sender, "to": [user["email"]], "subject": "Ваш ключ VPN", "text": text})
    except core.APIError as e:
        core.log.error("письмо клиенту %s: %s", cid, e)
        await core.notify(bot, core.ADMIN_ID, f"⚠️ Клиенту сайта {cid} не отправлено письмо с ключом.")

def limit(r):
    ip = r.headers.get("X-Real-IP", r.remote)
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
    """Новая почта — регистрация, знакомая — вход."""
    limit(r)
    data = await r.json()
    email, password = str(data.get("email", "")).strip().lower(), str(data.get("password", ""))
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or not 8 <= len(password) <= 128:
        return web.json_response({"error": "Проверьте почту и пароль (от 8 символов)"}, status=400)
    user = core.one("SELECT * FROM web_users WHERE email=?", email)
    if not user:
        salt = secrets.token_bytes(16)
        uid = core.run("INSERT INTO web_users(email,salt,hash) VALUES(?,?,?)",
                       email, salt, hashed(password, salt)).lastrowid
    elif hmac.compare_digest(user["hash"], hashed(password, user["salt"])):
        uid = user["id"]
    else:
        return web.json_response({"error": "Неверный пароль"}, status=403)
    token = secrets.token_urlsafe(32)
    core.run("INSERT INTO web_sessions VALUES(?,?,?)", token, uid, time.time())
    resp = web.json_response({"ok": True})
    cookie(resp, "sid", token)
    return resp

async def buy(r):
    user = account(r)
    if not user:
        return web.json_response({"error": "Войдите в аккаунт"}, status=401)
    code = TERMS.get((await r.json()).get("term"))
    cid = -user["id"]   # клиенты сайта хранятся с отрицательным ID
    if not code or core.admin.is_blocked(cid):
        return web.json_response({"error": "Покупка недоступна"}, status=400)
    order = await core.get_order(bot, cid, code, core.discounted(core.TARIFFS[code][2]), PUBLIC_URL + "/cabinet")
    if not order:
        return web.json_response({"error": "Не удалось создать платёж, попробуйте позже"}, status=502)
    return web.json_response({"url": order["pay_url"]})

def page(title, body):
    return web.Response(content_type="text/html", text=f"""<!doctype html><html lang=ru><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>{title}</title><style>
:root{{color-scheme:light dark}}body{{font:16px system-ui;max-width:760px;margin:40px auto;padding:0 16px}}
input,select,button{{font:inherit;padding:8px;margin:4px 0}}code{{word-break:break-all}}
li{{margin:10px 0}}li form{{display:inline}}</style><h1>{title}</h1>{body}""")

async def cabinet(r):
    user = account(r)
    if not user:
        raise web.HTTPFound("/login")
    try:
        sub = await core.panel_user(-user["id"])
    except core.APIError:
        return page("Мой ключ", "<p>Панель не отвечает. Обновите страницу позже.</p>")
    if sub and core.parse_iso(sub["expireAt"]) > time.time() and sub["status"] == "ACTIVE":
        body = (f"<p>Действует до {core.admin.day(core.parse_iso(sub['expireAt']))}. Добавьте ссылку "
                f"в Happ или INCY:</p><p><code>{html.escape(sub['subscriptionUrl'])}</code></p>")
    else:
        body = "<p>Активной подписки нет. После оплаты ключ появится здесь, обновите страницу.</p>"
    return page("Мой ключ", body + f"<p><a href=/panel>Купить или продлить</a></p><p>{html.escape(user['email'])}</p>")

def is_admin(r):
    return admin_sessions.get(r.cookies.get("adm", ""), 0) > time.time()

async def admin_page(r):
    if not is_admin(r):
        return page("Вход в админку", "<form method=post action=/admin/login><input type=password "
                    "name=password placeholder=Пароль required> <button>Войти</button></form>")
    rows = ""
    for u in core.db.execute("SELECT * FROM web_users ORDER BY id DESC LIMIT 200").fetchall():
        blocked = core.admin.is_blocked(-u["id"])
        rows += (f"<li>ID {-u['id']}: {html.escape(u['email'])} <form method=post action=/admin/block>"
                 f"<input type=hidden name=id value={-u['id']}><button>"
                 f"{'Разблокировать' if blocked else 'Заблокировать'}</button></form></li>")
    options = "".join(f"<option value={c}>{t[0]}</option>" for c, t in core.TARIFFS.items())
    paid = core.one("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM orders WHERE status='done' AND amount>0")
    return page("Админка", f"<p>Оплат: {paid[0]}, на сумму {paid[1]} ₽</p><h2>Выдать ключ</h2>"
                "<form method=post action=/admin/issue><input name=id placeholder='ID клиента' required> "
                f"<select name=tariff>{options}</select> <button>Выдать</button></form>"
                "<p>Для клиента сайта ID отрицательный, для Telegram это его Telegram ID.</p>"
                f"<h2>Клиенты сайта</h2><ul>{rows}</ul>")

async def admin_action(r):
    form, action = await r.post(), r.match_info["action"]
    if action == "login":
        limit(r)
        if not ADMIN_PASSWORD or not hmac.compare_digest(str(form.get("password", "")).encode(),
                                                         ADMIN_PASSWORD.encode()):
            raise web.HTTPForbidden(text="Неверный пароль")
        token = secrets.token_urlsafe(32)
        admin_sessions[token] = time.time() + 86400
        resp = web.Response(status=302, headers={"Location": "/admin"})
        cookie(resp, "adm", token, "Strict")
        return resp
    if not is_admin(r):
        raise web.HTTPForbidden()
    try:
        cid = int(form["id"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="ID должен быть числом")
    if action == "block":
        was = core.admin.is_blocked(cid)
        core.run("DELETE FROM blocked WHERE tg_id=?" if was else
                 f"INSERT OR IGNORE INTO blocked VALUES(?,0,{time.time()})", cid)
        await core.admin.set_panel_access(cid, was)
    elif action == "issue" and form.get("tariff") in core.TARIFFS:
        order = core.run("INSERT INTO orders(tg_id,tariff,transaction_id,pay_url,status,created_at,amount) "
                         "VALUES(?,?,?,'','paid',?,0)", cid, form["tariff"],
                         "manual-" + secrets.token_hex(8), time.time())
        await core.process(bot, order.lastrowid)
    raise web.HTTPFound("/admin")

async def static(r):
    path = (BUILD / r.match_info["path"]).resolve()
    if path.is_relative_to(BUILD) and path.is_file():
        return web.FileResponse(path)
    return web.FileResponse(BUILD / "index.html")

async def start(core_module, bot_instance):
    global core, bot
    core, bot = core_module, bot_instance
    core.db.execute("CREATE TABLE IF NOT EXISTS web_users(id INTEGER PRIMARY KEY AUTOINCREMENT,"
                    "email TEXT UNIQUE, salt BLOB, hash BLOB)")
    core.db.execute("CREATE TABLE IF NOT EXISTS web_sessions(token TEXT PRIMARY KEY,user_id INTEGER,created_at REAL)")
    app = web.Application(client_max_size=64 * 1024)
    app.add_routes([web.post("/api/auth", auth), web.post("/api/buy", buy), web.get("/cabinet", cabinet),
                    web.get("/admin", admin_page), web.post("/admin/{action}", admin_action),
                    web.get("/{path:.*}", static)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", int(os.environ.get("WEB_PORT", "8080"))).start()
