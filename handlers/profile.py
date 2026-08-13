from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from keyboards.user_kb import (
    back_to_menu_kb,
    contact_request_kb,
    main_menu_kb,
    profile_kb,
    remove_kb,
)
from utils.states import ProfileEdit

router = Router(name="profile")


@router.callback_query(F.data == "menu:profile")
async def show_profile(
    callback: CallbackQuery,
    session: AsyncSession,
):
    user = await crud.get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("Profile not found.", show_alert=True)
        return

    orders = await crud.get_user_orders(session, callback.from_user.id)

    lines = [
        "👤 <b>Your profile</b>",
        f"Name: {escape(user.full_name)}",
        f"Phone: {escape(user.phone_number) if user.phone_number else '—'}",
        f"Delivery address: {escape(user.address) if user.address else '—'}",
        f"Total orders: {len(orders)}",
    ]
    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=profile_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "profile_edit_address")
async def edit_address(
    callback: CallbackQuery,
    state: FSMContext,
):
    await callback.message.edit_text(
        "📍 Please type your new delivery address:"
    )
    await state.set_state(ProfileEdit.waiting_for_address)
    await callback.answer()


@router.message(ProfileEdit.waiting_for_address, F.text)
async def save_address(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    address = message.text.strip()
    if not address:
        await message.answer("Please enter a valid address.")
        return

    await crud.set_address(
        session,
        message.from_user.id,
        address,
    )
    await state.clear()
    await message.answer(
        "✅ Delivery address updated.",
        reply_markup=back_to_menu_kb(),
    )


@router.message(ProfileEdit.waiting_for_address)
async def invalid_address(message: Message):
    await message.answer("Please send the address as text.")


@router.callback_query(F.data == "profile_edit_phone")
async def edit_phone(
    callback: CallbackQuery,
    state: FSMContext,
):
    await callback.message.answer(
        "📱 Press the button below to share your phone number.",
        reply_markup=contact_request_kb(),
    )
    await state.set_state(ProfileEdit.waiting_for_phone)
    await callback.answer()


@router.message(ProfileEdit.waiting_for_phone, F.contact)
async def save_phone(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    contact = message.contact
    if contact.user_id and contact.user_id != message.from_user.id:
        await message.answer("Please share your own Telegram contact.")
        return

    await crud.set_phone_number(
        session,
        message.from_user.id,
        contact.phone_number,
    )
    await state.clear()
    await message.answer(
        "✅ Phone number updated.",
        reply_markup=remove_kb(),
    )
    await message.answer(
        "Profile updated.",
        reply_markup=main_menu_kb(),
    )


@router.message(ProfileEdit.waiting_for_phone)
async def invalid_phone(message: Message):
    await message.answer("Please use the Telegram contact button.")
