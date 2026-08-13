import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp import web

from config import config
from database import crud
from database.db import async_session, init_db
from handlers import (
    admin,
    admin_extra,
    admin_orders,
    admin_products,
    cart,
    common,
    orders,
    payment,
    profile,
    shop,
    start,
)
from middlewares.db_middleware import DbSessionMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("shop_bot")


async def on_startup() -> None:
    config.validate()
    await init_db()

    async with async_session() as session:
        await crud.set_admin_flags(session, config.admin_ids)
        released = await crud.release_expired_orders(session)

    log.info(
        "Database ready. Released %s expired pending order(s).",
        released,
    )


async def expired_order_cleanup_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            async with async_session() as session:
                released = await crud.release_expired_orders(session)
                if released:
                    log.info(
                        "Released %s expired pending order(s).",
                        released,
                    )
        except Exception:
            log.exception("Expired-order cleanup failed.")

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=60,
            )
        except asyncio.TimeoutError:
            pass


async def main() -> None:
    await on_startup()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(DbSessionMiddleware())

    # Common callbacks first.
    dp.include_router(common.router)

    # Admin routers.
    dp.include_router(admin.router)
    dp.include_router(admin_products.router)
    dp.include_router(admin_orders.router)
    dp.include_router(admin_extra.router)

    # Shopper-facing routers.
    dp.include_router(start.router)
    dp.include_router(shop.router)
    dp.include_router(cart.router)
    dp.include_router(payment.router)
    dp.include_router(orders.router)
    dp.include_router(profile.router)

    cleanup_stop = asyncio.Event()
    cleanup_task = asyncio.create_task(
        expired_order_cleanup_loop(cleanup_stop)
    )

    runner: web.AppRunner | None = None

    if "zarinpal" in config.payment_providers:
        from webapp import create_webapp

        app = create_webapp(bot)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(
            runner,
            config.webapp_host,
            config.webapp_port,
        )
        await site.start()

        log.info(
            "Zarinpal callback server listening on %s:%s",
            config.webapp_host,
            config.webapp_port,
        )

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        log.info("Starting polling...")
        await dp.start_polling(bot)
    finally:
        cleanup_stop.set()
        await cleanup_task

        if runner:
            await runner.cleanup()

        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
