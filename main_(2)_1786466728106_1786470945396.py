"""
Typing Challenge Telegram Bot

Lightweight single-file bot for groups and private chats.
Run with:
    python main.py

Required environment variables:
    BOT_TOKEN  - Telegram bot token from BotFather
    OWNER_ID   - numeric Telegram user id of the owner
"""

from __future__ import annotations

import logging
import os
import random
import re
import sqlite3
import time
from datetime import timedelta, timezone, datetime
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
DB_PATH = Path(os.getenv("DB_PATH", "typing_bot.sqlite3"))
DEV_HANDLE = "@krofullpower"
CHANNEL_HANDLE = os.getenv("CHANNEL_HANDLE", "@dlxfullpower").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/dlxfullpower").strip()

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
)
logger = logging.getLogger("typing-bot")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram.request").setLevel(logging.WARNING)


SECTIONS: dict[str, str] = {
    "تك": "كلمات تقنية",
    "طش": "كلمات سهلة",
    "صع": "كلمات صعبة",
    "ضد": "ضد النسخ",
    "ويك": "ويكيبيديا",
    "عش": "عشوائي",
    "مق": "مقالات متنوعة",
    "جر": "مقالات صحفية",
    "عك": "جمل عكسية",
    "دب سهل": "دبابة سهلة",
    "دب صعب": "دبابة صعبة",
    "جم": "جمل قصيرة",
}
COMMAND_ALIASES = {
    "مساعدة": "مساعدة",
    "help": "مساعدة",
    "احصائياتي": "احصائياتي",
    "إحصائياتي": "احصائياتي",
    "انجازاتي": "انجازاتي",
    "إنجازاتي": "انجازاتي",
    "معلوماتي": "معلوماتي",
    "توب": "توب",
    "جولة": "جولة",
    "مباراة": "مباراة",
    "إلغاء": "إلغاء",
    "الغاء": "إلغاء",
    "النشرة": "النشرة",
    "مقالات": "مقالات",
    "إيقاف التحدي": "إيقاف التحدي",
    "ايقاف التحدي": "إيقاف التحدي",
    "ات": "إيقاف التحدي",
}

DEFAULT_ARTICLES = [
    ("جم", "النجاح يبدأ بخطوة صغيرة تستمر كل يوم."),
    ("جم", "تعلم شيئًا جديدًا ثم شاركه مع من حولك."),
    ("تك", "دب(2) فن(4) صمت(4)"),
    ("تك", "بيت(2) قلم(2) شمس(3) كتاب(2)"),
    ("طش", "شنب انت روح يلا فيك"),
    ("طش", "كتاب قلم شمس بحر بيت ورد طريق"),
    ("صع", "الاستمرارية والانضباط يصنعان نتائج لا يصنعها الحماس وحده."),
    ("صع", "تتطور المهارة عندما نراجع الأخطاء ونحاول مرة أخرى."),
    ("ويك", "اللغة وسيلة للتواصل ونقل المعرفة بين الأجيال."),
    ("ويك", "تساعد القراءة على اكتشاف أفكار وتجارب من أماكن مختلفة."),
    ("جر", "تتغير المدن عندما يشارك سكانها في تحسين أحيائهم."),
    ("جر", "تحتاج المشاريع الناجحة إلى خطة واضحة وقياس مستمر للنتائج."),
    ("مق", "الوقت مورد محدود، لذلك تستحق المهام المهمة أفضل تركيز."),
    ("مق", "العمل الجماعي الجيد يجمع بين الاستماع والمبادرة والمسؤولية."),
    ("دب سهل", "ماء شجرة مدرسة سيارة نافذة حديقة."),
    ("دب صعب", "استراتيجية ابتكار استدامة مسؤولية احتمالات."),
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return utc_now().isoformat()


def db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def init_db() -> None:
    with db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT NOT NULL DEFAULT '',
                display_name TEXT NOT NULL DEFAULT '',
                best_wpm REAL NOT NULL DEFAULT 0,
                total_wpm REAL NOT NULL DEFAULT 0,
                best_accuracy REAL NOT NULL DEFAULT 0,
                total_tests INTEGER NOT NULL DEFAULT 0,
                successful_tests INTEGER NOT NULL DEFAULT 0,
                xp INTEGER NOT NULL DEFAULT 0,
                streak INTEGER NOT NULL DEFAULT 0,
                best_streak INTEGER NOT NULL DEFAULT 0,
                last_test_date TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                text TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'built-in',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_articles_section ON articles(section);
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                section TEXT NOT NULL,
                elapsed REAL NOT NULL,
                wpm REAL NOT NULL,
                cpm REAL NOT NULL,
                accuracy REAL NOT NULL,
                errors INTEGER NOT NULL,
                successful INTEGER NOT NULL DEFAULT 0,
                challenge_id TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            );
            CREATE INDEX IF NOT EXISTS idx_results_created ON results(created_at);
            CREATE INDEX IF NOT EXISTS idx_results_user ON results(user_id);
            CREATE TABLE IF NOT EXISTS achievements (
                user_id INTEGER NOT NULL,
                achievement TEXT NOT NULL,
                earned_at TEXT NOT NULL,
                PRIMARY KEY(user_id, achievement),
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            );
            CREATE TABLE IF NOT EXISTS group_settings (
                chat_id INTEGER PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS user_section_settings (
                user_id INTEGER NOT NULL,
                section TEXT NOT NULL,
                item_count INTEGER NOT NULL DEFAULT 3,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(user_id, section),
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            );
            CREATE TABLE IF NOT EXISTS bot_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chats (
                chat_id INTEGER PRIMARY KEY,
                chat_type TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                username TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_chats_active ON chats(active);
            CREATE TABLE IF NOT EXISTS challenges (
                id TEXT PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                challenger_id INTEGER NOT NULL,
                opponent_id INTEGER NOT NULL,
                section TEXT NOT NULL,
                text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                challenger_wpm REAL,
                challenger_accuracy REAL,
                opponent_wpm REAL,
                opponent_accuracy REAL,
                created_at TEXT NOT NULL
            );
            """
        )
        migrated = connection.execute(
            "SELECT 1 FROM bot_settings WHERE setting_key='default_content_v2'"
        ).fetchone()
        if not migrated:
            if connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 0:
                connection.executemany(
                    "INSERT INTO articles(section, text, source, created_at) VALUES (?, ?, ?, ?)",
                    [(section, text, "built-in", now_iso()) for section, text in DEFAULT_ARTICLES],
                )
            else:
                for default_section in ("تك", "طش"):
                    connection.execute(
                        "DELETE FROM articles WHERE section=? AND source='built-in'",
                        (default_section,),
                    )
                    connection.executemany(
                        "INSERT INTO articles(section, text, source, created_at) VALUES (?, ?, ?, ?)",
                        [
                            (section, text, "built-in", now_iso())
                            for section, text in DEFAULT_ARTICLES
                            if section == default_section
                        ],
                    )
            connection.execute(
                """
                INSERT INTO bot_settings(setting_key, setting_value, updated_at)
                VALUES ('default_content_v2', '1', ?)
                """,
                (now_iso(),),
            )


def ensure_user(user: Any) -> None:
    display_name = (user.full_name or user.first_name or "لاعب").strip()
    username = (user.username or "").strip()
    with db() as connection:
        connection.execute(
            """
            INSERT INTO users(user_id, username, display_name, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,
            display_name=excluded.display_name
            """,
            (user.id, username, display_name, now_iso()),
        )


def ensure_chat(chat: Any) -> None:
    title = (getattr(chat, "title", None) or getattr(chat, "full_name", None) or "").strip()
    username = (getattr(chat, "username", None) or "").strip()
    timestamp = now_iso()
    with db() as connection:
        connection.execute(
            """
            INSERT INTO chats(chat_id, chat_type, title, username, active, created_at, last_seen_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                chat_type=excluded.chat_type,
                title=excluded.title,
                username=excluded.username,
                active=1,
                last_seen_at=excluded.last_seen_at
            """,
            (chat.id, chat.type, title, username, timestamp, timestamp),
        )


def canonical_section(value: str) -> str | None:
    cleaned = " ".join(value.strip().split())
    if cleaned in SECTIONS:
        return cleaned
    return None


def get_article(section: str, requested_count: int | None = None) -> sqlite3.Row | None:
    with db() as connection:
        return connection.execute(
            "SELECT * FROM articles WHERE section=? ORDER BY RANDOM() LIMIT 1", (section,)
        ).fetchone()


def get_section_tokens(section: str) -> list[str]:
    """Build one word pool from every message saved in the selected section."""
    with db() as connection:
        rows = connection.execute(
            "SELECT text FROM articles WHERE section=? ORDER BY id", (section,)
        ).fetchall()
    tokens: list[str] = []
    for row in rows:
        tokens.extend(normalize_challenge_text(row["text"]).split())
    return [token for token in tokens if token]


def random_section_text(section: str, item_count: int) -> str:
    """Pick words randomly across all saved messages in a section."""
    tokens = get_section_tokens(section)
    if not tokens:
        return ""
    item_count = valid_item_count(item_count)
    if len(tokens) >= item_count:
        selected = random.sample(tokens, item_count)
    else:
        selected = tokens[:]
        selected.extend(random.choice(tokens) for _ in range(item_count - len(tokens)))
        random.shuffle(selected)
    return " ".join(selected)


def get_section_setting(user_id: int, section: str) -> int:
    with db() as connection:
        row = connection.execute(
            "SELECT item_count FROM user_section_settings WHERE user_id=? AND section=?",
            (user_id, section),
        ).fetchone()
    return int(row["item_count"]) if row else 3


def set_section_setting(user_id: int, section: str, item_count: int) -> None:
    with db() as connection:
        connection.execute(
            """
            INSERT INTO user_section_settings(user_id, section, item_count, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, section) DO UPDATE SET
                item_count=excluded.item_count, updated_at=excluded.updated_at
            """,
            (user_id, section, item_count, now_iso()),
        )


def get_bot_setting(key: str, default: str = "") -> str:
    with db() as connection:
        row = connection.execute(
            "SELECT setting_value FROM bot_settings WHERE setting_key=?", (key,)
        ).fetchone()
    return row["setting_value"] if row else default


def set_bot_setting(key: str, value: str) -> None:
    with db() as connection:
        connection.execute(
            """
            INSERT INTO bot_settings(setting_key, setting_value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(setting_key) DO UPDATE SET
                setting_value=excluded.setting_value, updated_at=excluded.updated_at
            """,
            (key, value, now_iso()),
        )


def mandatory_subscription_enabled() -> bool:
    return get_bot_setting("mandatory_subscription", "0") == "1"


def mandatory_subscription_channel() -> str:
    return get_bot_setting("mandatory_subscription_channel", CHANNEL_HANDLE) or CHANNEL_HANDLE


def mandatory_subscription_url() -> str:
    return get_bot_setting("mandatory_subscription_url", CHANNEL_URL) or CHANNEL_URL


def decorate(text: str) -> str:
    # Intentionally simple: direct comparison is the point of the strict section.
    return f"「 {text} 」"


def normalize_challenge_text(text: str) -> str:
    return " ".join(text.split())


def first_challenge_word(text: str) -> str:
    """Return the first comparable word from a challenge or an answer."""
    normalized = normalize_challenge_text(text.replace("~", " "))
    return normalized.split(" ", 1)[0] if normalized else ""


def starts_with_challenge_word(expected: str, answer: str) -> bool:
    """Only accept an answer once it starts with the challenge's first word."""
    expected_word = first_challenge_word(expected)
    answer_word = first_challenge_word(answer)
    return bool(expected_word) and answer_word == expected_word


def protected_prompt(text: str) -> str:
    """Add visible separators to the displayed prompt, not to the answer."""
    normalized = normalize_challenge_text(text)
    return " ~ ".join(normalized.split(" ")) if normalized else ""


def expand_repeat_text(text: str, requested_count: int | None = None) -> str:
    expanded: list[str] = []
    source_tokens = normalize_challenge_text(text).split(" ")
    if requested_count is not None:
        requested_count = max(1, min(requested_count, 100))
        source_tokens = [
            source_tokens[index % len(source_tokens)] for index in range(requested_count)
        ]
    for token in source_tokens:
        match = re.fullmatch(r"(.+)\((\d+)\)", token)
        if match:
            word, repeat_count = match.groups()
            expanded.extend([word] * int(repeat_count))
        else:
            expanded.append(token)
    return " ".join(expanded)


def reverse_sentence_words(text: str) -> str:
    return " ".join(normalize_challenge_text(text).split(" ")[::-1])


def select_challenge_tokens(text: str, item_count: int) -> str:
    tokens = normalize_challenge_text(text).split(" ")
    if not tokens:
        return ""
    item_count = max(1, min(item_count, 100))
    return " ".join(tokens[index % len(tokens)] for index in range(item_count))


def build_prompt(
    section: str, article: sqlite3.Row | dict[str, Any], requested_count: int | None = None
) -> str:
    item_count = requested_count or 3
    text = random_section_text(section, item_count)
    if not text:
        text = normalize_challenge_text(article["text"])
    if section == "ضد":
        text = decorate(text)
    return text


def valid_item_count(value: int) -> int:
    return max(1, min(value, 100))


def get_user(user_id: int) -> sqlite3.Row:
    with db() as connection:
        return connection.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()


def level_info(xp: int) -> tuple[int, int, int]:
    level = xp // 100 + 1
    current = xp % 100
    return level, current, 100


def format_user_name(row: sqlite3.Row | None) -> str:
    if not row:
        return "لاعب"
    return f"@{row['username']}" if row["username"] else row["display_name"]


def calculate_result(expected: str, answer: str, elapsed: float) -> dict[str, float | int | bool]:
    expected = normalize_challenge_text(expected.replace("~", " "))
    answer = normalize_challenge_text(answer.replace("~", " "))
    elapsed = max(float(elapsed), 0.25)
    compared_length = max(len(expected), len(answer))
    correct = sum(
        1 for index in range(min(len(expected), len(answer))) if expected[index] == answer[index]
    )
    errors = compared_length - correct
    accuracy = round(max(0.0, min(100.0, correct / max(len(expected), 1) * 100)), 2)
    minutes = elapsed / 60
    wpm = round(len(expected.split()) / minutes, 2)
    cpm = round(len(answer) / minutes, 2)
    successful = accuracy >= 80 and errors <= max(3, int(len(expected) * 0.1))
    return {
        "elapsed": round(elapsed, 2),
        "wpm": wpm,
        "cpm": cpm,
        "accuracy": accuracy,
        "errors": errors,
        "successful": successful,
    }


def save_result(
    user_id: int,
    chat_id: int,
    section: str,
    result: dict[str, float | int | bool],
    challenge_id: str | None = None,
) -> tuple[int, bool, bool]:
    successful = bool(result["successful"])
    row = get_user(user_id)
    old_level = level_info(row["xp"])[0]
    xp_gain = (
        max(5, min(100, int(float(result["wpm"]) * 0.6 + float(result["accuracy"]) * 0.4 / 2)))
        if successful
        else 0
    )
    today = utc_now().date().isoformat()
    if successful:
        if row["last_test_date"] == today:
            streak = row["streak"]
        elif row["last_test_date"] == (utc_now().date() - timedelta(days=1)).isoformat():
            streak = row["streak"] + 1
        else:
            streak = 1
    else:
        streak = max(0, row["streak"] - 1)
    best_streak = max(row["best_streak"], streak)
    with db() as connection:
        connection.execute(
            """
            INSERT INTO results(user_id, chat_id, section, elapsed, wpm, cpm, accuracy,
                                errors, successful, challenge_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                chat_id,
                section,
                result["elapsed"],
                result["wpm"],
                result["cpm"],
                result["accuracy"],
                result["errors"],
                int(successful),
                challenge_id,
                now_iso(),
            ),
        )
        connection.execute(
            """
            UPDATE users SET best_wpm=?, total_wpm=?, best_accuracy=?, total_tests=?,
                successful_tests=?, xp=?, streak=?, best_streak=?, last_test_date=?
            WHERE user_id=?
            """,
            (
                max(row["best_wpm"], float(result["wpm"])),
                row["total_wpm"] + float(result["wpm"]),
                max(row["best_accuracy"], float(result["accuracy"])),
                row["total_tests"] + 1,
                row["successful_tests"] + int(successful),
                row["xp"] + xp_gain,
                streak,
                best_streak,
                today if successful else row["last_test_date"],
                user_id,
            ),
        )
    new_level = level_info(row["xp"] + xp_gain)[0]
    unlocked = new_level > old_level
    check_achievements(user_id)
    return xp_gain, unlocked, successful


def check_achievements(user_id: int) -> None:
    row = get_user(user_id)
    candidates: list[tuple[str, bool]] = [
        ("أول اختبار", row["total_tests"] >= 1),
        ("سرعة 40 WPM", row["best_wpm"] >= 40),
        ("سرعة 60 WPM", row["best_wpm"] >= 60),
        ("دقة كاملة", row["best_accuracy"] >= 100),
        ("عشرة اختبارات", row["total_tests"] >= 10),
        ("سلسلة 7", row["best_streak"] >= 7),
    ]
    with db() as connection:
        for name, condition in candidates:
            if condition:
                connection.execute(
                    "INSERT OR IGNORE INTO achievements(user_id, achievement, earned_at) VALUES (?, ?, ?)",
                    (user_id, name, now_iso()),
                )


def top_rows(period: str) -> list[sqlite3.Row]:
    if period == "اليوم":
        start = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "الأسبوع":
        start = utc_now() - timedelta(days=7)
    else:
        start = utc_now() - timedelta(days=30)
    with db() as connection:
        return connection.execute(
            """
            SELECT u.display_name, u.username, MAX(r.wpm) AS wpm,
                   MAX(r.accuracy) AS accuracy
            FROM results r JOIN users u ON u.user_id=r.user_id
            WHERE r.successful=1 AND r.created_at >= ?
            GROUP BY r.user_id
            ORDER BY wpm DESC, accuracy DESC LIMIT 10
            """,
            (start.isoformat(),),
        ).fetchall()


def ranking_position(user_id: int) -> int:
    with db() as connection:
        rows = connection.execute(
            "SELECT user_id FROM users ORDER BY best_wpm DESC, best_accuracy DESC"
        ).fetchall()
    for index, row in enumerate(rows, 1):
        if row["user_id"] == user_id:
            return index
    return len(rows) + 1


def group_enabled(chat_id: int) -> bool:
    with db() as connection:
        row = connection.execute(
            "SELECT enabled FROM group_settings WHERE chat_id=?", (chat_id,)
        ).fetchone()
        if row is None:
            connection.execute(
                "INSERT OR IGNORE INTO group_settings(chat_id, enabled, created_at) VALUES (?, 1, ?)",
                (chat_id, now_iso()),
            )
            return True
        return bool(row["enabled"])


def is_owner(user_id: int) -> bool:
    return user_id == OWNER_ID and OWNER_ID != 0


def is_group(update: Update) -> bool:
    return bool(update.effective_chat and update.effective_chat.type in (ChatType.GROUP, ChatType.SUPERGROUP))


def command_text(update: Update) -> str:
    raw_text = raw_message_text(update)
    if not raw_text.startswith("/"):
        return raw_text
    parts = raw_text[1:].split(maxsplit=1)
    command = parts[0].split("@", 1)[0]
    return " ".join([command, parts[1]]) if len(parts) > 1 else command


def raw_message_text(update: Update) -> str:
    return (
        update.effective_message.text
        or update.effective_message.caption
        or ""
    ).strip()


def parse_section_and_count(text: str) -> tuple[str | None, int | None]:
    """Parse only a complete section command, optionally followed by a count.

    A normal group message may contain a section name as its first word.  It
    must not start a game unless the whole message is a valid command such as
    ``تك`` or ``تك 5``.
    """
    parts = text.split()
    if not parts:
        return None, None
    for section in SECTIONS:
        section_parts = section.split()
        if parts[: len(section_parts)] != section_parts:
            continue
        remaining = parts[len(section_parts) :]
        if not remaining:
            return section, None
        if len(remaining) == 1 and remaining[0].isdigit():
            return section, int(remaining[0])
    return None, None


def command_section_alias(text: str) -> str:
    """Return the user-facing command without its optional bot mention."""
    return text.strip().lstrip("/").split("@", 1)[0].strip()


def help_message() -> str:
    return (
        "اختبار سرعة الكتابة\n\n"
        "ابدأ اختبارًا بإرسال أحد الأقسام:\n"
        "تك، طش، صع، ضد، ويك، عش، مق، جر، عك، دب سهل، دب صعب، جم\n"
        "في المجموعة يمكنك استخدام الأمر مع الشرطة مثل: /طش أو /تك 5، "
        "أما الرسائل العادية فلا يرد عليها البوت.\n"
        "لحفظ عدد الكلمات لكل قسم اكتب مثلًا: تك 5 أو طش 10، وسيرد البوت: تم الحفظ.\n"
        "بعدها اكتب اسم القسم وحده ليعرض لك العدد المحفوظ.\n\n"
        "الأوامر الشخصية:\n"
        "معلوماتي · احصائياتي · انجازاتي · توب · جولة · تحدي @user · مباراة\n"
        "النشرة · إلغاء · مساعدة\n\n"
        "يبدأ الوقت عند ظهور النص. أرسل النص كما هو ثم ستظهر السرعة والدقة.\n\n"
        f"Developer: {DEV_HANDLE}\n"
        f"Channel: {CHANNEL_HANDLE}"
    )


def start_message() -> str:
    return help_message()


async def send_profile(update: Update) -> None:
    row = get_user(update.effective_user.id)
    level, current, needed = level_info(row["xp"])
    position = ranking_position(update.effective_user.id)
    average = row["total_wpm"] / row["total_tests"] if row["total_tests"] else 0
    await update.effective_message.reply_text(
        f"معلومات {format_user_name(row)}\n\n"
        f"أفضل WPM: {row['best_wpm']:.2f}\n"
        f"متوسط WPM: {average:.2f}\n"
        f"أفضل دقة: {row['best_accuracy']:.2f}%\n"
        f"Streak: {row['streak']} (أفضل: {row['best_streak']})\n"
        f"المركز: #{position}\n"
        f"Level {level} — {current}/{needed} XP\n"
        f"الاختبارات: {row['total_tests']} | الناجحة: {row['successful_tests']}"
    )


async def send_stats(update: Update) -> None:
    row = get_user(update.effective_user.id)
    success_rate = row["successful_tests"] / row["total_tests"] * 100 if row["total_tests"] else 0
    await update.effective_message.reply_text(
        f"إحصائياتك\n\n"
        f"عدد الاختبارات: {row['total_tests']}\n"
        f"اختبارات ناجحة: {row['successful_tests']}\n"
        f"نسبة النجاح: {success_rate:.1f}%\n"
        f"أفضل سرعة: {row['best_wpm']:.2f} WPM\n"
        f"أفضل دقة: {row['best_accuracy']:.2f}%\n"
        f"XP: {row['xp']}\n"
        f"السلسلة الحالية: {row['streak']}"
    )


async def send_achievements(update: Update) -> None:
    with db() as connection:
        rows = connection.execute(
            "SELECT achievement FROM achievements WHERE user_id=? ORDER BY earned_at",
            (update.effective_user.id,),
        ).fetchall()
    if not rows:
        await update.effective_message.reply_text("لم تحصل على إنجازات بعد. ابدأ أول جولة!")
        return
    await update.effective_message.reply_text(
        "إنجازاتك:\n\n" + "\n".join(f"• {row['achievement']}" for row in rows)
    )


async def send_top(update: Update) -> None:
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("اليوم", callback_data="top:اليوم"),
                InlineKeyboardButton("الأسبوع", callback_data="top:الأسبوع"),
                InlineKeyboardButton("الشهر", callback_data="top:الشهر"),
            ]
        ]
    )
    await update.effective_message.reply_text("اختر لوحة الترتيب:", reply_markup=keyboard)


async def render_top(period: str) -> str:
    rows = top_rows(period)
    if not rows:
        return f"توب {period}\n\nلا توجد نتائج ناجحة في هذه الفترة بعد."
    lines = [f"توب {period}", ""]
    for index, row in enumerate(rows, 1):
        name = f"@{row['username']}" if row["username"] else row["display_name"]
        lines.append(f"{index}. {name} — {row['wpm']:.2f} WPM | {row['accuracy']:.1f}%")
    return "\n".join(lines)


async def start_test(
    update: Update,
    section: str,
    requested_count: int | None = None,
    challenge_id: str | None = None,
    shared_started: float | None = None,
) -> None:
    if is_group(update) and not group_enabled(update.effective_chat.id) and not is_owner(update.effective_user.id):
        await update.effective_message.reply_text("الاختبارات التلقائية متوقفة في هذه المجموعة.")
        return
    article = get_article(section, requested_count)
    if not article:
        await update.effective_message.reply_text(
            f"لا توجد مقالات في قسم {section} حاليًا. يستطيع المالك إضافتها."
        )
        return
    item_count = valid_item_count(requested_count or get_section_setting(update.effective_user.id, section))
    prompt = build_prompt(section, article, item_count)
    expected = (
        expand_repeat_text(prompt)
        if section == "تك"
        else reverse_sentence_words(prompt)
        if section == "عك"
        else prompt
    )
    started = shared_started or time.monotonic()
    active_tests[(update.effective_chat.id, update.effective_user.id)] = {
        "section": section,
        "expected": expected,
        "started": started,
        "challenge_id": challenge_id,
    }
    display_prompt = prompt if section == "تك" else protected_prompt(prompt)
    await update.effective_message.reply_text(display_prompt)


active_tests: dict[tuple[int, int], dict[str, Any]] = {}
pending_challenges: dict[str, dict[str, Any]] = {}
owner_states: dict[int, dict[str, Any]] = {}


def owner_panel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("إضافة كلمات", callback_data="owner:add"),
                InlineKeyboardButton("إدارة الأقسام", callback_data="owner:manage"),
            ],
            [
                InlineKeyboardButton("إذاعة", callback_data="owner:broadcast"),
                InlineKeyboardButton("الاشتراك الإجباري", callback_data="owner:subscription"),
            ],
            [InlineKeyboardButton("تعيين قناة الاشتراك", callback_data="owner:subscription_channel")],
            [InlineKeyboardButton("إغلاق اللوحة", callback_data="owner:close")],
        ]
    )


def section_keyboard(prefix: str) -> InlineKeyboardMarkup:
    sections = list(SECTIONS)
    rows = [
        [
            InlineKeyboardButton(section, callback_data=f"{prefix}:{section}")
            for section in sections[index : index + 3]
        ]
        for index in range(0, len(sections), 3)
    ]
    rows.append([InlineKeyboardButton("رجوع", callback_data="owner:panel")])
    return InlineKeyboardMarkup(rows)


def owner_section_actions(section: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("إضافة مجموعة", callback_data=f"owner:addsection:{section}")],
            [InlineKeyboardButton("عرض وحذف", callback_data=f"owner:list:{section}")],
            [InlineKeyboardButton("رجوع", callback_data="owner:manage")],
        ]
    )


async def send_owner_panel(update: Update) -> None:
    await update.effective_message.reply_text(
        "لوحة تحكم المالك\n\nاختر العملية المطلوبة:",
        reply_markup=owner_panel_keyboard(),
    )


async def send_subscription_prompt(message: Any) -> None:
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("الاشتراك في القناة", url=mandatory_subscription_url())],
            [InlineKeyboardButton("تحقق من الاشتراك", callback_data="subscription:check")],
        ]
    )
    await message.reply_text(
        f"يجب الاشتراك في القناة أولًا لاستخدام البوت.\n{mandatory_subscription_channel()}\n\n"
        "بعد الاشتراك اضغط زر تحقق من الاشتراك.",
        reply_markup=keyboard,
    )


async def is_subscribed(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    try:
        member = await context.bot.get_chat_member(mandatory_subscription_channel(), user_id)
        return member.status in ("creator", "administrator", "member") or (
            member.status == "restricted" and bool(member.is_member)
        )
    except TelegramError:
        logger.warning("Could not verify channel subscription for user %s", user_id)
        return False


async def user_can_use_bot(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> bool:
    if is_owner(update.effective_user.id) or not mandatory_subscription_enabled():
        return True
    if await is_subscribed(update.effective_user.id, context):
        return True
    await send_subscription_prompt(update.effective_message)
    return False


def broadcast_users() -> list[int]:
    with db() as connection:
        return [
            row["user_id"]
            for row in connection.execute("SELECT user_id FROM users ORDER BY user_id")
        ]


async def broadcast_message(update: Update) -> None:
    user_ids = broadcast_users()
    sent = 0
    failed = 0
    for user_id in user_ids:
        if user_id == update.effective_user.id:
            continue
        try:
            await update.effective_message.copy(chat_id=user_id)
            sent += 1
        except TelegramError:
            failed += 1
    await update.effective_message.reply_text(
        f"انتهت الإذاعة.\nتم الإرسال: {sent}\nفشل الإرسال: {failed}"
    )


async def owner_state_input(update: Update, text: str) -> bool:
    state = owner_states.get(update.effective_user.id)
    if not state:
        return False
    action = state["action"]
    if action == "add_article":
        section = state["section"]
        article_text = text.strip()
        if not article_text:
            await update.effective_message.reply_text("النص فارغ. أرسل الكلمات مرة أخرى.")
            return True
        saved_tokens = len(normalize_challenge_text(article_text).split())
        with db() as connection:
            cursor = connection.execute(
                "INSERT INTO articles(section, text, source, created_at) VALUES (?, ?, ?, ?)",
                (section, article_text, "owner", now_iso()),
            )
        owner_states.pop(update.effective_user.id, None)
        await update.effective_message.reply_text(
            f"تم حفظ الرسالة رقم {cursor.lastrowid} في قسم {section}.\n"
            f"عدد الكلمات المضافة إلى مخزون القسم: {saved_tokens}\n\n"
            "سيتم اختيار الكلمات عشوائيًا من كامل مخزون هذا القسم.",
            reply_markup=owner_panel_keyboard(),
        )
        return True
    if action == "broadcast":
        owner_states.pop(update.effective_user.id, None)
        await broadcast_message(update)
        return True
    if action == "subscription_channel":
        value = text.strip()
        if "|" in value:
            channel, url = [part.strip() for part in value.split("|", 1)]
        else:
            channel, url = value, ""
        if not channel or not (
            channel.startswith("@") or channel.startswith("-100") or channel.isdigit()
        ):
            await update.effective_message.reply_text(
                "أرسل معرف القناة بهذا الشكل: @channel_username\n"
                "أو أرسل: @channel_username | https://t.me/channel_username"
            )
            return True
        if not channel.startswith("@") and not url:
            await update.effective_message.reply_text(
                "للقناة الخاصة أرسل المعرف والرابط معًا:\n"
                "-1001234567890 | https://t.me/+your_invite_link"
            )
            return True
        if not url:
            username = channel.removeprefix("@")
            url = f"https://t.me/{username}" if channel.startswith("@") else CHANNEL_URL
        set_bot_setting("mandatory_subscription_channel", channel)
        set_bot_setting("mandatory_subscription_url", url)
        owner_states.pop(update.effective_user.id, None)
        await update.effective_message.reply_text(
            f"تم حفظ قناة الاشتراك: {channel}",
            reply_markup=owner_panel_keyboard(),
        )
        return True
    return False


async def render_owner_section(section: str) -> tuple[str, InlineKeyboardMarkup]:
    with db() as connection:
        rows = connection.execute(
            "SELECT id, text FROM articles WHERE section=? ORDER BY id DESC LIMIT 20",
            (section,),
        ).fetchall()
    if not rows:
        body = f"قسم {section}\n\nلا توجد مجموعات كلمات محفوظة."
    else:
        body = f"قسم {section}\n\n" + "\n".join(
            f"{row['id']}: {row['text']}" for row in rows
        )
    buttons = [
        [InlineKeyboardButton(f"حذف {row['id']}", callback_data=f"owner:delete:{row['id']}")]
        for row in rows
    ]
    buttons.append([InlineKeyboardButton("إضافة مجموعة", callback_data=f"owner:addsection:{section}")])
    buttons.append([InlineKeyboardButton("رجوع", callback_data="owner:manage")])
    return body, InlineKeyboardMarkup(buttons)


async def handle_answer(update: Update) -> None:
    key = (update.effective_chat.id, update.effective_user.id)
    test = active_tests.get(key)
    if not test:
        return
    answer = (update.effective_message.text or "")
    if not starts_with_challenge_word(test["expected"], answer):
        return
    active_tests.pop(key, None)
    result = calculate_result(test["expected"], answer, time.monotonic() - test["started"])
    xp_gain, level_up, successful = save_result(
        update.effective_user.id,
        update.effective_chat.id,
        test["section"],
        result,
        test["challenge_id"],
    )
    status = "ناجح" if successful else "يحتاج تحسين"
    response = (
        f"{status}\n\n"
        f"الوقت: {result['elapsed']:.2f} ثانية\n"
        f"WPM: {result['wpm']:.2f}\n"
        f"CPM: {result['cpm']:.2f}\n"
        f"الدقة: {result['accuracy']:.2f}%\n"
        f"الأخطاء: {result['errors']}\n"
        f"+{xp_gain} XP\n"
        f"Streak: {get_user(update.effective_user.id)['streak']}"
    )
    if level_up:
        response += f"\n\nارتقيت إلى Level {level_info(get_user(update.effective_user.id)['xp'])[0]}!"
    await update.effective_message.reply_text(response)
    challenge_id = test.get("challenge_id")
    if challenge_id:
        await finish_challenge_submission(update, challenge_id, result)


def cancel_active_test(chat_id: int, user_id: int) -> None:
    """Remove the current test so a new section command can start immediately."""
    test = active_tests.pop((chat_id, user_id), None)
    if not test:
        return

    challenge_id = test.get("challenge_id")
    if not challenge_id:
        return

    challenge = pending_challenges.pop(challenge_id, None)
    if challenge:
        active_tests.pop((chat_id, challenge["challenger_id"]), None)
        active_tests.pop((chat_id, challenge["opponent_id"]), None)

    with db() as connection:
        connection.execute(
            "UPDATE challenges SET status='cancelled' "
            "WHERE id=? AND status IN ('pending', 'active')",
            (challenge_id,),
        )


async def finish_challenge_submission(
    update: Update, challenge_id: str, result: dict[str, float | int | bool]
) -> None:
    challenge = pending_challenges.get(challenge_id)
    if not challenge:
        return
    user_id = update.effective_user.id
    field = "challenger" if user_id == challenge["challenger_id"] else "opponent"
    challenge[f"{field}_wpm"] = float(result["wpm"])
    challenge[f"{field}_accuracy"] = float(result["accuracy"])
    with db() as connection:
        connection.execute(
            f"UPDATE challenges SET {field}_wpm=?, {field}_accuracy=? WHERE id=?",
            (result["wpm"], result["accuracy"], challenge_id),
        )
    other = "opponent" if field == "challenger" else "challenger"
    if challenge.get(f"{other}_wpm") is None:
        await update.effective_message.reply_text("تم تسجيل نتيجتك. بانتظار نتيجة اللاعب الآخر.")
        return
    challenger_score = challenge["challenger_wpm"] * (challenge["challenger_accuracy"] / 100)
    opponent_score = challenge["opponent_wpm"] * (challenge["opponent_accuracy"] / 100)
    if challenger_score == opponent_score:
        winner = "تعادل"
    else:
        winner_id = (
            challenge["challenger_id"]
            if challenger_score > opponent_score
            else challenge["opponent_id"]
        )
        winner = format_user_name(get_user(winner_id))
    with db() as connection:
        connection.execute("UPDATE challenges SET status='finished' WHERE id=?", (challenge_id,))
    await update.effective_message.reply_text(
        "انتهت المباراة!\n\n"
        f"النتيجة: {winner}\n"
        f"اللاعب الأول: {challenge['challenger_wpm']:.2f} WPM | {challenge['challenger_accuracy']:.1f}%\n"
        f"اللاعب الثاني: {challenge['opponent_wpm']:.2f} WPM | {challenge['opponent_accuracy']:.1f}%"
    )
    pending_challenges.pop(challenge_id, None)


def cancel_previous_challenges(chat_id: int, challenger_id: int) -> None:
    """Cancel older challenges sent by this user in the same group."""
    challenge_ids: set[str] = set()

    for challenge_id, challenge in list(pending_challenges.items()):
        if (
            challenge["chat_id"] == chat_id
            and challenge["challenger_id"] == challenger_id
        ):
            challenge_ids.add(challenge_id)
            pending_challenges.pop(challenge_id, None)
            active_tests.pop((chat_id, challenge["challenger_id"]), None)
            active_tests.pop((chat_id, challenge["opponent_id"]), None)

    with db() as connection:
        rows = connection.execute(
            """
            SELECT id FROM challenges
            WHERE chat_id=? AND challenger_id=? AND status='pending'
            """,
            (chat_id, challenger_id),
        ).fetchall()
        challenge_ids.update(row["id"] for row in rows)
        connection.execute(
            """
            UPDATE challenges
            SET status='cancelled'
            WHERE chat_id=? AND challenger_id=? AND status='pending'
            """,
            (chat_id, challenger_id),
        )

    if challenge_ids:
        for key, test in list(active_tests.items()):
            if test.get("challenge_id") in challenge_ids:
                active_tests.pop(key, None)


async def create_challenge(update: Update, target_id: int, target_name: str) -> None:
    if not is_group(update):
        await update.effective_message.reply_text("التحديات تعمل داخل المجموعات.")
        return
    if target_id == update.effective_user.id:
        await update.effective_message.reply_text("لا يمكنك تحدي نفسك.")
        return
    challenge_id = f"{update.effective_chat.id}:{update.effective_user.id}:{int(time.time() * 1000)}"
    article = get_article("طش")
    if not article:
        await update.effective_message.reply_text("لا توجد مقالات متاحة للتحدي.")
        return
    cancel_previous_challenges(update.effective_chat.id, update.effective_user.id)
    challenge = {
        "chat_id": update.effective_chat.id,
        "challenger_id": update.effective_user.id,
        "opponent_id": target_id,
        "section": "طش",
        "text": article["text"],
        "challenger_wpm": None,
        "challenger_accuracy": None,
        "opponent_wpm": None,
        "opponent_accuracy": None,
    }
    pending_challenges[challenge_id] = challenge
    with db() as connection:
        connection.execute(
            """
            INSERT INTO challenges(id, chat_id, challenger_id, opponent_id, section, text, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                challenge_id,
                challenge["chat_id"],
                challenge["challenger_id"],
                target_id,
                challenge["section"],
                challenge["text"],
                now_iso(),
            ),
        )
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("قبول التحدي", callback_data=f"challenge:accept:{challenge_id}"),
                InlineKeyboardButton("رفض", callback_data=f"challenge:decline:{challenge_id}"),
            ]
        ]
    )
    await update.effective_message.reply_text(
        f"تحدي جديد إلى {target_name}\n"
        f"من: {format_user_name(get_user(update.effective_user.id))}\n"
        "اضغط قبول للبدء.",
        reply_markup=keyboard,
    )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    if data == "subscription:check":
        if await is_subscribed(query.from_user.id, context):
            await query.edit_message_text("تم التحقق. يمكنك الآن استخدام البوت.")
        else:
            await query.message.reply_text("لم يتم العثور على اشتراكك في القناة بعد.")
        return
    if data.startswith("owner:"):
        if not is_owner(query.from_user.id):
            await query.message.reply_text("هذا الزر مخصص للمالك.")
            return
        action = data.split(":")
        if action[1] == "panel":
            await query.edit_message_text(
                "لوحة تحكم المالك\n\nاختر العملية المطلوبة:",
                reply_markup=owner_panel_keyboard(),
            )
            return
        if action[1] == "close":
            owner_states.pop(query.from_user.id, None)
            await query.edit_message_text("تم إغلاق لوحة التحكم.")
            return
        if action[1] == "add":
            await query.edit_message_text(
                "اختر القسم الذي تريد إضافة مجموعة كلمات إليه:",
                reply_markup=section_keyboard("owner:addsection"),
            )
            return
        if action[1] == "manage":
            await query.edit_message_text(
                "اختر القسم لإدارته:",
                reply_markup=section_keyboard("owner:section"),
            )
            return
        if action[1] == "section" and len(action) >= 3:
            section = ":".join(action[2:])
            await query.edit_message_text(
                f"إدارة قسم {section}:",
                reply_markup=owner_section_actions(section),
            )
            return
        if action[1] == "addsection" and len(action) >= 3:
            section = ":".join(action[2:])
            owner_states[query.from_user.id] = {"action": "add_article", "section": section}
            await query.edit_message_text(
                f"أرسل الآن رسالة واحدة طويلة لقسم {section}.\n\n"
                "ضع فيها كل الكلمات أو المقالات التي تريدها، مفصولة بمسافات أو أسطر.\n"
                "سيحفظها البوت كمخزون واحد، ثم يختار كلمات عشوائية من جميع رسائل القسم "
                "عند بدء كل تحدٍّ."
            )
            return
        if action[1] == "list" and len(action) >= 3:
            section = ":".join(action[2:])
            body, markup = await render_owner_section(section)
            await query.edit_message_text(body, reply_markup=markup)
            return
        if action[1] == "delete" and len(action) >= 3:
            article_id = action[2]
            with db() as connection:
                row = connection.execute(
                    "SELECT section FROM articles WHERE id=?", (article_id,)
                ).fetchone()
                connection.execute("DELETE FROM articles WHERE id=?", (article_id,))
            if not row:
                await query.answer("المجموعة غير موجودة.", show_alert=True)
                return
            body, markup = await render_owner_section(row["section"])
            await query.edit_message_text(body, reply_markup=markup)
            return
        if action[1] == "broadcast":
            owner_states[query.from_user.id] = {"action": "broadcast"}
            await query.edit_message_text(
                "أرسل الآن الرسالة التي تريد إذاعتها لجميع المستخدمين."
            )
            return
        if action[1] == "subscription_channel":
            owner_states[query.from_user.id] = {"action": "subscription_channel"}
            await query.edit_message_text(
                "أرسل معرف القناة مثل:\n"
                "@channel_username\n\n"
                "أو أرسل المعرف والرابط بهذا الشكل:\n"
                "@channel_username | https://t.me/channel_username\n\n"
                "يجب أن يكون البوت عضوًا في القناة، ويفضل أن يكون مشرفًا حتى يستطيع التحقق."
            )
            return
        if action[1] == "subscription" and len(action) >= 3:
            enabled = action[2] == "on"
            set_bot_setting("mandatory_subscription", "1" if enabled else "0")
            await query.edit_message_text(
                f"تم {'تفعيل' if enabled else 'إيقاف'} الاشتراك الإجباري.",
                reply_markup=owner_panel_keyboard(),
            )
            return
        if action[1] == "subscription":
            state = "مفعّل" if mandatory_subscription_enabled() else "متوقف"
            markup = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("تفعيل", callback_data="owner:subscription:on"),
                        InlineKeyboardButton("إيقاف", callback_data="owner:subscription:off"),
                    ],
                    [InlineKeyboardButton("رجوع", callback_data="owner:panel")],
                ]
            )
            await query.edit_message_text(
                f"الاشتراك الإجباري: {state}\n\n"
                "عند التفعيل، يجب أن يكون المستخدم مشتركًا في القناة قبل تجربة البوت.\n"
                "تأكد من إضافة البوت إلى القناة حتى يستطيع التحقق من العضوية.",
                reply_markup=markup,
            )
            return
    if data.startswith("top:"):
        await query.edit_message_text(await render_top(data.split(":", 1)[1]))
        return
    if not data.startswith("challenge:"):
        return
    _, action, challenge_id = data.split(":", 2)
    challenge = pending_challenges.get(challenge_id)
    if not challenge:
        await query.edit_message_text("انتهى هذا التحدي أو لم يعد متاحًا.")
        return
    if query.from_user.id != challenge["opponent_id"]:
        await query.message.reply_text("هذا التحدي موجّه للاعب آخر.")
        return
    if action == "accept" and not is_owner(query.from_user.id):
        if mandatory_subscription_enabled() and not await is_subscribed(query.from_user.id, context):
            await send_subscription_prompt(query.message)
            return
    if action == "decline":
        pending_challenges.pop(challenge_id, None)
        with db() as connection:
            connection.execute("UPDATE challenges SET status='declined' WHERE id=?", (challenge_id,))
        await query.edit_message_text("تم رفض التحدي.")
        return
    started = time.monotonic()
    pending_challenges[challenge_id]["started"] = started
    await query.edit_message_text(
        "بدأت المباراة! أرسل النص كما هو.\n\n" + protected_prompt(challenge["text"])
    )
    for user_id in (challenge["challenger_id"], challenge["opponent_id"]):
        active_tests[(challenge["chat_id"], user_id)] = {
            "section": challenge["section"],
            "expected": challenge["text"],
            "started": started,
            "challenge_id": challenge_id,
        }
    await context.bot.send_message(
        challenge["chat_id"],
        "بدأ التوقيت للاعبين. اكتبوا النص الآن!",
    )


async def owner_command(update: Update, text: str) -> bool:
    user_id = update.effective_user.id
    if text in ("لوحة", "لوحة التحكم", "تحكم"):
        if not is_owner(user_id):
            return False
        await send_owner_panel(update)
        return True
    if text == "مقالات":
        if not is_owner(user_id):
            return False
        with db() as connection:
            rows = connection.execute(
                "SELECT section, COUNT(*) AS count FROM articles GROUP BY section ORDER BY section"
            ).fetchall()
        body = "\n".join(f"• {row['section']}: {row['count']}" for row in rows) or "لا توجد مقالات."
        await update.effective_message.reply_text("عدد المقالات:\n\n" + body)
        return True
    if text.startswith("إضافة ") or text.startswith("اضافة "):
        if not is_owner(user_id):
            return False
        payload = text.split(" ", 1)[1]
        if "|" not in payload:
            await update.effective_message.reply_text("الصيغة: إضافة القسم | نص المقال")
            return True
        section_value, article_text = [part.strip() for part in payload.split("|", 1)]
        section = canonical_section(section_value)
        if not section or not article_text:
            await update.effective_message.reply_text("القسم غير صحيح أو النص فارغ.")
            return True
        with db() as connection:
            cursor = connection.execute(
                "INSERT INTO articles(section, text, source, created_at) VALUES (?, ?, ?, ?)",
                (section, article_text, "owner", now_iso()),
            )
        await update.effective_message.reply_text(f"تمت إضافة المقال رقم {cursor.lastrowid} إلى {section}.")
        return True
    if text.startswith("حذف ") or text.startswith("حذف المقال "):
        if not is_owner(user_id):
            return False
        raw_id = text.rsplit(" ", 1)[-1]
        if not raw_id.isdigit():
            await update.effective_message.reply_text("الصيغة: حذف رقم_المقال")
            return True
        with db() as connection:
            cursor = connection.execute("DELETE FROM articles WHERE id=?", (int(raw_id),))
        await update.effective_message.reply_text(
            "تم حذف المقال." if cursor.rowcount else "لم أجد مقالًا بهذا الرقم."
        )
        return True
    if text.startswith("تلقائي "):
        if not is_owner(user_id) or not is_group(update):
            return False
        enabled = text.split(" ", 1)[1].strip() in ("تشغيل", "on", "1")
        with db() as connection:
            connection.execute(
                """
                INSERT INTO group_settings(chat_id, enabled, created_at) VALUES (?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET enabled=excluded.enabled
                """,
                (update.effective_chat.id, int(enabled), now_iso()),
            )
        await update.effective_message.reply_text(
            "تم تشغيل الاختبارات في المجموعة." if enabled else "تم إيقاف الاختبارات في المجموعة."
        )
        return True
    return False


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    ensure_user(update.effective_user)
    if update.effective_chat:
        ensure_chat(update.effective_chat)
    raw_text = raw_message_text(update)
    text = command_text(update)
    slash_command = raw_text.startswith("/")
    if is_owner(update.effective_user.id) and update.effective_user.id in owner_states:
        if await owner_state_input(update, raw_text):
            return
    if not text:
        return
    if await owner_command(update, text):
        return
    section, count = parse_section_and_count(text)
    active_key = (update.effective_chat.id, update.effective_user.id)
    is_help_command = text == "مساعدة" or (
        text in {"help", "start"} and (not is_group(update) or slash_command)
    )
    is_known_command = (
        text in {
            "إلغاء",
            "الغاء",
            "معلوماتي",
            "احصائياتي",
            "انجازاتي",
            "توب",
            "النشرة",
            "جولة",
            "مباراة",
            "إيقاف التحدي",
            "ايقاف التحدي",
            "ات",
        }
        or is_help_command
        or text.startswith("تحدي ")
        or section is not None
        or active_key in active_tests
    )
    if not is_known_command:
        return
    if not await user_can_use_bot(update, context, text):
        return
    if text in ("إلغاء", "الغاء"):
        active_tests.pop((update.effective_chat.id, update.effective_user.id), None)
        await update.effective_message.reply_text("تم إلغاء الاختبار الحالي.")
        return
    if text in ("مساعدة", "help", "start"):
        await update.effective_message.reply_text(
            start_message()
        )
        return
    if text == "معلوماتي":
        await send_profile(update)
        return
    if text == "احصائياتي":
        await send_stats(update)
        return
    if text == "انجازاتي":
        await send_achievements(update)
        return
    if text == "توب":
        await send_top(update)
        return
    if text == "النشرة":
        await update.effective_message.reply_text(
            "النشرة\n\n"
            + await render_top("الأسبوع")
            + "\n\nاستمر في التدريب يوميًا لتحسين مركزك."
        )
        return
    if text in ("جولة", "مباراة"):
        await start_test(update, "جم" if text == "جولة" else "طش")
        return
    if text.startswith("تحدي "):
        target_id = None
        target_name = text.split(" ", 1)[1].strip()
        if update.message.reply_to_message and update.message.reply_to_message.from_user:
            target_id = update.message.reply_to_message.from_user.id
            target_name = format_user_name(
                get_user(target_id) if get_user(target_id) else None
            )
        elif target_name.startswith("@"):
            with db() as connection:
                row = connection.execute(
                    "SELECT user_id, username, display_name FROM users WHERE username=?",
                    (target_name[1:],),
                ).fetchone()
            if row:
                target_id = row["user_id"]
        if target_id is None:
            await update.effective_message.reply_text(
                "لم أجد اللاعب. اجعل اللاعب يرسل رسالة أولًا أو استخدم الأمر بالرد على رسالته."
            )
            return
        await create_challenge(update, target_id, target_name)
        return
    if text in ("إيقاف التحدي", "ايقاف التحدي", "ات"):
        for challenge_id, challenge in list(pending_challenges.items()):
            if update.effective_chat.id == challenge["chat_id"] and update.effective_user.id in (
                challenge["challenger_id"],
                challenge["opponent_id"],
            ):
                pending_challenges.pop(challenge_id, None)
                active_tests.pop((update.effective_chat.id, challenge["challenger_id"]), None)
                active_tests.pop((update.effective_chat.id, challenge["opponent_id"]), None)
                with db() as connection:
                    connection.execute(
                        "UPDATE challenges SET status='stopped' WHERE id=?", (challenge_id,)
                    )
                await update.effective_message.reply_text("تم إيقاف التحدي.")
                return
    if section:
        # A section command always starts a fresh test.  It must take
        # precedence over the current answer handler, otherwise sending
        # "طش" again is treated as an answer to the previous test.
        cancel_active_test(update.effective_chat.id, update.effective_user.id)
        if count is not None:
            set_section_setting(update.effective_user.id, section, valid_item_count(count))
            await update.effective_message.reply_text("تم الحفظ")
            return
        await start_test(update, section)
        return
    if (update.effective_chat.id, update.effective_user.id) in active_tests:
        await handle_answer(update)
        return


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled Telegram error", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text("حدث خطأ مؤقت. حاول مرة أخرى بعد قليل.")
        except Exception:
            logger.exception("Could not send error message")


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Add it as a Replit Secret.")
    if not OWNER_ID:
        raise RuntimeError("OWNER_ID is missing. Set the owner's numeric Telegram ID.")
    init_db()
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CallbackQueryHandler(handle_callback))
    application.add_handler(MessageHandler(filters.ALL, handle_message))
    application.add_error_handler(error_handler)
    logger.info("Typing bot is starting with SQLite database at %s", DB_PATH)
    application.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
