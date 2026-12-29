"""
Единые аккаунты сайта и бота: почта + пароль.

У аккаунта один «ID клиента» (cid): под ним лежат заказы и подписка в панели (tg_<cid>).
  • регистрация на сайте  — cid отрицательный (-id аккаунта);
  • регистрация в боте    — cid равен Telegram ID, прежняя подписка остаётся с клиентом.
При входе в боте в аккаунт с сайта две подписки объединяются в одну.
"""
import asyncio
import hashlib
import hmac
import re
import secrets
import time

core = None

EXISTS = "Пользователь с данной почтой уже зарегистрирован. Выберите «Вход»."
NOT_FOUND = "Аккаунт с такой почтой не найден. Выберите «Регистрация»."
WRONG = "Неверный пароль"
BAD_EMAIL = "Проверьте адрес почты"
BAD_PASSWORD = "Пароль должен быть от 8 до 128 символов"


class AccountError(Exception):
    pass


def init(core_module):
    global core
    core = core_module
    init_tables(core.db)


def init_tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS web_users(id INTEGER PRIMARY KEY AUTOINCREMENT,"
               "email TEXT UNIQUE, salt BLOB, hash BLOB)")
    cols = [c[1] for c in db.execute("PRAGMA table_info(web_users)")]
    for name, kind in (("tg_id", "INTEGER"), ("cid", "INTEGER"), ("created_at", "REAL")):
        if name not in cols:
            db.execute(f"ALTER TABLE web_users ADD COLUMN {name} {kind}")
    db.execute("UPDATE web_users SET cid=-id WHERE cid IS NULL")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS web_users_tg ON web_users(tg_id)")
    db.execute("CREATE TABLE IF NOT EXISTS web_sessions(token TEXT PRIMARY KEY,user_id INTEGER,created_at REAL)")
    db.commit()


# ---------- поиск ----------
def by_id(uid):
    return core.one("SELECT * FROM web_users WHERE id=?", uid)


def by_email(email):
    return core.one("SELECT * FROM web_users WHERE email=?", normalize(email))


def by_tg(tg_id):
    return core.one("SELECT * FROM web_users WHERE tg_id=?", tg_id)


def by_cid(cid):
    return core.one("SELECT * FROM web_users WHERE cid=?", cid)


def cid_of(tg_id):
    """ID клиента для пользователя Telegram. None — его подписка принадлежит аккаунту,
    из которого он вышел: нужно войти снова."""
    acc = by_tg(tg_id)
    if acc:
        return acc["cid"]
    return None if by_cid(tg_id) else tg_id


def chat_of(cid):
    """Куда писать в Telegram клиенту. None — писать некуда (клиент только сайта)."""
    acc = by_cid(cid)
    if acc and acc["tg_id"]:
        return acc["tg_id"]
    return cid if cid > 0 else None


def ids_of(any_id):
    """Все ID одного человека: для проверки блокировки."""
    ids = {any_id}
    for acc in (by_cid(any_id), by_tg(any_id)):
        if acc:
            ids.update(x for x in (acc["cid"], acc["tg_id"]) if x)
    return ids


# ---------- пароли ----------
def normalize(email):
    return str(email or "").strip().lower()


def valid_email(email):
    return len(email) <= 254 and re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", email) is not None


def hashed(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def register(email, password, tg_id=None):
    email = normalize(email)
    if not valid_email(email):
        raise AccountError(BAD_EMAIL)
    if not 8 <= len(password) <= 128:
        raise AccountError(BAD_PASSWORD)
    if by_email(email):
        raise AccountError(EXISTS)
    salt = secrets.token_bytes(16)
    uid = core.run("INSERT INTO web_users(email,salt,hash,created_at) VALUES(?,?,?,?)",
                   email, salt, hashed(password, salt), time.time()).lastrowid
    cid = -uid
    if tg_id:
        if not by_cid(tg_id):
            cid = tg_id
        core.run("UPDATE web_users SET tg_id=NULL WHERE tg_id=?", tg_id)
    core.run("UPDATE web_users SET cid=?, tg_id=? WHERE id=?", cid, tg_id, uid)
    return by_id(uid)


def check(email, password):
    acc = by_email(email)
    if not acc:
        raise AccountError(NOT_FOUND)
    if len(password) > 128 or not hmac.compare_digest(acc["hash"], hashed(password, acc["salt"])):
        raise AccountError(WRONG)
    return acc


def change_password(acc, old, new):
    check(acc["email"], old)
    if not 8 <= len(new) <= 128:
        raise AccountError(BAD_PASSWORD)
    salt = secrets.token_bytes(16)
    core.run("UPDATE web_users SET salt=?, hash=? WHERE id=?", salt, hashed(new, salt), acc["id"])


def logout_tg(tg_id):
    core.run("UPDATE web_users SET tg_id=NULL WHERE tg_id=?", tg_id)


# ---------- связь с Telegram ----------
def _left(user):
    return max(0, core.parse_iso(user["expireAt"]) - time.time()) if user else 0


def _move(old, new):
    core.run("UPDATE orders SET tg_id=? WHERE tg_id=?", new, old)


async def link(uid, tg_id):
    """Привязывает Telegram к аккаунту и объединяет подписки. Возвращает пометку клиенту.
    Срок обеих подписок складывается; остаётся один ключ."""
    async with core.lock:
        acc = by_id(uid)
        site = acc["cid"]
        owner = by_cid(tg_id)
        own = tg_id if not owner or owner["id"] == uid else None
        if core.admin.is_blocked(site) or (own and core.admin.is_blocked(own)):
            raise AccountError(f"Аккаунт заблокирован. Поддержка: {core.SUPPORT}")
        keep, drop, note, disable = site, None, "", None
        if own and own != site:
            try:
                a, t = await core.panel_user(site), await core.panel_user(own)
                if not _left(t):
                    drop = own
                elif not _left(a):
                    keep, drop = own, site
                else:
                    keep, drop = (own, site) if _left(t) > _left(a) else (site, own)
                    main, extra = (t, a) if keep == own else (a, t)
                    await core.set_expiry(main, core.parse_iso(main["expireAt"]) + _left(extra))
                    disable = drop
                    note = ("Две подписки объединены, их сроки сложены. Действует только ключ из раздела "
                            "«Мой ключ» — замените его в приложении.")
            except core.APIError as e:
                core.log.warning("объединение %s и %s: %s", site, own, e)
                raise AccountError("Панель не отвечает. Попробуйте войти чуть позже.")
        core.run("UPDATE web_users SET tg_id=NULL WHERE tg_id=?", tg_id)
        core.run("UPDATE web_users SET tg_id=?, cid=? WHERE id=?", tg_id, keep, uid)
        if drop is not None:
            _move(drop, keep)
        if disable is not None:
            await core.admin.set_panel_access(disable, False)
        return note
