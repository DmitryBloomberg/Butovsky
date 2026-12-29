"""Данные личного кабинета для React (web/app/src/components/cabinet)."""
import time

from aiohttp import web

core = site = None
last_mail = {}


def setup(core_module, site_module):
    global core, site
    core, site = core_module, site_module


def fail(message, status=400):
    return web.json_response({"error": message}, status=status)


async def data(r):
    user = site.account(r)
    if not user:
        return fail("Войдите в аккаунт", 401)
    try:
        sub, down = await core.panel_user(user["cid"]), False
    except core.APIError:
        sub, down = None, True
    until = core.parse_iso(sub["expireAt"]) if sub else 0
    active = until > time.time() and sub["status"] == "ACTIVE"
    tariffs = {**core.OLD_TARIFFS, **core.TARIFFS}
    orders = core.db.execute("SELECT * FROM orders WHERE tg_id=? ORDER BY id DESC LIMIT 100",
                             (user["cid"],)).fetchall()
    return web.json_response({
        "email": user["email"],
        "telegram": bool(user["tg_id"]),
        "down": down,
        "active": active,
        "until": until if active else None,
        "key": sub["subscriptionUrl"] if active else None,
        "orders": [{"id": o["id"], "date": o["created_at"], "amount": o["amount"], "status": o["status"],
                    "tariff": tariffs.get(o["tariff"], (o["tariff"],))[0],
                    "payUrl": o["pay_url"] if o["status"] == "pending" else None} for o in orders],
    }, headers={"Cache-Control": "no-store"})


async def action(r):
    user, name = site.account(r), r.match_info["action"]
    if not user:
        return fail("Войдите в аккаунт", 401)
    if r.content_type != "application/json":   # обычная форма с чужого сайта сюда не пройдёт
        return fail("Неверный запрос")
    if name == "logout":
        core.run("DELETE FROM web_sessions WHERE token=?", r.cookies.get("sid", ""))
        resp = web.json_response({"ok": True})
        resp.del_cookie("sid")
        return resp
    if name == "mail":
        if time.time() - last_mail.get(user["id"], 0) < 60:
            return fail("Письмо уже отправлялось. Повторить можно через минуту.", 429)
        last_mail[user["id"]] = time.time()
        if await core.mail.send(user["cid"]):
            return fail("Отправить письмо не получилось. Ключ всегда доступен здесь.", 502)
        return web.json_response({"ok": "Письмо отправлено. Проверьте почту и папку «Спам»."})
    if name == "password":
        site.limit(r)
        try:
            body = await r.json()
            old, new = str(body["old"]), str(body["new"])
        except (ValueError, KeyError, TypeError):
            return fail("Неверный запрос")
        try:
            core.accounts.change_password(user, old, new)
        except core.accounts.AccountError as error:
            return fail(str(error))
        core.run("DELETE FROM web_sessions WHERE user_id=? AND token!=?", user["id"], r.cookies.get("sid", ""))
        return web.json_response({"ok": "Пароль изменён."})
    return fail("Не найдено", 404)
