from aiogram import F, Router
from aiogram.types import CallbackQuery

router = Router(name="common")


@router.callback_query(F.data == "noop")
async def noop(callback: CallbackQuery):
    await callback.answer()
