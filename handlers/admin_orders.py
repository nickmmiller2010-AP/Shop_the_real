from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from database.models import OrderStatus
from keyboards.admin_kb import (
    admin_order_detail_kb,
    admin_order_status_filter_kb,
    admin_orders_list_kb,
)
from utils.filters import IsAdmin
from utils.formatting import format_customer, format_order_summary

router = Router(name="admin_orders")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


@router.callback_query(F.data == "admin:orders")
async def order_status_menu(callback: CallbackQuery):
    await callback.message.edit_text(
        "🧾 <b>Orders</b>\nFilter by status:",
        parse_mode="HTML",
        reply_markup=admin_order_status_filter_kb(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_order_status_list:"))
async def orders_by_status(
    callback: CallbackQuery,
    session: AsyncSession,
):
    status = callback.data.split(":", 1)[1]
    if status not in OrderStatus.ALL:
        await callback.answer("Invalid status.", show_alert=True)
        return

    orders = await crud.get_orders_by_status(session, status)
    if not orders:
        await callback.answer(
            "No orders with this status.",
            show_alert=True,
        )
        return

    await callback.message.edit_text(
        f"🧾 <b>{escape(OrderStatus.LABELS.get(status, status))}</b>",
        parse_mode="HTML",
        reply_markup=admin_orders_list_kb(orders, status),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_order_view:"))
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
    if not order:
        await callback.answer("Order not found.", show_alert=True)
        return

    text = (
        f"{format_order_summary(order)}\n\n"
        f"{format_customer(order.user)}"
    )
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=admin_order_detail_kb(order),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_order_set_status:"))
async def set_order_status(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, order_id_raw, status = callback.data.split(":")
        order_id = int(order_id_raw)
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    if status not in OrderStatus.ALL:
        await callback.answer("Invalid status.", show_alert=True)
        return

    order = await crud.update_order_status(
        session,
        order_id,
        status,
    )
    if not order:
        await callback.answer(
            "That status change is not allowed.",
            show_alert=True,
        )
        return

    order = await crud.get_order(session, order_id)

    try:
        await callback.bot.send_message(
            order.user_id,
            f"📦 Your order #{order.id} status changed to: "
            f"{OrderStatus.LABELS.get(status, status)}",
        )
    except Exception:
        pass

    text = (
        f"{format_order_summary(order)}\n\n"
        f"{format_customer(order.user)}"
    )
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=admin_order_detail_kb(order),
    )
    await callback.answer("Status updated.")
