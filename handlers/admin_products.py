from decimal import Decimal, InvalidOperation
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from database import crud
from keyboards.admin_kb import (
    admin_back_kb,
    admin_categories_kb,
    admin_pick_category_kb,
    admin_product_detail_kb,
    admin_products_list_kb,
)
from utils.filters import IsAdmin
from utils.formatting import format_product_card
from utils.states import AdminCategory, AdminProduct

router = Router(name="admin_products")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


# ------------------------------------------------------------- Categories --

@router.callback_query(F.data == "admin:categories")
async def list_categories(
    callback: CallbackQuery,
    session: AsyncSession,
):
    categories = await crud.get_categories(session)
    await callback.message.edit_text(
        "🗂 <b>Categories</b>\n"
        "A category can only be deleted when it has no products.",
        parse_mode="HTML",
        reply_markup=admin_categories_kb(categories),
    )
    await callback.answer()


@router.callback_query(F.data == "admin_cat_add")
async def prompt_new_category(
    callback: CallbackQuery,
    state: FSMContext,
):
    await callback.message.edit_text(
        "Type the name of the new category:"
    )
    await state.set_state(AdminCategory.entering_name)
    await callback.answer()


@router.message(AdminCategory.entering_name, F.text)
async def save_new_category(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    name = message.text.strip()
    if not name:
        await message.answer("Category name cannot be empty.")
        return

    try:
        await crud.create_category(session, name)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.clear()
    categories = await crud.get_categories(session)
    await message.answer(
        f"✅ Category “{escape(name)}” created.",
        reply_markup=admin_categories_kb(categories),
    )


@router.message(AdminCategory.entering_name)
async def invalid_category_name(message: Message):
    await message.answer("Please send the category name as text.")


@router.callback_query(F.data.startswith("admin_cat_delete:"))
async def delete_category(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        category_id = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer("Invalid request.", show_alert=True)
        return

    deleted = await crud.delete_category(session, category_id)
    if not deleted:
        await callback.answer(
            "This category has products or does not exist.",
            show_alert=True,
        )
        return

    categories = await crud.get_categories(session)
    await callback.message.edit_text(
        "🗂 <b>Categories</b>",
        parse_mode="HTML",
        reply_markup=admin_categories_kb(categories),
    )
    await callback.answer("Deleted.")


# ---------------------------------------------------------------- Listing --

@router.callback_query(F.data == "admin:products")
async def list_products(
    callback: CallbackQuery,
    session: AsyncSession,
):
    products = await crud.get_all_products(session)
    await callback.message.edit_text(
        "📦 <b>Products</b>",
        parse_mode="HTML",
        reply_markup=admin_products_list_kb(products, 0),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_prod_list:"))
async def list_products_page(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        page = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer("Invalid page.", show_alert=True)
        return

    products = await crud.get_all_products(session)
    await callback.message.edit_text(
        "📦 <b>Products</b>",
        parse_mode="HTML",
        reply_markup=admin_products_list_kb(products, page),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_prod_view:"))
async def view_product(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, product_id_raw, page_raw = callback.data.split(":")
        product_id = int(product_id_raw)
        page = int(page_raw)
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    product = await crud.get_product(session, product_id)
    if not product:
        await callback.answer(
            "Product not found.",
            show_alert=True,
        )
        return

    text = (
        format_product_card(product)
        + f"\n\nCategory: {escape(product.category.name)}"
    )
    kb = admin_product_detail_kb(product, page)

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


@router.callback_query(F.data.startswith("admin_prod_toggle_active:"))
async def toggle_active(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, product_id_raw, page_raw = callback.data.split(":")
        product_id = int(product_id_raw)
        page = int(page_raw)
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    product = await crud.get_product(session, product_id)
    if not product:
        await callback.answer(
            "Product not found.",
            show_alert=True,
        )
        return

    await crud.update_product(
        session,
        product.id,
        is_active=not product.is_active,
    )
    await view_product_refresh(
        callback,
        session,
        product_id,
        page,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_prod_toggle_featured:"))
async def toggle_featured(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, product_id_raw, page_raw = callback.data.split(":")
        product_id = int(product_id_raw)
        page = int(page_raw)
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    product = await crud.get_product(session, product_id)
    if not product:
        await callback.answer(
            "Product not found.",
            show_alert=True,
        )
        return

    await crud.update_product(
        session,
        product.id,
        is_featured=not product.is_featured,
    )
    await view_product_refresh(
        callback,
        session,
        product_id,
        page,
    )
    await callback.answer()


async def view_product_refresh(
    callback: CallbackQuery,
    session: AsyncSession,
    product_id: int,
    page: int,
) -> None:
    product = await crud.get_product(session, product_id)
    if not product:
        return

    text = (
        format_product_card(product)
        + f"\n\nCategory: {escape(product.category.name)}"
    )
    kb = admin_product_detail_kb(product, page)

    if callback.message.photo:
        await callback.message.edit_caption(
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


@router.callback_query(F.data.startswith("admin_prod_delete:"))
async def delete_product(
    callback: CallbackQuery,
    session: AsyncSession,
):
    try:
        _, product_id_raw, page_raw = callback.data.split(":")
        product_id = int(product_id_raw)
        page = int(page_raw)
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    deleted = await crud.delete_product(session, product_id)
    if not deleted:
        await callback.answer(
            "Product not found.",
            show_alert=True,
        )
        return

    products = await crud.get_all_products(session)
    if callback.message.photo:
        await callback.message.delete()
        await callback.message.answer(
            "🗑 Product archived.\n\n📦 <b>Products</b>",
            parse_mode="HTML",
            reply_markup=admin_products_list_kb(products, page),
        )
    else:
        await callback.message.edit_text(
            "🗑 Product archived.\n\n📦 <b>Products</b>",
            parse_mode="HTML",
            reply_markup=admin_products_list_kb(products, page),
        )
    await callback.answer("Archived.")


# ---------------------------------------------------------- Add a product --

@router.callback_query(F.data == "admin_prod_add")
async def start_add_product(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    categories = await crud.get_categories(session)
    if not categories:
        await callback.answer(
            "Create a category first.",
            show_alert=True,
        )
        return

    await callback.message.edit_text(
        "Choose a category for the new product:",
        reply_markup=admin_pick_category_kb(categories),
    )
    await state.set_state(AdminProduct.choosing_category)
    await callback.answer()


@router.callback_query(
    AdminProduct.choosing_category,
    F.data.startswith("admin_cat_pick:"),
)
async def pick_category(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
):
    try:
        category_id = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer("Invalid category.", show_alert=True)
        return

    if not await crud.get_category(session, category_id):
        await callback.answer(
            "Category not found.",
            show_alert=True,
        )
        return

    await state.update_data(category_id=category_id)
    await callback.message.edit_text("Product title:")
    await state.set_state(AdminProduct.entering_title)
    await callback.answer()


@router.message(AdminProduct.entering_title, F.text)
async def enter_title(
    message: Message,
    state: FSMContext,
):
    title = message.text.strip()
    if not title or len(title) > 255:
        await message.answer(
            "Title must contain between 1 and 255 characters."
        )
        return

    await state.update_data(title=title)
    await message.answer(
        "Description (or send “-” to skip):"
    )
    await state.set_state(AdminProduct.entering_description)


@router.message(AdminProduct.entering_title)
async def invalid_title(message: Message):
    await message.answer("Please send the product title as text.")


@router.message(AdminProduct.entering_description, F.text)
async def enter_description(
    message: Message,
    state: FSMContext,
):
    description = "" if message.text.strip() == "-" else message.text.strip()
    if len(description) > 4000:
        await message.answer("Description is too long. Keep it under 4000 characters.")
        return

    await state.update_data(description=description)
    await message.answer(
        "Price (numbers only, e.g. 19.99):"
    )
    await state.set_state(AdminProduct.entering_price)


@router.message(AdminProduct.entering_description)
async def invalid_description(message: Message):
    await message.answer("Please send the description as text.")


@router.message(AdminProduct.entering_price, F.text)
async def enter_price(
    message: Message,
    state: FSMContext,
):
    try:
        price = Decimal(message.text.strip())
        if price <= 0 or price.as_tuple().exponent < -2:
            raise InvalidOperation
    except InvalidOperation:
        await message.answer(
            "Invalid price. Use a positive number with at most 2 decimal places, e.g. 19.99."
        )
        return

    await state.update_data(price=str(price.quantize(Decimal("0.01"))))
    await message.answer(
        "Discount percent, 0-100 (send 0 for no discount):"
    )
    await state.set_state(AdminProduct.entering_discount)


@router.message(AdminProduct.entering_price)
async def invalid_price(message: Message):
    await message.answer("Please send the price as a number.")


@router.message(AdminProduct.entering_discount, F.text)
async def enter_discount(
    message: Message,
    state: FSMContext,
):
    try:
        discount = int(message.text.strip())
        if not 0 <= discount <= 100:
            raise ValueError
    except ValueError:
        await message.answer(
            "Enter a whole number between 0 and 100:"
        )
        return

    await state.update_data(discount_percent=discount)
    await message.answer("Stock quantity (whole number):")
    await state.set_state(AdminProduct.entering_stock)


@router.message(AdminProduct.entering_discount)
async def invalid_discount(message: Message):
    await message.answer("Please send a whole number from 0 to 100.")


@router.message(AdminProduct.entering_stock, F.text)
async def enter_stock(
    message: Message,
    state: FSMContext,
):
    try:
        stock = int(message.text.strip())
        if stock < 0:
            raise ValueError
    except ValueError:
        await message.answer("Enter a valid whole number for stock:")
        return

    await state.update_data(stock=stock)
    await message.answer(
        "Send a product photo now, or “-” to skip:"
    )
    await state.set_state(AdminProduct.entering_image)


@router.message(AdminProduct.entering_stock)
async def invalid_stock(message: Message):
    await message.answer("Please send the stock as a whole number.")


@router.message(AdminProduct.entering_image, F.photo)
async def enter_image(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    await _finish_add_product(
        message,
        state,
        session,
        message.photo[-1].file_id,
    )


@router.message(AdminProduct.entering_image, F.text)
async def enter_image_skip(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    if message.text.strip() != "-":
        await message.answer(
            "Please send a photo, or type “-” to skip:"
        )
        return

    await _finish_add_product(
        message,
        state,
        session,
        None,
    )


@router.message(AdminProduct.entering_image)
async def invalid_image(message: Message):
    await message.answer("Please send a photo or type '-'.")


async def _finish_add_product(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    image_file_id: str | None,
) -> None:
    data = await state.get_data()

    try:
        product = await crud.create_product(
            session,
            category_id=data["category_id"],
            title=data["title"],
            description=data.get("description", ""),
            price=Decimal(data["price"]),
            discount_percent=data.get("discount_percent", 0),
            stock=data.get("stock", 0),
            image_file_id=image_file_id,
        )
    except Exception:
        await session.rollback()
        await message.answer(
            "Could not create the product. Please try again."
        )
        return

    await state.clear()
    await message.answer(
        f"✅ Product “{escape(product.title)}” created!",
        reply_markup=admin_back_kb(),
    )


# --------------------------------------------------------- Edit a product --

_FIELD_PROMPTS = {
    "title": "New title:",
    "description": "New description:",
    "price": "New price (e.g. 19.99):",
    "discount_percent": "New discount percent (0-100):",
    "stock": "New stock quantity:",
    "image_file_id": "Send the new product photo:",
}
_ALLOWED_FIELDS = set(_FIELD_PROMPTS)


@router.callback_query(F.data.startswith("admin_prod_edit:"))
async def start_edit_field(
    callback: CallbackQuery,
    state: FSMContext,
):
    try:
        _, product_id_raw, field = callback.data.split(":")
        product_id = int(product_id_raw)
    except ValueError:
        await callback.answer("Invalid request.", show_alert=True)
        return

    if field not in _ALLOWED_FIELDS:
        await callback.answer("Invalid field.", show_alert=True)
        return

    await state.update_data(
        product_id=product_id,
        field=field,
    )
    await state.set_state(AdminProduct.editing_value)
    await callback.message.answer(_FIELD_PROMPTS[field])
    await callback.answer()


@router.message(AdminProduct.editing_value, F.photo)
async def save_edit_photo(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    data = await state.get_data()
    if data.get("field") != "image_file_id":
        await message.answer(
            "Please send text for this field, not a photo."
        )
        return

    product = await crud.update_product(
        session,
        data["product_id"],
        image_file_id=message.photo[-1].file_id,
    )
    if not product:
        await message.answer("Product not found.")
        await state.clear()
        return

    await state.clear()
    await message.answer(
        "✅ Photo updated.",
        reply_markup=admin_back_kb(),
    )


@router.message(AdminProduct.editing_value, F.text)
async def save_edit_value(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
):
    data = await state.get_data()
    field = data.get("field")
    if field not in _ALLOWED_FIELDS:
        await state.clear()
        await message.answer("Invalid edit session.")
        return

    raw = message.text.strip()

    try:
        if field == "price":
            value = Decimal(raw)
            if value <= 0 or value.as_tuple().exponent < -2:
                raise ValueError
            value = value.quantize(Decimal("0.01"))

        elif field == "discount_percent":
            value = int(raw)
            if not 0 <= value <= 100:
                raise ValueError

        elif field == "stock":
            value = int(raw)
            if value < 0:
                raise ValueError

        elif field == "title":
            if not 1 <= len(raw) <= 255:
                raise ValueError
            value = raw

        elif field == "description":
            if len(raw) > 4000:
                raise ValueError
            value = raw

        elif field == "image_file_id":
            await message.answer("Please send a photo, not text.")
            return

        else:
            raise ValueError

    except (InvalidOperation, ValueError):
        await message.answer("That value doesn't look right. Please try again:")
        return

    try:
        product = await crud.update_product(
            session,
            data["product_id"],
            **{field: value},
        )
    except Exception:
        await session.rollback()
        await message.answer("Could not update the product. Try again.")
        return

    await state.clear()
    await message.answer(
        "✅ Updated." if product else "Product not found.",
        reply_markup=admin_back_kb(),
    )


@router.message(AdminProduct.editing_value)
async def invalid_edit_input(message: Message):
    await message.answer("Please send the requested value in the correct format.")
