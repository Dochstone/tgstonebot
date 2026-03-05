"""
TG STONE — CRUD операции
Вся работа с базой данных сосредоточена здесь.
"""

import uuid
import random
import string
import logging
from datetime import datetime
from typing import Optional, List

from sqlalchemy import func, update as sql_update

from database import ManagedSession
from models import User, Order, CartItem, Transaction, PromoCode, ReferralTransaction, Partner
from config import REFERRAL_PERCENT

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# SERVICES — каталог услуг
# ═══════════════════════════════════════════════════════════════════════════════

SERVICES = {
    "top_1k":    {"name": "🚀 Вывод в топ — 1 000 ботов",   "price": 12,   "cat": "top",      "ask_bot": True},
    "top_2k":    {"name": "🚀 Вывод в топ — 2 000 ботов",   "price": 22,   "cat": "top",      "ask_bot": True},
    "top_5k":    {"name": "🚀 Вывод в топ — 5 000 ботов",   "price": 50,   "cat": "top",      "ask_bot": True},
    "top_10k":   {"name": "🚀 Вывод в топ — 10 000 ботов",  "price": 110,  "cat": "top",      "ask_bot": True},
    "top_20k":   {"name": "🚀 Вывод в топ — 20 000 ботов",  "price": 200,  "cat": "top",      "ask_bot": True},
    "top_30k":   {"name": "🚀 Вывод в топ — 30 000 ботов",  "price": 300,  "cat": "top",      "ask_bot": True},
    "top_50k":   {"name": "🚀 Вывод в топ — 50 000 ботов",  "price": 450,  "cat": "top",      "ask_bot": True},
    "top_100k":  {"name": "🚀 Вывод в топ — 100 000 ботов", "price": 800,  "cat": "top",      "ask_bot": True},
    "chat_2020": {"name": "💬 Чат 2020",   "price": 16, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2021": {"name": "💬 Чат 2021",   "price": 14, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2022": {"name": "💬 Чат 2022",   "price": 12, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2023": {"name": "💬 Чат 2023",   "price": 10, "cat": "chats",    "qty": True, "no_link": True},
    "chat_2024": {"name": "💬 Чат 2024",   "price": 8,  "cat": "chats",    "qty": True, "no_link": True},
    "chan_2022":  {"name": "📢 Канал 2022", "price": 5,  "cat": "channels", "qty": True, "no_link": True},
    "chan_2023":  {"name": "📢 Канал 2023", "price": 4,  "cat": "channels", "qty": True, "no_link": True},
    "chan_2024":  {"name": "📢 Канал 2024", "price": 3,  "cat": "channels", "qty": True, "no_link": True},
    "inviting":  {"name": "👥 Привлечение аудитории", "price": 70, "price_min": 50, "cat": "inviting", "qty": True, "ask_chat": True},
    "smm":       {"name": "📊 SMM Панель", "price": None, "cat": "smm", "coming_soon": True},
    "botdev":    {"name": "🤖 Разработка ботов", "price": None, "cat": "botdev"},
}

STARS_PACKAGES = [
    {"stars": 50,   "price": 1.25,  "label": "⭐ 50 звёзд — $1.25"},
    {"stars": 100,  "price": 2.25,  "label": "⭐ 100 звёзд — $2.25"},
    {"stars": 250,  "price": 5.0,   "label": "⭐ 250 звёзд — $5.00"},
    {"stars": 500,  "price": 9.38,  "label": "⭐ 500 звёзд — $9.38"},
    {"stars": 1000, "price": 17.5,  "label": "⭐ 1 000 звёзд — $17.50"},
    {"stars": 2500, "price": 40.0,  "label": "⭐ 2 500 звёзд — $40.00"},
    {"stars": 5000, "price": 75.0,  "label": "⭐ 5 000 звёзд — $75.00"},
]


# ═══════════════════════════════════════════════════════════════════════════════
# USER CRUD
# ═══════════════════════════════════════════════════════════════════════════════

class UserCRUD:

    @staticmethod
    def get_or_create(tg_id: int, username: str = None, first_name: str = None,
                      ref_code: str = None) -> Optional[User]:
        try:
            with ManagedSession() as db:
                user = db.query(User).filter(User.telegram_id == tg_id).first()
                if not user:
                    code = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
                    referrer_id = None
                    if ref_code:
                        referrer = db.query(User).filter(
                            User.referral_code == ref_code.upper()
                        ).first()
                        if referrer:
                            referrer_id = referrer.id
                    user = User(
                        telegram_id=tg_id,
                        username=username or "",
                        first_name=first_name or "",
                        referral_code=code,
                        referrer_id=referrer_id,
                    )
                    db.add(user)
                    db.flush()
                db.expunge(user)
                return user
        except Exception as e:
            logger.error(f"UserCRUD.get_or_create error: {e}")
            return None

    @staticmethod
    def get_by_tg(tg_id: int, username: str = None, first_name: str = None) -> Optional[User]:
        """Получить пользователя, при отсутствии — создать."""
        try:
            with ManagedSession() as db:
                user = db.query(User).filter(User.telegram_id == tg_id).first()
                if user:
                    db.expunge(user)
                    return user
        except Exception as e:
            logger.warning(f"UserCRUD.get_by_tg DB error: {e}")
        return UserCRUD.get_or_create(tg_id, username, first_name)

    @staticmethod
    def get_by_id(user_id: int) -> Optional[User]:
        try:
            with ManagedSession() as db:
                user = db.query(User).filter(User.id == user_id).first()
                if user:
                    db.expunge(user)
                return user
        except Exception as e:
            logger.error(f"UserCRUD.get_by_id error: {e}")
            return None

    @staticmethod
    def update_balance(user_id: int, amount: float, transaction_type: str = "deposit",
                       description: str = "") -> bool:
        """Атомарное обновление баланса с записью транзакции."""
        try:
            with ManagedSession() as db:
                if transaction_type == "payment":
                    # Атомарное списание — защита от гонки состояний
                    result = db.execute(
                        sql_update(User)
                        .where(User.id == user_id, User.balance >= amount)
                        .values(balance=User.balance - amount)
                    )
                    if result.rowcount == 0:
                        return False  # Недостаточно средств
                elif transaction_type in ("deposit", "refund", "referral"):
                    user = db.query(User).filter(User.id == user_id).first()
                    if not user:
                        return False
                    user.balance += amount

                trans = Transaction(
                    user_id=user_id,
                    type=transaction_type,
                    amount=amount,
                    description=description,
                    status="completed",
                    completed_at=datetime.utcnow(),
                )
                db.add(trans)
                return True
        except Exception as e:
            logger.error(f"UserCRUD.update_balance error: {e}")
            return False


# ═══════════════════════════════════════════════════════════════════════════════
# PROMO CRUD
# ═══════════════════════════════════════════════════════════════════════════════

class PromoCRUD:

    @staticmethod
    def get(code: str) -> Optional[PromoCode]:
        """Возвращает активный промокод с учётом лимита использований."""
        if not code:
            return None
        try:
            with ManagedSession() as db:
                promo = db.query(PromoCode).filter(
                    PromoCode.code == code.upper(),
                    PromoCode.is_active == True,
                ).first()
                if not promo:
                    return None
                # ✅ ИСПРАВЛЕНИЕ: проверяем лимит использований
                if promo.max_uses > 0 and promo.used_count >= promo.max_uses:
                    return None  # Лимит исчерпан
                db.expunge(promo)
                return promo
        except Exception as e:
            logger.error(f"PromoCRUD.get error: {e}")
            return None

    @staticmethod
    def create(code: str, discount: float, max_uses: int = 0) -> Optional[PromoCode]:
        try:
            with ManagedSession() as db:
                promo = PromoCode(
                    code=code.upper(),
                    discount_percent=discount,
                    max_uses=max_uses,
                )
                db.add(promo)
                db.flush()
                db.expunge(promo)
                return promo
        except Exception as e:
            logger.error(f"PromoCRUD.create error: {e}")
            return None

    @staticmethod
    def all() -> List[PromoCode]:
        try:
            with ManagedSession() as db:
                promos = db.query(PromoCode).order_by(PromoCode.created_at.desc()).all()
                for p in promos:
                    db.expunge(p)
                return promos
        except Exception as e:
            logger.error(f"PromoCRUD.all error: {e}")
            return []


# ═══════════════════════════════════════════════════════════════════════════════
# CART CRUD
# ═══════════════════════════════════════════════════════════════════════════════

class CartCRUD:

    @staticmethod
    def add_item(user_id: int, service_key: str, link: str, qty: str,
                 comment: str, promo: Optional[PromoCode] = None) -> Optional[CartItem]:
        try:
            with ManagedSession() as db:
                svc = SERVICES[service_key]
                base_price = svc.get("price", 0) or 0
                discount = 0
                final_price = base_price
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
                    discount_percent=discount,
                )
                db.add(item)
                db.flush()
                db.expunge(item)
                return item
        except Exception as e:
            logger.error(f"CartCRUD.add_item error: {e}")
            return None

    @staticmethod
    def get_items(user_id: int) -> List[CartItem]:
        try:
            with ManagedSession() as db:
                items = db.query(CartItem).filter(CartItem.user_id == user_id).all()
                for it in items:
                    db.expunge(it)
                return items
        except Exception as e:
            logger.error(f"CartCRUD.get_items error: {e}")
            return []

    @staticmethod
    def clear(user_id: int):
        try:
            with ManagedSession() as db:
                db.query(CartItem).filter(CartItem.user_id == user_id).delete()
        except Exception as e:
            logger.error(f"CartCRUD.clear error: {e}")

    @staticmethod
    def get_total(user_id: int) -> float:
        try:
            with ManagedSession() as db:
                result = db.query(func.sum(CartItem.price_usd)).filter(
                    CartItem.user_id == user_id
                ).scalar()
                return result or 0.0
        except Exception:
            return 0.0

    @staticmethod
    def count(user_id: int) -> int:
        try:
            with ManagedSession() as db:
                return db.query(CartItem).filter(CartItem.user_id == user_id).count()
        except Exception:
            return 0


# ═══════════════════════════════════════════════════════════════════════════════
# ORDER CRUD
# ═══════════════════════════════════════════════════════════════════════════════

class OrderCRUD:

    @staticmethod
    def _calc_price(svc: dict, qty: str, promo: Optional[PromoCode]):
        base = svc.get("price")
        if not base:
            return None, 0
        try:
            q = int(qty) if qty else 1
        except (ValueError, TypeError):
            q = 1
        price = round(base * q, 2)
        discount = 0
        if promo:
            discount = promo.discount_percent
            price = round(price * (1 - discount / 100), 2)
        return price, discount

    @staticmethod
    def create(user_id: int, service_key: str, link: str, qty: str,
               comment: str, promo: Optional[PromoCode] = None,
               from_cart: bool = False) -> Optional[Order]:
        try:
            with ManagedSession() as db:
                svc = SERVICES[service_key]
                order_id = uuid.uuid4().hex[:8].upper()
                final_price, discount = OrderCRUD._calc_price(svc, qty, promo)

                if promo:
                    # Увеличиваем счётчик использований промокода в той же транзакции
                    db_promo = db.query(PromoCode).filter(
                        PromoCode.code == promo.code
                    ).first()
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
                    is_cart_order=from_cart,
                )
                db.add(order)
                db.flush()
                db.expunge(order)
                return order
        except Exception as e:
            logger.error(f"OrderCRUD.create error: {e}")
            return None

    @staticmethod
    def create_from_cart(user_id: int, cart_items: List[CartItem]) -> List[Order]:
        orders = []
        for item in cart_items:
            promo = PromoCRUD.get(item.promo_code) if item.promo_code else None
            order = OrderCRUD.create(
                user_id=user_id,
                service_key=item.service_key,
                link=item.link,
                qty=item.quantity,
                comment=item.comment,
                promo=promo,
                from_cart=True,
            )
            if order:
                orders.append(order)
        return orders

    @staticmethod
    def create_stars_order(user_id: int, pkg: dict, username: str) -> Optional[Order]:
        """Создать заказ на Telegram Звёзды."""
        try:
            with ManagedSession() as db:
                order_id = uuid.uuid4().hex[:8].upper()
                order = Order(
                    id=order_id,
                    user_id=user_id,
                    service_key="stars",
                    service_name=f"⭐ Telegram Звёзды — {pkg['stars']} шт.",
                    price_usd=pkg["price"],
                    link=f"@{username}",
                    quantity=str(pkg["stars"]),
                    comment="—",
                    status="new",
                )
                db.add(order)
                db.flush()
                db.expunge(order)
                return order
        except Exception as e:
            logger.error(f"OrderCRUD.create_stars_order error: {e}")
            return None

    @staticmethod
    def get(order_id: str) -> Optional[Order]:
        try:
            with ManagedSession() as db:
                order = db.query(Order).filter(Order.id == order_id).first()
                if order:
                    db.expunge(order)
                return order
        except Exception as e:
            logger.error(f"OrderCRUD.get error: {e}")
            return None

    @staticmethod
    def by_user(user_id: int, limit: int = 10) -> List[Order]:
        try:
            with ManagedSession() as db:
                orders = (
                    db.query(Order)
                    .filter(Order.user_id == user_id)
                    .order_by(Order.created_at.desc())
                    .limit(limit)
                    .all()
                )
                for o in orders:
                    db.expunge(o)
                return orders
        except Exception as e:
            logger.error(f"OrderCRUD.by_user error: {e}")
            return []

    @staticmethod
    def update_status(order_id: str, status: str, **kwargs) -> Optional[Order]:
        try:
            with ManagedSession() as db:
                order = db.query(Order).filter(Order.id == order_id).first()
                if not order:
                    return None
                prev_status = order.status
                order.status = status
                for k, v in kwargs.items():
                    setattr(order, k, v)
                order.updated_at = datetime.utcnow()

                # Начисляем реферальный бонус только при первой оплате
                if status == "paid" and prev_status != "paid" and order.price_usd:
                    user = db.query(User).filter(User.id == order.user_id).first()
                    if user and user.referrer_id:
                        referrer = db.query(User).filter(User.id == user.referrer_id).first()
                        if referrer:
                            amount = round(order.price_usd * REFERRAL_PERCENT / 100, 2)
                            referrer.referral_balance += amount
                            referrer.balance += amount
                            db.add(ReferralTransaction(
                                referrer_id=referrer.id,
                                referred_id=user.id,
                                order_id=order_id,
                                amount=amount,
                                percent=REFERRAL_PERCENT,
                            ))

                db.flush()
                db.expunge(order)
                return order
        except Exception as e:
            logger.error(f"OrderCRUD.update_status error: {e}")
            return None


# ═══════════════════════════════════════════════════════════════════════════════
# PARTNER CRUD
# ═══════════════════════════════════════════════════════════════════════════════

class PartnerCRUD:
    """Партнёры хранятся в БД — не теряются при перезапуске."""

    @staticmethod
    def all() -> List[Partner]:
        try:
            with ManagedSession() as db:
                partners = (
                    db.query(Partner)
                    .filter(Partner.is_active == True)
                    .order_by(Partner.created_at)
                    .all()
                )
                for p in partners:
                    db.expunge(p)
                return partners
        except Exception as e:
            logger.error(f"PartnerCRUD.all error: {e}")
            return []

    @staticmethod
    def add(name: str, description: str, url: str, is_ad: bool = False) -> Optional[Partner]:
        try:
            with ManagedSession() as db:
                partner = Partner(name=name, description=description, url=url, is_ad=is_ad)
                db.add(partner)
                db.flush()
                db.expunge(partner)
                return partner
        except Exception as e:
            logger.error(f"PartnerCRUD.add error: {e}")
            return None

    @staticmethod
    def remove(idx: int) -> Optional[str]:
        """Удаляет партнёра по порядковому номеру (1-based). Возвращает имя."""
        try:
            with ManagedSession() as db:
                partners = (
                    db.query(Partner)
                    .filter(Partner.is_active == True)
                    .order_by(Partner.created_at)
                    .all()
                )
                if idx < 1 or idx > len(partners):
                    return None
                partner = partners[idx - 1]
                name = partner.name
                partner.is_active = False
                return name
        except Exception as e:
            logger.error(f"PartnerCRUD.remove error: {e}")
            return None

    @staticmethod
    def update_file_id(partner_id: int, file_id: str):
        """Кеширует Telegram file_id картинки партнёра."""
        try:
            with ManagedSession() as db:
                partner = db.query(Partner).filter(Partner.id == partner_id).first()
                if partner:
                    partner.image_file_id = file_id
        except Exception as e:
            logger.error(f"PartnerCRUD.update_file_id error: {e}")
