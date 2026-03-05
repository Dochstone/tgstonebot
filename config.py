"""
TG STONE — Конфигурация
Все настройки берутся из переменных окружения.
Токены без значений по умолчанию — бот не запустится без явной настройки.
"""

import os
import sys
import logging

logger = logging.getLogger(__name__)


def _require(name: str) -> str:
    """Читает переменную окружения. Завершает процесс если не задана."""
    value = os.environ.get(name)
    if not value:
        logger.critical(f"❌ Обязательная переменная окружения не задана: {name}")
        sys.exit(1)
    return value


def _optional(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


# ── Обязательные ───────────────────────────────────────────────────────────────
BOT_TOKEN       = _require("BOT_TOKEN")
ADMIN_ID        = int(_require("ADMIN_ID"))

# ── Опциональные ───────────────────────────────────────────────────────────────
CRYPTO_BOT_TOKEN  = _optional("CRYPTO_BOT_TOKEN")
ADMIN_USERNAME    = _optional("ADMIN_USERNAME", "tgstone_support")
WEBHOOK_URL       = _optional("WEBHOOK_URL")
DATABASE_URL      = _optional("DATABASE_URL", "sqlite:///tg_stone.db")

# ── Dashboard ──────────────────────────────────────────────────────────────────
DASHBOARD_PORT     = int(_optional("DASHBOARD_PORT", "8080"))
DASHBOARD_PASSWORD = _optional("DASHBOARD_PASSWORD")
SECRET_KEY         = _optional("SECRET_KEY", os.urandom(32).hex())

if not DASHBOARD_PASSWORD:
    logger.warning(
        "⚠️ DASHBOARD_PASSWORD не задан — дашборд доступен без пароля! "
        "Установите переменную окружения DASHBOARD_PASSWORD."
    )
    DASHBOARD_PASSWORD = ""  # Авторизация будет принимать любой пароль (небезопасно, но явно)

# ── Бизнес-параметры ───────────────────────────────────────────────────────────
REFERRAL_PERCENT  = float(_optional("REFERRAL_PERCENT", "10.0"))
MIN_DEPOSIT       = float(_optional("MIN_DEPOSIT", "10.0"))
MAX_BACKUPS       = int(_optional("MAX_BACKUPS", "3"))
BACKUP_DIR        = _optional("BACKUP_DIR", "/app/backups")

# ── URLs и медиа ───────────────────────────────────────────────────────────────
WELCOME_IMAGE_URL = _optional("WELCOME_IMAGE_URL")
SITE_URL          = _optional("SITE_URL", "https://dochstone.github.io/sitezar/")
GUIDES_URL        = _optional("GUIDES_URL", "https://dochstone.github.io/sitezar/guides.html")

# ── Реквизиты оплаты ──────────────────────────────────────────────────────────
PAYMENT_DETAILS = {
    "usdt_trc20": _optional("USDT_TRC20"),
    "usdt_ton":   _optional("USDT_TON"),
    "usdt_bep20": _optional("USDT_BEP20"),
}

# ── Картинки категорий ────────────────────────────────────────────────────────
SERVICE_IMAGES = {
    "top":      _optional("IMG_TOP"),
    "chats":    _optional("IMG_CHATS"),
    "channels": _optional("IMG_CHANNELS"),
    "inviting": _optional("IMG_INVITING"),
    "stars":    _optional("IMG_STARS"),
    "partners": _optional("IMG_PARTNERS"),
}

# ── CryptoBot ─────────────────────────────────────────────────────────────────
CRYPTOBOT_API = "https://pay.crypt.bot/api"
