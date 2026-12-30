"""Бот: регистрация, вход и меню профиля."""
import html
import time

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

core = None
router = Router()
router.message.filter(F.chat.type == "private")
attempts = {}


class Auth(StatesGroup):
    email = State()
    password = State()


def setup(core_module):
    global core
    core = core_module


def screen(tg_id: int):
    acc = core.accounts.by_tg(tg_id)
    b = core.btn
    if not acc:
        return ("👤 <b>Профиль</b>\n\nВы не вошли в аккаунт. Аккаунт общий с сайтом: "
                "одна почта, одна подписка и один ключ.",
                core.kb([b("🔐 Войти", "auth:login"), b("📝 Регистрация", "auth:register")],
                        [b("⬅️ Назад", "home")]))
    return None


async def profile(tg_id: int):
    guest = screen(tg_id)
    if guest:
        return guest
    acc, b = core.accounts.by_tg(tg_id), core.btn
    try:
        sub = await core.panel_user(acc["cid"])
        if sub and core.parse_iso(sub["expireAt"]) > time.time() and sub["status"] == "ACTIVE":
            status = f"✅ активна до {core.admin.day(core.parse_iso(sub['expireAt']))}"
        else:
            status = "нет активной"
    except core.APIError:
        status = "неизвестно (панель не ответила)"
    paid = core.one("SELECT COUNT(*) n FROM orders WHERE tg_id=? AND status='done'", acc["cid"])["n"]
    rows = [[b("🔑 Мой ключ", "mykey"), b("💳 Купить / продлить", "vpn")]]
    if core.PUBLIC_URL.startswith("https://"):
        rows.append([b("🌐 Кабинет на сайте", url=core.PUBLIC_URL + "/cabinet")])
    rows.append([b("🚪 Выйти из аккаунта", "auth:logout")])
    rows.append([b("⬅️ Назад", "home")])
    return (f"👤 <b>Профиль</b>\n\n📧 {html.escape(acc['email'])}\n🔐 Подписка: {status}\n"
            f"🧾 Оплаченных заказов: {paid}\n\n🆘 Поддержка: {core.SUPPORT}", core.kb(*rows))


@router.callback_query(F.data == "profile")
async def show_profile(callback: CallbackQuery):
    await callback.answer()
    await core.show(callback, *await profile(callback.from_user.id))


@router.message(Command("profile"))
async def cmd_profile(message: Message):
    text, markup = await profile(message.from_user.id)
    await message.answer(text, reply_markup=markup)


def cancel_kb():
    return core.kb([core.btn("✖️ Отмена", "profile")])


@router.callback_query(F.data.in_({"auth:login", "auth:register"}))
async def start_auth(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    mode = callback.data.split(":")[1]
    await state.set_state(Auth.email)
    await state.update_data(mode=mode)
    title = "Вход" if mode == "login" else "Регистрация"
    await core.show(callback, f"<b>{title}</b>\n\nОтправьте вашу почту.", cancel_kb())


@router.callback_query(F.data == "auth:logout")
async def logout(callback: CallbackQuery):
    await callback.answer("Вы вышли из аккаунта")
    core.accounts.logout_tg(callback.from_user.id)
    await core.show(callback, *await profile(callback.from_user.id))


@router.message(Auth.email, F.text)
async def got_email(message: Message, state: FSMContext):
    email = core.accounts.normalize(message.text)
    mode = (await state.get_data())["mode"]
    if not core.accounts.valid_email(email):
        await message.answer("Это не похоже на почту. Отправьте ещё раз.", reply_markup=cancel_kb())
        return
    exists = core.accounts.by_email(email) is not None
    if mode == "register" and exists or mode == "login" and not exists:
        await state.clear()
        other = "login" if exists else "register"
        await message.answer(core.accounts.EXISTS if exists else core.accounts.NOT_FOUND,
                             reply_markup=core.kb(
                                 [core.btn("🔐 Войти" if exists else "📝 Регистрация", f"auth:{other}")],
                                 [core.btn("⬅️ Назад", "profile")]))
        return
    await state.update_data(email=email)
    await state.set_state(Auth.password)
    ask = "Придумайте пароль (от 8 символов)." if mode == "register" else "Отправьте пароль."
    await message.answer(f"{ask}\nСообщение с паролем я сразу удалю.", reply_markup=cancel_kb())


@router.message(Auth.password, F.text)
async def got_password(message: Message, state: FSMContext):
    uid, password = message.from_user.id, message.text
    try:
        await message.delete()   # пароль не должен оставаться в чате
    except Exception as e:
        core.log.warning("не удалось удалить сообщение с паролем: %s", e)
    recent = [t for t in attempts.get(uid, []) if t > time.time() - 600]
    if len(recent) >= 10:
        await state.clear()
        await message.answer("Слишком много попыток. Подождите 10 минут.", reply_markup=core.main_kb())
        return
    attempts[uid] = recent + [time.time()]
    data = await state.get_data()
    accounts, note = core.accounts, ""
    try:
        if data["mode"] == "register":
            accounts.register(data["email"], password, uid)
        else:
            acc = accounts.check(data["email"], password)
            note = await accounts.link(acc["id"], uid)
    except accounts.AccountError as e:
        if str(e) == accounts.EXISTS:
            await state.clear()
        await message.answer(f"{e}\nОтправьте пароль ещё раз или нажмите «Отмена»."
                             if str(e) in (accounts.WRONG, accounts.BAD_PASSWORD) else str(e),
                             reply_markup=cancel_kb())
        return
    await state.clear()
    # ключ мог быть куплен до того, как у клиента появилась почта
    await core.mail.queue_if_active(accounts.cid_of(uid))
    text, markup = await profile(uid)
    head = "✅ Аккаунт создан." if data["mode"] == "register" else "✅ Вы вошли."
    await message.answer(f"{head} {note}\n\n{text}", reply_markup=markup)
