import telebot
import sqlite3
import datetime
import logging
import random
import threading
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton



# Токен бота (замени на свой)
TOKEN = "7748572221:AAHB9SoKtbNsLMwhGztplhAtxYTtTuy2yFQ"

# Ссылка на чат
CHAT_LINK = "https://t.me/+lbx2W5kyzixjYmQ6"

# ID администраторов (укажи свой Telegram ID)
ADMINS = {1409097336, 1616201746, 1388388907, 1610800338}  # Замените на реальные ID

bot = telebot.TeleBot(TOKEN)

conn = sqlite3.connect("users.db", check_same_thread=False)
cursor = conn.cursor()

# Создание таблиц, если их нет
cursor.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    user_id INTEGER UNIQUE,
                    username TEXT UNIQUE, 
                    referrer_id INTEGER,
                    approved INTEGER DEFAULT 0,
                    completed_leads INTEGER DEFAULT 0,
                    is_active INTEGER DEFAULT 0,
                    role TEXT DEFAULT "Воркер", 
                    payout_percent INTEGER DEFAULT 70, 
                    total_profit INTEGER DEFAULT 0, 
                    payout_method TEXT DEFAULT "Не выбран",
                    message TEXT, 
                    bank_details TEXT DEFAULT NULL)''')
conn.commit()


cursor.execute('''CREATE TABLE IF NOT EXISTS payout_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    user_id INTEGER, 
                    message TEXT, 
                    timestamp TEXT, 
                    content_type TEXT DEFAULT 'text', 
                    file_id TEXT DEFAULT NULL)''')
conn.commit()

cursor.execute('''CREATE TABLE IF NOT EXISTS leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    username TEXT UNIQUE)''')
conn.commit()

cursor.execute('''CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    admin_username TEXT, 
                    action TEXT, 
                    timestamp TEXT)''')

conn.commit()

# Проверка и создание таблицы links, если её нет
cursor.execute('''CREATE TABLE IF NOT EXISTS links (
                    name TEXT PRIMARY KEY,
                    url TEXT NOT NULL
                )''')
conn.commit()



# Создание таблицы доказательств
cursor.execute('''CREATE TABLE IF NOT EXISTS proofs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    worker_id INTEGER,
                    worker_username TEXT,
                    lead_username TEXT,
                    bank TEXT DEFAULT NULL,
                    proof_1 TEXT DEFAULT NULL,
                    proof_2 TEXT DEFAULT NULL,
                    proof_3 TEXT DEFAULT NULL,
                    lead_code TEXT DEFAULT NULL,
                    status TEXT DEFAULT "В процессе",
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )''')
conn.commit()

# Словарь для хранения сообщений пользователей
user_messages = {}




logging.basicConfig(level=logging.DEBUG)

# Основное меню админа
admin_keyboard = ReplyKeyboardMarkup(resize_keyboard=True)
admin_keyboard.add("📋 Список пользователей", "➕ Добавить пользователя", "📤 Отправить выплату")
admin_keyboard.add( "🔍 Просмотр доков", "🔗 Ссылки")

# Основное меню юзера
user_keyboard = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
user_keyboard.add("👤 Мой профиль", "💸 Выплаты", "🔗 Активные ссылки")
user_keyboard.add("🚀 Ворк панель", "👥 Рефералы")

work_panel_keyboard = ReplyKeyboardMarkup(resize_keyboard=True)
work_panel_keyboard.add("🔍 Поиск лида", "📸 Док-ва")
work_panel_keyboard.add("⬅️ Назад", "📋 Мои лиды")

@bot.message_handler(func=lambda message: message.text == "👥 Рефералы")
def show_referral_link(message):
    user_id = message.from_user.id
    referral_link = f"https://t.me/{bot.get_me().username}?start=ref{user_id}"
    bot.send_message(message.chat.id, f"🔗 Ваша реферальная ссылка:\n{referral_link}\n\nПриглашайте друзей и следите за их активностью!")


@bot.message_handler(func=lambda message: message.text == "🔗 Ссылки" and message.from_user.id == 1409097336)
def admin_links_panel(message):
    """Меню управления ссылками для админа"""
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("➕ Добавить/Обновить ссылку", callback_data="add_link"))
    markup.add(InlineKeyboardButton("📋 Просмотреть ссылки", callback_data="view_links"))

    bot.send_message(message.chat.id, "🔗 Управление ссылками:", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "add_link")
def request_link_name(call):
    """Запрос имени ссылки"""
    bot.send_message(call.message.chat.id, "✏️ Введите название ссылки:")
    bot.register_next_step_handler(call.message, request_link_url)

def request_link_url(message):
    """Запрос самой ссылки"""
    link_name = message.text.strip()

    if not link_name:
        bot.send_message(message.chat.id, "⚠️ Название ссылки не может быть пустым.")
        return

    bot.send_message(message.chat.id, "🔗 Теперь отправьте саму ссылку:")
    bot.register_next_step_handler(message, lambda msg: save_link(msg, link_name))

def save_link(message, link_name):
    """Сохранение ссылки в БД"""
    link_url = message.text.strip()

    if not link_url.startswith("http"):
        bot.send_message(message.chat.id, "⚠️ Это не похоже на ссылку. Отправьте ссылку, которая начинается с http:// или https://")
        return

    cursor.execute("INSERT INTO links (name, url) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET url = ?",
                   (link_name, link_url, link_url))
    conn.commit()

    bot.send_message(message.chat.id, "✅ Ссылка успешно добавлена/обновлена!")

    # Отправляем обновлённые ссылки всем пользователям
    update_user_links()


@bot.callback_query_handler(func=lambda call: call.data == "view_links")
def view_links(call):
    """Отображение всех ссылок"""
    cursor.execute("SELECT name, url FROM links")
    links = cursor.fetchall()

    if not links:
        bot.send_message(call.message.chat.id, "❌ Пока нет добавленных ссылок.")
        return

    text = "🔗 **Активные ссылки:**\n\n"
    for name, url in links:
        text += f"🔹 **[{name}]({url})**\n"

    bot.send_message(call.message.chat.id, text, parse_mode="Markdown")


@bot.message_handler(func=lambda message: message.text == "🔗 Активные ссылки")
def user_links(message):
    """Отправка юзеру всех ссылок"""
    cursor.execute("SELECT name, url FROM links")
    links = cursor.fetchall()

    if not links:
        bot.send_message(message.chat.id, "❌ Пока нет активных ссылок.")
        return

    text = "🔗 **Активные ссылки:**\n\n"
    for name, url in links:
        text += f"🔹 **[{name}]({url})**\n"

    bot.send_message(message.chat.id, text, parse_mode="Markdown")


def update_user_links():
    """Обновление ссылок у всех пользователей"""
    cursor.execute("SELECT name, url FROM links")
    links = cursor.fetchall()

    if not links:
        text = "❌ Пока нет активных ссылок."
    else:
        text = "🔗 **Активные ссылки:**\n\n"
        for name, url in links:
            text += f"🔹 **[{name}]({url})**\n"

    # Получаем всех пользователей
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()

    for user in users:
        try:
            bot.send_message(user[0], text, parse_mode="Markdown")
        except Exception:
            pass  # Если юзер заблокировал бота, игнорируем



@bot.message_handler(func=lambda message: message.text == "📜 Мои рефералы")
def show_referrals(message):
    user_id = message.from_user.id
    cursor.execute("SELECT id FROM users WHERE referrer_id = ?", (user_id,))
    referrals = cursor.fetchall()

    if referrals:
        referral_list = "\n".join([f"- @{bot.get_chat(ref[0]).username}" for ref in referrals])
        bot.send_message(message.chat.id, f"👥 Ваши рефералы:\n{referral_list}")
    else:
        bot.send_message(message.chat.id, "❌ У вас пока нет рефералов.")

# Обработчик кнопки "Ворк панель"
@bot.message_handler(func=lambda message: message.text == "🚀 Ворк панель")
def work_panel(message):
    bot.send_message(message.chat.id, "🔹 Ворк панель:", reply_markup=work_panel_keyboard)

# 🛠 Обработчик "Назад"
@bot.message_handler(func=lambda message: message.text == "⬅️ Назад")
def back_to_main(message):
    bot.send_message(message.chat.id, "🔙 Главное меню", reply_markup=user_keyboard)


# Кнопка выбора метода выплат для воркера
payout_keyboard = InlineKeyboardMarkup()
payout_keyboard.add(InlineKeyboardButton("💳 Криптобот", callback_data="payout_cryptobot"))
payout_keyboard.add(InlineKeyboardButton("🏦 Карта любого банка", callback_data="payout_card"))

@bot.message_handler(commands=['start'])
def start_command(message):
    user_id = message.from_user.id
    username = message.from_user.username
    args = message.text.split()

    referrer_id = None
    if len(args) > 1 and args[1].startswith("ref"):
        try:
            referrer_id = int(args[1][3:])  # Убираем "ref" и получаем ID
        except ValueError:
            pass

    cursor.execute("SELECT user_id, is_active, referrer_id FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    if not user:
        cursor.execute("INSERT INTO users (user_id, username, role, referrer_id, is_active) VALUES (?, ?, ?, ?, ?)", 
                       (user_id, username, "Воркер", referrer_id, 0))  # is_active = 0 - ожидает активации
        conn.commit()

        bot.send_message(message.chat.id, "✅ Вы успешно зарегистрированы! Ожидайте подтверждения от админа.")
        if referrer_id:
            bot.send_message(referrer_id, f"🎉 Новый реферал зарегистрировался по вашей ссылке: @{username}!")

        for admin_id in ADMINS:
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton("✅ Подтвердить", callback_data=f"approve_user_{user_id}"))
            bot.send_message(admin_id, f"🔔 Новый запрос на доступ: @{username}", reply_markup=markup)

        bot.send_message(message.chat.id, f"📢 Для получения доступа вступите в наш чат: {CHAT_LINK}")

    else:
        if user[1] == 0:
            bot.send_message(message.chat.id, "⏳ Ожидайте подтверждения от админа. Пока что вступите в чат:")
            bot.send_message(message.chat.id, f"📢 Чат для вступления: {CHAT_LINK}")
        else:
            bot.send_message(message.chat.id, "🔹 Вы уже зарегистрированы и имеете доступ!", reply_markup=user_keyboard)


# Команда /admin
@bot.message_handler(commands=["admin"])
def admin_cmd(message):
    if message.from_user.id in ADMINS:
        msg = bot.send_message(message.chat.id, "🔹 Админ-панель:", reply_markup=admin_keyboard)
        user_messages[message.chat.id] = msg.message_id
    else:
        msg = bot.send_message(message.chat.id, "❌ У вас нет доступа!")
        user_messages[message.chat.id] = msg.message_id

# Вывод списка пользователей
@bot.message_handler(func=lambda message: message.text == "📋 Список пользователей")
def list_users(message):
    if message.from_user.id in ADMINS:
        cursor.execute("SELECT username, role FROM users")
        users = cursor.fetchall()

        if not users:
            bot.send_message(message.chat.id, "⚠️ Нет зарегистрированных пользователей.")
            return

        markup = InlineKeyboardMarkup()
        for username, role in users:
            markup.add(InlineKeyboardButton(f"👤 @{username} ({role})", callback_data=f"user_{username}"))

        bot.send_message(message.chat.id, "📋 Список пользователей:", reply_markup=markup)
    else:
        bot.send_message(message.chat.id, "❌ У вас нет доступа!")

    # Управление конкретным пользователем
@bot.callback_query_handler(func=lambda call: call.data.startswith("user_"))
def user_menu(call):
    username = call.data.split("_")[1]

    cursor.execute("""
        SELECT id, role, payout_percent, total_profit, 
               (SELECT COUNT(*) FROM users WHERE referrer_id = users.id),
               completed_leads
        FROM users WHERE username = ?
    """, (username,))
    user_data = cursor.fetchone()

    if user_data:
        user_id, role, payout_percent, total_profit, referral_count, completed_leads = user_data

        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🎭 Снять роль", callback_data=f"remove_role_{username}"))
        markup.add(InlineKeyboardButton("📈 Изменить % выплат", callback_data=f"change_percent_{username}"))
        markup.add(InlineKeyboardButton("💰 Изменить профит", callback_data=f"change_profit_{username}"))
        markup.add(InlineKeyboardButton("🏦 Посмотреть реквизиты", callback_data=f"view_requisites_{username}"))
        markup.add(InlineKeyboardButton("🔗 Просмотр рефералов", callback_data=f"view_referrals_{user_id}"))

        msg_text = (f"🔹 Управление @{username}:\n"
                    f"📌 Роль: {role}\n"
                    f"💰 Процент выплат: {payout_percent}%\n"
                    f"💵 Профит: {total_profit}\n"
                    f"🔗 Количество рефералов: {referral_count}\n"
                    f"✅ Завершённых лидов: {completed_leads}")

        bot.send_message(call.message.chat.id, msg_text, reply_markup=markup)
    else:
        bot.send_message(call.message.chat.id, "❌ Пользователь не найден.")



@bot.callback_query_handler(func=lambda call: call.data.startswith("view_referrals_"))
def view_referrals(call):
    user_id = int(call.data.split("_")[2])

    cursor.execute("SELECT username FROM users WHERE referrer_id = ?", (user_id,))
    referrals = cursor.fetchall()

    if referrals:
        referral_list = "\n".join([f"👤 @{ref[0]}" for ref in referrals])
        bot.send_message(call.message.chat.id, f"🔗 Рефералы пользователя:\n\n{referral_list}")
    else:
        bot.send_message(call.message.chat.id, "🔗 У этого пользователя пока нет рефералов.")



@bot.callback_query_handler(func=lambda call: call.data.startswith("remove_role_"))
def remove_role(call):
    username = call.data.split("_")[2]
    bot.clear_step_handler_by_chat_id(call.message.chat.id)

    # Получаем user_id перед удалением
    cursor.execute("SELECT user_id FROM users WHERE username = ?", (username,))
    user_data = cursor.fetchone()

    if user_data:
        user_id = user_data[0]

        # Удаляем пользователя из базы
        cursor.execute("DELETE FROM users WHERE username = ?", (username,))
        conn.commit()

        # Отправляем пользователю сообщение о потере доступа
        try:
            bot.send_message(user_id, "🚫 Ваш доступ к боту был удалён администратором.")
        except Exception as e:
            print(f"Ошибка при отправке сообщения пользователю @{username}: {e}")

        # Обновляем список пользователей в админке
        bot.send_message(call.message.chat.id, f"✅ Пользователь @{username} удалён и потерял доступ к боту.")

        # Отобразить обновлённый список пользователей
        list_users(call.message)
    else:
        bot.send_message(call.message.chat.id, "❌ Пользователь не найден в базе.")

@bot.callback_query_handler(func=lambda call: call.data.startswith("change_percent_"))
def change_percent(call):
    username = call.data.split("_")[2]
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    msg = bot.send_message(call.message.chat.id, f"✏️ Введите новый процент выплат для @{username}:")
    bot.register_next_step_handler(msg, update_percent, username)

def update_percent(message, username):
    try:
        new_percent = int(message.text)
        cursor.execute("UPDATE users SET payout_percent = ? WHERE username = ?", (new_percent, username))
        conn.commit()
        bot.send_message(message.chat.id, f"✅ Процент выплат для @{username} изменен на {new_percent}%.")
    except ValueError:
        bot.send_message(message.chat.id, "⚠️ Введите корректное число.")

@bot.callback_query_handler(func=lambda call: call.data.startswith("change_profit_"))
def change_profit(call):
    username = call.data.split("_")[2]
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    msg = bot.send_message(call.message.chat.id, f"✏️ Введите новый общий профит для @{username}:")
    bot.register_next_step_handler(msg, update_profit, username)

def update_profit(message, username):
    try:
        new_profit = int(message.text)
        cursor.execute("UPDATE users SET total_profit = ? WHERE username = ?", (new_profit, username))
        conn.commit()
        bot.send_message(message.chat.id, f"✅ Общий профит для @{username} изменен на {new_profit}.")
    except ValueError:
        bot.send_message(message.chat.id, "⚠️ Введите корректное число.")

@bot.message_handler(func=lambda message: message.text == "➕ Добавить пользователя")
def add_user_request(message):
    if message.from_user.id in ADMINS:
        msg = bot.send_message(message.chat.id, "✏ Введите @юзернейм пользователя:")
        bot.register_next_step_handler(msg, add_user)

def add_user(message):
    username = message.text.strip().replace("@", "")

    # Проверяем, есть ли уже такой юзер в базе
    cursor.execute("SELECT user_id FROM users WHERE username = ?", (username,))
    user_data = cursor.fetchone()

    if user_data:
        user_id = user_data[0]
        if user_id:
            bot.send_message(message.chat.id, f"✅ @{username} теперь может использовать бота!")
            bot.send_message(user_id, "✅ Вам выдан доступ! Введите /start для начала.")
        else:
            bot.send_message(message.chat.id, f"⚠ @{username} есть в базе, но он не писал боту. Попросите его отправить /start.")
    else:
        bot.send_message(message.chat.id, f"⚠ Пользователь @{username} не найден. Возможно, он еще не писал боту.")



@bot.message_handler(func=lambda message: message.text == "👤 Мой профиль")
def my_profile(message):
    user_id = message.from_user.id

    cursor.execute("""
        SELECT role, payout_percent, total_profit, payout_method, 
               (SELECT COUNT(*) FROM users WHERE referrer_id = ?), completed_leads
        FROM users WHERE user_id = ?
    """, (user_id, user_id))

    user_data = cursor.fetchone()

    if user_data:
        role, payout_percent, total_profit, payout_method, referral_count, completed_leads = user_data

        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("💳 Выбрать способ выплат", callback_data="choose_payout_method"))
        markup.add(InlineKeyboardButton("🔗 Мои рефералы", callback_data="my_referral"))
        markup.add(InlineKeyboardButton("Наш чат", url=CHAT_LINK))

        bot.send_message(
            message.chat.id,
            f"👤 @{message.from_user.username}\n"
            f"📌 Роль: {role}\n"
            f"💰 Процент выплат: {payout_percent}%\n"
            f"💵 Профит: {total_profit}\n"
            f"🏦 Способ выплат: {payout_method}\n"
            f"🔗 Количество рефералов: {referral_count}\n"
            f"✅ Завершённых лидов: {completed_leads}",
            reply_markup=markup
        )
    else:
        bot.send_message(message.chat.id, "❌ Профиль не найден.")

@bot.callback_query_handler(func=lambda call: call.data == "my_referral")
def show_referral(call):
    user_id = call.from_user.id
    cursor.execute("SELECT username FROM users WHERE referrer_id = ?", (user_id,))
    referrals = cursor.fetchall()

    if referrals:
        referral_list = "\n".join([f"@{r[0]}" for r in referrals])
        bot.send_message(call.message.chat.id, f"🔗 Ваши рефералы:\n{referral_list}")
    else:
        bot.send_message(call.message.chat.id, "❌ У вас пока нет рефералов.")

@bot.message_handler(func=lambda message: message.text == "💸 Выплаты")
def payouts(message):
    username = message.from_user.username
    cursor.execute("SELECT user_id FROM users WHERE username = ?", (username,))
    user_data = cursor.fetchone()

    if user_data and user_data[0]:
        user_id = user_data[0]
        print(f"📊 Запрос истории выплат для user_id {user_id}")

        cursor.execute("SELECT message, timestamp, content_type, file_id FROM payout_messages WHERE user_id = ? ORDER BY timestamp DESC", (user_id,))
        messages = cursor.fetchall()

        if messages:
            for msg, timestamp, content_type, file_id in messages:
                if content_type == "photo":
                    bot.send_photo(message.chat.id, file_id, caption=f"📅 {timestamp}\n💬 {msg}", parse_mode="Markdown")
                elif content_type == "video":
                    bot.send_video(message.chat.id, file_id, caption=f"📅 {timestamp}\n💬 {msg}", parse_mode="Markdown")
                else:
                    bot.send_message(message.chat.id, f"📅 {timestamp}\n💬 {msg}", parse_mode="Markdown")
        else:
            bot.send_message(message.chat.id, "💸 Здесь вам будут приходить выплаты, пока сообщений нет.")
    else:
        bot.send_message(message.chat.id, "❌ Ваш профиль не найден в базе.")



@bot.message_handler(func=lambda message: message.text == "📤 Отправить выплату")
def request_payout(message):
    if message.from_user.id in ADMINS:
        cursor.execute("SELECT username, user_id FROM users")
        users = cursor.fetchall()

        if not users:
            bot.send_message(message.chat.id, "⚠️ Нет пользователей для выплаты.")
            return

        markup = InlineKeyboardMarkup()
        for username, user_id in users:
            markup.add(InlineKeyboardButton(f"👤 @{username}", callback_data=f"payout_user_{user_id}"))

        bot.send_message(message.chat.id, "Выберите пользователя для отправки выплаты:", reply_markup=markup)
    else:
        bot.send_message(message.chat.id, "❌ У вас нет доступа к этой команде.")


@bot.callback_query_handler(func=lambda call: call.data.startswith("payout_user_"))
def select_payout_user(call):
            user_id = int(call.data.split("_")[2])
            bot.send_message(call.message.chat.id, "✏ Отправьте текст выплаты, фото или видео:")
            bot.register_next_step_handler(call.message, lambda m: process_payout_message(m, user_id))

def process_payout_message(message, user_id):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    if message.photo:
        file_id = message.photo[-1].file_id
        content_type = "photo"
        caption = message.caption if message.caption else "Фото выплаты"
    elif message.video:
        file_id = message.video.file_id
        content_type = "video"
        caption = message.caption if message.caption else "Видео выплаты"
    else:
        file_id = None
        content_type = "text"
        caption = message.text.strip()

    # Записываем выплату в базу
    cursor.execute(
        "INSERT INTO payout_messages (user_id, message, timestamp, content_type, file_id) VALUES (?, ?, ?, ?, ?)",
        (user_id, caption, timestamp, content_type, file_id)
    )
    conn.commit()

    # Отправляем пользователю выплату
    if content_type == "photo":
        bot.send_photo(user_id, file_id, caption=f"💸 *Вам отправлена выплата!*\n📅 {timestamp}\n💬 {caption}", parse_mode="Markdown")
    elif content_type == "video":
        bot.send_video(user_id, file_id, caption=f"💸 *Вам отправлена выплата!*\n📅 {timestamp}\n💬 {caption}", parse_mode="Markdown")
    else:
        bot.send_message(user_id, f"💸 *Вам отправлена выплата!*\n📅 {timestamp}\n💬 {caption}", parse_mode="Markdown")

    bot.send_message(message.chat.id, f"✅ Выплата для пользователя {user_id} успешно отправлена!")


@bot.callback_query_handler(func=lambda call: call.data == "choose_payout_method")
def choose_payout_method(call):
    username = call.message.chat.username
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("💳 Криптобот", callback_data="payout_cryptobot"))
    markup.add(InlineKeyboardButton("🏦 Карта банка", callback_data="payout_card"))
    bot.send_message(call.message.chat.id, "Выберите метод выплат:", reply_markup=markup)




@bot.callback_query_handler(func=lambda call: call.data.startswith("payout_"))
def set_payout_method(call):
    username = call.message.chat.username
    method = call.data.split("_")[1]

    if method == "card":
        # Запрашиваем номер телефона и банк
        msg = bot.send_message(call.message.chat.id, "✏️ Введите номер телефона для карты:")
        bot.register_next_step_handler(msg, process_card_phone, username)

    elif method == "cryptobot":
        # Прямо выбираем метод криптобота
        cursor.execute("UPDATE users SET payout_method = ? WHERE username = ?", (method, username))
        conn.commit()
        bot.send_message(call.message.chat.id, f"✅ Вы выбрали метод выплат: {method}.")
        bot.answer_callback_query(call.id)

# Обработчик для ввода номера телефона
def process_card_phone(message, username):
    phone = message.text
    # Проверим, что введён корректный телефон (например, в формате +1 123 456 7890)
    if len(phone) >= 10:
        msg = bot.send_message(message.chat.id, "✏️ Введите название банка:")
        bot.register_next_step_handler(msg, process_card_bank, username, phone)
    else:
        bot.send_message(message.chat.id, "⚠️ Номер телефона введён некорректно. Попробуйте снова.")
        bot.register_next_step_handler(message, process_card_phone, username)

# Обработчик для ввода названия банка
def process_card_bank(message, username, phone):
    bank = message.text
    # Сохраняем в базе данных
    cursor.execute("UPDATE users SET payout_method = ?, bank_details = ? WHERE username = ?",
                   ("Карта банка", f"Телефон: {phone}, Банк: {bank}", username))
    conn.commit()
    bot.send_message(message.chat.id, "✅ Ваши реквизиты для карты банка обновлены.")
    bot.answer_callback_query(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("view_requisites_"))
def view_requisites(call):
    username = call.data.split("_")[2]
    cursor.execute("SELECT payout_method, bank_details FROM users WHERE username = ?", (username,))
    user_data = cursor.fetchone()

    if user_data:
        bot.send_message(call.message.chat.id,
                         f"🏦 Способ выплат: {user_data[0]}\n📋 Реквизиты: {user_data[1] if user_data[1] else 'Не указаны'}")
    else:
        bot.send_message(call.message.chat.id, "❌ Реквизиты не найдены.")




@bot.message_handler(func=lambda message: message.text == "🔍 Поиск лида")
def search_lead(message):
    cursor.execute("SELECT username FROM leads ORDER BY RANDOM() LIMIT 1")
    lead = cursor.fetchone()

    if lead:
        username = lead[0]
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("➡️", callback_data="next_lead"))
        bot.send_message(message.chat.id, f"✅ Ваш лид найден - @{username}\n\nДля перехода к следующему нажмите на кнопку.", reply_markup=markup)
    else:
        bot.send_message(message.chat.id, "⚠️ Пока нет доступных лидов.")

# 🔁 Листание лидов (замена старого сообщения)
@bot.callback_query_handler(func=lambda call: call.data == "next_lead")
def next_lead(call):
    cursor.execute("SELECT username FROM leads ORDER BY RANDOM() LIMIT 1")
    lead = cursor.fetchone()

    if lead:
        username = lead[0]
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("➡️", callback_data="next_lead"))

        # Удаляем старое сообщение и отправляем новое
        bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                              text=f"✅ Ваш лид найден - @{username}\n\nДля перехода к следующему нажмите на кнопку.",
                              reply_markup=markup)
    else:
        bot.answer_callback_query(call.id, "⚠️ Пока нет доступных лидов.")

@bot.message_handler(func=lambda message: message.text == "👤 Неактивные пользователи")
def show_inactive_users(message):
    cursor.execute("SELECT id FROM users WHERE is_active = 0")
    inactive_users = cursor.fetchall()

    if not inactive_users:
        bot.send_message(message.chat.id, "✅ Нет пользователей, ожидающих активации.")
        return

    markup = InlineKeyboardMarkup()
    for user in inactive_users:
        markup.add(InlineKeyboardButton(f"Одобрить @{bot.get_chat(user[0]).username}", 
                                        callback_data=f"approve_{user[0]}"))

    bot.send_message(message.chat.id, "⏳ Пользователи, ожидающие активации:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("approve_user_"))
def approve_user(call):
    user_id = int(call.data.split("_")[2])

    cursor.execute("""
        UPDATE users 
        SET is_active = 1, payout_method = "Не выбран", payout_percent = 70, total_profit = 0 
        WHERE user_id = ?
    """, (user_id,))
    conn.commit()

    bot.send_message(call.message.chat.id, "✅ Пользователь подтверждён!")
    bot.send_message(user_id, "✅ Ваша заявка подтверждена! Теперь у вас есть полный доступ к боту.", reply_markup=user_keyboard)



# Словарь для отслеживания этапов загрузки
user_steps = {}


@bot.message_handler(func=lambda message: message.text == "📸 Док-ва")
def upload_proof(message):
    user_steps[message.chat.id] = {"step": 1, "lead_username": None}
    bot.send_message(message.chat.id, "🔹 Введите юзернейм лида (@username):")

# Обработка юзернейма лида
@bot.message_handler(func=lambda message: message.chat.id in user_steps and user_steps[message.chat.id]["step"] == 1)
def get_lead_username(message):
    lead_username = message.text.strip()
    user_steps[message.chat.id]["lead_username"] = lead_username
    user_steps[message.chat.id]["step"] = 2
    bot.send_message(message.chat.id, "📸 Отправьте скриншот 'Оформил карту':")

# Обработка первого скриншота
@bot.message_handler(content_types=['photo'])
def handle_proof(message):
    user_id = message.chat.id
    step_data = user_steps.get(user_id, {})

    if not step_data:
        bot.send_message(user_id, "❌ Ошибка. Введите /upload_proof для начала.")
        return

    step = step_data["step"]
    photo_id = message.photo[-1].file_id  # Берем лучшее качество

    if step == 2:
        user_steps[user_id]["proof_1"] = photo_id
        user_steps[user_id]["step"] = 3
        bot.send_message(user_id, "📸 Отправьте скриншот 'Получил карту':")

    elif step == 3:
        user_steps[user_id]["proof_2"] = photo_id
        user_steps[user_id]["step"] = 4
        bot.send_message(user_id, "📸 Отправьте скриншот 'Совершил покупку':")

    elif step == 4:
        user_steps[user_id]["proof_3"] = photo_id
        user_steps[user_id]["step"] = 5
        bot.send_message(user_id, "🔢 Введите последние 4 цифры номера лида:")

# Обработка 4 последних цифр номера лида
@bot.message_handler(func=lambda message: message.chat.id in user_steps and user_steps[message.chat.id]["step"] == 5)
def get_lead_code(message):
    user_id = message.chat.id
    lead_code = message.text.strip()

    user_steps[user_id]["lead_code"] = lead_code
    user_steps[user_id]["step"] = 6

    bot.send_message(user_id, "🏦 Введите название банка:")

# Запрос названия банка
@bot.message_handler(func=lambda message: message.chat.id in user_steps and user_steps[message.chat.id]["step"] == 6)
def get_bank_name(message):
    user_id = message.chat.id
    bank_name = message.text.strip()

    data = user_steps[user_id]
    cursor.execute('''INSERT INTO proofs (worker_id, worker_username, lead_username, proof_1, proof_2, proof_3, lead_code, bank, status)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''', 
                   (user_id, message.from_user.username, data["lead_username"], data["proof_1"], data["proof_2"], data["proof_3"], data["lead_code"], bank_name, "На проверке"))
    conn.commit()

    del user_steps[user_id]

    bot.send_message(user_id, "✅ Доказательства отправлены на проверку!")

    # Уведомление админу
    admin_id = ADMINS
    bot.send_message(admin_id, f"🔔 Новый лид от @{message.from_user.username} ожидает проверки!\n"
           f"📌 Лид: @{data['lead_username']}\n"
           f"🔢 Код: {data['lead_code']}\n"
           f"🏦 Банк: {bank_name}")

# Просмотр всех воркеров с лидами
@bot.message_handler(func=lambda message: message.text == "🔍 Просмотр доков")
def view_workers(message):
        """Теперь показываются как лиды 'На проверке', так и 'Подтвержденные'"""
        cursor.execute("SELECT DISTINCT worker_username FROM proofs WHERE status IN ('На проверке', 'Завершено')")
        workers = cursor.fetchall()

        if not workers:
            bot.send_message(message.chat.id, "❌ Нет лидов на проверку или подтвержденных лидов.")
            return

        markup = InlineKeyboardMarkup()
        for worker in workers:
            markup.add(InlineKeyboardButton(f"👷 @{worker[0]}", callback_data=f"view_leads_{worker[0]}"))

        bot.send_message(message.chat.id, "Выберите воркера для просмотра его лидов:", reply_markup=markup)

# Просмотр лидов конкретного воркера
@bot.callback_query_handler(func=lambda call: call.data.startswith("view_leads_"))
def show_worker_leads(call):
    worker_username = call.data.split("view_leads_")[1]

    cursor.execute("SELECT id, lead_username, lead_code, status FROM proofs WHERE worker_username = ? AND status IN ('На проверке', 'Завершено')", (worker_username,))
    leads = cursor.fetchall()

    if not leads:
        bot.answer_callback_query(call.id, "❌ У этого воркера нет лидов.", show_alert=True)
        return

    markup = InlineKeyboardMarkup()
    for lead in leads:
        status_emoji = "🟢" if lead[3] == "Завершено" else "🟡"
        markup.add(InlineKeyboardButton(f"{status_emoji} @{lead[1]} (Код: {lead[2]})", callback_data=f"view_proof_{lead[0]}"))

    bot.send_message(call.message.chat.id, f"Лиды от @{worker_username}:", reply_markup=markup)


# Просмотр доказательств и подтверждение лида
@bot.callback_query_handler(func=lambda call: call.data.startswith("view_proof_"))
def show_proofs(call):
    proof_id = call.data.split("view_proof_")[1]
    
    cursor.execute("SELECT worker_username, lead_username, proof_1, proof_2, proof_3, lead_code FROM proofs WHERE id = ?", (proof_id,))
    proof = cursor.fetchone()
    
    if not proof:
        bot.answer_callback_query(call.id, "❌ Доказательства не найдены.", show_alert=True)
        return
    
    worker_username, lead_username, proof_1, proof_2, proof_3, lead_code = proof
    bot.send_message(call.message.chat.id, f"👷 Воркер: @{worker_username}\n📌 Лид: @{lead_username}\n🔢 Код: {lead_code}")
    
    if proof_1:
        bot.send_photo(call.message.chat.id, proof_1, caption="📸 Оформил карту")
    if proof_2:
        bot.send_photo(call.message.chat.id, proof_2, caption="📸 Получил карту")
    if proof_3:
        bot.send_photo(call.message.chat.id, proof_3, caption="📸 Совершил покупку")
    
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_lead_{proof_id}"))
    bot.send_message(call.message.chat.id, "✅ Подтвердить лида?", reply_markup=markup)

# Подтверждение лида
@bot.message_handler(func=lambda message: message.text == "📋 Мои лиды")
def my_leads(message):
    user_id = message.chat.id
    cursor.execute("SELECT id, lead_username, status FROM proofs WHERE worker_id = ?", (user_id,))
    leads = cursor.fetchall()

    if not leads:
        bot.send_message(message.chat.id, "❌ У вас нет лидов.")
        return

    markup = InlineKeyboardMarkup()
    for lead in leads:
        markup.add(InlineKeyboardButton(f"📌 @{lead[1]} ({lead[2]})", callback_data=f"view_my_lead_{lead[0]}"))

    bot.send_message(message.chat.id, "📋 Ваши лиды:", reply_markup=markup)

# Просмотр своего лида
@bot.callback_query_handler(func=lambda call: call.data.startswith("view_my_lead_"))
def view_my_lead(call):
    proof_id = call.data.split("view_my_lead_")[1]

    cursor.execute("SELECT lead_username, proof_1, proof_2, proof_3, lead_code, bank, status FROM proofs WHERE id = ?", (proof_id,))
    proof = cursor.fetchone()

    if not proof:
        bot.answer_callback_query(call.id, "❌ Лид не найден.", show_alert=True)
        return

    lead_username, proof_1, proof_2, proof_3, lead_code, bank, status = proof
    bot.send_message(call.message.chat.id, f"📌 Лид: @{lead_username}\n🔢 Код: {lead_code}\n🏦 Банк: {bank}\n📝 Статус: {status}")

    if proof_1:
        bot.send_photo(call.message.chat.id, proof_1, caption="📸 Оформил карту")
    if proof_2:
        bot.send_photo(call.message.chat.id, proof_2, caption="📸 Получил карту")
    if proof_3:
        bot.send_photo(call.message.chat.id, proof_3, caption="📸 Совершил покупку")

# Подтверждение лида админом + уведомление юзеру
@bot.callback_query_handler(func=lambda call: call.data.startswith("confirm_lead_"))
def confirm_lead(call):
        proof_id = call.data.split("confirm_lead_")[1]

        cursor.execute("SELECT worker_id FROM proofs WHERE id = ?", (proof_id,))
        worker = cursor.fetchone()

        if worker:
            worker_id = worker[0]
            cursor.execute("UPDATE proofs SET status = 'Завершено' WHERE id = ?", (proof_id,))
            cursor.execute("UPDATE users SET completed_leads = completed_leads + 1 WHERE user_id = ?", (worker_id,))
            conn.commit()

            bot.answer_callback_query(call.id, "✅ Лид подтвержден.", show_alert=True)
            bot.send_message(call.message.chat.id, "✅ Лид успешно подтвержден!")

            # Уведомление воркеру
            bot.send_message(worker_id, "✅ Ваш лид подтверждён админом!")







bot.polling(none_stop=True)





