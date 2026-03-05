#!/usr/bin/env python3
"""\nTG STONE — Бот v4.0\nИсправления: Корзина, Баланс, Багфиксы\n"""

import os
import sys
import random
import string
import logging
import threading
import time
import requests
import subprocess
import glob
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum, auto

# SQLAlchemy для SQLite
from sqlalchemy import create_engine, Column, Integer, BigInteger, String, Float, Boolean, DateTime, Text, ForeignKey, func
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker, relationship

# Telegram Bot
import telebot
from telebot import types

# ═══════════════════════════════════════════════════════════════════════════════
# КОНФИГУРАЦИЯ
# ═══════════════════════════════════════════════════════════════════════════════

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8442247324:AAEGqIZoJ1dZ0BQfCJiTMBOxkU1P_OY1E1c")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "856347172"))
CRYPTO_BOT_TOKEN = os.environ.get("CRYPTO_BOT_TOKEN", "536263:AAXkIHQOmZFWP0gn4VPZLEtOFTi7xt1uy50")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "tgstone_support")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///tg_stone.db")
# Фикс для Railway PostgreSQL: postgres:// → postgresql://
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
REFERRAL_PERCENT = float(os.environ.get("REFERRAL_PERCENT", "10.0"))
MIN_DEPOSIT = float(os.environ.get("MIN_DEPOSIT", "10.0"))
WELCOME_IMAGE_URL = os.environ.get("WELCOME_IMAGE_URL", "https://ibb.co/k2nZhdby")          # URL приветственной картинки (прямая ссылка или file_id)
SITE_URL = os.environ.get("SITE_URL", "https://dochstone.github.io/sitezar/")    # Сайт с гайдами и кейсами
GUIDES_URL = os.environ.get("GUIDES_URL", "https://dochstone.github.io/sitezar/guides.html")  # Страница гайдов

PAYMENT_DETAILS = {
    "usdt_trc20": os.environ.get("USDT_TRC20", "TAtH4toehm1GoBexhftYPdimVjvvwHr5JC"),
    "usdt_ton": os.environ.get("USDT_TON", "UQAkxHwKpjxoIGX9p4_U05ZTrsuia2x4e1Zveuz9boqdQijv"),
    "usdt_bep20": os.environ.get("USDT_BEP20", "0xDf8A0284B403bC6e7D14f7502A8AA69114788d39"),
}

CRYPTOBOT_API = "https://pay.crypt.bot/api"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# БАЗА ДАННЫХ
# ═══════════════════════════════════════════════════════════════════════════════

Base = declarative_base()

_is_sqlite = "sqlite" in DATABASE_URL
_engine_kwargs = {
    "pool_pre_ping": True,  # Автоматически проверяет соединение (важно для Railway)
}
if _is_sqlite:
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # PostgreSQL — нужны pool-настройки для стабильной работы на Railway
    _engine_kwargs["pool_size"] = 5
    _engine_kwargs["max_overflow"] = 10
    _engine_kwargs["pool_timeout"] = 30
    _engine_kwargs["pool_recycle"] = 1800  # переподключение каждые 30 мин

engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, index=True)
    username = Column(String(100))
    first_name = Column(String(100))
    joined_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)
    referrer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    referral_code = Column(String(20), unique=True)
    referral_balance = Column(Float, default=0.0)
    balance = Column(Float, default=0.0)  # НОВОЕ: Основной баланс
    orders = relationship("Order", back_populates="user")
    referrals = relationship("User", backref="referrer", remote_side=[id])
    cart_items = relationship("CartItem", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user")

class Order(Base):
    __tablename__ = "orders"
    id = Column(String(10), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    service_key = Column(String(50))
    service_name = Column(String(200))
    price_usd = Column(Float)
    link = Column(Text)
    quantity = Column(String(50))
    comment = Column(Text)
    promo_code = Column(String(20))
    discount_percent = Column(Float, default=0)
    status = Column(String(20), default="new")
    payment_method = Column(String(20))
    crypto_invoice_id = Column(String(100))
    paid_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user = relationship("User", back_populates="orders")
    is_cart_order = Column(Boolean, default=False)  # НОВОЕ: Заказ из корзины

class CartItem(Base):  # НОВАЯ ТАБЛИЦА: Корзина
    __tablename__ = "cart_items"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    service_key = Column(String(50))
    service_name = Column(String(200))
    price_usd = Column(Float)
    link = Column(Text)
    quantity = Column(String(50))
    comment = Column(Text)
    promo_code = Column(String(20))
    discount_percent = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    user = relationship("User", back_populates="cart_items")

class Transaction(Base):  # НОВАЯ ТАБЛИЦА: Транзакции баланса
    __tablename__ = "transactions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    type = Column(String(20))  # deposit, payment, refund, referral
    amount = Column(Float)
    description = Column(String(200))
    status = Column(String(20), default="pending")  # pending, completed, cancelled
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    user = relationship("User", back_populates="transactions")

class PromoCode(Base):
    __tablename__ = "promo_codes"
    id = Column(Integer, primary_key=True)
    code = Column(String(20), unique=True, index=True)
    discount_percent = Column(Float)
    is_active = Column(Boolean, default=True)
    max_uses = Column(Integer, default=0)
    used_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class ReferralTransaction(Base):
    __tablename__ = "referral_transactions"
    id = Column(Integer, primary_key=True)
    referrer_id = Column(Integer, ForeignKey("users.id"))
    referred_id = Column(Integer, ForeignKey("users.id"))
    order_id = Column(String(10), ForeignKey("orders.id"))
    amount = Column(Float)
    percent = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# Авто-миграция: telegram_id INTEGER → BIGINT (для новых Telegram ID > 2.1 млрд)
def _migrate_telegram_id_to_bigint():
    if "sqlite" in DATABASE_URL:
        return  # SQLite не имеет этой проблемы
    try:
        from sqlalchemy import text as sa_text
        with engine.connect() as conn:
            result = conn.execute(sa_text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name='users' AND column_name='telegram_id'"
            ))
            row = result.fetchone()
            if row and row[0].lower() == 'integer':
                conn.execute(sa_text(
                    "ALTER TABLE users ALTER COLUMN telegram_id TYPE BIGINT"
                ))
                conn.commit()
                logger.info("✅ Миграция: telegram_id INTEGER → BIGINT")
    except Exception as e:
        logger.warning(f"Миграция telegram_id пропущена: {e}")

_migrate_telegram_id_to_bigint()

def get_db():
    db = SessionLocal()
    try:
        return db
    except Exception:
        db.close()
        raise

class ManagedSession:
    """Контекстный менеджер для безопасной работы с сессией БД."""
    def __enter__(self):
        self.db = SessionLocal()
        return self.db
    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                self.db.commit()
            else:
                self.db.rollback()
        finally:
            self.db.close()

def _query_user_by_tg(tg_id, username=None, first_name=None):
    """Helper: получить пользователя по telegram_id.
    Если не найден — создаёт автоматически (решает 'пользователь не найден' при потере соединения).
    """
    try:
        with ManagedSession() as db:
            user = db.query(User).filter(User.telegram_id == tg_id).first()
            if user:
                db.expunge(user)
                return user
    except Exception as e:
        logger.warning(f"_query_user_by_tg DB error: {e}")

    # Пользователь не найден или ошибка — пробуем get_or_create
    try:
        user, _ = UserCRUD.get_or_create(tg_id, username, first_name)
        return user
    except Exception as e:
        logger.error(f"_query_user_by_tg get_or_create error: {e}")
        return None

def _query_user_by_id(user_id):
    """Helper: получить пользователя по внутреннему id."""
    try:
        with ManagedSession() as db:
            user = db.query(User).filter(User.id == user_id).first()
            if user:
                db.expunge(user)
            return user
    except Exception as e:
        logger.error(f"_query_user_by_id error: {e}")
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# FSM
# ═══════════════════════════════════════════════════════════════════════════════

class State(Enum):
    MAIN = auto()
    AWAITING_LINK = auto()
    AWAITING_QTY = auto()
    AWAITING_COMMENT = auto()
    CONFIRMING = auto()
    AWAITING_PROMO = auto()
    ADMIN_BROADCAST = auto()
    ADMIN_MSG = auto()
    AWAITING_DEPOSIT_AMOUNT = auto()
    AWAITING_CART_CONFIRM = auto()
    # Вывод в топ
    AWAITING_TOP_BOT_LINK = auto()
    # Звёзды
    AWAITING_STARS_USERNAME = auto()   # ждём @username получателя
    # Инвайтинг
    AWAITING_INVITING_QTY = auto()     # кол-во людей
    AWAITING_INVITING_BASE = auto()    # есть база или парсить
    AWAITING_INVITING_GROUPS = auto()  # есть ли группы для парсинга

@dataclass
class UserContext:
    state: State = State.MAIN
    service_key: Optional[str] = None
    promo_code: Optional[str] = None
    temp_link: Optional[str] = None
    temp_qty: Optional[str] = None
    temp_comment: Optional[str] = None
    target_order_id: Optional[str] = None
    deposit_amount: Optional[float] = None
    cart_total: Optional[float] = None
    top_own_bot: Optional[bool] = None
    stars_package: Optional[dict] = None   # выбранный пакет звёзд
    stars_username: Optional[str] = None   # @username получателя

class FSM:
    def __init__(self):
        self._storage: Dict[int, UserContext] = {}
        self._lock = threading.Lock()

    def get(self, user_id: int) -> UserContext:
        with self._lock:
            if user_id not in self._storage:
                self._storage[user_id] = UserContext()
            return self._storage[user_id]

    def set_state(self, user_id: int, state: State):
        self.get(user_id).state = state

    def get_state(self, user_id: int) -> State:
        return self.get(user_id).state

    def clear(self, user_id: int):
        with self._lock:
            self._storage[user_id] = UserContext()

fsm = FSM()

# ═══════════════════════════════════════════════════════════════════════════════
# УСЛУГИ
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# КАРТИНКИ ДЛЯ УСЛУГ (замените URL на прямые ссылки или file_id)
# ═══════════════════════════════════════════════════════════════════════════════

SERVICE_IMAGES = {
    "top":      os.environ.get("IMG_TOP",      ""),   # 🚀 Вывод в топ
    "chats":    os.environ.get("IMG_CHATS",    "https://ibb.co/pvPhGxwr"),   # 💬 Чаты
    "channels": os.environ.get("IMG_CHANNELS", "https://ibb.co/pvPhGxwr"),   # 📢 Каналы
    "inviting": os.environ.get("IMG_INVITING", ""),   # 👥 Инвайтинг
    "stars":    os.environ.get("IMG_STARS",    ""),   # ⭐ Звёзды
    "partners": os.environ.get("IMG_PARTNERS", "https://ibb.co/FbvYJQgz"),   # 🤝 Партнёры
}

# ═══════════════════════════════════════════════════════════════════════════════
# ПАРТНЁРСКИЕ ССЫЛКИ / РЕКЛАМА
# ═══════════════════════════════════════════════════════════════════════════════

PARTNERS = [
    {
        "name": "XAB-STORE",
        "description": "Всё для Telegram-арбитража и маркетинга в одном месте! Надёжные аккаунты, базы чатов, сервисы накрутки, VPS и скрипты по самым вкусным ценам. Сайт пополняется ежедневно новыми инструментами!",
        "url": "https://xab-store.ru",
        "is_ad": False,
        "image_path": os.path.join(os.path.dirname(os.path.abspath(__file__)), "xab_store.jpg"),
        "image_file_id": "",  # заполняется автоматически после первой отправки
    },
]

STARS_PACKAGES = [
    {"stars": 50,   "price": 1.25,  "label": "⭐ 50 звёзд — $1.25"},
    {"stars": 100,  "price": 2.25,  "label": "⭐ 100 звёзд — $2.25"},
    {"stars": 250,  "price": 5.0,   "label": "⭐ 250 звёзд — $5.00"},
    {"stars": 500,  "price": 9.38,  "label": "⭐ 500 звёзд — $9.38"},
    {"stars": 1000, "price": 17.5,  "label": "⭐ 1 000 звёзд — $17.50"},
    {"stars": 2500, "price": 40.0,  "label": "⭐ 2 500 звёзд — $40.00"},
    {"stars": 5000, "price": 75.0,  "label": "⭐ 5 000 звёзд — $75.00"},
]

SERVICES = {
    # ask_bot=True  → спрашиваем: есть бот или нужен под ключ?
    "top_1k":    {"name": "🚀 Вывод в топ — 1 000 ботов",   "price": 12,   "cat": "top", "ask_bot": True},
    "top_2k":    {"name": "🚀 Вывод в топ — 2 000 ботов",   "price": 22,   "cat": "top", "ask_bot": True},
    "top_5k":    {"name": "🚀 Вывод в топ — 5 000 ботов",   "price": 50,   "cat": "top", "ask_bot": True},
    "top_10k":   {"name": "🚀 Вывод в топ — 10 000 ботов",  "price": 110,  "cat": "top", "ask_bot": True},
    "top_20k":   {"name": "🚀 Вывод в топ — 20 000 ботов",  "price": 200,  "cat": "top", "ask_bot": True},
    "top_30k":   {"name": "🚀 Вывод в топ — 30 000 ботов",  "price": 300,  "cat": "top", "ask_bot": True},
    "top_50k":   {"name": "🚀 Вывод в топ — 50 000 ботов",  "price": 450,  "cat": "top", "ask_bot": True},
    "top_100k":  {"name": "🚀 Вывод в топ — 100 000 ботов", "price": 800,  "cat": "top", "ask_bot": True},
    # no_link=True → ссылку не спрашиваем, мы сами скидываем клиенту
    "chat_2020": {"name": "💬 Чат 2020",   "price": 16, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2021": {"name": "💬 Чат 2021",   "price": 14, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2022": {"name": "💬 Чат 2022",   "price": 12, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2023": {"name": "💬 Чат 2023",   "price": 10, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2024": {"name": "💬 Чат 2024",   "price": 8,  "cat": "chats",    "qty": True, "no_link": True},
    "chan_2022":  {"name": "📢 Канал 2022", "price": 5,  "cat": "channels", "qty": True, "no_link": True},
    "chan_2023":  {"name": "📢 Канал 2023", "price": 4,  "cat": "channels", "qty": True, "no_link": True},
    "chan_2024":  {"name": "📢 Канал 2024", "price": 3,  "cat": "channels", "qty": True, "no_link": True},
    # ask_chat=True → спрашиваем: есть ли уже чат или нужно купить
    "inviting":  {"name": "👥 Привлечение аудитории", "price": 70, "price_min": 50, "cat": "inviting", "qty": True, "ask_chat": True},
    # coming_soon=True → услуга в разработке
    "smm":       {"name": "📊 SMM Панель", "price": None, "cat": "smm", "coming_soon": True},
    "botdev":    {"name": "🤖 Разработка ботов", "price": None, "cat": "botdev"},
}


# ═══════════════════════════════════════════════════════════════════════════════
# КЛАВИАТУРЫ
# ═══════════════════════════════════════════════════════════════════════════════

def bottom_menu():
    """Постоянная нижняя панель — 4 кнопки."""
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("👤 Личный кабинет"),
        types.KeyboardButton("🛍 Услуги"),
    )
    kb.add(
        types.KeyboardButton("❓ FAQ и гайды"),
        types.KeyboardButton("📞 Контакты"),
    )
    return kb

def send_with_image(cid, category, text, reply_markup=None, parse_mode="Markdown"):
    """Отправить сообщение с картинкой категории (если задана) или просто текст."""
    img = SERVICE_IMAGES.get(category, "")
    if img:
        try:
            bot.send_photo(cid, photo=img, caption=text, parse_mode=parse_mode, reply_markup=reply_markup)
            return
        except Exception as e:
            logger.warning(f"send_with_image failed for {category}: {e}")
    bot.send_message(cid, text, parse_mode=parse_mode, reply_markup=reply_markup)

def show_partners(cid):
    """Показать партнёрские ссылки, рефералки и рекламу."""
    img = SERVICE_IMAGES.get("partners", "")
    admin_username = ADMIN_USERNAME.lstrip("@") if ADMIN_USERNAME else str(ADMIN_ID)

    lines = ["🤝 *Партнёры и реклама*", "", "Здесь собраны наши партнёрские сервисы, рефералки и рекомендации от TG STONE.", ""]
    kb = types.InlineKeyboardMarkup(row_width=1)

    if PARTNERS:
        for p in PARTNERS:
            label = ("📢 " if p.get("is_ad") else "🤝 ") + p["name"]
            kb.add(types.InlineKeyboardButton(label, url=p["url"]))
        for p in PARTNERS:
            tag = "Реклама" if p.get("is_ad") else "Партнёр"
            icon = "📢" if p.get("is_ad") else "🤝"
            lines.append(f"{icon} *{p['name']}* [{tag}]")
            lines.append(p["description"])
            lines.append("")
    else:
        lines.append("⏳ Раздел пополняется. Скоро здесь появятся наши партнёры!")
        lines.append("")

    lines.append(f"📩 По вопросам размещения рекламы: @{admin_username}")
    text = "\n".join(lines)

    kb.add(types.InlineKeyboardButton("📩 Разместить рекламу", url=f"https://t.me/{admin_username}"))
    kb.add(types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"))

    if img:
        try:
            bot.send_photo(cid, photo=img, caption=text, parse_mode="Markdown", reply_markup=kb)
            return
        except Exception as e:
            logger.warning(f"partners image error: {e}")
    bot.send_message(cid, text, parse_mode="Markdown", reply_markup=kb)


def cabinet_menu(user):
    """Inline-меню личного кабинета."""
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f"💰 Баланс: ${user.balance:.2f}", callback_data="view_balance"),
        types.InlineKeyboardButton("🛒 Корзина", callback_data="view_cart"),
    )
    kb.add(
        types.InlineKeyboardButton("📋 Мои заявки", callback_data="my_orders"),
        types.InlineKeyboardButton("👥 Рефералка", callback_data="referral"),
    )
    kb.add(
        types.InlineKeyboardButton("🎁 Промокод", callback_data="enter_promo"),
        types.InlineKeyboardButton("💳 Пополнить", callback_data="deposit_balance"),
    )
    return kb

def main_menu():
    """Inline-меню услуг — показывается внутри сообщения."""
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🚀 Вывод в топ", callback_data="cat_top"),
        types.InlineKeyboardButton("💬 Чаты", callback_data="cat_chats"),
        types.InlineKeyboardButton("📢 Каналы", callback_data="cat_channels"),
        types.InlineKeyboardButton("👥 Привлечение аудитории", callback_data="order_inviting"),
    )
    kb.add(
        types.InlineKeyboardButton("⭐ Telegram Звёзды", callback_data="cat_stars"),
        types.InlineKeyboardButton("🤖 Разработка ботов", callback_data="order_botdev"),
    )
    kb.add(
        types.InlineKeyboardButton("📊 SMM Панель", callback_data="order_smm"),
    )
    return kb

def stars_packages_kb():
    """Выбор пакета звёзд."""
    kb = types.InlineKeyboardMarkup(row_width=1)
    for i, pkg in enumerate(STARS_PACKAGES):
        kb.add(types.InlineKeyboardButton(pkg["label"], callback_data=f"stars_pkg_{i}"))
    kb.add(types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"))
    return kb

def stars_confirm_kb(pkg_idx, order_id):
    """Подтверждение заказа звёзд."""
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("💳 USDT (TRC20/TON/BEP20)", callback_data=f"stars_pay_manual_{order_id}"),
        types.InlineKeyboardButton("💸 CryptoBot", callback_data=f"stars_pay_crypto_{order_id}"),
        types.InlineKeyboardButton("💰 С баланса", callback_data=f"stars_pay_balance_{order_id}"),
        types.InlineKeyboardButton("❌ Отмена", callback_data="stars_cancel"),
    )
    return kb

def stars_admin_kb(order_id):
    """Кнопки админа для заказа звёзд."""
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Отправил звёзды", callback_data=f"stars_done_{order_id}"),
        types.InlineKeyboardButton("❌ Отклонить", callback_data=f"stars_reject_{order_id}"),
    )
    return kb

def category_menu(cat):
    kb = types.InlineKeyboardMarkup(row_width=2 if cat != "top" else 1)
    items = [(k, v) for k, v in SERVICES.items() if v["cat"] == cat]
    for key, svc in items:
        if svc.get("price_min"):
            price_str = f"от ${svc['price_min']}"
        elif svc["price"]:
            price_str = f"${svc['price']}"
        else:
            price_str = "по запросу"
        kb.add(types.InlineKeyboardButton(f"{svc['name']} — {price_str}", callback_data=f"order_{key}"))
    kb.add(types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"))
    return kb

# Описания категорий для показа с картинкой
CATEGORY_DESCRIPTIONS = {
    "top": (
        "🚀 *Вывод в топ поиска Telegram*\n\n"
        "Когда человек вводит любое слово в поиск Telegram — он видит список ботов. "
        "Первые 3 позиции забирают весь трафик. Именно туда мы помещаем ваш бот.\n\n"
        "Как выполняется: мы запускаем нужное количество аккаунтов, которые ищут "
        "ваш бот по целевым ключевым словам. Telegram фиксирует запросы и поднимает "
        "бота в выдаче. Процесс поднятия занимает от 2 до 7 дней.\n\n"
        "👇 Выберите объём:"
    ),
    "chats": (
        "💬 *Готовые чаты с отлёжкой (2019–2024)*\n\n"
        "Живые аккаунты с реальной историей — идеально подходят для инвайтинга, "
        "рассылок, работы в чатах и любых задач продвижения.\n\n"
        "Как выполняется: вы получаете ссылку-приглашение, вступаете в чат, "
        "после этого мы передаём вам права администратора и выходим. "
        "Чат полностью ваш.\n\n"
        "Чем старше аккаунт — тем выше доверие Telegram и меньше риск ограничений.\n\n"
        "👇 Выберите год:"
    ),
    "channels": (
        "📢 *Каналы с историей (2017–2024)*\n\n"
        "Готовые каналы с датой основания и историей публикаций — "
        "отлично подходят для старта без нуля. Есть каналы с 2017 года.\n\n"
        "Каналы передаются пустыми по подписчикам — только посты и история. "
        "Если нужна аудитория, её можно набрать через нашу SMM-панель "
        "или заказать накрутку ботов отдельно.\n\n"
        "Как выполняется: после оплаты менеджер передаёт вам полный доступ к каналу.\n\n"
        "👇 Выберите год:"
    ),
}

def confirm_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ В корзину", callback_data="add_to_cart"),
        types.InlineKeyboardButton("💰 Купить сейчас", callback_data="buy_now"),
        types.InlineKeyboardButton("❌ Отмена", callback_data="cancel_order"),
    )
    return kb

def cart_kb(has_items=True):
    kb = types.InlineKeyboardMarkup(row_width=2)
    if has_items:
        kb.add(
            types.InlineKeyboardButton("💰 Оформить заказ", callback_data="checkout_cart"),
            types.InlineKeyboardButton("🗑️ Очистить", callback_data="clear_cart"),
        )
    kb.add(
        types.InlineKeyboardButton("🛍️ Продолжить покупки", callback_data="back_main"),
        types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"),
    )
    return kb

def balance_kb():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("💳 Пополнить баланс", callback_data="deposit_balance"))
    kb.add(types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"))
    return kb

def deposit_kb(amount):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("💳 USDT", callback_data=f"deposit_usdt_{amount}"),
        types.InlineKeyboardButton("💸 CryptoBot", callback_data=f"deposit_crypto_{amount}"),
    )
    kb.add(types.InlineKeyboardButton("❌ Отмена", callback_data="cancel_deposit"))
    return kb

def payment_menu(order_id, price, has_crypto, user_balance=0):
    kb = types.InlineKeyboardMarkup(row_width=1)
    if user_balance > 0:
        kb.add(types.InlineKeyboardButton(f"💰 С баланса (${user_balance:.2f})", callback_data=f"pay_balance_{order_id}"))
    kb.add(types.InlineKeyboardButton("💳 USDT (TRC20/TON/BEP20)", callback_data=f"pay_manual_{order_id}"))
    if has_crypto and price:
        kb.add(types.InlineKeyboardButton("💸 CryptoBot", callback_data=f"pay_crypto_{order_id}"))
    kb.add(types.InlineKeyboardButton("❌ Отменить заказ", callback_data=f"pay_cancel_{order_id}"))
    return kb

def admin_kb(order_id):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Принять", callback_data=f"admin_accept_{order_id}"),
        types.InlineKeyboardButton("❌ Отклонить", callback_data=f"admin_reject_{order_id}"),
        types.InlineKeyboardButton("💬 Написать", callback_data=f"admin_msg_{order_id}"),
        types.InlineKeyboardButton("↩️ Вернуть", callback_data=f"admin_refund_{order_id}"),
    )
    return kb

def repeat_kb(service_key):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🔄 Повторить", callback_data=f"order_{service_key}"))
    kb.add(types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"))
    return kb

def top_bot_choice_kb():
    """Клавиатура выбора: есть свой бот или нужен под ключ?"""
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("🔗 У меня уже есть бот — дам ссылку", callback_data="top_has_bot"),
        types.InlineKeyboardButton("🤖 Хочу бота под ключ", callback_data="top_turnkey"),
        types.InlineKeyboardButton("❌ Отмена", callback_data="cancel_order"),
    )
    return kb

def inviting_chat_choice_kb():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("✅ Есть свой чат — дам ссылку", callback_data="inviting_has_chat"),
        types.InlineKeyboardButton("🛒 Сначала хочу купить чат", callback_data="inviting_buy_chat"),
        types.InlineKeyboardButton("❌ Отмена", callback_data="cancel_order"),
    )
    return kb

# ═══════════════════════════════════════════════════════════════════════════════
# CRUD ОПЕРАЦИИ
# ═══════════════════════════════════════════════════════════════════════════════

class UserCRUD:
    @staticmethod
    def get_or_create(tg_id, username=None, first_name=None, ref_code=None):
        """Возвращает (user, is_new). is_new=True если пользователь только создан."""
        with ManagedSession() as db:
            user = db.query(User).filter(User.telegram_id == tg_id).first()
            is_new = False
            if not user:
                is_new = True
                code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
                referrer_id = None
                if ref_code:
                    referrer = db.query(User).filter(User.referral_code == ref_code.upper()).first()
                    if referrer:
                        referrer_id = referrer.id
                user = User(
                    telegram_id=tg_id,
                    username=username or "",
                    first_name=first_name or "",
                    referral_code=code,
                    referrer_id=referrer_id
                )
                db.add(user)
                db.commit()
                db.refresh(user)
            db.expunge(user)
            return user, is_new

    @staticmethod
    def update_balance(user_id, amount, transaction_type="deposit", description=""):
        """Обновление баланса с созданием транзакции (атомарная операция)."""
        from sqlalchemy import update as sql_update
        with ManagedSession() as db:
            user = db.query(User).filter(User.id == user_id).first()
            if not user:
                return False

            if transaction_type == "payment":
                # Атомарное списание — защита от гонки состояний
                result = db.execute(
                    sql_update(User)
                    .where(User.id == user_id, User.balance >= amount)
                    .values(balance=User.balance - amount)
                )
                if result.rowcount == 0:
                    return False  # Недостаточно средств
            elif transaction_type in ["deposit", "refund"]:
                user.balance += amount

            trans = Transaction(
                user_id=user_id,
                type=transaction_type,
                amount=amount,
                description=description,
                status="completed",
                completed_at=datetime.utcnow()
            )
            db.add(trans)
            db.commit()
            return True

class CartCRUD:  # НОВЫЙ КЛАСС
    @staticmethod
    def add_item(user_id, service_key, link, qty, comment, promo=None):
        with ManagedSession() as db:
            svc = SERVICES[service_key]

            base_price = svc.get("price", 0)
            final_price = base_price
            discount = 0

            if promo and base_price:
                discount = promo.discount_percent
                final_price = round(base_price * (1 - discount / 100), 2)

            item = CartItem(
                user_id=user_id,
                service_key=service_key,
                service_name=svc["name"],
                price_usd=final_price,
                link=link,
                quantity=qty or "1",
                comment=comment or "—",
                promo_code=promo.code if promo else None,
                discount_percent=discount
            )
            db.add(item)
            db.commit()
            db.refresh(item)
            db.expunge(item)
            return item

    @staticmethod
    def get_items(user_id):
        with ManagedSession() as db:
            items = db.query(CartItem).filter(CartItem.user_id == user_id).all()
            for it in items:
                db.expunge(it)
            return items

    @staticmethod
    def clear(user_id):
        with ManagedSession() as db:
            db.query(CartItem).filter(CartItem.user_id == user_id).delete()
            db.commit()

    @staticmethod
    def get_total(user_id):
        with ManagedSession() as db:
            result = db.query(func.sum(CartItem.price_usd)).filter(CartItem.user_id == user_id).scalar()
            return result or 0.0

    @staticmethod
    def count(user_id):
        with ManagedSession() as db:
            return db.query(CartItem).filter(CartItem.user_id == user_id).count()

class OrderCRUD:
    @staticmethod
    def create(user_id, service_key, link, qty, comment, promo=None, from_cart=False):
        with ManagedSession() as db:
            svc = SERVICES[service_key]

            # Генерируем уникальный ID заказа (без гонки)
            import uuid
            order_id = uuid.uuid4().hex[:8].upper()

            base_price = svc.get("price")
            final_price = base_price
            discount = 0

            # ИСПРАВЛЕНИЕ: умножаем на количество если услуга поштучная
            qty_int = 1
            if qty and svc.get("qty"):
                try:
                    qty_int = max(1, int(qty))
                except (ValueError, TypeError):
                    qty_int = 1

            if base_price:
                final_price = round(base_price * qty_int, 2)

            if promo and final_price:
                discount = promo.discount_percent
                final_price = round(final_price * (1 - discount / 100), 2)
                # Обновляем счётчик промокода внутри той же сессии
                db_promo = db.query(PromoCode).filter(PromoCode.code == promo.code).first()
                if db_promo:
                    db_promo.used_count += 1

            order = Order(
                id=order_id,
                user_id=user_id,
                service_key=service_key,
                service_name=svc["name"],
                price_usd=final_price,
                link=link,
                quantity=qty or "1",
                comment=comment or "—",
                promo_code=promo.code if promo else None,
                discount_percent=discount,
                is_cart_order=from_cart
            )
            db.add(order)
            db.commit()
            db.refresh(order)
            db.expunge(order)
            return order

    @staticmethod
    def create_from_cart(user_id, cart_items):
        """Создание заказов из корзины"""
        orders = []
        for item in cart_items:
            order = OrderCRUD.create(
                user_id=user_id,
                service_key=item.service_key,
                link=item.link,
                qty=item.quantity,
                comment=item.comment,
                promo=PromoCRUD.get(item.promo_code) if item.promo_code else None,
                from_cart=True
            )
            orders.append(order)
        return orders

    @staticmethod
    def get(order_id):
        with ManagedSession() as db:
            order = db.query(Order).filter(Order.id == order_id).first()
            if order:
                db.expunge(order)
            return order

    @staticmethod
    def by_user(user_id, limit=10):
        with ManagedSession() as db:
            orders = db.query(Order).filter(Order.user_id == user_id).order_by(Order.created_at.desc()).limit(limit).all()
            for o in orders:
                db.expunge(o)
            return orders

    @staticmethod
    def update_status(order_id, status, **kwargs):
        with ManagedSession() as db:
            order = db.query(Order).filter(Order.id == order_id).first()
            if order:
                prev_status = order.status
                order.status = status
                for k, v in kwargs.items():
                    setattr(order, k, v)
                order.updated_at = datetime.utcnow()

                # Начисляем реферальный бонус только при первой оплате
                if status == "paid" and prev_status != "paid" and order.price_usd and order.price_usd > 0:
                    user = db.query(User).filter(User.id == order.user_id).first()
                    if user and user.referrer_id:
                        referrer = db.query(User).filter(User.id == user.referrer_id).first()
                        if referrer:
                            amount = round(order.price_usd * REFERRAL_PERCENT / 100, 2)
                            referrer.referral_balance += amount
                            referrer.balance += amount
                            ref_trans = ReferralTransaction(
                                referrer_id=referrer.id,
                                referred_id=user.id,
                                order_id=order_id,
                                amount=amount,
                                percent=REFERRAL_PERCENT
                            )
                            db.add(ref_trans)

                db.commit()
                db.refresh(order)
            return order

class PromoCRUD:
    @staticmethod
    def get(code):
        if not code:
            return None
        with ManagedSession() as db:
            promo = db.query(PromoCode).filter(
                PromoCode.code == code.upper(),
                PromoCode.is_active == True
            ).first()
            if promo:
                db.expunge(promo)
            return promo

    @staticmethod
    def create(code, discount, max_uses=0):
        with ManagedSession() as db:
            promo = PromoCode(code=code.upper(), discount_percent=discount, max_uses=max_uses)
            db.add(promo)
            db.commit()
            return promo

    @staticmethod
    def all():
        with ManagedSession() as db:
            promos = db.query(PromoCode).order_by(PromoCode.created_at.desc()).all()
            for p in promos:
                db.expunge(p)
            return promos


# ═══════════════════════════════════════════════════════════════════════════════
# ОПЛАТА
# ═══════════════════════════════════════════════════════════════════════════════

def create_crypto_invoice(order_id, amount):
    if not CRYPTO_BOT_TOKEN or not amount:
        return None, None
    try:
        resp = requests.post(
            f"{CRYPTOBOT_API}/createInvoice",
            headers={"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN},
            json={
                "asset": "USDT", 
                "amount": str(amount), 
                "description": f"TG STONE #{order_id}", 
                "payload": str(order_id),  # ИСПРАВЛЕНО: строка
                "expires_in": 3600
            },
            timeout=15
        )
        data = resp.json()
        if data.get("ok"):
            result = data["result"]
            OrderCRUD.update_status(order_id, "new", crypto_invoice_id=str(result["invoice_id"]))
            return result["bot_invoice_url"], str(result["invoice_id"])
    except Exception as e:
        logger.error(f"CryptoBot error: {e}")
    return None, None

def check_crypto_payment(invoice_id):
    if not CRYPTO_BOT_TOKEN:
        return None
    try:
        resp = requests.get(
            f"{CRYPTOBOT_API}/getInvoices",
            headers={"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN},
            params={"invoice_ids": invoice_id},
            timeout=10
        )
        data = resp.json()
        if data.get("ok") and data["result"].get("items"):
            return data["result"]["items"][0].get("status")
    except Exception as e:
        logger.error(f"Check payment error: {e}")
    return None

def refund_cryptobot(invoice_id):
    if not CRYPTO_BOT_TOKEN:
        return False
    try:
        resp = requests.post(
            f"{CRYPTOBOT_API}/refund",
            headers={"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN},
            json={"invoice_id": int(invoice_id)},
            timeout=10
        )
        return resp.json().get("ok", False)
    except Exception as e:
        logger.error(f"Refund error: {e}")
    return False

# ═══════════════════════════════════════════════════════════════════════════════
# БОТ
# ═══════════════════════════════════════════════════════════════════════════════

bot = telebot.TeleBot(BOT_TOKEN)

def safe_edit(cid, msg_id, text, reply_markup=None, parse_mode="Markdown"):
    """Редактирует сообщение. Если фото/медиа — удаляет и отправляет новое."""
    try:
        bot.edit_message_text(text, cid, msg_id, reply_markup=reply_markup, parse_mode=parse_mode)
    except Exception as e:
        err = str(e)
        if "there is no text in the message" in err or "message can\'t be edited" in err or "MESSAGE_ID_INVALID" in err:
            try:
                bot.delete_message(cid, msg_id)
            except Exception:
                pass
            bot.send_message(cid, text, reply_markup=reply_markup, parse_mode=parse_mode)
        else:
            raise

def _ensure_welcome_promo():
    """Создаёт промокод WELCOME10 (10%, безлимит) если его ещё нет."""
    promo = PromoCRUD.get("WELCOME10")
    if not promo:
        try:
            PromoCRUD.create("WELCOME10", 10.0, max_uses=0)
            logger.info("Промокод WELCOME10 создан")
        except Exception:
            pass  # Уже существует (race condition)

_ensure_welcome_promo()


def _funnel_popular_kb():
    """Клавиатура автоворонки: топ-5 популярных услуг + каталог."""
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("🚀 Вывод в топ — от $12",           callback_data="cat_top"),
        types.InlineKeyboardButton("💬 Чаты с отлёжкой — от $8",        callback_data="cat_chats"),
        types.InlineKeyboardButton("📢 Каналы — от $3",                 callback_data="cat_channels"),
        types.InlineKeyboardButton("👥 Привлечение аудитории — от $50", callback_data="order_inviting"),
        types.InlineKeyboardButton("⭐ Telegram Stars — от $1.25",      callback_data="cat_stars"),
    )
    kb.add(types.InlineKeyboardButton("📋 Весь каталог", callback_data="back_main"))
    return kb


def _send_funnel(cid, first_name):
    """Автоворонка для нового пользователя: каталог хитов + промокод."""
    # Шаг 1: Каталог популярных услуг
    catalog_text = (
        f"🔥 *{first_name or 'Друг'}*, вот наши хиты:\n\n"
        f"🚀 *Вывод в топ* — ваш бот в топ-10 поиска Telegram\n"
        f"💬 *Чаты 2020–2024* — готовые чаты с отлёжкой\n"
        f"📢 *Каналы* — каналы с историей от $3\n"
        f"👥 *Инвайтинг* — живая аудитория в ваш проект\n"
        f"⭐ *Stars* — звёзды Telegram по лучшей цене\n\n"
        f"👇 Выберите интересующую услугу:"
    )
    try:
        time.sleep(1.5)
        bot.send_message(cid, catalog_text, parse_mode="Markdown", reply_markup=_funnel_popular_kb())
    except Exception as e:
        logger.warning(f"Funnel catalog error: {e}")
        return

    # Шаг 2: Промокод на первый заказ
    promo_text = (
        f"🎁 *Подарок для вас!*\n\n"
        f"Промокод на скидку *10%* на первый заказ:\n\n"
        f"🏷 `WELCOME10`\n\n"
        f"Введите его при оформлении заказа.\n"
        f"Скидка действует на любую услугу!"
    )
    try:
        time.sleep(3)
        bot.send_message(cid, promo_text, parse_mode="Markdown")
    except Exception as e:
        logger.warning(f"Funnel promo error: {e}")


@bot.message_handler(commands=["start"])
def cmd_start(msg):
    ref_code = None
    if len(msg.text.split()) > 1:
        arg = msg.text.split()[1]
        if arg.startswith("ref_"):
            ref_code = arg.replace("ref_", "")

    user, is_new = UserCRUD.get_or_create(msg.chat.id, msg.from_user.username, msg.from_user.first_name, ref_code)
    fsm.clear(msg.chat.id)

    # Проверяем корзину
    cart_count = CartCRUD.count(user.id)
    cart_text = f"\n🛒 В корзине: {cart_count} товаров" if cart_count > 0 else ""

    welcome_text = (
        f"🎉 Привет, *{msg.from_user.first_name or 'Друг'}*!\n\n"
        f"Добро пожаловать в *TG STONE*!\n\n"
        f"🔥 Ваш надёжный партнёр в продвижении Telegram\n\n"
        f"✅ *Что мы предлагаем:*\n"
        f"• 🚀 Вывод ботов в топ поиска\n"
        f"• 💬 Готовые чаты с отлёжкой (2020–2024)\n"
        f"• 📢 Каналы с историей и подписчиками\n"
        f"• 👥 Живой инвайтинг целевой аудитории\n"
        f"• 📊 Полный спектр SMM-услуг\n\n"
        f"💎 *Почему выбирают нас:*\n"
        f"• ⚡️ Быстрое выполнение — от 3 часов\n"
        f"• 🛡 Гарантия результата или возврат\n"
        f"• 💰 Прозрачные цены, скидки до 17%\n"
        f"• 👥 1000+ довольных клиентов\n\n"
        f"🎁 Бонус: Пригласи друга и получи *{int(REFERRAL_PERCENT)}%* с его заказов!\n\n"
        f"👇 Выберите действие в меню ниже:"
    )

    # Отправляем приветственную картинку если задана
    if WELCOME_IMAGE_URL:
        try:
            bot.send_photo(
                msg.chat.id,
                photo=WELCOME_IMAGE_URL,
                caption=welcome_text,
                parse_mode="Markdown",
                reply_markup=bottom_menu()
            )
        except Exception as e:
            logger.warning(f"Failed to send welcome photo: {e}")
            bot.send_message(msg.chat.id, welcome_text, parse_mode="Markdown", reply_markup=bottom_menu())
    else:
        bot.send_message(msg.chat.id, welcome_text, parse_mode="Markdown", reply_markup=bottom_menu())

    # Автоворонка для новых пользователей
    if is_new:
        threading.Thread(target=_send_funnel, args=(msg.chat.id, msg.from_user.first_name), daemon=True).start()

@bot.message_handler(commands=["menu"])
def cmd_menu(msg):
    fsm.clear(msg.chat.id)
    bot.send_message(
        msg.chat.id,
        "👇 Главное меню:",
        reply_markup=bottom_menu()
    )

@bot.message_handler(commands=["balance"])
def cmd_balance(msg):
    with ManagedSession() as db:
        user = db.query(User).filter(User.telegram_id == msg.chat.id).first()
        if not user:
            return
        text = f"💰 *Ваш баланс:* ${user.balance:.2f}\n\n"
        text += "✅ Вы можете оплачивать заказы с баланса\n" if user.balance > 0 else "⚠️ Баланс пуст. Пополните для быстрой оплаты\n"
        bot.send_message(msg.chat.id, text, parse_mode="Markdown", reply_markup=balance_kb())

@bot.message_handler(commands=["cart"])
def cmd_cart(msg):
    show_cart(msg.chat.id)

@bot.message_handler(commands=["cabinet"])
def cmd_cabinet(msg):
    user = _query_user_by_tg(msg.chat.id)
    if not user:
        return
    cart_count = CartCRUD.count(user.id)
    cart_hint = f" ({cart_count} товаров)" if cart_count > 0 else ""
    bot.send_message(
        msg.chat.id,
        f"👤 *Личный кабинет*\n\n"
        f"💰 Баланс: *${user.balance:.2f}*\n"
        f"🛒 Корзина{cart_hint}\n"
        f"👥 Реферальная программа: *{int(REFERRAL_PERCENT)}%*",
        parse_mode="Markdown",
        reply_markup=cabinet_menu(user)
    )

@bot.message_handler(commands=["referral"])
def cmd_referral(msg):
    show_referral(msg.chat.id)

@bot.message_handler(commands=["promo"])
def cmd_promo(msg):
    fsm.set_state(msg.chat.id, State.AWAITING_PROMO)
    bot.send_message(msg.chat.id, "🎁 Введите промокод:")

def send_faq(cid):
    """Единая функция отправки FAQ — используется и из кнопки, и из команды /faq."""
    faq_text = (
        "❓ *Часто задаваемые вопросы*\n"
        "━━━━━━━━━━━━━━━━━━━━━\n\n"
        "🚀 *Вывод в топ*\n"
        "❔ Что такое вывод бота в топ?\n"
        "▶️ Мы нагоняем заданное количество ботов в Telegram-поиск, благодаря чему ваш бот поднимается в выдаче по ключевым словам и получает органический трафик.\n\n"
        "❔ Сколько держится эффект?\n"
        "▶️ Обычно 3–7 дней, зависит от конкуренции в нише. Рекомендуем повторять раз в неделю для стабильного результата.\n\n"
        "❔ Нужен ли у меня готовый бот?\n"
        "▶️ Нет — можем создать бота под ключ. Выберите соответствующий вариант при оформлении заказа.\n\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "💬 *Чаты и 📢 Каналы*\n"
        "❔ Что значит «чат 2020», «канал 2022» и т.д.?\n"
        "▶️ Это год регистрации аккаунта. Чем старше — тем выше доверие Telegram, меньше риск ограничений. Аккаунты 2020–2021 самые «прогретые».\n\n"
        "❔ Нужно ли мне давать свою ссылку?\n"
        "▶️ Нет. После оплаты наш менеджер присылает вам ссылки на чаты/каналы, в которые вступают участники.\n\n"
        "❔ Участники живые?\n"
        "▶️ Да, это реальные Telegram-аккаунты с историей активности. Не боты.\n\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "👥 *Инвайтинг*\n"
        "❔ Как работает инвайтинг?\n"
        "▶️ Мы добавляем живых участников напрямую в ваш чат или канал. Вам нужно выдать права на добавление участников или временный доступ.\n\n"
        "❔ Будут ли они активны?\n"
        "▶️ Инвайтинг обеспечивает прирост аудитории. Активность зависит от контента вашего канала.\n\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "💳 *Оплата и баланс*\n"
        "❔ Какие способы оплаты?\n"
        "▶️ USDT (TRC-20, TON, BEP-20) и CryptoBot. После пополнения баланса можно платить в один клик.\n\n"
        "❔ Как пополнить баланс?\n"
        "▶️ Личный кабинет → 💳 Пополнить → выберите сумму и способ.\n\n"
        "❔ Возвращают ли деньги?\n"
        "▶️ Да. Если заказ отклонён или не выполнен — средства возвращаются на баланс автоматически.\n\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "🎁 *Промокоды и рефералка*\n"
        "❔ Как получить скидку?\n"
        "▶️ Используйте промокод при оформлении заказа (кнопка 🎁 Промокод в личном кабинете).\n\n"
        "❔ Как работает реферальная программа?\n"
        f"▶️ Вы получаете *{int(REFERRAL_PERCENT)}%* с каждого заказа приглашённого друга навсегда. Ссылка в разделе 👥 Рефералка.\n\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "⏱ *Сроки выполнения*\n"
        "❔ Когда начнётся выполнение?\n"
        "▶️ После подтверждения оплаты администратором — в течение 1–3 часов в рабочее время (9:00–23:00 МСК).\n\n"
        "❔ Как отслеживать статус?\n"
        "▶️ Личный кабинет → 📋 Мои заявки. При изменении статуса приходит уведомление."
    )
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("📚 Гайды и кейсы", url=GUIDES_URL),
        types.InlineKeyboardButton("🌐 Сайт TG STONE", url=SITE_URL),
    )
    bot.send_message(cid, faq_text, parse_mode="Markdown", reply_markup=kb)

@bot.message_handler(commands=["faq"])
def cmd_faq(msg):
    send_faq(msg.chat.id)

@bot.message_handler(commands=["support"])
def cmd_support(msg):
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("🌐 Перейти на сайт", url=SITE_URL),
        types.InlineKeyboardButton("💬 Связаться с техподдержкой", url=f"https://t.me/{ADMIN_USERNAME.lstrip('@') if ADMIN_USERNAME else str(ADMIN_ID)}"),
        types.InlineKeyboardButton("🤝 Наши партнёры", callback_data="show_partners"),
    )
    bot.send_message(
        msg.chat.id,
        "📞 *Контакты TG STONE*\n\n"
        "Выберите нужный раздел:",
        parse_mode="Markdown",
        reply_markup=kb
    )

@bot.message_handler(commands=["orders"])
def cmd_orders(msg):
    if msg.chat.id == ADMIN_ID:
        with ManagedSession() as db:
            orders = db.query(Order).order_by(Order.created_at.desc()).limit(15).all()
            if not orders:
                bot.send_message(msg.chat.id, "📭 Заявок нет.")
                return
            icons = {"new": "🆕", "paid": "💳", "accepted": "✅", "rejected": "❌", "done": "🏁", "cancelled": "🚫"}
            text = f"📋 *Всего заявок: {db.query(Order).count()}*\n\n"
            for o in orders:
                text += f"{icons.get(o.status, '🆕')} `#{o.id}` *{o.service_name}* | {o.created_at.strftime('%d.%m')}\n"
            bot.send_message(msg.chat.id, text, parse_mode="Markdown")
    else:
        show_my_orders(msg.chat.id)

@bot.message_handler(commands=["stats"])
def cmd_stats(msg):
    if msg.chat.id != ADMIN_ID:
        return
    with ManagedSession() as db:
        total_users = db.query(User).count()
        total_orders = db.query(Order).count()
        total_rev = db.query(func.sum(Order.price_usd)).filter(Order.status.in_(["paid", "accepted", "done"])).scalar() or 0
        total_balance = db.query(func.sum(User.balance)).scalar() or 0
        today = datetime.utcnow().replace(hour=0, minute=0, second=0)
        today_orders = db.query(Order).filter(Order.created_at >= today).count()
        today_rev = db.query(func.sum(Order.price_usd)).filter(Order.created_at >= today, Order.status.in_(["paid", "accepted", "done"])).scalar() or 0
        text = (f"📊 *Статистика*\n\n"
                f"👥 Клиентов: *{total_users}*\n"
                f"📋 Заявок: *{total_orders}*\n"
                f"💰 Выручка: *${total_rev:.2f}*\n"
                f"💳 Балансы пользователей: *${total_balance:.2f}*\n\n"
                f"📅 Сегодня: *{today_orders}* заявок, *${today_rev:.2f}*")
        bot.send_message(msg.chat.id, text, parse_mode="Markdown")

@bot.message_handler(commands=["addpartner"])
def cmd_addpartner(msg):
    """Добавить партнёра/рекламу. Формат: /addpartner [ad|ref] Название | Описание | URL"""
    if msg.chat.id != ADMIN_ID:
        return
    parts = msg.text.replace("/addpartner", "").strip()
    try:
        type_flag, rest = parts.split(" ", 1)
        name, description, url = [x.strip() for x in rest.split("|")]
        is_ad = type_flag.lower() == "ad"
        PARTNERS.append({"name": name, "description": description, "url": url, "is_ad": is_ad})
        tag = "Реклама" if is_ad else "Партнёр"
        bot.send_message(msg.chat.id,
            f"✅ Добавлен [{tag}]: *{name}*\n🔗 {url}",
            parse_mode="Markdown"
        )
    except Exception:
        bot.send_message(msg.chat.id,
            "Формат:\n`/addpartner ad Название | Описание | https://t.me/...`\n"
            "или\n`/addpartner ref Название | Описание | https://t.me/...`",
            parse_mode="Markdown"
        )

@bot.message_handler(commands=["listpartners"])
def cmd_listpartners(msg):
    """Список всех партнёров"""
    if msg.chat.id != ADMIN_ID:
        return
    if not PARTNERS:
        bot.send_message(msg.chat.id, "Партнёров пока нет. Добавьте через /addpartner")
        return
    text = "🤝 *Список партнёров:*\n\n"
    for i, p in enumerate(PARTNERS, 1):
        tag = "Реклама" if p.get("is_ad") else "Партнёр"
        text += f"{i}. [{tag}] *{p['name']}*\n{p['description']}\n{p['url']}\n\n"
    bot.send_message(msg.chat.id, text, parse_mode="Markdown")

@bot.message_handler(commands=["delpartner"])
def cmd_delpartner(msg):
    """Удалить партнёра по номеру. Формат: /delpartner 1"""
    if msg.chat.id != ADMIN_ID:
        return
    try:
        idx = int(msg.text.split()[1]) - 1
        removed = PARTNERS.pop(idx)
        bot.send_message(msg.chat.id, f"✅ Удалён: *{removed['name']}*", parse_mode="Markdown")
    except Exception:
        bot.send_message(msg.chat.id, "Формат: `/delpartner 1` (номер из /listpartners)", parse_mode="Markdown")

@bot.message_handler(commands=["addpromo"])
def cmd_addpromo(msg):
    if msg.chat.id != ADMIN_ID:
        return
    parts = msg.text.split()
    if len(parts) < 3:
        bot.send_message(msg.chat.id, "Формат: `/addpromo КОД ПРОЦЕНТ`", parse_mode="Markdown")
        return
    try:
        code, pct = parts[1].upper(), float(parts[2])
        PromoCRUD.create(code, pct)
        bot.send_message(msg.chat.id, f"✅ Промокод `{code}` создан: -{pct}%", parse_mode="Markdown")
    except Exception as e:
        bot.send_message(msg.chat.id, f"❌ Ошибка: {e}")

@bot.message_handler(commands=["broadcast"])
def cmd_broadcast(msg):
    if msg.chat.id != ADMIN_ID:
        return
    text = msg.text.replace("/broadcast", "", 1).strip()
    if not text:
        bot.send_message(msg.chat.id, "Формат: `/broadcast Текст`", parse_mode="Markdown")
        return
    fsm.set_state(msg.chat.id, State.ADMIN_BROADCAST)
    fsm.get(msg.chat.id).temp_comment = text
    bot.send_message(msg.chat.id, f"📤 Отправить всем?\n\n{text}", reply_markup=confirm_kb())


@bot.callback_query_handler(func=lambda c: True)
def handle_callback(call):
    cid = call.message.chat.id
    data = call.data

    # ИСПРАВЛЕНИЕ: Проверяем состояние ДО обработки
    current_state = fsm.get_state(cid)

    try:
        _handle_callback_inner(call, cid, data, current_state)
    except Exception as e:
        logger.error(f"handle_callback error: {e}", exc_info=True)
        try:
            bot.answer_callback_query(call.id, "⚠️ Ошибка. Попробуйте ещё раз.")
        except Exception:
            pass
    return


def _handle_callback_inner(call, cid, data, current_state):

    if data.startswith("cat_"):
        cat = data.replace("cat_", "")
        if cat == "stars":
            text = (
                "⭐ *Telegram Звёзды*\n\n"
                "Официальная валюта Telegram. Используются для поддержки авторов, "
                "оплаты внутри ботов и повышения видимости контента.\n\n"
                "Как выполняется: вы указываете @username получателя и выбираете пакет. "
                "Звёзды отправляем через официального поставщика в течение 15–60 минут "
                "после подтверждения оплаты.\n\n"
                "👇 Выберите пакет:"
            )
            send_with_image(cid, "stars", text, reply_markup=stars_packages_kb())
            try:
                bot.delete_message(cid, call.message.id)
            except Exception:
                pass
        elif cat in ["top", "chats", "channels"]:
            desc = CATEGORY_DESCRIPTIONS.get(cat, "Выберите услугу:")
            try:
                bot.delete_message(cid, call.message.id)
            except Exception:
                pass
            send_with_image(cid, cat, desc, reply_markup=category_menu(cat))
        elif cat in ["inviting", "smm"]:
            start_order(cid, cat)

    elif data.startswith("stars_pkg_"):
        pkg_idx = int(data.replace("stars_pkg_", ""))
        pkg = STARS_PACKAGES[pkg_idx]
        ctx = fsm.get(cid)
        ctx.stars_package = {**pkg, "idx": pkg_idx}
        ctx.state = State.AWAITING_STARS_USERNAME
        safe_edit(
            cid, call.message.id,
            f"⭐ *{pkg['label']}*\n\n"
            f"Введите *@username* Telegram-аккаунта, на который отправить звёзды:\n"
            f"_(например: `@ivan` или `ivan`)_",
            parse_mode="Markdown"
        )

    elif data.startswith("stars_pay_manual_"):
        order_id = data.replace("stars_pay_manual_", "")
        order = OrderCRUD.get(order_id)
        if not order:
            return
        text = (
            f"💳 *Оплата #{order_id}*\n\n"
            f"💰 Сумма: *${order.price_usd}*\n\n"
            f"🔷 *USDT TRC-20:*\n`{PAYMENT_DETAILS['usdt_trc20']}`\n\n"
            f"🟠 *USDT TON:*\n`{PAYMENT_DETAILS['usdt_ton']}`\n\n"
            f"💳 *USDT BEP-20:*\n`{PAYMENT_DETAILS['usdt_bep20']}`\n\n"
            f"После оплаты нажмите ✅"
        )
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("✅ Я оплатил", callback_data=f"stars_paid_{order_id}"))
        kb.add(types.InlineKeyboardButton("❌ Отмена", callback_data="stars_cancel"))
        bot.send_message(cid, text, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("stars_pay_crypto_"):
        order_id = data.replace("stars_pay_crypto_", "")
        order = OrderCRUD.get(order_id)
        if not order:
            return
        bot.answer_callback_query(call.id, "Создаём счёт...")
        url, inv_id = create_crypto_invoice(order_id, order.price_usd)
        if url:
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("💸 Оплатить", url=url))
            kb.add(types.InlineKeyboardButton("🔄 Проверить", callback_data=f"stars_check_{order_id}_{inv_id}"))
            bot.send_message(cid, f"💸 *Оплата через CryptoBot*\nСумма: *${order.price_usd} USDT*", parse_mode="Markdown", reply_markup=kb)
        else:
            bot.send_message(cid, "⚠️ Ошибка создания счёта. Используйте ручную оплату.")

    elif data.startswith("stars_pay_balance_"):
        order_id = data.replace("stars_pay_balance_", "")
        order = OrderCRUD.get(order_id)
        user = _query_user_by_tg(cid)
        if not order or not user:
            return
        if user.balance < order.price_usd:
            bot.answer_callback_query(call.id, "Недостаточно средств на балансе!", show_alert=True)
            return
        if UserCRUD.update_balance(user.id, order.price_usd, "payment", f"Оплата звёзд #{order_id}"):
            _stars_notify_admin(order, user)
            OrderCRUD.update_status(order_id, "paid", paid_at=datetime.utcnow())
            bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
            bot.send_message(cid,
                f"✅ *Оплачено с баланса!*\n\n"
                f"⭐ Заказ #{order_id} принят. Звёзды придут в течение 15–60 минут.",
                parse_mode="Markdown", reply_markup=main_menu()
            )
        else:
            bot.answer_callback_query(call.id, "Ошибка оплаты!")

    elif data.startswith("stars_paid_"):
        order_id = data.replace("stars_paid_", "")
        order = OrderCRUD.get(order_id)
        user = _query_user_by_tg(cid)
        if not order or not user:
            return
        OrderCRUD.update_status(order_id, "paid", paid_at=datetime.utcnow())
        _stars_notify_admin(order, user)
        bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
        bot.send_message(cid,
            f"✅ *Уведомление отправлено!*\n\n"
            f"⭐ Заказ #{order_id} на проверке. Звёзды придут в течение 15–60 минут.",
            parse_mode="Markdown", reply_markup=main_menu()
        )

    elif data.startswith("stars_check_"):
        # rsplit чтобы не сломаться на order_id с подчёркиванием
        rest = data.replace("stars_check_", "")
        order_id, inv_id = rest.rsplit("_", 1)
        bot.answer_callback_query(call.id, "Проверяем...")
        status = check_crypto_payment(inv_id)
        if status == "paid":
            order = OrderCRUD.get(order_id)
            user = _query_user_by_tg(cid)
            OrderCRUD.update_status(order_id, "paid", paid_at=datetime.utcnow())
            _stars_notify_admin(order, user)
            bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
            bot.send_message(cid,
                f"✅ *Оплата получена!*\n\n⭐ Заказ #{order_id} принят. Звёзды придут в течение 15–60 минут.",
                parse_mode="Markdown", reply_markup=main_menu()
            )
        elif status == "expired":
            bot.answer_callback_query(call.id, "⏰ Счёт истёк.", show_alert=True)
        else:
            bot.answer_callback_query(call.id, "⏳ Оплата ещё не поступила", show_alert=True)

    elif data.startswith("stars_done_"):
        if cid != ADMIN_ID:
            return
        order_id = data.replace("stars_done_", "")
        OrderCRUD.update_status(order_id, "done")
        order = OrderCRUD.get(order_id)
        bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
        bot.send_message(ADMIN_ID, f"✅ Заказ #{order_id} помечен как выполненный.")
        if order:
            user = _query_user_by_id(order.user_id)
            if user:
                bot.send_message(user.telegram_id,
                    f"⭐ *Звёзды отправлены!*\n\n"
                    f"Заказ #{order_id} выполнен. Проверьте ваш аккаунт.",
                    parse_mode="Markdown"
                )

    elif data.startswith("stars_reject_"):
        if cid != ADMIN_ID:
            return
        order_id = data.replace("stars_reject_", "")
        order = OrderCRUD.get(order_id)
        if order and order.price_usd:
            user = _query_user_by_id(order.user_id)
            if user:
                UserCRUD.update_balance(user.id, order.price_usd, "refund", f"Возврат за звёзды #{order_id}")
                bot.send_message(user.telegram_id,
                    f"❌ *Заказ #{order_id} отклонён.*\n💰 ${order.price_usd} возвращены на баланс.",
                    parse_mode="Markdown"
                )
        OrderCRUD.update_status(order_id, "rejected")
        bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
        bot.send_message(ADMIN_ID, f"❌ Заказ #{order_id} отклонён, деньги возвращены.")

    elif data == "stars_cancel":
        fsm.clear(cid)
        safe_edit(cid, call.message.id, "❌ Отменено.", reply_markup=main_menu())

    elif data == "back_main":
        fsm.clear(cid)
        safe_edit(cid, call.message.id, "🛍 *Выберите услугу:*", parse_mode="Markdown", reply_markup=main_menu())

    elif data == "show_partners":
        bot.answer_callback_query(call.id)
        admin_username = ADMIN_USERNAME.lstrip("@") if ADMIN_USERNAME else str(ADMIN_ID)

        kb_p = types.InlineKeyboardMarkup(row_width=1)
        if PARTNERS:
            for p in PARTNERS:
                kb_p.add(types.InlineKeyboardButton(f"🌐 {p['name']} — перейти", url=p["url"]))
        kb_p.add(types.InlineKeyboardButton("📩 Разместить рекламу", url=f"https://t.me/{admin_username}"))
        kb_p.add(types.InlineKeyboardButton("◀️ Назад", callback_data="contacts_back"))

        lines = ["🤝 *Наши партнёры*", ""]
        if PARTNERS:
            for p in PARTNERS:
                icon = "📢" if p.get("is_ad") else "🤝"
                lines.append(f"{icon} *{p['name']}*")
                lines.append(p["description"])
                lines.append("")
        else:
            lines.append("⏳ Раздел пополняется!")

        caption = "\n".join(lines)

        # Пробуем отправить с картинкой
        sent = False
        for p in PARTNERS:
            img_path = p.get("image_path", "")
            file_id = p.get("image_file_id", "")

            if file_id:
                try:
                    msg_sent = bot.send_photo(cid, photo=file_id, caption=caption, parse_mode="Markdown", reply_markup=kb_p)
                    sent = True
                    break
                except Exception:
                    p["image_file_id"] = ""

            if not sent and img_path and os.path.exists(img_path):
                try:
                    with open(img_path, "rb") as f:
                        msg_sent = bot.send_photo(cid, photo=f, caption=caption, parse_mode="Markdown", reply_markup=kb_p)
                    if msg_sent and msg_sent.photo:
                        p["image_file_id"] = msg_sent.photo[-1].file_id
                    sent = True
                    break
                except Exception as e:
                    logger.warning(f"show_partners photo error: {e}")

        if not sent:
            bot.send_message(cid, caption, parse_mode="Markdown", reply_markup=kb_p)

    elif data == "contacts_back":
        bot.answer_callback_query(call.id)
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(
            types.InlineKeyboardButton("🌐 Перейти на сайт", url=SITE_URL),
            types.InlineKeyboardButton("💬 Связаться с техподдержкой", url=f"https://t.me/{ADMIN_USERNAME.lstrip('@') if ADMIN_USERNAME else str(ADMIN_ID)}"),
            types.InlineKeyboardButton("🤝 Наши партнёры", callback_data="show_partners"),
        )
        bot.send_message(cid, "📞 *Контакты TG STONE*\n\nВыберите нужный раздел:", parse_mode="Markdown", reply_markup=kb)

    elif data == "enter_promo":
        fsm.set_state(cid, State.AWAITING_PROMO)
        safe_edit(cid, call.message.id, "🎁 Введите промокод:")

    elif data == "referral":
        show_referral(cid)

    elif data == "my_orders":
        show_my_orders(cid)

    elif data == "view_balance":
        show_balance(cid)

    elif data == "deposit_balance":
        ask_deposit_amount(cid)

    elif data.startswith("deposit_usdt_"):
        bot.answer_callback_query(call.id)
        amount = float(data.replace("deposit_usdt_", ""))
        show_deposit_details(cid, amount, "usdt")

    elif data.startswith("deposit_crypto_"):
        bot.answer_callback_query(call.id, "Создаём счёт...")
        amount = float(data.replace("deposit_crypto_", ""))
        create_deposit_invoice(cid, amount)

    elif data.startswith("deposit_check_"):
        # rsplit чтобы не сломаться: формат deposit_check_{inv_id}_{amount}
        rest = data.replace("deposit_check_", "")
        if "_" in rest:
            inv_id, amount = rest.rsplit("_", 1)
            status = check_crypto_payment(inv_id)
            if status == "paid":
                user = _query_user_by_tg(cid)
                if user:
                    # ИСПРАВЛЕНИЕ БАГ 5: Проверяем нет ли уже транзакции с этим invoice_id
                    invoice_desc = f"Пополнение через CryptoBot inv:{inv_id}"
                    with ManagedSession() as db:
                        existing = db.query(Transaction).filter(
                            Transaction.user_id == user.id,
                            Transaction.description == invoice_desc
                        ).first()
                    if existing:
                        bot.answer_callback_query(call.id, "✅ Баланс уже зачислен!", show_alert=True)
                    else:
                        UserCRUD.update_balance(user.id, float(amount), "deposit", invoice_desc)
                        bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
                        bot.send_message(cid, f"✅ Баланс пополнен на ${float(amount):.2f}!", reply_markup=main_menu())
                        if ADMIN_ID:
                            bot.send_message(ADMIN_ID, f"💰 Пополнение баланса: @{user.username or user.telegram_id} +${float(amount):.2f}")
            elif status == "expired":
                bot.answer_callback_query(call.id, "⏰ Счёт истёк.", show_alert=True)
            else:
                bot.answer_callback_query(call.id, "⏳ Оплата ещё не поступила", show_alert=True)

    elif data == "cancel_deposit":
        fsm.clear(cid)
        safe_edit(cid, call.message.id, "❌ Пополнение отменено.", reply_markup=main_menu())

    elif data.startswith("deposit_done_"):
        amount_str = data.replace("deposit_done_", "")
        try:
            amount = float(amount_str)
            bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
            bot.send_message(cid,
                f"✅ *Заявка на пополнение отправлена!*\n\n"
                f"💵 Сумма: ${amount:.2f}\n"
                f"⏳ Ожидайте подтверждения администратора (5–15 мин)",
                parse_mode="Markdown", reply_markup=main_menu()
            )
            if ADMIN_ID:
                user = _query_user_by_tg(cid)
                kb_adm = types.InlineKeyboardMarkup()
                kb_adm.add(types.InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_deposit_{user.id}_{amount}"))
                kb_adm.add(types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_deposit_{user.id}"))
                bot.send_message(ADMIN_ID,
                    f"💳 *Запрос на пополнение*\n"
                    f"👤 @{user.username or 'нет'} (ID: {user.telegram_id})\n"
                    f"💵 Сумма: ${amount:.2f}",
                    parse_mode="Markdown", reply_markup=kb_adm
                )
        except (ValueError, Exception) as e:
            logger.error(f"deposit_done error: {e}")

    elif data.startswith("confirm_deposit_"):
        if cid == ADMIN_ID:
            rest = data.replace("confirm_deposit_", "")
            if "_" in rest:
                uid_str, amount_str = rest.rsplit("_", 1)
                uid, amount = int(uid_str), float(amount_str)
                UserCRUD.update_balance(uid, amount, "deposit", "Пополнение подтверждено админом")
                user = _query_user_by_id(uid)
                bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
                bot.send_message(ADMIN_ID, f"✅ Баланс пользователя пополнен на ${amount:.2f}")
                if user:
                    bot.send_message(user.telegram_id,
                        f"✅ *Баланс пополнен!*\n💰 +${amount:.2f}\nТекущий баланс: *${user.balance:.2f}*",
                        parse_mode="Markdown", reply_markup=main_menu()
                    )

    elif data.startswith("reject_deposit_"):
        if cid == ADMIN_ID:
            uid = int(data.replace("reject_deposit_", ""))
            user = _query_user_by_id(uid)
            bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
            bot.send_message(ADMIN_ID, "❌ Пополнение отклонено.")
            if user:
                bot.send_message(user.telegram_id, "❌ Запрос на пополнение отклонён. Обратитесь в поддержку.", reply_markup=main_menu())

    elif data == "view_cart":
        show_cart(cid)

    elif data == "add_to_cart":
        add_to_cart_handler(call, cid)

    elif data == "buy_now":
        buy_now_handler(call, cid)

    elif data == "checkout_cart":
        checkout_cart_handler(call, cid)

    elif data == "clear_cart":
        clear_cart_handler(call, cid)

    elif data.startswith("order_"):
        service_key = data.replace("order_", "")
        start_order(cid, service_key)

    elif data == "top_has_bot":
        ctx = fsm.get(cid)
        ctx.top_own_bot = True
        ctx.state = State.AWAITING_TOP_BOT_LINK
        safe_edit(
            cid, call.message.id,
            "🔗 Отлично! Введите ссылку на вашего бота (например: `https://t.me/mybotname`):",
            parse_mode="Markdown"
        )

    elif data == "top_turnkey":
        ctx = fsm.get(cid)
        ctx.top_own_bot = False
        ctx.temp_link = "🤖 Заказ бота под ключ"
        ctx.temp_qty = "1"
        ctx.state = State.AWAITING_COMMENT
        safe_edit(
            cid, call.message.id,
            "🤖 *Бот под ключ*\n\n"
            "Наш менеджер свяжется с вами и согласует детали.\n\n"
            "Опишите кратко что должен делать ваш бот (или напишите «-»):",
            parse_mode="Markdown"
        )

    elif data == "inviting_has_base":
        # Есть своя база — менеджер свяжется
        ctx = fsm.get(cid)
        fsm.clear(cid)
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("💬 Чаты — купить сейчас", callback_data="cat_chats"))
        kb.add(types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"))
        safe_edit(
            cid, call.message.id,
            f"✅ *Отлично!*\n\n"
            f"👥 Количество: *{ctx.temp_qty or '?'} человек*\n"
            f"📋 База: своя\n\n"
            f"Менеджер свяжется с вами в ближайшее время для уточнения деталей и запуска.\n\n"
            f"Пока что можете купить чаты для инвайтинга:",
            parse_mode="Markdown",
            reply_markup=kb
        )
        if ADMIN_ID:
            user = _query_user_by_tg(cid)
            bot.send_message(
                ADMIN_ID,
                f"👥 *ИНВАЙТИНГ — своя база*\n\n"
                f"👤 @{user.username or cid}\n"
                f"🔢 Количество: {ctx.temp_qty or '?'} человек",
                parse_mode="Markdown"
            )

    elif data == "inviting_need_parse":
        # Нужен парсинг — спрашиваем есть ли группы
        ctx = fsm.get(cid)
        ctx.state = State.AWAITING_INVITING_GROUPS
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(
            types.InlineKeyboardButton("✅ Да, есть группы", callback_data="inviting_has_groups"),
            types.InlineKeyboardButton("❌ Нет, нужна помощь", callback_data="inviting_no_groups"),
            types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"),
        )
        safe_edit(
            cid, call.message.id,
            "🔍 *Парсинг аудитории*\n\n"
            "Есть ли у вас группы или чаты, аудиторию которых нужно спарсить?",
            parse_mode="Markdown",
            reply_markup=kb
        )

    elif data == "inviting_has_groups":
        # Есть группы для парсинга
        ctx = fsm.get(cid)
        fsm.clear(cid)
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("💬 Чаты — купить сейчас", callback_data="cat_chats"))
        kb.add(types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"))
        safe_edit(
            cid, call.message.id,
            f"✅ *Принято!*\n\n"
            f"👥 Количество: *{ctx.temp_qty or '?'} человек*\n"
            f"📋 Парсинг: из ваших групп\n\n"
            f"Менеджер свяжется с вами — уточним ссылки на группы и запустим парсинг.\n\n"
            f"Пока что можете купить чаты для инвайтинга:",
            parse_mode="Markdown",
            reply_markup=kb
        )
        if ADMIN_ID:
            user = _query_user_by_tg(cid)
            bot.send_message(
                ADMIN_ID,
                f"👥 *ИНВАЙТИНГ — парсинг (есть группы)*\n\n"
                f"👤 @{user.username or cid}\n"
                f"🔢 Количество: {ctx.temp_qty or '?'} человек",
                parse_mode="Markdown"
            )

    elif data == "inviting_no_groups":
        # Нет групп для парсинга
        ctx = fsm.get(cid)
        fsm.clear(cid)
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("💬 Чаты — купить сейчас", callback_data="cat_chats"))
        kb.add(types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"))
        safe_edit(
            cid, call.message.id,
            f"✅ *Принято!*\n\n"
            f"👥 Количество: *{ctx.temp_qty or '?'} человек*\n"
            f"📋 Парсинг: подберём чаты сами\n\n"
            f"Менеджер свяжется с вами — обсудим тематику и гео, подберём подходящие чаты для парсинга.\n\n"
            f"Пока что можете купить чаты для инвайтинга:",
            parse_mode="Markdown",
            reply_markup=kb
        )
        if ADMIN_ID:
            user = _query_user_by_tg(cid)
            bot.send_message(
                ADMIN_ID,
                f"👥 *ИНВАЙТИНГ — парсинг (нет групп)*\n\n"
                f"👤 @{user.username or cid}\n"
                f"🔢 Количество: {ctx.temp_qty or '?'} человек",
                parse_mode="Markdown"
            )

    elif data == "inviting_buy_chat":
        # Нет чата — показываем каталог чатов
        fsm.clear(cid)
        safe_edit(
            cid, call.message.id,
            "💬 *Выберите чат для покупки:*\n\n"
            "После покупки сможете сразу заказать инвайтинг в него.",
            parse_mode="Markdown",
            reply_markup=category_menu("chats")
        )

    elif data == "cancel_order":
        fsm.clear(cid)
        safe_edit(cid, call.message.id, "❌ Отменено.", reply_markup=main_menu())

    elif data.startswith("pay_manual_"):
        show_payment_details(cid, data.replace("pay_manual_", ""))
        bot.answer_callback_query(call.id)

    elif data.startswith("pay_crypto_"):
        create_crypto_payment(call, cid, data.replace("pay_crypto_", ""))

    elif data.startswith("pay_balance_"):
        pay_with_balance(call, cid, data.replace("pay_balance_", ""))

    elif data.startswith("pay_other_"):
        bot.answer_callback_query(call.id)
        order_id = data.replace("pay_other_", "")
        order = OrderCRUD.get(order_id)
        user_bal = _query_user_by_tg(cid)
        send_invoice(cid, order, user_bal.balance if user_bal else 0)

    elif data.startswith("pay_check_"):
        rest = data.replace("pay_check_", "")
        if "_" in rest:
            order_id, inv_id = rest.rsplit("_", 1)
        else:
            order_id, inv_id = rest, None
        check_payment(call, cid, order_id, inv_id)

    elif data.startswith("pay_done_"):
        mark_paid(call, cid, data.replace("pay_done_", ""))

    elif data.startswith("pay_cancel_"):
        cancel_order(call, cid, data.replace("pay_cancel_", ""))

    elif data.startswith("admin_accept_"):
        process_admin_action(call, data.replace("admin_accept_", ""), "accepted")

    elif data.startswith("admin_reject_"):
        process_admin_action(call, data.replace("admin_reject_", ""), "rejected")

    elif data.startswith("admin_msg_"):
        fsm.set_state(cid, State.ADMIN_MSG)
        fsm.get(cid).target_order_id = data.replace("admin_msg_", "")
        bot.send_message(cid, "✏️ Введите сообщение клиенту:")

    elif data.startswith("admin_refund_"):
        process_refund(call, data.replace("admin_refund_", ""))

    # ИСПРАВЛЕНИЕ: Разделяем обработчики для разных состояний
    elif data == "confirm_order":
        if current_state == State.ADMIN_BROADCAST:
            do_broadcast(call, cid)
        else:
            finalize_order(call, cid)

    bot.answer_callback_query(call.id)

# ── Команды бэкапа ──────────────────────────────────────────────────────────

@bot.message_handler(commands=['backup'])
def cmd_backup(message):
    """Создать бэкап вручную."""
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "❌ Нет доступа")
        return
    bot.send_chat_action(message.chat.id, 'typing')
    data, result = create_backup()
    if data is None:
        bot.reply_to(message, f"❌ Ошибка: {result}")
        return
    size_mb = len(data) / 1024 / 1024
    filepath = save_backup_file(data, result)
    try:
        with open(filepath, "rb") as f:
            info, _ = get_backup_info()
            bot.send_document(
                message.chat.id, f,
                caption=(f"📦 *Бэкап создан*\n"
                         f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                         f"📊 {size_mb:.2f} MB | 💾 {len(info)}/{MAX_BACKUPS}"),
                parse_mode='Markdown'
            )
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка отправки файла: {e}")

@bot.message_handler(commands=['backups'])
def cmd_backups(message):
    """Показать список сохранённых бэкапов."""
    if message.from_user.id != ADMIN_ID:
        return
    info, total = get_backup_info()
    if not info:
        bot.reply_to(message, "📭 Бэкапов нет")
        return
    lines = ["📦 *Сохранённые бэкапы:*\n"]
    for b in info:
        lines.append(f"{b['number']}. `{b['filename']}`\n   📊 {b['size']} | 🕐 {b['age']}")
    lines.append(f"\n💾 Всего: {total / 1024 / 1024:.2f} MB | Лимит: {MAX_BACKUPS}")
    bot.reply_to(message, "\n".join(lines), parse_mode='Markdown')

@bot.message_handler(commands=['restore'])
def cmd_restore(message):
    """Восстановить БД из бэкапа."""
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) != 2:
        bot.reply_to(message,
            "ℹ️ `/restore 1` — номер из /backups\n\n🛡 Перед восстановлением автоматически создаётся аварийный бэкап.",
            parse_mode='Markdown')
        return
    try:
        num = int(parts[1])
    except ValueError:
        bot.reply_to(message, "❌ Укажи номер бэкапа числом")
        return
    info, _ = get_backup_info()
    if not info or num < 1 or num > len(info):
        bot.reply_to(message, "❌ Бэкап не найден. Проверь /backups")
        return
    selected = info[num - 1]
    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("✅ Восстановить", callback_data=f"restore_confirm:{num}"),
        types.InlineKeyboardButton("❌ Отмена", callback_data="restore_cancel")
    )
    bot.reply_to(message,
        f"⚠️ *Восстановление бэкапа #{num}*\n\n"
        f"`{selected['filename']}`\n"
        f"📊 {selected['size']} | 🕐 {selected['age']}\n\n"
        f"🛡 Будет создан аварийный бэкап текущего состояния\n"
        f"❗️ Текущие данные будут заменены!",
        parse_mode='Markdown', reply_markup=markup)

@bot.callback_query_handler(func=lambda c: c.data.startswith('restore_confirm:'))
def on_restore_confirm(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "❌ Нет доступа")
        return
    num = int(call.data.split(':')[1])
    info, _ = get_backup_info()
    if not info or num < 1 or num > len(info):
        bot.edit_message_text("❌ Бэкап не найден", call.message.chat.id, call.message.message_id)
        return
    selected = info[num - 1]
    # Шаг 1: аварийный бэкап
    bot.edit_message_text("⏳ Шаг 1/3: Создание аварийного бэкапа...",
        call.message.chat.id, call.message.message_id)
    emergency, err = create_backup()
    if emergency is None:
        bot.edit_message_text(f"❌ *Отменено*\n\nНе удалось создать аварийный бэкап:\n{err}",
            call.message.chat.id, call.message.message_id, parse_mode='Markdown')
        return
    emg_ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    emg_ext = "db" if "sqlite" in DATABASE_URL else "sql"
    emg_name = f"{emg_ts}.{emg_ext}"
    emg_path = save_backup_file(emergency, emg_name, is_emergency=True)
    emg_size = len(emergency) / 1024 / 1024
    try:
        with open(emg_path, "rb") as f:
            bot.send_document(ADMIN_ID, f,
                caption=f"🛡 *Аварийный бэкап*\n📊 {emg_size:.2f} MB\nСоздан перед восстановлением",
                parse_mode='Markdown')
    except Exception as e:
        logger.warning(f"Не отправлен аварийный бэкап: {e}")
    # Шаг 2: восстановление
    bot.edit_message_text(f"⏳ Шаг 2/3: Восстановление...\n`{selected['filename']}`",
        call.message.chat.id, call.message.message_id, parse_mode='Markdown')
    ok, restore_err = restore_db(selected['path'])
    if not ok:
        bot.edit_message_text(
            f"❌ *Ошибка восстановления*\n\n`{restore_err}`\n\n🛡 Аварийный бэкап: `emergency_{emg_name}`",
            call.message.chat.id, call.message.message_id, parse_mode='Markdown')
        return
    # Шаг 3: проверка
    bot.edit_message_text("⏳ Шаг 3/3: Проверка...",
        call.message.chat.id, call.message.message_id)
    try:
        from sqlalchemy import text as sa_text
        with engine.connect() as conn:
            if "sqlite" in DATABASE_URL:
                r = conn.execute(sa_text("SELECT COUNT(*) FROM sqlite_master WHERE type='table'"))
            else:
                r = conn.execute(sa_text("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public'"))
            tables = r.scalar()
        bot.edit_message_text(
            f"✅ *Восстановлено!*\n\n"
            f"📥 Из: `{selected['filename']}`\n"
            f"📊 Таблиц: {tables}\n\n"
            f"🛡 Аварийный: `emergency_{emg_name}` ({emg_size:.2f} MB)",
            call.message.chat.id, call.message.message_id, parse_mode='Markdown')
    except Exception as e:
        bot.edit_message_text(
            f"⚠️ *Восстановлено, но проверка не удалась*\n\n{str(e)[:500]}",
            call.message.chat.id, call.message.message_id, parse_mode='Markdown')

@bot.callback_query_handler(func=lambda c: c.data == 'restore_cancel')
def on_restore_cancel(call):
    if call.from_user.id != ADMIN_ID:
        return
    bot.edit_message_text("❌ Восстановление отменено",
        call.message.chat.id, call.message.message_id)

@bot.message_handler(commands=['dbstatus'])
def cmd_dbstatus(message):
    """Статус базы данных (команда /dbstatus чтобы не конфликтовать с /status если есть)."""
    if message.from_user.id != ADMIN_ID:
        return
    try:
        from sqlalchemy import text as sa_text
        with engine.connect() as conn:
            if "sqlite" in DATABASE_URL:
                r = conn.execute(sa_text("SELECT COUNT(*) FROM sqlite_master WHERE type='table'"))
                tables = r.scalar()
                size_str = "—"
                try:
                    db_path = DATABASE_URL.replace("sqlite:///", "")
                    size_str = f"{os.path.getsize(db_path) / 1024 / 1024:.2f} MB"
                except Exception:
                    pass
            else:
                r = conn.execute(sa_text("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public'"))
                tables = r.scalar()
                r = conn.execute(sa_text("SELECT pg_size_pretty(pg_database_size(current_database()))"))
                size_str = r.scalar()
        info, _ = get_backup_info()
        bot.reply_to(message,
            f"✅ *БД работает*\n"
            f"📊 Таблиц: {tables}\n"
            f"💾 Размер: {size_str}\n"
            f"📦 Бэкапов: {len(info)}/{MAX_BACKUPS}",
            parse_mode='Markdown')
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: `{str(e)}`", parse_mode='Markdown')


@bot.message_handler(func=lambda m: True)
def handle_message(msg):
    cid = msg.chat.id
    state = fsm.get_state(cid)
    text = msg.text.strip() if msg.text else ""

    if text == "/cancel":
        fsm.clear(cid)
        bot.send_message(cid, "Отменено.", reply_markup=bottom_menu())
        return

    # ── Кнопки нижней панели ──────────────────────────────────────────────────
    if text == "👤 Личный кабинет":
        fsm.clear(cid)
        # Передаём username и first_name — если пользователя нет в БД, он будет создан
        user = _query_user_by_tg(cid, msg.from_user.username, msg.from_user.first_name)
        if not user:
            bot.send_message(cid, "⚠️ Ошибка базы данных. Попробуйте через несколько секунд или отправьте /start")
            return
        cart_count = CartCRUD.count(user.id)
        cart_hint = f" ({cart_count} товаров)" if cart_count > 0 else ""
        bot.send_message(
            cid,
            f"👤 *Личный кабинет*\n\n"
            f"💰 Баланс: *${user.balance:.2f}*\n"
            f"🛒 Корзина{cart_hint}\n"
            f"👥 Реферальная программа: *{int(REFERRAL_PERCENT)}%*",
            parse_mode="Markdown",
            reply_markup=cabinet_menu(user)
        )
        return

    if text == "🛍 Услуги":
        fsm.clear(cid)
        bot.send_message(cid, "🛍 *Выберите услугу:*", parse_mode="Markdown", reply_markup=main_menu())
        return

    if text == "❓ FAQ и гайды":
        send_faq(cid)
        return

    if text == "📞 Контакты":
        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(
            types.InlineKeyboardButton("🌐 Перейти на сайт", url=SITE_URL),
            types.InlineKeyboardButton("💬 Связаться с техподдержкой", url=f"https://t.me/{ADMIN_USERNAME.lstrip('@') if ADMIN_USERNAME else str(ADMIN_ID)}"),
            types.InlineKeyboardButton("🤝 Наши партнёры", callback_data="show_partners"),
        )
        bot.send_message(
            cid,
            "📞 *Контакты TG STONE*\n\n"
            "Выберите нужный раздел:",
            parse_mode="Markdown",
            reply_markup=kb
        )
        return
    # ─────────────────────────────────────────────────────────────────────────

    if state == State.AWAITING_PROMO:
        apply_promo(cid, text)
    elif state == State.AWAITING_STARS_USERNAME:
        process_stars_username(cid, text)
    elif state == State.AWAITING_INVITING_QTY:
        process_inviting_qty(cid, text)
    elif state == State.AWAITING_TOP_BOT_LINK:
        process_top_bot_link(cid, text)
    elif state == State.AWAITING_LINK:
        process_link(cid, text)
    elif state == State.AWAITING_QTY:
        process_qty(cid, text)
    elif state == State.AWAITING_COMMENT:
        process_comment(cid, text)
    elif state == State.AWAITING_DEPOSIT_AMOUNT:
        process_deposit_amount(cid, text)
    elif state == State.ADMIN_MSG:
        send_admin_msg(cid, text)
    else:
        bot.send_message(cid, "👇 Выберите раздел:", reply_markup=main_menu())

# ═══════════════════════════════════════════════════════════════════════════════
# ОБРАБОТЧИКИ КОРЗИНЫ
# ═══════════════════════════════════════════════════════════════════════════════

def show_cart(cid):
    """Показать корзину"""
    user = _query_user_by_tg(cid)
    if not user:
        return

    items = CartCRUD.get_items(user.id)
    if not items:
        bot.send_message(cid, "🛒 *Корзина пуста*\n\nДобавьте товары из меню!", parse_mode="Markdown", reply_markup=cart_kb(False))
        return

    total = CartCRUD.get_total(user.id)
    text = "🛒 *Ваша корзина:*\n\n"

    for i, item in enumerate(items, 1):
        price_str = f"${item.price_usd:.2f}" if item.price_usd else "по запросу"
        qty_label = f" × {item.quantity} шт." if item.quantity and item.quantity != "1" else ""
        text += f"{i}. *{item.service_name}*{qty_label}\n"
        text += f"   💰 {price_str} | 🔗 `{item.link[:35]}`\n\n"

    text += f"💵 *Итого: ${total:.2f}*"

    # Проверяем баланс
    if user.balance > 0:
        text += f"\n💰 Ваш баланс: ${user.balance:.2f}"
        if user.balance >= total:
            text += " ✅ Достаточно для оплаты!"
        else:
            needed = total - user.balance
            text += f"\n⚠️ Нужно ещё: ${needed:.2f}"

    bot.send_message(cid, text, parse_mode="Markdown", reply_markup=cart_kb(True))

def add_to_cart_handler(call, cid):
    """Добавить в корзину"""
    ctx = fsm.get(cid)
    if not ctx.service_key or not ctx.temp_link:
        bot.answer_callback_query(call.id, "Ошибка, начните заново")
        return

    user = _query_user_by_tg(cid)
    promo = PromoCRUD.get(ctx.promo_code) if ctx.promo_code else None

    # Добавляем в корзину
    item = CartCRUD.add_item(
        user_id=user.id,
        service_key=ctx.service_key,
        link=ctx.temp_link,
        qty=ctx.temp_qty or "1",
        comment=ctx.temp_comment,
        promo=promo
    )

    # Получаем обновленную корзину
    cart_count = CartCRUD.count(user.id)
    total = CartCRUD.get_total(user.id)

    bot.edit_message_text(
        f"✅ *Добавлено в корзину!*\n\n"
        f"📦 {item.service_name}\n"
        f"💰 ${item.price_usd or 0:.2f}\n\n"
        f"🛒 В корзине: {cart_count} товаров\n"
        f"💵 Общая сумма: ${total:.2f}",
        cid, call.message.id,
        parse_mode="Markdown",
        reply_markup=types.InlineKeyboardMarkup().add(
            types.InlineKeyboardButton("🛒 Перейти в корзину", callback_data="view_cart"),
            types.InlineKeyboardButton("🛍️ Продолжить покупки", callback_data="back_main")
        )
    )

    fsm.clear(cid)

def buy_now_handler(call, cid):
    """Купить сразу (без корзины)"""
    finalize_order(call, cid, from_cart=False)

def checkout_cart_handler(call, cid):
    """Оформить заказ из корзины"""
    user = _query_user_by_tg(cid)
    if not user:
        return

    items = CartCRUD.get_items(user.id)
    if not items:
        bot.answer_callback_query(call.id, "Корзина пуста!")
        return

    total = CartCRUD.get_total(user.id)

    # Проверяем баланс
    if user.balance < total:
        needed = total - user.balance
        bot.edit_message_text(
            f"⚠️ *Недостаточно средств!*\n\n"
            f"💵 Сумма заказа: ${total:.2f}\n"
            f"💰 Ваш баланс: ${user.balance:.2f}\n"
            f"❌ Не хватает: ${needed:.2f}\n\n"
            f"Пополните баланс для оформления заказа.",
            cid, call.message.id,
            parse_mode="Markdown",
            reply_markup=balance_kb()
        )
        return

    # Списываем с баланса и создаем заказы
    if UserCRUD.update_balance(user.id, total, "payment", f"Оплата корзины"):
        orders = OrderCRUD.create_from_cart(user.id, items)

        # Очищаем корзину
        CartCRUD.clear(user.id)

        # Отправляем подтверждение
        order_ids = ", ".join([f"#{o.id}" for o in orders])
        bot.edit_message_text(
            f"✅ *Заказ оформлен!*\n\n"
            f"📦 Заказы: {order_ids}\n"
            f"💰 Списано: ${total:.2f}\n\n"
            f"Ожидайте выполнения!",
            cid, call.message.id,
            parse_mode="Markdown",
            reply_markup=main_menu()
        )

        # Уведомляем админа
        if ADMIN_ID:
            for order in orders:
                bot.send_message(
                    ADMIN_ID,
                    f"🆕 *НОВАЯ ЗАЯВКА #{order.id}* (из корзины)\n\n"
                    f"👤 @{user.username or 'нет'}\n"
                    f"📦 {order.service_name}\n"
                    f"💰 ${order.price_usd or '?'}\n"
                    f"💳 Оплачено с баланса",
                    parse_mode="Markdown",
                    reply_markup=admin_kb(order.id)
                )
    else:
        bot.answer_callback_query(call.id, "Ошибка оплаты!")

def clear_cart_handler(call, cid):
    """Очистить корзину"""
    user = _query_user_by_tg(cid)
    if user:
        CartCRUD.clear(user.id)

    bot.edit_message_text(
        "🗑️ *Корзина очищена!*",
        cid, call.message.id,
        parse_mode="Markdown",
        reply_markup=main_menu()
    )


# ═══════════════════════════════════════════════════════════════════════════════
# ОБРАБОТЧИКИ БАЛАНСА
# ═══════════════════════════════════════════════════════════════════════════════

def show_balance(cid):
    """Показать баланс"""
    user = _query_user_by_tg(cid)
    if not user:
        return

    text = f"💰 *Ваш баланс:* ${user.balance:.2f}\n\n"

    # История транзакций (последние 5)
    with ManagedSession() as db:
        transactions = db.query(Transaction).filter(
            Transaction.user_id == user.id,
            Transaction.status == "completed"
        ).order_by(Transaction.created_at.desc()).limit(5).all()

    if transactions:
        text += "📋 *Последние операции:*\n"
        for t in transactions:
            emoji = "💰" if t.type == "deposit" else "💳" if t.type == "payment" else "↩️"
            text += f"{emoji} {t.description}: ${t.amount:.2f}\n"
        text += "\n"

    if user.balance > 0:
        text += "✅ Вы можете оплачивать заказы мгновенно!\n"
    else:
        text += "⚠️ Пополните баланс для быстрой оплаты\n"

    bot.send_message(cid, text, parse_mode="Markdown", reply_markup=balance_kb())

def ask_deposit_amount(cid):
    """Запросить сумму пополнения"""
    fsm.set_state(cid, State.AWAITING_DEPOSIT_AMOUNT)
    bot.send_message(
        cid,
        f"💳 *Пополнение баланса*\n\n"
        f"Введите сумму в USD (минимум ${MIN_DEPOSIT}):\n\n"
        f"Например: `50`",
        parse_mode="Markdown"
    )

def process_deposit_amount(cid, text):
    """Обработать сумму пополнения"""
    try:
        amount = float(text.replace(",", "."))
        if amount < MIN_DEPOSIT:
            bot.send_message(cid, f"❌ Минимальная сумма: ${MIN_DEPOSIT}")
            return

        ctx = fsm.get(cid)
        ctx.deposit_amount = amount
        fsm.set_state(cid, State.MAIN)

        bot.send_message(
            cid,
            f"💳 *Пополнение на ${amount:.2f}*\n\n"
            f"Выберите способ оплаты:",
            parse_mode="Markdown",
            reply_markup=deposit_kb(amount)
        )
    except ValueError:
        bot.send_message(cid, "❌ Введите число, например: 50")

def show_deposit_details(cid, amount, method):
    """Показать реквизиты для пополнения"""
    text = f"💳 *Пополнение баланса: ${amount:.2f}*\n\n"

    if method == "usdt":
        # ИСПРАВЛЕНИЕ БАГ 3: Проверяем наличие реквизитов перед показом
        trc20  = PAYMENT_DETAILS.get("usdt_trc20", "").strip()
        ton    = PAYMENT_DETAILS.get("usdt_ton",   "").strip()
        bep20  = PAYMENT_DETAILS.get("usdt_bep20", "").strip()

        if not any([trc20, ton, bep20]):
            admin = ADMIN_USERNAME or str(ADMIN_ID)
            bot.send_message(
                cid,
                f"⚠️ Реквизиты временно недоступны.\n\nОбратитесь к @{admin} для пополнения.",
            )
            return

        # ИСПРАВЛЕНИЕ: HTML вместо Markdown — адреса с _ ломают Markdown
        text = f"💳 <b>Пополнение баланса: ${amount:.2f}</b>\n\n"
        if trc20:
            text += f"🔷 <b>USDT TRC-20:</b>\n<code>{trc20}</code>\n\n"
        if ton:
            text += f"🟠 <b>USDT TON:</b>\n<code>{ton}</code>\n\n"
        if bep20:
            text += f"💳 <b>USDT BEP-20:</b>\n<code>{bep20}</code>\n\n"
        text += f"После оплаты отправьте скриншот @{ADMIN_USERNAME or ADMIN_ID}"

    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✅ Я оплатил", callback_data=f"deposit_done_{amount}"))
    kb.add(types.InlineKeyboardButton("❌ Отмена", callback_data="cancel_deposit"))

    bot.send_message(cid, text, parse_mode="HTML", reply_markup=kb)

def create_deposit_invoice(cid, amount):
    """Создать счет на пополнение через CryptoBot"""
    if not CRYPTO_BOT_TOKEN:
        bot.send_message(cid, "❌ CryptoBot недоступен. Используйте ручную оплату.")
        return

    try:
        resp = requests.post(
            f"{CRYPTOBOT_API}/createInvoice",
            headers={"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN},
            json={
                "asset": "USDT",
                "amount": str(amount),
                "description": f"Пополнение баланса TG STONE",
                "payload": f"deposit_{cid}_{amount}",
                "expires_in": 3600
            },
            timeout=15
        )
        data = resp.json()

        if data.get("ok"):
            result = data["result"]
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("💸 Оплатить", url=result["bot_invoice_url"]))
            kb.add(types.InlineKeyboardButton("🔄 Проверить", callback_data=f"deposit_check_{result['invoice_id']}_{amount}"))

            bot.send_message(
                cid,
                f"💸 *Счет на ${amount:.2f}*\n\n"
                f"Нажмите кнопку для оплаты через CryptoBot",
                parse_mode="Markdown",
                reply_markup=kb
            )
        else:
            bot.send_message(cid, "❌ Ошибка создания счета.")
    except Exception as e:
        logger.error(f"Deposit invoice error: {e}")
        bot.send_message(cid, "❌ Ошибка. Попробуйте позже.")

# ═══════════════════════════════════════════════════════════════════════════════
# ОСТАЛЬНЫЕ ОБРАБОТЧИКИ
# ═══════════════════════════════════════════════════════════════════════════════

def start_order(cid, service_key):
    if service_key not in SERVICES:
        return
    svc = SERVICES[service_key]
    ctx = fsm.get(cid)
    ctx.service_key = service_key

    if svc.get("price_min"):
        price_str = f"от ${svc['price_min']} до ${svc['price']}"
    elif svc.get("price"):
        price_str = f"${svc['price']}"
    else:
        price_str = "по запросу"

    user = _query_user_by_tg(cid)
    balance_text = f"\n💰 Ваш баланс: ${user.balance:.2f}" if user and user.balance > 0 else ""

    if service_key == "botdev":
        bot.send_message(
            cid,
            "🤖 *Разработка Telegram-ботов*\n\n"
            "Разрабатываем ботов любой сложности под ваши задачи.\n\n"
            "💰 Стоимость от $100 — зависит от сложности и функционала\n\n"
            "Напишите менеджеру — обсудим и рассчитаем стоимость:",
            parse_mode="Markdown",
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("💬 Написать менеджеру", url=f"https://t.me/{ADMIN_USERNAME.lstrip(chr(64)) if ADMIN_USERNAME else ADMIN_ID}"),
                types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"),
            ),
        )
        return

    if svc.get("coming_soon"):
        bot.send_message(
            cid,
            "📊 *SMM Панель*\n\n⏳ Раздел в разработке — скоро появится!",
            parse_mode="Markdown",
            reply_markup=types.InlineKeyboardMarkup().add(
                types.InlineKeyboardButton("🌐 Поддержка", url=SITE_URL),
                types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"),
            ),
        )
        return

    if svc.get("ask_bot"):
        ctx.state = State.AWAITING_LINK
        bot.send_message(
            cid,
            f"📝 *{svc['name']}*\n"
            f"💰 Цена: {price_str}{balance_text}\n\n"
            f"У вас уже есть Telegram-бот или хотите бота под ключ?",
            parse_mode="Markdown",
            reply_markup=top_bot_choice_kb(),
        )
        return

    if svc.get("ask_chat"):
        ctx.state = State.AWAITING_LINK
        text = (
            f"👥 *Привлечение аудитории в чат*\n\n"
            f"Наполняем чат живыми людьми из Telegram по вашей тематике.\n\n"
            f"💰 От $50 до $70 за 1 000 человек{balance_text}\n\n"
            f"Есть свой чат или нужно сначала купить?"
        )
        send_with_image(cid, "inviting", text, reply_markup=inviting_chat_choice_kb())
        return

    if svc.get("no_link"):
        ctx.temp_link = "—"
        if svc.get("qty"):
            ctx.state = State.AWAITING_QTY
            bot.send_message(
                cid,
                f"📝 *{svc['name']}*\n"
                f"💰 Цена: {price_str} за шт.{balance_text}\n\n"
                f"✅ После оплаты мы пришлём вам ссылки на вступление.\n\n"
                f"Сколько штук хотите купить?\n_(например: `1`, `5`, `10`)_",
                parse_mode="Markdown",
            )
        else:
            ctx.state = State.AWAITING_COMMENT
            bot.send_message(
                cid,
                f"📝 *{svc['name']}*\n"
                f"💰 Цена: {price_str}{balance_text}\n\n"
                f"Добавьте комментарий к заказу (или напишите «-»):",
                parse_mode="Markdown",
            )
        return

    ctx.state = State.AWAITING_LINK
    bot.send_message(
        cid,
        f"📝 *{svc['name']}*\n"
        f"💰 Цена: {price_str}{balance_text}\n\n"
        f"Введите ссылку:",
        parse_mode="Markdown",
    )


def process_stars_username(cid, text):
    """Обработка username получателя звёзд."""
    # Нормализуем — убираем @ если есть
    username = text.strip().lstrip("@")
    if len(username) < 3 or " " in username:
        bot.send_message(cid, "⚠️ Введите корректный @username (минимум 3 символа, без пробелов)")
        return

    ctx = fsm.get(cid)
    pkg = ctx.stars_package
    if not pkg:
        bot.send_message(cid, "❌ Ошибка. Начните заново.")
        fsm.clear(cid)
        return

    ctx.stars_username = username
    user = _query_user_by_tg(cid)

    # Создаём заказ
    import uuid
    order_id = uuid.uuid4().hex[:8].upper()
    with ManagedSession() as db:
        order = Order(
            id=order_id,
            user_id=user.id,
            service_key="stars",
            service_name=f"⭐ Telegram Звёзды — {pkg['stars']} шт.",
            price_usd=pkg["price"],
            link=f"@{username}",
            quantity=str(pkg["stars"]),
            comment="—",
            status="new"
        )
        db.add(order)
        db.commit()
        db.refresh(order)

    fsm.clear(cid)

    # Показываем подтверждение с выбором оплаты
    balance_btn = ""
    if user and user.balance >= pkg["price"]:
        balance_hint = f"\n💰 На балансе: ${user.balance:.2f} — хватает!"
    elif user and user.balance > 0:
        balance_hint = f"\n💰 На балансе: ${user.balance:.2f}"
    else:
        balance_hint = ""

    bot.send_message(
        cid,
        f"📋 *Подтверждение заказа:*\n\n"
        f"⭐ {pkg['stars']} звёзд\n"
        f"📨 Получатель: `@{username}`\n"
        f"💰 К оплате: *${pkg['price']:.2f}*{balance_hint}\n\n"
        f"Выберите способ оплаты:",
        parse_mode="Markdown",
        reply_markup=stars_confirm_kb(pkg["idx"], order_id)
    )

def process_top_bot_link(cid, text):
    """Обработка ссылки на бота для вывода в топ."""
    if len(text) < 5 or not ("t.me" in text or "telegram" in text or "http" in text):
        bot.send_message(cid, "⚠️ Введите корректную ссылку на бота (например: `https://t.me/mybotname`)", parse_mode="Markdown")
        return
    ctx = fsm.get(cid)
    ctx.temp_link = text
    ctx.temp_qty = "1"
    ctx.state = State.AWAITING_COMMENT
    bot.send_message(
        cid,
        f"✅ Ссылка принята: `{text}`\n\nДобавьте комментарий к заказу (или напишите «-»):",
        parse_mode="Markdown"
    )

def process_link(cid, text):
    # ИСПРАВЛЕНИЕ: Проверка валидности ссылки
    if len(text) < 5 or not ("t.me" in text or "telegram" in text or "http" in text):
        bot.send_message(cid, "⚠️ Введите корректную ссылку (должна содержать t.me или http)")
        return

    ctx = fsm.get(cid)
    ctx.temp_link = text
    svc = SERVICES[ctx.service_key]

    if svc.get("qty"):
        ctx.state = State.AWAITING_QTY
        unit_price = SERVICES[ctx.service_key].get("price", 0)
        svc_name = SERVICES[ctx.service_key]["name"]
        bot.send_message(
            cid,
            f"✅ Ссылка принята!\n\n"
            f"📦 *{svc_name}* — ${unit_price} за шт.\n\n"
            f"Сколько штук купить?\n_(например: `1`, `5`, `10`)_",
            parse_mode="Markdown"
        )
    else:
        ctx.temp_qty = "1"
        ctx.state = State.AWAITING_COMMENT
        bot.send_message(cid, "✅ Добавьте комментарий (или "-"):")

def process_inviting_qty(cid, text):
    """Обработка количества людей для инвайтинга."""
    try:
        qty = int(text.replace(" ", "").replace(",", ""))
        if qty < 100:
            bot.send_message(cid, "⚠️ Минимальное количество — 100 человек")
            return
        ctx = fsm.get(cid)
        ctx.temp_qty = str(qty)
        ctx.state = State.AWAITING_INVITING_BASE

        kb = types.InlineKeyboardMarkup(row_width=1)
        kb.add(
            types.InlineKeyboardButton("✅ Есть своя база", callback_data="inviting_has_base"),
            types.InlineKeyboardButton("🔍 Нужен парсинг", callback_data="inviting_need_parse"),
            types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"),
        )
        bot.send_message(
            cid,
            f"👥 *{qty:,} человек* — принято!\n\n"
            f"Есть ли у вас готовая база для инвайтинга\n"
            f"или нужно спарсить аудиторию?",
            parse_mode="Markdown",
            reply_markup=kb
        )
    except ValueError:
        bot.send_message(cid, "⚠️ Введите число, например: 1000")

def _qty_confirm_kb(order_total, user_balance):
    """Клавиатура после ввода количества: оплата или баланс."""
    kb = types.InlineKeyboardMarkup(row_width=1)
    if user_balance >= order_total:
        kb.add(types.InlineKeyboardButton(f"💰 Оплатить с баланса (${user_balance:.2f})", callback_data="buy_now"))
    elif user_balance > 0:
        kb.add(types.InlineKeyboardButton(f"💰 С баланса (${user_balance:.2f})", callback_data="buy_now"))
    kb.add(types.InlineKeyboardButton("💳 Пополнить баланс", callback_data="deposit_balance"))
    kb.add(types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"))
    return kb

def process_qty(cid, text):
    try:
        qty = int(text)
        if qty < 1:
            bot.send_message(cid, "⚠️ Количество должно быть больше 0")
            return
        ctx = fsm.get(cid)
        ctx.temp_qty = text
        ctx.temp_comment = "—"
        ctx.state = State.CONFIRMING

        svc = SERVICES.get(ctx.service_key, {})
        unit_price = svc.get("price", 0)
        price = round(unit_price * qty, 2) if unit_price else 0

        if ctx.promo_code:
            from sqlalchemy import select as sa_select
            promo = PromoCRUD.get(ctx.promo_code)
            if promo and price:
                price = round(price * (1 - promo.discount_percent / 100), 2)

        user = _query_user_by_tg(cid)
        balance = user.balance if user else 0.0
        unit_str = f"${unit_price} × {qty} шт. = " if (unit_price and qty > 1) else ""

        text_msg = (
            f"📋 *Подтвердите заказ:*\n\n"
            f"📦 {svc.get('name', '')}\n"
            f"🔢 Количество: *{qty} шт.*\n"
            f"💰 Итого: *{unit_str}${price:.2f}*"
        )
        if ctx.promo_code:
            text_msg += f"\n🎁 Промокод: `{ctx.promo_code}`"
        if balance > 0:
            suffix = " ✅ (достаточно)" if balance >= price else ""
            text_msg += f"\n💰 Ваш баланс: ${balance:.2f}{suffix}"

        bot.send_message(cid, text_msg, parse_mode="Markdown", reply_markup=_qty_confirm_kb(price, balance))
    except ValueError:
        bot.send_message(cid, "⚠️ Введите число, например: 3")

def process_comment(cid, text):
    ctx = fsm.get(cid)
    ctx.temp_comment = text
    ctx.state = State.CONFIRMING

    svc = SERVICES[ctx.service_key]
    unit_price = svc.get("price")
    try:
        qty = int(ctx.temp_qty) if ctx.temp_qty else 1
    except (ValueError, TypeError):
        qty = 1
    price = round(unit_price * qty, 2) if unit_price else None

    if ctx.promo_code:
        promo = PromoCRUD.get(ctx.promo_code)
        if promo and price:
            price = round(price * (1 - promo.discount_percent / 100), 2)

    price_str = f"${price:.2f}" if price else "по запросу"
    unit_str = f"${unit_price} × {qty} шт. = " if (unit_price and qty > 1) else ""

    text_msg = (
        f"📋 *Подтвердите заказ:*\n\n"
        f"📦 {svc['name']}\n"
        f"🔢 Количество: *{qty} шт.*\n"
        f"💰 Итого: *{unit_str}{price_str}*\n"
        f"🔗 `{ctx.temp_link}`\n"
        f"💬 {ctx.temp_comment}"
    )

    if ctx.promo_code:
        text_msg += f"\n🎁 Промокод: `{ctx.promo_code}`"

    user = _query_user_by_tg(cid)
    if user and user.balance > 0:
        text_msg += f"\n💰 Баланс: ${user.balance:.2f}"
        if price and user.balance >= price:
            text_msg += " ✅ (достаточно)"

    bot.send_message(cid, text_msg, parse_mode="Markdown", reply_markup=confirm_kb())

def finalize_order(call, cid, from_cart=False):
    """Финализация заказа (сразу или из корзины)"""
    ctx = fsm.get(cid)
    if not ctx.service_key or not ctx.temp_link:
        bot.answer_callback_query(call.id, "Ошибка, начните заново")
        return

    promo = PromoCRUD.get(ctx.promo_code) if ctx.promo_code else None
    user = _query_user_by_tg(cid)

    order = OrderCRUD.create(
        user.id, ctx.service_key, ctx.temp_link, 
        ctx.temp_qty or "1", ctx.temp_comment or "—", promo
    )

    bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)

    # Проверяем баланс для мгновенной оплаты
    if order.price_usd and user.balance >= order.price_usd:
        # Предлагаем оплатить с баланса
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(
            types.InlineKeyboardButton(f"💰 С баланса (${user.balance:.2f})", callback_data=f"pay_balance_{order.id}"),
            types.InlineKeyboardButton("💳 Другой способ", callback_data=f"pay_other_{order.id}")
        )
        bot.send_message(
            cid,
            f"🧾 *Счёт #{order.id}*\n\n"
            f"📦 {order.service_name}\n"
            f"💰 К оплате: *${order.price_usd}*\n\n"
            f"💰 Доступно на балансе: ${user.balance:.2f}\n"
            f"Выберите способ оплаты:",
            parse_mode="Markdown",
            reply_markup=kb
        )
    else:
        # Обычная оплата
        send_invoice(cid, order, user.balance)

    # Уведомляем админа
    if ADMIN_ID:
        bot.send_message(
            ADMIN_ID,
            f"🆕 *НОВАЯ ЗАЯВКА #{order.id}*\n\n"
            f"👤 @{user.username or 'нет'}\n"
            f"📦 {order.service_name}\n"
            f"💰 ${order.price_usd or '?'}\n"
            f"🔗 `{order.link}`",
            parse_mode="Markdown",
            reply_markup=admin_kb(order.id)
        )

    fsm.clear(cid)


def send_invoice(cid, order, user_balance=0):
    """Отправить счет"""
    if not order.price_usd:
        bot.send_message(
            cid,
            f"✅ Заявка *#{order.id}* принята! Менеджер свяжется с вами.",
            parse_mode="Markdown",
            reply_markup=main_menu()
        )
        return

    bot.send_message(
        cid,
        f"🧾 *Счёт #{order.id}*\n\n"
        f"📦 {order.service_name}\n"
        f"💰 К оплате: *${order.price_usd}*",
        parse_mode="Markdown",
        reply_markup=payment_menu(order.id, order.price_usd, bool(CRYPTO_BOT_TOKEN), user_balance)
    )

def pay_with_balance(call, cid, order_id):
    """Оплата с баланса"""
    bot.answer_callback_query(call.id)  # ИСПРАВЛЕНИЕ: всегда отвечаем сразу
    order = OrderCRUD.get(order_id)
    user = _query_user_by_tg(cid)

    if not order or order.user_id != user.id:
        bot.send_message(cid, "❌ Ошибка заказа!")
        return

    # ИСПРАВЛЕНИЕ: Проверка что заказ не оплачен
    if order.status != "new":
        bot.answer_callback_query(call.id, "Заказ уже оплачен или отменен!")
        return

    if user.balance < order.price_usd:
        bot.answer_callback_query(call.id, "Недостаточно средств!")
        return

    # Списываем с баланса
    if UserCRUD.update_balance(user.id, order.price_usd, "payment", f"Оплата заказа #{order.id}"):
        OrderCRUD.update_status(order_id, "paid", paid_at=datetime.utcnow())
        # Получаем актуальный баланс после списания
        updated_user = _query_user_by_tg(cid)
        remaining = updated_user.balance if updated_user else (user.balance - order.price_usd)

        confirm_text = (
            f"✅ *Оплачено с баланса!*\n\n"
            f"Заказ #{order_id} в работе 🚀\n"
            f"Остаток: ${remaining:.2f}"
        )
        # ИСПРАВЛЕНИЕ: edit_message_text падает если сообщение содержит медиа — используем send_message
        try:
            bot.edit_message_text(confirm_text, cid, call.message.id, parse_mode="Markdown")
        except Exception:
            try:
                bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
            except Exception:
                pass
            bot.send_message(cid, confirm_text, parse_mode="Markdown", reply_markup=main_menu())

        if ADMIN_ID:
            bot.send_message(
                ADMIN_ID,
                f"💰 *Авто-оплата с баланса* #{order_id}",
                parse_mode="Markdown",
                reply_markup=admin_kb(order_id)
            )
    else:
        bot.answer_callback_query(call.id, "Ошибка оплаты!")

def show_payment_details(cid, order_id):
    order = OrderCRUD.get(order_id)
    if not order:
        return

    admin = ADMIN_USERNAME.lstrip("@") if ADMIN_USERNAME else str(ADMIN_ID)

    # ИСПРАВЛЕНИЕ БАГ 3: Проверяем наличие реквизитов
    trc20  = PAYMENT_DETAILS.get("usdt_trc20", "").strip()
    ton    = PAYMENT_DETAILS.get("usdt_ton",   "").strip()
    bep20  = PAYMENT_DETAILS.get("usdt_bep20", "").strip()

    if not any([trc20, ton, bep20]):
        bot.send_message(
            cid,
            f"⚠️ *Реквизиты для оплаты временно недоступны.*\n\nОбратитесь к @{admin} для уточнения.",
            parse_mode="Markdown"
        )
        return

    text = (
        f"💳 <b>Оплата заказа #{order_id}</b>\n\n"
        f"💰 Сумма к оплате: <b>${order.price_usd} USDT</b>\n\n"
        f"Переведите точную сумму на один из адресов:\n\n"
    )
    if trc20:
        text += f"🔷 <b>USDT TRC-20:</b>\n<code>{trc20}</code>\n\n"
    if ton:
        text += f"🟠 <b>USDT TON:</b>\n<code>{ton}</code>\n\n"
    if bep20:
        text += f"💳 <b>USDT BEP-20:</b>\n<code>{bep20}</code>\n\n"
    text += f"После перевода нажмите ✅ и отправьте скриншот @{admin}"

    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("✅ Я оплатил", callback_data=f"pay_done_{order_id}"))
    kb.add(types.InlineKeyboardButton("❌ Отменить заказ", callback_data=f"pay_cancel_{order_id}"))

    bot.send_message(cid, text, parse_mode="HTML", reply_markup=kb)

def create_crypto_payment(call, cid, order_id):
    bot.answer_callback_query(call.id, "Создаём счёт...")
    order = OrderCRUD.get(order_id)
    if not order:
        return

    # ИСПРАВЛЕНИЕ: Проверка что заказ не оплачен
    if order.status != "new":
        bot.answer_callback_query(call.id, "Заказ уже оплачен!")
        return

    bot.answer_callback_query(call.id, "Создаём счёт...")
    url, inv_id = create_crypto_invoice(order_id, order.price_usd)

    if url:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("💸 Оплатить", url=url))
        kb.add(types.InlineKeyboardButton("🔄 Проверить", callback_data=f"pay_check_{order_id}_{inv_id}"))

        bot.send_message(
            cid,
            f"💸 *Оплата через CryptoBot*\n\n"
            f"Сумма: *${order.price_usd} USDT*",
            parse_mode="Markdown",
            reply_markup=kb
        )
    else:
        bot.send_message(cid, "⚠️ Ошибка создания счёта. Используйте ручную оплату.")

def check_payment(call, cid, order_id, invoice_id):
    if not invoice_id:
        bot.answer_callback_query(call.id, "Ошибка проверки")
        return

    # ИСПРАВЛЕНИЕ БАГ 4: Проверяем статус заказа перед обработкой (защита от двойного зачисления)
    order = OrderCRUD.get(order_id)
    if not order or order.status != "new":
        bot.answer_callback_query(call.id, "Заказ уже обработан!")
        return

    bot.answer_callback_query(call.id, "Проверяем...")
    status = check_crypto_payment(invoice_id)

    if status == "paid":
        # Повторная проверка статуса после получения ответа от CryptoBot (защита от race condition)
        order = OrderCRUD.get(order_id)
        if not order or order.status != "new":
            return
        OrderCRUD.update_status(order_id, "paid", paid_at=datetime.utcnow())
        bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
        bot.send_message(
            cid,
            f"✅ *Оплачено!* Заявка #{order_id} в работе 🚀",
            parse_mode="Markdown"
        )
        if ADMIN_ID:
            bot.send_message(
                ADMIN_ID,
                f"💸 *Авто-оплата* #{order_id}",
                parse_mode="Markdown",
                reply_markup=admin_kb(order_id)
            )
    elif status == "expired":
        bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
        bot.send_message(cid, "⏰ Счёт истёк.")
    else:
        bot.answer_callback_query(call.id, "⏳ Оплата не найдена", show_alert=True)

def mark_paid(call, cid, order_id):
    """Пометить как ожидающее проверки (ручная оплата)"""
    bot.answer_callback_query(call.id)
    order = OrderCRUD.get(order_id)
    user = _query_user_by_tg(cid)

    if not order or order.user_id != user.id:
        return

    # ИСПРАВЛЕНИЕ БАГ 2: Проверяем только статус "new", pending_payment тоже блокируем повторный клик
    if order.status not in ("new",):
        bot.answer_callback_query(call.id, "Заказ уже обработан!")
        return

    # ИСПРАВЛЕНИЕ БАГ 2: Статус "pending_payment" вместо "paid" — ждём подтверждения от админа
    OrderCRUD.update_status(order_id, "pending_payment")
    bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
    bot.send_message(
        cid,
        f"✅ Уведомление отправлено! Проверка займёт 10-15 минут.\n"
        f"⏳ Заказ #{order_id} ожидает подтверждения.",
        parse_mode="Markdown"
    )

    if ADMIN_ID:
        # Админ видит кнопки Принять/Отклонить
        bot.send_message(
            ADMIN_ID,
            f"💳 *Ручная оплата #{order_id}* ожидает проверки\n"
            f"👤 Пользователь: {user.username or user.telegram_id}\n"
            f"💰 Сумма: ${order.price_usd}",
            parse_mode="Markdown",
            reply_markup=admin_kb(order_id)
        )

def cancel_order(call, cid, order_id):
    bot.answer_callback_query(call.id)
    user = _query_user_by_tg(cid)
    order = OrderCRUD.get(order_id)

    if not order or order.user_id != user.id:
        return

    # ИСПРАВЛЕНИЕ: Проверка что заказ не оплачен перед отменой
    if order.status == "paid":
        bot.answer_callback_query(call.id, "Нельзя отменить оплаченный заказ! Обратитесь к админу.", show_alert=True)
        return

    if order.payment_method == "cryptobot" and order.crypto_invoice_id:
        refund_cryptobot(order.crypto_invoice_id)

    OrderCRUD.update_status(order_id, "cancelled")
    bot.edit_message_text(
        "❌ Заявка отменена.\n\nГлавное меню:",
        cid, call.message.id,
        reply_markup=main_menu()
    )

def apply_promo(cid, code):
    promo = PromoCRUD.get(code)
    if not promo:
        bot.send_message(cid, f"❌ Промокод *{code}* не найден.", parse_mode="Markdown")
        fsm.clear(cid)
        return

    ctx = fsm.get(cid)
    ctx.promo_code = promo.code
    fsm.set_state(cid, State.MAIN)

    bot.send_message(
        cid,
        f"🎁 Промокод *{promo.code}* применён! Скидка: *-{promo.discount_percent}%*",
        parse_mode="Markdown",
        reply_markup=main_menu()
    )

def show_my_orders(cid):
    user = _query_user_by_tg(cid)
    if not user:
        bot.send_message(cid, "📭 Пользователь не найден.", reply_markup=main_menu())
        return
    orders = OrderCRUD.by_user(user.id, 5)

    if not orders:
        bot.send_message(cid, "📭 У вас пока нет заявок.", reply_markup=main_menu())
        return

    icons = {"new": "🆕", "paid": "💳", "accepted": "✅", "rejected": "❌", "done": "🏁", "cancelled": "🚫"}
    text = "📋 *Ваши заявки:*\n\n"

    for o in orders:
        text += f"{icons.get(o.status, '🆕')} *#{o.id}* {o.service_name} | {o.created_at.strftime('%d.%m.%Y')}\n"

    bot.send_message(cid, text, parse_mode="Markdown", reply_markup=repeat_kb(orders[0].service_key))

def show_referral(cid):
    user = _query_user_by_tg(cid)
    if not user:
        return
    with ManagedSession() as db:
        referrals_count = db.query(User).filter(User.referrer_id == user.id).count()
        earned = db.query(func.sum(ReferralTransaction.amount)).filter(ReferralTransaction.referrer_id == user.id).scalar() or 0

    ref_link = f"https://t.me/tgstonebot?start=ref_{user.referral_code}"

    text = (
        f"👥 *Реферальная программа TG STONE*\n\n"
        f"💸 Вы получаете *{int(REFERRAL_PERCENT)}%* с каждого заказа приглашённого друга — навсегда!\n\n"
        f"🔗 Ваша реферальная ссылка:\n`{ref_link}`\n\n"
        f"📊 *Статистика:*\n"
        f"👥 Приглашено: *{referrals_count}* чел\n"
        f"💵 Заработано всего: *${earned:.2f}*\n"
        f"💰 Текущий баланс: *${user.balance:.2f}*\n\n"
        f"_Поделитесь ссылкой — получайте {int(REFERRAL_PERCENT)}% автоматически!_"
    )

    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("📤 Поделиться", url=f"https://t.me/share/url?url={ref_link}"))
    kb.add(types.InlineKeyboardButton("🏠 Меню", callback_data="back_main"))

    bot.send_message(cid, text, parse_mode="Markdown", reply_markup=kb)

def process_admin_action(call, order_id, action):
    # ИСПРАВЛЕНИЕ БАГ 2: Принимаем заказы со статусом "paid" или "pending_payment"
    order = OrderCRUD.get(order_id)
    if not order or order.status not in ("paid", "pending_payment", "new"):
        bot.answer_callback_query(call.id, "Заказ уже обработан или не найден!")
        return
    order = OrderCRUD.update_status(order_id, action)
    if not order:
        return

    # ИСПРАВЛЕНИЕ: edit может упасть если сообщение уже изменено — не блокируем отправку юзеру
    try:
        bot.edit_message_reply_markup(call.message.chat.id, call.message.id, reply_markup=None)
    except Exception:
        pass
    bot.send_message(call.message.chat.id, f"Заявка #{order_id} {'принята' if action == 'accepted' else 'отклонена'}.")

    user = _query_user_by_id(order.user_id)
    if user:
        if action == "accepted":
            bot.send_message(
                user.telegram_id,
                f"✅ *Заявка #{order_id} принята!* 🚀",
                parse_mode="Markdown",
                reply_markup=repeat_kb(order.service_key)
            )
        else:
            # Возвращаем деньги на баланс если отклонено
            if order.price_usd:
                UserCRUD.update_balance(user.id, order.price_usd, "refund", f"Возврат за отклоненный заказ #{order_id}")
                bot.send_message(
                    user.telegram_id,
                    f"❌ *Заявка #{order_id} отклонена.*\n💰 ${order.price_usd} возвращены на баланс.",
                    parse_mode="Markdown"
                )
            else:
                bot.send_message(
                    user.telegram_id,
                    f"❌ *Заявка #{order_id} отклонена.*",
                    parse_mode="Markdown"
                )

def process_refund(call, order_id):
    order = OrderCRUD.get(order_id)
    if not order:
        return

    user = _query_user_by_id(order.user_id)
    success = False

    if order.payment_method == "cryptobot" and order.crypto_invoice_id:
        success = refund_cryptobot(order.crypto_invoice_id)

    if success:
        OrderCRUD.update_status(order_id, "refunded")
        # Возвращаем на баланс
        if user and order.price_usd:
            UserCRUD.update_balance(user.id, order.price_usd, "refund", f"Возврат заказа #{order_id}")

        bot.answer_callback_query(call.id, "Возврат выполнен!")
        if user:
            bot.send_message(
                user.telegram_id,
                f"↩️ *Возврат #{order_id}* выполнен. Средства на балансе.",
                parse_mode="Markdown"
            )
    else:
        bot.answer_callback_query(call.id, "Не удалось выполнить возврат автоматически.", show_alert=True)

def send_admin_msg(cid, text):
    ctx = fsm.get(cid)
    order = OrderCRUD.get(ctx.target_order_id)

    if order:
        user = _query_user_by_id(order.user_id)
        if user:
            bot.send_message(
                user.telegram_id,
                f"💬 *Сообщение от TG STONE:*\n\n{text}",
                parse_mode="Markdown"
            )
            bot.send_message(cid, f"✅ Отправлено клиенту #{ctx.target_order_id}")

    fsm.clear(cid)

def do_broadcast(call, cid):
    ctx = fsm.get(cid)
    text = ctx.temp_comment

    bot.edit_message_reply_markup(cid, call.message.id, reply_markup=None)
    bot.send_message(cid, "📤 Рассылка начата...")

    def broadcast():
        with ManagedSession() as db:
            users = db.query(User).all()
            telegram_ids = [u.telegram_id for u in users]

        sent = failed = 0
        for tg_id in telegram_ids:
            try:
                bot.send_message(
                    tg_id,
                    f"📣 *Сообщение от TG STONE:*\n\n{text}",
                    parse_mode="Markdown"
                )
                sent += 1
            except Exception as e:
                logger.warning(f"Broadcast failed for {tg_id}: {e}")
                failed += 1
            time.sleep(0.05)

        bot.send_message(cid, f"✅ Рассылка завершена!\n📤 Отправлено: {sent}\n❌ Не доставлено: {failed}")

    threading.Thread(target=broadcast, daemon=True).start()
    fsm.clear(cid)

# ═══════════════════════════════════════════════════════════════════════════════
# БЭКАПЫ
# ═══════════════════════════════════════════════════════════════════════════════

MAX_BACKUPS = int(os.environ.get("MAX_BACKUPS", "3"))
BACKUP_DIR = os.environ.get("BACKUP_DIR", "/app/backups")
os.makedirs(BACKUP_DIR, exist_ok=True)

def create_backup():
    """Создаёт SQL-дамп базы данных через SQLAlchemy (без внешних утилит)."""
    from sqlalchemy import text as sa_text, inspect

    db_url = DATABASE_URL
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # SQLite — просто копируем файл
    if "sqlite" in db_url:
        db_path = db_url.replace("sqlite:///", "")
        if not os.path.exists(db_path):
            return None, f"SQLite файл не найден: {db_path}"
        try:
            import shutil
            filename = f"backup_{timestamp}.db"
            dst = os.path.join(BACKUP_DIR, filename)
            shutil.copy2(db_path, dst)
            with open(db_path, "rb") as f:
                data = f.read()
            return data, filename
        except Exception as e:
            return None, f"Ошибка SQLite бэкапа: {e}"

    # PostgreSQL — генерируем SQL через psycopg2 напрямую
    try:
        import decimal, uuid
        import psycopg2
        import psycopg2.extras

        def pg_connect():
            """Подключение с явным UTF-8."""
            try:
                # Пробуем с явным client_encoding
                conn = psycopg2.connect(DATABASE_URL)
                conn.set_client_encoding("UTF8")
                return conn
            except Exception:
                return psycopg2.connect(DATABASE_URL)

        def safe_str(v):
            """Безопасно преобразует значение в строку с учётом кодировки."""
            if isinstance(v, bytes):
                for enc in ('utf-8', 'utf-16', 'latin-1'):
                    try:
                        return v.decode(enc)
                    except Exception:
                        continue
                return v.decode('utf-8', errors='replace')
            if isinstance(v, str):
                # Railway SQL_ASCII ломает 4-байтные unicode (нестандартные шрифты, эмодзи)
                # Пробуем восстановить через latin-1 → utf-8
                try:
                    fixed = v.encode('latin-1').decode('utf-8')
                    return fixed
                except Exception:
                    pass
                # Если не получилось — убираем только битые символы, остальное сохраняем
                cleaned = v.encode('utf-8', errors='replace').decode('utf-8', errors='replace')
                return cleaned
            return str(v)

        def escape_val(v):
            if v is None:
                return "NULL"
            if isinstance(v, bool):
                return "TRUE" if v else "FALSE"
            if isinstance(v, (int, float, decimal.Decimal)):
                return str(v)
            if isinstance(v, datetime):
                return f"'{v.isoformat()}'"
            if isinstance(v, uuid.UUID):
                return f"'{str(v)}'"
            if isinstance(v, (bytes, bytearray, memoryview)):
                b = bytes(v)
                return f"E'\\\\x{b.hex()}'"
            s = safe_str(v)
            s = s.replace("\\", "\\\\").replace("'", "''")
            return f"'{s}'"

        conn_pg = pg_connect()
        cur = conn_pg.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        lines = [
            f"-- TG STONE backup {datetime.now().isoformat()}",
            "-- NOTE: Railway PostgreSQL (SQL_ASCII) может искажать эмодзи и нестандартные шрифты в именах.",
            "-- Это не влияет на данные: балансы, заказы, ID хранятся корректно.",
            "SET client_encoding = 'UTF8';",
            "SET standard_conforming_strings = on;",
            "",
        ]

        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
        table_names = [r['tablename'] for r in cur.fetchall()]

        for table in table_names:
            cur.execute(f'SELECT * FROM "{table}"')
            rows = cur.fetchall()
            lines.append(f"-- Table: {table} ({len(rows)} rows)")
            if rows:
                col_names = list(rows[0].keys())
                cols_sql = ", ".join(f'"{c}"' for c in col_names)
                lines.append(f'DELETE FROM "{table}";')
                for row in rows:
                    vals_sql = ", ".join(escape_val(row[c]) for c in col_names)
                    lines.append(f'INSERT INTO "{table}" ({cols_sql}) VALUES ({vals_sql});')
            lines.append("")

        cur.close()
        conn_pg.close()

        sql_dump = "\n".join(lines)
        filename = f"backup_{timestamp}.sql"
        return sql_dump, filename

    except Exception as e:
        return None, f"Ошибка создания бэкапа: {str(e)}"

def cleanup_old_backups():
    """Удаляет старые бэкапы, оставляя MAX_BACKUPS последних."""
    try:
        backups = sorted(
            glob.glob(os.path.join(BACKUP_DIR, "backup_*")),
            key=os.path.getmtime, reverse=True
        )
        removed = 0
        for old in backups[MAX_BACKUPS:]:
            try:
                os.remove(old)
                logger.info(f"🗑️ Удалён старый бэкап: {os.path.basename(old)}")
                removed += 1
            except Exception as e:
                logger.warning(f"Не удалось удалить {old}: {e}")
        return removed
    except Exception as e:
        logger.warning(f"Ошибка очистки бэкапов: {e}")
        return 0

def get_backup_info():
    """Возвращает список бэкапов с мета-информацией."""
    try:
        backups = sorted(
            glob.glob(os.path.join(BACKUP_DIR, "backup_*")),
            key=os.path.getmtime, reverse=True
        )
        info = []
        total_size = 0
        for i, path in enumerate(backups, 1):
            size = os.path.getsize(path)
            total_size += size
            mtime = datetime.fromtimestamp(os.path.getmtime(path))
            age = datetime.now() - mtime
            if age.days > 0:
                age_str = f"{age.days} дн."
            elif age.seconds > 3600:
                age_str = f"{age.seconds // 3600} ч."
            else:
                age_str = f"{age.seconds // 60} мин."
            info.append({
                'number': i,
                'filename': os.path.basename(path),
                'size': f"{size / 1024 / 1024:.2f} MB",
                'age': age_str,
                'path': path
            })
        return info, total_size
    except Exception as e:
        logger.warning(f"get_backup_info error: {e}")
        return [], 0

def save_backup_file(data, filename, is_emergency=False):
    """Сохраняет бэкап на диск и чистит старые."""
    if is_emergency:
        filename = f"emergency_{filename}"
    filepath = os.path.join(BACKUP_DIR, filename)
    mode = "wb" if isinstance(data, bytes) else "w"
    enc = {} if isinstance(data, bytes) else {"encoding": "utf-8"}
    with open(filepath, mode, **enc) as f:
        f.write(data)
    if not is_emergency:
        cleanup_old_backups()
    return filepath

def restore_db(filepath):
    """Восстанавливает БД из файла бэкапа через SQLAlchemy (без psql)."""
    from sqlalchemy import text as sa_text

    if "sqlite" in DATABASE_URL:
        import shutil
        db_path = DATABASE_URL.replace("sqlite:///", "")
        shutil.copy2(filepath, db_path)
        return True, None

    # PostgreSQL — выполняем SQL построчно
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            sql_content = f.read()

        # Разбиваем на отдельные statements
        statements = [s.strip() for s in sql_content.split(";") if s.strip() and not s.strip().startswith("--")]

        with engine.begin() as conn:
            for stmt in statements:
                if stmt:
                    try:
                        conn.execute(sa_text(stmt))
                    except Exception as e:
                        logger.warning(f"Restore stmt skip: {e}")

        return True, None
    except Exception as e:
        return False, str(e)[:800]

def _auto_backup_loop():
    """Автоматический бэкап раз в 24 часа."""
    time.sleep(60)  # Пауза при старте
    while True:
        logger.info(f"🔄 Автобэкап {datetime.now()}")
        data, result = create_backup()
        if data is None:
            try:
                bot.send_message(ADMIN_ID, f"❌ *Автобэкап не удался*\n{result}", parse_mode='Markdown')
            except Exception:
                pass
        else:
            size_mb = len(data) / 1024 / 1024
            filepath = save_backup_file(data, result)
            info, _ = get_backup_info()
            try:
                with open(filepath, "rb") as f:
                    bot.send_document(ADMIN_ID, f,
                        caption=(f"📦 *Автобэкап*\n"
                                 f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
                                 f"📊 {size_mb:.2f} MB | 💾 {len(info)}/{MAX_BACKUPS}"),
                        parse_mode='Markdown')
            except Exception as e:
                logger.warning(f"Автобэкап не отправлен: {e}")
        time.sleep(86400)  # 24 часа

# ═══════════════════════════════════════════════════════════════════════════════
# ЗАПУСК
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Запуск автобэкапа
    threading.Thread(target=_auto_backup_loop, daemon=True, name="AutoBackup").start()
    logger.info(f"📦 Автобэкап запущен (каждые 24ч, хранить {MAX_BACKUPS} шт, папка: {BACKUP_DIR})")

    logger.info("🚀 TG STONE v4.0 запущен")
    logger.info(f"👤 Admin ID: {ADMIN_ID}")
    logger.info(f"💸 CryptoBot: {'✅' if CRYPTO_BOT_TOKEN else '❌'}")
    logger.info(f"💰 Мин. депозит: ${MIN_DEPOSIT}")
    logger.info(f"🌐 Webhook: {'✅' if WEBHOOK_URL else '❌ (polling)'}")
    logger.info(f"🖼️ Welcome image: {'✅' if WELCOME_IMAGE_URL else '❌ (текст)'}")
    logger.info(f"🌍 Site URL: {SITE_URL}")
    logger.info(f"💸 Реферальный %: {REFERRAL_PERCENT}%")

    # Регистрируем команды — они появятся в подсказке при вводе /
    try:
        bot.set_my_commands([
            types.BotCommand("start",        "👋 Запустить / перезапустить бота"),
            types.BotCommand("balance",      "💰 Мой баланс"),
            types.BotCommand("support",      "🌐 Поддержка"),
            types.BotCommand("cancel",       "❌ Отменить текущее действие"),
        ])
        logger.info("✅ Команды бота зарегистрированы")
    except Exception as e:
        logger.warning(f"set_my_commands: {e}")

    # Снимаем webhook в любом случае — это закрывает старые соединения (фикс 409)
    try:
        bot.remove_webhook()
        logger.info("✅ Webhook снят")
        time.sleep(1)  # Даём Telegram время закрыть старые соединения
    except Exception as e:
        logger.warning(f"remove_webhook: {e}")

    if WEBHOOK_URL:
        webhook_full = f"{WEBHOOK_URL}/webhook/{BOT_TOKEN}"
        bot.set_webhook(url=webhook_full)
        logger.info(f"✅ Webhook установлен: {webhook_full}")
        # При webhook polling не нужен — бот просто держится в памяти
        logger.info("⏳ Бот работает в режиме webhook, ждём обновлений...")
        while True:
            time.sleep(3600)
    else:
        # Polling с автоматическим retry при 409
        max_retries = 10
        retry_delay = 5  # секунд между попытками

        for attempt in range(1, max_retries + 1):
            try:
                logger.info(f"▶️ Запуск polling (попытка {attempt}/{max_retries})...")
                bot.infinity_polling(
                    skip_pending=True,
                    timeout=30,
                    long_polling_timeout=30,
                    restart_on_change=False,
                    logger_level=logging.WARNING,
                )
                break  # Нормальное завершение — выходим из цикла
            except Exception as e:
                err_str = str(e)
                if "409" in err_str or "Conflict" in err_str:
                    logger.warning(
                        f"⚠️ 409 Conflict — другой экземпляр ещё работает. "
                        f"Ждём {retry_delay}с и повторяем... ({attempt}/{max_retries})"
                    )
                    try:
                        bot.remove_webhook()
                    except Exception:
                        pass
                    time.sleep(retry_delay)
                    retry_delay = min(retry_delay * 2, 60)  # Экспоненциальный backoff до 60с
                elif "KeyboardInterrupt" in err_str or isinstance(e, KeyboardInterrupt):
                    logger.info("⛔ Бот остановлен вручную")
                    break
                else:
                    logger.error(f"❌ Критическая ошибка polling: {e}")
                    time.sleep(retry_delay)
        else:
            logger.error(f"❌ Не удалось запустить polling после {max_retries} попыток. Проверьте что нет других запущенных экземпляров бота.")
            sys.exit(1)