"""Промокоды: проверка, расчёт скидки, создание и удаление."""
import re
import time

CODE = re.compile(r"[A-ZА-ЯЁ0-9_-]{3,20}")
RULES = "Код — от 3 до 20 букв, цифр, «_» или «-», скидка — от 1 до 99%."


def normalize(text) -> str:
    return str(text or "").strip().upper()


def percent_of(db, code) -> int:
    """Скидка по коду в процентах; 0 — такого промокода нет."""
    row = db.execute("SELECT percent FROM promocodes WHERE code=?", (normalize(code),)).fetchone()
    return row[0] if row else 0


def discounted(price: int, percent: int) -> int:
    """Цена со скидкой в целых рублях (половина округляется вверх), не меньше 1 ₽."""
    return max(1, (price * (100 - percent) + 50) // 100)


def create(db, code, percent, admin_id: int) -> str:
    """Создаёт промокод или меняет скидку существующего. ValueError — неверные данные."""
    code, percent = normalize(code), str(percent).strip().rstrip("%")
    if not CODE.fullmatch(code) or not percent.isdecimal() or not 1 <= int(percent) <= 99:
        raise ValueError(RULES)
    with db:
        db.execute("INSERT OR REPLACE INTO promocodes VALUES(?,?,?,?)",
                   (code, int(percent), admin_id, time.time()))
    return code


def delete(db, code):
    with db:
        db.execute("DELETE FROM promocodes WHERE code=?", (normalize(code),))


def all_codes(db) -> list:
    return db.execute("SELECT code, percent FROM promocodes ORDER BY created_at DESC").fetchall()
