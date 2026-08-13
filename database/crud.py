from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Iterable

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import config
from database.models import (
    CartItem,
    Category,
    DiscountCode,
    Order,
    OrderItem,
    OrderStatus,
    Product,
    User,
)

async def get_or_create_user_from_telegram(
    session: AsyncSession,
    telegram_user,
) -> User:
    user = await session.get(User, telegram_user.id)

    if user is None:
        user = User(
            id=telegram_user.id,
            full_name=telegram_user.full_name or "",
            username=telegram_user.username,
            is_admin=False,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

    return user

class CheckoutError(Exception):
    """A user-facing checkout error that should not crash the bot."""


def _utcnow() -> datetime:
    # The database uses naive UTC DateTime values for SQLite compatibility.
    return datetime.utcnow()


# ---------------------------------------------------------------- Users ----

async def get_user(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


async def get_or_create_user(
    session: AsyncSession,
    user_id: int,
    full_name: str,
    username: str | None,
) -> tuple[User, bool]:
    user = await session.get(User, user_id)
    if user:
        changed = False
        if user.full_name != full_name:
            user.full_name = full_name[:255]
            changed = True
        if user.username != username:
            user.username = username
            changed = True
        if changed:
            await session.commit()
        return user, False

    user = User(
        id=user_id,
        full_name=full_name[:255],
        username=username,
        is_admin=config.is_admin(user_id),
    )
    session.add(user)
    await session.commit()
    return user, True


async def set_phone_number(session: AsyncSession, user_id: int, phone: str) -> None:
    user = await session.get(User, user_id)
    if user:
        user.phone_number = phone[:32]
        await session.commit()


async def set_address(session: AsyncSession, user_id: int, address: str) -> None:
    user = await session.get(User, user_id)
    if user:
        user.address = address[:2000]
        await session.commit()


async def set_admin_flags(session: AsyncSession, admin_ids: list[int]) -> None:
    if not admin_ids:
        return
    for admin_id in admin_ids:
        user = await session.get(User, admin_id)
        if user and not user.is_admin:
            user.is_admin = True
    await session.commit()


async def get_all_user_ids(session: AsyncSession) -> list[int]:
    result = await session.execute(
        select(User.id).where(User.is_blocked.is_(False))
    )
    return [row[0] for row in result.all()]


# ----------------------------------------------------------- Categories ----

async def get_categories(session: AsyncSession) -> list[Category]:
    result = await session.execute(select(Category).order_by(Category.name))
    return list(result.scalars().all())


async def get_category(session: AsyncSession, category_id: int) -> Category | None:
    return await session.get(Category, category_id)


async def create_category(session: AsyncSession, name: str) -> Category:
    name = name.strip()
    if not name:
        raise ValueError("Category name cannot be empty.")
    if len(name) > 128:
        raise ValueError("Category name is too long.")

    category = Category(name=name)
    session.add(category)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ValueError("A category with this name already exists.")
    return category


async def delete_category(session: AsyncSession, category_id: int) -> bool:
    category = await session.get(Category, category_id)
    if not category:
        return False

    products = await get_products_by_category(
        session, category_id, only_active=False
    )
    if products:
        return False

    await session.delete(category)
    await session.commit()
    return True


# ------------------------------------------------------------- Products ----

async def get_products_by_category(
    session: AsyncSession,
    category_id: int,
    only_active: bool = True,
) -> list[Product]:
    stmt = (
        select(Product)
        .where(Product.category_id == category_id)
        .order_by(Product.title)
    )
    if only_active:
        stmt = stmt.where(Product.is_active.is_(True))

    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_featured_products(
    session: AsyncSession,
    limit: int = 10,
) -> list[Product]:
    stmt = (
        select(Product)
        .where(
            Product.is_featured.is_(True),
            Product.is_active.is_(True),
            Product.stock > 0,
        )
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def search_products(
    session: AsyncSession,
    query: str,
    limit: int = 20,
) -> list[Product]:
    query = query.strip()
    if not query:
        return []
    query = query[:100]
    like = f"%{query}%"
    stmt = (
        select(Product)
        .where(
            Product.is_active.is_(True),
            Product.title.ilike(like),
        )
        .order_by(Product.title)
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_product(
    session: AsyncSession,
    product_id: int,
) -> Product | None:
    stmt = (
        select(Product)
        .where(Product.id == product_id)
        .options(selectinload(Product.category))
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_all_products(session: AsyncSession) -> list[Product]:
    result = await session.execute(
        select(Product).order_by(Product.id.desc())
    )
    return list(result.scalars().all())


async def create_product(session: AsyncSession, **fields) -> Product:
    product = Product(**fields)
    session.add(product)
    await session.commit()
    return product


async def update_product(
    session: AsyncSession,
    product_id: int,
    **fields,
) -> Product | None:
    product = await session.get(Product, product_id)
    if not product:
        return None

    allowed = {
        "title",
        "description",
        "price",
        "discount_percent",
        "stock",
        "image_file_id",
        "is_featured",
        "is_active",
    }
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"Unsupported product field(s): {', '.join(sorted(unknown))}")

    if "stock" in fields and int(fields["stock"]) < 0:
        raise ValueError("Stock cannot be negative.")
    if "discount_percent" in fields and not 0 <= int(fields["discount_percent"]) <= 100:
        raise ValueError("Discount must be between 0 and 100.")
    if "price" in fields and Decimal(fields["price"]) <= 0:
        raise ValueError("Price must be greater than zero.")

    for key, value in fields.items():
        setattr(product, key, value)

    await session.commit()
    return product


async def delete_product(session: AsyncSession, product_id: int) -> bool:
    """
    E-commerce 'delete' is implemented as archive/deactivate.
    This preserves historical OrderItem data and avoids breaking old orders.
    """
    product = await session.get(Product, product_id)
    if not product:
        return False

    product.is_active = False
    product.is_featured = False
    await session.commit()
    return True


# ----------------------------------------------------------------- Cart ----

async def get_cart_items(
    session: AsyncSession,
    user_id: int,
) -> list[CartItem]:
    stmt = (
        select(CartItem)
        .where(CartItem.user_id == user_id)
        .options(selectinload(CartItem.product))
        .order_by(CartItem.id)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_cart_item_for_user(
    session: AsyncSession,
    user_id: int,
    cart_item_id: int,
) -> CartItem | None:
    stmt = (
        select(CartItem)
        .where(
            CartItem.id == cart_item_id,
            CartItem.user_id == user_id,
        )
        .options(selectinload(CartItem.product))
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def add_to_cart(
    session: AsyncSession,
    user_id: int,
    product_id: int,
    quantity: int = 1,
) -> CartItem:
    if quantity <= 0:
        raise ValueError("Quantity must be positive.")

    product = await session.get(Product, product_id)
    if not product or not product.is_active:
        raise CheckoutError("This product is no longer available.")
    if product.stock < quantity:
        raise CheckoutError(f"Only {product.stock} left in stock.")

    stmt = select(CartItem).where(
        CartItem.user_id == user_id,
        CartItem.product_id == product_id,
    )
    result = await session.execute(stmt)
    item = result.scalar_one_or_none()

    if item:
        new_quantity = item.quantity + quantity
        if new_quantity > product.stock:
            raise CheckoutError(f"Only {product.stock} left in stock.")
        item.quantity = new_quantity
    else:
        item = CartItem(
            user_id=user_id,
            product_id=product_id,
            quantity=quantity,
        )
        session.add(item)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise CheckoutError("Could not update the cart. Please try again.")

    return item


async def set_cart_item_quantity(
    session: AsyncSession,
    user_id: int,
    cart_item_id: int,
    quantity: int,
) -> CartItem | None:
    item = await get_cart_item_for_user(session, user_id, cart_item_id)
    if not item:
        return None

    if quantity <= 0:
        await session.delete(item)
        await session.commit()
        return None

    if not item.product or not item.product.is_active:
        raise CheckoutError("This product is no longer available.")
    if quantity > item.product.stock:
        raise CheckoutError(f"Only {item.product.stock} left in stock.")

    item.quantity = quantity
    await session.commit()
    return item


async def remove_cart_item(
    session: AsyncSession,
    user_id: int,
    cart_item_id: int,
) -> bool:
    item = await get_cart_item_for_user(session, user_id, cart_item_id)
    if not item:
        return False
    await session.delete(item)
    await session.commit()
    return True


async def clear_cart(session: AsyncSession, user_id: int) -> None:
    await session.execute(delete(CartItem).where(CartItem.user_id == user_id))
    await session.commit()


async def cart_total(session: AsyncSession, user_id: int) -> Decimal:
    items = await get_cart_items(session, user_id)
    return sum(
        (i.product.final_price * i.quantity for i in items if i.product),
        Decimal("0"),
    ).quantize(Decimal("0.01"))


# ---------------------------------------------------------------- Orders ----

async def get_order(
    session: AsyncSession,
    order_id: int,
) -> Order | None:
    stmt = (
        select(Order)
        .where(Order.id == order_id)
        .options(
            selectinload(Order.items).selectinload(OrderItem.product),
            selectinload(Order.user),
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_user_orders(
    session: AsyncSession,
    user_id: int,
) -> list[Order]:
    stmt = (
        select(Order)
        .where(Order.user_id == user_id)
        .options(selectinload(Order.items))
        .order_by(Order.created_at.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_orders_by_status(
    session: AsyncSession,
    status: str,
) -> list[Order]:
    if status not in OrderStatus.ALL:
        return []

    stmt = (
        select(Order)
        .where(Order.status == status)
        .options(selectinload(Order.items), selectinload(Order.user))
        .order_by(Order.created_at.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


def _aggregate_cart(items: Iterable[CartItem]) -> dict[int, int]:
    totals: dict[int, int] = {}
    for item in items:
        totals[item.product_id] = totals.get(item.product_id, 0) + item.quantity
    return totals


async def create_order_from_cart(
    session: AsyncSession,
    user_id: int,
    address: str | None,
    discount_code: str | None = None,
) -> Order:
    # Clear any read-only transaction left by earlier queries.
    await session.rollback()

    await release_expired_orders(session)

    items = await get_cart_items(session, user_id)
    if not items:
        raise CheckoutError("Your cart is empty.")

    if not address or not address.strip():
        raise CheckoutError("A delivery address is required.")

    quantities = _aggregate_cart(items)
    products: dict[int, Product] = {}

    try:
        subtotal = Decimal("0")
        for product_id, quantity in quantities.items():
            product = await session.get(Product, product_id)
            if not product or not product.is_active:
                raise CheckoutError("One of the products is no longer available.")
            products[product_id] = product
            subtotal += product.final_price * quantity

        subtotal = subtotal.quantize(Decimal("0.01"))
        discount_amount = Decimal("0")
        normalized_code: str | None = None

        if discount_code:
            normalized_code = discount_code.strip().upper()
            code = await get_discount_code(session, normalized_code)
            if not code or not code.is_active:
                raise CheckoutError("That discount code is invalid or inactive.")

            if code.usage_limit and code.used_count + code.reserved_count >= code.usage_limit:
                raise CheckoutError("That discount code has reached its usage limit.")

            reserved = await session.execute(
                update(DiscountCode)
                .where(
                    DiscountCode.id == code.id,
                    DiscountCode.is_active.is_(True),
                    (
                        (DiscountCode.usage_limit == 0)
                        | (
                            DiscountCode.used_count + DiscountCode.reserved_count
                            < DiscountCode.usage_limit
                        )
                    ),
                )
                .values(reserved_count=DiscountCode.reserved_count + 1)
            )
            if reserved.rowcount != 1:
                raise CheckoutError(
                    "That discount code was just used up. Please checkout again."
                )

            discount_amount = (
                subtotal * Decimal(code.percent) / Decimal(100)
            ).quantize(Decimal("0.01"))

        total = max(Decimal("0.00"), subtotal - discount_amount)

        # Reserve stock atomically. SQLite serializes writers, and the WHERE
        # condition prevents two concurrent checkouts from reserving the same stock.
        for product_id, quantity in quantities.items():
            result = await session.execute(
                update(Product)
                .where(
                    Product.id == product_id,
                    Product.is_active.is_(True),
                    Product.stock >= quantity,
                )
                .values(
                    stock=Product.stock - quantity,
                    reserved_stock=Product.reserved_stock + quantity,
                )
            )
            if result.rowcount != 1:
                raise CheckoutError(
                    f"Stock changed while checking out '{products[product_id].title}'. "
                    "Please return to your cart and try again."
                )

        now = _utcnow()
        order = Order(
            user_id=user_id,
            status=OrderStatus.PENDING,
            subtotal=subtotal,
            discount_code=normalized_code if discount_amount > 0 else None,
            discount_amount=discount_amount,
            total_amount=total,
            address=address.strip()[:2000],
            expires_at=now + timedelta(minutes=config.order_expiry_minutes),
        )
        session.add(order)
        await session.flush()

        for product_id, quantity in quantities.items():
            product = products[product_id]
            session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product_id,
                    title=product.title,
                    price=product.final_price,
                    quantity=quantity,
                )
            )

        await session.execute(
            delete(CartItem).where(
                CartItem.user_id == user_id,
                CartItem.product_id.in_(list(quantities)),
            )
        )

        await session.commit()
        return order

    except Exception:
        await session.rollback()
        raise


async def _release_pending_order(
    session: AsyncSession,
    order: Order,
) -> None:
    if order.status != OrderStatus.PENDING:
        return

    for item in order.items:
        product = await session.get(Product, item.product_id)
        if product:
            product.stock += item.quantity
            product.reserved_stock = max(
                0, product.reserved_stock - item.quantity
            )

            # Put cancelled/expired items back into the user's cart so the
            # customer can retry checkout instead of losing the cart contents.
            if product.is_active:
                stmt = select(CartItem).where(
                    CartItem.user_id == order.user_id,
                    CartItem.product_id == item.product_id,
                )
                result = await session.execute(stmt)
                cart_item = result.scalar_one_or_none()
                if cart_item:
                    cart_item.quantity = min(
                        cart_item.quantity + item.quantity,
                        product.stock,
                    )
                elif product.stock > 0:
                    session.add(
                        CartItem(
                            user_id=order.user_id,
                            product_id=item.product_id,
                            quantity=min(item.quantity, product.stock),
                        )
                    )

    if order.discount_code:
        code = await get_discount_code(session, order.discount_code)
        if code:
            code.reserved_count = max(0, code.reserved_count - 1)

    order.status = OrderStatus.CANCELLED
    order.expires_at = None


async def cancel_order(
    session: AsyncSession,
    order_id: int,
) -> Order | None:
    order = await get_order(session, order_id)
    if not order:
        return None
    if order.status != OrderStatus.PENDING:
        return order

    await _release_pending_order(session, order)
    await session.commit()
    return order


async def release_expired_orders(session: AsyncSession) -> int:
    now = _utcnow()
    stmt = (
        select(Order)
        .where(
            Order.status == OrderStatus.PENDING,
            Order.expires_at.is_not(None),
            Order.expires_at < now,
        )
        .options(selectinload(Order.items))
    )
    result = await session.execute(stmt)
    orders = list(result.scalars().all())

    for order in orders:
        await _release_pending_order(session, order)

    if orders:
        await session.commit()

    return len(orders)


async def set_payment_reference(
    session: AsyncSession,
    order_id: int,
    provider: str,
    payment_ref: str,
) -> Order | None:
    order = await session.get(Order, order_id)
    if not order:
        return None
    if order.status != OrderStatus.PENDING:
        return order

    order.payment_provider = provider
    order.payment_ref = payment_ref[:128]
    await session.commit()
    return order


async def mark_order_paid(
    session: AsyncSession,
    order_id: int,
    provider: str,
    payment_ref: str,
    user_id: int | None = None,
    expected_amount: Decimal | None = None,
) -> Order | None:
    order = await get_order(session, order_id)
    if not order:
        return None

    if order.status == OrderStatus.PAID:
        # Idempotent duplicate payment notification.
        return order

    if order.status != OrderStatus.PENDING:
        return None

    if order.expires_at and order.expires_at < _utcnow():
        await _release_pending_order(session, order)
        await session.commit()
        return None

    if user_id is not None and order.user_id != user_id:
        return None

    if expected_amount is not None:
        expected_amount = Decimal(expected_amount).quantize(Decimal("0.01"))
        if order.total_amount != expected_amount:
            return None

    # If a gateway reference was recorded, require the same reference.
    if order.payment_ref and order.payment_ref != payment_ref:
        return None

    order.status = OrderStatus.PAID
    order.payment_provider = provider
    order.payment_ref = payment_ref[:128]
    order.paid_at = _utcnow()
    order.expires_at = None

    for item in order.items:
        product = await session.get(Product, item.product_id)
        if product:
            product.reserved_stock = max(
                0, product.reserved_stock - item.quantity
            )

    if order.discount_code:
        code = await get_discount_code(session, order.discount_code)
        if code:
            code.reserved_count = max(0, code.reserved_count - 1)
            code.used_count += 1

    await session.commit()
    return order


async def get_next_order_statuses(
    session: AsyncSession,
    order_id: int,
) -> tuple[str, ...]:
    order = await session.get(Order, order_id)
    if not order:
        return ()
    return OrderStatus.NEXT.get(order.status, ())


async def update_order_status(
    session: AsyncSession,
    order_id: int,
    status: str,
) -> Order | None:
    if status not in OrderStatus.ALL:
        return None

    order = await get_order(session, order_id)
    if not order:
        return None

    allowed = OrderStatus.NEXT.get(order.status, ())
    if status not in allowed:
        return None

    if status == OrderStatus.CANCELLED:
        await _release_pending_order(session, order)
    else:
        order.status = status

    await session.commit()
    return order


# ------------------------------------------------------------ Discounts ----

async def get_discount_code(
    session: AsyncSession,
    code: str,
) -> DiscountCode | None:
    code = code.strip().upper()
    if not code:
        return None
    stmt = select(DiscountCode).where(DiscountCode.code == code)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_all_discount_codes(
    session: AsyncSession,
) -> list[DiscountCode]:
    result = await session.execute(
        select(DiscountCode).order_by(DiscountCode.id.desc())
    )
    return list(result.scalars().all())


async def create_discount_code(
    session: AsyncSession,
    code: str,
    percent: int,
    usage_limit: int = 0,
) -> DiscountCode:
    code = code.strip().upper()
    if not 2 <= len(code) <= 64:
        raise ValueError("Code length must be between 2 and 64 characters.")
    if not all(c.isalnum() or c in "_-" for c in code):
        raise ValueError("Code may contain only letters, numbers, '_' and '-'.")
    if not 1 <= percent <= 100:
        raise ValueError("Percent must be between 1 and 100.")
    if usage_limit < 0:
        raise ValueError("Usage limit cannot be negative.")

    discount = DiscountCode(
        code=code,
        percent=percent,
        usage_limit=usage_limit,
    )
    session.add(discount)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ValueError("That discount code already exists.")
    return discount


async def toggle_discount_code(
    session: AsyncSession,
    discount_id: int,
) -> DiscountCode | None:
    discount = await session.get(DiscountCode, discount_id)
    if not discount:
        return None
    discount.is_active = not discount.is_active
    await session.commit()
    return discount


# ---------------------------------------------------------------- Stats ----

async def get_sales_stats(session: AsyncSession) -> dict:
    paid_statuses = [
        OrderStatus.PAID,
        OrderStatus.SHIPPED,
        OrderStatus.DELIVERED,
    ]

    total_orders_stmt = select(func.count(Order.id)).where(
        Order.status.in_(paid_statuses)
    )
    total_revenue_stmt = select(
        func.coalesce(func.sum(Order.total_amount), 0)
    ).where(Order.status.in_(paid_statuses))
    pending_orders_stmt = select(func.count(Order.id)).where(
        Order.status == OrderStatus.PENDING
    )
    total_users_stmt = select(func.count(User.id))

    total_orders = (await session.execute(total_orders_stmt)).scalar_one()
    total_revenue = (await session.execute(total_revenue_stmt)).scalar_one()
    pending_orders = (await session.execute(pending_orders_stmt)).scalar_one()
    total_users = (await session.execute(total_users_stmt)).scalar_one()

    top_products_stmt = (
        select(
            OrderItem.title,
            func.sum(OrderItem.quantity).label("qty"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.status.in_(paid_statuses))
        .group_by(OrderItem.title)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
    )
    top_products = (await session.execute(top_products_stmt)).all()

    return {
        "total_orders": total_orders,
        "total_revenue": total_revenue,
        "pending_orders": pending_orders,
        "total_users": total_users,
        "top_products": [(row[0], row[1]) for row in top_products],
    }
