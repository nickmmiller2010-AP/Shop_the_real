from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message

from config import config


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        user = event.from_user
        return bool(user) and config.is_admin(user.id)
