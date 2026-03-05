"""
TG STONE — Клавиатуры
"""

from telebot import types
from crud import SERVICES, STARS_PACKAGES
from config import ADMIN_USERNAME, ADMIN_ID, REFERRAL_PERCENT, SITE_URL


def _admin_url() -> str:
    handle = ADMIN_USERNAME.lstrip("@") if ADMIN_USERNAME else str(ADMIN_ID)
    return f"https://t.me/{handle}"


def bottom_menu() -> types.ReplyKeyboardMarkup:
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


def main_menu() -> types.InlineKeyboardMarkup:
    """Inline-меню услуг."""
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🚀 Вывод в топ",           callback_data="cat_top"),
        types.InlineKeyboardButton("💬 Чаты",                  callback_data="cat_chats"),
        types.InlineKeyboardButton("📢 Каналы",                callback_data="cat_channels"),
        types.InlineKeyboardButton("👥 Привлечение аудитории", callback_data="order_inviting"),
    )
    kb.add(
        types.InlineKeyboardButton("⭐ Telegram Звёзды",  callback_data="cat_stars"),
        types.InlineKeyboardButton("🤖 Разработка ботов", callback_data="order_botdev"),
    )
    kb.add(types.InlineKeyboardButton("📊 SMM Панель", callback_data="order_smm"))
    return kb


def category_menu(cat: str) -> types.InlineKeyboardMarkup:
    row_width = 1 if cat == "top" else 2
    kb = types.InlineKeyboardMarkup(row_width=row_width)
    items = [(k, v) for k, v in SERVICES.items() if v["cat"] == cat]
    for key, svc in items:
        if svc.get("price_min"):
            price_str = f"от ${svc['price_min']}"
        elif svc.get("price"):
            price_str = f"${svc['price']}"
        else:
            price_str = "по запросу"
        kb.add(types.InlineKeyboardButton(
            f"{svc['name']} — {price_str}", callback_data=f"order_{key}"
        ))
    kb.add(types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"))
    return kb


def stars_packages_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    for i, pkg in enumerate(STARS_PACKAGES):
        kb.add(types.InlineKeyboardButton(pkg["label"], callback_data=f"stars_pkg_{i}"))
    kb.add(types.InlineKeyboardButton("◀️ Назад", callback_data="back_main"))
    return kb


def stars_confirm_kb(order_id: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("💳 USDT (TRC20/TON/BEP20)", callback_data=f"stars_pay_manual_{order_id}"),
        types.InlineKeyboardButton("💸 CryptoBot",               callback_data=f"stars_pay_crypto_{order_id}"),
        types.InlineKeyboardButton("💰 С баланса",               callback_data=f"stars_pay_balance_{order_id}"),
        types.InlineKeyboardButton("❌ Отмена",                  callback_data="stars_cancel"),
    )
    return kb


def stars_admin_kb(order_id: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Отправил звёзды", callback_data=f"stars_done_{order_id}"),
        types.InlineKeyboardButton("❌ Отклонить",       callback_data=f"stars_reject_{order_id}"),
    )
    return kb


def cabinet_menu(user) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f"💰 Баланс: ${user.balance:.2f}", callback_data="view_balance"),
        types.InlineKeyboardButton("🛒 Корзина",                      callback_data="view_cart"),
    )
    kb.add(
        types.InlineKeyboardButton("📋 Мои заявки", callback_data="my_orders"),
        types.InlineKeyboardButton("👥 Рефералка",  callback_data="referral"),
    )
    kb.add(
        types.InlineKeyboardButton("🎁 Промокод", callback_data="enter_promo"),
        types.InlineKeyboardButton("💳 Пополнить", callback_data="deposit_balance"),
    )
    return kb


def confirm_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ В корзину",    callback_data="add_to_cart"),
        types.InlineKeyboardButton("💰 Купить сейчас", callback_data="buy_now"),
        types.InlineKeyboardButton("❌ Отмена",       callback_data="cancel_order"),
    )
    return kb


def cart_kb(has_items: bool = True) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    if has_items:
        kb.add(
            types.InlineKeyboardButton("💰 Оформить заказ", callback_data="checkout_cart"),
            types.InlineKeyboardButton("🗑️ Очистить",       callback_data="clear_cart"),
        )
    kb.add(
        types.InlineKeyboardButton("🛍️ Продолжить покупки", callback_data="back_main"),
        types.InlineKeyboardButton("🏠 Меню",               callback_data="back_main"),
    )
    return kb


def balance_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("💳 Пополнить баланс", callback_data="deposit_balance"))
    kb.add(types.InlineKeyboardButton("🏠 Меню",             callback_data="back_main"))
    return kb


def deposit_kb(amount: float) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("💳 USDT",    callback_data=f"deposit_usdt_{amount}"),
        types.InlineKeyboardButton("💸 CryptoBot", callback_data=f"deposit_crypto_{amount}"),
    )
    kb.add(types.InlineKeyboardButton("❌ Отмена", callback_data="cancel_deposit"))
    return kb


def payment_menu(order_id: str, price: float, has_crypto: bool,
                 user_balance: float = 0) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    if user_balance > 0:
        kb.add(types.InlineKeyboardButton(
            f"💰 С баланса (${user_balance:.2f})", callback_data=f"pay_balance_{order_id}"
        ))
    kb.add(types.InlineKeyboardButton("💳 USDT (TRC20/TON/BEP20)", callback_data=f"pay_manual_{order_id}"))
    if has_crypto and price:
        kb.add(types.InlineKeyboardButton("💸 CryptoBot", callback_data=f"pay_crypto_{order_id}"))
    kb.add(
        types.InlineKeyboardButton("✅ Я оплатил", callback_data=f"pay_done_{order_id}"),
        types.InlineKeyboardButton("❌ Отменить",  callback_data=f"pay_cancel_{order_id}"),
    )
    return kb


def admin_kb(order_id: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Принять",  callback_data=f"admin_accept_{order_id}"),
        types.InlineKeyboardButton("❌ Отклонить", callback_data=f"admin_reject_{order_id}"),
        types.InlineKeyboardButton("💬 Написать",  callback_data=f"admin_msg_{order_id}"),
        types.InlineKeyboardButton("↩️ Вернуть",  callback_data=f"admin_refund_{order_id}"),
    )
    return kb


def repeat_kb(service_key: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🔄 Повторить", callback_data=f"order_{service_key}"))
    kb.add(types.InlineKeyboardButton("🏠 Меню",      callback_data="back_main"))
    return kb


def top_bot_choice_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("🔗 У меня уже есть бот — дам ссылку", callback_data="top_has_bot"),
        types.InlineKeyboardButton("🤖 Хочу бота под ключ",               callback_data="top_turnkey"),
        types.InlineKeyboardButton("❌ Отмена",                           callback_data="cancel_order"),
    )
    return kb


def inviting_chat_choice_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("✅ Есть свой чат — дам ссылку", callback_data="inviting_has_chat"),
        types.InlineKeyboardButton("🛒 Сначала хочу купить чат",    callback_data="inviting_buy_chat"),
        types.InlineKeyboardButton("❌ Отмена",                     callback_data="cancel_order"),
    )
    return kb


def contacts_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("🌐 Перейти на сайт",             url=SITE_URL),
        types.InlineKeyboardButton("💬 Связаться с техподдержкой",   url=_admin_url()),
        types.InlineKeyboardButton("🤝 Наши партнёры",               callback_data="show_partners"),
    )
    return kb
