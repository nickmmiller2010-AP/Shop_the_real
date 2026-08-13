from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from keyboards.user_kb import (
    categories_kb,
    featured_products_kb,
    product_detail_kb,
    products_list_kb,
    search_product_detail_kb,
    search_results_kb,
)
from utils.formatting import format_product_card
from utils.states import Search

router = Router(name="shop")


@router.callback_query(F.data == "menu:main")
async def main_menu(callback: CallbackQuery):
    from keyboards.user_kb import main_menu_kb

    await callback.message.edit_text(
        "🛍 <b>Shop</b>\nChoose an option:",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:catalog")
async def show_categories(callback: CallbackQuery, session: AsyncSession):
    categories = await crud.get_categories(session)
    if not categories:
        await callback.answer(
            "No categories yet — check back soon!",
            show_alert=True,
        )
        return
    await callback.message.edit_text(
        "🛍 Choose a category:",
        reply_markup=categories_kb(categories),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:featured")
async def show_featured(callback: CallbackQuery, session: AsyncSession):
    products = await crud.get_featured_products(session)
    if not products:
        await callback.answer(
            "There are no featured products right now.",
            show_alert=True,
        )
        return

    await callback.message.edit_text(
        "⭐ <b>Featured products</b>",
        parse_mode="HTML",
        reply_markup=featured_products_kb(products),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cat:"))
async def show_category_products(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, category_id_raw, page_raw = callback.data.split(":")
        category_id, page = int(category_id_raw), int(page_raw)
    except (ValueError, AttributeError):
        await callback.answer("Invalid request.", show_alert=True)
        return

    category = await crud.get_category(session, category_id)
    if not category:
        await callback.answer("Category not found.", show_alert=True)
        return

    products = await crud.get_products_by_category(session, category_id)
    if not products:
        await callback.answer(
            "No active products in this category.",
            show_alert=True,
        )
        return

    await callback.message.edit_text(
        f"🗂 <b>{escape(category.name)}</b>\nSelect a product:",
        reply_markup=products_list_kb(products, category_id, page),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("prod:"))
async def show_product_detail(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, product_id_raw, category_id_raw, page_raw = callback.data.split(":")
        product_id = int(product_id_raw)
        category_id = int(category_id_raw)
        page = int(page_raw)
    except (ValueError, AttributeError):
        await callback.answer("Invalid request.", show_alert=True)
        return

    product = await crud.get_product(session, product_id)
    if not product or not product.is_active:
        await callback.answer(
            "This product is no longer available.",
            show_alert=True,
        )
        return

    text = format_product_card(product)
    kb = product_detail_kb(product, category_id, page)

    if product.image_file_id:
        await callback.message.delete()
        await callback.message.answer_photo(
            product.image_file_id,
            caption=text,
            reply_markup=kb,
            parse_mode="HTML",
        )
    else:
        await callback.message.edit_text(
            text,
            reply_markup=kb,
            parse_mode="HTML",
        )
    await callback.answer()


@router.callback_query(F.data == "menu:search")
async def start_search(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "🔍 Type a product name (or part of it) to search for:"
    )
    await state.set_state(Search.waiting_for_query)
    await callback.answer()


@router.message(Search.waiting_for_query, F.text)
async def process_search(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    query = message.text.strip()
    if not query:
        await message.answer("Please type a search term.")
        return

    await state.clear()
    products = await crud.search_products(session, query)
    if not products:
        await message.answer(
            "No products matched your search.",
        )
        return

    await message.answer(
        f"🔍 Results for “{escape(query)}”:",
        reply_markup=search_results_kb(products),
    )


@router.message(Search.waiting_for_query)
async def invalid_search_input(message: Message):
    await message.answer("Please send the product name as text.")


@router.callback_query(F.data.startswith("sprod:"))
async def show_search_product_detail(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        product_id = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer("Invalid request.", show_alert=True)
        return

    product = await crud.get_product(session, product_id)
    if not product or not product.is_active:
        await callback.answer(
            "This product is no longer available.",
            show_alert=True,
        )
        return

    text = format_product_card(product)
    kb = search_product_detail_kb(product)

    if product.image_file_id:
        await callback.message.delete()
        await callback.message.answer_photo(
            product.image_file_id,
            caption=text,
            reply_markup=kb,
            parse_mode="HTML",
        )
    else:
        await callback.message.edit_text(
            text,
            reply_markup=kb,
            parse_mode="HTML",
        )
    await callback.answer()
