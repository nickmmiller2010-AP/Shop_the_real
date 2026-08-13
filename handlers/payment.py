from datetime import datetime
from decimal import Decimal

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery
from sqlalchemy.ext.asyncio import AsyncSession

from config import config
from database import crud
from database.crud import CheckoutError
from database.models import OrderStatus
from keyboards.user_kb import (
    discount_code_kb,
    main_menu_kb,
    payment_choice_kb,
    use_saved_address_kb,
)
from utils.formatting import format_customer, format_order_summary
from utils.payments.registry import get_enabled_gateways, get_gateway
from utils.states import Checkout

router = Router(name="payment")


@router.callback_query(F.data == "checkout_start")
async def checkout_start(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    await crud.release_expired_orders(session)

    items = await crud.get_cart_items(session, callback.from_user.id)
    if not items:
        await callback.answer("Your cart is empty.", show_alert=True)
        return

    gateways = get_enabled_gateways()
    if not gateways:
        await callback.answer(
            "No payment method is currently configured.",
            show_alert=True,
        )
        return

    user = await crud.get_user(session, callback.from_user.id)
    if user and user.address:
        await callback.message.edit_text(
            f"📍 Saved delivery address:\n{user.address}\n\nUse this address?",
            reply_markup=use_saved_address_kb(),
        )
    else:
        await callback.message.edit_text(
            "📍 Please type your delivery address:"
        )
        await state.set_state(Checkout.waiting_for_address)

    await callback.answer()


@router.callback_query(F.data == "checkout_use_address")
async def checkout_use_saved_address(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    user = await crud.get_user(session, callback.from_user.id)
    if not user or not user.address:
        await callback.message.edit_text(
            "📍 Please type your delivery address:"
        )
        await state.set_state(Checkout.waiting_for_address)
        await callback.answer()
        return

    await state.update_data(address=user.address)
    await _ask_discount_code(callback.message, state)
    await callback.answer()


@router.callback_query(F.data == "checkout_new_address")
async def checkout_new_address(
    callback: CallbackQuery,
    state: FSMContext,
):
    await callback.message.edit_text("📍 Please type your delivery address:")
    await state.set_state(Checkout.waiting_for_address)
    await callback.answer()


@router.message(Checkout.waiting_for_address, F.text)
async def process_address(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    address = message.text.strip()
    if not address:
        await message.answer("Please enter a valid delivery address.")
        return

    await crud.set_address(session, message.from_user.id, address)
    await state.update_data(address=address)
    await _ask_discount_code(message, state)


@router.message(Checkout.waiting_for_address)
async def invalid_address(message: Message):
    await message.answer("Please send your delivery address as text.")


async def _ask_discount_code(
    message: Message,
    state: FSMContext,
) -> None:
    await state.set_state(Checkout.waiting_for_discount_code)
    await message.answer(
        "🏷 Have a discount code? Type it now, or skip.",
        reply_markup=discount_code_kb(),
    )


@router.callback_query(F.data == "checkout_skip_discount")
async def skip_discount(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    await _create_order_and_ask_payment(
        callback.message,
        state,
        session,
        callback.from_user.id,
        None,
    )
    await callback.answer()


@router.message(Checkout.waiting_for_discount_code, F.text)
async def process_discount_code(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    code = message.text.strip().upper()
    if not code:
        await message.answer(
            "Please type a discount code or press Skip.",
            reply_markup=discount_code_kb(),
        )
        return

    discount = await crud.get_discount_code(session, code)
    valid = bool(
        discount
        and discount.is_active
        and (
            discount.usage_limit == 0
            or discount.used_count + discount.reserved_count
            < discount.usage_limit
        )
    )

    if not valid:
        await message.answer(
            "⚠️ That code isn't valid or is no longer available. "
            "Try another code or press Skip.",
            reply_markup=discount_code_kb(),
        )
        return

    await _create_order_and_ask_payment(
        message,
        state,
        session,
        message.from_user.id,
        code,
    )


@router.message(Checkout.waiting_for_discount_code)
async def invalid_discount_input(message: Message):
    await message.answer(
        "Please send the discount code as text or press Skip.",
        reply_markup=discount_code_kb(),
    )


async def _create_order_and_ask_payment(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    user_id: int,
    discount_code: str | None,
) -> None:
    data = await state.get_data()
    address = data.get("address")
    gateways = get_enabled_gateways()

    if not gateways:
        await state.clear()
        await message.answer(
            "No payment method is currently configured.",
            reply_markup=main_menu_kb(),
        )
        return

    try:
        order = await crud.create_order_from_cart(
            session,
            user_id,
            address,
            discount_code,
        )
    except CheckoutError as exc:
        await state.clear()
        await message.answer(str(exc), reply_markup=main_menu_kb())
        return

    await state.update_data(order_id=order.id)
    await state.set_state(Checkout.choosing_payment)

    summary = format_order_summary(order)

    # 100% discount / free order: no external payment is needed.
    if order.total_amount <= 0:
        payment_ref = f"free:{order.id}"
        paid = await crud.mark_order_paid(
            session,
            order.id,
            "free",
            payment_ref,
            user_id=user_id,
            expected_amount=Decimal("0"),
        )
        await state.clear()
        if not paid:
            await message.answer(
                "Could not finalize the free order. Please try again.",
                reply_markup=main_menu_kb(),
            )
            return

        paid = await crud.get_order(session, order.id)
        await message.answer(
            f"✅ Order completed without payment.\n\n{format_order_summary(paid)}",
            parse_mode="HTML",
            reply_markup=main_menu_kb(),
        )
        return

    if len(gateways) == 1:
        gw = next(iter(gateways.values()))
        await message.answer(summary, parse_mode="HTML")
        await _start_payment(
            message,
            session,
            order.id,
            gw.key,
        )
        return

    await message.answer(
        f"{summary}\n\nChoose a payment method:",
        parse_mode="HTML",
        reply_markup=payment_choice_kb(
            [(k, g.display_name) for k, g in gateways.items()]
        ),
    )


@router.callback_query(
    Checkout.choosing_payment,
    F.data == "checkout_cancel",
)
async def cancel_checkout(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    data = await state.get_data()
    order_id = data.get("order_id")
    if order_id:
        await crud.cancel_order(session, int(order_id))

    await state.clear()
    await callback.message.edit_text(
        "Checkout cancelled.",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@router.callback_query(
    Checkout.choosing_payment,
    F.data.startswith("pay:"),
)
async def choose_payment(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    provider_key = callback.data.split(":", 1)[1]
    data = await state.get_data()
    order_id = data.get("order_id")

    if not order_id:
        await callback.answer(
            "Checkout session expired. Please checkout again.",
            show_alert=True,
        )
        return

    if provider_key not in get_enabled_gateways():
        await callback.answer(
            "That payment method is unavailable.",
            show_alert=True,
        )
        return

    await _start_payment(
        callback.message,
        session,
        int(order_id),
        provider_key,
    )
    await callback.answer()


async def _start_payment(
    message: Message,
    session: AsyncSession,
    order_id: int,
    provider_key: str,
) -> None:
    gateway = get_gateway(provider_key)
    order = await crud.get_order(session, order_id)

    if not gateway or not order:
        await message.answer("Payment method unavailable.")
        return

    if order.status != OrderStatus.PENDING:
        await message.answer("This order is no longer payable.")
        return

    if order.expires_at and order.expires_at < datetime.utcnow():
        await crud.cancel_order(session, order.id)
        await message.answer(
            "This order expired. Please start checkout again.",
            reply_markup=main_menu_kb(),
        )
        return

    try:
        result = await gateway.start_payment(
            message.bot,
            message.chat.id,
            order,
        )
    except Exception:
        await message.answer(
            "⚠️ Could not start the payment. Please try again later."
        )
        return

    if not result.success:
        await message.answer(
            f"⚠️ Could not start payment: {result.message or 'unknown error'}"
        )
        return

    if result.payment_ref:
        await crud.set_payment_reference(
            session,
            order.id,
            provider_key,
            result.payment_ref,
        )


@router.pre_checkout_query()
async def pre_checkout(
    pre_checkout_query: PreCheckoutQuery,
    session: AsyncSession,
):
    try:
        order_id = int(pre_checkout_query.invoice_payload)
    except (TypeError, ValueError):
        await pre_checkout_query.answer(
            ok=False,
            error_message="Invalid order.",
        )
        return

    order = await crud.get_order(session, order_id)
    if not order:
        await pre_checkout_query.answer(
            ok=False,
            error_message="Order not found.",
        )
        return

    if order.status != OrderStatus.PENDING:
        await pre_checkout_query.answer(
            ok=False,
            error_message="This order is no longer payable.",
        )
        return

    if order.user_id != pre_checkout_query.from_user.id:
        await pre_checkout_query.answer(
            ok=False,
            error_message="This invoice does not belong to you.",
        )
        return

    if order.expires_at and order.expires_at < datetime.utcnow():
        await crud.cancel_order(session, order.id)
        await pre_checkout_query.answer(
            ok=False,
            error_message="This order has expired.",
        )
        return

    expected_minor = int(
        (Decimal(order.total_amount) * 100).quantize(Decimal("1"))
    )
    if pre_checkout_query.total_amount != expected_minor:
        await pre_checkout_query.answer(
            ok=False,
            error_message="The payment amount does not match the order.",
        )
        return

    if pre_checkout_query.currency.upper() != config.currency.upper():
        await pre_checkout_query.answer(
            ok=False,
            error_message="The payment currency does not match the order.",
        )
        return

    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    payment = message.successful_payment

    try:
        order_id = int(payment.invoice_payload)
    except (TypeError, ValueError):
        await message.answer(
            "Payment received, but the order reference is invalid. Please contact support."
        )
        return

    order = await crud.get_order(session, order_id)
    if not order:
        await message.answer(
            "Payment received, but the order was not found. Please contact support."
        )
        return

    expected_minor = int(
        (Decimal(order.total_amount) * 100).quantize(Decimal("1"))
    )

    if order.user_id != message.from_user.id:
        await message.answer(
            "Payment was received for a different account. Please contact support."
        )
        return

    if payment.total_amount != expected_minor:
        await message.answer(
            "Payment amount mismatch detected. Please contact support."
        )
        return

    if payment.currency.upper() != config.currency.upper():
        await message.answer(
            "Payment currency mismatch detected. Please contact support."
        )
        return

    charge_id = payment.provider_payment_charge_id
    paid = await crud.mark_order_paid(
        session,
        order.id,
        "telegram",
        charge_id,
        user_id=message.from_user.id,
        expected_amount=order.total_amount,
    )

    if not paid:
        await message.answer(
            "The payment could not be linked safely to the order. "
            "Please contact support."
        )
        return

    await state.clear()
    order = await crud.get_order(session, order.id)

    await message.answer(
        f"✅ Payment received! Thank you.\n\n{format_order_summary(order)}",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )

    if config.admin_group_id:
        await message.bot.send_message(
            config.admin_group_id,
            f"🆕 <b>New paid order!</b>\n\n"
            f"{format_order_summary(order)}\n"
            f"{format_customer(order.user)}",
            parse_mode="HTML",
        )
