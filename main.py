import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
import json
import os

# Your credentials
TOKEN = "8740913782:AAEV8A5pxP13NAui8Waj6KLs1_gvUDVeohg"
ADMIN_ID = 7227172211
DATA_FILE = "bot_data.json"

bot = telebot.TeleBot(TOKEN)
admin_states = {}  # Tracks if admin is in the middle of uploading files

def load_data():
    if not os.path.exists(DATA_FILE):
        return {"channels": [], "buttons": {}, "users": [], "protect_content": False}
    with open(DATA_FILE, "r") as f:
        data = json.load(f)
        if "protect_content" not in data:
            data["protect_content"] = False
        return data

def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=4)

def check_joined(user_id):
    if user_id == ADMIN_ID:
        return True
    data = load_data()
    if len(data["channels"]) == 0:
        return True
    
    for ch in data["channels"]:
        if ch["id"].lower() == "skip":
            continue # Folders/addlist are skipped from exact ID checking
        try:
            status = bot.get_chat_member(ch["id"], user_id).status
            if status in ["left", "kicked"]:
                return False
        except Exception as e:
            # If the bot is not admin or fails to check, assume not joined
            return False 
    return True

def get_main_keyboard(data):
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    buttons = list(data["buttons"].keys())
    for i in range(0, len(buttons), 2):
        row = [KeyboardButton(b) for b in buttons[i:i+2]]
        markup.add(*row)
    return markup

def send_force_join(chat_id):
    data = load_data()
    markup = InlineKeyboardMarkup()
    for i, ch in enumerate(data["channels"]):
        name = "📂 Join Folder" if "addlist" in ch["url"] else f"📢 Join Channel {i+1}"
        markup.add(InlineKeyboardButton(text=name, url=ch["url"]))
    markup.add(InlineKeyboardButton(text="✅ Joined", callback_data="check_join"))
    bot.send_message(chat_id, "⚠️ *Access Denied!*\n\nYou must join all our channels and folders first before using this bot.", parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(commands=["start"])
def start_cmd(message):
    data = load_data()
    user_id = message.from_user.id
    
    if user_id not in data["users"]:
        data["users"].append(user_id)
        save_data(data)

    if not check_joined(user_id):
        send_force_join(user_id)
    else:
        bot.send_message(user_id, "Welcome! Choose an option below:", reply_markup=get_main_keyboard(data))

@bot.callback_query_handler(func=lambda call: call.data == "check_join")
def check_join_callback(call):
    data = load_data()
    if check_joined(call.from_user.id):
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        bot.send_message(call.from_user.id, "✅ Thank you for joining! The bot is now unlocked. Choose an option:", reply_markup=get_main_keyboard(data))
    else:
        # Strict Error Alert if they haven't joined!
        bot.answer_callback_query(call.id, "❌ ERROR: You haven't joined all required channels yet! Please join them first.", show_alert=True)

@bot.message_handler(commands=["admin"])
def admin_panel(message):
    if message.from_user.id != ADMIN_ID:
        return
    if message.chat.id in admin_states:
        del admin_states[message.chat.id] # Reset state if they are stuck
        
    send_admin_panel(message.chat.id)

def send_admin_panel(chat_id, message_id=None):
    data = load_data()
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("➕ Add Channel / Folder", callback_data="admin_add_channel"),
               InlineKeyboardButton("➖ Remove Channel", callback_data="admin_remove_channel"))
    markup.add(InlineKeyboardButton("➕ Add/Edit Button", callback_data="admin_add_button"),
               InlineKeyboardButton("➖ Remove Button", callback_data="admin_remove_button"))
    
    protect_status = "🔴 Restricted (ON)" if data["protect_content"] else "🟢 Allowed (OFF)"
    markup.add(InlineKeyboardButton(f"🛡 Forwarding: {protect_status}", callback_data="admin_toggle_protect"))
    
    markup.add(InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast"),
               InlineKeyboardButton("📊 Statistics", callback_data="admin_stats"))
    
    text = "🛠 *Admin Panel*\nManage your bot settings below:"
    if message_id:
        bot.edit_message_text(text, chat_id, message_id, parse_mode="Markdown", reply_markup=markup)
    else:
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_"))
def admin_callbacks(call):
    if call.from_user.id != ADMIN_ID:
        return
    action = call.data

    if action == "admin_stats":
        data = load_data()
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, f"📊 Total Users: {len(data['users'])}\n📢 Total Channels/Folders: {len(data['channels'])}\n🔘 Total Buttons: {len(data['buttons'])}")

    elif action == "admin_toggle_protect":
        data = load_data()
        data["protect_content"] = not data["protect_content"]
        save_data(data)
        send_admin_panel(call.message.chat.id, call.message.message_id)

    elif action == "admin_add_channel":
        msg = bot.send_message(call.message.chat.id, "Send ID and URL separated by space.\n\n*For Channels:* `-1001234567890 https://t.me/channel`\n*For Folders (addlist):* `skip https://t.me/addlist/xyz`", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_add_channel)

    elif action == "admin_add_button":
        msg = bot.send_message(call.message.chat.id, "Send the Name for the button:")
        bot.register_next_step_handler(msg, process_add_button_name)

    elif action == "admin_broadcast":
        msg = bot.send_message(call.message.chat.id, "Send the message, photo, or video you want to broadcast:")
        bot.register_next_step_handler(msg, process_broadcast)

    elif action == "admin_remove_channel":
        data = load_data()
        if len(data["channels"]) == 0:
            bot.send_message(call.message.chat.id, "No channels/folders to remove.")
            return
        markup = InlineKeyboardMarkup()
        for i, ch in enumerate(data["channels"]):
            markup.add(InlineKeyboardButton(f"Remove {ch['url'][:25]}...", callback_data=f"del_ch_{i}"))
        bot.send_message(call.message.chat.id, "Select channel/folder to remove:", reply_markup=markup)

    elif action == "admin_remove_button":
        data = load_data()
        if len(data["buttons"]) == 0:
            bot.send_message(call.message.chat.id, "No buttons to remove.")
            return
        markup = InlineKeyboardMarkup()
        for btn in data["buttons"]:
            markup.add(InlineKeyboardButton(f"Remove '{btn}'", callback_data=f"del_btn_{btn}"))
        bot.send_message(call.message.chat.id, "Select button to remove:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("del_ch_") or call.data.startswith("del_btn_"))
def del_callbacks(call):
    if call.from_user.id != ADMIN_ID:
        return
    data = load_data()
    if call.data.startswith("del_ch_"):
        idx = int(call.data.split("_")[-1])
        try:
            data["channels"].pop(idx)
            save_data(data)
            bot.send_message(call.message.chat.id, "Channel/Folder removed.")
        except Exception:
            pass
    elif call.data.startswith("del_btn_"):
        btn_name = call.data[len("del_btn_"):]
        if btn_name in data["buttons"]:
            del data["buttons"][btn_name]
            save_data(data)
            bot.send_message(call.message.chat.id, "Button removed.")

def process_add_channel(message):
    try:
        parts = message.text.split()
        ch_id = parts[0]
        ch_url = parts[1]
        data = load_data()
        data["channels"].append({"id": ch_id, "url": ch_url})
        save_data(data)
        bot.send_message(message.chat.id, "✅ Added successfully!")
    except Exception:
        bot.send_message(message.chat.id, "❌ Invalid format. Try again from Admin Panel.")

def process_add_button_name(message):
    btn_name = message.text
    data = load_data()
    data["buttons"][btn_name] = [] # Reset or initialize as an empty list
    save_data(data)
    
    admin_states[message.chat.id] = btn_name # Put admin into Upload Mode
    
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("✅ Done Saving"))
    bot.send_message(
        message.chat.id, 
        f"🔘 Button '{btn_name}' created!\n\n📤 *Upload Mode Activated*\nYou can now forward or send *multiple* videos, photos, files, or text.\n\nWhen you are completely finished sending files, click *'✅ Done Saving'* below.", 
        parse_mode="Markdown", 
        reply_markup=markup
    )

# Catches any media/text while the Admin is in "Upload Mode" for a button
@bot.message_handler(content_types=["text", "photo", "video", "document"], func=lambda m: m.chat.id in admin_states)
def handle_admin_multiple_content(message):
    btn_name = admin_states[message.chat.id]
    
    if message.content_type == "text" and message.text == "✅ Done Saving":
        del admin_states[message.chat.id] # Exit Upload Mode
        data = load_data()
        bot.send_message(message.chat.id, f"✅ All content saved successfully! Button '{btn_name}' is now live.", reply_markup=get_main_keyboard(data))
        return

    data = load_data()
    content = None
    if message.content_type == "text":
        content = {"type": "text", "data": message.text}
    elif message.content_type == "photo":
        content = {"type": "photo", "data": message.photo[-1].file_id, "caption": message.caption or ""}
    elif message.content_type == "video":
        content = {"type": "video", "data": message.video.file_id, "caption": message.caption or ""}
    elif message.content_type == "document":
        content = {"type": "document", "data": message.document.file_id, "caption": message.caption or ""}

    if content:
        if btn_name not in data["buttons"]:
            data["buttons"][btn_name] = []
        elif isinstance(data["buttons"][btn_name], dict): # Migrate old single-item to list
            data["buttons"][btn_name] = [data["buttons"][btn_name]]
            
        data["buttons"][btn_name].append(content)
        save_data(data)
        
        # Silent confirmation to avoid spamming the admin if they forward 10 videos at once
        bot.send_message(message.chat.id, f"✅ Saved 1 {message.content_type} to '{btn_name}'. Send more or click Done.", disable_notification=True)

def process_broadcast(message):
    data = load_data()
    users = data["users"]
    protect = data["protect_content"]
    success = 0
    bot.send_message(message.chat.id, f"Broadcasting to {len(users)} users (Protect Content: {protect})...")
    for u in users:
        try:
            bot.copy_message(chat_id=u, from_chat_id=message.chat.id, message_id=message.message_id, protect_content=protect)
            success += 1
        except Exception:
            pass
    bot.send_message(message.chat.id, f"✅ Broadcast complete! Sent successfully to {success} users.")

@bot.message_handler(content_types=["text"])
def button_click(message):
    data = load_data()
    # Strict lock: if user hasn't joined, ANY text/button click sends the Force Join message
    if not check_joined(message.from_user.id):
        return send_force_join(message.chat.id)

    if message.text in data["buttons"]:
        contents = data["buttons"][message.text]
        protect = data["protect_content"]
        
        # Migrate old single-item to list on the fly just in case
        if isinstance(contents, dict):
            contents = [contents]
            
        # Send all contents associated with this button
        for content in contents:
            ctype = content["type"]
            try:
                if ctype == "text":
                    bot.send_message(message.chat.id, content["data"], protect_content=protect)
                elif ctype == "photo":
                    bot.send_photo(message.chat.id, content["data"], caption=content.get("caption", ""), protect_content=protect)
                elif ctype == "video":
                    bot.send_video(message.chat.id, content["data"], caption=content.get("caption", ""), protect_content=protect)
                elif ctype == "document":
                    bot.send_document(message.chat.id, content["data"], caption=content.get("caption", ""), protect_content=protect)
            except Exception as e:
                print(f"Error sending a {ctype}: {e}")
                
    elif message.from_user.id == ADMIN_ID:
        pass
    else:
        bot.send_message(message.chat.id, "Unknown command or button.")

if __name__ == "__main__":
    print("Bot is running. Press Ctrl+C to stop.")
    bot.infinity_polling()
