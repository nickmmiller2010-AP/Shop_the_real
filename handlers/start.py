from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from keyboards.user_kb import contact_request_kb, main_menu_kb, remove_kb
from utils.states import Registration
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import config

router = Router()


@router.message(Command("debugadmin"))
async def debug_admin(message: Message):
    user_id = message.from_user.id

    await message.answer(
        f" ADMIN DEBUG\n\n"
        f"Your Telegram ID:\n"
        f"{user_id}\n\n"
        f"Configured Admin IDs:\n"
        f"{config.admin_ids}\n\n"
        f"Is Admin:\n"
        f"{config.is_admin(user_id)}"
    )

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    if not message.from_user:
        return

    user, _ = await crud.get_or_create_user(
        session,
        message.from_user.id,
        message.from_user.full_name or "Telegram user",
        message.from_user.username,
    )
    await state.clear()

    await message.answer(
        "👋 Welcome to the shop!",
        reply_markup=main_menu_kb(),
    )

    if not user.phone_number:
        await message.answer(
            "📱 You can share your phone number so it can be saved with your profile "
            "and used for delivery/order contact.",
            reply_markup=contact_request_kb(),
        )
        await state.set_state(Registration.waiting_for_contact)


@router.message(Registration.waiting_for_contact, F.contact)
async def receive_contact(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    if not message.from_user:
        return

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
        "✅ Phone number saved.",
        reply_markup=remove_kb(),
    )
    await message.answer("You can continue shopping:", reply_markup=main_menu_kb())


@router.message(Registration.waiting_for_contact)
async def contact_expected(message: Message):
    await message.answer(
        "Please use the Telegram contact button above to share your phone number, "
        "or ignore it and continue using the inline menu."
    )
