#!/usr/bin/env python3
"""
TG STONE — Web Store
Автопродажи товаров и услуг. Использует ту же БД что и бот.
"""

import os
import re
import hmac
import uuid
import hashlib
import logging
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, jsonify, flash, abort
)
from markupsafe import escape
from sqlalchemy.orm import sessionmaker
from sqlalchemy import func

from models import User, Order, Transaction, PromoCode, Partner
from database import engine
from crud import SERVICES, STARS_PACKAGES, OrderCRUD, PromoCRUD, UserCRUD
from config import PAYMENT_DETAILS, CRYPTO_BOT_TOKEN, ADMIN_USERNAME
from payment import create_crypto_invoice

logger = logging.getLogger(__name__)

app = Flask(__name__)
# Stable secret key: use env var or generate once and persist
_secret_file = os.path.join(os.path.dirname(__file__), ".web_secret")
def _get_secret():
    key = os.environ.get("WEB_SECRET_KEY")
    if key:
        return key
    if os.path.exists(_secret_file):
        with open(_secret_file) as f:
            return f.read().strip()
    key = os.urandom(32).hex()
    with open(_secret_file, "w") as f:
        f.write(key)
    return key

app.secret_key = _get_secret()
DbSession = sessionmaker(bind=engine)


# ═══════════════════════════════════════════════════════════════════
# CSRF Protection
# ═══════════════════════════════════════════════════════════════════

def generate_csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = uuid.uuid4().hex
    return session["_csrf_token"]

app.jinja_env.globals["csrf_token"] = generate_csrf_token

def csrf_protect(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if request.method == "POST":
            token = session.get("_csrf_token")
            form_token = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token")
            if not token or not form_token or not hmac.compare_digest(token, form_token):
                abort(403)
        return f(*args, **kwargs)
    return decorated

WEBSITE_PORT = int(os.environ.get("WEBSITE_PORT", "5000"))

# --- Category metadata ---
CATEGORIES = {
    "top":      {"name": "Vывод в топ",           "icon": "rocket",     "desc": "Продвижение бота в поиске Telegram через запуски"},
    "chats":    {"name": "Чаты",                   "icon": "message-circle", "desc": "Готовые Telegram чаты разных годов регистрации"},
    "channels": {"name": "Каналы",                 "icon": "megaphone",  "desc": "Telegram каналы для вашего бизнеса"},
    "inviting": {"name": "Привлечение аудитории",  "icon": "users",      "desc": "Живая аудитория в ваш чат или канал"},
    "stars":    {"name": "Telegram Stars",         "icon": "star",       "desc": "Звёзды Telegram по лучшим ценам"},
    "smm":      {"name": "SMM Панель",             "icon": "bar-chart",  "desc": "Инструменты для продвижения в соцсетях"},
    "botdev":   {"name": "Разработка ботов",       "icon": "cpu",        "desc": "Создание Telegram ботов под ключ"},
}


def get_cart():
    """Get cart from session."""
    return session.get("cart", [])


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


def cart_total(cart):
    return sum(item.get("price", 0) for item in cart)


def cart_count():
    return len(session.get("cart", []))


@app.context_processor
def inject_globals():
    return {
        "cart_count": cart_count(),
        "admin_username": ADMIN_USERNAME,
        "categories": CATEGORIES,
        "year": datetime.now().year,
    }


# ═══════════════════════════════════════════════════════════════════
# PAGES
# ═══════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    featured = []
    for key, svc in SERVICES.items():
        if svc.get("coming_soon"):
            continue
        if svc.get("price") and svc["cat"] in ("top", "chats", "channels"):
            featured.append({"key": key, **svc})
        if len(featured) >= 6:
            break
    return render_template("index.html", featured=featured, stars=STARS_PACKAGES)


@app.route("/catalog")
def catalog():
    return render_template("catalog.html")


@app.route("/catalog/<category>")
def catalog_category(category):
    if category not in CATEGORIES:
        flash("Категория не найдена", "error")
        return redirect(url_for("catalog"))

    if category == "stars":
        return render_template("stars.html",
                               category=category,
                               cat_info=CATEGORIES[category],
                               packages=STARS_PACKAGES)

    services = []
    for key, svc in SERVICES.items():
        if svc["cat"] == category:
            services.append({"key": key, **svc})
    return render_template("category.html",
                           category=category,
                           cat_info=CATEGORIES[category],
                           services=services)


@app.route("/service/<key>")
def service_detail(key):
    if key not in SERVICES:
        flash("Услуга не найдена", "error")
        return redirect(url_for("catalog"))
    svc = SERVICES[key]
    return render_template("service.html", key=key, svc=svc, cat_info=CATEGORIES.get(svc["cat"], {}))


# ═══════════════════════════════════════════════════════════════════
# CART
# ═══════════════════════════════════════════════════════════════════

@app.route("/cart")
def cart_page():
    cart = get_cart()
    total = cart_total(cart)
    return render_template("cart.html", cart=cart, total=total)


@app.route("/cart/add", methods=["POST"])
@csrf_protect
def cart_add():
    key = request.form.get("service_key", "")
    if key not in SERVICES and not key.startswith("stars_pkg_"):
        return jsonify({"error": "Услуга не найдена"}), 400

    cart = get_cart()

    if key.startswith("stars_pkg_"):
        try:
            idx = int(key.split("_")[-1])
        except (ValueError, TypeError):
            return jsonify({"error": "Invalid package"}), 400
        if idx < 0 or idx >= len(STARS_PACKAGES):
            return jsonify({"error": "Invalid package index"}), 400
        pkg = STARS_PACKAGES[idx]
        item = {
            "id": uuid.uuid4().hex[:8],
            "service_key": key,
            "name": pkg["label"],
            "price": pkg["price"],
            "qty": str(pkg["stars"]),
            "link": request.form.get("link", ""),
            "comment": request.form.get("comment", ""),
        }
    else:
        svc = SERVICES[key]
        qty_str = request.form.get("qty", "1")
        try:
            qty = int(qty_str) if qty_str else 1
        except ValueError:
            qty = 1

        base_price = svc.get("price") or 0
        price = round(base_price * qty, 2)

        # Check promo
        promo_code = request.form.get("promo", "").strip()
        discount = 0
        if promo_code:
            promo = PromoCRUD.get(promo_code)
            if promo:
                discount = promo.discount_percent
                price = round(price * (1 - discount / 100), 2)

        item = {
            "id": uuid.uuid4().hex[:8],
            "service_key": key,
            "name": svc["name"],
            "price": price,
            "qty": qty_str,
            "link": request.form.get("link", ""),
            "comment": request.form.get("comment", ""),
            "promo": promo_code if discount > 0 else "",
            "discount": discount,
        }

    cart.append(item)
    save_cart(cart)

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": True, "cart_count": len(cart)})
    flash("Добавлено в корзину!", "success")
    return redirect(url_for("cart_page"))


@app.route("/cart/remove/<item_id>", methods=["POST"])
@csrf_protect
def cart_remove(item_id):
    cart = get_cart()
    cart = [i for i in cart if i["id"] != item_id]
    save_cart(cart)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": True, "cart_count": len(cart), "total": cart_total(cart)})
    return redirect(url_for("cart_page"))


@app.route("/cart/clear", methods=["POST"])
@csrf_protect
def cart_clear():
    save_cart([])
    return redirect(url_for("cart_page"))


# ═══════════════════════════════════════════════════════════════════
# CHECKOUT & ORDERS
# ═══════════════════════════════════════════════════════════════════

@app.route("/checkout", methods=["GET", "POST"])
@csrf_protect
def checkout():
    cart = get_cart()
    if not cart:
        flash("Корзина пуста", "error")
        return redirect(url_for("catalog"))

    total = cart_total(cart)

    if request.method == "POST":
        tg_username = request.form.get("telegram", "").strip().lstrip("@")
        # Validate: only alphanumeric + underscores, 1-32 chars (Telegram rules)
        if not re.match(r'^[a-zA-Z0-9_]{1,32}$', tg_username):
            tg_username = ""
        allowed_methods = {"usdt_trc20", "usdt_ton", "usdt_bep20", "cryptobot"}
        payment_method = request.form.get("payment_method", "usdt_trc20")
        if payment_method not in allowed_methods:
            payment_method = "usdt_trc20"

        if not tg_username:
            flash("Укажите ваш Telegram username для связи", "error")
            return render_template("checkout.html", cart=cart, total=total,
                                   payment_details=PAYMENT_DETAILS,
                                   has_crypto=bool(CRYPTO_BOT_TOKEN))

        # Get or create user by telegram username
        db = DbSession()
        try:
            user = db.query(User).filter(User.username == tg_username).first()
            if not user:
                user = User(
                    telegram_id=0,
                    username=tg_username,
                    first_name=tg_username,
                    referral_code=uuid.uuid4().hex[:8].upper(),
                )
                db.add(user)
                db.flush()

            user_id = user.id

            # Create orders from cart
            order_ids = []
            for item in cart:
                order_id = uuid.uuid4().hex[:8].upper()
                order = Order(
                    id=order_id,
                    user_id=user_id,
                    service_key=item["service_key"],
                    service_name=item["name"],
                    price_usd=item["price"],
                    link=item.get("link", ""),
                    quantity=item.get("qty", "1"),
                    comment=item.get("comment", ""),
                    promo_code=item.get("promo", ""),
                    discount_percent=item.get("discount", 0),
                    status="new",
                    payment_method=payment_method,
                    is_cart_order=len(cart) > 1,
                )
                db.add(order)
                order_ids.append(order_id)

            db.commit()
        except Exception as e:
            db.rollback()
            logger.error(f"Checkout error: {e}")
            flash("Ошибка при создании заказа. Попробуйте снова.", "error")
            return render_template("checkout.html", cart=cart, total=total,
                                   payment_details=PAYMENT_DETAILS,
                                   has_crypto=bool(CRYPTO_BOT_TOKEN))
        finally:
            db.close()

        save_cart([])
        session["last_orders"] = order_ids
        session["tg_username"] = tg_username

        return redirect(url_for("order_success", order_ids=",".join(order_ids),
                                method=payment_method))

    return render_template("checkout.html", cart=cart, total=total,
                           payment_details=PAYMENT_DETAILS,
                           has_crypto=bool(CRYPTO_BOT_TOKEN))


@app.route("/order/success")
def order_success():
    # Only the session owner can view their order success page
    session_orders = session.get("last_orders", [])
    if not session_orders:
        flash("Нет данных о заказе", "error")
        return redirect(url_for("index"))

    method = request.args.get("method", "usdt_trc20")
    allowed_methods = {"usdt_trc20", "usdt_ton", "usdt_bep20", "cryptobot"}
    if method not in allowed_methods:
        method = "usdt_trc20"

    orders = []
    db = DbSession()
    try:
        for oid in session_orders:
            order = db.query(Order).filter(Order.id == oid).first()
            if order:
                orders.append(order)
        if not orders:
            flash("Заказы не найдены", "error")
            return redirect(url_for("index"))
        total = sum(o.price_usd or 0 for o in orders)
        return render_template("order_success.html",
                               orders=orders, total=total,
                               method=method,
                               payment_details=PAYMENT_DETAILS)
    finally:
        db.close()


@app.route("/order/<order_id>")
def order_status(order_id):
    db = DbSession()
    try:
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            flash("Заказ не найден", "error")
            return redirect(url_for("index"))
        return render_template("order_status.html", order=order)
    finally:
        db.close()


@app.route("/orders")
def my_orders():
    tg = session.get("tg_username", "")
    if not tg:
        tg = request.args.get("tg", "").strip().lstrip("@")
    if not tg:
        return render_template("orders_search.html")

    db = DbSession()
    try:
        user = db.query(User).filter(User.username == tg).first()
        if not user:
            flash("Пользователь не найден", "error")
            return render_template("orders_search.html")
        orders = (
            db.query(Order)
            .filter(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
            .limit(50)
            .all()
        )
        return render_template("orders.html", orders=orders, username=tg)
    finally:
        db.close()


# ═══════════════════════════════════════════════════════════════════
# API
# ═══════════════════════════════════════════════════════════════════

@app.route("/api/promo/check", methods=["POST"])
def api_check_promo():
    # CSRF check for JSON API
    token = session.get("_csrf_token")
    form_token = request.headers.get("X-CSRF-Token")
    if not token or not form_token or not hmac.compare_digest(token, form_token):
        return jsonify({"error": "CSRF token invalid"}), 403

    data = request.get_json(silent=True)
    if not data:
        return jsonify({"valid": False})
    code = str(data.get("code", "")).strip()
    if not code or len(code) > 20:
        return jsonify({"valid": False})
    promo = PromoCRUD.get(code)
    if promo:
        return jsonify({"valid": True, "discount": promo.discount_percent})
    return jsonify({"valid": False})


@app.route("/api/crypto/invoice", methods=["POST"])
def api_crypto_invoice():
    # CSRF check for JSON API
    token = session.get("_csrf_token")
    form_token = request.headers.get("X-CSRF-Token")
    if not token or not form_token or not hmac.compare_digest(token, form_token):
        return jsonify({"error": "CSRF token invalid"}), 403

    order_id = request.json.get("order_id", "")
    # Validate order_id format (8 hex chars uppercase)
    if not re.match(r'^[A-F0-9]{8}$', str(order_id)):
        return jsonify({"error": "Invalid order_id"}), 400

    # Only allow invoice creation for orders belonging to this session
    session_orders = session.get("last_orders", [])
    if order_id not in session_orders:
        return jsonify({"error": "Unauthorized"}), 403

    order = OrderCRUD.get(order_id)
    if not order or not order.price_usd:
        return jsonify({"error": "Order not found"}), 404
    url, inv_id = create_crypto_invoice(order_id, order.price_usd)
    if url:
        return jsonify({"url": url, "invoice_id": inv_id})
    return jsonify({"error": "CryptoBot unavailable"}), 503


# ═══════════════════════════════════════════════════════════════════
# STATIC PAGES
# ═══════════════════════════════════════════════════════════════════

@app.route("/faq")
def faq():
    return render_template("faq.html")


@app.route("/contacts")
def contacts():
    return render_template("contacts.html")


# ═══════════════════════════════════════════════════════════════════
# STATS (public summary)
# ═══════════════════════════════════════════════════════════════════

@app.route("/api/stats")
def api_stats():
    db = DbSession()
    try:
        total_orders = db.query(func.count(Order.id)).scalar() or 0
        completed = db.query(func.count(Order.id)).filter(
            Order.status.in_(["done", "completed", "paid"])
        ).scalar() or 0
        total_users = db.query(func.count(User.id)).scalar() or 0
        return jsonify({
            "orders": total_orders,
            "completed": completed,
            "users": total_users,
        })
    finally:
        db.close()


# ═══════════════════════════════════════════════════════════════════
# STATUS LABELS
# ═══════════════════════════════════════════════════════════════════

STATUS_LABELS = {
    "new": ("Новый", "status-new"),
    "pending": ("Ожидает оплаты", "status-pending"),
    "paid": ("Оплачен", "status-paid"),
    "processing": ("В работе", "status-processing"),
    "done": ("Выполнен", "status-done"),
    "completed": ("Выполнен", "status-done"),
    "cancelled": ("Отменён", "status-cancelled"),
    "rejected": ("Отклонён", "status-cancelled"),
    "refunded": ("Возврат", "status-cancelled"),
}

@app.template_filter("status_label")
def status_label_filter(status):
    label, _ = STATUS_LABELS.get(status, (status, "status-new"))
    return label

@app.template_filter("status_class")
def status_class_filter(status):
    _, cls = STATUS_LABELS.get(status, (status, "status-new"))
    return cls


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'"
    )
    return response

# Secure session cookies
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


def run_website():
    app.run(host="0.0.0.0", port=WEBSITE_PORT, debug=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(f"TG STONE Web Store running on http://0.0.0.0:{WEBSITE_PORT}")
    app.run(host="0.0.0.0", port=WEBSITE_PORT, debug=True)
