"""
Butovsky VPN — Telegram-бот.

/start — приветствие и меню: тарифы VPN, ключ и профиль (вход и регистрация по почте).
/admin — админ-панель (admin.py), файл данных для переезда — storage.py.
Аккаунты общие с сайтом (accounts.py), письма с ключом — mail.py.

Оплата проверяется автоматически: бот сам опрашивает Platega (webhook и callback URL не нужны).
"""
import asyncio
import calendar
import html
import logging
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from typing import Optional

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
)

import accounts
import admin
import mail
import profile_menu
import promo
import site_web

log = logging.getLogger("butovsky")

# ============================ НАСТРОЙКИ ============================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = os.environ.get("ADMIN_ID", "")
DATA_DIR = os.environ.get("KYLT_DATA_DIR", ".")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")

PLATEGA_URL = os.environ.get("PLATEGA_URL", "https://app.platega.io").rstrip("/")
PLATEGA_MERCHANT_ID = os.environ.get("PLATEGA_MERCHANT_ID", "")
PLATEGA_SECRET = os.environ.get("PLATEGA_SECRET", "")

REMNAWAVE_URL = os.environ.get("REMNAWAVE_URL", "").rstrip("/")
REMNAWAVE_TOKEN = os.environ.get("REMNAWAVE_TOKEN", "")
# cookie защиты панели вида ИМЯ=ЗНАЧЕНИЕ (из секретной ссылки входа); пусто — защиты нет
REMNAWAVE_COOKIE = os.environ.get("REMNAWAVE_COOKIE", "")
# UUID сквадов через запятую; пусто — выдаются все сквады панели
REMNAWAVE_SQUADS = [x.strip() for x in os.environ.get("REMNAWAVE_SQUADS", "").split(",") if x.strip()]

CHECK_EVERY = 10          # сек между проверками свежих платежей
SLOW_CHECK_EVERY = 300    # для платежей старше 30 минут
GIVE_UP_AFTER = 86400     # через сутки неоплаченный счёт закрывается

WELCOME = (
    "👋 Добро пожаловать в <b>Butovsky VPN</b>!\n\n"
    "Выберите тариф или откройте профиль, чтобы войти: аккаунт общий с сайтом."
)

# код тарифа: (название, месяцев, цена в рублях)
TARIFFS = {
    "1m": ("1 Месяц", 1, 200),
    "3m": ("3 Месяца", 3, 580),
    "6m": ("6 Месяцев", 6, 1100),
    "1y": ("1 Год", 12, 1980),
}
# снятые с продажи тарифы: нужны, чтобы выдать ключ по ранее созданным счетам
OLD_TARIFFS = {"5m": ("5 Месяцев", 5, 499)}

SUPPORT = "@DmitryBloomberg"


# ============================ БАЗА ============================
os.makedirs(DATA_DIR, exist_ok=True)
db = sqlite3.connect(os.path.join(DATA_DIR, "vpn.db"))
db.row_factory = sqlite3.Row
db.execute("""
CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER NOT NULL,
    tariff TEXT NOT NULL,
    transaction_id TEXT NOT NULL UNIQUE,
    pay_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending / paid / done / canceled
    created_at REAL NOT NULL,
    next_check REAL NOT NULL DEFAULT 0,
    target_expire REAL,
    admin_warned INTEGER NOT NULL DEFAULT 0,
    amount INTEGER)                           -- сумма к оплате с учётом скидки
""")
if "amount" not in [c[1] for c in db.execute("PRAGMA table_info(orders)")]:
    db.execute("ALTER TABLE orders ADD COLUMN amount INTEGER")
db.commit()


def one(sql: str, *args):
    return db.execute(sql, args).fetchone()


def run(sql: str, *args):
    cur = db.execute(sql, args)
    db.commit()
    return cur


def vpn_text() -> str:
    return "Выберите тариф VPN:"


# ============================ API ============================
class APIError(Exception):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


http: Optional[aiohttp.ClientSession] = None
lock = asyncio.Lock()   # выдача ключей строго по очереди


async def request(method: str, url: str, headers: dict, body: Optional[dict] = None):
    try:
        async with http.request(method, url, json=body, headers=headers) as resp:
            if resp.status >= 400:
                raise APIError(f"HTTP {resp.status}: {(await resp.text())[:300]}", resp.status)
            return await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
        raise APIError(f"{type(e).__name__}: {e}") from e


async def platega(method: str, path: str, body: Optional[dict] = None):
    headers = {"X-MerchantId": PLATEGA_MERCHANT_ID, "X-Secret": PLATEGA_SECRET}
    return await request(method, PLATEGA_URL + path, headers, body)


async def panel(method: str, path: str, body: Optional[dict] = None):
    headers = {"Authorization": f"Bearer {REMNAWAVE_TOKEN}",
               # без этих заголовков панель при прямом подключении рвёт соединение
               "X-Forwarded-For": "127.0.0.1", "X-Forwarded-Proto": "https"}
    if REMNAWAVE_COOKIE:
        headers["Cookie"] = REMNAWAVE_COOKIE
    data = await request(method, f"{REMNAWAVE_URL}/api{path}", headers, body)
    return data["response"]


async def panel_user(tg_id: int) -> Optional[dict]:
    try:
        return await panel("GET", f"/users/by-username/tg_{tg_id}")
    except APIError as e:
        if e.status == 404:
            return None
        raise


async def squad_ids() -> list:
    if REMNAWAVE_SQUADS:
        return REMNAWAVE_SQUADS
    data = await panel("GET", "/internal-squads")
    return [s["uuid"] for s in data["internalSquads"]]


def add_months(ts: float, months: int) -> float:
    d = datetime.fromtimestamp(ts, timezone.utc)
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return d.replace(year=year, month=month, day=min(d.day, calendar.monthrange(year, month)[1])).timestamp()


def parse_iso(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def to_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


async def set_expiry(user: dict, ts: float):
    """Ставит подписке новый срок."""
    body = {"expireAt": to_iso(ts), "status": "ACTIVE"}
    if user.get("uuid"):
        body["uuid"] = user["uuid"]
    else:
        body["username"] = user["username"]
    return await panel("PATCH", "/users", body)


async def grant(order) -> dict:
    """Создаёт или продлевает подписку. Повторный вызов для того же заказа срок не удваивает."""
    tg_id = order["tg_id"]
    user = await panel_user(tg_id)
    current = parse_iso(user["expireAt"]) if user else 0
    target = order["target_expire"]
    if not target:
        owed = one("SELECT MAX(target_expire) t FROM orders WHERE tg_id=? AND status='paid'", tg_id)["t"] or 0
        target = add_months(max(time.time(), current, owed), {**OLD_TARIFFS, **TARIFFS}[order["tariff"]][1])
        run("UPDATE orders SET target_expire=? WHERE id=?", target, order["id"])
    body = {"expireAt": to_iso(max(target, current)), "status": "ACTIVE"}
    if user is None:
        body.update(username=f"tg_{tg_id}", description="Куплено в боте или на сайте",
                    trafficLimitStrategy="NO_RESET", activeInternalSquads=await squad_ids())
        if tg_id > 0:
            body["telegramId"] = tg_id
        return await panel("POST", "/users", body)
    if user.get("uuid"):
        body["uuid"] = user["uuid"]
    else:
        body["username"] = user["username"]
    if not user.get("activeInternalSquads"):
        body["activeInternalSquads"] = await squad_ids()
    return await panel("PATCH", "/users", body)


# ============================ КЛАВИАТУРЫ ============================
def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


def btn(text: str, cb: str = None, url: str = None) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=cb, url=url)


def main_kb():
    return kb([btn("🛡 Тарифы VPN", "vpn")], [btn("🔑 Мой ключ", "mykey"), btn("👤 Профиль", "profile")])


def vpn_kb():
    rows = [[btn(f"{name} — {price} ₽", f"tariff:{code}")] for code, (name, _, price) in TARIFFS.items()]
    return kb(*rows, [btn("🔑 Мой ключ", "mykey")], [btn("⬅️ Назад", "home")])


def key_kb(user: dict) -> InlineKeyboardMarkup:
    """Кнопки под выданным ключом: открыть ссылку подписки и главное меню."""
    rows = main_kb().inline_keyboard
    link = user.get("subscriptionUrl") or ""
    # Telegram не примет сообщение с кнопкой без http(s)-ссылки, и ключ не дойдёт
    if link.startswith(("https://", "http://")):
        rows = [[btn("🔗 Открыть подписку", url=link)], *rows]
    return kb(*rows)


def key_text(user: dict, title: str) -> str:
    until = datetime.fromtimestamp(parse_iso(user["expireAt"]), timezone.utc)
    return (f"{title}\n\n"
            f"🔑 <b>Ваш ключ.</b> Нажмите на него один раз — он скопируется:\n"
            f"<code>{html.escape(user['subscriptionUrl'])}</code>\n\n"
            f"📅 Действует до {until:%d.%m.%Y}.\n\n"
            "📲 <b>Как включить VPN</b>\n"
            "Внесите ссылку из буфера обмена в VPN-приложение: INCY или Happ.\n\n"
            "1️⃣ Откройте на телефоне App Store (iPhone) или Google Play (Android).\n"
            "2️⃣ Напишите в поиске <b>Happ</b> или <b>INCY</b> и установите приложение. "
            "Достаточно одного из двух.\n"
            "3️⃣ Вернитесь в этот чат и <b>один раз нажмите на ключ</b> выше. "
            "Так он скопируется (попадёт в буфер обмена).\n"
            "4️⃣ Откройте приложение Happ или INCY.\n"
            "5️⃣ Нажмите <b>➕</b>.\n"
            "6️⃣ Выберите <b>«Вставить из буфера обмена»</b> (в INCY — <b>«Добавить из буфера»</b>). "
            "Если телефон спросит, можно ли вставить, — нажмите <b>«Разрешить»</b>.\n"
            "7️⃣ Выберите любой сервер из списка и нажмите <b>большую кнопку включения</b>.\n"
            "8️⃣ Если телефон спросит про настройки VPN — нажмите <b>«Разрешить»</b>.\n\n"
            "✅ <b>Готово, VPN работает!</b>\n\n"
            f"🆘 Возникли трудности с подключением? Поддержка: {SUPPORT}")


# ============================ ОПЛАТА ============================
async def notify(bot: Bot, chat_id, text: str, markup=None):
    chat_id = accounts.chat_of(int(chat_id))
    if chat_id is None:   # клиент только сайта
        return
    try:
        await bot.send_message(chat_id, text, reply_markup=markup)
    except Exception as e:
        log.warning("не удалось написать %s: %s", chat_id, e)


async def process(bot: Bot, order_id: int) -> str:
    """Проверяет заказ и при успешной оплате выдаёт ключ. Возвращает статус заказа."""
    async with lock:
        order = one("SELECT * FROM orders WHERE id=?", order_id)
        if order["status"] == "pending":
            data = await platega("GET", f"/transaction/{order['transaction_id']}")
            status = str(data.get("status", "")).upper()
            if status == "CONFIRMED":
                run("UPDATE orders SET status='paid' WHERE id=?", order_id)
            elif status in ("CANCELED", "EXPIRED", "FAILED", "CHARGEBACKED") \
                    or time.time() - order["created_at"] > GIVE_UP_AFTER:
                run("UPDATE orders SET status='canceled' WHERE id=?", order_id)
                return "canceled"
            else:
                return "pending"
            order = one("SELECT * FROM orders WHERE id=?", order_id)
        if order["status"] != "paid":
            return order["status"]
        if admin.is_blocked(order["tg_id"]):
            # деньги получены, но VPN заблокированному не включаем: решает админ
            if not order["admin_warned"] and ADMIN_ID:
                run("UPDATE orders SET admin_warned=1 WHERE id=?", order_id)
                await notify(bot, ADMIN_ID, f"⚠️ Заблокированный клиент {order['tg_id']} оплатил заказ {order_id}. "
                                            "Ключ не выдан: разблокируйте его или верните деньги.")
            return "paid"
        try:
            user = await grant(order)
        except Exception as e:
            log.error("выдача ключа, заказ %s: %s", order_id, e)
            if not order["admin_warned"]:
                run("UPDATE orders SET admin_warned=1 WHERE id=?", order_id)
                if ADMIN_ID:
                    await notify(bot, ADMIN_ID, f"⚠️ Заказ {order_id} (клиент {order['tg_id']}) оплачен, но ключ "
                                                f"не выдан: {html.escape(str(e))}\nБот повторит попытку сам.")
                await notify(bot, order["tg_id"], "Оплата получена ✅ Ключ пришлём чуть позже.")
            return "paid"
        run("UPDATE orders SET status='done' WHERE id=?", order_id)
        mail.queue(order["tg_id"])   # письмо уйдёт из фонового цикла и повторится при ошибке
    await notify(bot, order["tg_id"], key_text(user, "✅ Оплата получена!"), key_kb(user))
    if not accounts.by_cid(order["tg_id"]):   # купил в боте без аккаунта: почты у нас нет
        await notify(bot, order["tg_id"], "📧 Чтобы ключ пришёл и на почту, зарегистрируйтесь или войдите.",
                     kb([btn("📝 Регистрация", "auth:register"), btn("🔐 Войти", "auth:login")]))
    name, _, price = {**OLD_TARIFFS, **TARIFFS}[order["tariff"]]
    price = price if order["amount"] is None else order["amount"]
    if ADMIN_ID:
        await notify(bot, ADMIN_ID, f"💰 Оплата VPN: {name}, {price} ₽, клиент {order['tg_id']}")
    return "done"


async def check_payments(bot: Bot):
    now = time.time()
    rows = db.execute("SELECT * FROM orders WHERE status IN ('pending','paid') AND next_check<=?", (now,)).fetchall()
    for o in rows:
        delay = CHECK_EVERY if now - o["created_at"] < 1800 else SLOW_CHECK_EVERY
        run("UPDATE orders SET next_check=? WHERE id=?", now + delay, o["id"])
        try:
            await process(bot, o["id"])
        except Exception as e:
            log.warning("проверка заказа %s: %s", o["id"], e)


async def mail_loop(bot: Bot):
    while True:
        try:
            await mail.send_pending(bot)
        except Exception:
            log.exception("mail loop")
        await asyncio.sleep(CHECK_EVERY)


async def payment_loop(bot: Bot):
    while True:
        try:
            await check_payments(bot)
        except Exception:
            log.exception("payment loop")
        await asyncio.sleep(CHECK_EVERY)


# ============================ ОБРАБОТЧИКИ ============================
router = Router()
router.message.filter(F.chat.type == "private")


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(WELCOME, reply_markup=main_kb())


async def show(callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup):
    try:
        await callback.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            await callback.message.answer(text, reply_markup=markup)


@router.callback_query(F.data == "vpn")
async def show_vpn(callback: CallbackQuery):
    await callback.answer()
    await show(callback, vpn_text(), vpn_kb())


class Promo(StatesGroup):
    code = State()


def tariff_screen(code: str, promo_code: str = ""):
    """Экран тарифа: цена (с учётом промокода) и кнопки покупки."""
    name, _, price = TARIFFS[code]
    percent = promo.percent_of(db, promo_code) if promo_code else 0
    total = promo.discounted(price, percent)
    text = f"Тариф: {name} — <b>{price} рублей</b>."
    pay_data = f"pay:{code}"
    if percent:
        text = (f"Тариф: {name} — <s>{price}</s> <b>{total} рублей</b>.\n"
                f"🎟 Промокод {promo_code}: скидка {percent}%.")
        pay_data += f":{promo_code}"
    return text, kb([btn(f"💳 Перейти к оплате — {total} ₽", pay_data)],
                    [btn("🎟 Ввести промокод", f"promo:{code}")],
                    [btn("⬅️ Назад", "vpn")])


@router.callback_query(F.data.startswith("tariff:"))
async def choose_tariff(callback: CallbackQuery):
    await callback.answer()
    code = callback.data.split(":", 1)[1]
    if code in TARIFFS:
        await show(callback, *tariff_screen(code))


@router.callback_query(F.data.startswith("promo:"))
async def ask_promo(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    code = callback.data.split(":", 1)[1]
    if code not in TARIFFS:
        return
    await state.set_state(Promo.code)
    await state.update_data(tariff=code)
    await show(callback, "🎟 Отправьте промокод сообщением.", kb([btn("✖️ Отмена", f"tariff:{code}")]))


@router.message(Promo.code, F.text)
async def got_promo(message: Message, state: FSMContext):
    code = (await state.get_data())["tariff"]
    promo_code = promo.normalize(message.text)
    if not promo.percent_of(db, promo_code):
        await message.answer("Такого промокода нет. Отправьте другой.",
                             reply_markup=kb([btn("✖️ Отмена", f"tariff:{code}")]))
        return
    await state.clear()
    text, markup = tariff_screen(code, promo_code)
    await message.answer(text, reply_markup=markup)


async def client_id(callback: CallbackQuery) -> Optional[int]:
    """ID клиента для покупок и ключа; None — сначала нужно войти (или доступ закрыт)."""
    cid = accounts.cid_of(callback.from_user.id)
    if cid is None:
        await callback.message.answer("Ваша подписка привязана к аккаунту. Войдите в него.",
                                      reply_markup=kb([btn("🔐 Войти", "auth:login")]))
    elif admin.is_blocked(cid):
        await callback.message.answer(f"Доступ ограничен. Поддержка: {SUPPORT}")
        return None
    return cid


async def get_order(bot: Bot, uid: int, code: str, amount: int, return_url: str = None):
    """Возвращает неоплаченный счёт на ту же сумму или создаёт новый. None — ошибка Platega."""
    # повторное нажатие в течение 10 минут не плодит новые счета
    order = one("SELECT * FROM orders WHERE tg_id=? AND tariff=? AND amount=? AND status='pending' "
                "AND created_at>?", uid, code, amount, time.time() - 600)
    if order:
        return order
    try:
        back = return_url or f"https://t.me/{(await bot.me()).username}"
        data = await platega("POST", "/v2/transaction/process", {
            "paymentDetails": {"amount": amount, "currency": "RUB"},
            "description": f"VPN, {TARIFFS[code][0]}",
            "return": back, "failedUrl": back,
            "payload": f"{uid}:{code}",
            "metadata": {"userId": str(uid)},
        })
        tx, url = data["transactionId"], data.get("url") or data["redirect"]
    except (APIError, KeyError) as e:
        log.error("создание платежа: %s", e)
        return None
    cur = run("INSERT INTO orders(tg_id,tariff,transaction_id,pay_url,created_at,amount) VALUES(?,?,?,?,?,?)",
              uid, code, tx, url, time.time(), amount)
    return one("SELECT * FROM orders WHERE id=?", cur.lastrowid)


def pay_kb(order):
    return kb([btn("💳 Оплатить", url=order["pay_url"])],
              [btn("🔄 Проверить оплату", f"check:{order['id']}")],
              [btn("⬅️ Назад", "vpn")])


@router.callback_query(F.data.startswith("pay:"))
async def pay(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    _, code, *rest = callback.data.split(":")
    if code not in TARIFFS:
        return
    cid = await client_id(callback)
    if cid is None:
        return
    name, _, price = TARIFFS[code]
    if rest:
        percent = promo.percent_of(db, rest[0])
        if not percent:   # промокод удалили, пока клиент не нажал «Оплатить»
            await callback.message.answer("Промокод больше не действует.")
            await show(callback, *tariff_screen(code))
            return
        price = promo.discounted(price, percent)
    order = await get_order(bot, cid, code, price)
    if not order:
        await callback.message.answer("Не получилось создать платёж. Попробуйте позже.")
        return
    await show(callback, f"Тариф: {name} — <b>{price} рублей</b>.\n\n"
                         "После оплаты ключ придёт сюда автоматически.", pay_kb(order))


@router.callback_query(F.data.startswith("check:"))
async def check_one(callback: CallbackQuery, bot: Bot):
    order = one("SELECT * FROM orders WHERE id=? AND tg_id=?",
                callback.data.split(":", 1)[1], accounts.cid_of(callback.from_user.id))
    if not order:
        await callback.answer("Заказ не найден", show_alert=True)
        return
    await callback.answer("Проверяю…")
    try:
        status = await process(bot, order["id"])
    except APIError as e:
        log.warning("проверка: %s", e)
        await callback.message.answer("Не удалось проверить оплату. Бот повторит проверку сам.")
        return
    texts = {
        "pending": "Оплата пока не поступила. Как только поступит, ключ придёт сам.",
        "paid": "Оплата получена, готовим ключ. Он придёт сюда.",
        "canceled": "Платёж отменён или истёк. Выберите тариф ещё раз.",
        "done": "Заказ уже выполнен: ключ есть в разделе «Мой ключ».",
    }
    await callback.message.answer(texts[status])


@router.callback_query(F.data == "mykey")
async def my_key(callback: CallbackQuery):
    await callback.answer()
    cid = await client_id(callback)
    if cid is None:
        return
    try:
        user = await panel_user(cid)
    except APIError as e:
        log.warning("мой ключ: %s", e)
        await callback.message.answer("Не получилось получить ключ. Попробуйте позже.")
        return
    if not user or parse_iso(user["expireAt"]) < time.time():
        await callback.message.answer("У вас нет активной подписки. Выберите тариф.", reply_markup=vpn_kb())
        return
    await callback.message.answer(key_text(user, "🔑 Ваша подписка"), reply_markup=key_kb(user))


@router.callback_query(F.data == "home")
async def show_home(callback: CallbackQuery):
    await callback.answer()
    await show(callback, WELCOME, main_kb())


@router.callback_query()
async def old_button(callback: CallbackQuery):
    await show_home(callback)


@router.message()
async def fallback(message: Message):
    await message.answer(WELCOME, reply_markup=main_kb())


async def main():
    global http
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    missing = [n for n in ("BOT_TOKEN", "PLATEGA_MERCHANT_ID", "PLATEGA_SECRET",
                           "REMNAWAVE_URL", "REMNAWAVE_TOKEN") if not os.environ.get(n)]
    if missing:
        raise SystemExit("Не заданы: " + ", ".join(missing))
    http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    me = sys.modules[__name__]
    accounts.init(me)   # раньше admin.setup: он может восстанавливать аккаунты из файла
    mail.init(me)
    profile_menu.setup(me)
    admin.setup(me)
    gate = admin.Gatekeeper()
    dp.message.outer_middleware(gate)
    dp.callback_query.outer_middleware(gate)
    dp.include_router(admin.router)   # раньше основного: там обработчики «на всё остальное»
    dp.include_router(profile_menu.router)
    dp.include_router(router)
    try:
        await bot.set_my_commands([BotCommand(command="start", description="Главное меню"),
                                   BotCommand(command="profile", description="Профиль и вход")])
    except Exception as e:
        log.warning("set_my_commands: %s", e)
    await bot.delete_webhook()
    await site_web.start(sys.modules[__name__], bot)
    tasks = [asyncio.create_task(payment_loop(bot)), asyncio.create_task(mail_loop(bot)),
             asyncio.create_task(admin.backup_loop(bot))]
    log.info("✅ Бот запущен")
    try:
        await dp.start_polling(bot)
    finally:
        for task in tasks:
            task.cancel()
        await http.close()


if __name__ == "__main__":
    asyncio.run(main())