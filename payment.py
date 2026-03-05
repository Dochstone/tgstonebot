"""
TG STONE — Платёжный модуль
"""

import logging
import requests
from config import CRYPTO_BOT_TOKEN, CRYPTOBOT_API
from crud import OrderCRUD

logger = logging.getLogger(__name__)


def create_crypto_invoice(order_id: str, amount: float):
    """Создать счёт в CryptoBot. Возвращает (url, invoice_id) или (None, None)."""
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
                "payload": str(order_id),
                "expires_in": 3600,
            },
            timeout=15,
        )
        data = resp.json()
        if data.get("ok"):
            result = data["result"]
            OrderCRUD.update_status(order_id, "new", crypto_invoice_id=str(result["invoice_id"]))
            return result["bot_invoice_url"], str(result["invoice_id"])
    except Exception as e:
        logger.error(f"CryptoBot createInvoice error: {e}")
    return None, None


def create_deposit_invoice(amount: float, user_tg_id: int):
    """Создать счёт на пополнение баланса. Возвращает (url, invoice_id) или (None, None)."""
    if not CRYPTO_BOT_TOKEN:
        return None, None
    try:
        resp = requests.post(
            f"{CRYPTOBOT_API}/createInvoice",
            headers={"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN},
            json={
                "asset": "USDT",
                "amount": str(amount),
                "description": "Пополнение баланса TG STONE",
                "payload": f"deposit_{user_tg_id}_{amount}",
                "expires_in": 3600,
            },
            timeout=15,
        )
        data = resp.json()
        if data.get("ok"):
            result = data["result"]
            return result["bot_invoice_url"], str(result["invoice_id"])
    except Exception as e:
        logger.error(f"CryptoBot deposit invoice error: {e}")
    return None, None


def check_crypto_payment(invoice_id: str):
    """Проверить статус счёта. Возвращает строку статуса или None."""
    if not CRYPTO_BOT_TOKEN:
        return None
    try:
        resp = requests.get(
            f"{CRYPTOBOT_API}/getInvoices",
            headers={"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN},
            params={"invoice_ids": invoice_id},
            timeout=10,
        )
        data = resp.json()
        if data.get("ok") and data["result"].get("items"):
            return data["result"]["items"][0].get("status")
    except Exception as e:
        logger.error(f"CryptoBot check payment error: {e}")
    return None


def refund_cryptobot(invoice_id: str) -> bool:
    """Вернуть средства по invoice_id."""
    if not CRYPTO_BOT_TOKEN:
        return False
    try:
        resp = requests.post(
            f"{CRYPTOBOT_API}/refund",
            headers={"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN},
            json={"invoice_id": int(invoice_id)},
            timeout=10,
        )
        return resp.json().get("ok", False)
    except Exception as e:
        logger.error(f"CryptoBot refund error: {e}")
    return False
