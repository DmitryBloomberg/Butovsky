"""
Локальный запуск сайта до деплоя. Запускается через test.bat.

Настоящий код из bot/ (сайт, аккаунты, кабинет, админка, выдача ключей) работает как на сервере.
Подменены только внешние сервисы: Remnawave, Platega, Resend и Telegram.
Боевые ключи не нужны, боевые данные не затрагиваются. На сервере этот файл не используется.
"""
import asyncio
import html
import json
import logging
import os
import secrets
import sys
import uuid
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / ".localtest" / "data"
PORT = int(os.environ.get("WEB_PORT", "8080"))
PAY_PORT = PORT + 1
SITE = f"http://localhost:{PORT}"
ADMIN_PASSWORD = "localtest-12345"

# Всё задаётся принудительно, до импорта bot.py: настройки из системы не должны попасть в тест
os.environ.update(
    KYLT_DATA_DIR=str(DATA), PUBLIC_URL=SITE, WEB_PORT=str(PORT), ADMIN_PASSWORD=ADMIN_PASSWORD,
    ADMIN_ID="1", RESEND_API_KEY="re_local_test", MAIL_FROM="VPN <key@localhost.test>",
    REMNAWAVE_SQUADS="",
)
sys.path.insert(0, str(ROOT / "bot"))

from aiohttp import web  # noqa: E402

import bot as core  # noqa: E402
import site_web  # noqa: E402

log = logging.getLogger("local-test")


# ---------------- хранилище подделок ----------------
def load(name):
    path = DATA / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(name, value):
    (DATA / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


users = load("fake_panel.json")      # username -> подписка
payments = load("fake_platega.json")  # transaction_id -> платёж


# ---------------- Remnawave ----------------
async def fake_panel(method, path, body=None):
    if path == "/internal-squads":
        return {"internalSquads": [{"uuid": "local-squad"}]}
    if method == "GET" and path.startswith("/users/by-username/"):
        user = users.get(path.rsplit("/", 1)[1])
        if not user:
            raise core.APIError("HTTP 404: нет такого клиента", 404)
        return dict(user)
    if method == "GET" and path.startswith("/users?"):
        return {"users": list(users.values()), "total": len(users)}
    if method == "POST" and path == "/users":
        user = {**body, "uuid": str(uuid.uuid4()),
                "subscriptionUrl": f"https://sub.localhost.test/{secrets.token_urlsafe(12)}"}
        users[user["username"]] = user
    elif method == "PATCH" and path == "/users":
        user = next(u for u in users.values()
                    if u["uuid"] == body.get("uuid") or u["username"] == body.get("username"))
        user.update(body)
    elif method == "POST" and "/actions/" in path:
        _, _, key, _, action = path.split("/")
        user = next(u for u in users.values() if key in (u["uuid"], u["username"]))
        user["status"] = "ACTIVE" if action == "enable" else "DISABLED"
    else:
        raise core.APIError(f"Тестовая панель не знает запрос {method} {path}", 400)
    save("fake_panel.json", users)
    return dict(user)


# ---------------- Platega ----------------
async def fake_platega(method, path, body=None):
    if method == "POST":
        tx = secrets.token_hex(12)
        payments[tx] = {"status": "PENDING", "amount": body["paymentDetails"]["amount"],
                        "description": body["description"], "return": body["return"]}
        save("fake_platega.json", payments)
        return {"transactionId": tx, "url": f"http://localhost:{PAY_PORT}/pay/{tx}"}
    tx = path.rsplit("/", 1)[1]
    return {"status": payments.get(tx, {}).get("status", "EXPIRED")}


async def pay_page(r):
    tx = r.match_info["tx"]
    p = payments.get(tx)
    if not p:
        raise web.HTTPNotFound(text="Платёж не найден")
    return web.Response(content_type="text/html", text=f"""<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>Тестовая оплата</title>
<body style="font-family:sans-serif;max-width:360px;margin:60px auto;padding:0 16px">
<h2>Тестовая оплата</h2><p>{html.escape(p['description'])}: <b>{p['amount']} ₽</b></p>
<p>Деньги не списываются.</p><form method=post>
<button name=result value=CONFIRMED style="padding:12px;width:100%">Оплатить</button><br><br>
<button name=result value=CANCELED style="padding:12px;width:100%">Отменить</button></form>""")


async def pay_submit(r):
    tx = r.match_info["tx"]
    p = payments.get(tx)
    result = (await r.post()).get("result")
    if not p or result not in ("CONFIRMED", "CANCELED"):
        raise web.HTTPBadRequest()
    p["status"] = result
    save("fake_platega.json", payments)
    order = core.one("SELECT id FROM orders WHERE transaction_id=?", tx)
    if order:   # не ждём фоновую проверку
        await core.process(FAKE_BOT, order["id"])
    raise web.HTTPSeeOther(p["return"])


# ---------------- Resend и Telegram ----------------
async def fake_request(method, url, headers, body=None):
    if url.startswith("https://api.resend.com/"):
        log.info("ПИСЬМО для %s: %s\n%s", body["to"][0], body["subject"], body["text"])
        return {"id": "local"}
    raise core.APIError(f"В локальном тесте внешние запросы отключены: {url}")


class FakeBot:
    async def send_message(self, chat_id, text, **_):
        log.info("TELEGRAM для %s:\n%s", chat_id, text)


FAKE_BOT = FakeBot()
core.panel, core.platega, core.request = fake_panel, fake_platega, fake_request


async def main():
    if not (site_web.BUILD / "index.html").is_file():
        raise SystemExit("Сайт не собран: запустите test.bat без параметра nobuild")
    # тот же порядок подготовки, что в bot.main()
    core.accounts.init(core)
    core.mail.init(core)
    core.admin.setup(core)

    await site_web.start(core, FAKE_BOT)
    pay = web.Application()
    pay.add_routes([web.get("/pay/{tx}", pay_page), web.post("/pay/{tx}", pay_submit)])
    runner = web.AppRunner(pay)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PAY_PORT).start()

    tasks = [asyncio.create_task(core.payment_loop(FAKE_BOT)), asyncio.create_task(core.mail_loop(FAKE_BOT))]
    print(f"\n  Сайт:    {SITE}\n  Админка: {SITE}/admin   пароль: {ADMIN_PASSWORD}\n"
          "  Письма и сообщения бота печатаются в этом окне.\n  Остановить: Ctrl+C\n", flush=True)
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(SITE)
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
