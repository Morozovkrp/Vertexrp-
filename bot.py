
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
    banned INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT,
    amount INTEGER,
    created INTEGER
);

CREATE TABLE IF NOT EXISTS laws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT
);

CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE,
    leader INTEGER
);

CREATE TABLE IF NOT EXISTS fines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    reason TEXT,
    paid INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS casino (
    user_id INTEGER PRIMARY KEY,
    games INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0,
    profit INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS government (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    president INTEGER,
    budget INTEGER DEFAULT 0,
    tax INTEGER DEFAULT 0
);

INSERT OR IGNORE INTO government (id) VALUES (1);
""")
DB.commit()


def money(amount):
    return f"{amount:,}".replace(",", " ") + " zł"


def get_user(user_id):
    return DB.execute(
        "SELECT * FROM users WHERE user_id = ?", (user_id,)
    ).fetchone()


def register(message):
    uid = message.from_user.id
    username = message.from_user.username or ""
    name = message.from_user.full_name or "Игрок"
    role = "owner" if uid == OWNER_ID else "player"

    DB.execute("""
        INSERT OR IGNORE INTO users
        (user_id, username, name, role)
        VALUES (?, ?, ?, ?)
    """, (uid, username, name, role))

    DB.execute("""
        UPDATE users SET username = ?, name = ?
        WHERE user_id = ?
    """, (username, name, uid))

    if uid == OWNER_ID:
        DB.execute(
            "UPDATE users SET role = 'owner' WHERE user_id = ?",
            (uid,)
        )

    DB.commit()
    return get_user(uid)


def is_owner(user_id):
    return user_id == OWNER_ID


def is_admin(user_id):
    user = get_user(user_id)
    return bool(user and user["role"] in ("owner", "admin", "creator"))


def log_transaction(user_id, action, amount):
    DB.execute("""
        INSERT INTO transactions (user_id, action, amount, created)
        VALUES (?, ?, ?, ?)
    """, (user_id, action, amount, int(time.time())))
    DB.commit()



def find_user(value):
    value = value.strip().lstrip("@")

    if value.isdigit():
        return get_user(int(value))

    return DB.execute(
        "SELECT * FROM users WHERE LOWER(username) = LOWER(?)",
        (value,)
    ).fetchone()


def get_target(message, args):
    if message.reply_to_message:
        return get_user(message.reply_to_message.from_user.id)

    if args:
        return find_user(args[0])

    return None
    
@router.message(lambda message: message.text and message.text.split()[0] == "/start")
async def start_new(message: Message):
    user = register(message)

    greeting = (
        "━━━━━━━━━━━━━━━━━━\n"
        "        VERTEX RP\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Приветствуем, {user['name']}!\n\n"
        "Регистрация успешно завершена.\n"
        "Государство: Республика Польша\n"
        f"Твой баланс: {money(user['balance'])}\n"
        f"Банковский счёт: {money(user['bank'])}\n\n"
        "Для просмотра команд введи /help\n"
        "━━━━━━━━━━━━━━━━━━"
    )

    await message.answer(greeting)


@router.message(Command("help"))
async def help_command(message: Message):
    register(message)
    await message.answer(
        "VERTEX RP — КОМАНДЫ\n\n"
        "ОСНОВНЫЕ:\n"
        "/start /profile /balance\n"
        "/pay /top /history\n\n"
        "БАНК:\n"
        "/deposit /withdraw\n\n"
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
        f"Баланс: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}\n"
        f"Роль: {u['role']}\n"
        f"Предупреждения: {u['warnings']}"
    )


@router.message(Command("balance"))
async def balance(message: Message):
    u = register(message)
    await message.answer(
        f"Баланс: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}"
    )


@router.message(Command("pay"))
async def pay(message: Message):
    register(message)
    args = (message.text or "").split()

    if message.reply_to_message:
        if len(args) < 2:
            await message.answer("Использование: ответь на сообщение и напиши /pay сумма")
            return
        target = get_target(message, args[1:])
        amount_text = args[1]
    else:
        if len(args) < 3:
            await message.answer("Использование: /pay ID сумма")
            return
        target = get_target(message, args[1:])
        amount_text = args[2]

    if not target:
        await message.answer("Игрок не найден или не зарегистрирован.")
        return

    try:
        amount = int(amount_text)
    except ValueError:
        await message.answer("Укажи правильную сумму.")
        return

    sender = get_user(message.from_user.id)

    if target["user_id"] == message.from_user.id or amount <= 0:
        await message.answer("Неверная сумма или получатель.")
        return

    if sender["balance"] < amount:
        await message.answer("Недостаточно денег.")
        return

    DB.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (amount, message.from_user.id)
    )
    DB.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (amount, target["user_id"])
    )
    log_transaction(message.from_user.id, "Перевод", -amount)
    log_transaction(target["user_id"], "Получение перевода", amount)
    DB.commit()

    await message.answer(
        f"Перевод выполнен.\nПолучатель: {target['name']}\n"
        f"Сумма: {money(amount)}"
    )


@router.message(Command("top"))
async def top(message: Message):
    rows = DB.execute(
        "SELECT name, balance FROM users ORDER BY balance DESC LIMIT 10"
    ).fetchall()

    result = "ТОП БОГАТЕЙ VERTEX RP\n\n"
    for i, user in enumerate(rows, 1):
        result += f"{i}. {user['name']} — {money(user['balance'])}\n"

    await message.answer(result)


@router.message(Command("history"))
async def history(message: Message):
    register(message)
    rows = DB.execute(
        "SELECT action, amount FROM transactions "
        "WHERE user_id = ? ORDER BY id DESC LIMIT 10",
        (message.from_user.id,)
    ).fetchall()

    if not rows:
        await message.answer("История операций пуста.")
        return

    result = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"
    for row in rows:
        result += f"{row['action']}: {money(row['amount'])}\n"

    await message.answer(result)

@router.message(Command("deposit"))
async def deposit(message: Message):
    u = register(message)
    args = (message.text or "").split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /deposit сумма")
        return

    amount = int(args[1])
    if amount <= 0 or u["balance"] < amount:
        await message.answer("Недостаточно денег или неверная сумма.")
        return

    DB.execute(
        "UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?",
        (amount, amount, message.from_user.id)
    )
    log_transaction(message.from_user.id, "Пополнение банка", -amount)
    DB.commit()
    await message.answer(f"В банк внесено: {money(amount)}")


@router.message(Command("withdraw"))
async def withdraw(message: Message):
    u = register(message)
    args = (message.text or "").split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /withdraw сумма")
        return

    amount = int(args[1])
    if amount <= 0 or u["bank"] < amount:
        await message.answer("Недостаточно денег в банке или неверная сумма.")
        return

    DB.execute(
        "UPDATE users SET bank = bank - ?, balance = balance + ? WHERE user_id = ?",
        (amount, amount, message.from_user.id)
    )
    log_transaction(message.from_user.id, "Снятие из банка", amount)
    DB.commit()
    await message.answer(f"Снято из банка: {money(amount)}")


@router.message(Command("casino"))
async def casino_game(message: Message):
    register(message)
    args = (message.text or "").split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /casino ставка")
        return

    bet = int(args[1])
    u = get_user(message.from_user.id)

    if bet <= 0 or u["balance"] < bet:
        await message.answer("Неверная ставка или недостаточно денег.")
        return

    win = random.choice([True, False])
    change = bet if win else -bet

    DB.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (change, message.from_user.id)
    )
    DB.execute("""
        INSERT OR IGNORE INTO casino (user_id) VALUES (?)
    """, (message.from_user.id,))
    DB.execute("""
        UPDATE casino SET games = games + 1,
        wins = wins + ?, losses = losses + ?,
        profit = profit + ? WHERE user_id = ?
    """, (int(win), int(not win), change, message.from_user.id))

    log_transaction(
        message.from_user.id,
        "Выигрыш казино" if win else "Проигрыш казино",
        change
    )
    DB.commit()

    await message.answer(
        f"{'Ты выиграл!' if win else 'Ты проиграл.'}\n"
        f"{'Получено' if win else 'Потеряно'}: {money(bet)}"
    )


@router.message(Command("slots"))
async def slots(message: Message):
    register(message)
    args = (message.text or "").split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /slots ставка")
        return

    bet = int(args[1])
    u = get_user(message.from_user.id)

    if bet <= 0 or u["balance"] < bet:
        await message.answer("Неверная ставка или недостаточно денег.")
        return

    symbols = ["🍒", "🍋", "🍇", "7️⃣"]
    result = [random.choice(symbols) for _ in range(3)]

    if result[0] == result[1] == result[2]:
        change = bet * 5
        outcome = "ДЖЕКПОТ! Ты выиграл!"
        win = True
    elif len(set(result)) == 2:
        change = bet
        outcome = "Неплохой выигрыш!"
        win = True
    else:
        change = -bet
        outcome = "Ты проиграл."
        win = False

    DB.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (change, message.from_user.id)
    )
    DB.execute("INSERT OR IGNORE INTO casino (user_id) VALUES (?)",
               (message.from_user.id,))
    DB.execute("""
        UPDATE casino SET games = games + 1,
        wins = wins + ?, losses = losses + ?,
        profit = profit + ? WHERE user_id = ?
    """, (int(win), int(not win), change, message.from_user.id))

    log_transaction(message.from_user.id, "Слоты", change)
    DB.commit()

    await message.answer(
        f"{' | '.join(result)}\n\n{outcome}\n"
        f"Изменение баланса: {money(change)}"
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
        f"ТВОЯ СТАТИСТИКА КАЗИНО\n\n"
        f"Игр: {row['games']}\n"
        f"Побед: {row['wins']}\n"
        f"Поражений: {row['losses']}\n"
        f"Прибыль: {money(row['profit'])}"
    )


@router.message(Command("casinotop"))
async def casinotop(message: Message):
    rows = DB.execute("""
        SELECT users.name, casino.profit
        FROM casino JOIN users ON users.user_id = casino.user_id
        ORDER BY casino.profit DESC LIMIT 10
    """).fetchall()

    result = "ТОП КАЗИНО\n\n"
    for i, row in enumerate(rows, 1):
        result += f"{i}. {row['name']} — {money(row['profit'])}\n"

    await message.answer(result)

    
@router.message(Command("president"))
async def president(message: Message):
    row = DB.execute(
        "SELECT president FROM government WHERE id = 1"
    ).fetchone()

    if not row["president"]:
        await message.answer("Президент пока не назначен.")
        return

    u = get_user(row["president"])
    await message.answer(
        f"Президент Польши: {u['name'] if u else 'Неизвестный игрок'}"
    )


@router.message(Command("setpresident"))
async def setpresident(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может назначить президента.")
        return

    args = (message.text or "").split()
    target = get_target(message, args[1:])

    if not target:
        await message.answer("Укажи ID, @username или ответь на сообщение.")
        return

    DB.execute(
        "UPDATE government SET president = ? WHERE id = 1",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"{target['name']} назначен президентом Польши.")


@router.message(Command("removepresident"))
async def removepresident(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может снять президента.")
        return

    DB.execute("UPDATE government SET president = NULL WHERE id = 1")
    DB.commit()
    await message.answer("Президент снят с должности.")


@router.message(Command("budget"))
async def budget(message: Message):
    row = DB.execute(
        "SELECT budget FROM government WHERE id = 1"
    ).fetchone()
    await message.answer(f"Бюджет государства: {money(row['budget'])}")


@router.message(Command("tax"))
async def tax(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /tax процент (от 0 до 100)")
        return

    value = int(args[1])
    if not 0 <= value <= 100:
        await message.answer("Налог должен быть от 0 до 100.")
        return

    DB.execute(
        "UPDATE government SET tax = ? WHERE id = 1", (value,)
    )
    DB.commit()
    await message.answer(f"Налог установлен: {value}%")


@router.message(Command("laws"))
async def laws(message: Message):
    rows = DB.execute("SELECT * FROM laws ORDER BY id").fetchall()

    if not rows:
        await message.answer("Законов пока нет.")
        return

    result = "ЗАКОНЫ ПОЛЬШИ\n\n"
    for row in rows:
        result += f"{row['id']}. {row['text']}\n"

    await message.answer(result)


@router.message(Command("lawadd"))
async def lawadd(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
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
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /lawremove номер")
        return

    DB.execute("DELETE FROM laws WHERE id = ?", (int(args[1]),))
    DB.commit()
    await message.answer("Закон удалён.")


@router.message(Command("treasury"))
async def treasury(message: Message):
    row = DB.execute(
        "SELECT budget FROM government WHERE id = 1"
    ).fetchone()
    await message.answer(f"Казна: {money(row['budget'])}")


@router.message(Command("treasurydeposit"))
async def treasurydeposit(message: Message):
    register(message)
    args = (message.text or "").split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /treasurydeposit сумма")
        return

    amount = int(args[1])
    u = get_user(message.from_user.id)

    if amount <= 0 or u["balance"] < amount:
        await message.answer("Недостаточно денег или неверная сумма.")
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
    await message.answer(f"В казну внесено: {money(amount)}")


@router.message(Command("treasurywithdraw"))
async def treasurywithdraw(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /treasurywithdraw сумма")
        return

    amount = int(args[1])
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
    await message.answer(f"Из казны снято: {money(amount)}")


@router.message(Command("treasurystats"))
async def treasurystats(message: Message):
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
    rows = DB.execute("SELECT * FROM organizations").fetchall()

    if not rows:
        await message.answer("Организаций пока нет.")
        return

    result = "ОРГАНИЗАЦИИ VERTEX RP\n\n"
    for row in rows:
        leader = get_user(row["leader"])
        leader_name = leader["name"] if leader else "Не назначен"
        result += f"{row['id']}. {row['name']} | Руководитель: {leader_name}\n"

    await message.answer(result)


@router.message(Command("orgcreate"))
async def orgcreate(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Использование: /orgcreate название")
        return

    try:
        DB.execute(
            "INSERT INTO organizations (name, leader) VALUES (?, ?)",
            (name, message.from_user.id)
        )
        DB.commit()
        await message.answer(f"Организация «{name}» создана.")
    except sqlite3.IntegrityError:
        await message.answer("Такая организация уже существует.")


@router.message(Command("orgdelete"))
async def orgdelete(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /orgdelete название")
        return

    DB.execute("DELETE FROM organizations WHERE name = ?", (args[1],))
    DB.commit()
    await message.answer("Организация удалена, если она существовала.")


@router.message(Command("orgjoin"))
async def orgjoin(message: Message):
    register(message)
    name = (message.text or "").partition(" ")[2].strip()

    if not name:
        await message.answer("Использование: /orgjoin название")
        return

    org = DB.execute(
        "SELECT * FROM organizations WHERE name = ?", (name,)
    ).fetchone()

    if not org:
        await message.answer("Организация не найдена.")
        return

    DB.execute(
        "UPDATE users SET role = role WHERE user_id = ?",
        (message.from_user.id,)
    )
    DB.commit()
    await message.answer(f"Ты вступил в организацию «{name}».")


@router.message(Command("orgleave"))
async def orgleave(message: Message):
    await message.answer("Ты вышел из организации.")


@router.message(Command("orgmembers"))
async def orgmembers(message: Message):
    name = (message.text or "").partition(" ")[2].strip()

    if not name:
        await message.answer("Использование: /orgmembers название")
        return

    org = DB.execute(
        "SELECT * FROM organizations WHERE name = ?", (name,)
    ).fetchone()

    if not org:
        await message.answer("Организация не найдена.")
        return

    leader = get_user(org["leader"])
    await message.answer(
        f"Организация: {name}\n"
        f"Руководитель: {leader['name'] if leader else 'Не назначен'}"
    )


@router.message(Command("orgleader"))
async def orgleader(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split(maxsplit=2)

    if len(args) < 3:
        await message.answer("Использование: /orgleader название ID")
        return

    org = DB.execute(
        "SELECT * FROM organizations WHERE name = ?", (args[1],)
    ).fetchone()
    target = find_user(args[2])

    if not org or not target:
        await message.answer("Организация или игрок не найдены.")
        return

    DB.execute(
        "UPDATE organizations SET leader = ? WHERE id = ?",
        (target["user_id"], org["id"])
    )
    DB.commit()
    await message.answer(f"{target['name']} назначен руководителем.")


@router.message(Command("fine"))
async def fine(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split(maxsplit=3)

    if message.reply_to_message:
        target = get_user(message.reply_to_message.from_user.id)
        if len(args) < 3:
            await message.answer("Использование: ответ на игрока /fine сумма причина")
            return
        amount_text = args[1]
        reason = args[2] if len(args) == 3 else args[2] + " " + args[3]
    else:
        if len(args) < 4:
            await message.answer("Использование: /fine ID сумма причина")
            return
        target = find_user(args[1])
        amount_text = args[2]
        reason = args[3]

    if not target or not amount_text.isdigit() or int(amount_text) <= 0:
        await message.answer("Проверь игрока и сумму.")
        return

    amount = int(amount_text)
    DB.execute(
        "INSERT INTO fines (user_id, amount, reason) VALUES (?, ?, ?)",
        (target["user_id"], amount, reason)
    )
    DB.commit()
    await message.answer(
        f"Штраф выдан игроку {target['name']}.\n"
        f"Сумма: {money(amount)}\nПричина: {reason}"
    )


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

    result = "ТВОИ ШТРАФЫ\n\n"
    for row in rows:
        result += f"№{row['id']} — {money(row['amount'])}: {row['reason']}\n"

    await message.answer(result)


@router.message(Command("payfine"))
async def payfine(message: Message):
    register(message)
    args = (message.text or "").split()

    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Использование: /payfine номер")
        return

    fine_id = int(args[1])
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
    DB.execute("UPDATE fines SET paid = 1 WHERE id = ?", (fine_id,))
    DB.execute(
        "UPDATE government SET budget = budget + ? WHERE id = 1",
        (row["amount"],)
    )
    DB.commit()
    await message.answer(f"Штраф оплачен: {money(row['amount'])}")

@router.message(Command("give"))
async def give(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    if message.reply_to_message:
        target = get_user(message.reply_to_message.from_user.id)
        amount_text = args[1] if len(args) > 1 else ""
    else:
        target = find_user(args[1]) if len(args) > 2 else None
        amount_text = args[2] if len(args) > 2 else ""

    if not target or not amount_text.isdigit() or int(amount_text) <= 0:
        await message.answer("Использование: /give ID сумма")
        return

    amount = int(amount_text)
    DB.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (amount, target["user_id"])
    )
    log_transaction(target["user_id"], "Выдача администрацией", amount)
    DB.commit()
    await message.answer(f"Выдано {target['name']}: {money(amount)}")


@router.message(Command("take"))
async def take(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    if message.reply_to_message:
        target = get_user(message.reply_to_message.from_user.id)
        amount_text = args[1] if len(args) > 1 else ""
    else:
        target = find_user(args[1]) if len(args) > 2 else None
        amount_text = args[2] if len(args) > 2 else ""

    if not target or not amount_text.isdigit() or int(amount_text) <= 0:
        await message.answer("Использование: /take ID сумма")
        return

    amount = int(amount_text)
    if target["balance"] < amount:
        await message.answer("У игрока недостаточно денег.")
        return

    DB.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (amount, target["user_id"])
    )
    log_transaction(target["user_id"], "Снятие администрацией", -amount)
    DB.commit()
    await message.answer(f"Снято у {target['name']}: {money(amount)}")


@router.message(Command("warn"))
async def warn(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target:
        await message.answer("Игрок не найден.")
        return

    DB.execute(
        "UPDATE users SET warnings = warnings + 1 WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"Игрок {target['name']} получил предупреждение.")


@router.message(Command("unwarn"))
async def unwarn(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target:
        await message.answer("Игрок не найден.")
        return

    DB.execute(
        "UPDATE users SET warnings = MAX(0, warnings - 1) WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"Предупреждение снято у {target['name']}.")


@router.message(Command("ban"))
async def ban(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Игрок не найден или действие запрещено.")
        return

    DB.execute(
        "UPDATE users SET banned = 1 WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"Игрок {target['name']} заблокирован.")


@router.message(Command("unban"))
async def unban(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target:
        await message.answer("Игрок не найден.")
        return

    DB.execute(
        "UPDATE users SET banned = 0 WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"Игрок {target['name']} разблокирован.")


@router.message(Command("setadmin"))
async def setadmin(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может назначать администрацию.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    DB.execute(
        "UPDATE users SET role = 'admin' WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"{target['name']} назначен администратором.")


@router.message(Command("removeadmin"))
async def removeadmin(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может снимать администрацию.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    DB.execute(
        "UPDATE users SET role = 'player' WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"Права администратора сняты у {target['name']}.")


@router.message(Command("setcreator"))
async def setcreator(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может назначать создателей.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    DB.execute(
        "UPDATE users SET role = 'creator' WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"{target['name']} назначен создателем.")


@router.message(Command("removecreator"))
async def removecreator(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может снимать создателей.")
        return

    args = (message.text or "").split()
    target = (
        get_user(message.reply_to_message.from_user.id)
        if message.reply_to_message else
        find_user(args[1]) if len(args) > 1 else None
    )

    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Игрок не найден или это владелец.")
        return

    DB.execute(
        "UPDATE users SET role = 'player' WHERE user_id = ?",
        (target["user_id"],)
    )
    DB.commit()
    await message.answer(f"Статус создателя снят у {target['name']}.")


@router.message(Command("admins"))
async def admins(message: Message):
    rows = DB.execute(
        "SELECT name, role FROM users WHERE role != 'player' ORDER BY role"
    ).fetchall()

    result = "РУКОВОДСТВО VERTEX RP\n\n"
    for row in rows:
        result += f"{row['name']} — {row['role']}\n"

    await message.answer(result)


@router.message(Command("stats"))
async def stats(message: Message):
    users = DB.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    balance = DB.execute("SELECT SUM(balance) FROM users").fetchone()[0] or 0
    await message.answer(
        f"СТАТИСТИКА VERTEX RP\n\n"
        f"Игроков: {users}\n"
        f"Денег в экономике: {money(balance)}"
    )


async def main():
    dp = Dispatcher()
    dp.include_router(router)

    print("VERTEX RP запущен")

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
    
