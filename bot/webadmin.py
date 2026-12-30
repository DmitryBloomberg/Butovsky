"""Веб-админка: /admin."""
import hmac
import secrets
import time

from aiohttp import web

import pages
import promo
import storage
from pages import e, post

TABS = [("overview", "📊 Обзор"), ("clients", "👥 Клиенты"), ("orders", "🧾 Заказы"), ("promo", "🎟 Промокоды"), ("mail", "✉️ Почта")]
STATUSES = {"pending": "ожидает", "paid": "<span class=bad>оплачен, ключ не выдан</span>",
            "done": "<span class=ok>выполнен</span>", "canceled": "<span class=dim>отменён</span>"}
core = site = None
sessions = {}
flash = {}   # сообщение после действия: сессия -> текст
PAID = "status='done' AND amount>0"


def setup(core_module, site_module):
    global core, site
    core, site = core_module, site_module


def is_admin(r):
    return sessions.get(r.cookies.get("adm", ""), 0) > time.time()


def tariff_name(code):
    return {**core.OLD_TARIFFS, **core.TARIFFS}.get(code, (code,))[0]


def who(cid):
    acc = core.accounts.by_cid(cid)
    if acc:
        return e(acc["email"])
    u = core.one("SELECT username, full_name FROM users WHERE tg_id=?", cid)
    name = u and (("@" + u["username"]) if u["username"] else u["full_name"])
    return e(name or cid)


async def subscriptions():
    """{cid: подписка} из панели; если она не отвечает — из последнего сохранения."""
    try:
        users = await core.admin.all_panel_users()
        storage.save_subscriptions(core.db, users)
        return {u["telegramId"]: u for u in users}, ""
    except core.APIError:
        return ({u["telegramId"]: u for u in storage.subscriptions(core.db)},
                "<div class='card note'>Панель не отвечает: подписки из последнего сохранения.</div>")


def money(where, *args):
    row = core.one(f"SELECT COUNT(*) n, COALESCE(SUM(amount),0) s FROM orders WHERE {PAID} AND {where}", *args)
    return row["n"], row["s"]


def orders_table(limit, status=None):
    sql = "SELECT * FROM orders" + (" WHERE status=?" if status else "") + " ORDER BY id DESC LIMIT ?"
    rows = core.db.execute(sql, (status, limit) if status else (limit,)).fetchall()
    return pages.table(["№", "Дата", "Клиент", "ID", "Тариф", "Сумма", "Статус"], [
        [o["id"], core.admin.day(o["created_at"]), who(o["tg_id"]), o["tg_id"], e(tariff_name(o["tariff"])),
         f"{o['amount'] or 0} ₽", STATUSES.get(o["status"], e(o["status"]))] for o in rows], "Заказов нет.")


async def overview():
    subs, warning = await subscriptions()
    now = time.time()
    today = now - now % 86400
    active = [u for u in subs.values() if u["status"] == "ACTIVE" and core.parse_iso(u["expireAt"]) > now]
    soon = [u for u in active if core.parse_iso(u["expireAt"]) < now + 7 * 86400]
    total_n, total = money("1")
    count = lambda sql, *a: core.one(sql, *a)[0]
    buyers = count(f"SELECT COUNT(DISTINCT tg_id) FROM orders WHERE {PAID}")
    days = [today - i * 86400 for i in range(13, -1, -1)]
    values = [money("created_at>=? AND created_at<?", d, d + 86400)[1] for d in days]
    top = max(values) or 1
    chart = "".join(f"<div title='{core.admin.day(d)}: {v} ₽'>{v or ''}<i style='height:{v * 85 // top}%'></i>"
                    f"{core.admin.day(d)[:5]}</div>" for d, v in zip(days, values))
    by_tariff = [[e(tariff_name(r["tariff"])), r["n"], f"{r['s']} ₽"] for r in core.db.execute(
        f"SELECT tariff, COUNT(*) n, SUM(amount) s FROM orders WHERE {PAID} GROUP BY tariff ORDER BY s DESC")]
    return warning + pages.tiles([
        ("Выручка всего", f"{total} ₽"), ("За 30 дней", f"{money('created_at>?', now - 30 * 86400)[1]} ₽"),
        ("Сегодня (UTC)", f"{money('created_at>=?', today)[1]} ₽"),
        ("Средний чек", f"{total // total_n if total_n else 0} ₽"),
        ("Оплаченных заказов", total_n), ("Покупателей", buyers),
        ("Активных подписок", len(active)), ("Истекают за 7 дней", len(soon)),
        ("Аккаунтов (почта)", count("SELECT COUNT(*) FROM web_users")),
        ("Новых за 7 дней", count("SELECT COUNT(*) FROM web_users WHERE created_at>?", now - 7 * 86400)),
        ("Пользователей бота", count("SELECT COUNT(*) FROM users WHERE tg_id>0")),
        ("Почта + Telegram", count("SELECT COUNT(*) FROM web_users WHERE tg_id IS NOT NULL")),
        ("Ждут оплаты", count("SELECT COUNT(*) FROM orders WHERE status='pending'")),
        ("Оплачены без ключа", count("SELECT COUNT(*) FROM orders WHERE status='paid'")),
        ("Писем не доставлено", count("SELECT COUNT(*) FROM mail_queue WHERE error IS NOT NULL")),
        ("Заблокировано", count("SELECT COUNT(*) FROM blocked")),
    ]) + (f"<div class=card><h2>Выручка за 14 дней</h2><div class=chart>{chart}</div></div>"
          f"<div class=card><h2>По тарифам</h2>{pages.table(['Тариф', 'Продаж', 'Выручка'], by_tariff)}</div>"
          f"<div class=card><h2>Последние заказы</h2>{orders_table(10)}</div>")


async def clients(query):
    subs, warning = await subscriptions()
    people = [(a["cid"], a["email"], a["tg_id"], a["created_at"]) for a in
              core.db.execute("SELECT * FROM web_users ORDER BY id DESC")]
    taken = {p[0] for p in people} | {p[2] for p in people}
    people += [(u["tg_id"], "", u["tg_id"], u["created_at"]) for u in
               core.db.execute("SELECT * FROM users WHERE tg_id>0 ORDER BY created_at DESC") if u["tg_id"] not in taken]
    names = {u["tg_id"]: f"@{u['username']}" if u["username"] else u["full_name"] or ""
             for u in core.db.execute("SELECT * FROM users")}
    if query:
        q = query.lower()
        people = [p for p in people if q in f"{p[0]} {p[1]} {p[2]} {names.get(p[2], '')}".lower()]
    rows = []
    for cid, email, tg, created in people[:200]:
        sub = subs.get(cid)
        until = core.parse_iso(sub["expireAt"]) if sub else 0
        state = (f"<span class=ok>до {core.admin.day(until)}</span>" if until > time.time() and sub["status"] == "ACTIVE"
                 else "<span class=dim>нет</span>")
        n, s = money("tg_id=?", cid)
        letter = core.one("SELECT * FROM mail_queue WHERE cid=?", cid)
        status = ("—" if not letter else "<span class=bad>ошибка</span>" if letter["error"]
                  else "<span class=ok>отправлено</span>" if letter["sent_at"] else "в очереди")
        buttons = post("/admin/block", "Разблокировать" if core.admin.is_blocked(cid) else "Заблокировать", [("id", cid)])
        if email:
            buttons += post("/admin/resend", "Письмо с ключом", [("id", cid)])
        rows.append([cid, e(email) or "—", e(names.get(tg, "") or tg or "—"),
                     core.admin.day(created) if created else "—", state, f"{n} / {s} ₽", status, buttons])
    options = "".join(f"<option value={c}>{e(t[0])}</option>" for c, t in core.TARIFFS.items())
    return warning + (
        "<div class=card><h2>Выдать ключ</h2><form class=row method=post action=/admin/issue>"
        f"<input name=id placeholder='ID клиента' required><select name=tariff>{options}</select>"
        "<button class=btn>Выдать</button></form></div>"
        "<div class=card><form class=row><input type=hidden name=tab value=clients>"
        f"<input name=q value='{e(query)}' placeholder='Почта, ID или @username'><button class=btn>Найти</button></form>"
        f"<p class=dim>Найдено: {len(people)}, показано не больше 200.</p>"
        + pages.table(["ID", "Почта", "Telegram", "С нами", "Подписка", "Оплат", "Письмо", "Действия"], rows) + "</div>")


def promo_tab():
    rows = [[e(c["code"]), f"{c['percent']}%", post("/admin/delpromo", "Удалить", [("code", c["code"])])]
            for c in promo.all_codes(core.db)]
    return ("<div class=card><h2>Создать промокод</h2><form class=row method=post action=/admin/addpromo>"
            "<input name=code placeholder='Код, например WINTER' maxlength=20 required>"
            "<input type=number name=percent placeholder='Скидка, %' min=1 max=99 required>"
            "<button class=btn>Создать</button></form><p class=dim>Если такой код уже есть, скидка обновится.</p></div>"
            f"<div class=card>{pages.table(['Код', 'Скидка', ''], rows, 'Промокодов нет.')}</div>")


def mail_tab():
    key, sender = core.mail.settings()
    errors = [[r["cid"], who(r["cid"]), r["attempts"], e(r["error"]), post("/admin/resend", "Повторить", [("id", r["cid"])])]
              for r in core.db.execute("SELECT * FROM mail_queue WHERE error IS NOT NULL LIMIT 100")]
    ok = "<span class=ok>задан</span>" if key else "<span class=bad>не задан</span>"
    return (f"<div class=card><h2>Настройки Resend</h2><p>API-ключ: {ok}<br>Отправитель: {e(sender or 'не задан')}</p>"
            "<form class=row method=post action=/admin/testmail><input type=email name=to placeholder='Куда прислать тест' required>"
            "<button class=btn>Отправить тестовое письмо</button></form></div>"
            f"<div class=card><h2>Ошибки отправки</h2>{pages.table(['ID', 'Клиент', 'Попыток', 'Причина', ''], errors, 'Ошибок нет.')}</div>")


async def page(r):
    if not is_admin(r):
        return pages.response("Вход в админку", (
            "<div class=shell style='grid-template-columns:minmax(0,380px);justify-content:center'><div class=card>"
            "<h1>Админка</h1><form class=row method=post action=/admin/login>"
            "<input type=password name=password placeholder=Пароль required><button class=btn>Войти</button></form></div></div>"))
    tab = r.query.get("tab", "overview")
    if tab == "clients":
        body = await clients(r.query.get("q", "").strip())
    elif tab == "orders":
        status = r.query.get("status") if r.query.get("status") in STATUSES else None
        filters = "".join(f"<a class='btn small ghost' href='/admin?tab=orders{'&status=' + k if k else ''}'>{v}</a> "
                          for k, v in (("", "Все"), ("done", "Выполнены"), ("paid", "Без ключа"),
                                       ("pending", "Ожидают"), ("canceled", "Отменены")))
        body = f"<p>{filters}</p><div class=card>{orders_table(300, status)}</div>"
    elif tab == "promo":
        body = promo_tab()
    elif tab == "mail":
        body = mail_tab()
    else:
        tab, body = "overview", await overview()
    return pages.layout(dict(TABS)[tab].split(" ", 1)[1], "/admin", TABS, tab, "Администратор", "/admin/logout",
                        body, flash.pop(r.cookies.get("adm"), ""))


async def action(r):
    form, name = await r.post(), r.match_info["action"]
    if name == "login":
        site.limit(r)
        if not site.ADMIN_PASSWORD or not hmac.compare_digest(str(form.get("password", "")).encode(),
                                                              site.ADMIN_PASSWORD.encode()):
            raise web.HTTPForbidden(text="Неверный пароль")
        token = secrets.token_urlsafe(32)
        sessions[token] = time.time() + 86400
        resp = web.Response(status=302, headers={"Location": "/admin"})
        site.cookie(resp, "adm", token, "Strict")
        return resp
    if not is_admin(r):
        raise web.HTTPForbidden()
    token = r.cookies.get("adm")
    if name == "logout":
        sessions.pop(token, None)
        raise web.HTTPFound("/admin")
    if name == "testmail":
        error = await core.mail.deliver(str(form.get("to", "")).strip(), "Проверка почты Butovsky",
                                        "Это тестовое письмо: отправка работает.")
        flash[token] = f"Не отправлено: {error}" if error else "Тестовое письмо отправлено."
        raise web.HTTPFound("/admin?tab=mail")
    if name == "addpromo":
        try:
            code = promo.create(core.db, form.get("code"), form.get("percent"), 0)
            flash[token] = f"Промокод {code} сохранён."
        except ValueError as error:
            flash[token] = f"Не создан. {error}"
        raise web.HTTPFound("/admin?tab=promo")
    if name == "delpromo":
        promo.delete(core.db, form.get("code"))
        flash[token] = "Промокод удалён."
        raise web.HTTPFound("/admin?tab=promo")
    try:
        cid = int(form["id"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="ID должен быть числом")
    if name == "resend":
        core.mail.queue(cid)
        error = await core.mail.send(cid)
        flash[token] = f"Не отправлено: {error}" if error else "Письмо отправлено."
    elif name == "block":
        was = core.admin.is_blocked(cid)
        async with core.lock:
            if was:
                for i in core.accounts.ids_of(cid):
                    core.run("DELETE FROM blocked WHERE tg_id=?", i)
            else:
                core.run("INSERT OR IGNORE INTO blocked VALUES(?,0,?)", cid, time.time())
            flash[token] = await core.admin.set_panel_access(cid, was)
    elif name == "issue" and form.get("tariff") in core.TARIFFS:
        order = core.run("INSERT INTO orders(tg_id,tariff,transaction_id,pay_url,status,created_at,amount) "
                         "VALUES(?,?,?,'','paid',?,0)", cid, form["tariff"],
                         "manual-" + secrets.token_hex(8), time.time())
        status = await core.process(site.bot, order.lastrowid)
        flash[token] = "Ключ выдан." if status == "done" else "Заказ создан, ключ пока не выдан."
    raise web.HTTPFound("/admin?tab=clients")
