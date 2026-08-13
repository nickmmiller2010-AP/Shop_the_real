from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.models import Category, DiscountCode, Order, OrderStatus, Product
from utils.formatting import format_price


def admin_main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📦 Products", callback_data="admin:products")],
            [InlineKeyboardButton(text="🗂 Categories", callback_data="admin:categories")],
            [InlineKeyboardButton(text="🧾 Orders", callback_data="admin:orders")],
            [InlineKeyboardButton(text="📊 Statistics", callback_data="admin:stats")],
            [InlineKeyboardButton(text="🏷 Discount codes", callback_data="admin:discounts")],
            [InlineKeyboardButton(text="📣 Broadcast", callback_data="admin:broadcast")],
        ]
    )


def admin_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Admin menu", callback_data="admin:main")]
        ]
    )


def admin_products_list_kb(
    products: list[Product],
    page: int,
    page_size: int = 8,
) -> InlineKeyboardMarkup:
    max_page = max(0, (len(products) - 1) // page_size)
    page = min(max(page, 0), max_page)
    start = page * page_size
    page_items = products[start : start + page_size]

    rows = []
    for p in page_items:
        mark = "🟢" if p.is_active else "🔴"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark} {p.title}",
                    callback_data=f"admin_prod_view:{p.id}:{page}",
                )
            ]
        )

    nav = []
    if start > 0:
        nav.append(
            InlineKeyboardButton(
                text="⬅️",
                callback_data=f"admin_prod_list:{page - 1}",
            )
        )
    if start + page_size < len(products):
        nav.append(
            InlineKeyboardButton(
                text="➡️",
                callback_data=f"admin_prod_list:{page + 1}",
            )
        )
    if nav:
        rows.append(nav)

    rows.append(
        [InlineKeyboardButton(text="➕ Add product", callback_data="admin_prod_add")]
    )
    rows.append(
        [InlineKeyboardButton(text="⬅️ Admin menu", callback_data="admin:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_product_detail_kb(
    product: Product,
    page: int,
) -> InlineKeyboardMarkup:
    active_label = "🔴 Deactivate" if product.is_active else "🟢 Activate"
    featured_label = "⭐ Unfeature" if product.is_featured else "☆ Feature"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Title", callback_data=f"admin_prod_edit:{product.id}:title")],
            [InlineKeyboardButton(text="✏️ Description", callback_data=f"admin_prod_edit:{product.id}:description")],
            [InlineKeyboardButton(text="✏️ Price", callback_data=f"admin_prod_edit:{product.id}:price")],
            [InlineKeyboardButton(text="✏️ Discount %", callback_data=f"admin_prod_edit:{product.id}:discount_percent")],
            [InlineKeyboardButton(text="✏️ Stock", callback_data=f"admin_prod_edit:{product.id}:stock")],
            [InlineKeyboardButton(text="🖼 Photo", callback_data=f"admin_prod_edit:{product.id}:image_file_id")],
            [
                InlineKeyboardButton(
                    text=active_label,
                    callback_data=f"admin_prod_toggle_active:{product.id}:{page}",
                ),
                InlineKeyboardButton(
                    text=featured_label,
                    callback_data=f"admin_prod_toggle_featured:{product.id}:{page}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🗑 Archive",
                    callback_data=f"admin_prod_delete:{product.id}:{page}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Back to list",
                    callback_data=f"admin_prod_list:{page}",
                )
            ],
        ]
    )


def admin_pick_category_kb(categories: list[Category]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=c.name,
                callback_data=f"admin_cat_pick:{c.id}",
            )
        ]
        for c in categories
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Cancel", callback_data="admin:products")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_categories_kb(categories: list[Category]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text=c.name, callback_data="noop"),
            InlineKeyboardButton(
                text="🗑",
                callback_data=f"admin_cat_delete:{c.id}",
            ),
        ]
        for c in categories
    ]
    rows.append(
        [InlineKeyboardButton(text="➕ Add category", callback_data="admin_cat_add")]
    )
    rows.append(
        [InlineKeyboardButton(text="⬅️ Admin menu", callback_data="admin:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_order_status_filter_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=OrderStatus.LABELS[s],
                callback_data=f"admin_order_status_list:{s}",
            )
        ]
        for s in OrderStatus.ALL
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Admin menu", callback_data="admin:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_orders_list_kb(
    orders: list[Order],
    status: str,
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"#{o.id} — {format_price(o.total_amount)}",
                callback_data=f"admin_order_view:{o.id}",
            )
        ]
        for o in orders
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Back", callback_data="admin:orders")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_order_detail_kb(order: Order) -> InlineKeyboardMarkup:
    next_statuses = OrderStatus.NEXT.get(order.status, ())
    rows = [
        [
            InlineKeyboardButton(
                text=OrderStatus.LABELS[s],
                callback_data=f"admin_order_set_status:{order.id}:{s}",
            )
        ]
        for s in next_statuses
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Admin menu", callback_data="admin:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_discounts_kb(
    discounts: list[DiscountCode],
) -> InlineKeyboardMarkup:
    rows = []
    for d in discounts:
        mark = "🟢" if d.is_active else "🔴"
        limit = "∞" if d.usage_limit == 0 else str(d.usage_limit)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark} {d.code} (-{d.percent}%) {d.used_count}/{limit}",
                    callback_data="noop",
                ),
                InlineKeyboardButton(
                    text="Toggle",
                    callback_data=f"admin_discount_toggle:{d.id}",
                ),
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="➕ Add code", callback_data="admin_discount_add")]
    )
    rows.append(
        [InlineKeyboardButton(text="⬅️ Admin menu", callback_data="admin:main")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_broadcast_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Send",
                    callback_data="admin_broadcast_confirm",
                ),
                InlineKeyboardButton(
                    text="❌ Cancel",
                    callback_data="admin_broadcast_cancel",
                ),
            ]
        ]
    )
