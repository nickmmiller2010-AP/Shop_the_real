import logging

from aiogram import Bot
from aiohttp import web

from config import config
from database import crud
from database.db import async_session
from utils.formatting import format_customer, format_order_summary
from utils.payments.zarinpal import _zarinpal_amount, verify_zarinpal_payment

log = logging.getLogger("shop_bot.zarinpal")


async def zarinpal_callback(request: web.Request) -> web.Response:
    try:
        order_id = int(request.query.get("order_id", "0"))
    except ValueError:
        return web.Response(text="Invalid order.", status=400)

    authority = request.query.get("Authority", "")
    status = request.query.get("Status", "")

    if not authority:
        return web.Response(text="Missing payment authority.", status=400)

    async with async_session() as session:
        order = await crud.get_order(session, order_id)
        if not order:
            return web.Response(text="Order not found.", status=404)

        if order.payment_provider != "zarinpal" or order.payment_ref != authority:
            return web.Response(
                text="Payment authority does not match this order.",
                status=400,
            )

        if order.status == "paid":
            return web.Response(
                text="Payment already processed. You can return to the bot.",
                content_type="text/html",
            )

        if order.status != "pending":
            return web.Response(
                text="This order is no longer payable.",
                content_type="text/html",
            )

        if status != "OK":
            await crud.cancel_order(session, order.id)
            return web.Response(
                text="Payment was cancelled. You can return to the bot.",
                content_type="text/html",
            )

        try:
            zarinpal_amount = _zarinpal_amount(order)
        except ValueError:
            return web.Response(
                text="This order has an invalid Zarinpal amount.",
                content_type="text/html",
                status=400,
            )

        verified, ref = await verify_zarinpal_payment(
            authority,
            zarinpal_amount,
        )
        if not verified:
            log.warning(
                "Zarinpal verification failed for order %s: %s",
                order.id,
                ref,
            )
            return web.Response(
                text="Payment verification failed. Please return to the bot and try again.",
                content_type="text/html",
                status=400,
            )

        paid = await crud.mark_order_paid(
            session,
            order.id,
            "zarinpal",
            ref,
            user_id=order.user_id,
            expected_amount=order.total_amount,
        )
        if not paid:
            return web.Response(
                text="Payment could not be safely linked to the order.",
                content_type="text/html",
                status=409,
            )

        bot: Bot = request.app["bot"]

        try:
            order = await crud.get_order(session, order.id)
            await bot.send_message(
                order.user_id,
                f"✅ Payment received for order #{order.id}!\n\n"
                f"{format_order_summary(order)}",
                parse_mode="HTML",
            )

            if config.admin_group_id:
                await bot.send_message(
                    config.admin_group_id,
                    f"🆕 <b>New paid order!</b>\n\n"
                    f"{format_order_summary(order)}\n"
                    f"{format_customer(order.user)}",
                    parse_mode="HTML",
                )
        except Exception:
            log.exception(
                "Could not send Zarinpal payment notification for order %s",
                order.id,
            )

        return web.Response(
            text="Payment successful! You can close this page and return to the bot.",
            content_type="text/html",
        )


def create_webapp(bot: Bot) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app.router.add_get(
        "/payment/zarinpal/callback",
        zarinpal_callback,
    )
    return app
