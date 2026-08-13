from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from aiogram import Bot

from database.models import Order


@dataclass
class PaymentResult:
    success: bool
    checkout_url: str | None = None
    payment_ref: str | None = None
    message: str = ""


class PaymentGateway(ABC):
    key: str
    display_name: str

    @abstractmethod
    async def start_payment(
        self,
        bot: Bot,
        chat_id: int,
        order: Order,
    ) -> PaymentResult:
        raise NotImplementedError
