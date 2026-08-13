from aiogram.fsm.state import State, StatesGroup


class Registration(StatesGroup):
    waiting_for_contact = State()


class Search(StatesGroup):
    waiting_for_query = State()


class Checkout(StatesGroup):
    waiting_for_address = State()
    waiting_for_discount_code = State()
    choosing_payment = State()


class ProfileEdit(StatesGroup):
    waiting_for_address = State()
    waiting_for_phone = State()


class AdminCategory(StatesGroup):
    entering_name = State()


class AdminProduct(StatesGroup):
    choosing_category = State()
    entering_title = State()
    entering_description = State()
    entering_price = State()
    entering_discount = State()
    entering_stock = State()
    entering_image = State()
    editing_value = State()


class AdminBroadcast(StatesGroup):
    entering_message = State()
    confirm = State()


class AdminDiscount(StatesGroup):
    entering_code = State()
    entering_percent = State()
    entering_limit = State()
