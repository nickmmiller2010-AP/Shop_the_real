from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from keyboards.user_kb import back_to_menu_kb, orders_list_kb
from utils.formatting import format_order_summary

router = Router(name="orders")


@router.callback_query(F.data == "menu:orders")
async def list_orders(callback: CallbackQuery, session: AsyncSession):
    orders = await crud.get_user_orders(session, callback.from_user.id)
    if not orders:
        await callback.message.edit_text(
            "📦 You don't have any orders yet.",
            reply_markup=back_to_menu_kb(),
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        "📦 Your orders:",
        reply_markup=orders_list_kb(orders),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("order_view:"))
async def view_order(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        order_id = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer("Invalid request.", show_alert=True)
        return

    order = await crud.get_order(session, order_id)
    if not order or order.user_id != callback.from_user.id:
        await callback.answer("Order not found.", show_alert=True)
        return

    await callback.message.edit_text(
        format_order_summary(order),
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )
    await callback.answer()
