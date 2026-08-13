import os
from dataclasses import dataclass, field
from urllib.parse import urlparse

import os
from pathlib import Path
from dataclasses import dataclass, field
from urllib.parse import urlparse

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_FILE, override=True)

def _get_admin_ids() -> list[int]:
    raw = os.getenv("ADMIN_IDS", "")
    values: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            values.append(int(part))
        except ValueError as exc:
            raise ValueError(f"Invalid ADMIN_IDS value: {part!r}") from exc
    return values


def _get_providers() -> list[str]:
    raw = os.getenv("PAYMENT_PROVIDERS", "telegram")
    return list(dict.fromkeys(p.strip().lower() for p in raw.split(",") if p.strip()))


@dataclass
class Config:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    admin_ids: list[int] = field(default_factory=_get_admin_ids)
    admin_group_id: int = int(os.getenv("ADMIN_GROUP_ID", "0") or 0)

    db_url: str = os.getenv("DB_URL", "sqlite+aiosqlite:///shop.db")
    currency: str = os.getenv("CURRENCY", "USD").upper()

    payment_providers: list[str] = field(default_factory=_get_providers)
    telegram_payments_token: str = os.getenv("TELEGRAM_PAYMENTS_TOKEN", "")

    zarinpal_merchant_id: str = os.getenv("ZARINPAL_MERCHANT_ID", "")
    zarinpal_sandbox: bool = os.getenv("ZARINPAL_SANDBOX", "false").lower() == "true"
    zarinpal_callback_base_url: str = os.getenv("ZARINPAL_CALLBACK_BASE_URL", "")
    zarinpal_amount_multiplier: int = int(os.getenv("ZARINPAL_AMOUNT_MULTIPLIER", "10") or 10)

    webapp_host: str = os.getenv("WEBAPP_HOST", "0.0.0.0")
    webapp_port: int = int(os.getenv("WEBAPP_PORT", "8080") or 8080)

    order_expiry_minutes: int = int(os.getenv("ORDER_EXPIRY_MINUTES", "15") or 15)
    broadcast_delay_seconds: float = float(os.getenv("BROADCAST_DELAY_SECONDS", "0.05") or 0.05)

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids

    def validate(self) -> None:
        if not self.bot_token:
            raise RuntimeError("BOT_TOKEN is not configured.")
        if not self.admin_ids:
            raise RuntimeError("ADMIN_IDS is empty.")
        if len(self.currency) != 3:
            raise RuntimeError("CURRENCY must be a 3-letter ISO currency code.")

        supported = {"telegram", "zarinpal"}
        unknown = set(self.payment_providers) - supported
        if unknown:
            raise RuntimeError(f"Unknown payment provider(s): {', '.join(sorted(unknown))}")

        if "telegram" in self.payment_providers and not self.telegram_payments_token:
            raise RuntimeError(
                "TELEGRAM_PAYMENTS_TOKEN is required when 'telegram' is enabled."
            )

        if self.order_expiry_minutes <= 0:
            raise RuntimeError("ORDER_EXPIRY_MINUTES must be greater than zero.")

        if self.zarinpal_amount_multiplier <= 0:
            raise RuntimeError("ZARINPAL_AMOUNT_MULTIPLIER must be greater than zero.")

        if "zarinpal" in self.payment_providers:
            if not self.zarinpal_merchant_id:
                raise RuntimeError(
                    "ZARINPAL_MERCHANT_ID is required when 'zarinpal' is enabled."
                )
            if self.currency not in {"IRT", "IRR"}:
                raise RuntimeError(
                    "When Zarinpal is enabled, CURRENCY must be IRT (Toman display) "
                    "or IRR (Rial display)."
                )
            if not self.zarinpal_callback_base_url:
                raise RuntimeError(
                    "ZARINPAL_CALLBACK_BASE_URL is required when 'zarinpal' is enabled."
                )
            parsed = urlparse(self.zarinpal_callback_base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise RuntimeError("ZARINPAL_CALLBACK_BASE_URL must be a valid http(s) URL.")
            if not self.zarinpal_sandbox and parsed.scheme != "https":
                raise RuntimeError(
                    "Production Zarinpal callbacks must use HTTPS."
                )


config = Config()
print("========================================")
print("CONFIG DEBUG")
print(f"ENV FILE: {ENV_FILE}")
print(f"ADMIN IDS: {config.admin_ids}")
print(f"BOT TOKEN LOADED: {bool(config.bot_token)}")
print("========================================")
