from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

from database.models import CartItem, Category, Product
from utils.formatting import format_price


def contact_request_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Share my phone number", request_contact=True)]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def remove_kb() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🛍 Catalog", callback_data="menu:catalog")],
            [
                InlineKeyboardButton(text="⭐ Featured", callback_data="menu:featured"),
                InlineKeyboardButton(text="🔍 Search", callback_data="menu:search"),
            ],
            [
                InlineKeyboardButton(text="🛒 Cart", callback_data="menu:cart"),
                InlineKeyboardButton(text="📦 My Orders", callback_data="menu:orders"),
            ],
            [InlineKeyboardButton(text="👤 Profile", callback_data="menu:profile")],
        ]
    )


def back_to_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Main menu", callback_data="menu:main")]
        ]
    )


def categories_kb(categories: list[Category]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=c.name, callback_data=f"cat:{c.id}:0")]
        for c in categories
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Main menu", callback_data="menu:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


PAGE_SIZE = 6


def products_list_kb(
    products: list[Product],
    category_id: int,
    page: int,
) -> InlineKeyboardMarkup:
    max_page = max(0, (len(products) - 1) // PAGE_SIZE)
    page = min(max(page, 0), max_page)
    start = page * PAGE_SIZE
    page_items = products[start : start + PAGE_SIZE]

    rows = []
    for p in page_items:
        badge = "✅" if p.in_stock else "❌"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{badge} {p.title} — {format_price(p.final_price)}",
                    callback_data=f"prod:{p.id}:{category_id}:{page}",
                )
            ]
        )

    nav_row = []
    if start > 0:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️ Prev",
                callback_data=f"cat:{category_id}:{page - 1}",
            )
        )
    if start + PAGE_SIZE < len(products):
        nav_row.append(
            InlineKeyboardButton(
                text="Next ➡️",
                callback_data=f"cat:{category_id}:{page + 1}",
            )
        )
    if nav_row:
        rows.append(nav_row)

    rows.append(
        [InlineKeyboardButton(text="⬅️ Categories", callback_data="menu:catalog")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def featured_products_kb(products: list[Product]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"⭐ {p.title} — {format_price(p.final_price)}",
                callback_data=f"sprod:{p.id}",
            )
        ]
        for p in products
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Main menu", callback_data="menu:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def search_results_kb(products: list[Product]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{'✅' if p.in_stock else '❌'} {p.title} — {format_price(p.final_price)}",
                callback_data=f"sprod:{p.id}",
            )
        ]
        for p in products
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Main menu", callback_data="menu:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def search_product_detail_kb(product: Product) -> InlineKeyboardMarkup:
    rows = []
    if product.in_stock:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🛒 Add to cart",
                    callback_data=f"cart_add:{product.id}",
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="⬅️ Main menu", callback_data="menu:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def product_detail_kb(
    product: Product,
    category_id: int,
    page: int,
) -> InlineKeyboardMarkup:
    rows = []
    if product.in_stock:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🛒 Add to cart",
                    callback_data=f"cart_add:{product.id}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="⬅️ Back to list",
                callback_data=f"cat:{category_id}:{page}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cart_kb(items: list[CartItem]) -> InlineKeyboardMarkup:
    rows = []
    for item in items:
        rows.append(
            [
                InlineKeyboardButton(
                    text="➖",
                    callback_data=f"cart_qty:{item.id}:-1",
                ),
                InlineKeyboardButton(
                    text=f"{item.product.title} × {item.quantity}",
                    callback_data="noop",
                ),
                InlineKeyboardButton(
                    text="➕",
                    callback_data=f"cart_qty:{item.id}:1",
                ),
                InlineKeyboardButton(
                    text="🗑",
                    callback_data=f"cart_remove:{item.id}",
                ),
            ]
        )

    if items:
        rows.append(
            [InlineKeyboardButton(text="🧹 Clear cart", callback_data="cart_clear")]
        )
        rows.append(
            [InlineKeyboardButton(text="✅ Checkout", callback_data="checkout_start")]
        )

    rows.append(
        [InlineKeyboardButton(text="⬅️ Main menu", callback_data="menu:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def use_saved_address_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📍 Use saved address",
                    callback_data="checkout_use_address",
                )
            ],
            [
                InlineKeyboardButton(
                    text="✏️ Enter a new address",
                    callback_data="checkout_new_address",
                )
            ],
        ]
    )


def discount_code_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⏭ Skip",
                    callback_data="checkout_skip_discount",
                )
            ]
        ]
    )


def payment_choice_kb(
    provider_keys: list[tuple[str, str]],
) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"pay:{key}")]
        for key, label in provider_keys
    ]
    rows.append(
        [InlineKeyboardButton(text="❌ Cancel", callback_data="checkout_cancel")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def orders_list_kb(orders) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"Order #{o.id} — {o.status}",
                callback_data=f"order_view:{o.id}",
            )
        ]
        for o in orders
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Main menu", callback_data="menu:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✏️ Edit delivery address",
                    callback_data="profile_edit_address",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📱 Edit phone number",
                    callback_data="profile_edit_phone",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Main menu",
                    callback_data="menu:main",
                )
            ],
        ]
    )
