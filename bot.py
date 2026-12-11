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
dp = Dispatcher()
router = Router()
dp.include_router(router)

db = sqlite3.connect("vertex_rp.db")
db.row_factory = sqlite3.Row

db.executescript("""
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
""")
db.commit()

def money(n):
    return f"{n:,}".replace(",", " ") + " zł"

def get_user(uid, username="", name="Игрок"):
    db.execute("""
    INSERT OR IGNORE INTO users
    (user_id, username, name, role)
    VALUES (?, ?, ?, ?)
    """, (uid, username, name, "owner" if uid == OWNER_ID else "player"))
    db.commit()
    return db.execute(
        "SELECT * FROM users WHERE user_id=?", (uid,)
    ).fetchone()

def owner(uid):
    return uid == OWNER_ID

def admin(uid):
    return get_user(uid)["role"] in ("owner", "admin")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

@router.message(Command("start"))
async def start(message: Message):
    u = get_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.first_name or "Игрок"
    )
    await message.answer(
        "━━━━━━━━━━━━━━━━━━\n"
        "        VERTEX RP\n"
        "   ROLE PLAY ECONOMY\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Привет, {u['name']}!\n\n"
        "Добро пожаловать в мир VERTEX RP.\n"
        "Твой игровой аккаунт успешно зарегистрирован.\n\n"
        f"ID: {u['user_id']}\n"
        f"Баланс: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}\n\n"
        "Используй /help для просмотра команд.\n"
        "━━━━━━━━━━━━━━━━━━"
    )

@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "VERTEX RP — КОМАНДЫ\n\n"
        "ОСНОВНЫЕ:\n"
        "/start /profile /balance /pay /top /history\n\n"
        "БАНК:\n"
        "/deposit /withdraw\n\n"
        "КАЗИНО:\n"
        "/casino /slots /casinostats /casinotop\n\n"
        "ГОСУДАРСТВО:\n"
        "/president /setpresident /removepresident\n"
        "/budget /tax /laws /lawadd /lawremove\n\n"
        "КАЗНА:\n"
        "/treasury /treasurydeposit /treasurywithdraw /treasurystats\n\n"
        "ОРГАНИЗАЦИИ:\n"
        "/orgs /orgcreate /orgdelete /orgjoin /orgleave\n"
        "/orgmembers /orgleader\n\n"
        "ШТРАФЫ:\n"
        "/fine /fines /payfine\n\n"
        "АДМИНИСТРАЦИЯ:\n"
        "/give /take /warn /unwarn /ban /unban\n"
        "/setadmin /removeadmin /setcreator /removecreator\n"
        "/admins /stats"
    )

@router.message(Command("profile"))
async def profile(message: Message):
    u = get_user(message.from_user.id)
    await message.answer(
        f"ПРОФИЛЬ VERTEX RP\n\n"
        f"Игрок: {u['name']}\n"
        f"ID: {u['user_id']}\n"
        f"Баланс: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}\n"
        f"Роль: {u['role']}"
    )

@router.message(Command("balance"))
async def balance(message: Message):
    u = get_user(message.from_user.id)
    await message.answer(
        f"Наличные: {money(u['balance'])}\n"
        f"Банк: {money(u['bank'])}"
)

db.executescript("""
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT,
    amount INTEGER,
    created INTEGER
);
""")
db.commit()

def target_user(message):
    if message.reply_to_message:
        return get_user(
            message.reply_to_message.from_user.id,
            message.reply_to_message.from_user.username or "",
            message.reply_to_message.from_user.first_name or "Игрок"
        )

    parts = (message.text or "").split()
    if len(parts) < 2:
        return None

    value = parts[1].replace("@", "")
    if value.isdigit():
        return get_user(int(value))

    return db.execute(
        "SELECT * FROM users WHERE LOWER(username)=LOWER(?)",
        (value,)
    ).fetchone()

def history_add(uid, action, amount):
    db.execute(
        "INSERT INTO transactions (user_id, action, amount, created) VALUES (?, ?, ?, ?)",
        (uid, action, amount, int(time.time()))
    )
    db.commit()

@router.message(Command("pay"))
async def pay(message: Message):
    parts = (message.text or "").split()
    target = target_user(message)

    try:
        amount = int(parts[-1])
    except (ValueError, IndexError):
        await message.answer("Используй: /pay ID сумма или ответь на сообщение: /pay сумма")
        return

    if not target or amount <= 0:
        await message.answer("Игрок не найден или сумма неверная.")
        return

    if target["user_id"] == message.from_user.id:
        await message.answer("Нельзя переводить самому себе.")
        return

    sender = get_user(message.from_user.id)
    if sender["balance"] < amount:
        await message.answer("Недостаточно денег.")
        return

    db.execute("UPDATE users SET balance=balance-? WHERE user_id=?",
               (amount, message.from_user.id))
    db.execute("UPDATE users SET balance=balance+? WHERE user_id=?",
               (amount, target["user_id"]))
    db.commit()

    history_add(message.from_user.id, "Перевод", -amount)
    history_add(target["user_id"], "Получение перевода", amount)
    await message.answer(f"Перевод {money(amount)} выполнен.")

@router.message(Command("deposit"))
async def deposit(message: Message):
    parts = (message.text or "").split()
    try:
        amount = int(parts[1])
    except (ValueError, IndexError):
        await message.answer("Используй: /deposit сумма")
        return

    u = get_user(message.from_user.id)
    if amount <= 0 or u["balance"] < amount:
        await message.answer("Неверная сумма или недостаточно денег.")
        return

    db.execute("UPDATE users SET balance=balance-?, bank=bank+? WHERE user_id=?",
               (amount, amount, message.from_user.id))
    db.commit()
    history_add(message.from_user.id, "Пополнение банка", amount)
    await message.answer(f"Внесено в банк: {money(amount)}.")

@router.message(Command("withdraw"))
async def withdraw(message: Message):
    parts = (message.text or "").split()
    try:
        amount = int(parts[1])
    except (ValueError, IndexError):
        await message.answer("Используй: /withdraw сумма")
        return

    u = get_user(message.from_user.id)
    if amount <= 0 or u["bank"] < amount:
        await message.answer("Неверная сумма или недостаточно денег.")
        return

    db.execute("UPDATE users SET bank=bank-?, balance=balance+? WHERE user_id=?",
               (amount, amount, message.from_user.id))
    db.commit()
    history_add(message.from_user.id, "Снятие из банка", amount)
    await message.answer(f"Снято из банка: {money(amount)}.")

@router.message(Command("history"))
async def history(message: Message):
    rows = db.execute(
        "SELECT action, amount FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 10",
        (message.from_user.id,)
    ).fetchall()

    if not rows:
        await message.answer("История операций пуста.")
        return

    result = "ИСТОРИЯ ОПЕРАЦИЙ\n\n"
    for row in rows:
        result += f"{row['action']}: {money(row['amount'])}\n"
    await message.answer(result)

@router.message(Command("top"))
async def top(message: Message):
    rows = db.execute(
        "SELECT name, balance FROM users ORDER BY balance DESC LIMIT 10"
    ).fetchall()

    result = "ТОП ИГРОКОВ VERTEX RP\n\n"
    for i, row in enumerate(rows, 1):
        result += f"{i}. {row['name']} — {money(row['balance'])}\n"
    await message.answer(result)

db.executescript("""
CREATE TABLE IF NOT EXISTS casino_stats (
    user_id INTEGER PRIMARY KEY,
    games INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0
);
""")
db.commit()

def casino_record(uid, won):
    db.execute(
        "INSERT OR IGNORE INTO casino_stats (user_id) VALUES (?)",
        (uid,)
    )
    db.execute("""
        UPDATE casino_stats
        SET games=games+1,
            wins=wins+?,
            losses=losses+?
        WHERE user_id=?
    """, (int(won), int(not won), uid))
    db.commit()

@router.message(Command("casino"))
async def casino(message: Message):
    parts = (message.text or "").split()
    try:
        bet = int(parts[1])
    except (ValueError, IndexError):
        await message.answer("Используй: /casino ставка")
        return

    u = get_user(message.from_user.id)
    if bet <= 0 or u["balance"] < bet:
        await message.answer("Недостаточно денег или неверная ставка.")
        return

    won = random.choice([True, False])
    change = bet if won else -bet

    db.execute(
        "UPDATE users SET balance=balance+? WHERE user_id=?",
        (change, message.from_user.id)
    )
    db.commit()
    casino_record(message.from_user.id, won)
    history_add(message.from_user.id, "Казино", change)

    if won:
        await message.answer(f"ПОБЕДА! Ты выиграл {money(bet)}.")
    else:
        await message.answer(f"ПРОИГРЫШ! Ты потерял {money(bet)}.")

@router.message(Command("slots"))
async def slots(message: Message):
    parts = (message.text or "").split()
    try:
        bet = int(parts[1])
    except (ValueError, IndexError):
        await message.answer("Используй: /slots ставка")
        return

    u = get_user(message.from_user.id)
    if bet <= 0 or u["balance"] < bet:
        await message.answer("Недостаточно денег или неверная ставка.")
        return

    symbols = ["🍒", "🍋", "7️⃣", "💎"]
    result = [random.choice(symbols) for _ in range(3)]
    won = result[0] == result[1] == result[2]
    change = bet * 2 if won else -bet

    db.execute(
        "UPDATE users SET balance=balance+? WHERE user_id=?",
        (change, message.from_user.id)
    )
    db.commit()
    casino_record(message.from_user.id, won)
    history_add(message.from_user.id, "Слоты", change)

    await message.answer(
        "🎰 VERTEX SLOTS\n\n"
        + " | ".join(result)
        + ("\n\nДЖЕКПОТ! +" if won else "\n\nПроигрыш: ")
        + money(change if won else bet)
    )

@router.message(Command("casinostats"))
async def casinostats(message: Message):
    row = db.execute(
        "SELECT * FROM casino_stats WHERE user_id=?",
        (message.from_user.id,)
    ).fetchone()

    if not row:
        await message.answer("Ты ещё не играл в казино.")
        return

    await message.answer(
        f"ТВОЯ СТАТИСТИКА\n\n"
        f"Игр: {row['games']}\n"
        f"Побед: {row['wins']}\n"
        f"Поражений: {row['losses']}"
    )

@router.message(Command("casinotop"))
async def casinotop(message: Message):
    rows = db.execute("""
        SELECT u.name, c.wins
        FROM casino_stats c
        JOIN users u ON u.user_id=c.user_id
        ORDER BY c.wins DESC LIMIT 10
    """).fetchall()

    result = "ТОП КАЗИНО\n\n"
    for i, row in enumerate(rows, 1):
        result += f"{i}. {row['name']} — {row['wins']} побед\n"

    await message.answer(result)

db.executescript("""
CREATE TABLE IF NOT EXISTS government (
    id INTEGER PRIMARY KEY,
    president_id INTEGER DEFAULT 0,
    tax INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS laws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT
);
INSERT OR IGNORE INTO government (id) VALUES (1);
""")
db.commit()

@router.message(Command("president"))
async def president(message: Message):
    row = db.execute(
        "SELECT president_id FROM government WHERE id=1"
    ).fetchone()
    if not row["president_id"]:
        await message.answer("Президент пока не назначен.")
        return
    u = get_user(row["president_id"])
    await message.answer(
        f"ПРЕЗИДЕНТ VERTEX RP\n\n"
        f"Имя: {u['name']}\nID: {u['user_id']}"
    )

@router.message(Command("setpresident"))
async def setpresident(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может назначить президента.")
        return
    target = target_user(message)
    if not target:
        await message.answer("Укажи ID, @username или ответь на сообщение.")
        return
    db.execute(
        "UPDATE government SET president_id=? WHERE id=1",
        (target["user_id"],)
    )
    db.commit()
    await message.answer(f"{target['name']} назначен президентом.")

@router.message(Command("removepresident"))
async def removepresident(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может снять президента.")
        return
    db.execute("UPDATE government SET president_id=0 WHERE id=1")
    db.commit()
    await message.answer("Президент снят.")

@router.message(Command("budget"))
async def budget(message: Message):
    row = db.execute(
        "SELECT COALESCE(SUM(balance+bank),0) AS total FROM users"
    ).fetchone()
    await message.answer(f"Общий оборот игроков: {money(row['total'])}")

@router.message(Command("tax"))
async def tax(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может устанавливать налог.")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /tax процент (от 0 до 50)")
        return
    value = int(parts[1])
    if not 0 <= value <= 50:
        await message.answer("Налог должен быть от 0 до 50%.")
        return
    db.execute("UPDATE government SET tax=? WHERE id=1", (value,))
    db.commit()
    await message.answer(f"Налог установлен: {value}%.")

@router.message(Command("laws"))
async def laws(message: Message):
    rows = db.execute("SELECT * FROM laws ORDER BY id").fetchall()
    if not rows:
        await message.answer("Законов пока нет.")
        return
    result = "ЗАКОНЫ VERTEX RP\n\n"
    for row in rows:
        result += f"{row['id']}. {row['text']}\n"
    await message.answer(result)

@router.message(Command("lawadd"))
async def lawadd(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может добавлять законы.")
        return
    text = (message.text or "").partition(" ")[2].strip()
    if not text:
        await message.answer("Используй: /lawadd текст закона")
        return
    db.execute("INSERT INTO laws (text) VALUES (?)", (text,))
    db.commit()
    await message.answer("Закон добавлен.")

@router.message(Command("lawremove"))
async def lawremove(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может удалять законы.")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /lawremove номер")
        return
    db.execute("DELETE FROM laws WHERE id=?", (int(parts[1]),))
    db.commit()
    await message.answer("Закон удалён.")

db.executescript("""
CREATE TABLE IF NOT EXISTS treasury (
    id INTEGER PRIMARY KEY,
    balance INTEGER DEFAULT 0,
    deposits INTEGER DEFAULT 0,
    withdrawals INTEGER DEFAULT 0
);
INSERT OR IGNORE INTO treasury (id) VALUES (1);

CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE,
    leader_id INTEGER
);

CREATE TABLE IF NOT EXISTS org_members (
    user_id INTEGER PRIMARY KEY,
    org_id INTEGER
);
""")
db.commit()

@router.message(Command("treasury"))
async def treasury(message: Message):
    row = db.execute("SELECT balance FROM treasury WHERE id=1").fetchone()
    await message.answer(f"КАЗНА VERTEX RP\nБаланс: {money(row['balance'])}")

@router.message(Command("treasurydeposit"))
async def treasurydeposit(message: Message):
    parts = (message.text or "").split()
    try:
        amount = int(parts[1])
    except (ValueError, IndexError):
        await message.answer("Используй: /treasurydeposit сумма")
        return

    u = get_user(message.from_user.id)
    if amount <= 0 or u["balance"] < amount:
        await message.answer("Недостаточно денег или неверная сумма.")
        return

    db.execute("UPDATE users SET balance=balance-? WHERE user_id=?",
               (amount, message.from_user.id))
    db.execute("UPDATE treasury SET balance=balance+?, deposits=deposits+? WHERE id=1",
               (amount, amount))
    db.commit()
    history_add(message.from_user.id, "Взнос в казну", -amount)
    await message.answer(f"В казну внесено {money(amount)}.")

@router.message(Command("treasurywithdraw"))
async def treasurywithdraw(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может снимать деньги из казны.")
        return

    parts = (message.text or "").split()
    try:
        amount = int(parts[1])
    except (ValueError, IndexError):
        await message.answer("Используй: /treasurywithdraw сумма")
        return

    row = db.execute("SELECT balance FROM treasury WHERE id=1").fetchone()
    if amount <= 0 or row["balance"] < amount:
        await message.answer("Недостаточно денег или неверная сумма.")
        return

    db.execute("UPDATE treasury SET balance=balance-?, withdrawals=withdrawals+? WHERE id=1",
               (amount, amount))
    db.commit()
    await message.answer(f"Из казны снято {money(amount)}.")

@router.message(Command("treasurystats"))
async def treasurystats(message: Message):
    row = db.execute("SELECT * FROM treasury WHERE id=1").fetchone()
    await message.answer(
        f"СТАТИСТИКА КАЗНЫ\n\n"
        f"Баланс: {money(row['balance'])}\n"
        f"Пополнено: {money(row['deposits'])}\n"
        f"Снято: {money(row['withdrawals'])}"
    )

@router.message(Command("orgs"))
async def orgs(message: Message):
    rows = db.execute("SELECT * FROM organizations").fetchall()
    if not rows:
        await message.answer("Организаций пока нет.")
        return
    result = "ОРГАНИЗАЦИИ VERTEX RP\n\n"
    for r in rows:
        result += f"ID {r['id']} — {r['name']}\n"
    await message.answer(result)

@router.message(Command("orgcreate"))
async def orgcreate(message: Message):
    if not admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return
    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await message.answer("Используй: /orgcreate название")
        return
    try:
        db.execute("INSERT INTO organizations (name, leader_id) VALUES (?, ?)",
                   (name, message.from_user.id))
        db.commit()
        await message.answer(f"Организация «{name}» создана.")
    except sqlite3.IntegrityError:
        await message.answer("Организация с таким названием уже существует.")

@router.message(Command("orgdelete"))
async def orgdelete(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может удалять организации.")
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Используй: /orgdelete ID")
        return
    try:
        org_id = int(parts[1])
    except ValueError:
        await message.answer("Укажи ID организации.")
        return
    db.execute("DELETE FROM org_members WHERE org_id=?", (org_id,))
    db.execute("DELETE FROM organizations WHERE id=?", (org_id,))
    db.commit()
    await message.answer("Организация удалена.")

@router.message(Command("orgjoin"))
async def orgjoin(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /orgjoin ID")
        return
    org_id = int(parts[1])
    org = db.execute("SELECT * FROM organizations WHERE id=?", (org_id,)).fetchone()
    if not org:
        await message.answer("Организация не найдена.")
        return
    db.execute("INSERT OR REPLACE INTO org_members (user_id, org_id) VALUES (?, ?)",
               (message.from_user.id, org_id))
    db.commit()
    await message.answer(f"Ты вступил в организацию {org['name']}.")

@router.message(Command("orgleave"))
async def orgleave(message: Message):
    db.execute("DELETE FROM org_members WHERE user_id=?", (message.from_user.id,))
    db.commit()
    await message.answer("Ты покинул организацию.")

@router.message(Command("orgmembers"))
async def orgmembers(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /orgmembers ID")
        return
    rows = db.execute("""
        SELECT u.name, u.user_id FROM org_members m
        JOIN users u ON u.user_id=m.user_id
        WHERE m.org_id=?
    """, (int(parts[1]),)).fetchall()
    if not rows:
        await message.answer("Участников пока нет.")
        return
    result = "УЧАСТНИКИ ОРГАНИЗАЦИИ\n\n"
    for r in rows:
        result += f"{r['name']} — {r['user_id']}\n"
    await message.answer(result)

@router.message(Command("orgleader"))
async def orgleader(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может назначать руководителей.")
        return
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer("Используй: /orgleader ID организации ID игрока")
        return
    org_id = int(parts[1])
    user_id = int(parts[2])
    org = db.execute("SELECT id FROM organizations WHERE id=?", (org_id,)).fetchone()
    if not org:
        await message.answer("Организация не найдена.")
        return
    get_user(user_id)
    db.execute("UPDATE organizations SET leader_id=? WHERE id=?", (user_id, org_id))
    db.commit()
    await message.answer("Руководитель организации назначен.")

    db.executescript("""
CREATE TABLE IF NOT EXISTS fines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    reason TEXT,
    paid INTEGER DEFAULT 0
);
""")
db.commit()

def admin(uid):
    return get_user(uid)["role"] in ("owner", "admin", "creator")

@router.message(Command("fine"))
async def fine(message: Message):
    if not admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    parts = (message.text or "").split(maxsplit=3)
    target = target_user(message)

    if not target or len(parts) < 3:
        await message.answer("Используй: /fine ID сумма причина")
        return

    try:
        amount = int(parts[2])
    except ValueError:
        await message.answer("Неверная сумма.")
        return

    reason = parts[3] if len(parts) > 3 else "Без причины"
    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    db.execute(
        "INSERT INTO fines (user_id, amount, reason) VALUES (?, ?, ?)",
        (target["user_id"], amount, reason)
    )
    db.commit()
    await message.answer(f"Штраф выдан игроку {target['name']}: {money(amount)}.")

@router.message(Command("fines"))
async def fines(message: Message):
    rows = db.execute(
        "SELECT * FROM fines WHERE user_id=? AND paid=0",
        (message.from_user.id,)
    ).fetchall()

    if not rows:
        await message.answer("У тебя нет неоплаченных штрафов.")
        return

    result = "ТВОИ ШТРАФЫ\n\n"
    for r in rows:
        result += f"№{r['id']} — {money(r['amount'])}\nПричина: {r['reason']}\n\n"
    await message.answer(result)

@router.message(Command("payfine"))
async def payfine(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Используй: /payfine номер")
        return

    fine_id = int(parts[1])
    row = db.execute(
        "SELECT * FROM fines WHERE id=? AND user_id=? AND paid=0",
        (fine_id, message.from_user.id)
    ).fetchone()

    if not row:
        await message.answer("Штраф не найден.")
        return

    u = get_user(message.from_user.id)
    if u["balance"] < row["amount"]:
        await message.answer("Недостаточно денег.")
        return

    db.execute("UPDATE users SET balance=balance-? WHERE user_id=?",
               (row["amount"], message.from_user.id))
    db.execute("UPDATE fines SET paid=1 WHERE id=?", (fine_id,))
    db.execute("UPDATE treasury SET balance=balance+? WHERE id=1",
               (row["amount"],))
    db.commit()
    history_add(message.from_user.id, "Оплата штрафа", -row["amount"])
    await message.answer(f"Штраф №{fine_id} оплачен.")

@router.message(Command("give"))
async def give(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может выдавать деньги.")
        return

    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Используй: /give ID сумма")
        return

    uid, amount = int(parts[1]), int(parts[2])
    if amount <= 0:
        await message.answer("Неверная сумма.")
        return

    get_user(uid)
    db.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (amount, uid))
    db.commit()
    history_add(uid, "Выдача владельцем", amount)
    await message.answer(f"Выдано {money(amount)}.")

@router.message(Command("take"))
async def take(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может снимать деньги.")
        return

    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Используй: /take ID сумма")
        return

    uid, amount = int(parts[1]), int(parts[2])
    u = get_user(uid)
    if amount <= 0 or u["balance"] < amount:
        await message.answer("Неверная сумма или недостаточно денег.")
        return

    db.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (amount, uid))
    db.commit()
    history_add(uid, "Списание владельцем", -amount)
    await message.answer(f"Списано {money(amount)}.")

@router.message(Command("warn"))
async def warn(message: Message):
    if not admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    target = target_user(message)
    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    db.execute("UPDATE users SET warnings=warnings+1 WHERE user_id=?",
               (target["user_id"],))
    db.commit()
    await message.answer(f"Игроку {target['name']} выдано предупреждение.")

@router.message(Command("unwarn"))
async def unwarn(message: Message):
    if not admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    target = target_user(message)
    if not target:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    db.execute(
        "UPDATE users SET warnings=MAX(0, warnings-1) WHERE user_id=?",
        (target["user_id"],)
    )
    db.commit()
    await message.answer("Предупреждение снято.")

@router.message(Command("ban"))
async def ban(message: Message):
    if not admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    target = target_user(message)
    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Нельзя заблокировать владельца или игрок не найден.")
        return

    db.execute("UPDATE users SET banned=1 WHERE user_id=?", (target["user_id"],))
    db.commit()
    await message.answer("Игрок заблокирован.")

@router.message(Command("unban"))
async def unban(message: Message):
    if not admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    target = target_user(message)
    if not target:
        await message.answer("Укажи игрока по ID, @username или ответом.")
        return

    db.execute("UPDATE users SET banned=0 WHERE user_id=?", (target["user_id"],))
    db.commit()
    await message.answer("Блокировка снята.")

@router.message(Command("setadmin"))
async def setadmin(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может назначать администраторов.")
        return

    target = target_user(message)
    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Укажи другого игрока.")
        return

    db.execute("UPDATE users SET role='admin' WHERE user_id=?", (target["user_id"],))
    db.commit()
    await message.answer("Администратор назначен.")

@router.message(Command("removeadmin"))
async def removeadmin(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может снимать администраторов.")
        return

    target = target_user(message)
    if not target:
        await message.answer("Игрок не найден.")
        return

    db.execute("UPDATE users SET role='player' WHERE user_id=? AND role='admin'",
               (target["user_id"],))
    db.commit()
    await message.answer("Администратор снят.")

@router.message(Command("setcreator"))
async def setcreator(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может назначить создателя.")
        return

    target = target_user(message)
    if not target or target["user_id"] == OWNER_ID:
        await message.answer("Укажи другого игрока.")
        return

    db.execute("UPDATE users SET role='creator' WHERE user_id=?", (target["user_id"],))
    db.commit()
    await message.answer("Создатель назначен.")

@router.message(Command("removecreator"))
async def removecreator(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Только владелец может снять создателя.")
        return

    target = target_user(message)
    if not target:
        await message.answer("Игрок не найден.")
        return

    db.execute("UPDATE users SET role='player' WHERE user_id=? AND role='creator'",
               (target["user_id"],))
    db.commit()
    await message.answer("Создатель снят.")

@router.message(Command("admins"))
async def admins(message: Message):
    rows = db.execute(
        "SELECT user_id, name, role FROM users WHERE role IN ('owner','admin','creator')"
    ).fetchall()

    result = "РУКОВОДСТВО VERTEX RP\n\n"
    for r in rows:
        result += f"{r['name']} — {r['role']} — ID {r['user_id']}\n"
    await message.answer(result)

@router.message(Command("stats"))
async def stats(message: Message):
    if not admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    users = db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    total = db.execute(
        "SELECT COALESCE(SUM(balance+bank),0) AS n FROM users"
    ).fetchone()["n"]

    await message.answer(
        f"СТАТИСТИКА VERTEX RP\n\n"
        f"Игроков: {users}\n"
        f"Денег в экономике: {money(total)}"
        )

async def main():
    print("VERTEX RP: запуск...")
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        print("Подключение к Telegram...")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
