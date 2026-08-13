import asyncio
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import config
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from keyboards.admin_kb import (
    admin_back_kb,
    admin_broadcast_confirm_kb,
    admin_discounts_kb,
    admin_main_kb,
)
from utils.filters import IsAdmin
from utils.formatting import format_price
from utils.states import AdminBroadcast, AdminDiscount

router = Router(name="admin_extra")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


# ------------------------------------------------------------- Statistics --

@router.callback_query(F.data == "admin:stats")
async def show_stats(
    callback: CallbackQuery,
    session: AsyncSession,
):
    stats = await crud.get_sales_stats(session)
    lines = [
        "📊 <b>Store statistics</b>",
        f"Paid orders: {stats['total_orders']}",
        f"Total revenue: {format_price(stats['total_revenue'])}",
        f"Pending orders: {stats['pending_orders']}",
        f"Registered users: {stats['total_users']}",
    ]

    if stats["top_products"]:
        lines.append("\n🏆 <b>Top products</b>")
        for title, qty in stats["top_products"]:
            lines.append(f"• {escape(title)} — {qty} sold")

    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=admin_back_kb(),
    )
    await callback.answer()


# ------------------------------------------------------------- Discounts --

@router.callback_query(F.data == "admin:discounts")
async def list_discounts(
    callback: CallbackQuery,
    session: AsyncSession,
):
    discounts = await crud.get_all_discount_codes(session)
    await callback.message.edit_text(
        "🏷 <b>Discount codes</b>",
        parse_mode="HTML",
        reply_markup=admin_discounts_kb(discounts),
    )
    await callback.answer()


@router.callback_query(F.data == "admin_discount_add")
async def prompt_discount_code(
    callback: CallbackQuery,
    state: FSMContext,
):
    await callback.message.edit_text(
        "Enter the new discount code (2-64 characters; letters, numbers, _ and -):"
    )
    await state.set_state(AdminDiscount.entering_code)
    await callback.answer()


@router.message(AdminDiscount.entering_code, F.text)
async def enter_discount_code(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    code = message.text.strip().upper()
    existing = await crud.get_discount_code(session, code)
    if existing:
        await message.answer(
            "That code already exists. Enter a different one:"
        )
        return

    if not 2 <= len(code) <= 64 or not all(
        c.isalnum() or c in "_-" for c in code
    ):
        await message.answer(
            "Invalid code. Use 2-64 characters: letters, numbers, _ or -."
        )
        return

    await state.update_data(code=code)
    await message.answer("Discount percent (1-100):")
    await state.set_state(AdminDiscount.entering_percent)


@router.message(AdminDiscount.entering_code)
async def invalid_discount_code(message: Message):
    await message.answer("Please send the discount code as text.")


@router.message(AdminDiscount.entering_percent, F.text)
async def enter_discount_percent(
    message: Message,
    state: FSMContext,
):
    try:
        percent = int(message.text.strip())
        if not 1 <= percent <= 100:
            raise ValueError
    except ValueError:
        await message.answer(
            "Enter a whole number between 1 and 100:"
        )
        return

    await state.update_data(percent=percent)
    await message.answer("Usage limit (0 for unlimited):")
    await state.set_state(AdminDiscount.entering_limit)


@router.message(AdminDiscount.entering_percent)
async def invalid_discount_percent(message: Message):
    await message.answer("Please send a whole number from 1 to 100.")


@router.message(AdminDiscount.entering_limit, F.text)
async def enter_discount_limit(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    try:
        limit = int(message.text.strip())
        if limit < 0:
            raise ValueError
    except ValueError:
        await message.answer(
            "Enter a whole number (0 for unlimited):"
        )
        return

    data = await state.get_data()

    try:
        discount = await crud.create_discount_code(
            session,
            data["code"],
            data["percent"],
            limit,
        )
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.clear()
    await message.answer(
        f"✅ Code {escape(discount.code)} created (-{discount.percent}%).",
        reply_markup=admin_back_kb(),
    )


@router.message(AdminDiscount.entering_limit)
async def invalid_discount_limit(message: Message):
    await message.answer("Please send the usage limit as a whole number.")


@router.callback_query(F.data.startswith("admin_discount_toggle:"))
async def toggle_discount(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        discount_id = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer("Invalid request.", show_alert=True)
        return

    discount = await crud.toggle_discount_code(session, discount_id)
    if not discount:
        await callback.answer(
            "Discount code not found.",
            show_alert=True,
        )
        return

    discounts = await crud.get_all_discount_codes(session)
    await callback.message.edit_text(
        "🏷 <b>Discount codes</b>",
        parse_mode="HTML",
        reply_markup=admin_discounts_kb(discounts),
    )
    await callback.answer()


# ------------------------------------------------------------- Broadcast --

@router.callback_query(F.data == "admin:broadcast")
async def prompt_broadcast(
    callback: CallbackQuery,
    state: FSMContext,
):
    await callback.message.edit_text(
        "📣 Type the message you want to broadcast to all users.\n"
        "Maximum: 4096 characters."
    )
    await state.set_state(AdminBroadcast.entering_message)
    await callback.answer()


@router.message(AdminBroadcast.entering_message, F.text)
async def preview_broadcast(
    message: Message,
    state: FSMContext,
):
    text = message.text
    if not text or len(text) > 4096:
        await message.answer(
            "The message must contain between 1 and 4096 characters."
        )
        return

    await state.update_data(text=text)
    await state.set_state(AdminBroadcast.confirm)
    await message.answer(
        f"Preview:\n\n{text}\n\nSend this to all users?",
        parse_mode=None,
        reply_markup=admin_broadcast_confirm_kb(),
    )


@router.message(AdminBroadcast.entering_message)
async def invalid_broadcast(message: Message):
    await message.answer("Please send the broadcast message as text.")


@router.callback_query(
    AdminBroadcast.confirm,
    F.data == "admin_broadcast_confirm",
)
async def send_broadcast(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    data = await state.get_data()
    text = data.get("text", "")
    if not text:
        await state.clear()
        await callback.answer("There is no message to send.", show_alert=True)
        return

    user_ids = await crud.get_all_user_ids(session)

    sent = 0
    failed = 0

    for user_id in user_ids:
        try:
            await callback.bot.send_message(
                user_id,
                text,
                parse_mode=None,
            )
            sent += 1

        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after)
            try:
                await callback.bot.send_message(
                    user_id,
                    text,
                    parse_mode=None,
                )
                sent += 1
            except Exception:
                failed += 1

        except TelegramForbiddenError:
            failed += 1

        except Exception:
            failed += 1

        await asyncio.sleep(max(0.0, config.broadcast_delay_seconds))

    await state.clear()
    await callback.message.edit_text(
        f"📣 Broadcast complete.\nSent: {sent}\nFailed: {failed}",
        reply_markup=admin_main_kb(),
    )
    await callback.answer()


@router.callback_query(
    AdminBroadcast.confirm,
    F.data == "admin_broadcast_cancel",
)
async def cancel_broadcast(
    callback: CallbackQuery,
    state: FSMContext,
):
    await state.clear()
    await callback.message.edit_text(
        "Cancelled.",
        reply_markup=admin_main_kb(),
    )
    await callback.answer()
