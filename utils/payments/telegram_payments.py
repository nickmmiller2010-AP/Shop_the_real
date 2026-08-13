from decimal import Decimal

from aiogram import Bot
from aiogram.types import LabeledPrice

from config import config
from database.models import Order
from utils.payments.base import PaymentGateway, PaymentResult


class TelegramPaymentsGateway(PaymentGateway):
    key = "telegram"
    display_name = "Card payment (Telegram)"

    async def start_payment(
        self,
        bot: Bot,
        chat_id: int,
        order: Order,
    ) -> PaymentResult:
        amount_minor_units = int(
            (Decimal(order.total_amount) * 100).quantize(Decimal("1"))
        )

        await bot.send_invoice(
            chat_id=chat_id,
            title=f"Order #{order.id}",
            description=(
                f"Payment for order #{order.id} "
                f"({len(order.items)} item(s))."
            ),
            payload=str(order.id),
            provider_token=config.telegram_payments_token,
            currency=config.currency,
            prices=[
                LabeledPrice(
                    label=f"Order #{order.id}",
                    amount=amount_minor_units,
                )
            ],
            start_parameter=f"order-{order.id}",
        )
        return PaymentResult(
            success=True,
            message="Invoice sent.",
        )
