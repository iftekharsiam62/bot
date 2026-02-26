import telebot
from telebot.types import BotCommand
import time
import json
import os
import threading

TOKEN = "8622551312:AAH9Ye5KsTmmrr4ql5l8pX-GaYOMC5thbOo"
GROUP_ID = -1003816320343
REWARD_AMOUNT = 0.20

bot = telebot.TeleBot(TOKEN)

# ================= FILES =================
DATA_FILE = "balance.json"
APPROVED_FILE = "approved.json"
REJECT_FILE = "reject.json"
PENDING_FILE = "pending.json"
USERS_FILE = "users.json"

# ================= LOAD & SAVE =================
def load_json(file):
    if os.path.exists(file):
        with open(file, "r") as f:
            return json.load(f)
    return {}

def save_json(file, data):
    with open(file, "w") as f:
        json.dump(data, f)

user_balance = load_json(DATA_FILE)
approved_numbers = load_json(APPROVED_FILE)
rejected_count = load_json(REJECT_FILE)
pending_data = load_json(PENDING_FILE)
users_data = load_json(USERS_FILE)

# ================= MEMORY =================
user_step = {}
user_first_message = {}
user_timer_message = {}
user_pending_map = {}

# ================= AUTO TIMER =================
timer_stop_flag = {}

def start_auto_timer(user_id, chat_id, message_id, start_time):

    user_timer_message[user_id] = message_id
    timer_stop_flag[user_id] = False

    def run_timer():
        while True:

            if timer_stop_flag.get(user_id):
                break

            elapsed = int(time.time() - start_time)

            if elapsed >= 600:
                try:
                    bot.edit_message_text("⛔ Time expired", chat_id, message_id)
                except:
                    pass
                break

            remaining = 600 - elapsed

            try:
                bot.edit_message_text(
                    f"⏳ Remaining: {remaining} sec",
                    chat_id,
                    message_id
                )
            except:
                break

            time.sleep(5)

    threading.Thread(target=run_timer).start()

# ================= MENU =================
bot.set_my_commands([
    BotCommand("start", "Start process"),
    BotCommand("balance", "Check balance"),
    BotCommand("cancel", "Cancel process"),
])

# ================= START =================
@bot.message_handler(commands=['start'])
def start_command(message):
    user_step[message.chat.id] = 1

    users_data[str(message.from_user.id)] = time.time()
    save_json(USERS_FILE, users_data)

    bot.send_message(
        message.chat.id,
        "👋 Welcome!\nSend your phone number.\nFormat: +88XXXXXXXXXX"
    )

# ================= PRIVATE MESSAGE =================
@bot.message_handler(func=lambda m: m.chat.type == "private" and m.text and not m.text.startswith("/"))
def handle_private(message):

    chat_id = message.chat.id
    user = message.from_user
    user_id = user.id

    users_data[str(user_id)] = time.time()
    save_json(USERS_FILE, users_data)

    if chat_id not in user_step:
        bot.send_message(chat_id, "আগে /start চাপো")
        return

    if user_step[chat_id] == 1:

        phone = message.text.strip()

        if not phone.startswith("+"):
            bot.send_message(chat_id, "❌ Number must include country code.")
            return

        if rejected_count.get(str(user_id), 0) >= 3:
            bot.send_message(chat_id, "⛔ You are blocked. Rejected 3 times.")
            return

        if phone in approved_numbers:
            bot.send_message(chat_id, "⛔ This number already approved.")
            return

        user_first_message[user_id] = phone

        sent = bot.send_message(
            GROUP_ID,
            f"USER_ID:{user.id}\n"
            f"👤 {user.first_name}\n"
            f"📱 {phone}"
        )

        pending_data[str(sent.message_id)] = {
            "user_id": user.id,
            "phone": phone,
            "time": time.time()
        }
        save_json(PENDING_FILE, pending_data)

        user_pending_map[user.id] = sent.message_id

        bot.reply_to(message, "🔄 Processing please wait...")
        time.sleep(1)

        bot.send_message(
            chat_id,
            f"🔢 Enter the code sent to the number:\n\n📱 {phone}\n\n❌ /cancel"
        )

        user_step[chat_id] = 2
        return

    if user_step[chat_id] == 2:

        code = message.text.strip()

        if not (code.isdigit() and len(code) == 6):
            bot.send_message(chat_id, "❌ Code must be 6 digits")
            return

        msg_id = user_pending_map.get(user_id)
        if not msg_id:
            return

        combined_text = (
            f"USER_ID:{user.id}\n"
            f"👤 {user.first_name}\n"
            f"📱 {user_first_message[user_id]}\n"
            f"🔐 Code: {code}"
        )

        try:
            bot.edit_message_text(combined_text, GROUP_ID, msg_id)
        except:
            return

        pending_data[str(msg_id)]["time"] = time.time()
        save_json(PENDING_FILE, pending_data)

        timer_msg = bot.send_message(chat_id, "⏳ Timer Started: 600 seconds")
        start_auto_timer(user_id, chat_id, timer_msg.message_id, time.time())

        user_step[chat_id] = 3
        return

# ================= CANCEL =================
@bot.message_handler(commands=['cancel'])
def cancel_process(message):

    user_id = message.from_user.id
    chat_id = message.chat.id

    if chat_id not in user_step:
        return

    timer_stop_flag[user_id] = True

    timer_msg_id = user_timer_message.get(user_id)
    if timer_msg_id:
        try:
            bot.delete_message(chat_id, timer_msg_id)
        except:
            pass
        user_timer_message.pop(user_id, None)

    msg_id = user_pending_map.get(user_id)
    if msg_id:
        try:
            bot.delete_message(GROUP_ID, msg_id)
        except:
            pass

        pending_data.pop(str(msg_id), None)
        save_json(PENDING_FILE, pending_data)

        user_pending_map.pop(user_id, None)

    user_step.pop(chat_id, None)

    bot.send_message(chat_id, "❌ Process Cancelled")

# ================= GROUP VALIDATION =================
@bot.message_handler(commands=['ok','no'])
def group_validation(message):

    if message.chat.id != GROUP_ID:
        return

    if not message.reply_to_message:
        return

    replied_msg_id = str(message.reply_to_message.message_id)
    data = pending_data.get(replied_msg_id)

    if not data:
        return

    user_id = data["user_id"]
    phone = data["phone"]
    start_time = data["time"]

    if time.time() - start_time > 600:
        bot.reply_to(message, "⛔ Time expired")
        return

    if message.text == "/ok":

        user_balance[str(user_id)] = user_balance.get(str(user_id), 0) + REWARD_AMOUNT
        save_json(DATA_FILE, user_balance)

        approved_numbers[phone] = True
        save_json(APPROVED_FILE, approved_numbers)

        bot.send_message(
            user_id,
            f"📱 {phone}\nApproved.... ✅\n0.20$"
        )

        bot.reply_to(message.reply_to_message, "✅ Approved + $0.20 Added")

        pending_data.pop(replied_msg_id, None)
        save_json(PENDING_FILE, pending_data)

        timer_stop_flag[user_id] = True
        timer_msg_id = user_timer_message.get(user_id)
        if timer_msg_id:
            try:
                bot.edit_message_text("✅ Approved", user_id, timer_msg_id)
            except:
                pass
        user_timer_message.pop(user_id, None)

    elif message.text == "/no":

        rejected_count[str(user_id)] = rejected_count.get(str(user_id), 0) + 1
        save_json(REJECT_FILE, rejected_count)

        new_text = (
            f"USER_ID:{user_id}\n"
            f"📱 {phone}\n\n"
            f"❌ Rejected"
        )

        try:
            bot.edit_message_text(new_text, GROUP_ID, int(replied_msg_id))
        except:
            pass

        bot.send_message(
            user_id,
            f"📱 {phone}\n❌ Rejected\nTry another number."
        )

        pending_data.pop(replied_msg_id, None)
        save_json(PENDING_FILE, pending_data)

        timer_stop_flag[user_id] = True
        timer_msg_id = user_timer_message.get(user_id)
        if timer_msg_id:
            try:
                bot.edit_message_text("❌ Rejected", user_id, timer_msg_id)
            except:
                pass
        user_timer_message.pop(user_id, None)

# ================= GROUP STATS =================
@bot.message_handler(commands=['stats'])
def stats(message):

    if message.chat.id != GROUP_ID:
        return

    total_users = len(users_data)

    active_24h = 0
    now = time.time()

    for uid, last_time in users_data.items():
        if now - last_time <= 86400:
            active_24h += 1

    banned_users = 0
    for uid, count in rejected_count.items():
        if count >= 3:
            banned_users += 1

    balance_users = 0
    for uid, bal in user_balance.items():
        if bal > 0:
            balance_users += 1

    pending_requests = len(pending_data)

    text = (
        "📊 Bot Statistics\n\n"
        f"👥 Total Users: {total_users}\n"
        f"🟢 Active (24h): {active_24h}\n"
        f"❌ Banned: {banned_users}\n"
        f"💰 Users With Balance: {balance_users}\n"
        f"📨 Pending Requests: {pending_requests}"
    )

    bot.reply_to(message, text)

# ================= BALANCE =================
@bot.message_handler(commands=['balance'])
def balance(message):
    user_id = str(message.from_user.id)
    bal = user_balance.get(user_id, 0)
    bot.send_message(message.chat.id, f"💰 Your Balance: ${bal:.2f}")

print("Bot running...")
bot.infinity_polling()