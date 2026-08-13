import aiohttp
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import config
from database.models import Order
from utils.payments.base import PaymentGateway, PaymentResult


if config.zarinpal_sandbox:
    _BASE = "https://sandbox.zarinpal.com"
    _STARTPAY_BASE = "https://sandbox.zarinpal.com/pg/StartPay/"
else:
    _BASE = "https://api.zarinpal.com"
    _STARTPAY_BASE = "https://www.zarinpal.com/pg/StartPay/"

_REQUEST_URL = f"{_BASE}/pg/v4/payment/request.json"
_VERIFY_URL = f"{_BASE}/pg/v4/payment/verify.json"


def _zarinpal_amount(order: Order) -> int:
    # Zarinpal expects an integer amount. Do not silently truncate a decimal
    # shop total because that would verify a different amount.
    amount = order.total_amount
    if amount != amount.to_integral_value():
        raise ValueError(
            "Zarinpal orders must use whole-number IRT/IRR amounts."
        )
    return int(amount) * config.zarinpal_amount_multiplier


class ZarinpalGateway(PaymentGateway):
    key = "zarinpal"
    display_name = "Zarinpal"

    async def start_payment(
        self,
        bot: Bot,
        chat_id: int,
        order: Order,
    ) -> PaymentResult:
        if not config.zarinpal_callback_base_url:
            return PaymentResult(
                success=False,
                message="Zarinpal callback URL is not configured.",
            )

        callback_url = (
            f"{config.zarinpal_callback_base_url.rstrip('/')}"
            f"/payment/zarinpal/callback?order_id={order.id}"
        )

        try:
            zarinpal_amount = _zarinpal_amount(order)
        except ValueError as exc:
            return PaymentResult(success=False, message=str(exc))

        payload = {
            "merchant_id": config.zarinpal_merchant_id,
            "amount": zarinpal_amount,
            "description": f"Order #{order.id}",
            "callback_url": callback_url,
        }

        try:
            async with aiohttp.ClientSession() as http:
                async with http.post(
                    _REQUEST_URL,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as response:
                    data = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError):
            return PaymentResult(
                success=False,
                message="Could not connect to Zarinpal.",
            )

        result = data.get("data") or {}
        errors = data.get("errors") or {}

        authority = result.get("authority")
        code = result.get("code")

        if not authority or (code is not None and code not in (100,)):
            return PaymentResult(
                success=False,
                message="Zarinpal rejected the payment request.",
            )

        checkout_url = f"{_STARTPAY_BASE}{authority}"

        try:
            await bot.send_message(
                chat_id,
                f"Order #{order.id} — tap below to pay.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="💳 Pay now",
                                url=checkout_url,
                            )
                        ]
                    ]
                ),
            )
        except Exception:
            return PaymentResult(
                success=False,
                message="Payment link was created but could not be sent.",
            )

        return PaymentResult(
            success=True,
            checkout_url=checkout_url,
            payment_ref=str(authority),
            message="Payment link created.",
        )


async def verify_zarinpal_payment(
    authority: str,
    amount: int,
) -> tuple[bool, str]:
    if not authority:
        return False, "Missing authority."

    payload = {
        "merchant_id": config.zarinpal_merchant_id,
        "amount": amount,
        "authority": authority,
    }

    try:
        async with aiohttp.ClientSession() as http:
            async with http.post(
                _VERIFY_URL,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as response:
                data = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError):
        return False, "Could not connect to Zarinpal."

    result = data.get("data") or {}
    code = result.get("code")

    if code in (100, 101):
        ref_id = str(result.get("ref_id") or authority)
        return True, ref_id

    return False, "Zarinpal verification failed."
