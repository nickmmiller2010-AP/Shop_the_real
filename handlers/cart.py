from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from database.crud import CheckoutError
from keyboards.user_kb import cart_kb
from utils.formatting import format_cart_line, format_price

router = Router(name="cart")


async def _render_cart(
    session: AsyncSession,
    user_id: int,
) -> tuple[str, InlineKeyboardMarkup]:
    items = await crud.get_cart_items(session, user_id)
    if not items:
        return (
            "🛒 Your cart is empty. Browse the catalog to add something!",
            cart_kb(items),
        )

    lines = ["🛒 <b>Your cart</b>\n"]
    for idx, item in enumerate(items, start=1):
        if item.product:
            lines.append(
                format_cart_line(
                    idx,
                    item.product.title,
                    item.quantity,
                    item.product.final_price,
                )
            )

    total = await crud.cart_total(session, user_id)
    lines.append(f"\n<b>Total: {format_price(total)}</b>")
    return "\n".join(lines), cart_kb(items)


@router.callback_query(F.data.startswith("cart_add:"))
async def add_to_cart(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        product_id = int(callback.data.split(":")[1])
        await crud.add_to_cart(
            session,
            callback.from_user.id,
            product_id,
            quantity=1,
        )
    except (ValueError, CheckoutError):
        await callback.answer(
            "Sorry, this item is unavailable or out of stock.",
            show_alert=True,
        )
        return

    await callback.answer("Added to cart ✅")


@router.callback_query(F.data == "menu:cart")
async def view_cart(
    callback: CallbackQuery,
    session: AsyncSession,
):
    text, kb = await _render_cart(session, callback.from_user.id)
    await callback.message.edit_text(
        text,
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cart_qty:"))
async def change_quantity(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, cart_item_id_raw, delta_raw = callback.data.split(":")
        cart_item_id = int(cart_item_id_raw)
        delta = int(delta_raw)
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    item = await crud.get_cart_item_for_user(
        session,
        callback.from_user.id,
        cart_item_id,
    )
    if not item:
        await callback.answer("Item not found.", show_alert=True)
        return

    new_quantity = item.quantity + delta

    try:
        await crud.set_cart_item_quantity(
            session,
            callback.from_user.id,
            cart_item_id,
            new_quantity,
        )
    except CheckoutError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    text, kb = await _render_cart(session, callback.from_user.id)
    await callback.message.edit_text(
        text,
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cart_remove:"))
async def remove_item(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        cart_item_id = int(callback.data.split(":")[1])
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    removed = await crud.remove_cart_item(
        session,
        callback.from_user.id,
        cart_item_id,
    )
    if not removed:
        await callback.answer("Item not found.", show_alert=True)
        return

    text, kb = await _render_cart(session, callback.from_user.id)
    await callback.message.edit_text(
        text,
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer("Removed.")


@router.callback_query(F.data == "cart_clear")
async def clear_cart(
    callback: CallbackQuery,
    session: AsyncSession,
):
    await crud.clear_cart(session, callback.from_user.id)
    text, kb = await _render_cart(session, callback.from_user.id)
    await callback.message.edit_text(
        text,
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer("Cart cleared.")
