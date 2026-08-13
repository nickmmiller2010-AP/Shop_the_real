from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from config import config
from keyboards.admin_kb import admin_main_kb
from utils.filters import IsAdmin

router = Router(name="admin")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

PANEL_TEXT = "🛠 <b>Admin panel</b>\nWhat would you like to manage?"

@router.message(Command("admin"))
async def open_admin_panel(message: Message):
    await message.answer(
        f"DEBUG\n"
        f"Your ID: {message.from_user.id}\n"
        f"Configured Admin IDs: {config.admin_ids}\n"
        f"Is Admin: {config.is_admin(message.from_user.id)}"
    )

    await message.answer(
        PANEL_TEXT,
        parse_mode="HTML",
        reply_markup=admin_main_kb(),
    )

@router.callback_query(F.data == "admin:main")
async def admin_main_menu(callback: CallbackQuery):
    await callback.message.edit_text(
        PANEL_TEXT,
        parse_mode="HTML",
        reply_markup=admin_main_kb(),
    )
    await callback.answer()