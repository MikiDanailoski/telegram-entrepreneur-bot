#!/usr/bin/env python3
"""
Telegram Entrepreneurship Content Bot
- Schedules and posts unique tips/ideas to a Telegram channel
- Lets you manage a queue of ideas (add/list/delete)
- Can post immediately or on a daily schedule
- Stores data in SQLite (file: data.db)
Requirements: see requirements.txt
Python >= 3.9 recommended
"""

import os
import logging
import sqlite3
from contextlib import closing
from datetime import time, datetime, timezone

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters
)

DB_PATH = os.getenv("DB_PATH", "data.db")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")  # required
CHANNEL_ID = os.getenv("CHANNEL_ID")  # required: e.g. -1001234567890
ADMIN_USERNAMES = set([u.strip().lower() for u in os.getenv("ADMIN_USERNAMES", "").split(",") if u.strip()])

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

SQL_SCHEMA = """
CREATE TABLE IF NOT EXISTS ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    posted_at TIMESTAMP
);
"""

def init_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        with conn:
            conn.execute(SQL_SCHEMA)

def is_admin(update: Update) -> bool:
    if not ADMIN_USERNAMES:
        # if no admins specified, allow everyone (useful for 1:1 bot use)
        return True
    user = update.effective_user
    return (user and user.username and user.username.lower() in ADMIN_USERNAMES)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Здраво! Јас сум бот за претприемништво.\n"
        "Команди:\n"
        "/addidea <твоја идеја> – додај нова идеја\n"
        "/listideas – покажи 10 следни идеи во редица\n"
        "/delidea <id> – избриши идеја\n"
        "/postnow – објави веднаш следна идеја\n"
        "/schedule_daily HH:MM – секојдневно објавување во определено време (локално време на серверот)\n"
        "/unschedule – прекини дневен распоред\n"
        "/help – преглед на команди"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

def format_post(text: str) -> str:
    footer = "\n\n#претприемништво #совет #startup #бизнис"
    return text.strip() + footer

def next_idea(conn: sqlite3.Connection):
    row = conn.execute("SELECT id, text FROM ideas WHERE used=0 ORDER BY id ASC LIMIT 1").fetchone()
    return row

def mark_used(conn: sqlite3.Connection, idea_id: int):
    conn.execute("UPDATE ideas SET used=1, posted_at=CURRENT_TIMESTAMP WHERE id=?", (idea_id,))

async def post_to_channel(context: ContextTypes.DEFAULT_TYPE, the_text: str):
    if not CHANNEL_ID:
        logger.error("CHANNEL_ID is not set")
        return
    await context.bot.send_message(chat_id=int(CHANNEL_ID), text=the_text, parse_mode=ParseMode.HTML, disable_web_page_preview=True)

async def postnow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await update.message.reply_text("⛔️ Немаш дозвола за оваа команда.")
    with closing(sqlite3.connect(DB_PATH)) as conn:
        row = next_idea(conn)
        if not row:
            return await update.message.reply_text("Нема идеи во редицата. Додај со /addidea.")
        idea_id, text = row
        the_text = format_post(text)
        await post_to_channel(context, the_text)
        with conn:
            mark_used(conn, idea_id)
        await update.message.reply_text(f"✅ Објавено во каналот (idea #{idea_id}).")

async def addidea(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await update.message.reply_text("⛔️ Немаш дозвола за оваа команда.")
    if not context.args:
        return await update.message.reply_text("Користење: /addidea твојата идеја...")
    text = " ".join(context.args).strip()
    with closing(sqlite3.connect(DB_PATH)) as conn:
        with conn:
            conn.execute("INSERT INTO ideas(text) VALUES (?)", (text,))
            rowid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    await update.message.reply_text(f"➕ Додадено (id {rowid}).")

async def listideas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        rows = conn.execute("SELECT id, text FROM ideas WHERE used=0 ORDER BY id ASC LIMIT 10").fetchall()
        if not rows:
            return await update.message.reply_text("Редицата е празна. Додај нови идеи со /addidea.")
        lines = [f"{r[0]}. {r[1][:120]}{'…' if len(r[1])>120 else ''}" for r in rows]
        await update.message.reply_text("Следни идеи:\n" + "\n".join(lines))

async def delidea(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await update.message.reply_text("⛔️ Немаш дозвола за оваа команда.")
    if not context.args or not context.args[0].isdigit():
        return await update.message.reply_text("Користење: /delidea <id>")
    idea_id = int(context.args[0])
    with closing(sqlite3.connect(DB_PATH)) as conn:
        with conn:
            cur = conn.execute("DELETE FROM ideas WHERE id=? AND used=0", (idea_id,))
            if cur.rowcount == 0:
                return await update.message.reply_text("Не пронајдов таква неискористена идеја.")
    await update.message.reply_text(f"🗑️ Избришана идеја {idea_id}.")

def parse_time(s: str):
    hh, mm = s.split(":")
    return time(hour=int(hh), minute=int(mm))

async def schedule_daily(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await update.message.reply_text("⛔️ Немаш дозвола за оваа команда.")
    if not context.args:
        return await update.message.reply_text("Користење: /schedule_daily HH:MM")
    try:
        at = parse_time(context.args[0])
    except Exception:
        return await update.message.reply_text("Невалидно време. Пример: /schedule_daily 09:30")
    # remove existing job
    for job in context.job_queue.jobs():
        if job.name == "daily_post":
            job.schedule_removal()
    context.job_queue.run_daily(daily_job, at, name="daily_post")
    await update.message.reply_text(f"🗓️ Дневно објавување поставено за {context.args[0]} (серверско време).")

async def unschedule(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await update.message.reply_text("⛔️ Немаш дозвола за оваа команда.")
    removed = False
    for job in context.job_queue.jobs():
        if job.name == "daily_post":
            job.schedule_removal()
            removed = True
    await update.message.reply_text("⏹️ Распоредот е прекинат." if removed else "Нема активен распоред.")

async def daily_job(context: ContextTypes.DEFAULT_TYPE):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        row = next_idea(conn)
        if not row:
            logger.info("No ideas to post.")
            return
        idea_id, text = row
        the_text = format_post(text)
        await post_to_channel(context, the_text)
        with conn:
            mark_used(conn, idea_id)
        logger.info(f"Posted scheduled idea #{idea_id} at {datetime.now(timezone.utc)}")

async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Командата не е препознаена. /help за листа.")

def load_seed_csv(csv_path: str):
    import csv
    if not os.path.exists(csv_path):
        return 0
    count = 0
    with closing(sqlite3.connect(DB_PATH)) as conn, open(csv_path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        with conn:
            for row in reader:
                txt = row.get("text") or row.get("idea") or ""
                txt = txt.strip()
                if txt:
                    conn.execute("INSERT INTO ideas(text) VALUES (?)", (txt,))
                    count += 1
    return count

def main():
    if not TELEGRAM_TOKEN:
        raise SystemExit("Please set TELEGRAM_TOKEN env var")
    if not CHANNEL_ID:
        raise SystemExit("Please set CHANNEL_ID env var (e.g. -1001234567890)")
    init_db()

    seed_file = os.getenv("SEED_FILE", "ideas_seed.csv")
    if os.path.exists(seed_file):
        added = load_seed_csv(seed_file)
        if added:
            logger.info("Seeded %d ideas from %s", added, seed_file)
        os.remove(seed_file)

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("postnow", postnow))
    app.add_handler(CommandHandler("addidea", addidea))
    app.add_handler(CommandHandler("listideas", listideas))
    app.add_handler(CommandHandler("delidea", delidea))
    app.add_handler(CommandHandler("schedule_daily", schedule_daily))
    app.add_handler(CommandHandler("unschedule", unschedule))
    app.add_handler(MessageHandler(filters.COMMAND, unknown))

    logger.info("Bot started. Listening...")
    app.run_polling(close_loop=False)

if __name__ == "__main__":
    main()
