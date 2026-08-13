from config import config
from utils.payments.base import PaymentGateway
from utils.payments.telegram_payments import TelegramPaymentsGateway
from utils.payments.zarinpal import ZarinpalGateway

_ALL_GATEWAYS: dict[str, PaymentGateway] = {
    "telegram": TelegramPaymentsGateway(),
    "zarinpal": ZarinpalGateway(),
}


def get_enabled_gateways() -> dict[str, PaymentGateway]:
    return {
        key: gateway
        for key, gateway in _ALL_GATEWAYS.items()
        if key in config.payment_providers
    }


def get_gateway(key: str) -> PaymentGateway | None:
    return get_enabled_gateways().get(key)
