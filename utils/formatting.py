from decimal import Decimal
from html import escape

from config import config
from database.models import Order, OrderStatus, Product


def format_price(amount: Decimal | float | int) -> str:
    value = Decimal(str(amount)).quantize(Decimal("0.01"))
    return f"{value:.2f} {escape(config.currency)}"


def _safe_text(value: str | None) -> str:
    return escape(value or "")


def format_product_card(product: Product, max_length: int = 950) -> str:
    lines = [f"<b>{_safe_text(product.title)}</b>"]

    if product.description:
        lines.append(_safe_text(product.description))

    if product.discount_percent:
        lines.append(
            f"Price: <s>{format_price(product.price)}</s> "
            f"<b>{format_price(product.final_price)}</b> "
            f"(-{product.discount_percent}%)"
        )
    else:
        lines.append(f"Price: <b>{format_price(product.final_price)}</b>")

    lines.append("✅ In stock" if product.in_stock else "❌ Out of stock")
    text = "\n".join(lines)

    if len(text) > max_length:
        text = text[: max_length - 20].rstrip() + "\n…"
    return text


def format_cart_line(
    index: int,
    title: str,
    quantity: int,
    unit_price: Decimal,
) -> str:
    line_total = unit_price * quantity
    return (
        f"{index}. {_safe_text(title)} × {quantity} = "
        f"{format_price(line_total)}"
    )


def format_order_summary(order: Order) -> str:
    lines = [
        f"<b>Order #{order.id}</b>",
        f"Status: {escape(OrderStatus.LABELS.get(order.status, order.status))}",
    ]

    for item in order.items:
        lines.append(
            f"• {_safe_text(item.title)} × {item.quantity} = "
            f"{format_price(item.price * item.quantity)}"
        )

    lines.append(f"Subtotal: {format_price(order.subtotal)}")

    if order.discount_amount:
        lines.append(
            f"Discount ({_safe_text(order.discount_code)}): "
            f"-{format_price(order.discount_amount)}"
        )

    lines.append(f"<b>Total: {format_price(order.total_amount)}</b>")

    if order.address:
        lines.append(f"Delivery address: {_safe_text(order.address)}")

    return "\n".join(lines)


def format_customer(user) -> str:
    username = f"@{user.username}" if user.username else "—"
    return (
        f"Customer: {_safe_text(user.full_name)} "
        f"({_safe_text(username)})\n"
        f"Phone: {_safe_text(user.phone_number) or '—'}"
    )
