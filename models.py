"""
TG STONE — Модели базы данных
Единый источник правды для bot.py и dashboard.py
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, BigInteger, String, Float, Boolean,
    DateTime, Text, ForeignKey, create_engine
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id               = Column(Integer, primary_key=True)
    telegram_id      = Column(BigInteger, unique=True, index=True)
    username         = Column(String(100))
    first_name       = Column(String(100))
    joined_at        = Column(DateTime, default=datetime.utcnow)
    is_active        = Column(Boolean, default=True)
    referrer_id      = Column(Integer, ForeignKey("users.id"), nullable=True)
    referral_code    = Column(String(20), unique=True)
    referral_balance = Column(Float, default=0.0)
    balance          = Column(Float, default=0.0)

    orders       = relationship("Order", back_populates="user")
    referrals    = relationship("User", backref="referrer", remote_side=[id])
    cart_items   = relationship("CartItem", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user")


class Order(Base):
    __tablename__ = "orders"

    id                = Column(String(10), primary_key=True)
    user_id           = Column(Integer, ForeignKey("users.id"))
    service_key       = Column(String(50))
    service_name      = Column(String(200))
    price_usd         = Column(Float)
    link              = Column(Text)
    quantity          = Column(String(50))
    comment           = Column(Text)
    promo_code        = Column(String(20))
    discount_percent  = Column(Float, default=0)
    status            = Column(String(20), default="new")
    payment_method    = Column(String(20))
    crypto_invoice_id = Column(String(100))
    paid_at           = Column(DateTime)
    created_at        = Column(DateTime, default=datetime.utcnow)
    updated_at        = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_cart_order     = Column(Boolean, default=False)

    user = relationship("User", back_populates="orders")


class CartItem(Base):
    __tablename__ = "cart_items"

    id               = Column(Integer, primary_key=True)
    user_id          = Column(Integer, ForeignKey("users.id"))
    service_key      = Column(String(50))
    service_name     = Column(String(200))
    price_usd        = Column(Float)
    link             = Column(Text)
    quantity         = Column(String(50))
    comment          = Column(Text)
    promo_code       = Column(String(20))
    discount_percent = Column(Float, default=0)
    created_at       = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="cart_items")


class Transaction(Base):
    __tablename__ = "transactions"

    id           = Column(Integer, primary_key=True)
    user_id      = Column(Integer, ForeignKey("users.id"))
    type         = Column(String(20))   # deposit, payment, refund, referral
    amount       = Column(Float)
    description  = Column(String(200))
    status       = Column(String(20), default="pending")  # pending, completed, cancelled
    created_at   = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="transactions")


class PromoCode(Base):
    __tablename__ = "promo_codes"

    id               = Column(Integer, primary_key=True)
    code             = Column(String(20), unique=True, index=True)
    discount_percent = Column(Float)
    is_active        = Column(Boolean, default=True)
    max_uses         = Column(Integer, default=0)   # 0 = безлимит
    used_count       = Column(Integer, default=0)
    created_at       = Column(DateTime, default=datetime.utcnow)


class ReferralTransaction(Base):
    __tablename__ = "referral_transactions"

    id          = Column(Integer, primary_key=True)
    referrer_id = Column(Integer, ForeignKey("users.id"))
    referred_id = Column(Integer, ForeignKey("users.id"))
    order_id    = Column(String(10), ForeignKey("orders.id"))
    amount      = Column(Float)
    percent     = Column(Float)
    created_at  = Column(DateTime, default=datetime.utcnow)


class Partner(Base):
    """Партнёры хранятся в БД — не теряются при перезапуске."""
    __tablename__ = "partners"

    id          = Column(Integer, primary_key=True)
    name        = Column(String(100), nullable=False)
    description = Column(Text)
    url         = Column(String(500), nullable=False)
    is_ad       = Column(Boolean, default=False)
    image_file_id = Column(String(200), default="")  # Telegram file_id
    is_active   = Column(Boolean, default=True)
    created_at  = Column(DateTime, default=datetime.utcnow)


def build_engine(database_url: str):
    """Создаёт SQLAlchemy engine с правильными параметрами для SQLite / PostgreSQL."""
    # Фикс для Railway: postgres:// → postgresql://
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)

    is_sqlite = "sqlite" in database_url
    kwargs = {"pool_pre_ping": True}

    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs.update({
            "pool_size": 5,
            "max_overflow": 10,
            "pool_timeout": 30,
            "pool_recycle": 1800,
        })

    return create_engine(database_url, **kwargs)


def init_db(engine):
    """Создаёт таблицы и запускает необходимые миграции."""
    Base.metadata.create_all(bind=engine)
    _migrate_telegram_id_bigint(engine)


def _migrate_telegram_id_bigint(engine):
    """Авто-миграция: telegram_id INTEGER → BIGINT для PostgreSQL."""
    from sqlalchemy import text
    if "sqlite" in str(engine.url):
        return
    try:
        with engine.connect() as conn:
            result = conn.execute(text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name='users' AND column_name='telegram_id'"
            ))
            row = result.fetchone()
            if row and row[0].lower() == "integer":
                conn.execute(text("ALTER TABLE users ALTER COLUMN telegram_id TYPE BIGINT"))
                conn.commit()
    except Exception:
        pass  # Таблица ещё не создана или миграция уже была
