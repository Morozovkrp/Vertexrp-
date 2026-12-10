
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
    raise RuntimeError("Не задан BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

DB_PATH = "vertex_rp.db"
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")

conn.executescript("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    name TEXT,
    balance INTEGER DEFAULT 10000,
    bank INTEGER DEFAULT 0,
    role TEXT DEFAULT 'player',
    banned INTEGER DEFAULT 0,
    warnings INTEGER DEFAULT 0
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
""")
conn.commit()

def get_user(user_id, username="", name="Игрок"):
    user = conn.execute(
        "SELECT * FROM users WHERE user_id=?",
        (user_id,)
    ).fetchone()

    if not user:
        role = "owner" if user_id == OWNER_ID else "player"
        conn.execute(
            """INSERT INTO users
            (user_id, username, name, role)
            VALUES (?, ?, ?, ?)""",
            (user_id, username, name, role)
        )
        conn.commit()

    return conn.execute(
        "SELECT * FROM users WHERE user_id=?",
        (user_id,)
    ).fetchone()

def record(user_id, action, amount=0):
    conn.execute(
        """INSERT INTO transactions
        (user_id, action, amount, created)
        VALUES (?, ?, ?, ?)""",
        (user_id, action, amount, int(time.time()))
    )
    conn.commit()

def is_owner(user_id):
    return user_id == OWNER_ID

def money(amount):
    return f"{amount:,}".replace(",", " ") + " zł"

def get_target(message):
    if message.reply_to_message:
        return message.reply_to_message.from_user.id

    parts = (message.text or "").split()
    if len(parts) > 1:
        value = parts[1].replace("@", "")
        if value.isdigit():
            return int(value)

        user = conn.execute(
            "SELECT user_id FROM users WHERE username=?",
            (value,)
        ).fetchone()
        if user:
            return user["user_id"]

    return None

@router.message(Command("start"))
async def start(message: Message):
    u = get_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.first_name or "Игрок"
    )
    await message.answer(
        f"Добро пожаловать в VERTEX RP!\n\n"
        f"Твой баланс: {money(u['balance'])}\n"
        f"Твой ID: {u['user_id']}\n"
        f"Твоя роль: {u['role']}"
    )

@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "VERTEX RP — СПИСОК КОМАНД\n\n"
        "ИГРОКИ:\n"
        "/start /help /profile /balance\n"
        "/pay /top /history\n\n"
        "БАНК:\n"
        "/deposit /withdraw\n\n"
        "КАЗИНО:\n"
        "/casino /slots /casinostats /casinotop\n\n"
        "ГОСУДАРСТВО:\n"
        "/government /president /budget\n"
        "/laws /lawadd /lawremove\n"
        "/election /candidates /vote\n\n"
        "АДМИНИСТРАТОР:\n"
        "/give /take /ban /unban /warn\n"
        "/unwarn /setadmin /removeadmin /admins"
    )

@router.message(Command("profile"))
async def profile(message: Message):
    u = get_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.first_name or "Игрок"
    )
    await message.answer(
        f"Профиль VERTEX RP\n"
        f"Имя: {u['name']}\n"
        f"Баланс: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}\n"
        f"Роль: {u['role']}"
    )

@router.message(Command("balance"))
async def balance(message: Message):
    u = get_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.first_name or "Игрок"
    )
    await message.answer(
        f"Наличные: {money(u['balance'])}\n"
        f"В банке: {money(u['bank'])}"
      )

  
@router.message(Command("pay"))
async def pay(message: Message):
    target = get_target(message)
    parts = (message.text or "").split()

    if not target or len(parts) < 2:
        await message.answer("Используй: /pay ID сумма")
        return

    try:
        amount = int(parts[-1])
    except ValueError:
        await message.answer("Укажи сумму.")
        return

    if amount <= 0 or target == message.from_user.id:
        await message.answer("Неверная сумма или получатель.")
        return

    sender = get_user(message.from_user.id)
    receiver = get_user(target)

    if sender["balance"] < amount:
        await message.answer("Недостаточно денег.")
        return

    conn.execute("UPDATE users SET balance=balance-? WHERE user_id=?",
                 (amount, message.from_user.id))
    conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",
                 (amount, target))
    conn.commit()
    record(message.from_user.id, "Перевод", -amount)
    record(target, "Получение перевода", amount)

    await message.answer(f"Перевод {money(amount)} выполнен.")

@router.message(Command("deposit"))
async def deposit(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /deposit сумма")
        return

    amount = int(parts[1])
    u = get_user(message.from_user.id)

    if amount <= 0 or u["balance"] < amount:
        await message.answer("Недостаточно денег или неверная сумма.")
        return

    conn.execute("UPDATE users SET balance=balance-?, bank=bank+? WHERE user_id=?",
                 (amount, amount, message.from_user.id))
    conn.commit()
    record(message.from_user.id, "Пополнение банка", amount)
    await message.answer(f"В банк внесено {money(amount)}.")

@router.message(Command("withdraw"))
async def withdraw(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /withdraw сумма")
        return

    amount = int(parts[1])
    u = get_user(message.from_user.id)

    if amount <= 0 or u["bank"] < amount:
        await message.answer("Недостаточно денег или неверная сумма.")
        return

    conn.execute("UPDATE users SET bank=bank-?, balance=balance+? WHERE user_id=?",
                 (amount, amount, message.from_user.id))
    conn.commit()
    record(message.from_user.id, "Снятие из банка", amount)
    await message.answer(f"Снято {money(amount)}.")

@router.message(Command("top"))
async def top(message: Message):
    rows = conn.execute(
        "SELECT name, balance FROM users ORDER BY balance DESC LIMIT 10"
    ).fetchall()

    result = "ТОП VERTEX RP\n\n"
    for i, u in enumerate(rows, 1):
        result += f"{i}. {u['name']} — {money(u['balance'])}\n"

    await message.answer(result)

@router.message(Command("history"))
async def history(message: Message):
    rows = conn.execute(
        "SELECT action, amount FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 10",
        (message.from_user.id,)
    ).fetchall()

    if not rows:
        await message.answer("История операций пуста.")
        return

    result = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"
    for r in rows:
        result += f"{r['action']}: {money(r['amount'])}\n"

    await message.answer(result)

@router.message(Command("casino"))
async def casino(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /casino ставка")
        return

    bet = int(parts[1])
    u = get_user(message.from_user.id)

    if bet <= 0 or u["balance"] < bet:
        await message.answer("Неверная ставка или недостаточно денег.")
        return

    if random.choice([True, False]):
        conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",
                     (bet, message.from_user.id))
        result = f"Ты выиграл {money(bet)}!"
    else:
        conn.execute("UPDATE users SET balance=balance-? WHERE user_id=?",
                     (bet, message.from_user.id))
        result = f"Ты проиграл {money(bet)}."

    conn.commit()
    record(message.from_user.id, "Казино", bet)
    await message.answer(result)

@router.message(Command("slots"))
async def slots(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /slots ставка")
        return

    bet = int(parts[1])
    u = get_user(message.from_user.id)

    if bet <= 0 or u["balance"] < bet:
        await message.answer("Неверная ставка или недостаточно денег.")
        return

    symbols = ["🍒", "🍋", "7️⃣", "💎"]
    result = [random.choice(symbols) for _ in range(3)]

    if result[0] == result[1] == result[2]:
        change = bet * 2
        text_result = f"ДЖЕКПОТ! +{money(change)}"
    else:
        change = -bet
        text_result = f"Ты проиграл {money(bet)}."

    conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",
                 (change, message.from_user.id))
    conn.commit()
    record(message.from_user.id, "Слоты", change)
    await message.answer(" | ".join(result) + "\n" + text_result)

conn.executescript("""
CREATE TABLE IF NOT EXISTS casino_stats (
    user_id INTEGER PRIMARY KEY,
    games INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS government (
    id INTEGER PRIMARY KEY,
    president_id INTEGER DEFAULT 0,
    budget INTEGER DEFAULT 0
);

INSERT OR IGNORE INTO government (id, president_id, budget)
VALUES (1, 0, 0);
""")
conn.commit()

def update_casino(user_id, won):
    conn.execute(
        "INSERT OR IGNORE INTO casino_stats (user_id) VALUES (?)",
        (user_id,)
    )
    conn.execute(
        """UPDATE casino_stats
        SET games=games+1,
        wins=wins+?,
        losses=losses+?
        WHERE user_id=?""",
        (int(won), int(not won), user_id)
    )
    conn.commit()

@router.message(Command("casinostats"))
async def casinostats(message: Message):
    row = conn.execute(
        "SELECT * FROM casino_stats WHERE user_id=?",
        (message.from_user.id,)
    ).fetchone()

    if not row:
        await message.answer("Ты ещё не играл в казино.")
        return

    await message.answer(
        f"Твоя статистика казино:\n"
        f"Игр: {row['games']}\n"
        f"Побед: {row['wins']}\n"
        f"Поражений: {row['losses']}"
    )

@router.message(Command("casinotop"))
async def casinotop(message: Message):
    rows = conn.execute(
        """SELECT u.name, c.wins
        FROM casino_stats c
        JOIN users u ON u.user_id=c.user_id
        ORDER BY c.wins DESC LIMIT 10"""
    ).fetchall()

    result = "ТОП ИГРОКОВ КАЗИНО\n\n"
    for i, row in enumerate(rows, 1):
        result += f"{i}. {row['name']} — {row['wins']} побед\n"

    await message.answer(result)

@router.message(Command("government"))
async def government_info(message: Message):
    row = conn.execute(
        "SELECT * FROM government WHERE id=1"
    ).fetchone()

    president = "Не избран"
    if row["president_id"]:
        p = get_user(row["president_id"])
        president = p["name"]

    await message.answer(
        f"ГОСУДАРСТВО POLAND\n"
        f"Президент: {president}\n"
        f"Бюджет: {money(row['budget'])}"
    )

@router.message(Command("budget"))
async def budget(message: Message):
    row = conn.execute(
        "SELECT budget FROM government WHERE id=1"
    ).fetchone()
    await message.answer(f"Бюджет государства: {money(row['budget'])}")

conn.executescript("""
CREATE TABLE IF NOT EXISTS candidates (
    user_id INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS votes (
    voter_id INTEGER PRIMARY KEY,
    candidate_id INTEGER
);
""")
conn.commit()

@router.message(Command("laws"))
async def laws(message: Message):
    rows = conn.execute("SELECT * FROM laws ORDER BY id").fetchall()

    if not rows:
        await message.answer("Законов пока нет.")
        return

    result = "ЗАКОНЫ POLAND\n\n"
    for row in rows:
        result += f"{row['id']}. {row['text']}\n"

    await message.answer(result)

@router.message(Command("lawadd"))
async def lawadd(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может добавлять законы.")
        return

    text = (message.text or "").partition(" ")[2].strip()
    if not text:
        await message.answer("Используй: /lawadd текст закона")
        return

    conn.execute("INSERT INTO laws (text) VALUES (?)", (text,))
    conn.commit()
    await message.answer("Закон добавлен.")

@router.message(Command("lawremove"))
async def lawremove(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может удалять законы.")
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /lawremove номер")
        return

    conn.execute("DELETE FROM laws WHERE id=?", (int(parts[1]),))
    conn.commit()
    await message.answer("Закон удалён.")

@router.message(Command("election"))
async def election(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может начать выборы.")
        return

    conn.execute("DELETE FROM candidates")
    conn.execute("DELETE FROM votes")
    conn.commit()
    await message.answer("Выборы начаты. Кандидаты могут подать заявку командой /candidate.")

@router.message(Command("candidate"))
async def candidate(message: Message):
    conn.execute(
        "INSERT OR IGNORE INTO candidates (user_id) VALUES (?)",
        (message.from_user.id,)
    )
    conn.commit()
    await message.answer("Ты зарегистрирован как кандидат.")

@router.message(Command("candidates"))
async def candidates_list(message: Message):
    rows = conn.execute(
        """SELECT u.user_id, u.name FROM candidates c
        JOIN users u ON u.user_id=c.user_id"""
    ).fetchall()

    if not rows:
        await message.answer("Кандидатов пока нет.")
        return

    result = "КАНДИДАТЫ\n\n"
    for row in rows:
        result += f"{row['name']} — ID: {row['user_id']}\n"

    await message.answer(result)

@router.message(Command("vote"))
async def vote(message: Message):
    parts = (message.text or "").split()

    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /vote ID кандидата")
        return

    candidate_id = int(parts[1])
    exists = conn.execute(
        "SELECT user_id FROM candidates WHERE user_id=?",
        (candidate_id,)
    ).fetchone()

    if not exists:
        await message.answer("Такого кандидата нет.")
        return

    if candidate_id == message.from_user.id:
        await message.answer("Нельзя голосовать за себя.")
        return

    conn.execute(
        "INSERT OR REPLACE INTO votes (voter_id, candidate_id) VALUES (?, ?)",
        (message.from_user.id, candidate_id)
    )
    conn.commit()
    await message.answer("Твой голос учтён.")

def is_admin(user_id):
    u = get_user(user_id)
    return u["role"] in ("owner", "admin")

@router.message(Command("give"))
async def give(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может выдавать деньги.")
        return

    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Используй: /give ID сумма")
        return

    user_id = int(parts[1])
    amount = int(parts[2])
    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    get_user(user_id)
    conn.execute("UPDATE users SET balance=balance+? WHERE user_id=?",
                 (amount, user_id))
    conn.commit()
    record(user_id, "Выдача владельцем", amount)
    await message.answer(f"Выдано {money(amount)}.")

@router.message(Command("take"))
async def take(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может забирать деньги.")
        return

    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Используй: /take ID сумма")
        return

    user_id = int(parts[1])
    amount = int(parts[2])
    u = get_user(user_id)

    if amount <= 0 or u["balance"] < amount:
        await message.answer("Неверная сумма или недостаточно денег.")
        return

    conn.execute("UPDATE users SET balance=balance-? WHERE user_id=?",
                 (amount, user_id))
    conn.commit()
    record(user_id, "Списание владельцем", -amount)
    await message.answer(f"Списано {money(amount)}.")

@router.message(Command("setadmin"))
async def setadmin(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может назначать администраторов.")
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /setadmin ID")
        return

    user_id = int(parts[1])
    if user_id == OWNER_ID:
        await message.answer("Ты уже владелец.")
        return

    get_user(user_id)
    conn.execute("UPDATE users SET role='admin' WHERE user_id=?", (user_id,))
    conn.commit()
    await message.answer("Администратор назначен.")

@router.message(Command("removeadmin"))
async def removeadmin(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Только владелец может снимать администраторов.")
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /removeadmin ID")
        return

    user_id = int(parts[1])
    if user_id == OWNER_ID:
        await message.answer("Нельзя снять владельца.")
        return

    conn.execute("UPDATE users SET role='player' WHERE user_id=? AND role='admin'",
                 (user_id,))
    conn.commit()
    await message.answer("Администратор снят.")

@router.message(Command("admins"))
async def admins(message: Message):
    rows = conn.execute(
        "SELECT user_id, name, role FROM users WHERE role IN ('owner','admin')"
    ).fetchall()

    result = "КОМАНДА VERTEX RP\n\n"
    for row in rows:
        result += f"{row['name']} — {row['role']} — ID {row['user_id']}\n"

    await message.answer(result)

@router.message(Command("ban"))
async def ban(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /ban ID")
        return

    user_id = int(parts[1])
    if user_id == OWNER_ID:
        await message.answer("Нельзя заблокировать владельца.")
        return

    conn.execute("UPDATE users SET banned=1 WHERE user_id=?", (user_id,))
    conn.commit()
    await message.answer("Игрок заблокирован.")

@router.message(Command("unban"))
async def unban(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /unban ID")
        return

    conn.execute("UPDATE users SET banned=0 WHERE user_id=?", (int(parts[1]),))
    conn.commit()
    await message.answer("Блокировка снята.")

@router.message(Command("warn"))
async def warn(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /warn ID")
        return

    user_id = int(parts[1])
    if user_id == OWNER_ID:
        await message.answer("Нельзя выдать предупреждение владельцу.")
        return

    get_user(user_id)
    conn.execute("UPDATE users SET warnings=warnings+1 WHERE user_id=?", (user_id,))
    conn.commit()
    await message.answer("Предупреждение выдано.")

@router.message(Command("unwarn"))
async def unwarn(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /unwarn ID")
        return

    user_id = int(parts[1])
    conn.execute(
        "UPDATE users SET warnings=MAX(0, warnings-1) WHERE user_id=?",
        (user_id,)
    )
    conn.commit()
    await message.answer("Предупреждение снято.")

async def main():
    print("VERTEX RP запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
  
