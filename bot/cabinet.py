"""Личный кабинет клиента: /cabinet."""
import time

from aiohttp import web

import pages
from pages import e, post

TABS = [("overview", "🏠 Обзор"), ("key", "🔑 Мой ключ"), ("payments", "🧾 Платежи"),
        ("guide", "📲 Как подключить"), ("settings", "⚙️ Настройки")]
NOTICES = {
    "sent": "Письмо с ключом отправлено. Проверьте почту и папку «Спам».",
    "mailfail": "Отправить письмо не получилось. Мы уже видим причину; ключ всегда доступен здесь.",
    "wait": "Письмо уже отправлялось. Повторить можно через минуту.",
    "nokey": "Нет активной подписки: отправлять пока нечего.",
    "password": "Пароль изменён.",
}
STATUSES = {"pending": "ожидает оплаты", "paid": "оплачен, готовим ключ", "done": "выполнен", "canceled": "отменён"}
core = site = None
last_mail = {}


def setup(core_module, site_module):
    global core, site
    core, site = core_module, site_module


def require(r):
    user = site.account(r)
    if not user:
        raise web.HTTPFound("/login")
    return user


async def page(r, notice=None):
    user = require(r)
    tab = r.query.get("tab", "overview")
    title = dict(TABS).get(tab)
    if not title:
        tab, title = "overview", TABS[0][1]
    cid = user["cid"]
    try:
        sub, down = await core.panel_user(cid), False
    except core.APIError:
        sub, down = None, True
    until = core.parse_iso(sub["expireAt"]) if sub else 0
    active = bool(sub) and until > time.time() and sub["status"] == "ACTIVE"
    state = ("<span class=dim>неизвестно</span>" if down else
             "<span class=ok>Активна</span>" if active else "<span class=bad>Не активна</span>")
    orders = core.db.execute("SELECT * FROM orders WHERE tg_id=? ORDER BY id DESC LIMIT 100", (cid,)).fetchall()
    buy = "<a class=btn href=/panel>Купить или продлить</a>"

    if tab == "key":
        if down:
            body = "<div class=card>Панель не отвечает. Обновите страницу позже.</div>"
        elif not active:
            body = f"<div class=card><p>Активной подписки нет. После оплаты ключ появится здесь.</p>{buy}</div>"
        else:
            body = ("<div class=card><h2>Ваш ключ</h2>"
                    f"<code id=key>{e(sub['subscriptionUrl'])}</code><p>"
                    "<button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('key').textContent)"
                    ".then(()=>this.textContent='Скопировано ✓')\">Скопировать</button> "
                    f"{post('/cabinet/mail', 'Отправить на почту', style='btn ghost')}</p></div>")
    elif tab == "payments":
        rows = [[core.admin.day(o["created_at"]), e({**core.OLD_TARIFFS, **core.TARIFFS}.get(o["tariff"], (o["tariff"],))[0]),
                 f"{o['amount']} ₽" if o["amount"] else "—", STATUSES.get(o["status"], o["status"])
                 + (f" · <a href='{e(o['pay_url'])}'>оплатить</a>" if o["status"] == "pending" else "")]
                for o in orders]
        body = "<div class=card>" + pages.table(["Дата", "Тариф", "Сумма", "Статус"], rows, "Платежей пока нет.") + "</div>"
    elif tab == "guide":
        body = ("<div class=card><ol><li>Установите <b>Happ</b> или <b>INCY</b> из App Store или Google Play.</li>"
                "<li>Скопируйте ключ в разделе «Мой ключ».</li><li>В приложении нажмите <b>➕</b> и выберите "
                "«Вставить из буфера обмена».</li><li>Выберите сервер и нажмите кнопку включения.</li></ol></div>")
    elif tab == "settings":
        tg = ("<span class=ok>Telegram подключён</span>" if user["tg_id"] else
              "Откройте бота → «Профиль» → «Войти» и введите эту почту и пароль.")
        body = (f"<div class=card><h2>Telegram</h2><p>{tg}</p></div><div class=card><h2>Сменить пароль</h2>"
                "<form class=row method=post action=/cabinet/password>"
                "<input type=password name=old placeholder='Текущий пароль' autocomplete=current-password required>"
                "<input type=password name=new placeholder='Новый пароль (от 8)' autocomplete=new-password minlength=8 required>"
                "<button class=btn>Сохранить</button></form></div>")
    else:
        days = f"{int((until - time.time()) // 86400)} дн." if active else "—"
        paid = [o for o in orders if o["status"] == "done"]
        body = (pages.tiles([("Подписка", state), ("Осталось", days),
                             ("Действует до", core.admin.day(until) if active else "—"),
                             ("Оплаченных заказов", len(paid))])
                + f"<div class=card><h2>Быстрые действия</h2>{buy} "
                  "<a class='btn ghost' href='/cabinet?tab=key'>Мой ключ</a> "
                  "<a class='btn ghost' href='/cabinet?tab=guide'>Инструкция</a></div>")
    return pages.layout(title.split(" ", 1)[1], "/cabinet", TABS, tab, user["email"], "/cabinet/logout", body,
                        notice or NOTICES.get(r.query.get("msg"), ""))


async def action(r):
    user, name = require(r), r.match_info["action"]
    if name == "logout":
        core.run("DELETE FROM web_sessions WHERE token=?", r.cookies.get("sid", ""))
        resp = web.Response(status=302, headers={"Location": "/login"})
        resp.del_cookie("sid")
        return resp
    if name == "mail":
        if time.time() - last_mail.get(user["id"], 0) < 60:
            raise web.HTTPFound("/cabinet?tab=key&msg=wait")
        last_mail[user["id"]] = time.time()
        error = await core.mail.send(user["cid"])
        msg = "sent" if not error else "nokey" if error == "Нет активной подписки" else "mailfail"
        raise web.HTTPFound(f"/cabinet?tab=key&msg={msg}")
    if name == "password":
        site.limit(r)
        form = await r.post()
        try:
            core.accounts.change_password(user, str(form.get("old", "")), str(form.get("new", "")))
        except core.accounts.AccountError as error:
            raise web.HTTPFound(f"/cabinet?tab=settings&msg={'badold' if str(error) == core.accounts.WRONG else 'badnew'}")
        core.run("DELETE FROM web_sessions WHERE user_id=? AND token!=?", user["id"], r.cookies.get("sid", ""))
        raise web.HTTPFound("/cabinet?tab=settings&msg=password")
    raise web.HTTPNotFound()


NOTICES.update(badold="Текущий пароль неверен.", badnew="Новый пароль должен быть от 8 до 128 символов.")
