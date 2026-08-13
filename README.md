# Bot_shop — Telegram Store (Aiogram 3)

A Telegram shop bot built with Python and Aiogram 3.

## Contact

Telegram: @NickMiller2010

WhatsApp: @NickMiller2010

Email: nickmmiller@gmail.com

YouTube for watching the test:

https://youtu.be/K6pkmOMN5MA?si=NzFrrwgvXVVZlIFs
## Features

- Product categories
- Product search
- Featured products
- Shopping cart
- Stock management
- Stock reservation during checkout
- Discount codes
- Telegram Payments
- Zarinpal redirect payment
- Order history
- User profile
- Phone number and address storage
- Admin product and category management
- Admin order management
- Sales statistics
- Broadcast messaging

## Setup

Create a virtual environment:

```bash
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create the environment file:

```powershell
Copy-Item .env.example .env
```

Configure at least:

- `BOT_TOKEN`
- `ADMIN_IDS`
- Payment settings, if payments are enabled

Run the bot:

```bash
python main.py
```

## Security

Never commit or upload a real `.env` file.

Keep these values private:

- `BOT_TOKEN`
- Telegram payment tokens
- Zarinpal merchant credentials
- Other API keys and private credentials

If a real bot token has ever been exposed publicly, revoke it through
BotFather and generate a new token.

## Database

The project uses SQLite for a lightweight setup.

The schema includes support for stock reservations, order expiration,
discount usage, order status, and inventory consistency.

The project currently creates the schema with SQLAlchemy's
`Base.metadata.create_all()`.

If an existing `shop.db` contains important data, do not delete it without
a backup. For development, recreating the database may be acceptable. For
production data, use a proper migration system such as Alembic.

## Order Lifecycle

```text
pending -> paid -> shipped -> delivered
pending -> cancelled
```

Only `pending` orders reserve stock.

After successful payment:

- Reserved stock becomes sold stock.
- Reserved discount usage becomes actual usage.
- The order moves to `paid`.

When a pending order is cancelled or expires:

- Reserved stock is returned.
- Reserved discount usage is released.

This prevents abandoned checkouts from permanently consuming inventory.

## Payments

### Telegram Payments

Configure the required Telegram payment token when this option is enabled.

### Zarinpal

Example configuration:

```env
PAYMENT_PROVIDERS=zarinpal
CURRENCY=IRT
ZARINPAL_AMOUNT_MULTIPLIER=10
```

The bot can display prices in Toman while sending the integer amount expected
by the payment gateway.

For production, Zarinpal callbacks must use a publicly accessible HTTPS URL.

## Admin

Admin access is configured through:

```env
ADMIN_IDS=your_telegram_id
```

The admin area provides:

- Product management
- Category management
- Order management
- Inventory management
- Sales statistics
- Broadcast messaging

## Production Notes

SQLite is suitable for development, demos, and small single-process shops.

For a larger production deployment, consider:

- PostgreSQL instead of SQLite
- Redis for persistent FSM/storage
- Alembic for database migrations
- HTTPS
- Secure secret management
- Regular backups
- Logging and monitoring
- Rate limiting for sensitive actions

Before changing production database models, use proper Alembic migrations
instead of relying on `create_all()`.

## Project Status

This project is suitable as a Telegram shop demonstration and as a foundation
for a small real-world store.

For larger commercial deployments, payment configuration, infrastructure,
database migrations, monitoring, backups, and security should be reviewed
for the target environment.