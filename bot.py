import os
import asyncio
import logging
import requests
import json
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# --- Настройки ---
logging.basicConfig(level=logging.INFO)
BOT_TOKEN = os.environ.get('BOT_TOKEN')
SITE_URL = "https://igornikolaev93.pythonanywhere.com"

# --- Инициализация ---
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# --- Состояния ---
class OrderStates(StatesGroup):
    choosing_shape = State()
    entering_address = State()
    entering_receiver = State()
    entering_notes = State()
    confirming = State()

# --- Корзина ---
user_carts = {}

# --- Клавиатуры ---
def main_menu_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🌹 Каталог", callback_data="catalog"),
                InlineKeyboardButton(text="🛒 Корзина", callback_data="view_cart")
            ],
            [
                InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders"),
                InlineKeyboardButton(text="ℹ️ Помощь", callback_data="help")
            ]
        ]
    )

def bouquet_keyboard(bouquets, page=0):
    keyboard = []
    start = page * 5
    end = min(start + 5, len(bouquets))

    for b in bouquets[start:end]:
        keyboard.append([
            InlineKeyboardButton(
                text=f"🌹 {b.get('name', 'Букет')} — {b.get('price', 0)} ₽",
                callback_data=f"view_bouquet_{b.get('id', 0)}"
            )
        ])

    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"catalog_page_{page-1}"))
    if end < len(bouquets):
        nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"catalog_page_{page+1}"))

    if nav_buttons:
        keyboard.append(nav_buttons)

    keyboard.append([InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def bouquet_detail_keyboard(bouquet_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ В корзину", callback_data=f"add_to_cart_{bouquet_id}"),
                InlineKeyboardButton(text="💳 Купить сейчас", callback_data=f"buy_now_{bouquet_id}")
            ],
            [InlineKeyboardButton(text="🔙 Назад в каталог", callback_data="catalog")]
        ]
    )

def shape_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Round", callback_data="shape_round"),
                InlineKeyboardButton(text="Cascade", callback_data="shape_cascade")
            ],
            [
                InlineKeyboardButton(text="Pageant", callback_data="shape_pageant"),
                InlineKeyboardButton(text="Hoop", callback_data="shape_hoop")
            ],
            [
                InlineKeyboardButton(text="Posy", callback_data="shape_posy")
            ],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="catalog")]
        ]
    )

def cart_keyboard(user_id):
    cart = user_carts.get(user_id, {})
    if not cart:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🌹 Перейти в каталог", callback_data="catalog")],
                [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_main")]
            ]
        )

    keyboard = []
    total = 0
    for bouquet_id, item in cart.items():
        subtotal = item['price'] * item['quantity']
        total += subtotal
        keyboard.append([
            InlineKeyboardButton(
                text=f"❌ {item['name']} x{item['quantity']} = {subtotal} ₽",
                callback_data=f"remove_from_cart_{bouquet_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(text=f"💰 Итого: {total} ₽", callback_data="total_price")
    ])
    keyboard.extend([
        [
            InlineKeyboardButton(text="✅ Оформить заказ", callback_data="checkout"),
            InlineKeyboardButton(text="🗑 Очистить", callback_data="clear_cart")
        ],
        [InlineKeyboardButton(text="🌹 Продолжить покупки", callback_data="catalog")],
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_main")]
    ])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def confirm_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Подтвердить заказ", callback_data="confirm_order"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_order")
            ]
        ]
    )

# --- Вспомогательные функции ---
def get_bouquets():
    try:
        url = f"{SITE_URL}/api/bouquets"
        print(f"🔄 Запрос к: {url}")
        response = requests.get(url, timeout=10)
        print(f"📡 Статус: {response.status_code}")
        if response.status_code == 200:
            return response.json()
        return []
    except Exception as e:
        print(f"❌ Ошибка API: {e}")
        return []

def get_bouquet(bouquet_id):
    bouquets = get_bouquets()
    return next((b for b in bouquets if b.get('id') == bouquet_id), None)

def get_user_orders(telegram_id):
    try:
        response = requests.get(f"{SITE_URL}/api/admin/orders", timeout=5)
        if response.status_code == 200:
            orders = response.json()
            return [o for o in orders if o.get('customer_telegram_id') == str(telegram_id)]
    except:
        pass
    return []

def create_order(order_data):
    try:
        response = requests.post(f"{SITE_URL}/api/order", json=order_data, timeout=10)
        if response.status_code == 200:
            return response.json()
    except:
        pass
    return None

# --- Команды ---
@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "🌸 Добро пожаловать в цветочный магазин!\n\n"
        "Здесь вы можете:\n"
        "• Выбрать красивый букет из каталога\n"
        "• Добавить в корзину и оформить заказ\n"
        "• Отслеживать статус заказа\n\n"
        "Выберите действие:",
        reply_markup=main_menu_keyboard()
    )

@dp.message(Command("help"))
async def help_command(message: types.Message):
    await message.answer(
        "📖 Помощь:\n\n"
        "1. 🌹 Каталог - посмотреть все букеты\n"
        "2. 🛒 Корзина - просмотр и оформление заказа\n"
        "3. 📦 Мои заказы - история заказов\n\n"
        "По всем вопросам: @flower_shop_support"
    )

# --- Каталог ---
@dp.callback_query(lambda c: c.data == "catalog")
async def show_catalog(callback_query: types.CallbackQuery):
    await callback_query.answer()

    loading_msg = await bot.send_message(
        callback_query.from_user.id,
        "⏳ Загрузка каталога..."
    )

    bouquets = get_bouquets()
    await loading_msg.delete()

    if not bouquets:
        await bot.send_message(
            callback_query.from_user.id,
            "😔 Каталог временно недоступен.\n\n"
            "Попробуйте позже.",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Попробовать снова", callback_data="catalog")],
                    [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_main")]
                ]
            )
        )
        return

    await bot.send_message(
        callback_query.from_user.id,
        f"🌹 Каталог букетов:\nВсего: {len(bouquets)}",
        reply_markup=bouquet_keyboard(bouquets, 0)
    )

@dp.callback_query(lambda c: c.data.startswith("catalog_page_"))
async def catalog_page(callback_query: types.CallbackQuery):
    await callback_query.answer()
    page = int(callback_query.data.split("_")[2])
    bouquets = get_bouquets()
    if not bouquets:
        await bot.send_message(
            callback_query.from_user.id,
            "😔 Каталог недоступен. Попробуйте позже."
        )
        return
    await bot.send_message(
        callback_query.from_user.id,
        f"🌹 Каталог (страница {page + 1}):",
        reply_markup=bouquet_keyboard(bouquets, page)
    )

@dp.callback_query(lambda c: c.data.startswith("view_bouquet_"))
async def view_bouquet(callback_query: types.CallbackQuery):
    await callback_query.answer()
    bouquet_id = int(callback_query.data.split("_")[2])
    bouquet = get_bouquet(bouquet_id)

    if not bouquet:
        await bot.send_message(
            callback_query.from_user.id,
            "😔 Букет не найден"
        )
        return

    flowers = "\n".join([f"🌸 {f}" for f in bouquet.get('flowers', [])])

    await bot.send_message(
        callback_query.from_user.id,
        f"🌹 <b>{bouquet.get('name', 'Букет')}</b>\n\n"
        f"📝 {bouquet.get('description', '')}\n"
        f"💰 <b>{bouquet.get('price', 0)} ₽</b>\n"
        f"🏷 Категория: {bouquet.get('category', 'Не указана')}\n\n"
        f"🌸 Цветы:\n{flowers or 'Не указаны'}\n\n"
        f"Добавьте в корзину или купите сейчас:",
        parse_mode="HTML",
        reply_markup=bouquet_detail_keyboard(bouquet_id)
    )

@dp.callback_query(lambda c: c.data.startswith("add_to_cart_"))
async def add_to_cart(callback_query: types.CallbackQuery):
    await callback_query.answer()
    user_id = callback_query.from_user.id
    bouquet_id = int(callback_query.data.split("_")[3])
    bouquet = get_bouquet(bouquet_id)

    if not bouquet:
        await bot.send_message(
            user_id,
            "😔 Букет не найден"
        )
        return

    if user_id not in user_carts:
        user_carts[user_id] = {}

    if str(bouquet_id) in user_carts[user_id]:
        user_carts[user_id][str(bouquet_id)]['quantity'] += 1
    else:
        user_carts[user_id][str(bouquet_id)] = {
            'name': bouquet['name'],
            'price': bouquet['price'],
            'quantity': 1
        }

    await bot.send_message(
        user_id,
        f"✅ <b>{bouquet['name']}</b> добавлен в корзину!",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🛒 Перейти в корзину", callback_data="view_cart")],
                [InlineKeyboardButton(text="🌹 Продолжить покупки", callback_data="catalog")]
            ]
        )
    )

@dp.callback_query(lambda c: c.data == "view_cart")
async def view_cart(callback_query: types.CallbackQuery):
    await callback_query.answer()
    user_id = callback_query.from_user.id
    await bot.send_message(
        user_id,
        "🛒 <b>Ваша корзина</b>",
        parse_mode="HTML",
        reply_markup=cart_keyboard(user_id)
    )

@dp.callback_query(lambda c: c.data.startswith("remove_from_cart_"))
async def remove_from_cart(callback_query: types.CallbackQuery):
    await callback_query.answer()
    user_id = callback_query.from_user.id
    bouquet_id = callback_query.data.split("_")[3]

    if user_id in user_carts and bouquet_id in user_carts[user_id]:
        del user_carts[user_id][bouquet_id]
        if not user_carts[user_id]:
            del user_carts[user_id]

    await bot.send_message(
        user_id,
        "✅ Товар удален из корзины",
        reply_markup=cart_keyboard(user_id)
    )

@dp.callback_query(lambda c: c.data == "clear_cart")
async def clear_cart(callback_query: types.CallbackQuery):
    await callback_query.answer()
    user_id = callback_query.from_user.id
    if user_id in user_carts:
        del user_carts[user_id]
    await bot.send_message(
        user_id,
        "🗑 Корзина очищена",
        reply_markup=main_menu_keyboard()
    )

@dp.callback_query(lambda c: c.data == "checkout")
async def checkout(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.answer()
    user_id = callback_query.from_user.id

    if user_id not in user_carts or not user_carts[user_id]:
        await bot.send_message(
            user_id,
            "🛒 Корзина пуста. Выберите букет в каталоге."
        )
        return

    total = sum(item['price'] * item['quantity'] for item in user_carts[user_id].values())
    await state.update_data(total=total)

    await bot.send_message(
        user_id,
        f"📋 Оформление заказа\n\n💰 Итого: {total} ₽\n\nВыберите форму букета:",
        reply_markup=shape_keyboard()
    )
    await state.set_state(OrderStates.choosing_shape)

@dp.callback_query(lambda c: c.data.startswith("shape_"), StateFilter(OrderStates.choosing_shape))
async def select_shape(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.answer()
    shape = callback_query.data.split("_")[1]
    await state.update_data(shape=shape)
    await bot.send_message(
        callback_query.from_user.id,
        "📍 Введите адрес доставки:"
    )
    await state.set_state(OrderStates.entering_address)

@dp.message(StateFilter(OrderStates.entering_address))
async def enter_address(message: types.Message, state: FSMContext):
    await state.update_data(address=message.text)
    await bot.send_message(
        message.chat.id,
        "👤 Введите имя получателя:"
    )
    await state.set_state(OrderStates.entering_receiver)

@dp.message(StateFilter(OrderStates.entering_receiver))
async def enter_receiver(message: types.Message, state: FSMContext):
    await state.update_data(receiver=message.text)
    await bot.send_message(
        message.chat.id,
        "📝 Добавьте пожелания (или 'пропустить'):"
    )
    await state.set_state(OrderStates.entering_notes)

@dp.message(StateFilter(OrderStates.entering_notes))
async def enter_notes(message: types.Message, state: FSMContext):
    notes = message.text if message.text.lower() != 'пропустить' else ''
    await state.update_data(notes=notes)

    data = await state.get_data()
    user_id = message.from_user.id
    cart_items = user_carts.get(user_id, {})

    items_summary = "\n".join([
        f"• {item['name']} x{item['quantity']} = {item['price'] * item['quantity']} ₽"
        for item in cart_items.values()
    ])

    await bot.send_message(
        message.chat.id,
        f"📋 <b>Подтверждение заказа</b>\n\n"
        f"{items_summary}\n"
        f"📍 Адрес: {data.get('address')}\n"
        f"👤 Получатель: {data.get('receiver')}\n"
        f"📝 Пожелания: {notes or 'Нет'}\n"
        f"💰 Итого: {data.get('total')} ₽\n\n"
        f"Подтверждаете?",
        parse_mode="HTML",
        reply_markup=confirm_keyboard()
    )
    await state.set_state(OrderStates.confirming)

@dp.callback_query(lambda c: c.data == "confirm_order", StateFilter(OrderStates.confirming))
async def confirm_order(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.answer()
    data = await state.get_data()
    user_id = callback_query.from_user.id

    order_data = {
        'full_name': callback_query.from_user.full_name,
        'phone': callback_query.from_user.username or 'Не указан',
        'email': f"{callback_query.from_user.id}@telegram.user",
        'telegram_id': str(callback_query.from_user.id),
        'bouquet_id': None,
        'bouquet_shape': data.get('shape', 'round'),
        'selected_flowers': {},
        'total_price': data.get('total', 0),
        'address': data.get('address'),
        'receiver_name': data.get('receiver'),
        'notes': data.get('notes', ''),
        'video_message': ''
    }

    result = create_order(order_data)

    if result and result.get('success'):
        if user_id in user_carts:
            del user_carts[user_id]

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(
                    text="💳 Перейти к оплате",
                    url=result.get('payment_url', f"{SITE_URL}/payment/success/{result['order_id']}")
                )],
                [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_main")]
            ]
        )

        await bot.send_message(
            user_id,
            f"✅ <b>Заказ создан!</b>\n"
            f"📦 Номер: {result['order_number']}\n"
            f"💰 Сумма: {data.get('total')} ₽\n\n"
            f"Нажмите кнопку для оплаты:",
            parse_mode="HTML",
            reply_markup=keyboard
        )
    else:
        await bot.send_message(
            user_id,
            "❌ Ошибка при создании заказа. Попробуйте позже."
        )

    await state.clear()

@dp.callback_query(lambda c: c.data == "cancel_order", StateFilter(OrderStates.confirming))
async def cancel_order(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.answer()
    await state.clear()
    await bot.send_message(
        callback_query.from_user.id,
        "❌ Заказ отменен.",
        reply_markup=main_menu_keyboard()
    )

@dp.callback_query(lambda c: c.data == "my_orders")
async def my_orders(callback_query: types.CallbackQuery):
    await callback_query.answer()
    user_id = callback_query.from_user.id

    orders = get_user_orders(user_id)

    if not orders:
        await bot.send_message(
            user_id,
            "📦 У вас пока нет заказов.\n\n🌹 Выберите букет в каталоге!",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🌹 Перейти в каталог", callback_data="catalog")],
                    [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_main")]
                ]
            )
        )
        return

    message = "📦 <b>Ваши заказы:</b>\n\n"
    for order in orders[-5:]:
        status_emoji = {
            'new': '🆕', 'processing': '⚙️', 'delivery': '🚚',
            'completed': '✅', 'cancelled': '❌'
        }.get(order.get('status', 'new'), '📦')

        status_text = {
            'new': 'Новый', 'processing': 'В обработке',
            'delivery': 'Доставляется', 'completed': 'Выполнен',
            'cancelled': 'Отменен'
        }.get(order.get('status', 'new'), order.get('status', 'Новый'))

        message += f"{status_emoji} <b>Заказ #{order['order_number']}</b>\n"
        message += f"  Статус: {status_text}\n"
        message += f"  Сумма: {order.get('total_price', 0)} ₽\n"
        message += f"  Дата: {order.get('created_at', '').split('T')[0]}\n\n"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🌹 Перейти в каталог", callback_data="catalog")],
            [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_main")]
        ]
    )

    await bot.send_message(
        user_id,
        message,
        parse_mode="HTML",
        reply_markup=keyboard
    )

# --- Навигация ---
@dp.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.answer()
    await state.clear()
    await bot.send_message(
        callback_query.from_user.id,
        "🔙 Главное меню:",
        reply_markup=main_menu_keyboard()
    )

# --- Исправленный обработчик ошибок для aiogram v3 ---
@dp.errors()
async def errors_handler(event: types.ErrorEvent):
    """Глобальный обработчик ошибок"""
    logging.error(f"❌ Ошибка бота: {event.exception}")
    try:
        # Пробуем найти чат из обновления
        if event.update and hasattr(event.update, 'message') and event.update.message:
            await bot.send_message(
                event.update.message.chat.id,
                "❌ Произошла ошибка. Попробуйте позже или используйте /start для перезапуска."
            )
        elif event.update and hasattr(event.update, 'callback_query') and event.update.callback_query:
            await bot.send_message(
                event.update.callback_query.from_user.id,
                "❌ Произошла ошибка. Попробуйте позже или используйте /start для перезапуска."
            )
    except:
        pass
    return True

# --- Запуск ---
async def main():
    print("🌸 Бот запущен на Replit!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())