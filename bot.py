import asyncio
import os
import sqlite3
import random
import time

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message

TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = 8980410327

if not TOKEN:
    raise RuntimeError("Не указан BOT_TOKEN")

bot = Bot(token=TOKEN)
router = Router()

DB = sqlite3.connect("vertex.db")
DB.row_factory = sqlite3.Row
DB.execute("PRAGMA foreign_keys = ON")

DB.executescript("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    name TEXT,
    balance INTEGER DEFAULT 10000,
    bank INTEGER DEFAULT 0,
    role TEXT DEFAULT 'player',
    warnings INTEGER DEFAULT 0,
    banned INTEGER DEFAULT 0,
    organization TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT,
    amount INTEGER,
    created INTEGER
);

CREATE TABLE IF NOT EXISTS casino (
    user_id INTEGER PRIMARY KEY,
    games INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0,
    profit INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS government (
    id INTEGER PRIMARY KEY,
    president_id INTEGER DEFAULT 0,
    budget INTEGER DEFAULT 0,
    tax INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS laws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT
);

CREATE TABLE IF NOT EXISTS organizations (
    name TEXT PRIMARY KEY,
    leader_id INTEGER
);

CREATE TABLE IF NOT EXISTS fines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    reason TEXT,
    paid INTEGER DEFAULT 0
);
""")

DB.execute("INSERT OR IGNORE INTO government (id) VALUES (1)")
DB.commit()


def get_user(user_id):
    return DB.execute(
        "SELECT * FROM users WHERE user_id = ?",
        (user_id,)
    ).fetchone()


def register(message):
    user = message.from_user

    DB.execute("""
        INSERT OR IGNORE INTO users
        (user_id, username, name, role)
        VALUES (?, ?, ?, ?)
    """, (
        user.id,
        user.username,
        user.first_name or "Игрок",
        "owner" if user.id == OWNER_ID else "player"
    ))

    DB.execute("""
        UPDATE users SET username = ?, name = ?
        WHERE user_id = ?
    """, (user.username, user.first_name or "Игрок", user.id))

    DB.commit()
    return get_user(user.id)


def money(amount):
    return f"{amount:,}".replace(",", " ") + " zł"


def is_admin(user_id):
    user = get_user(user_id)
    return bool(user and user["role"] in ("owner", "admin", "creator"))


def is_owner(user_id):
    return user_id == OWNER_ID


def log_transaction(user_id, action, amount):
    DB.execute("""
        INSERT INTO transactions (user_id, action, amount, created)
        VALUES (?, ?, ?, ?)
    """, (user_id, action, amount, int(time.time())))
    DB.commit()


async def get_target(message, value=None):
    if message.reply_to_message:
        return message.reply_to_message.from_user.id

    if value:
        value = value.strip().replace("@", "")
        if value.isdigit():
            return int(value)

        user = DB.execute(
            "SELECT user_id FROM users WHERE LOWER(username) = LOWER(?)",
            (value,)
        ).fetchone()

        if user:
            return user["user_id"]

    return None


async def deny(message):
    await message.answer("Недостаточно прав.")

    @router.message(Command("start"))
async def start(message: Message):
    u = register(message)
    await message.answer(
        "VERTEX RP\n\n"
        f"Добро пожаловать, {u['name']}!\n\n"
        "Ты зарегистрирован в экономике Польши.\n"
        f"Твой баланс: {money(u['balance'])}\n\n"
        "Напиши /help, чтобы увидеть команды."
    )


@router.message(Command("help"))
async def help_command(message: Message):
    register(message)
    await message.answer(
        "VERTEX RP — КОМАНДЫ\n\n"
        "ОСНОВНЫЕ:\n"
        "/start /profile /balance\n"
        "/pay /top /history\n\n"
        "КАЗИНО:\n"
        "/casino /slots /casinostats /casinotop\n\n"
        "ГОСУДАРСТВО:\n"
        "/president /setpresident /removepresident\n"
        "/budget /tax /laws /lawadd /lawremove\n\n"
        "КАЗНА:\n"
        "/treasury /treasurydeposit\n"
        "/treasurywithdraw /treasurystats\n\n"
        "ОРГАНИЗАЦИИ:\n"
        "/orgs /orgcreate /orgdelete /orgjoin\n"
        "/orgleave /orgmembers /orgleader\n\n"
        "ШТРАФЫ:\n"
        "/fine /fines /payfine\n\n"
        "АДМИНИСТРАЦИЯ:\n"
        "/give /take /warn /unwarn\n"
        "/ban /unban /setadmin /removeadmin\n"
        "/setcreator /removecreator /admins /stats"
    )


@router.message(Command("profile"))
async def profile(message: Message):
    u = register(message)
    await message.answer(
        f"ПРОФИЛЬ VERTEX RP\n\n"
        f"Имя: {u['name']}\n"
        f"ID: {u['user_id']}\n"
        f"Роль: {u['role']}\n"
        f"Наличные: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}\n"
        f"Организация: {u['organization'] or 'Нет'}"
    )


@router.message(Command("balance"))
async def balance(message: Message):
    u = register(message)
    await message.answer(
        f"Наличные: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}"
    )


@router.message(Command("pay"))
async def pay(message: Message):
    register(message)
    parts = (message.text or "").split()

    target = await get_target(
        message,
        parts[1] if len(parts) > 1 and not message.reply_to_message else None
    )

    amount_index = 1 if message.reply_to_message else 2

    if not target or len(parts) <= amount_index:
        await message.answer("Использование: /pay ID сумма\nИли ответь на сообщение: /pay сумма")
        return

    try:
        amount = int(parts[amount_index])
    except ValueError:
        await message.answer("Укажи правильную сумму.")
        return

    sender = get_user(message.from_user.id)
    receiver = get_user(target)

    if not receiver or amount <= 0 or sender["balance"] < amount:
        await message.answer("Игрок не найден или недостаточно денег.")
        return

    if target == message.from_user.id:
        await message.answer("Нельзя переводить самому себе.")
        return

    DB.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, message.from_user.id))
    DB.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, target))
    DB.commit()

    log_transaction(message.from_user.id, "Перевод", -amount)
    log_transaction(target, "Получение перевода", amount)

    await message.answer(f"Перевод выполнен: {money(amount)}.")


@router.message(Command("top"))
async def top(message: Message):
    register(message)
    rows = DB.execute(
        "SELECT name, balance FROM users ORDER BY balance DESC LIMIT 10"
    ).fetchall()

    text = "ТОП ИГРОКОВ\n\n"
    for i, u in enumerate(rows, 1):
        text += f"{i}. {u['name']} — {money(u['balance'])}\n"

    await message.answer(text)


@router.message(Command("history"))
async def history(message: Message):
    register(message)
    rows = DB.execute(
        "SELECT action, amount FROM transactions WHERE user_id = ? ORDER BY id DESC LIMIT 10",
        (message.from_user.id,)
    ).fetchall()

    if not rows:
        await message.answer("История операций пуста.")
        return

    text = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"
    for row in rows:
        text += f"{row['action']}: {money(row['amount'])}\n"

    await message.answer(text)

@router.message(Command("deposit"))
async def deposit(message: Message):
    u = register(message)
    parts = (message.text or "").split()

    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /deposit сумма")
        return

    amount = int(parts[1])

    if amount <= 0 or u["balance"] < amount:
        await message.answer("Недостаточно наличных.")
        return

    DB.execute(
        "UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?",
        (amount, amount, message.from_user.id)
    )
    DB.commit()
    log_transaction(message.from_user.id, "Пополнение банка", amount)
    await message.answer(f"В банк внесено {money(amount)}.")


@router.message(Command("withdraw"))
async def withdraw(message: Message):
    u = register(message)
    parts = (message.text or "").split()

    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /withdraw сумма")
        return

    amount = int(parts[1])

    if amount <= 0 or u["bank"] < amount:
        await message.answer("Недостаточно денег в банке.")
        return

    DB.execute(
        "UPDATE users SET bank = bank - ?, balance = balance + ? WHERE user_id = ?",
        (amount, amount, message.from_user.id)
    )
    DB.commit()
    log_transaction(message.from_user.id, "Снятие из банка", amount)
    await message.answer(f"Получено наличными: {money(amount)}.")


@router.message(Command("casino"))
async def casino(message: Message):
    u = register(message)
    parts = (message.text or "").split()

    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /casino ставка")
        return

    bet = int(parts[1])

    if bet <= 0 or u["balance"] < bet:
        await message.answer("Недостаточно денег или неверная ставка.")
        return

    win = random.choice([True, False])

    if win:
        change = bet
        result = "Ты выиграл!"
    else:
        change = -bet
        result = "Ты проиграл."

    DB.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (change, message.from_user.id)
    )

    DB.execute("""
        INSERT INTO casino (user_id, games, wins, losses, profit)
        VALUES (?, 1, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
        games = games + 1,
        wins = wins + excluded.wins,
        losses = losses + excluded.losses,
        profit = profit + excluded.profit
    """, (
        message.from_user.id,
        int(win),
        int(not win),
        change
    ))

    DB.commit()
    log_transaction(message.from_user.id, "Казино", change)

    await message.answer(
        f"{result}\n"
        f"Изменение баланса: {money(change)}\n"
        f"Баланс: {money(get_user(message.from_user.id)['balance'])}"
    )


@router.message(Command("slots"))
async def slots(message: Message):
    u = register(message)
    parts = (message.text or "").split()

    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /slots ставка")
        return

    bet = int(parts[1])

    if bet <= 0 or u["balance"] < bet:
        await message.answer("Недостаточно денег или неверная ставка.")
        return

    symbols = ["7", "BAR", "CHERRY", "LEMON"]
    result = [random.choice(symbols) for _ in range(3)]

    if result[0] == result[1] == result[2]:
        change = bet * 5
        text = "ДЖЕКПОТ! Три одинаковых символа!"
    elif result[0] == result[1] or result[1] == result[2] or result[0] == result[2]:
        change = bet
        text = "Два символа совпали! Ты выиграл."
    else:
        change = -bet
        text = "Не повезло. Ты проиграл."

    DB.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (change, message.from_user.id)
    )

    DB.execute("""
        INSERT INTO casino (user_id, games, wins, losses, profit)
        VALUES (?, 1, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
        games = games + 1,
        wins = wins + excluded.wins,
        losses = losses + excluded.losses,
        profit = profit + excluded.profit
    """, (
        message.from_user.id,
        int(change > 0),
        int(change <= 0),
        change
    ))

    DB.commit()
    log_transaction(message.from_user.id, "Игровые автоматы", change)

    await message.answer(
        f"🎰 {' | '.join(result)}\n\n"
        f"{text}\n"
        f"Изменение: {money(change)}\n"
        f"Баланс: {money(get_user(message.from_user.id)['balance'])}"
    )


@router.message(Command("casinostats"))
async def casinostats(message: Message):
    register(message)
    row = DB.execute(
        "SELECT * FROM casino WHERE user_id = ?",
        (message.from_user.id,)
    ).fetchone()

    if not row:
        await message.answer("Ты ещё не играл в казино.")
        return

    await message.answer(
        f"СТАТИСТИКА КАЗИНО\n\n"
        f"Игр: {row['games']}\n"
        f"Побед: {row['wins']}\n"
        f"Поражений: {row['losses']}\n"
        f"Прибыль: {money(row['profit'])}"
    )


@router.message(Command("casinotop"))
async def casinotop(message: Message):
    register(message)
    rows = DB.execute("""
        SELECT users.name, casino.profit
        FROM casino JOIN users ON users.user_id = casino.user_id
        ORDER BY casino.profit DESC LIMIT 10
    """).fetchall()

    text = "ТОП КАЗИНО\n\n"
    for i, row in enumerate(rows, 1):
        text += f"{i}. {row['name']} — {money(row['profit'])}\n"

    await message.answer(text)

@router.message(Command("president"))
async def president(message: Message):
    register(message)
    pid = DB.execute(
        "SELECT president_id FROM government WHERE id = 1"
    ).fetchone()["president_id"]

    if not pid:
        await message.answer("Президент пока не назначен.")
        return

    u = get_user(pid)
    await message.answer(
        f"Президент Польши: {u['name'] if u else pid}\nID: {pid}"
    )


@router.message(Command("setpresident"))
async def setpresident(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(
        message,
        parts[1] if len(parts) > 1 and not message.reply_to_message else None
    )

    if not target or not get_user(target):
        await message.answer("Игрок не найден. Он должен сначала написать /start.")
        return

    DB.execute(
        "UPDATE government SET president_id = ? WHERE id = 1",
        (target,)
    )
    DB.commit()
    await message.answer("Президент назначен.")


@router.message(Command("removepresident"))
async def removepresident(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    DB.execute("UPDATE government SET president_id = 0 WHERE id = 1")
    DB.commit()
    await message.answer("Президент снят.")


@router.message(Command("budget"))
async def budget(message: Message):
    register(message)
    row = DB.execute(
        "SELECT budget FROM government WHERE id = 1"
    ).fetchone()
    await message.answer(f"Бюджет государства: {money(row['budget'])}")


@router.message(Command("tax"))
async def tax(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /tax число")
        return

    value = int(parts[1])
    if not 0 <= value <= 100:
        await message.answer("Налог должен быть от 0 до 100%.")
        return

    DB.execute("UPDATE government SET tax = ? WHERE id = 1", (value,))
    DB.commit()
    await message.answer(f"Налог установлен: {value}%.")


@router.message(Command("laws"))
async def laws(message: Message):
    register(message)
    rows = DB.execute("SELECT * FROM laws ORDER BY id").fetchall()

    if not rows:
        await message.answer("Законов пока нет.")
        return

    text = "ЗАКОНЫ ПОЛЬШИ\n\n"
    for row in rows:
        text += f"{row['id']}. {row['text']}\n"

    await message.answer(text)


@router.message(Command("lawadd"))
async def lawadd(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    text = (message.text or "").partition(" ")[2].strip()
    if not text:
        await message.answer("Использование: /lawadd текст закона")
        return

    DB.execute("INSERT INTO laws (text) VALUES (?)", (text,))
    DB.commit()
    await message.answer("Закон добавлен.")


@router.message(Command("lawremove"))
async def lawremove(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /lawremove ID")
        return

    DB.execute("DELETE FROM laws WHERE id = ?", (int(parts[1]),))
    DB.commit()
    await message.answer("Закон удалён.")


@router.message(Command("treasury"))
async def treasury(message: Message):
    register(message)
    row = DB.execute(
        "SELECT budget FROM government WHERE id = 1"
    ).fetchone()
    await message.answer(f"Казна: {money(row['budget'])}")


@router.message(Command("treasurydeposit"))
async def treasurydeposit(message: Message):
    register(message)
    parts = (message.text or "").split()

    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /treasurydeposit сумма")
        return

    amount = int(parts[1])
    u = get_user(message.from_user.id)

    if amount <= 0 or u["balance"] < amount:
        await message.answer("Недостаточно наличных.")
        return

    DB.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (amount, message.from_user.id)
    )
    DB.execute(
        "UPDATE government SET budget = budget + ? WHERE id = 1",
        (amount,)
    )
    DB.commit()
    await message.answer(f"В казну внесено {money(amount)}.")


@router.message(Command("treasurywithdraw"))
async def treasurywithdraw(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /treasurywithdraw сумма")
        return

    amount = int(parts[1])
    row = DB.execute(
        "SELECT budget FROM government WHERE id = 1"
    ).fetchone()

    if amount <= 0 or row["budget"] < amount:
        await message.answer("В казне недостаточно денег.")
        return

    DB.execute(
        "UPDATE government SET budget = budget - ? WHERE id = 1",
        (amount,)
    )
    DB.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (amount, message.from_user.id)
    )
    DB.commit()
    await message.answer(f"Из казны получено {money(amount)}.")


@router.message(Command("treasurystats"))
async def treasurystats(message: Message):
    register(message)
    row = DB.execute(
        "SELECT budget, tax FROM government WHERE id = 1"
    ).fetchone()
    await message.answer(
        f"СТАТИСТИКА КАЗНЫ\n\n"
        f"Баланс: {money(row['budget'])}\n"
        f"Налог: {row['tax']}%"
    )

    @router.message(Command("orgs"))
async def orgs(message: Message):
    register(message)
    rows = DB.execute("SELECT * FROM organizations").fetchall()

    if not rows:
        await message.answer("Организаций пока нет.")
        return

    text = "ОРГАНИЗАЦИИ\n\n"
    for row in rows:
        text += f"{row['name']} | Руководитель: {row['leader_id']}\n"

    await message.answer(text)


@router.message(Command("orgcreate"))
async def orgcreate(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgcreate название")
        return

    try:
        DB.execute(
            "INSERT INTO organizations (name, leader_id) VALUES (?, ?)",
            (name, message.from_user.id)
        )
        DB.commit()
        await message.answer(f"Организация «{name}» создана.")
    except sqlite3.IntegrityError:
        await message.answer("Такая организация уже существует.")


@router.message(Command("orgdelete"))
async def orgdelete(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgdelete название")
        return

    DB.execute("DELETE FROM organizations WHERE name = ?", (name,))
    DB.execute("UPDATE users SET organization = NULL WHERE organization = ?", (name,))
    DB.commit()
    await message.answer("Организация удалена.")


@router.message(Command("orgjoin"))
async def orgjoin(message: Message):
    register(message)
    name = (message.text or "").partition(" ")[2].strip()

    if not name:
        await message.answer("Использование: /orgjoin название")
        return

    org = DB.execute(
        "SELECT name FROM organizations WHERE LOWER(name) = LOWER(?)",
        (name,)
    ).fetchone()

    if not org:
        await message.answer("Организация не найдена.")
        return

    DB.execute(
        "UPDATE users SET organization = ? WHERE user_id = ?",
        (org["name"], message.from_user.id)
    )
    DB.commit()
    await message.answer(f"Ты вступил в организацию {org['name']}.")


@router.message(Command("orgleave"))
async def orgleave(message: Message):
    register(message)
    DB.execute(
        "UPDATE users SET organization = NULL WHERE user_id = ?",
        (message.from_user.id,)
    )
    DB.commit()
    await message.answer("Ты покинул организацию.")


@router.message(Command("orgmembers"))
async def orgmembers(message: Message):
    register(message)
    name = (message.text or "").partition(" ")[2].strip()

    if not name:
        u = get_user(message.from_user.id)
        name = u["organization"]

    if not name:
        await message.answer("Укажи организацию: /orgmembers название")
        return

    rows = DB.execute(
        "SELECT name, user_id FROM users WHERE organization = ?",
        (name,)
    ).fetchall()

    if not rows:
        await message.answer("Участников нет.")
        return

    text = f"УЧАСТНИКИ {name}\n\n"
    for row in rows:
        text += f"{row['name']} — {row['user_id']}\n"

    await message.answer(text)


@router.message(Command("orgleader"))
async def orgleader(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3:
        await message.answer("Использование: /orgleader название ID")
        return

    name, value = parts[1], parts[2]
    target = await get_target(message, value)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    DB.execute(
        "UPDATE organizations SET leader_id = ? WHERE name = ?",
        (target, name)
    )
    DB.commit()
    await message.answer("Руководитель назначен.")


@router.message(Command("fine"))
async def fine(message: Message):
    register(message)
    if not is_admin(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split(maxsplit=3)
    if len(parts) < 4:
        await message.answer("Использование: /fine ID сумма причина")
        return

    target = await get_target(message, parts[1])
    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    try:
        amount = int(parts[2])
    except ValueError:
        await message.answer("Неверная сумма.")
        return

    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    DB.execute(
        "INSERT INTO fines (user_id, amount, reason) VALUES (?, ?, ?)",
        (target, amount, parts[3])
    )
    DB.commit()
    await message.answer(f"Штраф выдан: {money(amount)}.\nПричина: {parts[3]}")


@router.message(Command("fines"))
async def fines(message: Message):
    register(message)
    rows = DB.execute(
        "SELECT * FROM fines WHERE user_id = ? AND paid = 0",
        (message.from_user.id,)
    ).fetchall()

    if not rows:
        await message.answer("У тебя нет неоплаченных штрафов.")
        return

    text = "ТВОИ ШТРАФЫ\n\n"
    for row in rows:
        text += f"№{row['id']} — {money(row['amount'])}\nПричина: {row['reason']}\n\n"

    await message.answer(text)


@router.message(Command("payfine"))
async def payfine(message: Message):
    register(message)
    parts = (message.text or "").split()

    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /payfine ID_штрафа")
        return

    fine_id = int(parts[1])
    row = DB.execute(
        "SELECT * FROM fines WHERE id = ? AND user_id = ? AND paid = 0",
        (fine_id, message.from_user.id)
    ).fetchone()

    if not row:
        await message.answer("Штраф не найден.")
        return

    u = get_user(message.from_user.id)
    if u["balance"] < row["amount"]:
        await message.answer("Недостаточно денег.")
        return

    DB.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (row["amount"], message.from_user.id)
    )
    DB.execute(
        "UPDATE fines SET paid = 1 WHERE id = ?",
        (fine_id,)
    )
    DB.execute(
        "UPDATE government SET budget = budget + ? WHERE id = 1",
        (row["amount"],)
    )
    DB.commit()
    await message.answer(f"Штраф №{fine_id} оплачен.")

    @router.message(Command("give"))
async def give(message: Message):
    register(message)
    if not is_admin(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(
        message,
        parts[1] if len(parts) > 1 and not message.reply_to_message else None
    )
    index = 1 if message.reply_to_message else 2

    if not target or len(parts) <= index:
        await message.answer("Использование: /give ID сумма")
        return

    try:
        amount = int(parts[index])
    except ValueError:
        await message.answer("Неверная сумма.")
        return

    if amount <= 0 or not get_user(target):
        await message.answer("Игрок не найден или неверная сумма.")
        return

    DB.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, target))
    DB.commit()
    log_transaction(target, "Выдача денег", amount)
    await message.answer(f"Выдано {money(amount)}.")


@router.message(Command("take"))
async def take(message: Message):
    register(message)
    if not is_admin(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(
        message,
        parts[1] if len(parts) > 1 and not message.reply_to_message else None
    )
    index = 1 if message.reply_to_message else 2

    if not target or len(parts) <= index:
        await message.answer("Использование: /take ID сумма")
        return

    try:
        amount = int(parts[index])
    except ValueError:
        await message.answer("Неверная сумма.")
        return

    u = get_user(target)
    if amount <= 0 or not u or u["balance"] < amount:
        await message.answer("Игрок не найден или недостаточно денег.")
        return

    DB.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, target))
    DB.commit()
    log_transaction(target, "Снятие денег", -amount)
    await message.answer(f"Снято {money(amount)}.")


@router.message(Command("warn"))
async def warn(message: Message):
    register(message)
    if not is_admin(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3:
        await message.answer("Использование: /warn ID причина")
        return

    target = await get_target(message, parts[1])
    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    DB.execute("UPDATE users SET warnings = warnings + 1 WHERE user_id = ?", (target,))
    DB.commit()
    await message.answer(f"Игрок получил предупреждение.\nПричина: {parts[2]}")


@router.message(Command("unwarn"))
async def unwarn(message: Message):
    register(message)
    if not is_admin(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(message, parts[1] if len(parts) > 1 else None)

    if not target or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    DB.execute(
        "UPDATE users SET warnings = MAX(0, warnings - 1) WHERE user_id = ?",
        (target,)
    )
    DB.commit()
    await message.answer("Предупреждение снято.")


@router.message(Command("ban"))
async def ban(message: Message):
    register(message)
    if not is_admin(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(message, parts[1] if len(parts) > 1 else None)

    if not target or target == OWNER_ID or not get_user(target):
        await message.answer("Игрок не найден или действие запрещено.")
        return

    DB.execute("UPDATE users SET banned = 1 WHERE user_id = ?", (target,))
    DB.commit()
    await message.answer("Игрок заблокирован.")


@router.message(Command("unban"))
async def unban(message: Message):
    register(message)
    if not is_admin(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(message, parts[1] if len(parts) > 1 else None)

    if not target:
        await message.answer("Укажи ID или @username.")
        return

    DB.execute("UPDATE users SET banned = 0 WHERE user_id = ?", (target,))
    DB.commit()
    await message.answer("Блокировка снята.")


@router.message(Command("setadmin"))
async def setadmin(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(message, parts[1] if len(parts) > 1 else None)

    if not target or target == OWNER_ID or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    DB.execute("UPDATE users SET role = 'admin' WHERE user_id = ?", (target,))
    DB.commit()
    await message.answer("Администратор назначен.")


@router.message(Command("removeadmin"))
async def removeadmin(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(message, parts[1] if len(parts) > 1 else None)

    if not target or target == OWNER_ID or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    DB.execute("UPDATE users SET role = 'player' WHERE user_id = ?", (target,))
    DB.commit()
    await message.answer("Права администратора сняты.")


@router.message(Command("setcreator"))
async def setcreator(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(message, parts[1] if len(parts) > 1 else None)

    if not target or target == OWNER_ID or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    DB.execute("UPDATE users SET role = 'creator' WHERE user_id = ?", (target,))
    DB.commit()
    await message.answer("Создатель назначен.")


@router.message(Command("removecreator"))
async def removecreator(message: Message):
    register(message)
    if not is_owner(message.from_user.id):
        await deny(message)
        return

    parts = (message.text or "").split()
    target = await get_target(message, parts[1] if len(parts) > 1 else None)

    if not target or target == OWNER_ID or not get_user(target):
        await message.answer("Игрок не найден.")
        return

    DB.execute("UPDATE users SET role = 'player' WHERE user_id = ?", (target,))
    DB.commit()
    await message.answer("Статус создателя снят.")


@router.message(Command("admins"))
async def admins(message: Message):
    register(message)
    rows = DB.execute(
        "SELECT name, user_id, role FROM users WHERE role != 'player'"
    ).fetchall()

    text = "РУКОВОДСТВО VERTEX RP\n\n"
    for row in rows:
        text += f"{row['name']} — {row['role']} — {row['user_id']}\n"

    await message.answer(text)


@router.message(Command("stats"))
async def stats(message: Message):
    register(message)
    users = DB.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    total = DB.execute("SELECT SUM(balance + bank) AS n FROM users").fetchone()["n"] or 0
    await message.answer(
        f"СТАТИСТИКА VERTEX RP\n\n"
        f"Игроков: {users}\n"
        f"Денег в экономике: {money(total)}"
    )


async def main():
    dp = Dispatcher()
    dp.include_router(router)
    print("VERTEX RP запущен")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
