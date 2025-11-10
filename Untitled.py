#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import logging
import os
import random
import sqlite3
from datetime import datetime, timedelta

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
    ConversationHandler,
)

# ========== Налаштування ==========
BOT_TOKEN = "8520823410:AAGMT1CoymyyXZAoeMHUJyh8Yl89W1TDDFw"   # <- поставте тут токен
ADMIN_IDS = {7301420055}             # <- поставте сюди id(и) адміністраторів (int)
UPLOAD_DIR = "uploads"
DB_PATH = "milofonia.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)

# Conversation states
(
    ASK_FULLNAME,
    ASK_DOB,
    ASK_PHOTO,
    ASK_FLAG,
    ASK_NOTES,
    CONFIRM_SUBMIT,
) = range(6)

# ========== Допоміжні функції ==========
def init_storage():
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """CREATE TABLE IF NOT EXISTS passports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_user_id INTEGER,
            tg_username TEXT,
            fullname TEXT,
            dob TEXT,
            photo_path TEXT,
            flag_path TEXT,
            notes TEXT,
            status TEXT,
            submitted_at TEXT
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            passport_id INTEGER,
            card_number TEXT,
            cvv TEXT,
            expires TEXT,
            issued_at TEXT,
            FOREIGN KEY(passport_id) REFERENCES passports(id)
        )"""
    )
    conn.commit()
    conn.close()

def save_passport_record(data: dict) -> int:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO passports (tg_user_id, tg_username, fullname, dob, photo_path, flag_path, notes, status, submitted_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data["tg_user_id"],
            data.get("tg_username"),
            data["fullname"],
            data["dob"],
            data.get("photo_path"),
            data.get("flag_path"),
            data.get("notes"),
            "pending",
            datetime.utcnow().isoformat(),
        ),
    )
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return pid

def list_pending_passports() -> list:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, tg_user_id, tg_username, fullname, dob, submitted_at FROM passports WHERE status='pending'")
    rows = cur.fetchall()
    conn.close()
    return rows

def get_passport(passport_id: int):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT * FROM passports WHERE id=?", (passport_id,))
    row = cur.fetchone()
    conn.close()
    return row

def update_passport_status(passport_id: int, status: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE passports SET status=? WHERE id=?", (status, passport_id))
    conn.commit()
    conn.close()

def create_card_for_passport(passport_id: int) -> dict:
    # Простий генератор картки: prefix ₥D(замінимо на цифри) -> але зберігаємо як звичайний номер
    # Формат: 5050 XXXX XXXX XXXX
    def gen_number():
        parts = [str(random.randint(1000, 9999)) for _ in range(3)]
        return "5050 " + " ".join(parts)

    card_number = gen_number()
    cvv = f"{random.randint(100,999)}"
    expires = (datetime.utcnow() + timedelta(days=365*3)).strftime("%m/%Y")  # 3 роки
    issued_at = datetime.utcnow().isoformat()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO cards (passport_id, card_number, cvv, expires, issued_at) VALUES (?, ?, ?, ?, ?)",
        (passport_id, card_number, cvv, expires, issued_at),
    )
    conn.commit()
    conn.close()

    return {"card_number": card_number, "cvv": cvv, "expires": expires, "issued_at": issued_at}

# ========== Handlers ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "Вітаю у Банку Мілофонії 🇲🇵\n\n"
        "Тут ви можете подати заявку на віртуальний паспорт та отримати мілофонську банківську карту (₥D).\n\n"
        "Команди:\n"
        "/apply_passport — подати заявку на вірт-паспорт\n"
        "/my_status — переглянути статус вашої заявки\n"
        "/help — допомога\n"
    )
    await update.message.reply_text(text)

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Використайте /apply_passport щоб почати оформлення. Адмін-команди доступні лише для адміністраторів.")

# --- Початок заявки ---
async def apply_passport_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Розпочнемо оформлення віртуального паспорту. Як вас звати? (ПІБ)")
    return ASK_FULLNAME

async def ask_dob(update: Update, context: ContextTypes.DEFAULT_TYPE):
    fullname = update.message.text.strip()
    context.user_data["fullname"] = fullname
    await update.message.reply_text("Введіть дату народження у форматі ДД.ММ.РРРР (наприклад: 01.01.2000)")
    return ASK_DOB

async def ask_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    dob = update.message.text.strip()
    # просте перевіряння формату
    try:
        datetime.strptime(dob, "%d.%m.%Y")
        context.user_data["dob"] = dob
    except Exception:
        await update.message.reply_text("Неправильний формат дати. Будь ласка введіть у форматі ДД.ММ.РРРР")
        return ASK_DOB

    await update.message.reply_text("Завантажте ваше паспортне фото (відправте як фото).")
    return ASK_PHOTO

async def ask_flag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # очікуємо фото
    if not update.message.photo:
        await update.message.reply_text("Будь ласка, надішліть фото (знімок).")
        return ASK_PHOTO

    # беремо найвищу якість
    photo = update.message.photo[-1]
    file = await photo.get_file()
    fname = f"{UPLOAD_DIR}/photo_{update.effective_user.id}_{int(datetime.utcnow().timestamp())}.jpg"
    await file.download_to_drive(fname)
    context.user_data["photo_path"] = fname

    await update.message.reply_text("Опційно: надішліть зображення прапора (або напишіть 'пропустити').")
    return ASK_FLAG

async def ask_notes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text and text.lower() == "пропустити":
        context.user_data["flag_path"] = None
    else:
        # можливо фото з прапором
        if update.message.photo:
            photo = update.message.photo[-1]
            file = await photo.get_file()
            fname = f"{UPLOAD_DIR}/flag_{update.effective_user.id}_{int(datetime.utcnow().timestamp())}.jpg"
            await file.download_to_drive(fname)
            context.user_data["flag_path"] = fname
        else:
            # якщо юзер ввів текст, трактуємо як "пропустити" або нотатки
            context.user_data["flag_path"] = None

    await update.message.reply_text("Додаткові нотатки або інформація (напишіть 'пропустити' якщо немає):")
    return ASK_NOTES

async def confirm_submit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    notes = update.message.text
    if notes and notes.lower() == "пропустити":
        notes = ""
    context.user_data["notes"] = notes

    fullname = context.user_data.get("fullname")
    dob = context.user_data.get("dob")

    summary = (
        f"Перевірте, будь ласка, дані заявки:\n\n"
        f"ПІБ: {fullname}\n"
        f"Дата народження: {dob}\n"
        f"Нотатки: {notes or '—'}\n\n"
        "Надсилаємо заявку на розгляд? (так/ні)"
    )
    await update.message.reply_text(summary)
    return CONFIRM_SUBMIT

async def submit_final(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().lower()
    if text not in ("так", "т", "yes", "y"):
        await update.message.reply_text("Скасовано. Якщо захочете — почніть заново командою /apply_passport")
        return ConversationHandler.END

    data = {
        "tg_user_id": update.effective_user.id,
        "tg_username": update.effective_user.username,
        "fullname": context.user_data.get("fullname"),
        "dob": context.user_data.get("dob"),
        "photo_path": context.user_data.get("photo_path"),
        "flag_path": context.user_data.get("flag_path"),
        "notes": context.user_data.get("notes"),
    }
    pid = save_passport_record(data)
    await update.message.reply_text(
        f"Заявка прийнята! Ваш ID заявки: {pid}\n"
        "Після розгляду адміністратором вам надійде повідомлення про підтвердження та (якщо схвалено) — вашу мілофонську карту."
    )

    # повідомити адміністраторів коротко (необов'язково)
    admin_message = f"Нова заявка на вірт-паспорт #{pid}\nКористувач: @{data.get('tg_username')} ({data.get('tg_user_id')})\nПІБ: {data.get('fullname')}\nDOB: {data.get('dob')}"
    for aid in ADMIN_IDS:
        try:
            await context.bot.send_message(chat_id=aid, text=admin_message)
        except Exception as e:
            logging.warning(f"Не вдалося сповістити адміна {aid}: {e}")

    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Оформлення скасовано.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END

# --- Користувацькі команди ---
async def my_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, status, submitted_at FROM passports WHERE tg_user_id=? ORDER BY id DESC LIMIT 1", (uid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        await update.message.reply_text("У вас немає заявок на паспорт.")
        return
    pid, status, submitted_at = row
    await update.message.reply_text(f"Остання заявка #{pid}\nСтатус: {status}\nПодано: {submitted_at}")

# ========== Адмін: список pending ==========
async def list_pending(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in ADMIN_IDS:
        await update.message.reply_text("Доступ тільки для адмінів.")
        return

    rows = list_pending_passports()
    if not rows:
        await update.message.reply_text("Немає очікувальних заявок.")
        return

    texts = []
    for r in rows:
        pid, tg_uid, tg_un, fullname, dob, sub = r
        texts.append(f"#{pid}: @{tg_un or '—'} ({tg_uid}) — {fullname} — {dob} — {sub}")
    message = "Очікувальні заявки:\n\n" + "\n".join(texts)
    await update.message.reply_text(message)

async def approve_passport(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in ADMIN_IDS:
        await update.message.reply_text("Доступ тільки для адмінів.")
        return

    # очікуємо аргумент: id
    args = context.args
    if not args:
        await update.message.reply_text("Використання: /approve <passport_id>")
        return
    try:
        pid = int(args[0])
    except ValueError:
        await update.message.reply_text("Невірний id.")
        return

    row = get_passport(pid)
    if not row:
        await update.message.reply_text("Заявка не знайдена.")
        return

    # оновлюємо статус і генеруємо картку
    update_passport_status(pid, "approved")
    card = create_card_for_passport(pid)

    # повідомити власника
    tg_user_id = row[2]  # оскільки SELECT * => індекси: 0 id,1 tg_user_id,2 tg_username? Wait: check schema order: id, tg_user_id, tg_username,...
    # Actually our schema: id(0), tg_user_id(1), tg_username(2), fullname(3)...
    tg_user = row[1]  # tg_user_id is index 1
    try:
        await context.bot.send_message(
            chat_id=tg_user,
            text=(
                f"Ваша заявка #{pid} схвалена ✅\n\n"
                f"Вам видано мілофонську карту (₥D):\n"
                f"Номер: {card['card_number']}\n"
                f"CVV: {card['cvv']}\n"
                f"Термін дії: {card['expires']}\n\n"
                "Зберігайте інформацію в безпеці."
            ),
        )
    except Exception as e:
        logging.warning(f"Не вдалось надіслати повідомлення власнику заявки {pid}: {e}")

    await update.message.reply_text(f"Заявка #{pid} схвалена. Карта згенерована.")

async def reject_passport(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in ADMIN_IDS:
        await update.message.reply_text("Доступ тільки для адмінів.")
        return
    args = context.args
    if not args:
        await update.message.reply_text("Використання: /reject <passport_id>")
        return
    try:
        pid = int(args[0])
    except ValueError:
        await update.message.reply_text("Невірний id.")
        return
    row = get_passport(pid)
    if not row:
        await update.message.reply_text("Заявка не знайдена.")
        return
    update_passport_status(pid, "rejected")
    tg_user = row[1]
    try:
        await context.bot.send_message(chat_id=tg_user, text=f"Ваша заявка #{pid} була відхилена.")
    except Exception:
        pass
    await update.message.reply_text(f"Заявка #{pid} відхилена.")

# ========== Conversation handler entry points mapping ==========
def build_conv_handler():
    conv = ConversationHandler(
        entry_points=[CommandHandler("apply_passport", apply_passport_start)],
        states={
            ASK_FULLNAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_dob)],
            ASK_DOB: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_photo)],
            ASK_PHOTO: [MessageHandler(filters.PHOTO, ask_flag)],
            ASK_FLAG: [
                MessageHandler(filters.PHOTO, ask_notes),
                MessageHandler(filters.Regex("(?i)пропустити") | filters.TEXT & ~filters.COMMAND, ask_notes),
            ],
            ASK_NOTES: [MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_submit)],
            CONFIRM_SUBMIT: [MessageHandler(filters.Regex("(?i)^(так|т|yes|y)$") | filters.Regex("(?i)^(ні|n|no)$") | filters.TEXT, submit_final)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        conversation_timeout=600,
    )
    return conv

# ========== Main ==========
def main():
    init_storage()
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # Основні команди
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("my_status", my_status))

    # Адмін
    app.add_handler(CommandHandler("list_pending", list_pending))
    app.add_handler(CommandHandler("approve", approve_passport))
    app.add_handler(CommandHandler("reject", reject_passport))

    # Conversation (apply)
    app.add_handler(build_conv_handler())

    logging.info("Бот запущено (polling).")
    app.run_polling()

if __name__ == "__main__":
    main()
