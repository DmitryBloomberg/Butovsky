"""
Письма с ключом через Resend. Письмо ставится в очередь и повторяется, пока не уйдёт.
Причина ошибки сохраняется и видна в веб-админке.
"""
import html
import os
import time

core = None
DELAYS = (60, 300, 900, 3600, 21600)   # паузы между повторами


def init(core_module):
    global core
    core = core_module
    core.db.execute("CREATE TABLE IF NOT EXISTS mail_queue(cid INTEGER PRIMARY KEY, attempts INTEGER NOT NULL "
                    "DEFAULT 0, next_try REAL NOT NULL DEFAULT 0, error TEXT, sent_at REAL)")
    core.db.commit()


def settings():
    return os.environ.get("RESEND_API_KEY", "").strip(), os.environ.get("MAIL_FROM", "").strip()


def explain(error: str) -> str:
    """Понятная подсказка к частым отказам Resend."""
    low = error.lower()
    if "testing emails" in low or "not verified" in low or "verify a domain" in low:
        return ("Домен отправителя не подтверждён. Добавьте домен на resend.com/domains, пропишите DNS-записи "
                "и укажите в MAIL_FROM адрес на этом домене. С onboarding@resend.dev письма доходят только "
                "владельцу аккаунта Resend.")
    if "http 401" in low or "api key" in low:
        return "Resend не принял API-ключ. Проверьте RESEND_API_KEY."
    return ""


async def deliver(to: str, subject: str, text: str, markup: str = None) -> str:
    """Отправляет письмо. Возвращает пустую строку или причину отказа."""
    key, sender = settings()
    if not (key and sender):
        return "Почта не настроена: заполните RESEND_API_KEY и MAIL_FROM (запустите install.sh)."
    body = {"from": sender, "to": [to], "subject": subject, "text": text}
    if markup:
        body["html"] = markup
    try:
        await core.request("POST", "https://api.resend.com/emails", {"Authorization": f"Bearer {key}"}, body)
    except core.APIError as e:
        hint = explain(str(e))
        return f"{hint} ({e})" if hint else str(e)
    return ""


def queue(cid: int):
    if core.accounts.by_cid(cid):
        core.run("INSERT OR REPLACE INTO mail_queue(cid,attempts,next_try,error,sent_at) "
                 "VALUES(?,0,0,NULL,NULL)", cid)


async def queue_if_active(cid: int):
    """Ставит письмо в очередь, если у клиента уже есть действующий ключ."""
    try:
        sub = await core.panel_user(cid)
    except core.APIError as e:
        core.log.warning("письмо после входа, клиент %s: %s", cid, e)
        return
    if sub and core.parse_iso(sub["expireAt"]) > time.time() and sub["status"] == "ACTIVE":
        queue(cid)


async def send(cid: int) -> str:
    """Пробует отправить письмо с ключом прямо сейчас и записывает результат."""
    acc = core.accounts.by_cid(cid)
    if not acc:
        return "У клиента нет почты"
    row = core.one("SELECT * FROM mail_queue WHERE cid=?", cid)
    if not row:
        queue(cid)
        row = core.one("SELECT * FROM mail_queue WHERE cid=?", cid)
    attempts = row["attempts"] + 1
    # откладываем следующую попытку заранее, чтобы фоновый цикл не отправил дубль
    core.run("UPDATE mail_queue SET next_try=?, attempts=? WHERE cid=?",
             time.time() + DELAYS[min(attempts, len(DELAYS)) - 1], attempts, cid)
    try:
        sub = await core.panel_user(cid)
    except core.APIError as e:
        error = f"Панель не ответила: {e}"
    else:
        if not sub or core.parse_iso(sub["expireAt"]) < time.time():
            error = "Нет активной подписки"
        else:
            link, until = sub["subscriptionUrl"], core.admin.day(core.parse_iso(sub["expireAt"]))
            cabinet = os.environ.get("PUBLIC_URL", "").rstrip("/") + "/cabinet"
            text = (f"Ваш ключ VPN:\n\n{link}\n\nДействует до {until}.\n"
                    f"Добавьте ссылку в приложение Happ или INCY.\n\nЛичный кабинет: {cabinet}")
            safe = html.escape(link)
            markup = (f"<h2>Butovsky VPN</h2><p>Ваш ключ:</p><p style='word-break:break-all'>"
                      f"<code>{safe}</code></p><p>Действует до {until}.</p>"
                      f"<p>Добавьте ссылку в приложение Happ или INCY.</p>"
                      f"<p><a href='{html.escape(cabinet)}'>Личный кабинет</a></p>")
            error = await deliver(acc["email"], "Ваш ключ VPN — Butovsky", text, markup)
    if error:
        core.run("UPDATE mail_queue SET error=? WHERE cid=?", error[:600], cid)
        core.log.error("письмо клиенту %s: %s", cid, error)
    else:
        core.run("UPDATE mail_queue SET error=NULL, sent_at=? WHERE cid=?", time.time(), cid)
    return error


async def send_pending(bot):
    rows = core.db.execute("SELECT * FROM mail_queue WHERE sent_at IS NULL AND next_try<=? AND attempts<=?",
                           (time.time(), len(DELAYS))).fetchall()
    for row in rows:
        error = await send(row["cid"])
        if error and row["attempts"] == 0 and core.ADMIN_ID:
            await core.notify(bot, core.ADMIN_ID, f"⚠️ Письмо с ключом клиенту {row['cid']} не отправлено: "
                                                  f"{html.escape(error[:500])}")
