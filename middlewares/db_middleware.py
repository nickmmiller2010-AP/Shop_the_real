from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from config import config
from database import crud
from database.db import async_session


class DbSessionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with async_session() as session:
            data["session"] = session

            target = event
            user = getattr(target, "from_user", None)

            if not user:
                for attr in (
                    "message",
                    "callback_query",
                    "pre_checkout_query",
                    "inline_query",
                    "chosen_inline_result",
                    "chat_member",
                    "my_chat_member",
                ):
                    candidate = getattr(event, attr, None)
                    if candidate is not None and getattr(candidate, "from_user", None):
                        target = candidate
                        user = candidate.from_user
                        break

            if user:
                db_user, _ = await crud.get_or_create_user(
                    session,
                    user.id,
                    user.full_name or "Telegram user",
                    user.username,
                )
                data["db_user"] = db_user

                if db_user.is_blocked and not config.is_admin(user.id):
                    if isinstance(target, CallbackQuery):
                        await target.answer(
                            "Your account is blocked.",
                            show_alert=True,
                        )
                    elif isinstance(target, Message):
                        await target.answer("Your account is blocked.")
                    elif hasattr(target, "answer"):
                        try:
                            await target.answer(
                                ok=False,
                                error_message="Your account is blocked.",
                            )
                        except TypeError:
                            await target.answer("Your account is blocked.")
                    return

            try:
                return await handler(event, data)
            except Exception:
                await session.rollback()
                raise
